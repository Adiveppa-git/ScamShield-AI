"""Safe document ingestion and text extraction pipeline for ScamShield AI (Task 10.4).

Pipeline stages:
    Document Input
      → File Validation & Security (filename, path traversal, size, empty)
      → File Type Verification (extension allowlist, MIME, magic-byte/binary sniffing)
      → Text Extraction (extensible registry: PDF via pypdf, TXT, Markdown)
      → Text Cleaning & Normalization (Unicode NFC, whitespace, control chars)
      → Content Validation (size limits, OCR-required & low-quality checks, injection scan)
      → Normalized `IngestedDocument` Record (ready for Task 10.5 chunking)

Security & scope invariants:
    - Never executes document contents and treats all extracted text as untrusted data.
    - Never trusts file extensions alone; verifies magic bytes / binary indicators.
    - Does NOT modify or replace curated JSON knowledge loading (`knowledge_loader.py`).
    - Does NOT perform chunking (Task 10.5), embeddings (Tasks 10.6–10.7), or
      vector storage (Tasks 10.8–10.9).
    - Reuses `validate_safe_https_url` from `knowledge_loader.py` and
      `detect_prompt_injection` from `assistant_security.py`.
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader
from pypdf.errors import EmptyFileError, FileNotDecryptedError, PdfReadError, PdfStreamError

from app.services.assistant_security import detect_prompt_injection
from app.services.knowledge_loader import load_knowledge_base, validate_safe_https_url

logger = logging.getLogger("scamshield_ai.ingestion")

SupportedFileType = Literal["pdf", "txt", "md"]
ExtractionStatus = Literal["success", "partial", "ocr_required"]

DEFAULT_MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 25 MiB
DEFAULT_MAX_EXTRACTED_CHARS = 2_000_000         # 2M chars
DEFAULT_MAX_PDF_PAGES = 500
DEFAULT_MIN_MEANINGFUL_CHARS = 20

EXTENSION_TO_TYPE: dict[str, SupportedFileType] = {
    ".pdf": "pdf",
    ".txt": "txt",
    ".md": "md",
    ".markdown": "md",
}

ALLOWED_MIME_TYPES: dict[SupportedFileType, frozenset[str]] = {
    "pdf": frozenset({"application/pdf", "application/x-pdf"}),
    "txt": frozenset({"text/plain"}),
    "md": frozenset({"text/markdown", "text/x-markdown", "text/plain"}),
}

_WINDOWS_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
})

# Known non-text binary file signatures rejected for TXT/MD ingestion
_BINARY_SIGNATURES: tuple[bytes, ...] = (
    b"%PDF-",
    b"PK\x03\x04",
    b"PK\x05\x06",
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
    b"MZ",
    b"\x7fELF",
    b"\x1f\x8b",
    b"Rar!\x1a\x07",
)

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MULTI_BLANK_LINES_RE = re.compile(r"\n{3,}")
_MD_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_MD_HR_RE = re.compile(r"^\s*(?:[-*_]\s*){3,}$")
_MD_FENCE_RE = re.compile(r"^\s*```")
_MD_BOLD_ITALIC_RE = re.compile(r"(\*\*\*|___)(.+?)\1")
_MD_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_MD_STRIKE_RE = re.compile(r"~~(.+?)~~")
_CP1252_UNDEFINED = frozenset({0x81, 0x8D, 0x8F, 0x90, 0x9D})


# ---------------------------------------------------------------------------
# Typed Exceptions
# ---------------------------------------------------------------------------

class DocumentIngestionError(Exception):
    """Base safe exception raised when a document cannot be ingested."""


class DocumentValidationError(DocumentIngestionError):
    """Raised on invalid filename, path traversal, or malformed metadata."""


class UnsupportedDocumentFormatError(DocumentIngestionError):
    """Raised when extension, MIME type, or sniffed content is unsupported."""


class DocumentEmptyError(DocumentIngestionError):
    """Raised when input file has zero bytes or no content."""


class DocumentTooLargeError(DocumentIngestionError):
    """Raised when file size, page count, or extracted text exceeds limits."""


class DocumentCorruptedError(DocumentIngestionError):
    """Raised when a PDF or document structure is corrupted or unreadable."""


class DocumentEncryptedError(DocumentIngestionError):
    """Raised when an encrypted/password-protected PDF is supplied."""


class DocumentEncodingError(DocumentIngestionError):
    """Raised when a text/markdown file cannot be decoded safely."""


# ---------------------------------------------------------------------------
# Configuration & Output Models
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class IngestionConfig:
    """Bounded limits and safety options for document ingestion."""

    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES
    max_extracted_chars: int = DEFAULT_MAX_EXTRACTED_CHARS
    max_pdf_pages: int = DEFAULT_MAX_PDF_PAGES
    min_meaningful_chars: int = DEFAULT_MIN_MEANINGFUL_CHARS
    allow_encoding_fallback: bool = True
    verify_source_id: bool = False


class PageContent(BaseModel):
    """Single extracted PDF page preserving 1-indexed page boundary metadata."""

    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(..., ge=1)
    text: str
    character_count: int = Field(..., ge=0)


class ExtractedLink(BaseModel):
    """Verified safe HTTPS link extracted from Markdown source content."""

    model_config = ConfigDict(extra="forbid")

    label: str
    url: str = Field(..., pattern=r"^https://")


class IngestedDocument(BaseModel):
    """Normalized document record ready for Task 10.5 chunking & metadata."""

    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(..., min_length=6)
    source_id: str = Field(..., min_length=2)
    filename: str = Field(..., min_length=1)
    file_type: SupportedFileType
    title: str = Field(..., min_length=1)
    extracted_text: str
    page_count: int | None = Field(default=None, ge=0)
    pages: list[PageContent] = Field(default_factory=list)
    extracted_links: list[ExtractedLink] = Field(default_factory=list)
    character_count: int = Field(..., ge=0)
    word_count: int = Field(..., ge=0)
    ingestion_timestamp: str
    extraction_status: ExtractionStatus
    content_hash: str = Field(..., pattern=r"^[a-f0-9]{64}$")
    source_reference: str | None = None
    extraction_warnings: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 1 & 2: Validation & File-Type Verification
# ---------------------------------------------------------------------------

def validate_filename(raw_filename: str) -> str:
    """Validate and return a safe basename without path traversal or control chars."""
    if not isinstance(raw_filename, str):
        raise DocumentValidationError("Filename must be a string.")
    if not raw_filename or not raw_filename.strip():
        raise DocumentValidationError("Filename must not be empty.")
    if "\x00" in raw_filename or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_filename):
        raise DocumentValidationError("Filename contains invalid control characters.")

    # Reject directory traversal or path separators explicitly
    if "/" in raw_filename or "\\" in raw_filename or ".." in Path(raw_filename).parts:
        raise DocumentValidationError("Filename must not contain path separators or traversal segments.")

    if raw_filename in {".", ".."} or raw_filename.endswith(".") or raw_filename.endswith(" "):
        raise DocumentValidationError("Filename is invalid.")

    cleaned = raw_filename.strip()
    if cleaned in {".", ".."} or cleaned.endswith("."):
        raise DocumentValidationError("Filename is invalid.")

    stem = Path(cleaned).stem.upper()
    if stem in _WINDOWS_RESERVED_NAMES:
        raise DocumentValidationError("Filename uses a reserved system name.")

    ext = Path(cleaned).suffix.lower()
    if ext not in EXTENSION_TO_TYPE:
        supported = ", ".join(sorted(EXTENSION_TO_TYPE.keys()))
        raise UnsupportedDocumentFormatError(
            f"Unsupported file extension '{ext or '(none)'}'. Supported: {supported}."
        )
    return cleaned


def resolve_safe_path(path: Path | str, *, allowed_root: Path | None = None) -> Path:
    """Resolve a document path safely, optionally confining it inside `allowed_root`."""
    raw = str(path or "").strip()
    if not raw or "\x00" in raw:
        raise DocumentValidationError("Document path is empty or contains invalid characters.")

    candidate = Path(raw)
    if ".." in candidate.parts:
        raise DocumentValidationError("Path traversal segments ('..') are not allowed.")

    resolved = candidate.resolve(strict=False)
    if allowed_root is not None:
        root_resolved = allowed_root.resolve(strict=False)
        try:
            resolved.relative_to(root_resolved)
        except ValueError:
            raise DocumentValidationError("Document path escapes the allowed directory.") from None

    if not resolved.exists():
        raise DocumentValidationError(f"Document not found: '{candidate.name}'.")
    if not resolved.is_file():
        raise DocumentValidationError("Document path must point to a regular file.")
    return resolved


def validate_file_bytes(data: bytes, *, config: IngestionConfig) -> None:
    """Check non-empty bytes and enforce configured file-size limit."""
    if not isinstance(data, (bytes, bytearray)):
        raise DocumentValidationError("Document content must be bytes.")
    if len(data) == 0:
        raise DocumentEmptyError("Document file is empty (0 bytes).")
    if len(data) > config.max_file_size_bytes:
        raise DocumentTooLargeError(
            f"Document exceeds maximum allowed size ({config.max_file_size_bytes} bytes)."
        )


def verify_file_type(
    filename: str,
    data: bytes,
    *,
    mime_type: str | None = None,
) -> SupportedFileType:
    """Verify file type using extension, optional MIME type, and content sniffing."""
    ext = Path(filename).suffix.lower()
    file_type = EXTENSION_TO_TYPE.get(ext)
    if file_type is None:
        raise UnsupportedDocumentFormatError(f"Unsupported file extension '{ext}'.")

    if mime_type is not None and mime_type.strip():
        normalized_mime = mime_type.split(";", 1)[0].strip().lower()
        allowed = ALLOWED_MIME_TYPES[file_type]
        if normalized_mime not in allowed:
            raise UnsupportedDocumentFormatError(
                f"MIME type '{normalized_mime}' does not match expected format '{file_type}'."
            )

    head = data[:1024]
    if file_type == "pdf":
        # Per PDF spec, %PDF- header must appear within the first 1024 bytes.
        if b"%PDF-" not in head:
            raise UnsupportedDocumentFormatError(
                "File content does not match a valid PDF header (%PDF-)."
            )
    else:
        # Reject known binary signatures disguised as .txt/.md
        for sig in _BINARY_SIGNATURES:
            if head.startswith(sig):
                raise UnsupportedDocumentFormatError(
                    f"Binary file content detected for '{file_type}' document."
                )
        # Reject raw null bytes unless the file starts with a UTF-16 BOM
        has_utf16_bom = head.startswith((b"\xff\xfe", b"\xfe\xff"))
        if not has_utf16_bom and b"\x00" in data[:8192]:
            raise UnsupportedDocumentFormatError(
                f"Binary null bytes detected in '{file_type}' document."
            )

    return file_type


def validate_source_metadata(
    source_id: str,
    source_reference: str | None,
    *,
    config: IngestionConfig,
) -> tuple[str, str | None]:
    """Validate source attribution metadata without breaking synthetic/offline use."""
    cleaned_id = (source_id or "").strip()
    if len(cleaned_id) < 2:
        raise DocumentValidationError("source_id must be at least 2 characters.")
    if re.search(r"[\x00-\x1f\x7f<>]", cleaned_id):
        raise DocumentValidationError("source_id contains invalid characters.")

    if config.verify_source_id:
        kb = load_knowledge_base()
        if cleaned_id not in kb.sources:
            raise DocumentValidationError(
                f"Unknown source_id '{cleaned_id}' (not registered in reporting_resources.json)."
            )

    cleaned_ref: str | None = None
    if source_reference is not None and source_reference.strip():
        ref = source_reference.strip()
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", ref):
            # Any URL-like reference must be safe HTTPS only
            try:
                cleaned_ref = validate_safe_https_url(ref)
            except ValueError as exc:
                raise DocumentValidationError(str(exc)) from None
        else:
            if re.search(r"[\x00-\x1f\x7f]", ref):
                raise DocumentValidationError("source_reference contains invalid control characters.")
            cleaned_ref = ref[:500]

    return cleaned_id, cleaned_ref


# ---------------------------------------------------------------------------
# Stage 4: Text Cleaning & Normalization
# ---------------------------------------------------------------------------

def clean_and_normalize_text(raw_text: str) -> str:
    """Normalize Unicode, line endings, whitespace & control chars without altering meaning."""
    if not raw_text:
        return ""
    text = unicodedata.normalize("NFC", raw_text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHARS_RE.sub("", text)

    lines: list[str] = []
    in_code_fence = False
    for line in text.split("\n"):
        if _MD_FENCE_RE.match(line):
            in_code_fence = not in_code_fence
            lines.append(line.strip())
            continue
        if in_code_fence:
            # Preserve indentation inside code/command blocks
            lines.append(line.rstrip())
        else:
            # Normalize repeated horizontal spaces in prose while preserving URLs & tokens
            collapsed = re.sub(r"[ \t]+", " ", line).strip()
            lines.append(collapsed)

    joined = "\n".join(lines)
    joined = _MULTI_BLANK_LINES_RE.sub("\n\n", joined)
    return joined.strip()


def _decode_text_bytes(data: bytes, *, allow_fallback: bool) -> tuple[str, list[str]]:
    """Decode TXT/MD bytes safely using UTF-8 first, then narrow validated fallbacks."""
    warnings: list[str] = []

    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            decoded = data.decode("utf-16")
            warnings.append("Decoded using UTF-16 BOM.")
            return decoded, warnings
        except UnicodeDecodeError as exc:
            raise DocumentEncodingError("Invalid UTF-16 encoded text document.") from exc

    if data.startswith(b"\xef\xbb\xbf"):
        try:
            decoded = data.decode("utf-8-sig")
            return decoded, warnings
        except UnicodeDecodeError as exc:
            raise DocumentEncodingError("Invalid UTF-8 BOM encoded text document.") from exc

    try:
        return data.decode("utf-8"), warnings
    except UnicodeDecodeError:
        if not allow_fallback:
            raise DocumentEncodingError("Document is not valid UTF-8.") from None

    # Narrow Windows-1252 fallback: reject undefined bytes or binary-looking output
    if any(b in _CP1252_UNDEFINED for b in data):
        raise DocumentEncodingError("Document contains invalid byte sequences for UTF-8 or Windows-1252.")

    try:
        candidate = data.decode("cp1252")
    except UnicodeDecodeError:
        raise DocumentEncodingError("Unable to decode document text safely.") from None

    printable_count = sum(1 for ch in candidate if ch.isprintable() or ch in "\r\n\t")
    if candidate and (printable_count / len(candidate)) < 0.90:
        raise DocumentEncodingError("Decoded document contains excessive non-printable characters.")

    warnings.append("Invalid UTF-8 detected; decoded using Windows-1252 fallback.")
    return candidate, warnings


# ---------------------------------------------------------------------------
# Stage 3: Format-Specific Extractors (Extensible Registry)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RawExtractionOutput:
    """Intermediate extractor output prior to final normalization & validation."""

    text: str
    title: str | None = None
    page_count: int | None = None
    pages: tuple[PageContent, ...] = ()
    extracted_links: tuple[ExtractedLink, ...] = ()
    warnings: tuple[str, ...] = ()


class DocumentExtractor(Protocol):
    """Extensible extractor contract (future DOCX/HTML extractors implement this)."""

    file_type: SupportedFileType

    def extract(self, data: bytes, *, filename: str, config: IngestionConfig) -> RawExtractionOutput: ...


class PDFExtractor:
    """Page-by-page PDF text extractor built on lightweight pure-Python `pypdf`."""

    file_type: SupportedFileType = "pdf"

    def extract(self, data: bytes, *, filename: str, config: IngestionConfig) -> RawExtractionOutput:
        try:
            reader = PdfReader(io.BytesIO(data), strict=False)
        except EmptyFileError:
            raise DocumentEmptyError("PDF file is empty or has no readable stream.") from None
        except (PdfReadError, PdfStreamError, ValueError, TypeError, OSError) as exc:
            raise DocumentCorruptedError(f"PDF could not be parsed ({type(exc).__name__}).") from None

        if reader.is_encrypted:
            raise DocumentEncryptedError("PDF is encrypted or password-protected and cannot be ingested.")

        try:
            page_count = len(reader.pages)
        except (PdfReadError, PdfStreamError, FileNotDecryptedError, ValueError, KeyError) as exc:
            raise DocumentCorruptedError(f"PDF page tree is corrupted ({type(exc).__name__}).") from None

        if page_count == 0:
            raise DocumentCorruptedError("PDF contains zero pages.")
        if page_count > config.max_pdf_pages:
            raise DocumentTooLargeError(
                f"PDF exceeds maximum allowed page count ({page_count} > {config.max_pdf_pages})."
            )

        warnings: list[str] = []
        pages: list[PageContent] = []
        total_chars = 0
        blank_pages = 0

        for idx, page in enumerate(reader.pages, start=1):
            try:
                raw_page_text = page.extract_text() or ""
            except FileNotDecryptedError:
                raise DocumentEncryptedError("PDF page content is encrypted.") from None
            except Exception as exc:
                warnings.append(f"Page {idx} extraction failed ({type(exc).__name__}).")
                pages.append(PageContent(page_number=idx, text="", character_count=0))
                blank_pages += 1
                continue

            cleaned_page = clean_and_normalize_text(raw_page_text)
            if not cleaned_page:
                blank_pages += 1
            total_chars += len(cleaned_page)
            if total_chars > config.max_extracted_chars:
                raise DocumentTooLargeError(
                    f"Extracted PDF text exceeds maximum limit ({config.max_extracted_chars} characters)."
                )
            pages.append(
                PageContent(
                    page_number=idx,
                    text=cleaned_page,
                    character_count=len(cleaned_page),
                )
            )

        if blank_pages > 0 and blank_pages < page_count:
            warnings.append(f"{blank_pages} of {page_count} PDF page(s) contained no selectable text.")

        title: str | None = None
        try:
            meta_title = getattr(reader.metadata, "title", None) if reader.metadata else None
            if isinstance(meta_title, str) and meta_title.strip():
                title = clean_and_normalize_text(meta_title)[:200] or None
        except Exception:
            title = None

        joined_text = "\n\n".join(p.text for p in pages if p.text)
        return RawExtractionOutput(
            text=joined_text,
            title=title,
            page_count=page_count,
            pages=tuple(pages),
            warnings=tuple(warnings),
        )


class TextExtractor:
    """Plain-text (.txt) extractor with encoding verification and line normalization."""

    file_type: SupportedFileType = "txt"

    def extract(self, data: bytes, *, filename: str, config: IngestionConfig) -> RawExtractionOutput:
        decoded, warnings = _decode_text_bytes(data, allow_fallback=config.allow_encoding_fallback)
        if len(decoded) > config.max_extracted_chars:
            raise DocumentTooLargeError(
                f"Text document exceeds maximum limit ({config.max_extracted_chars} characters)."
            )
        return RawExtractionOutput(text=decoded, warnings=tuple(warnings))


class MarkdownExtractor:
    """Markdown (.md) extractor preserving headings, structure, code, and safe HTTPS links."""

    file_type: SupportedFileType = "md"

    def extract(self, data: bytes, *, filename: str, config: IngestionConfig) -> RawExtractionOutput:
        decoded, warnings = _decode_text_bytes(data, allow_fallback=config.allow_encoding_fallback)
        if len(decoded) > config.max_extracted_chars:
            raise DocumentTooLargeError(
                f"Markdown document exceeds maximum limit ({config.max_extracted_chars} characters)."
            )

        # Remove HTML comments safely while preserving visible structure
        text = _MD_COMMENT_RE.sub("", decoded)
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        extracted_links: list[ExtractedLink] = []
        seen_urls: set[str] = set()
        unsafe_links_dropped = 0
        title: str | None = None
        output_lines: list[str] = []
        in_code_fence = False

        def _capture_link(label: str, raw_url: str) -> str:
            nonlocal unsafe_links_dropped
            clean_label = label.strip() or raw_url.strip()
            try:
                safe_url = validate_safe_https_url(raw_url)
            except ValueError:
                unsafe_links_dropped += 1
                return clean_label
            if safe_url not in seen_urls:
                seen_urls.add(safe_url)
                extracted_links.append(ExtractedLink(label=clean_label[:160], url=safe_url))
            return f"{clean_label} ({safe_url})"

        for raw_line in text.split("\n"):
            if _MD_FENCE_RE.match(raw_line):
                in_code_fence = not in_code_fence
                output_lines.append(raw_line.strip())
                continue

            if in_code_fence:
                output_lines.append(raw_line.rstrip())
                continue

            if _MD_HR_RE.match(raw_line):
                continue

            heading_match = _MD_HEADING_RE.match(raw_line)
            if heading_match:
                heading_text = heading_match.group(2).strip()
                heading_text = _MD_LINK_RE.sub(lambda m: _capture_link(m.group(1), m.group(2)), heading_text)
                heading_text = _MD_BOLD_ITALIC_RE.sub(r"\2", heading_text)
                heading_text = _MD_BOLD_RE.sub(r"\2", heading_text)
                if title is None and heading_text:
                    title = heading_text[:200]
                output_lines.append(f"{heading_match.group(1)} {heading_text}")
                continue

            # Replace Markdown images with alt text (drop raw image links)
            line = _MD_IMAGE_RE.sub(lambda m: m.group(1).strip(), raw_line)
            # Preserve safe HTTPS links inline as `Label (https://...)`
            line = _MD_LINK_RE.sub(lambda m: _capture_link(m.group(1), m.group(2)), line)
            # Remove decorative bold/italic/strike wrappers while keeping prose intact
            line = _MD_BOLD_ITALIC_RE.sub(r"\2", line)
            line = _MD_BOLD_RE.sub(r"\2", line)
            line = _MD_STRIKE_RE.sub(r"\1", line)
            output_lines.append(line)

        if unsafe_links_dropped > 0:
            warnings.append(
                f"Dropped {unsafe_links_dropped} non-HTTPS or unsafe link reference(s) from Markdown."
            )

        return RawExtractionOutput(
            text="\n".join(output_lines),
            title=title,
            extracted_links=tuple(extracted_links),
            warnings=tuple(warnings),
        )


def _default_extractors() -> dict[SupportedFileType, DocumentExtractor]:
    return {
        "pdf": PDFExtractor(),
        "txt": TextExtractor(),
        "md": MarkdownExtractor(),
    }


def _derive_title(filename: str, extracted_title: str | None, cleaned_text: str) -> str:
    if extracted_title:
        return extracted_title
    for line in cleaned_text.split("\n"):
        stripped = line.lstrip("# ").strip()
        if len(stripped) >= 3:
            return stripped[:160]
    return Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Untitled Document"


def compute_content_hash(normalized_text: str) -> str:
    """Compute deterministic SHA-256 hex digest of normalized document text."""
    return hashlib.sha256((normalized_text or "").encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Stage 5 & 6: Orchestrated Ingestion Service
# ---------------------------------------------------------------------------

class DocumentIngestionService:
    """Explicit, controlled document ingestion pipeline (Task 10.4).

    Never automatically ingests arbitrary files into the production knowledge base.
    """

    def __init__(
        self,
        *,
        config: IngestionConfig | None = None,
        extractors: dict[SupportedFileType, DocumentExtractor] | None = None,
    ) -> None:
        self.config = config or IngestionConfig()
        self._extractors: dict[SupportedFileType, DocumentExtractor] = (
            dict(extractors) if extractors is not None else _default_extractors()
        )

    def register_extractor(self, extractor: DocumentExtractor) -> None:
        """Extension hook for future formats (e.g., DOCX, HTML)."""
        self._extractors[extractor.file_type] = extractor

    def ingest_bytes(
        self,
        data: bytes,
        *,
        filename: str,
        source_id: str,
        mime_type: str | None = None,
        source_reference: str | None = None,
        title: str | None = None,
    ) -> IngestedDocument:
        """Validate, verify, extract, clean, and normalize a document from raw bytes."""
        safe_name = validate_filename(filename)
        clean_source_id, clean_source_ref = validate_source_metadata(
            source_id, source_reference, config=self.config
        )
        validate_file_bytes(data, config=self.config)
        file_type = verify_file_type(safe_name, data, mime_type=mime_type)

        extractor = self._extractors.get(file_type)
        if extractor is None:
            raise UnsupportedDocumentFormatError(f"No extractor registered for '{file_type}'.")

        raw = extractor.extract(data, filename=safe_name, config=self.config)
        cleaned_text = clean_and_normalize_text(raw.text)

        if len(cleaned_text) > self.config.max_extracted_chars:
            raise DocumentTooLargeError(
                f"Normalized text exceeds maximum limit ({self.config.max_extracted_chars} characters)."
            )

        warnings = list(raw.warnings)
        status: ExtractionStatus = "success"

        if file_type == "pdf" and (raw.page_count or 0) > 0 and not cleaned_text:
            status = "ocr_required"
            warnings.append(
                "No selectable text found in PDF; OCR is required before chunking or indexing."
            )
        elif not cleaned_text:
            raise DocumentEmptyError("Document contains no extractable text after cleaning.")
        elif len(cleaned_text) < self.config.min_meaningful_chars:
            status = "partial"
            warnings.append(
                f"Extracted text is very short ({len(cleaned_text)} chars); verify document quality."
            )
        elif file_type == "pdf" and any(p.character_count == 0 for p in raw.pages):
            status = "partial"

        if cleaned_text and detect_prompt_injection(cleaned_text):
            warnings.append(
                "Potential prompt-injection phrasing detected in document text; treat strictly as untrusted data."
            )

        content_hash = compute_content_hash(cleaned_text)
        document_id = f"doc_{file_type}_{content_hash[:16]}"
        resolved_title = (
            clean_and_normalize_text(title)[:200]
            if title and title.strip()
            else _derive_title(safe_name, raw.title, cleaned_text)
        )
        word_count = len(cleaned_text.split()) if cleaned_text else 0

        logger.info(
            "ingested_document id=%s type=%s status=%s chars=%d pages=%s warnings=%d",
            document_id,
            file_type,
            status,
            len(cleaned_text),
            raw.page_count,
            len(warnings),
        )

        return IngestedDocument(
            document_id=document_id,
            source_id=clean_source_id,
            filename=safe_name,
            file_type=file_type,
            title=resolved_title,
            extracted_text=cleaned_text,
            page_count=raw.page_count,
            pages=list(raw.pages),
            extracted_links=list(raw.extracted_links),
            character_count=len(cleaned_text),
            word_count=word_count,
            ingestion_timestamp=datetime.now(timezone.utc).isoformat(),
            extraction_status=status,
            content_hash=content_hash,
            source_reference=clean_source_ref,
            extraction_warnings=warnings,
        )

    def ingest_file(
        self,
        file_path: Path | str,
        *,
        source_id: str,
        allowed_root: Path | None = None,
        mime_type: str | None = None,
        source_reference: str | None = None,
        title: str | None = None,
    ) -> IngestedDocument:
        """Safely validate and ingest a trusted document file from disk."""
        resolved = resolve_safe_path(file_path, allowed_root=allowed_root)
        file_size = resolved.stat().st_size
        if file_size == 0:
            raise DocumentEmptyError("Document file is empty (0 bytes).")
        if file_size > self.config.max_file_size_bytes:
            raise DocumentTooLargeError(
                f"Document exceeds maximum allowed size ({self.config.max_file_size_bytes} bytes)."
            )

        data = resolved.read_bytes()
        return self.ingest_bytes(
            data,
            filename=resolved.name,
            source_id=source_id,
            mime_type=mime_type,
            source_reference=source_reference,
            title=title,
        )
