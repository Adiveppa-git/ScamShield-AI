# ScamShield AI — Milestone 10, Task 10.7: Dense Embedding Generation for Prepared Knowledge Base

**Status:** Implemented, Executed & Verified  
**Scope:** Task 10.7 only — does **not** install or configure a vector database (Tasks 10.8–10.9), integrate dense retrieval into `assistant_service.py` (Task 10.10), or modify ML models/datasets/frontend/MongoDB.

---

## 1. Existing Architecture Reused

- **Task 10.4** ([document_ingestion.py](../../backend/app/services/document_ingestion.py)): `DocumentIngestionService` for validation, NFC normalization, SHA-256 content hashing, and prompt-injection flagging.
- **Task 10.5** ([document_chunking.py](../../backend/app/services/document_chunking.py)): `DocumentChunker` for section-aware chunking, deterministic `chunk_id`, and `ChunkRecord` metadata.
- **Task 10.6** ([embedding_service.py](../../backend/app/services/embedding_service.py)): `get_embedding_service()` (`BAAI/bge-small-en-v1.5`, `Qdrant/bge-small-en-v1.5-onnx-Q`, revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`, CPU ONNX, `384`-dim `float32`, L2 normalized).

---

## 2. Knowledge-Base Source Inventory

Approved domains (`37` curated JSON files, `297` prepared documents):
- **`cyber_fraud` (10 files):** 171 subcategories across 42 categories, 9 incident playbooks, 6 prevention guidelines, 8 platform recovery guides, 5 regional reporting guides.
- **`cybersecurity_extended` (11 files):** 53 cybersecurity entries.
- **`cybersecurity_fundamentals` (1 file):** 9 fundamentals entries.
- **`scamshield_project` (15 files):** 36 verified project-knowledge entries.

**Explicitly excluded:** `general_technology/general_knowledge.json` (non-cybersecurity general tech — configurable opt-in), all READMEs, `requirements.txt`, test files, temporary files, evaluation reports, and ML artifacts.

---

## 3. Pipeline Architecture & Files

- **Service:** [embedding_pipeline.py](../../backend/app/services/embedding_pipeline.py)
- **CLI runner:** [generate_kb_embeddings.py](../../backend/scripts/generate_kb_embeddings.py)
- **Tests:** [test_embedding_pipeline.py](../../backend/tests/test_embedding_pipeline.py)

Stages: `Document Discovery → Task 10.4 Ingestion → Task 10.5 Chunking → Untruncated BGE Tokenizer Length Check (safe sub-chunk split if >512) → Cross-Document Hash Deduplication → Batched Task 10.6 Embedding (batch_size=16) → Per-Vector Validation → Atomic Persistence + SHA-256 Manifest`.

---

## 4. Token Length & Truncation Findings

- Cloned the live `tokenizers.Tokenizer` via `Tokenizer.from_str(tok.to_str())` with `no_truncation()` so the shared ONNX session is never mutated.
- Real BGE token distribution across all `1,388` embedded chunks:
  - **Max actual tokens:** **`291`** (`< 512` limit — **0 oversized chunks, 0 truncation**).
  - **Mean actual tokens:** **`42.21`** (compact section chunks because `respect_section_boundaries=True` separates subsections like `## Warning Signs` / `## Prevention`).
- Oversized-chunk safety (`split_chunk_to_model_limit`) is verified by a synthetic `>512`-token test case that splits into bounded sub-chunks (`<= 512` real tokens) without losing text.

---

## 5. Output Artifacts & Manifest

Stored in `backend/artifacts/rag_embeddings/`:

| File | Purpose |
|---|---|
| `vectors.npy` | `2,132,096 B` (`~2.03 MB`) — `float32` matrix of shape `(1388, 384)`, L2 unit-normalized (`SHA-256: 91678dfe72386a00ed074f85db83457b9b0bc641682b0e687e1bef4bf60b17a6`) |
| `chunks_metadata.jsonl` | `2,091,835 B` (`~1.99 MB`) — 1,388 1:1 row-indexed JSONL records preserving `vector_index`, `chunk_id`, `document_id`, `source_id`, `source_reference`, `filename`, `title`, `section`, `heading_path`, `page_start`/`end`, `chunk_text`, `content_hash`, model/revision/dim/norm, and `actual_token_count` (`SHA-256: 9e887692d263446c127bda0f6919d1c89349bb4455f78c16073f3dcd3c8ba81a`) |
| `manifest.json` | `3,349 B` (`~3.3 KB`) — reproducible manifest (`generation_id: embgen_e04c1ac09401c048`), exact model/revision, source inventories, counts, stats, checksums |

Overwrite protection: default `overwrite=False` raises `ArtifactOverwriteError` so existing artifacts are never silently clobbered. Verify anytime with:

```powershell
cd backend
.\venv\Scripts\python.exe scripts/generate_kb_embeddings.py --verify-only
```

---

## 6. Actual Run Results & Performance

| Metric | Value |
|---|---|
| Documents selected / ingested / failed | `297` / `297` / `0` |
| Chunks generated / embedded / duplicates skipped | `1,905` / `1,388` / `517` |
| Oversized chunks (`>512` real tokens) / invalid vectors | `0` / `0` |
| Batch size | `16` |
| Total elapsed time (CPU) | **`23.809 s`** |
| Peak Python traced memory | **`20,220.4 KB`** (~19.7 MB) |

---

## 7. Known Limitations & Preparation for Task 10.8

- **Short subsection chunks:** With `respect_section_boundaries=True`, curated JSON subsections produce many short chunks (`mean 42.21 tokens`). Task 10.8/10.10 retrieval evaluation can compare this against `respect_section_boundaries=False` for short curated entries if higher context density improves recall.
- **No vector DB yet:** `vectors.npy` + `chunks_metadata.jsonl` provide an exact, checksum-verified handoff for **Task 10.8 (Vector Database)** and **Task 10.9 (Metadata-Aware Vector Storage)**.
- **Curated KB updates:** Re-run `scripts/generate_kb_embeddings.py --overwrite` whenever curated JSON knowledge changes.
