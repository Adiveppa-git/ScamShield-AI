# ScamShield AI — Milestone 10, Task 10.6: Dense Embedding Model Selection & Configuration

**Status:** Implemented & Real-Inference Verified (`backend/app/services/embedding_service.py`)  
**Scope:** Task 10.6 only — does **not** persist full KB embeddings (Task 10.7), configure a vector database (Tasks 10.8–10.9), or replace existing TF-IDF / BM25 / RRF retrieval (Task 10.10).

---

## 1. Selected Model & Exact Revision

| Property | Value |
|---|---|
| **Model Name** | `BAAI/bge-small-en-v1.5` |
| **ONNX Repository** | `Qdrant/bge-small-en-v1.5-onnx-Q` (`model_optimized.onnx`) |
| **Pinned Revision SHA** | `aa8f8b060edb00e03bfdd08813a2949946c8ba55` |
| **License** | `MIT` |
| **Runtime Backend** | `fastembed==0.9.1` + `onnxruntime==1.23.2` + `tokenizers==0.23.3` |
| **Execution Device** | `cpu` (`CPUExecutionProvider`, `cuda=False`) |
| **Embedding Dimension** | `384` (`float32`) |
| **Max Input Tokens** | `512` |
| **On-Disk Snapshot Size** | `64.29 MB` |
| **Normalization** | L2 unit-normalized (`EMBEDDING_NORMALIZE=True`) |

---

## 2. Selection Rationale (vs. Alternatives)

Environment: Python `3.10.11`, Intel i5-12450H (8C/12T), **`7.65 GB` RAM (`0.75 GB` free during audit)**, `162.33 GB` free disk, CPU-only.

- **`sentence-transformers` + PyTorch (rejected for this machine):** ~1.5–2.5 GB install footprint and heavy RAM spike on import — risky with <1 GB free RAM.
- **`sentence-transformers/all-MiniLM-L6-v2` (considered):** `90 MB`, `384` dim, Apache-2.0, **but truncates at `256` tokens** — half of our Task 10.5 `500`-token target chunks!
- **`BAAI/bge-small-en-v1.5` via `fastembed` ONNX (selected):** Only **`64.29 MB`** quantized ONNX, **zero PyTorch overhead**, **`512`-token context** matching Task 10.5's `500`-token target chunk size, **`384`-dim** dense vectors, strong retrieval performance, permissive **MIT** license, and fast CPU inference (`~12–14 ms` per text).

---

## 3. Centralized Configuration (`backend/app/core/config.py`)

Single source of truth in `Settings` (loaded via `EmbeddingConfig.from_settings()`):

```text
EMBEDDING_MODEL_NAME      = "BAAI/bge-small-en-v1.5"
EMBEDDING_MODEL_REPO      = "Qdrant/bge-small-en-v1.5-onnx-Q"
EMBEDDING_MODEL_REVISION  = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
EMBEDDING_DEVICE          = "cpu"
EMBEDDING_DIMENSION       = 384
EMBEDDING_BATCH_SIZE      = 16
EMBEDDING_NORMALIZE       = True
EMBEDDING_CACHE_DIR       = ""  # Uses HuggingFace/FastEmbed default cache
```

---

## 4. Service Architecture (`backend/app/services/embedding_service.py`)

- **Thread-safe lazy singleton cache:** `get_embedding_service()` caches instances by full config tuple; `EmbeddingService.load_model()` loads the ONNX session exactly once via `threading.Lock`.
- **Pinned revision resolution:** Resolves `Qdrant/bge-small-en-v1.5-onnx-Q` at commit `aa8f8b060edb00e03bfdd08813a2949946c8ba55` via `huggingface_hub.snapshot_download()`.
- **Validation & Safety:** Rejects non-strings, empty/whitespace texts, null bytes, empty batches, unsupported devices (non-`cpu`), non-finite vectors (`NaN`/`Inf`), and dimension mismatches. Wraps load/inference failures in typed exceptions (`EmbeddingValidationError`, `EmbeddingModelLoadError`, `EmbeddingInferenceError`).
- **API:**
  - `embed_query(query: str) -> np.ndarray` — shape `(384,)`, `float32`
  - `embed_document(text: str) -> np.ndarray` — shape `(384,)`, `float32`
  - `embed_documents(texts: Sequence[str], batch_size=None) -> np.ndarray` — shape `(N, 384)`, `float32`
  - `embed_chunk(chunk: ChunkRecord) -> np.ndarray`
  - `embed_chunks(chunks: Sequence[ChunkRecord], batch_size=None) -> np.ndarray`
  - `cosine_similarity(vec_a, vec_b) -> float`
  - `get_model_info() -> dict[str, Any]`

### Usage Example

```python
from app.services.embedding_service import get_embedding_service

svc = get_embedding_service()
q_vec = svc.embed_query("How do scammers use QR codes for UPI fraud?")
chunk_matrix = svc.embed_chunks(chunking_result.chunks)
```

---

## 5. Dependencies Added

- `fastembed==0.9.1` (pulls `onnxruntime==1.23.2`, `tokenizers==0.23.3`, `huggingface-hub==1.33.0`, etc. — zero PyTorch).
- `pip check`: `No broken requirements found.`

---

## 6. Real-Inference Test & Performance Results

Executed via `tests/test_embedding_service.py` (**8/8 passed in `8.175s`**, real ONNX CPU inference, zero mocks):

| Metric | Measured Value |
|---|---|
| First load (incl. HuggingFace download) | `7,988.14 ms` |
| Warm cached load (subsequent process start) | `1,002.32 ms` |
| On-disk snapshot size | `64.29 MB` |
| Single query embedding (`embed_query`) | `14.36 ms` cold / `8.40 ms` warm (traced Python peak `6.5 KB`) |
| Single document embedding (`embed_document`) | `12.53 ms` |
| Batch embedding (`n=6`, `batch_size=4`) | `25.44 ms` (`~4.24 ms/text`) |
| Cosine similarity — UPI QR query vs. relevant passage | **`0.8539`** |
| Cosine similarity — UPI QR query vs. general cyber passage | **`0.6086`** |
| Cosine similarity — UPI QR query vs. unrelated gardening passage | **`0.3328`** |
| Repeated inference consistency | Exact within `atol=1e-5` |

---

## 7. Known Limitations & Preparation for Task 10.7

- **English-focused model:** `BAAI/bge-small-en-v1.5` is primarily English; multilingual queries (e.g., Hindi/Devanagari) may have lower semantic accuracy than a larger multilingual model.
- **First-time download:** Requires network access once to populate the local HuggingFace cache; subsequent runs work fully offline from cache.
- **CPU-only:** GPU acceleration intentionally disabled for predictable behavior on the 8 GB development machine.
- **Task 10.7 Handoff:** Task 10.7 can directly iterate over Task 10.5 `ChunkRecord` batches and call `get_embedding_service().embed_chunks(batch)` to generate reproducible `float32` `(N, 384)` vectors paired with `chunk.chunk_id`, `chunk.content_hash`, and `chunk.to_embedding_payload()["metadata"]`.
