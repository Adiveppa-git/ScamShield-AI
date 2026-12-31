"""Reproducible, memory-efficient batch embedding generation pipeline (Task 10.7).

Reuses completed Task 10.4–10.6 services directly without duplicating logic:
    - Task 10.4: `DocumentIngestionService` (validation, NFC cleaning, hashing, safety)
    - Task 10.5: `DocumentChunker` (section-aware chunking, deterministic chunk IDs)
    - Task 10.6: `get_embedding_service()` (`BAAI/bge-small-en-v1.5`, ONNX CPU, 384-dim)

Output format (file-based; NO vector database in Task 10.7):
    - `vectors.npy`            — `float32` array of shape `(N, 384)`
    - `chunks_metadata.jsonl`  — 1:1 row-indexed JSONL metadata with `vector_index`
    - `manifest.json`          — reproducible generation manifest, checksums & stats

Scope invariants:
    - Does NOT modify Task 10.4, 10.5, or 10.6 core logic.
    - Does NOT install or configure ChromaDB / FAISS / Qdrant.
    - Does NOT alter MongoDB, ML detection models, or lexical RAG retrieval.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
import tracemalloc
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings, get_settings
from app.services.document_chunking import (
    ChunkingConfig,
    ChunkRecord,
    DocumentChunker,
    compute_chunk_content_hash,
)
from app.services.document_ingestion import (
    EXTENSION_TO_TYPE,
    DocumentIngestionError,
    DocumentIngestionService,
    IngestedDocument,
)
from app.services.embedding_service import (
    EmbeddingError,
    EmbeddingInferenceError,
    EmbeddingService,
    get_embedding_service,
)
from app.services.knowledge_loader import load_knowledge_base

logger = logging.getLogger("scamshield_ai.embedding_pipeline")

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_KNOWLEDGE_ROOT = BACKEND_DIR / "app" / "knowledge"
DEFAULT_OUTPUT_DIR = BACKEND_DIR / "artifacts" / "rag_embeddings"
MODEL_MAX_SEQUENCE_TOKENS = 512
SAFE_SPLIT_TARGET_TOKENS = 460
SAFE_SPLIT_OVERLAP_TOKENS = 40

ApprovedDomain = Literal[
    "cyber_fraud",
    "cybersecurity_extended",
    "cybersecurity_fundamentals",
    "scamshield_project",
    "general_technology",
]

DEFAULT_APPROVED_DOMAINS: tuple[ApprovedDomain, ...] = (
    "cyber_fraud",
    "cybersecurity_extended",
    "cybersecurity_fundamentals",
    "scamshield_project",
)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class EmbeddingPipelineError(Exception):
    """Base error raised by the Task 10.7 embedding generation pipeline."""


class ArtifactOverwriteError(EmbeddingPipelineError):
    """Raised when target output artifacts already exist and `overwrite=False`."""


class ArtifactVerificationError(EmbeddingPipelineError):
    """Raised when saved embedding artifacts fail integrity verification."""


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PreparedSourceDocument:
    """Single approved knowledge-base record prepared for Task 10.4 ingestion."""

    source_file: str
    domain: str
    filename: str
    source_id: str
    title: str
    source_reference: str | None
    content_bytes: bytes
    is_file_path: bool = False
    file_path: Path | None = None
    extra_metadata: dict[str, Any] | None = None


class GenerationConfig(BaseModel):
    """Configuration for a reproducible Task 10.7 embedding generation run."""

    model_config = ConfigDict(extra="forbid")

    output_dir: str = str(DEFAULT_OUTPUT_DIR)
    batch_size: int = Field(default=16, ge=1, le=256)
    max_model_tokens: int = Field(default=MODEL_MAX_SEQUENCE_TOKENS, ge=64, le=8192)
    split_target_tokens: int = Field(default=SAFE_SPLIT_TARGET_TOKENS, ge=32, le=4096)
    split_overlap_tokens: int = Field(default=SAFE_SPLIT_OVERLAP_TOKENS, ge=0, le=512)
    overwrite: bool = False
    approved_domains: list[ApprovedDomain] = Field(
        default_factory=lambda: list(DEFAULT_APPROVED_DOMAINS)
    )


class ProcessingErrorRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: Literal["discovery", "ingestion", "chunking", "tokenization", "embedding", "validation"]
    document_ref: str
    error_type: str
    message: str


class OversizedChunkRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_chunk_id: str
    document_id: str
    actual_token_count: int
    model_limit: int
    action: Literal["split_into_subchunks", "truncated_warning"]
    resulting_subchunks: int


class GenerationManifest(BaseModel):
    """Reproducible manifest describing a completed embedding generation artifact set."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0.0"
    generation_id: str
    created_at: str
    model_name: str
    model_repo: str | None
    model_revision: str | None
    device: str
    embedding_dimension: int
    vector_dtype: str = "float32"
    normalized: bool
    batch_size: int
    max_model_tokens: int
    approved_domains: list[str]
    source_files_discovered: list[str]
    source_files_excluded: list[str]
    total_documents_selected: int
    total_documents_ingested: int
    total_documents_failed: int
    total_chunks_generated: int
    total_chunks_embedded: int
    total_duplicates_skipped: int
    total_oversized_chunks: int
    total_invalid_vectors: int
    max_actual_chunk_tokens: int
    mean_actual_chunk_tokens: float
    oversized_chunks: list[OversizedChunkRecord] = Field(default_factory=list)
    errors: list[ProcessingErrorRecord] = Field(default_factory=list)
    vectors_file: str = "vectors.npy"
    metadata_file: str = "chunks_metadata.jsonl"
    vectors_sha256: str
    metadata_sha256: str
    elapsed_seconds: float
    peak_memory_kb: float


