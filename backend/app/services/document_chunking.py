"""Configurable, structure-aware document chunking and metadata management (Task 10.5).

Pipeline stages:
    IngestedDocument (Task 10.4)
      → Document Eligibility Validation (non-empty, not ocr_required)
      → Document Structure Detection (headings, code fences, paragraphs, PDF pages)
      → Safe Text Segmentation (sentence-aware + indicator-preserving fallbacks)
      → Configurable Chunking & Controlled Overlap (tokenizer-independent)
      → Duplicate Detection & Content/Metadata Validation
      → Deterministic `ChunkRecord` list (`ChunkingResult`) ready for Tasks 10.6–10.7

Scope invariants:
    - Consumes `IngestedDocument` and `PageContent` from `document_ingestion.py` without
      modifying or duplicating ingestion logic.
    - Does NOT generate embeddings (Tasks 10.6–10.7), configure a vector DB
      (Tasks 10.8–10.9), or replace existing TF-IDF / BM25 / RRF retrieval.
    - Zero heavy dependencies (pure Python stdlib + Pydantic v2).
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.document_ingestion import IngestedDocument, SupportedFileType

logger = logging.getLogger("scamshield_ai.chunking")

TOKEN_ESTIMATOR_NAME = "heuristic_char_word_v1"

DEFAULT_TARGET_CHUNK_TOKENS = 500
DEFAULT_CHUNK_OVERLAP_TOKENS = 75
DEFAULT_MAX_CHUNK_TOKENS = 700
DEFAULT_MIN_CHUNK_CHARS = 20

_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_MD_FENCE_RE = re.compile(r"^\s*```")
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.!?।])\s+(?=[A-Z0-9\"'(\[₹\u0900-\u097F#])")
_COMMON_ABBR_RE = re.compile(r"(?:e\.g\.|i\.e\.|vs\.|dr\.|mr\.|mrs\.|ms\.|no\.|sec\.|fig\.|etc\.)$", re.IGNORECASE)
_URL_OR_TOKEN_RE = re.compile(r"https?://\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[A-Fa-f0-9]{32,64}\b")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class DocumentChunkingError(Exception):
    """Base error raised when a document cannot be chunked safely."""


class InvalidChunkingDocumentError(DocumentChunkingError):
    """Raised when an input `IngestedDocument` is ineligible (e.g., empty/OCR-required)."""


class ChunkValidationError(DocumentChunkingError):
    """Raised when generated chunk records fail integrity or metadata checks."""


# ---------------------------------------------------------------------------
# Tokenizer-Independent Counter Protocol
# ---------------------------------------------------------------------------

class TokenCounter(Protocol):
    """Plugin interface allowing exact tokenizers (e.g., tiktoken) later."""

    @property
    def name(self) -> str: ...

    def count_tokens(self, text: str) -> int: ...


class HeuristicTokenCounter:
    """Documented lightweight token estimator (NOT an exact LLM tokenizer count).

    Approximation rule:
        - Base char estimate: ceil(len(text) / 4) for Latin/code prose.
        - Word estimate: ceil(len(whitespace_words) * 1.3).
        - Non-ASCII / CJK / Indic scripts carry higher token density (~1 token per 2 chars).
    """

    name: str = TOKEN_ESTIMATOR_NAME

    def count_tokens(self, text: str) -> int:
        if not text or not text.strip():
            return 0
        stripped = text.strip()
        non_ascii = sum(1 for ch in stripped if ord(ch) > 127)
        ascii_len = len(stripped) - non_ascii
        char_est = math.ceil(ascii_len / 4.0) + math.ceil(non_ascii / 2.0)
        word_est = math.ceil(len(stripped.split()) * 1.3)
        return max(1, max(char_est, word_est))


DEFAULT_TOKEN_COUNTER = HeuristicTokenCounter()


# ---------------------------------------------------------------------------
# Configuration & Output Schemas
# ---------------------------------------------------------------------------

class ChunkingConfig(BaseModel):
    """Strict configuration model for document chunking and validation."""

    model_config = ConfigDict(extra="forbid")

    target_chunk_tokens: int = Field(default=DEFAULT_TARGET_CHUNK_TOKENS, ge=20, le=4096)
    chunk_overlap_tokens: int = Field(default=DEFAULT_CHUNK_OVERLAP_TOKENS, ge=0, le=1024)
    max_chunk_tokens: int = Field(default=DEFAULT_MAX_CHUNK_TOKENS, ge=20, le=8192)
    min_chunk_chars: int = Field(default=DEFAULT_MIN_CHUNK_CHARS, ge=1, le=500)
    respect_section_boundaries: bool = True
    deduplicate_chunks: bool = True
    include_heading_in_chunk: bool = True
    reject_ocr_required: bool = True

    @model_validator(mode="after")
    def validate_bounds(self) -> ChunkingConfig:
        if self.target_chunk_tokens > self.max_chunk_tokens:
            raise ValueError("target_chunk_tokens must not exceed max_chunk_tokens.")
        if self.chunk_overlap_tokens >= self.target_chunk_tokens:
            raise ValueError("chunk_overlap_tokens must be strictly smaller than target_chunk_tokens.")
        return self


class ChunkRecord(BaseModel):
    """Strict, traceable chunk record ready for Task 10.6–10.7 embedding pipelines."""

    model_config = ConfigDict(extra="forbid")

    chunk_id: str = Field(..., min_length=8)
    document_id: str = Field(..., min_length=6)
    source_id: str = Field(..., min_length=2)
    source_reference: str | None = None
    filename: str = Field(..., min_length=1)
    file_type: SupportedFileType
    document_title: str = Field(..., min_length=1)
    section_title: str | None = None
    heading_path: list[str] = Field(default_factory=list)
    page_start: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    chunk_index: int = Field(..., ge=0)
    total_chunks: int = Field(..., ge=1)
    chunk_text: str = Field(..., min_length=1)
    character_count: int = Field(..., ge=1)
    estimated_token_count: int = Field(..., ge=1)
    content_hash: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    ingestion_timestamp: str = Field(..., min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_consistency(self) -> ChunkRecord:
        if not self.chunk_text.strip():
            raise ValueError("chunk_text must not be empty or whitespace-only.")
        if self.chunk_index >= self.total_chunks:
            raise ValueError("chunk_index must be strictly less than total_chunks.")
        if self.page_start is not None and self.page_end is not None and self.page_start > self.page_end:
            raise ValueError("page_start must not exceed page_end.")
        if (self.page_start is None) != (self.page_end is None):
            raise ValueError("page_start and page_end must both be set or both be None.")
        if self.character_count != len(self.chunk_text):
            raise ValueError("character_count must match len(chunk_text).")
        return self

    def to_embedding_payload(self) -> dict[str, Any]:
        """Clean handoff contract for Task 10.7 embedding generators (no embedding done here)."""
        return {
            "id": self.chunk_id,
            "text": self.chunk_text,
            "metadata": {
                "document_id": self.document_id,
                "source_id": self.source_id,
                "source_reference": self.source_reference,
                "filename": self.filename,
                "file_type": self.file_type,
                "document_title": self.document_title,
                "section_title": self.section_title,
                "heading_path": list(self.heading_path),
                "page_start": self.page_start,
                "page_end": self.page_end,
                "chunk_index": self.chunk_index,
                "total_chunks": self.total_chunks,
                "content_hash": self.content_hash,
                "ingestion_timestamp": self.ingestion_timestamp,
                **self.metadata,
            },
        }


class SkippedChunkInfo(BaseModel):
    """Audit record explaining why a candidate chunk was skipped."""

    model_config = ConfigDict(extra="forbid")

    reason: Literal["duplicate", "empty", "too_short", "exceeds_max_tokens"]
    content_hash: str
    section_title: str | None = None
    character_count: int = Field(..., ge=0)
    detail: str


class ChunkingResult(BaseModel):
    """Complete output of chunking a single `IngestedDocument`."""

    model_config = ConfigDict(extra="forbid")

    document_id: str
    source_id: str
    chunks: list[ChunkRecord] = Field(default_factory=list)
    total_candidates: int = Field(..., ge=0)
    skipped_duplicates: list[SkippedChunkInfo] = Field(default_factory=list)
    skipped_invalid: list[SkippedChunkInfo] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    token_estimator: str = TOKEN_ESTIMATOR_NAME
    elapsed_ms: float = Field(..., ge=0.0)


# ---------------------------------------------------------------------------
# Internal Structure Representation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _StructuredBlock:
    kind: Literal["heading", "paragraph", "code"]
    text: str
    section_title: str | None
    heading_path: tuple[str, ...]
    page_number: int | None


# ---------------------------------------------------------------------------
# Deterministic Hashing & ID Strategy
# ---------------------------------------------------------------------------

def compute_chunk_content_hash(chunk_text: str) -> str:
    """Deterministic SHA-256 hex digest of normalized chunk text."""
    return hashlib.sha256((chunk_text or "").strip().encode("utf-8")).hexdigest()


def generate_deterministic_chunk_id(
    *,
    document_id: str,
    chunk_index: int,
    content_hash: str,
    section_title: str | None = None,
) -> str:
    """Generate a collision-resistant, random-free deterministic chunk identifier.

    Format: `chk_<doc_hash_suffix>_<index:04d>_<digest[:12]>`
    where `digest = sha256(f"{document_id}|{chunk_index}|{section_title or ''}|{content_hash}")`.
    """
    doc_part = re.sub(r"[^a-zA-Z0-9]+", "", document_id)[-12:] or "doc"
    seed = f"{document_id}|{chunk_index}|{section_title or ''}|{content_hash}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    return f"chk_{doc_part}_{chunk_index:04d}_{digest}"


# ---------------------------------------------------------------------------
# Stage 2: Structure Detection
# ---------------------------------------------------------------------------

def _segment_text_into_blocks(
    text: str,
    *,
    file_type: SupportedFileType,
    page_number: int | None,
    initial_heading_stack: list[tuple[int, str]] | None = None,
) -> tuple[list[_StructuredBlock], list[tuple[int, str]]]:
    """Detect Markdown headings, fenced code blocks, and paragraph boundaries."""
    blocks: list[_StructuredBlock] = []
    heading_stack: list[tuple[int, str]] = list(initial_heading_stack or [])

    para_lines: list[str] = []
    code_lines: list[str] = []
    in_code_fence = False

    def current_meta() -> tuple[str | None, tuple[str, ...]]:
        path = tuple(title for _, title in heading_stack)
        return (path[-1] if path else None), path

    def flush_paragraph() -> None:
        if not para_lines:
            return
        body = "\n".join(para_lines).strip()
        para_lines.clear()
        if body:
            sec, path = current_meta()
            blocks.append(
                _StructuredBlock(
                    kind="paragraph",
                    text=body,
                    section_title=sec,
                    heading_path=path,
                    page_number=page_number,
                )
            )

    def flush_code() -> None:
        if not code_lines:
            return
        body = "\n".join(code_lines).strip()
        code_lines.clear()
        if body:
            sec, path = current_meta()
            blocks.append(
                _StructuredBlock(
                    kind="code",
                    text=body,
                    section_title=sec,
                    heading_path=path,
                    page_number=page_number,
                )
            )

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _MD_FENCE_RE.match(line):
            if not in_code_fence:
                flush_paragraph()
                in_code_fence = True
                code_lines.append(line.strip())
            else:
                code_lines.append(line.strip())
                in_code_fence = False
                flush_code()
            continue

        if in_code_fence:
            code_lines.append(line.rstrip())
            continue

        if not line.strip():
            flush_paragraph()
            continue

        heading_match = _MD_HEADING_RE.match(line) if file_type == "md" else None
        if heading_match:
            flush_paragraph()
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            # Maintain clean hierarchical heading_path stack
            while heading_stack and heading_stack[-1][0] >= level:
                heading_stack.pop()
            heading_stack.append((level, title))
            sec, path = current_meta()
            blocks.append(
                _StructuredBlock(
                    kind="heading",
                    text=f"{heading_match.group(1)} {title}",
                    section_title=sec,
                    heading_path=path,
                    page_number=page_number,
                )
            )
            continue

        para_lines.append(line.strip())

    # Flush trailing paragraph or unclosed code fence safely
    flush_paragraph()
    flush_code()
    return blocks, heading_stack


def _extract_document_blocks(doc: IngestedDocument) -> list[_StructuredBlock]:
    """Use per-page `PageContent` for PDFs (real page refs) or whole text for TXT/MD."""
    if doc.file_type == "pdf" and doc.pages:
        all_blocks: list[_StructuredBlock] = []
        stack: list[tuple[int, str]] = []
        for page in doc.pages:
            if not page.text.strip():
                continue
            page_blocks, stack = _segment_text_into_blocks(
                page.text,
                file_type=doc.file_type,
                page_number=page.page_number,
                initial_heading_stack=stack,
            )
            all_blocks.extend(page_blocks)
        return all_blocks

    blocks, _ = _segment_text_into_blocks(
        doc.extracted_text,
        file_type=doc.file_type,
        page_number=None,
    )
    return blocks


# ---------------------------------------------------------------------------
# Stage 3: Safe Sentence & Fallback Splitting (Preserves URLs / Indicators)
# ---------------------------------------------------------------------------

def _split_sentences_safely(text: str) -> list[str]:
    """Split prose into sentences without breaking URLs, IPs, hashes, or abbreviations."""
    parts = _SENTENCE_BOUNDARY_RE.split(text.strip())
    if len(parts) <= 1:
        return [text.strip()] if text.strip() else []

    merged: list[str] = []
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        if merged and _COMMON_ABBR_RE.search(merged[-1]):
            merged[-1] = f"{merged[-1]} {cleaned}"
        else:
            merged.append(cleaned)
    return merged


def _hard_split_by_words(
    text: str,
    *,
    max_tokens: int,
    counter: TokenCounter,
) -> list[str]:
    """Last-resort word-boundary splitter keeping URLs/IPs/hashes intact whenever possible."""
    words = text.split()
    if not words:
        return []
    pieces: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join(current + [word]) if current else word
        if current and counter.count_tokens(candidate) > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
        elif not current and counter.count_tokens(word) > max_tokens:
            # Extremely long unbroken token (e.g., giant base64 string): char slice safely
            step = max(20, max_tokens * 3)
            for start in range(0, len(word), step):
                pieces.append(word[start : start + step])
        else:
            current.append(word)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _split_oversized_block(
    block: _StructuredBlock,
    *,
    max_tokens: int,
    counter: TokenCounter,
) -> list[_StructuredBlock]:
    """Split a block larger than `max_tokens` along line/sentence/word boundaries."""
    if counter.count_tokens(block.text) <= max_tokens:
        return [block]

    if block.kind == "code":
        # Split oversized code block by lines (never breaking commands mid-line if avoidable)
        lines = block.text.split("\n")
        segments: list[_StructuredBlock] = []
        buf: list[str] = []
        for line in lines:
            cand = "\n".join(buf + [line]) if buf else line
            if buf and counter.count_tokens(cand) > max_tokens:
                segments.append(
                    _StructuredBlock(
                        kind="code",
                        text="\n".join(buf),
                        section_title=block.section_title,
                        heading_path=block.heading_path,
                        page_number=block.page_number,
                    )
                )
                buf = [line]
            elif not buf and counter.count_tokens(line) > max_tokens:
                for piece in _hard_split_by_words(line, max_tokens=max_tokens, counter=counter):
                    segments.append(
                        _StructuredBlock(
                            kind="code",
                            text=piece,
                            section_title=block.section_title,
                            heading_path=block.heading_path,
                            page_number=block.page_number,
                        )
                    )
            else:
                buf.append(line)
        if buf:
            segments.append(
                _StructuredBlock(
                    kind="code",
                    text="\n".join(buf),
                    section_title=block.section_title,
                    heading_path=block.heading_path,
                    page_number=block.page_number,
                )
            )
        return segments

    # Paragraph: try lines first, then sentence boundaries, then safe word splitting
    raw_lines = [ln.strip() for ln in block.text.split("\n") if ln.strip()]
    units: list[str] = []
    for ln in raw_lines:
        if counter.count_tokens(ln) <= max_tokens:
            units.append(ln)
        else:
            for sent in _split_sentences_safely(ln):
                if counter.count_tokens(sent) <= max_tokens:
                    units.append(sent)
                else:
                    units.extend(_hard_split_by_words(sent, max_tokens=max_tokens, counter=counter))

    grouped: list[_StructuredBlock] = []
    buf = ""
    for unit in units:
        sep = "\n" if len(raw_lines) > 1 and unit in raw_lines else " "
        cand = f"{buf}{sep}{unit}" if buf else unit
        if buf and counter.count_tokens(cand) > max_tokens:
            grouped.append(
                _StructuredBlock(
                    kind=block.kind,
                    text=buf.strip(),
                    section_title=block.section_title,
                    heading_path=block.heading_path,
                    page_number=block.page_number,
                )
            )
            buf = unit
        else:
            buf = cand
    if buf.strip():
        grouped.append(
            _StructuredBlock(
                kind=block.kind,
                text=buf.strip(),
                section_title=block.section_title,
                heading_path=block.heading_path,
                page_number=block.page_number,
            )
        )
    return grouped


# ---------------------------------------------------------------------------
# Stage 4: Controlled Overlap Selection
# ---------------------------------------------------------------------------

def _select_overlap_blocks(
    prev_blocks: Sequence[_StructuredBlock],
    *,
    overlap_tokens: int,
    counter: TokenCounter,
) -> list[_StructuredBlock]:
    """Select trailing complete blocks (or trailing sentences) up to `overlap_tokens`."""
    if overlap_tokens <= 0 or not prev_blocks:
        return []

    selected: list[_StructuredBlock] = []
    used = 0
    for blk in reversed(prev_blocks):
        if blk.kind == "heading":
            # Avoid duplicating bare section headers as overlap noise
            continue
        t_count = counter.count_tokens(blk.text)
        if used + t_count <= overlap_tokens:
            selected.append(blk)
            used += t_count
        elif not selected and blk.kind == "paragraph":
            # Pull trailing sentences of the final paragraph to stay within overlap budget
            sents = _split_sentences_safely(blk.text)
            tail: list[str] = []
            tail_tokens = 0
            for sent in reversed(sents):
                sc = counter.count_tokens(sent)
                if tail_tokens + sc <= overlap_tokens:
                    tail.append(sent)
                    tail_tokens += sc
                else:
                    break
            if tail:
                selected.append(
                    _StructuredBlock(
                        kind="paragraph",
                        text=" ".join(reversed(tail)),
                        section_title=blk.section_title,
                        heading_path=blk.heading_path,
                        page_number=blk.page_number,
                    )
                )
            break
        else:
            break

    selected.reverse()
    return selected


# ---------------------------------------------------------------------------
# Stage 5: Orchestrated Document Chunker
# ---------------------------------------------------------------------------

@dataclass
class _DraftChunk:
    text: str
    section_title: str | None
    heading_path: tuple[str, ...]
    page_start: int | None
    page_end: int | None
    has_code: bool
    has_url_or_indicator: bool
    overlap_applied: bool


def _join_blocks(blocks: Sequence[_StructuredBlock]) -> str:
    return "\n\n".join(b.text for b in blocks if b.text.strip()).strip()


def _page_bounds(blocks: Sequence[_StructuredBlock]) -> tuple[int | None, int | None]:
    pages = [b.page_number for b in blocks if b.page_number is not None]
    if not pages:
        return None, None
    return min(pages), max(pages)


class DocumentChunker:
    """Structure-aware, deterministic chunker consuming `IngestedDocument` records."""

    def __init__(
        self,
        *,
        config: ChunkingConfig | None = None,
        token_counter: TokenCounter | None = None,
    ) -> None:
        self.config = config or ChunkingConfig()
        self.token_counter: TokenCounter = token_counter or DEFAULT_TOKEN_COUNTER

    def chunk_document(self, document: IngestedDocument) -> ChunkingResult:
        """Split a normalized Task 10.4 `IngestedDocument` into validated `ChunkRecord`s."""
        t0 = time.perf_counter()
        if not isinstance(document, IngestedDocument):
            raise InvalidChunkingDocumentError("Expected an IngestedDocument instance.")

        if document.extraction_status == "ocr_required":
            if self.config.reject_ocr_required:
                raise InvalidChunkingDocumentError(
                    f"Document '{document.document_id}' requires OCR before chunking."
                )
            return ChunkingResult(
                document_id=document.document_id,
                source_id=document.source_id,
                chunks=[],
                total_candidates=0,
                warnings=["Document requires OCR; zero chunks produced."],
                token_estimator=self.token_counter.name,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            )

        if not document.extracted_text or not document.extracted_text.strip():
            raise InvalidChunkingDocumentError(
                f"Document '{document.document_id}' has no extracted text to chunk."
            )

        # 1. Detect structure (headings, code blocks, paragraphs, PDF page numbers)
        raw_blocks = _extract_document_blocks(document)
        if not raw_blocks:
            raise InvalidChunkingDocumentError(
                f"Document '{document.document_id}' yielded no structured blocks."
            )

        # 2. Split any block exceeding max_chunk_tokens safely
        atomic_blocks: list[_StructuredBlock] = []
        for blk in raw_blocks:
            if not self.config.include_heading_in_chunk and blk.kind == "heading":
                continue
            atomic_blocks.extend(
                _split_oversized_block(
                    blk,
                    max_tokens=self.config.max_chunk_tokens,
                    counter=self.token_counter,
                )
            )

        # 3. Group blocks into chunks respecting section boundaries & target/overlap budgets
        drafts: list[_DraftChunk] = []
        current: list[_StructuredBlock] = []
        current_section: tuple[str, ...] | None = None
        current_has_overlap = False

        def emit_current(*, carry_overlap: bool) -> None:
            nonlocal current, current_has_overlap
            if not current:
                return
            # Avoid emitting a bare heading-only chunk with zero body
            if all(b.kind == "heading" for b in current) and len(drafts) > 0:
                return
            text = _join_blocks(current)
            p_start, p_end = _page_bounds(current)
            # Prefer the deepest heading path belonging to the chunk's content
            deepest_block = max(
                (b for b in current if b.heading_path),
                key=lambda b: len(b.heading_path),
                default=None,
            )
            primary_section = deepest_block.section_title if deepest_block else None
            primary_heading = deepest_block.heading_path if deepest_block else ()
            drafts.append(
                _DraftChunk(
                    text=text,
                    section_title=primary_section,
                    heading_path=primary_heading,
                    page_start=p_start,
                    page_end=p_end,
                    has_code=any(b.kind == "code" for b in current),
                    has_url_or_indicator=bool(_URL_OR_TOKEN_RE.search(text)),
                    overlap_applied=current_has_overlap,
                )
            )
            if carry_overlap and self.config.chunk_overlap_tokens > 0:
                overlap_blocks = _select_overlap_blocks(
                    current,
                    overlap_tokens=self.config.chunk_overlap_tokens,
                    counter=self.token_counter,
                )
                current = list(overlap_blocks)
                current_has_overlap = bool(overlap_blocks)
            else:
                current = []
                current_has_overlap = False

        for blk in atomic_blocks:
            # Start a fresh chunk at a new heading section boundary when configured
            if (
                self.config.respect_section_boundaries
                and blk.kind == "heading"
                and current
                and not all(b.kind == "heading" for b in current)
            ):
                emit_current(carry_overlap=False)
                current_section = blk.heading_path

            # Avoid combining blocks from unrelated sections if overlap was off/carried
            if (
                self.config.respect_section_boundaries
                and current
                and blk.kind != "heading"
                and current_section is not None
                and blk.heading_path != current_section
            ):
                emit_current(carry_overlap=False)

            candidate_text = _join_blocks(current + [blk])
            candidate_tokens = self.token_counter.count_tokens(candidate_text)

            if current and candidate_tokens > self.config.target_chunk_tokens:
                # Only allow exceeding target up to max_chunk_tokens when adding a tiny heading/tail
                if (
                    blk.kind == "heading"
                    or candidate_tokens > self.config.max_chunk_tokens
                    or not all(b.kind == "heading" for b in current)
                ):
                    if all(b.kind == "heading" for b in current):
                        # Never strand a heading alone; emit after combining if within max
                        if candidate_tokens <= self.config.max_chunk_tokens:
                            current.append(blk)
                            current_section = blk.heading_path
                            continue
                    same_section = (
                        not self.config.respect_section_boundaries
                        or current_section == blk.heading_path
                    )
                    emit_current(carry_overlap=same_section)
                    # Guard: if overlap + next block would exceed max_chunk_tokens, drop overlap
                    if current and self.token_counter.count_tokens(_join_blocks(current + [blk])) > self.config.max_chunk_tokens:
                        current = []
                        current_has_overlap = False

            current.append(blk)
            current_section = blk.heading_path

        emit_current(carry_overlap=False)

        # 4. Validate, deduplicate, and build strict `ChunkRecord`s
        skipped_dupes: list[SkippedChunkInfo] = []
        skipped_invalid: list[SkippedChunkInfo] = []
        warnings: list[str] = []
        seen_hashes: set[str] = set()
        valid_drafts: list[tuple[_DraftChunk, str, int]] = []

        for draft in drafts:
            cleaned = draft.text.strip()
            c_hash = compute_chunk_content_hash(cleaned)
            if not cleaned:
                skipped_invalid.append(
                    SkippedChunkInfo(
                        reason="empty",
                        content_hash=c_hash,
                        section_title=draft.section_title,
                        character_count=0,
                        detail="Empty or whitespace-only chunk rejected.",
                    )
                )
                continue

            if len(cleaned) < self.config.min_chunk_chars and len(drafts) > 1:
                skipped_invalid.append(
                    SkippedChunkInfo(
                        reason="too_short",
                        content_hash=c_hash,
                        section_title=draft.section_title,
                        character_count=len(cleaned),
                        detail=f"Chunk shorter than min_chunk_chars ({len(cleaned)} < {self.config.min_chunk_chars}).",
                    )
                )
                continue

            est_tokens = self.token_counter.count_tokens(cleaned)
            if est_tokens > self.config.max_chunk_tokens:
                skipped_invalid.append(
                    SkippedChunkInfo(
                        reason="exceeds_max_tokens",
                        content_hash=c_hash,
                        section_title=draft.section_title,
                        character_count=len(cleaned),
                        detail=f"Chunk exceeds max_chunk_tokens ({est_tokens} > {self.config.max_chunk_tokens}).",
                    )
                )
                continue

            if self.config.deduplicate_chunks and c_hash in seen_hashes:
                skipped_dupes.append(
                    SkippedChunkInfo(
                        reason="duplicate",
                        content_hash=c_hash,
                        section_title=draft.section_title,
                        character_count=len(cleaned),
                        detail="Duplicate chunk content hash skipped.",
                    )
                )
                continue

            seen_hashes.add(c_hash)
            valid_drafts.append((draft, c_hash, est_tokens))

        if document.extraction_warnings:
            warnings.extend(document.extraction_warnings)
        if skipped_dupes:
            warnings.append(f"Skipped {len(skipped_dupes)} duplicate chunk(s).")
        if skipped_invalid:
            warnings.append(f"Skipped {len(skipped_invalid)} invalid chunk(s).")
        if document.file_type == "pdf" and not document.pages:
            warnings.append("PDF page metadata unavailable; page_start/page_end left as None.")

        total_valid = len(valid_drafts)
        records: list[ChunkRecord] = []
        for idx, (draft, c_hash, est_tokens) in enumerate(valid_drafts):
            chunk_id = generate_deterministic_chunk_id(
                document_id=document.document_id,
                chunk_index=idx,
                content_hash=c_hash,
                section_title=draft.section_title,
            )
            page_ref_available = draft.page_start is not None and draft.page_end is not None
            records.append(
                ChunkRecord(
                    chunk_id=chunk_id,
                    document_id=document.document_id,
                    source_id=document.source_id,
                    source_reference=document.source_reference,
                    filename=document.filename,
                    file_type=document.file_type,
                    document_title=document.title,
                    section_title=draft.section_title,
                    heading_path=list(draft.heading_path),
                    page_start=draft.page_start,
                    page_end=draft.page_end,
                    chunk_index=idx,
                    total_chunks=total_valid,
                    chunk_text=draft.text.strip(),
                    character_count=len(draft.text.strip()),
                    estimated_token_count=est_tokens,
                    content_hash=c_hash,
                    ingestion_timestamp=document.ingestion_timestamp,
                    metadata={
                        "document_content_hash": document.content_hash,
                        "extraction_status": document.extraction_status,
                        "token_estimator": self.token_counter.name,
                        "has_code": draft.has_code,
                        "has_url_or_indicator": draft.has_url_or_indicator,
                        "overlap_applied": draft.overlap_applied,
                        "page_reference_status": "mapped" if page_ref_available else "unavailable",
                    },
                )
            )

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        logger.info(
            "chunked_document doc=%s chunks=%d dupes=%d invalid=%d elapsed_ms=%.2f",
            document.document_id,
            len(records),
            len(skipped_dupes),
            len(skipped_invalid),
            elapsed_ms,
        )

        return ChunkingResult(
            document_id=document.document_id,
            source_id=document.source_id,
            chunks=records,
            total_candidates=len(drafts),
            skipped_duplicates=skipped_dupes,
            skipped_invalid=skipped_invalid,
            warnings=warnings,
            token_estimator=self.token_counter.name,
            elapsed_ms=elapsed_ms,
        )

    def chunk_documents(self, documents: Iterable[IngestedDocument]) -> list[ChunkingResult]:
        """Process multiple `IngestedDocument` objects sequentially with bounded memory."""
        return [self.chunk_document(doc) for doc in documents]
