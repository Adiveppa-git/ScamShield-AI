# ScamShield AI — Milestone 10, Task 10.8: Vector Database Selection & Configuration

**Status:** Implemented & Real-Runtime Verified (`backend/app/services/vector_store_service.py`)  
**Scope:** Task 10.8 establishes the persistent vector database foundation only. Bulk storage of the 1,388 Task 10.7 vectors belongs to **Task 10.9**, and hybrid semantic retrieval belongs to **Task 10.10**.

---

## 1. Environment Summary

- **OS / Python:** Windows, Python `3.10.11`
- **RAM:** `7.65 GB` total (`0.74 GB` free at inspection time)
- **Disk:** `162.08 GB` free on `C:`
- **Existing Artifacts (untouched):** `backend/artifacts/rag_embeddings/` (`1,388` unique `384`-dim `float32` L2-normalized vectors, `~4.0 MB` total)

---

## 2. Database Options Evaluated

| Criterion | Qdrant Local Embedded (`qdrant-client==1.20.1`) | ChromaDB Persistent (`chromadb==1.5.9`) |
|---|---|---|
| **Windows Python 3.10 Compatibility** | Pure Python wheels; zero C++ build risk | Heavier native dependency tree (`hnswlib`/OTel) |
| **Install Footprint** | Very lightweight (6 new packages) | Significantly larger (telemetry/OTel/build deps) |
| **RAM Usage (8 GB host, <1 GB free)** | Very low, embedded SQLite/local file | Higher baseline overhead |
| **Persistent Local Storage** | Single directory (`QdrantClient(path=...)`) | Single directory (`PersistentClient(path=...)`) |
| **Background Server Needed** | **No** (embedded mode) | No (persistent mode) |
| **384-dim `float32` + Cosine** | Native `Distance.COSINE` | Native `hnsw:space=cosine` |
| **Metadata Types** | **Full native JSON** (str/int/float/bool/`None`/lists/nested dicts) | **Flat scalars only** (lists & nested dicts must be flattened) |
| **Server Upgrade Path** | Identical API (`QdrantClient(url=...)`) | Different server deployment model |
| **License** | Apache-2.0 | Apache-2.0 |

**Selected Database:** **Qdrant (`qdrant-client==1.20.1`, Apache-2.0) in embedded local persistent mode**.

*Mode distinction:* Embedded local mode (`QdrantClient(path=...)`) stores vectors directly in a local directory with no daemon process and is ideal for local development and single-process deployments. For horizontal multi-worker production scaling, switch to a separately deployed Qdrant server (`QdrantClient(url=...)`) using the same collection/filter/query APIs.

---

## 3. Centralized Configuration (`backend/app/core/config.py`)

```text
VECTOR_STORE_PROVIDER    = "qdrant_local"
VECTOR_STORE_PATH        = "backend/artifacts/vector_store"
VECTOR_STORE_COLLECTION  = "scamshield_knowledge_base"
VECTOR_STORE_DIMENSION   = 384
VECTOR_STORE_DISTANCE    = "cosine"
```

---

## 4. Point IDs & Metadata Mapping

- **Point IDs:** Qdrant requires unsigned integer or UUID point IDs. `chunk_id_to_point_id(chunk_id)` maps Task 10.5 string IDs deterministically via `uuid5(SCAMSHIELD_POINT_NAMESPACE, chunk_id)` while preserving the exact `chunk_id` string in the payload.
- **Native JSON Payload (zero lossy flattening):** Directly stores `chunk_id`, `document_id`, `source_id`, `source_reference`, `filename`, `file_type`, `title`, `section`, `heading_path` (list), `page_start`/`page_end` (int or `None`), `chunk_index`, `total_chunks`, `content_hash`, `embedding_model_name`, `embedding_model_revision`, `normalized` (bool), and nested `metadata` dict (e.g., `kb_domain`, `regions`).
- Original Task 10.7 artifacts (`vectors.npy`, `chunks_metadata.jsonl`, `manifest.json`) remain untouched as the immutable source of truth.

---

## 5. Service API (`backend/app/services/vector_store_service.py`)

- `initialize()` — opens/creates persistent local Qdrant storage once (thread-safe).
- `ensure_collection(name, dimension, distance)` — creates collection or validates existing dimension & distance metric.
- `collection_exists(name)` / `get_collection_info(name)` / `get_collection_stats(name)`
- `check_health()` — verifies local client responsiveness without mutating data.
- `close()` + context-manager support (`with VectorStoreService(cfg) as svc:`) — releases local file locks safely.
- `validate_vector(vec, expected_dimension)` — enforces shape, `float32`, and finiteness.
- `get_vector_store_service()` — cached service registry.

---

## 6. Verification & Task 10.9 Preparation

- Tested against real `qdrant-client==1.20.1` embedded local runtime in isolated temp dirs (never inserting the 1,388 KB vectors): creation, idempotent retrieval, 3-vector `384`-dim `float32` upsert, full nested metadata preservation, filtered cosine query, close + reopen persistence, invalid dimension/distance/collection rejection, and singleton caching.
- **Task 10.9 Handoff:** Load verified `backend/artifacts/rag_embeddings/` (`vectors.npy` + `chunks_metadata.jsonl` + `manifest.json`), call `svc.ensure_collection()`, convert each `chunk_id` via `chunk_id_to_point_id()`, and upsert points in bounded batches (e.g., `64–128`) into `scamshield_knowledge_base`.