# ---------------------------------------------------------------------------
# Helpers: Hashing, Actual Tokenizer Inspection, Safe Splitting
# ---------------------------------------------------------------------------

def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _clone_untruncated_tokenizer(embedding_service: EmbeddingService) -> Any | None:
    """Clone the loaded ONNX tokenizer with truncation disabled (never mutates shared session)."""
    model = embedding_service.load_model()
    inner = getattr(model, "model", None)
    tok = getattr(inner, "tokenizer", None)
    if tok is None or not hasattr(tok, "to_str"):
        return None
    try:
        from tokenizers import Tokenizer

        cloned = Tokenizer.from_str(tok.to_str())
        if hasattr(cloned, "no_truncation"):
            cloned.no_truncation()
        if hasattr(cloned, "no_padding"):
            cloned.no_padding()
        return cloned
    except Exception:
        return None


def count_model_tokens(text: str, tokenizer: Any | None) -> int:
    """Measure exact model token count (falls back to word estimate only if tokenizer unavailable)."""
    if tokenizer is not None:
        return len(tokenizer.encode(text).ids)
    return max(1, math.ceil(len(text.split()) * 1.4))


def split_chunk_to_model_limit(
    chunk: ChunkRecord,
    *,
    tokenizer: Any | None,
    max_tokens: int,
    target_tokens: int,
    overlap_tokens: int,
) -> tuple[list[ChunkRecord], OversizedChunkRecord | None]:
    """Safely split a chunk exceeding `max_tokens` actual model tokens without losing text."""
    actual = count_model_tokens(chunk.chunk_text, tokenizer)
    if actual <= max_tokens:
        return [chunk], None

    words = chunk.chunk_text.split()
    sub_texts: list[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + max(20, target_tokens))
        # Grow/shrink `end` to stay strictly <= max_tokens while maximizing coverage
        while end > start + 1 and count_model_tokens(" ".join(words[start:end]), tokenizer) > max_tokens:
            end -= max(1, (end - start) // 6)
        candidate = " ".join(words[start:end]).strip()
        if candidate:
            sub_texts.append(candidate)
        if end >= len(words):
            break
        # Controlled word overlap without stalling progress
        next_start = max(start + 1, end - min(overlap_tokens, max(0, (end - start) // 2)))
        start = next_start

    if len(sub_texts) <= 1:
        # Extreme single-word fallback
        return [chunk], OversizedChunkRecord(
            original_chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            actual_token_count=actual,
            model_limit=max_tokens,
            action="truncated_warning",
            resulting_subchunks=1,
        )

    sub_records: list[ChunkRecord] = []
    for idx, sub_txt in enumerate(sub_texts):
        c_hash = compute_chunk_content_hash(sub_txt)
        sub_id = f"{chunk.chunk_id}_s{idx:02d}"
        meta = dict(chunk.metadata)
        meta["split_from_oversized_chunk"] = chunk.chunk_id
        meta["original_actual_tokens"] = actual
        meta["subchunk_index"] = idx
        meta["subchunk_total"] = len(sub_texts)
        sub_records.append(
            ChunkRecord(
                chunk_id=sub_id,
                document_id=chunk.document_id,
                source_id=chunk.source_id,
                source_reference=chunk.source_reference,
                filename=chunk.filename,
                file_type=chunk.file_type,
                document_title=chunk.document_title,
                section_title=chunk.section_title,
                heading_path=list(chunk.heading_path),
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                chunk_index=idx,
                total_chunks=len(sub_texts),
                chunk_text=sub_txt,
                character_count=len(sub_txt),
                estimated_token_count=count_model_tokens(sub_txt, tokenizer),
                content_hash=c_hash,
                ingestion_timestamp=chunk.ingestion_timestamp,
                metadata=meta,
            )
        )

    return sub_records, OversizedChunkRecord(
        original_chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        actual_token_count=actual,
        model_limit=max_tokens,
        action="split_into_subchunks",
        resulting_subchunks=len(sub_records),
    )


# ---------------------------------------------------------------------------
# Stage 1: Document Discovery (Supported Files & Curated JSON KB)
# ---------------------------------------------------------------------------

def discover_supported_files(
    directory: Path,
    *,
    recursive: bool = False,
) -> tuple[list[Path], list[str]]:
    """Discover supported `.pdf`/`.txt`/`.md` files safely while reporting skipped files."""
    if not directory.exists() or not directory.is_dir():
        raise EmbeddingPipelineError(f"Document directory does not exist: '{directory}'.")

    iterator: Iterable[Path] = directory.rglob("*") if recursive else directory.glob("*")
    selected: list[Path] = []
    excluded: list[str] = []
    for p in sorted(iterator, key=lambda x: str(x).lower()):
        if not p.is_file():
            continue
        if p.name.startswith(".") or p.suffix.lower() not in EXTENSION_TO_TYPE:
            excluded.append(str(p.relative_to(directory)))
            continue
        selected.append(p)
    return selected, excluded


def _render_list_section(heading: str, items: Sequence[str] | None) -> str:
    clean = [str(i).strip() for i in (items or []) if str(i).strip()]
    if not clean:
        return ""
    return f"## {heading}\n" + "\n".join(f"- {item}" for item in clean)


def discover_curated_knowledge_documents(
    *,
    knowledge_root: Path = DEFAULT_KNOWLEDGE_ROOT,
    approved_domains: Sequence[ApprovedDomain] = DEFAULT_APPROVED_DOMAINS,
) -> tuple[list[PreparedSourceDocument], list[str], list[str]]:
    """Build explicit inventory of curated JSON KB records formatted as Markdown for Task 10.4."""
    if not knowledge_root.exists() or not knowledge_root.is_dir():
        raise EmbeddingPipelineError(f"Knowledge base root does not exist: '{knowledge_root}'.")

    approved_set = set(approved_domains)
    discovered_files: list[str] = []
    excluded_files: list[str] = []

    for p in sorted(knowledge_root.rglob("*.json"), key=lambda x: str(x).lower()):
        rel = str(p.relative_to(knowledge_root)).replace("\\", "/")
        top_dir = rel.split("/", 1)[0]
        if top_dir in approved_set:
            discovered_files.append(rel)
        else:
            excluded_files.append(rel)

    prepared: list[PreparedSourceDocument] = []

    # 1. Domain: cyber_fraud (reuses validated load_knowledge_base())
    if "cyber_fraud" in approved_set:
        kb = load_knowledge_base()
        for cat in kb.categories:
            for sub in cat.subcategories:
                src_id = sub.source_ids[0] if sub.source_ids else "CYBER_FRAUD_KB"
                src_entry = kb.sources.get(src_id)
                src_url = src_entry.url if src_entry else None
                parts = [
                    f"# {cat.category_name}: {sub.subcategory_name}",
                    sub.definition,
                    f"## How It Works\n{sub.how_it_works}",
                    _render_list_section("Warning Signs", sub.warning_signs),
                    _render_list_section("Example", [sub.example] if sub.example else []),
                    _render_list_section("Prevention", sub.prevention_advice),
                    _render_list_section("What To Do If Affected", sub.what_to_do_if_affected),
                    _render_list_section("Evidence To Preserve", sub.evidence_to_preserve),
                    _render_list_section("Reporting Recommendations", sub.reporting_recommendations),
                ]
                md_text = "\n\n".join(p for p in parts if p).strip()
                prepared.append(
                    PreparedSourceDocument(
                        source_file=f"cyber_fraud/{cat.category_id}.json",
                        domain="cyber_fraud",
                        filename=f"{sub.subcategory_id}.md",
                        source_id=src_id,
                        title=f"{cat.category_name} — {sub.subcategory_name}",
                        source_reference=src_url,
                        content_bytes=md_text.encode("utf-8"),
                        extra_metadata={
                            "kb_domain": "cyber_fraud",
                            "category_id": cat.category_id,
                            "subcategory_id": sub.subcategory_id,
                            "severity": sub.severity_guidance,
                            "regions": list(sub.geographic_applicability),
                        },
                    )
                )

        for pb_id, pb in kb.playbooks.items():
            src_id = pb.source_ids[0] if pb.source_ids else "CYBER_FRAUD_KB"
            src_entry = kb.sources.get(src_id)
            parts = [
                f"# Incident Playbook: {pb.title}",
                f"Immediate priority: {pb.immediate_priority}",
                _render_list_section("Steps", pb.steps),
                _render_list_section("What To Secure", pb.what_to_secure),
                _render_list_section("What To Monitor", pb.what_to_monitor),
            ]
            prepared.append(
                PreparedSourceDocument(
                    source_file="cyber_fraud/incident_response.json",
                    domain="cyber_fraud",
                    filename=f"playbook_{pb_id}.md",
                    source_id=src_id,
                    title=f"Incident Playbook: {pb.title}",
                    source_reference=src_entry.url if src_entry else None,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "cyber_fraud", "playbook_id": pb_id, "severity": pb.urgency},
                )
            )

        for gl in kb.guidelines:
            src_id = gl.source_ids[0] if gl.source_ids else "CYBER_FRAUD_KB"
            src_entry = kb.sources.get(src_id)
            parts = [
                f"# Prevention Guideline: {gl.title}",
                f"Applies to: {gl.applies_to}",
                _render_list_section("Checklist", gl.checklist),
            ]
            prepared.append(
                PreparedSourceDocument(
                    source_file="cyber_fraud/prevention_guidelines.json",
                    domain="cyber_fraud",
                    filename=f"guideline_{gl.guideline_id}.md",
                    source_id=src_id,
                    title=f"Prevention Guideline: {gl.title}",
                    source_reference=src_entry.url if src_entry else None,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "cyber_fraud", "guideline_id": gl.guideline_id},
                )
            )

        for plat_id, plat in kb.platforms.items():
            parts = [
                f"# Platform Recovery Guide: {plat.platform_name}",
                plat.purpose,
                _render_list_section("Guidance", plat.guidance),
                _render_list_section("Recovery Steps", plat.recovery_steps),
                _render_list_section("Post-Recovery Steps", plat.post_recovery_steps),
            ]
            if plat.limitation_note:
                parts.append(f"## Limitations\n{plat.limitation_note}")
            prepared.append(
                PreparedSourceDocument(
                    source_file="cyber_fraud/reporting_resources.json",
                    domain="cyber_fraud",
                    filename=f"platform_{plat_id}.md",
                    source_id=f"PLATFORM_{plat_id.upper()}",
                    title=f"Platform Recovery Guide: {plat.platform_name}",
                    source_reference=plat.official_url or plat.help_url,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "cyber_fraud", "platform_id": plat_id},
                )
            )

        for reg_code, reg in kb.regions.items():
            src_id = reg.source_ids[0] if reg.source_ids else f"REGION_{reg_code}"
            parts = [
                f"# Regional Cybercrime Reporting: {reg.region_name}",
                f"Primary portal: {reg.primary_portal_name} ({reg.primary_portal_url})",
                _render_list_section("Guidance", reg.guidance),
            ]
            if reg.financial_fraud_helpline:
                note = reg.financial_helpline_note or ""
                parts.append(f"## Financial Fraud Helpline\nHelpline {reg.financial_fraud_helpline}: {note}".strip())
            prepared.append(
                PreparedSourceDocument(
                    source_file="cyber_fraud/reporting_resources.json",
                    domain="cyber_fraud",
                    filename=f"region_{reg_code.lower()}.md",
                    source_id=src_id,
                    title=f"Regional Reporting: {reg.region_name}",
                    source_reference=reg.primary_portal_url,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "cyber_fraud", "region_code": reg_code},
                )
            )

    # 2. Domain: cybersecurity_extended
    ext_dir = knowledge_root / "cybersecurity_extended"
    if "cybersecurity_extended" in approved_set and ext_dir.is_dir():
        for jf in sorted(ext_dir.glob("*.json")):
            data = json.loads(jf.read_text(encoding="utf-8"))
            for entry in data.get("entries", []):
                tid = entry.get("topic_id") or jf.stem
                title = entry.get("title") or tid
                parts = [
                    f"# {title}",
                    entry.get("definition") or "",
                    f"## How It Works\n{entry['how_it_works']}" if entry.get("how_it_works") else "",
                    f"## Example\n{entry['real_world_example']}" if entry.get("real_world_example") else "",
                    _render_list_section("Warning Signs", entry.get("warning_signs")),
                    _render_list_section("Prevention Steps", entry.get("prevention_steps")),
                    _render_list_section("Immediate Response", entry.get("immediate_response")),
                    _render_list_section("Recovery Guidance", entry.get("recovery_guidance")),
                ]
                prepared.append(
                    PreparedSourceDocument(
                        source_file=f"cybersecurity_extended/{jf.name}",
                        domain="cybersecurity_extended",
                        filename=f"{tid}.md",
                        source_id="CYBERSECURITY_EXTENDED_KB",
                        title=title,
                        source_reference=None,
                        content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                        extra_metadata={"kb_domain": "cybersecurity_extended", "topic_id": tid, "category": entry.get("category")},
                    )
                )

    # 3. Domain: cybersecurity_fundamentals
    fund_file = knowledge_root / "cybersecurity_fundamentals" / "fundamentals.json"
    if "cybersecurity_fundamentals" in approved_set and fund_file.is_file():
        data = json.loads(fund_file.read_text(encoding="utf-8"))
        for entry in data.get("entries", []):
            eid = entry.get("entry_id") or "fundamental"
            title = entry.get("title") or eid
            parts = [
                f"# {title}",
                entry.get("summary") or "",
                _render_list_section("Key Points", entry.get("key_points")),
            ]
            prepared.append(
                PreparedSourceDocument(
                    source_file="cybersecurity_fundamentals/fundamentals.json",
                    domain="cybersecurity_fundamentals",
                    filename=f"{eid}.md",
                    source_id="CYBERSECURITY_FUNDAMENTALS_KB",
                    title=title,
                    source_reference=None,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "cybersecurity_fundamentals", "entry_id": eid, "category": entry.get("category")},
                )
            )

    # 4. Domain: scamshield_project
    proj_dir = knowledge_root / "scamshield_project"
    if "scamshield_project" in approved_set and proj_dir.is_dir():
        for jf in sorted(proj_dir.glob("*.json")):
            data = json.loads(jf.read_text(encoding="utf-8"))
            for entry in data.get("entries", []):
                eid = entry.get("entry_id") or jf.stem
                title = entry.get("title") or eid
                parts = [
                    f"# ScamShield AI: {title}",
                    entry.get("description") or "",
                    entry.get("answer") or "",
                    _render_list_section("Limitations", entry.get("limitations")),
                ]
                prepared.append(
                    PreparedSourceDocument(
                        source_file=f"scamshield_project/{jf.name}",
                        domain="scamshield_project",
                        filename=f"{eid}.md",
                        source_id=f"PROJECT_{entry.get('domain', 'KB').upper()}",
                        title=f"ScamShield AI: {title}",
                        source_reference=None,
                        content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                        extra_metadata={
                            "kb_domain": "scamshield_project",
                            "entry_id": eid,
                            "verification_status": entry.get("verification_status"),
                        },
                    )
                )

    # 5. Optional: general_technology
    gen_file = knowledge_root / "general_technology" / "general_knowledge.json"
    if "general_technology" in approved_set and gen_file.is_file():
        data = json.loads(gen_file.read_text(encoding="utf-8"))
        for entry in data.get("entries", []):
            eid = entry.get("entry_id") or "general"
            title = entry.get("title") or eid
            parts = [f"# {title}", entry.get("summary") or ""]
            for sec in entry.get("sections", []):
                parts.append(_render_list_section(sec.get("heading", "Details"), sec.get("items")))
            if entry.get("takeaway"):
                parts.append(f"## Takeaway\n{entry['takeaway']}")
            prepared.append(
                PreparedSourceDocument(
                    source_file="general_technology/general_knowledge.json",
                    domain="general_technology",
                    filename=f"{eid}.md",
                    source_id="GENERAL_TECH_KB",
                    title=title,
                    source_reference=None,
                    content_bytes="\n\n".join(p for p in parts if p).encode("utf-8"),
                    extra_metadata={"kb_domain": "general_technology", "entry_id": eid},
                )
            )

    return prepared, discovered_files, excluded_files


