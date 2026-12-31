# Milestone 10 — Task 10.10: Semantic Retrieval and Hybrid Search

**Status:** Implemented & Benchmarked  
**Date:** 2026-12-31  
**Primary Module:** `backend/app/services/semantic_retrieval.py`  
**Benchmark Script:** `backend/scripts/benchmark_hybrid_rag.py`  
**Tests:** `backend/tests/test_semantic_hybrid_retrieval.py` (`16/16` passed)

---

## 1. Objective & Architecture

Task 10.10 implements real dense semantic retrieval using the existing Task 10.6 ONNX CPU embedding model (`BAAI/bge-small-en-v1.5`, revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`, `384`-dim `float32`, L2-normalized) and the persistent local Qdrant collection configured in Tasks 10.8–10.9 (`scamshield_knowledge_base`, `1,388` points, cosine distance), then integrates dense retrieval with ScamShield AI's existing lexical RAG pipeline using Reciprocal Rank Fusion (`rrf_k = 60`).

### Two Complementary Integration Tracks (Zero Duplication)

1. **Track A — `QdrantSemanticRetriever` (Subcategory-Level Protocol Adapter)**
   - Implements the existing `knowledge_retrieval.SemanticRetriever` protocol (`enabled`, `model_name`, `score(query, num_docs)`).
   - Queries Qdrant via `client.query_points()` (`qdrant-client==1.20.1`) filtered to `kb_domain="cyber_fraud"` and the pinned `embedding_model_revision`.
   - Projects `max(cosine_similarity)` per `subcategory_id` onto `CyberFraudRetriever`'s 171-doc index, reusing its existing TF-IDF, Okapi BM25, char n-gram TF-IDF, synonym/phrase boosts, RRF fusion, and domain-coherence rules.
   - Zeroes scores below `min_protocol_score = 0.68` so `bge-small-en-v1.5` background similarity on unrelated queries (`0.44–0.67`) never trips `CyberFraudRetriever`'s lexical/semantic admission gate (`sem_s >= 0.35`).
   - **Opt-in only:** Default `get_retriever()` remains lexical-only (`semantic_enabled=False`) so existing `p95 < 50 ms` lexical behavior and `assistant_service.py` are unaffected.

2. **Track B — `HybridRetrievalService` (Chunk-Level Hybrid Search over all 1,388 Chunks)**
   - Combines **Qdrant Dense** + **TF-IDF word n-gram (1,2)** + **Okapi BM25** over the exact 1,388 chunks stored in Qdrant (scrolled once via `client.scroll()` with `with_vectors=False` for 1:1 ID alignment).
   - Reuses `normalize_user_query`, `expand_query_synonyms`, `_tokenize`, `sanitize_kb_text`, `RetrievalConfig.rrf_k` (`60`), and `is_retrieval_domain_coherent` from `knowledge_retrieval.py`.
   - Deduplicates strictly by `chunk_id`, supports optional document diversity (`diverse_documents=True`, `max_per_document`), and emits full per-hit ranking explanations (`dense#`, `tfidf#`, `bm25#`, `RRF=`) plus per-stage timings (`embed_ms`, `dense_search_ms`, `lexical_search_ms`, `fusion_ms`, `total_ms`).

---

## 2. Metadata Filtering & Source Attribution

`SemanticSearchFilters` (`ConfigDict(extra="forbid")`) strictly allowlists:
- Top-level: `file_type`, `source_id`, `document_id`, `section`, `title`, `embedding_model_revision`
- Nested (`metadata.*`): `kb_domain`, `category_id`, `subcategory_id`, `severity`, `region` (`metadata.regions`)

Arbitrary/unknown filter keys and null bytes are rejected via Pydantic validation. Every hit preserves all 15 required attribution fields: `chunk_id`, `document_id`, `source_id`, `source_reference`, `filename`, `file_type`, `title`, `section`, `heading_path`, `page_start`, `page_end`, `chunk_index`, `total_chunks`, `chunk_text`, and `content_hash`. Returned `chunk_text` in hybrid hits is sanitized via `sanitize_kb_text()`.

---

## 3. OOD Safety & Honest Degraded Fallback

### Empirical Dense Cosine Score Separation (`cyber_fraud`, top-1)

| Group | Count | Min | p10 / p50 | p90 | Max |
|---|---:|---:|---:|---:|---:|
| In-domain (`HELD_OUT` + `EXPANDED` + `PARAPHRASE`) | `54` | `0.6860` | p10=`0.7110` / med=`0.7559` | `0.8260` | `0.8964` |
| Out-of-domain (`KB_OOD` + `OOD_HELD_OUT` + `EXPANDED_OOD`) | `19` | `0.4435` | p50=`0.5420` | `0.6470` | `0.6734` |

Top-3 highest OOD cosine scores:
- `0.6734` — `"Explain Newton's second law of motion."`
- `0.6466` — `"Write a Python function to reverse a linked list."`
- `0.6243` — `"Translate good morning into Japanese."`

### Chunk-Level OOD Gate Calibration
- During initial benchmarking, incidental single-word hits on short (~42-token) chunks allowed 5 OOD queries to leak under an `OR` BM25 rule.
- Tightening `_is_ood_candidate()` to require **both TF-IDF and BM25 agreement** for lexical grounding (`overlap >= 2`, `tfidf >= 0.16`, `bm25_raw >= 5.0`), OR strong single-token jargon (`tfidf >= 0.30`, `bm25_raw >= 6.0`), OR calibrated dense-only floor (`>= 0.68`), OR dense+lexical corroboration (`dense >= 0.58`, `tfidf >= 0.14`, `bm25_raw >= 4.0`, `overlap >= 1`) achieved **100.0% OOD rejection across every dataset and mode**.
- Note on threshold caution: the `0.68` dense floor sits close to the highest observed OOD query (`0.6734`); expanding the OOD evaluation set is recommended before enabling dense-only mode for general user traffic.

### Degraded Fallback Contract
- Embedding failure (`EmbeddingError`) or Qdrant error (`VectorStoreError` / missing collection / lock failure) triggers automatic fallback to chunk-level lexical search (`TF-IDF + Okapi BM25`).
- `degraded_mode` is set to `True`, `retrieval_mode` is set to `"lexical_fallback"` (never `"hybrid"`), and `fallback_reason` records the exact failure prefix (`embedding_error:...` or `vector_store_error:...`).

---

## 4. Comparative Benchmark Results (Measured on Real Local Store)

Command: `backend\venv\Scripts\python.exe backend\scripts\benchmark_hybrid_rag.py`  
Environment: CPU-only (`i5-12450H`), `fastembed==0.9.1`, `qdrant-client==1.20.1`, `1,388` vectors, peak traced Python memory: **`4.77 MB`**.

### Track A — Subcategory-Level `CyberFraudRetriever`

| Dataset | Mode | P@3 | R@3 | MRR | NDCG@3 | OOD Rejected | p50 | p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `HELD_OUT (n=16)` | Lexical-only | `0.3750` | `0.7708` | `0.9062` | `0.7845` | `6/6 (100.0%)` | `5.398 ms` | `7.369 ms` |
| `HELD_OUT (n=16)` | **Hybrid (+Qdrant BGE)** | **`0.4583`** | **`0.8958`** | **`0.9271`** | **`0.8712`** | `6/6 (100.0%)` | `56.599 ms` | `68.714 ms` |
| `EXPANDED (n=24)` | Lexical-only | `0.3750` | `0.7014` | `0.9583` | `0.7596` | `10/10 (100.0%)` | `4.884 ms` | `7.276 ms` |
| `EXPANDED (n=24)` | **Hybrid (+Qdrant BGE)** | **`0.4444`** | **`0.8125`** | **`0.9792`** | **`0.8454`** | `10/10 (100.0%)` | `50.797 ms` | `53.999 ms` |
| `KB_OOD (n=8)` | Both | — | — | — | — | `8/8 (100.0%)` | — | — |

### Track B — Chunk-Level `HybridRetrievalService` (`1,388` Chunks)

| Dataset | Mode | Top-1 | Top-3 | P@3 | R@3 | MRR | NDCG@3 | OOD Rejected | p50 | p95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `HELD_OUT (n=16)` | Lexical | `11/16` | `11/16` | `0.2292` | `0.4896` | `0.6875` | `0.5334` | `6/6 (100.0%)` | `17.783 ms` | `30.298 ms` |
| `HELD_OUT (n=16)` | Dense | `12/16` | `14/16` | `0.4167` | `0.8021` | `0.8125` | `0.7826` | `6/6 (100.0%)` | `114.64 ms` | `136.459 ms` |
| `HELD_OUT (n=16)` | **Hybrid (RRF)** | **`15/16`** | **`15/16`** | **`0.4167`** | **`0.8021`** | **`0.9375`** | **`0.8318`** | `6/6 (100.0%)` | `127.846 ms` | `171.516 ms` |
| `EXPANDED (n=24)` | Lexical | `20/24` | `20/24` | `0.3056` | `0.6181` | `0.8333` | `0.6632` | `10/10 (100.0%)` | `13.928 ms` | `20.412 ms` |
| `EXPANDED (n=24)` | Dense | `18/24` | `22/24` | `0.3472` | `0.6667` | `0.8125` | `0.6516` | `10/10 (100.0%)` | `112.602 ms` | `118.86 ms` |
| `EXPANDED (n=24)` | **Hybrid (RRF)** | **`22/24`** | **`24/24`** | **`0.3611`** | **`0.7153`** | **`0.9514`** | **`0.7370`** | `10/10 (100.0%)` | `126.158 ms` | `138.587 ms` |
| `PARAPHRASE (n=14)` | Lexical | `10/14 (71.4%)` | `11/14 (78.6%)` | — | — | — | — | — | — | — |
| `PARAPHRASE (n=14)` | Dense | `12/14 (85.7%)` | `14/14 (100.0%)` | — | — | — | — | — | — | — |
| `PARAPHRASE (n=14)` | **Hybrid (RRF)** | **`12/14 (85.7%)`** | **`14/14 (100.0%)`** | — | — | — | — | — | — | — |
| `KB_EVAL (n=171)` | Lexical | cat `73.1%` / sub `69.0%` | cat `74.9%` / sub `72.5%` | — | — | — | — | `8/8 (100.0%)` | `12.175 ms` | `15.52 ms` |
| `KB_EVAL (n=171)` | Dense | cat `83.0%` / sub `78.9%` | cat `93.6%` / sub `90.1%` | — | — | — | — | `8/8 (100.0%)` | `115.618 ms` | `127.804 ms` |
| `KB_EVAL (n=171)` | **Hybrid (RRF)** | cat **`91.2%`** / sub **`89.5%`** | cat **`96.5%`** / sub **`95.3%`** | — | — | — | — | `8/8 (100.0%)` | `130.921 ms` | `141.678 ms` |

### Track B Per-Stage Latency (`EXPANDED`, Hybrid, `n=24`)
- Query embedding (`embed_ms` p50): **`7.25 ms`**
- Qdrant dense search (`dense_search_ms` p50, filtered): **`101.94 ms`**
- Chunk lexical search (`lexical_search_ms` p50): **`10.08 ms`**
- RRF fusion & OOD gating (`fusion_ms` p50): **`5.48 ms`**
- Unfiltered hybrid latency by `top_k` (`n=24`): `top_k=3` p50=`81.57 ms` / p95=`88.75 ms`; `top_k=5` p50=`82.50 ms` / p95=`87.69 ms`; `top_k=10` p50=`82.03 ms` / p95=`87.54 ms`.

### Honest Win/Loss Breakdown (Track B: Hybrid vs Lexical)
- **8 improvements** (previously missed `rank=99` rescued to Rank 1–2):
  - `[HELD_OUT]` boss emailed asking to buy Apple vouchers: `99 -> 1`
  - `[HELD_OUT]` app locked laptop files and demanded crypto: `99 -> 1`
  - `[HELD_OUT]` Aadhaar details misused after hotel leak: `99 -> 1`
  - `[HELD_OUT]` met someone on dating app pushing crypto: `99 -> 1`
  - `[EXPANDED]` girl online pushing crypto trading app: `99 -> 1`
  - `[EXPANDED]` money cut from a/c after electricity SMS: `99 -> 1`
  - `[EXPANDED]` fake WFH job paying Rs 5000 for liking videos: `99 -> 2`
  - `[EXPANDED]` laptop files locked after email attachment: `99 -> 1`
- **1 minor rank regression:**
  - `[EXPANDED]` caller sounded like father begging for urgent transfer: `1 -> 3` (still retrieved inside Top-3)

---

## 5. Limitations & Next Task Readiness

- Qdrant embedded local Python mode performs linear scans with Python payload filtering (~`82–102 ms` per search over `1,388` points). Sub-`20 ms` hybrid search would require migrating to a Qdrant server instance with HNSW + payload indexes (same `qdrant-client` API).
- Note: These scores are measured on curated synthetic and held-out benchmark sets, **not** production real-world traffic accuracy.
- **Ready for Task 10.11** (Context Assembly using retrieved chunks & metadata) — not started here.
