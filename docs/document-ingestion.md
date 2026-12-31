# ScamShield AI — Milestone 10, Task 10.4: Document Ingestion & Text Extraction

**Status:** Implemented (`backend/app/services/document_ingestion.py`)  
**Scope:** Task 10.4 only — does **not** perform chunking (Task 10.5), dense embedding generation (Tasks 10.6–10.7), vector database storage (Tasks 10.8–10.9), or modify curated JSON knowledge loading.

---

## 1. Supported File Formats & Dependencies

| Format | Extensions | Accepted MIME Types | Extractor | Dependency |
|---|---|---|---|---|
| PDF | `.pdf` | `application/pdf`, `application/x-pdf` | `PDFExtractor` | `pypdf==6.21.4` (pure Python, BSD-3-Clause) |
| Plain Text | `.txt` | `text/plain` | `TextExtractor` | Python stdlib |
| Markdown | `.md`, `.markdown` | `text/markdown`, `text/x-markdown`, `text/plain` | `MarkdownExtractor` | Python stdlib |

Extensible design: `DocumentExtractor` Protocol + `DocumentIngestionService.register_extractor(...)` allows adding future DOCX or HTML extractors without changing pipeline orchestration. No heavy native/OCR dependencies are installed.

---

## 2. Pipeline Architecture

```text
Document Input (bytes or file path)
  → 1. File Validation & Security (validate_filename, resolve_safe_path, size & empty checks)
  → 2. File Type Verification (extension allowlist, MIME check, magic-byte/binary sniffing)
  → 3. Text Extraction (PDF page-by-page / TXT / Markdown)
  → 4. Text Cleaning & Normalization (Unicode NFC, line endings, control-char strip, whitespace)
  → 5. Content Validation (char limit, OCR-required / low-quality flags, prompt-injection scan)
  → 6. Normalized IngestedDocument Record (deterministic SHA-256 content_hash & document_id)
  → Ready for Task 10.5 Chunking
```

---

## 3. Validation & Security Controls

- **Filename & Path Safety:** Rejects empty names, control chars, null bytes, path separators, `..` traversal, Windows reserved names (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`), and paths escaping `allowed_root`.
- **Content Verification:** Does not trust extensions alone. PDFs must contain `%PDF-` within the first 1024 bytes. TXT/MD reject null bytes (unless UTF-16 BOM) and known binary headers (`%PDF-`, `PK`, `PNG`, `JPEG`, `GIF`, `MZ`, `ELF`, `gzip`, `RAR`).
- **Resource Bounds (`IngestionConfig`):**
  - `max_file_size_bytes`: 25 MiB
  - `max_extracted_chars`: 2,000,000 characters
  - `max_pdf_pages`: 500 pages
  - `min_meaningful_chars`: 20 characters
- **Error Handling:** Typed safe exceptions (`DocumentValidationError`, `UnsupportedDocumentFormatError`, `DocumentEmptyError`, `DocumentTooLargeError`, `DocumentCorruptedError`, `DocumentEncryptedError`, `DocumentEncodingError`).
- **Untrusted Data:** Document text is never executed. Embedded prompt-injection phrasing is flagged via `detect_prompt_injection` from `app.services.assistant_security`. Non-HTTPS links in Markdown and `source_reference` are rejected/dropped via `validate_safe_https_url` from `app.services.knowledge_loader`.

---

## 4. Extraction Behavior

- **PDF:** Page-by-page extraction via `pypdf.PdfReader(..., strict=False)` preserving 1-indexed `PageContent(page_number, text, character_count)`. Encrypted PDFs raise `DocumentEncryptedError`. Scanned PDFs with zero selectable text return `extraction_status="ocr_required"` with an explicit OCR warning rather than claiming success.
- **TXT:** Supports UTF-8, UTF-8 BOM, UTF-16 BOM, and a narrow validated Windows-1252 fallback (rejecting undefined cp1252 bytes and excessive non-printable ratios). Normalizes `\r\n`/`\r` to `\n`.
- **Markdown:** Preserves headings (`#`–`######`), paragraphs, fenced/inline code blocks and cybersecurity commands, removes HTML comments and horizontal rules, extracts safe `https://` links into `extracted_links`, and drops unsafe/non-HTTPS links with a warning.

---

## 5. Normalized Document Schema (`IngestedDocument`)

Strict Pydantic v2 model (`extra="forbid"`):

- `document_id`: deterministic `doc_<type>_<sha256[:16]>`
- `source_id`: source identifier (optionally verified against `reporting_resources.json`)
- `filename`: validated basename
- `file_type`: `"pdf" | "txt" | "md"`
- `title`: explicit title, PDF metadata title, first Markdown heading, first line, or filename stem
- `extracted_text`: cleaned, normalized text (UTF-8 NFC)
- `page_count`: total PDF pages (`None` for TXT/MD)
- `pages`: per-page `PageContent` entries for PDFs
- `extracted_links`: validated safe HTTPS `ExtractedLink` entries for Markdown
- `character_count`, `word_count`
- `ingestion_timestamp`: UTC ISO-8601 timestamp
- `extraction_status`: `"success" | "partial" | "ocr_required"`
- `content_hash`: SHA-256 hex digest of normalized `extracted_text`
- `source_reference`: optional validated HTTPS URL or safe reference string
- `extraction_warnings`: list of non-fatal extraction, encoding, OCR, link, or safety warnings

---

## 6. Known Limitations & Integration Points for Task 10.5

- **OCR Not Included:** Scanned/image-only PDFs are detected and marked `ocr_required`; OCR tooling (e.g., Tesseract) is intentionally deferred to keep dependencies lightweight.
- **DOCX/HTML Deferred:** Extension hook `register_extractor()` is ready for future formats.
- **Manual/Controlled Ingestion:** Arbitrary files are never auto-ingested into the curated JSON knowledge base.
- **Task 10.5 Handoff:** Task 10.5 chunkers can consume `IngestedDocument` directly, using `document_id`, `source_id`, `source_reference`, `content_hash`, `pages` (for PDF page-level citations), and `extracted_text` (checking `extraction_status != "ocr_required"`).