# ---------------------------------------------------------------------------
# Stage 2–5: Batch Pipeline Execution & Artifact Verification
# ---------------------------------------------------------------------------

class EmbeddingGenerationPipeline:
    """Orchestrates Task 10.4 ingestion → Task 10.5 chunking → Task 10.6 embeddings."""

    def __init__(
        self,
        *,
        config: GenerationConfig | None = None,
        ingestion_service: DocumentIngestionService | None = None,
        chunker: DocumentChunker | None = None,
        embedding_service: EmbeddingService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.config = config or GenerationConfig(batch_size=self.settings.EMBEDDING_BATCH_SIZE)
        self.ingestion_service = ingestion_service or DocumentIngestionService()
        self.chunker = chunker or DocumentChunker(config=ChunkingConfig())
        self.embedding_service = embedding_service or get_embedding_service(settings=self.settings)

    def _validate_output_dir(self, out_dir: Path) -> None:
        manifest_path = out_dir / "manifest.json"
        vectors_path = out_dir / "vectors.npy"
        metadata_path = out_dir / "chunks_metadata.jsonl"
        if not self.config.overwrite and any(p.exists() for p in (manifest_path, vectors_path, metadata_path)):
            raise ArtifactOverwriteError(
                f"Embedding artifacts already exist in '{out_dir}'. Pass overwrite=True to regenerate explicitly."
            )
        out_dir.mkdir(parents=True, exist_ok=True)

    def _validate_vector(self, vec: np.ndarray, *, expected_dim: int, normalize: bool) -> None:
        if vec.dtype != np.float32:
            raise EmbeddingInferenceError(f"Expected float32 vector, got {vec.dtype}.")
        if vec.shape != (expected_dim,):
            raise EmbeddingInferenceError(f"Expected dimension {expected_dim}, got {vec.shape}.")
        if not np.all(np.isfinite(vec)):
            raise EmbeddingInferenceError("Vector contains NaN or Inf values.")
        norm = float(np.linalg.norm(vec))
        if norm <= 0.0:
            raise EmbeddingInferenceError("Vector has zero norm.")
        if normalize and not (0.99 <= norm <= 1.01):
            raise EmbeddingInferenceError(f"Expected unit-normalized vector, got norm={norm:.5f}.")

    def run_for_documents(
        self,
        prepared_docs: Sequence[PreparedSourceDocument],
        *,
        source_files_discovered: list[str] | None = None,
        source_files_excluded: list[str] | None = None,
        allowed_root: Path | None = None,
    ) -> GenerationManifest:
        """Execute ingestion → chunking → token check → batched embedding → verified persistence."""
        out_dir = Path(self.config.output_dir)
        self._validate_output_dir(out_dir)

        tracemalloc.start()
        t_start = time.perf_counter()

        errors: list[ProcessingErrorRecord] = []
        oversized_records: list[OversizedChunkRecord] = []
        total_ingested = 0
        total_failed = 0
        total_chunks_generated = 0
        total_duplicates_skipped = 0
        total_invalid_vectors = 0
        token_counts: list[int] = []

        seen_embed_keys: set[tuple[str, str, str]] = set()
        pending_chunks: list[ChunkRecord] = []
        vector_batches: list[np.ndarray] = []

        model_info = self.embedding_service.get_model_info()
        model_name = model_info["model_name"]
        model_rev = model_info["model_revision"] or "default"
        expected_dim = int(model_info["dimension"])
        normalize = bool(model_info["normalize"])

        # Load model once and clone untruncated tokenizer for exact length measurement
        self.embedding_service.load_model()
        tokenizer = _clone_untruncated_tokenizer(self.embedding_service)

        metadata_tmp = out_dir / "chunks_metadata.jsonl.tmp"
        vectors_tmp = out_dir / "vectors.npy.tmp"
        written_count = 0

        def flush_batch(meta_fh: Any, batch: list[ChunkRecord]) -> None:
            nonlocal written_count, total_invalid_vectors
            if not batch:
                return
            try:
                mat = self.embedding_service.embed_chunks(batch, batch_size=self.config.batch_size)
            except EmbeddingError as exc:
                for chk in batch:
                    total_invalid_vectors += 1
                    errors.append(
                        ProcessingErrorRecord(
                            stage="embedding",
                            document_ref=f"{chk.document_id}:{chk.chunk_id}",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        )
                    )
                return

            kept_vecs: list[np.ndarray] = []
            for chk, vec in zip(batch, mat):
                try:
                    self._validate_vector(vec, expected_dim=expected_dim, normalize=normalize)
                except EmbeddingInferenceError as exc:
                    total_invalid_vectors += 1
                    errors.append(
                        ProcessingErrorRecord(
                            stage="validation",
                            document_ref=f"{chk.document_id}:{chk.chunk_id}",
                            error_type=type(exc).__name__,
                            message=str(exc),
                        )
                    )
                    continue

                record = {
                    "vector_index": written_count,
                    "chunk_id": chk.chunk_id,
                    "document_id": chk.document_id,
                    "source_id": chk.source_id,
                    "source_reference": chk.source_reference,
                    "filename": chk.filename,
                    "file_type": chk.file_type,
                    "title": chk.document_title,
                    "section": chk.section_title,
                    "heading_path": list(chk.heading_path),
                    "page_start": chk.page_start,
                    "page_end": chk.page_end,
                    "chunk_index": chk.chunk_index,
                    "total_chunks": chk.total_chunks,
                    "chunk_text": chk.chunk_text,
                    "content_hash": chk.content_hash,
                    "created_at": chk.ingestion_timestamp,
                    "embedding_model_name": model_name,
                    "embedding_model_revision": model_rev,
                    "embedding_dimension": expected_dim,
                    "normalized": normalize,
                    "actual_token_count": count_model_tokens(chk.chunk_text, tokenizer),
                    "metadata": dict(chk.metadata),
                }
                meta_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                kept_vecs.append(vec)
                written_count += 1

            if kept_vecs:
                vector_batches.append(np.vstack(kept_vecs).astype(np.float32, copy=False))

        try:
            with metadata_tmp.open("w", encoding="utf-8") as meta_fh:
                for pdoc in prepared_docs:
                    # Stage A: Task 10.4 Ingestion
                    try:
                        if pdoc.is_file_path and pdoc.file_path is not None:
                            ingested: IngestedDocument = self.ingestion_service.ingest_file(
                                pdoc.file_path,
                                source_id=pdoc.source_id,
                                allowed_root=allowed_root,
                                source_reference=pdoc.source_reference,
                                title=pdoc.title,
                            )
                        else:
                            ingested = self.ingestion_service.ingest_bytes(
                                pdoc.content_bytes,
                                filename=pdoc.filename,
                                source_id=pdoc.source_id,
                                source_reference=pdoc.source_reference,
                                title=pdoc.title,
                            )
                        total_ingested += 1
                    except DocumentIngestionError as exc:
                        total_failed += 1
                        errors.append(
                            ProcessingErrorRecord(
                                stage="ingestion",
                                document_ref=f"{pdoc.source_file}:{pdoc.filename}",
                                error_type=type(exc).__name__,
                                message=str(exc),
                            )
                        )
                        continue

                    # Stage B: Task 10.5 Chunking
                    try:
                        chunk_res = self.chunker.chunk_document(ingested)
                    except Exception as exc:
                        total_failed += 1
                        errors.append(
                            ProcessingErrorRecord(
                                stage="chunking",
                                document_ref=f"{pdoc.source_file}:{ingested.document_id}",
                                error_type=type(exc).__name__,
                                message=str(exc),
                            )
                        )
                        continue

                    total_duplicates_skipped += len(chunk_res.skipped_duplicates)

                    # Stage C: Actual model-tokenizer length check & safe splitting
                    for chk in chunk_res.chunks:
                        if pdoc.extra_metadata:
                            merged_meta = dict(chk.metadata)
                            merged_meta.update(pdoc.extra_metadata)
                            chk = chk.model_copy(update={"metadata": merged_meta})

                        split_chunks, oversized = split_chunk_to_model_limit(
                            chk,
                            tokenizer=tokenizer,
                            max_tokens=self.config.max_model_tokens,
                            target_tokens=self.config.split_target_tokens,
                            overlap_tokens=self.config.split_overlap_tokens,
                        )
                        if oversized is not None:
                            oversized_records.append(oversized)

                        for sc in split_chunks:
                            total_chunks_generated += 1
                            dedup_key = (sc.content_hash, model_name, model_rev)
                            if dedup_key in seen_embed_keys:
                                total_duplicates_skipped += 1
                                continue
                            seen_embed_keys.add(dedup_key)
                            token_counts.append(count_model_tokens(sc.chunk_text, tokenizer))
                            pending_chunks.append(sc)
                            if len(pending_chunks) >= self.config.batch_size:
                                flush_batch(meta_fh, pending_chunks)
                                pending_chunks = []

                if pending_chunks:
                    flush_batch(meta_fh, pending_chunks)

            final_matrix = (
                np.vstack(vector_batches).astype(np.float32, copy=False)
                if vector_batches
                else np.zeros((0, expected_dim), dtype=np.float32)
            )
            with vectors_tmp.open("wb") as vfh:
                np.save(vfh, final_matrix)

            vectors_path = out_dir / "vectors.npy"
            metadata_path = out_dir / "chunks_metadata.jsonl"
            manifest_path = out_dir / "manifest.json"

            vectors_tmp.replace(vectors_path)
            metadata_tmp.replace(metadata_path)
        except Exception:
            if metadata_tmp.exists():
                metadata_tmp.unlink(missing_ok=True)
            if vectors_tmp.exists():
                vectors_tmp.unlink(missing_ok=True)
            tracemalloc.stop()
            raise

        elapsed_s = round(time.perf_counter() - t_start, 3)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        vec_sha = _sha256_file(vectors_path)
        meta_sha = _sha256_file(metadata_path)
        gen_id = f"embgen_{hashlib.sha256(f'{model_name}|{model_rev}|{vec_sha}'.encode('utf-8')).hexdigest()[:16]}"

        manifest = GenerationManifest(
            generation_id=gen_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            model_name=model_name,
            model_repo=model_info["model_repo"],
            model_revision=model_rev,
            device=model_info["device"],
            embedding_dimension=expected_dim,
            vector_dtype="float32",
            normalized=normalize,
            batch_size=self.config.batch_size,
            max_model_tokens=self.config.max_model_tokens,
            approved_domains=list(self.config.approved_domains),
            source_files_discovered=list(source_files_discovered or []),
            source_files_excluded=list(source_files_excluded or []),
            total_documents_selected=len(prepared_docs),
            total_documents_ingested=total_ingested,
            total_documents_failed=total_failed,
            total_chunks_generated=total_chunks_generated,
            total_chunks_embedded=written_count,
            total_duplicates_skipped=total_duplicates_skipped,
            total_oversized_chunks=len(oversized_records),
            total_invalid_vectors=total_invalid_vectors,
            max_actual_chunk_tokens=max(token_counts) if token_counts else 0,
            mean_actual_chunk_tokens=round(sum(token_counts) / len(token_counts), 2) if token_counts else 0.0,
            oversized_chunks=oversized_records,
            errors=errors,
            vectors_sha256=vec_sha,
            metadata_sha256=meta_sha,
            elapsed_seconds=elapsed_s,
            peak_memory_kb=round(peak_bytes / 1024.0, 1),
        )
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

        logger.info(
            "embedding_generation_complete gen_id=%s docs=%d chunks=%d embedded=%d dupes=%d oversized=%d elapsed_s=%.2f",
            gen_id,
            total_ingested,
            total_chunks_generated,
            written_count,
            total_duplicates_skipped,
            len(oversized_records),
            elapsed_s,
        )
        return manifest

    def run_knowledge_base(self, *, knowledge_root: Path = DEFAULT_KNOWLEDGE_ROOT) -> GenerationManifest:
        """Run full reproducible embedding generation across approved curated KB domains."""
        prepared, discovered, excluded = discover_curated_knowledge_documents(
            knowledge_root=knowledge_root,
            approved_domains=self.config.approved_domains,
        )
        return self.run_for_documents(
            prepared,
            source_files_discovered=discovered,
            source_files_excluded=excluded,
        )


def verify_embedding_artifacts(output_dir: Path | str) -> dict[str, Any]:
    """Verify checksums, vector shape/dtype/finiteness/normalization, and JSONL alignment."""
    base = Path(output_dir)
    manifest_path = base / "manifest.json"
    if not manifest_path.is_file():
        raise ArtifactVerificationError(f"Missing manifest.json in '{base}'.")

    manifest = GenerationManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    vectors_path = base / manifest.vectors_file
    metadata_path = base / manifest.metadata_file
    if not vectors_path.is_file() or not metadata_path.is_file():
        raise ArtifactVerificationError("Missing vectors.npy or chunks_metadata.jsonl.")

    if _sha256_file(vectors_path) != manifest.vectors_sha256:
        raise ArtifactVerificationError("vectors.npy SHA-256 checksum mismatch.")
    if _sha256_file(metadata_path) != manifest.metadata_sha256:
        raise ArtifactVerificationError("chunks_metadata.jsonl SHA-256 checksum mismatch.")

    mat = np.load(vectors_path)
    if mat.dtype != np.float32:
        raise ArtifactVerificationError(f"Expected float32 vectors, got {mat.dtype}.")
    if mat.shape != (manifest.total_chunks_embedded, manifest.embedding_dimension):
        raise ArtifactVerificationError(
            f"Shape mismatch: {mat.shape} != ({manifest.total_chunks_embedded}, {manifest.embedding_dimension})."
        )
    if mat.size > 0 and not np.all(np.isfinite(mat)):
        raise ArtifactVerificationError("Saved vectors contain NaN/Inf values.")
    if manifest.normalized and mat.shape[0] > 0:
        norms = np.linalg.norm(mat, axis=1)
        if not np.all((norms >= 0.99) & (norms <= 1.01)):
            raise ArtifactVerificationError("Saved vectors violate unit-norm expectation.")

    lines = [ln for ln in metadata_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) != manifest.total_chunks_embedded:
        raise ArtifactVerificationError("Metadata JSONL row count does not match vector count.")
    seen_ids: set[str] = set()
    for expected_idx, line in enumerate(lines):
        row = json.loads(line)
        if row.get("vector_index") != expected_idx:
            raise ArtifactVerificationError(f"Non-contiguous vector_index at row {expected_idx}.")
        cid = row.get("chunk_id")
        if not cid or cid in seen_ids:
            raise ArtifactVerificationError(f"Missing or duplicate chunk_id at row {expected_idx}.")
        seen_ids.add(cid)

    return {
        "valid": True,
        "generation_id": manifest.generation_id,
        "vectors_shape": list(mat.shape),
        "vector_dtype": str(mat.dtype),
        "metadata_rows": len(lines),
        "model_name": manifest.model_name,
        "model_revision": manifest.model_revision,
        "vectors_sha256": manifest.vectors_sha256,
    }
