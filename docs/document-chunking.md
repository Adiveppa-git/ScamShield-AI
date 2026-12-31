# ScamShield AI — Milestone 10, Task 10.5: Document Chunking & Metadata Management

**Status:** Implemented (`backend/app/services/document_chunking.py`)  
**Scope:** Task 10.5 only — does **not** implement embedding models (Task 10.6), dense embedding generation (Task 10.7), vector databases (Task 10.8), embedding storage (Task 10.9), or modify existing TF-IDF / BM25 / RRF retrieval.

---

## 1. Architecture & Pipeline

```text
IngestedDocument (from Task 10.4)
  → 1. Document Eligibility Validation (reject empty / ocr_required docs)
  → 2. Structure Detection (Markdown headings + heading_path stack, fenced code, paragraphs, PDF PageContent)
  → 3. Safe Text Segmentation (sentence-aware + abbreviation/URL/IP protection + word fallback)
  → 4. Configurable Chunking & Controlled Overlap (section-aware grouping, target/overlap/max tokens)
  → 5. Duplicate Detection & Content/Metadata Validation
  → 6. Deterministic ChunkRecord List (ChunkingResult)
  → Ready for Tasks 10.6 & 10.7
```

---

## 2. Configuration & Token Estimation (`ChunkingConfig`)

| Setting | Default | Validation |
|---|---|---|
| `target_chunk_tokens` | `500` | `20–4096`, `<= max_chunk_tokens` |
| `chunk_overlap_tokens` | `75` | `0–1024`, `< target_chunk_tokens` |
| `max_chunk_tokens` | `700` | `20–8192` |
| `min_chunk_chars` | `20` | `1–500` |
| `respect_section_boundaries` | `True` | Keep distinct Markdown sections separate |
| `deduplicate_chunks` | `True` | Skip duplicate normalized `content_hash` |
| `include_heading_in_chunk` | `True` | Keep heading line with its section body |
| `reject_ocr_required` | `True` | Fail explicitly when `extraction_status == "ocr_required"` |

- **Tokenizer-Independent Interface:** `TokenCounter` protocol allows plugging in an exact tokenizer (e.g., `tiktoken` or a model tokenizer) later.
- **Default Estimator (`HeuristicTokenCounter` / `heuristic_char_word_v1`):** Approximates tokens via `max(ceil(ascii_chars/4) + ceil(non_ascii_chars/2), ceil(words * 1.3))`. Explicitly labeled as an **estimate**, never claimed as exact LLM token counts.

---

## 3. Overlap Strategy

- Trailing complete blocks (or trailing sentences of the final paragraph) are carried forward up to `chunk_overlap_tokens` **only within the same section**.
- Bare heading lines are excluded from overlap noise.
- If overlap plus the next block exceeds `max_chunk_tokens`, overlap is safely dropped so chunk growth stays strictly bounded.

---

## 4. Metadata Schema (`ChunkRecord`, `extra="forbid"`)

Fields: `chunk_id`, `document_id`, `source_id`, `source_reference`, `filename`, `file_type`, `document_title`, `section_title`, `heading_path`, `page_start`, `page_end`, `chunk_index`, `total_chunks`, `chunk_text`, `character_count`, `estimated_token_count`, `content_hash`, `ingestion_timestamp`, `metadata` (includes `document_content_hash`, `extraction_status`, `token_estimator`, `has_code`, `has_url_or_indicator`, `overlap_applied`, `page_reference_status`).

Consistency checks enforce non-empty text, `chunk_index < total_chunks`, `page_start <= page_end` (both set or both `None`), and `character_count == len(chunk_text)`.

---

## 5. Deterministic Chunk-ID Strategy

```text
seed   = f"{document_id}|{chunk_index}|{section_title or ''}|{content_hash}"
digest = sha256(seed.encode("utf-8")).hexdigest()[:12]
id     = f"chk_{doc_suffix}_{chunk_index:04d}_{digest}"
```

- Zero randomness; identical source document and chunk content yield identical IDs.
- Changed content updates both `document_id` and `content_hash`, producing new IDs.

---

## 6. PDF Page Mapping & Duplicate Detection

- **PDFs:** Uses `IngestedDocument.pages` (`PageContent` from Task 10.4) to compute exact `page_start` and `page_end` per chunk (`page_reference_status="mapped"`).
- **TXT/MD or PDFs without page data:** `page_start=None`, `page_end=None` (`page_reference_status="unavailable"`) — page numbers are never invented.
- **Duplicates & Invalid Chunks:** Tracked explicitly in `ChunkingResult.skipped_duplicates` and `ChunkingResult.skipped_invalid` (reasons: `duplicate`, `empty`, `too_short`, `exceeds_max_tokens`). Final `chunk_index` / `total_chunks` remain contiguous (`0..N-1`).

---

## 7. Integration Handoff for Tasks 10.6 & 10.7

Call `chunk.to_embedding_payload()` on each `ChunkRecord`:

```python
{
    "id": chunk.chunk_id,
    "text": chunk.chunk_text,
    "metadata": { ...all traceable doc/source/page/hash fields... },
}
```

Batch processing helper: `chunker.chunk_documents(ingested_docs)` processes documents sequentially with bounded memory and zero ML model overhead.
