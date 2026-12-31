"""Dedicated real-Qdrant integration & failure-handling tests for Task 10.9.

Covers: manifest validation, checksum verification, vector/metadata loading,
count & dim validation, deterministic point IDs, batch upsert, metadata
preservation, duplicate prevention, idempotent reimport, revision conflict
detection, partial batch failure handling, count & vector fidelity verification,
restart persistence, metadata filtering, invalid inputs, and interrupted recovery.

Uses isolated temporary directories ONLY — never mutates production storage.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.embedding_pipeline import (
    DEFAULT_OUTPUT_DIR as DEFAULT_EMBEDDINGS_DIR,
    GenerationManifest,
    _sha256_file,
)
from app.services.vector_storage_pipeline import (
    IMPORT_MANIFEST_FILENAME,
    RevisionConflictError,
    VectorStorageError,
    import_embeddings_to_qdrant,
    run_metadata_filter_checks,
    verify_stored_collection,
)
from app.services.vector_store_service import (
    VectorDimensionMismatchError,
    VectorStoreConfig,
    VectorStoreService,
    chunk_id_to_point_id,
)


def _create_mini_artifacts(
    out_dir: Path,
    *,
    count: int = 8,
    dim: int = 384,
    model_name: str = "BAAI/bge-small-en-v1.5",
    model_revision: str = "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    generation_id: str = "embgen_mini_0001",
    vectors_override: np.ndarray | None = None,
) -> tuple[np.ndarray, list[dict]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    if vectors_override is not None:
        mat = vectors_override
    else:
        mat = rng.standard_normal((count, dim)).astype(np.float32)
        mat /= np.linalg.norm(mat, axis=1, keepdims=True)
    vec_path = out_dir / "vectors.npy"
    np.save(vec_path, mat)

    rows = []
    meta_path = out_dir / "chunks_metadata.jsonl"
    with meta_path.open("w", encoding="utf-8") as fh:
        for i in range(count):
            row = {
                "vector_index": i,
                "chunk_id": f"chk_mini_{i:04d}_abcdef{i:06d}",
                "document_id": f"doc_md_{i // 2:04d}",
                "source_id": "NPCI" if i % 2 == 0 else "CISA",
                "source_reference": "https://www.npci.org.in/" if i % 2 == 0 else "https://www.cisa.gov/",
                "filename": f"doc_{i // 2}.md",
                "file_type": "md" if i % 2 == 0 else "txt",
                "title": f"Security Doc {i // 2}",
                "section": f"Section {i}",
                "heading_path": [f"Security Doc {i // 2}", f"Section {i}"],
                "page_start": None if i % 2 == 0 else 1,
                "page_end": None if i % 2 == 0 else 2,
                "chunk_index": i % 2,
                "total_chunks": 2,
                "chunk_text": f"Synthetic cybersecurity chunk text number {i}.",
                "content_hash": f"{i:064x}",
                "created_at": "2026-12-30T00:00:00+00:00",
                "embedding_model_name": model_name,
                "embedding_model_revision": model_revision,
                "embedding_dimension": dim,
                "normalized": True,
                "actual_token_count": 12,
                "metadata": {"kb_domain": "cyber_fraud", "regions": ["IN" if i % 2 == 0 else "US"]},
            }
            rows.append(row)
            fh.write(json.dumps(row) + "\n")

    manifest = GenerationManifest(
        generation_id=generation_id,
        created_at="2026-12-30T00:00:00+00:00",
        model_name=model_name,
        model_repo="Qdrant/bge-small-en-v1.5-onnx-Q",
        model_revision=model_revision,
        device="cpu",
        embedding_dimension=dim,
        normalized=True,
        batch_size=4,
        max_model_tokens=512,
        approved_domains=["cyber_fraud"],
        source_files_discovered=["synthetic.json"],
        source_files_excluded=[],
        total_documents_selected=count // 2,
        total_documents_ingested=count // 2,
        total_documents_failed=0,
        total_chunks_generated=count,
        total_chunks_embedded=count,
        total_duplicates_skipped=0,
        total_oversized_chunks=0,
        total_invalid_vectors=0,
        max_actual_chunk_tokens=12,
        mean_actual_chunk_tokens=12.0,
        vectors_sha256=_sha256_file(vec_path),
        metadata_sha256=_sha256_file(meta_path),
        elapsed_seconds=0.1,
        peak_memory_kb=100.0,
    )
    (out_dir / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return mat, rows


class VectorStoragePipelineTests(unittest.TestCase):
    def test_01_batch_import_verify_idempotence_persistence_and_filters(self) -> None:
        with tempfile.TemporaryDirectory() as emb_tmp, tempfile.TemporaryDirectory() as store_tmp:
            _, rows = _create_mini_artifacts(Path(emb_tmp), count=8)
            cfg = VectorStoreConfig(storage_path=store_tmp, collection_name="mini_kb", dimension=384, distance="cosine")

            with VectorStoreService(cfg) as store:
                m1 = import_embeddings_to_qdrant(embeddings_dir=emb_tmp, vector_store=store, batch_size=3)
                self.assertEqual(m1.total_source_vectors, 8)
                self.assertEqual(m1.total_successful_upserts, 8)
                self.assertEqual(m1.failed_records, 0)
                self.assertEqual(m1.collection_points_after, 8)
                self.assertFalse(m1.idempotent_reimport)
                self.assertTrue((Path(store_tmp) / IMPORT_MANIFEST_FILENAME).is_file())

                # Idempotent reimport must NOT duplicate points
                m2 = import_embeddings_to_qdrant(embeddings_dir=emb_tmp, vector_store=store, batch_size=3)
                self.assertTrue(m2.idempotent_reimport)
                self.assertEqual(m2.collection_points_after, 8)

            # Close & reopen in fresh VectorStoreService instance (persistence check)
            with VectorStoreService(cfg) as reopened:
                ver = verify_stored_collection(reopened, embeddings_dir=emb_tmp, sample_count=8)
                self.assertTrue(ver["valid"])
                self.assertEqual(ver["points_count"], 8)
                self.assertEqual(ver["unique_point_ids"], 8)
                self.assertLessEqual(ver["max_vector_abs_diff"], 1e-5)

                filters = run_metadata_filter_checks(reopened, sample_row=rows[0])
                self.assertEqual(filters["source_id"], 4)
                self.assertEqual(filters["file_type"], 4)
                self.assertEqual(filters["metadata.kb_domain"], 8)
                self.assertEqual(filters["embedding_model_revision"], 8)

    def test_02_revision_and_generation_conflict_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as emb1, tempfile.TemporaryDirectory() as emb2, tempfile.TemporaryDirectory() as store_tmp:
            _create_mini_artifacts(Path(emb1), count=4, generation_id="gen_a")
            _create_mini_artifacts(Path(emb2), count=4, generation_id="gen_b")
            cfg = VectorStoreConfig(storage_path=store_tmp, collection_name="conflict_kb", dimension=384, distance="cosine")
            with VectorStoreService(cfg) as store:
                import_embeddings_to_qdrant(embeddings_dir=emb1, vector_store=store, batch_size=2)
                with self.assertRaises(RevisionConflictError):
                    import_embeddings_to_qdrant(embeddings_dir=emb2, vector_store=store, batch_size=2)

    def test_03_checksum_tamper_missing_and_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as emb_tmp, tempfile.TemporaryDirectory() as store_tmp:
            _create_mini_artifacts(Path(emb_tmp), count=4)
            # Tamper vector checksum
            vpath = Path(emb_tmp) / "vectors.npy"
            arr = np.load(vpath)
            arr[0, 0] += 0.25
            np.save(vpath, arr)
            cfg = VectorStoreConfig(storage_path=store_tmp, collection_name="bad_kb", dimension=384, distance="cosine")
            with VectorStoreService(cfg) as store:
                with self.assertRaises(VectorStorageError):
                    import_embeddings_to_qdrant(embeddings_dir=emb_tmp, vector_store=store)
                with self.assertRaises(VectorStorageError):
                    import_embeddings_to_qdrant(embeddings_dir=Path(emb_tmp) / "missing", vector_store=store)

        with tempfile.TemporaryDirectory() as emb_dim, tempfile.TemporaryDirectory() as store_tmp:
            _create_mini_artifacts(Path(emb_dim), count=4, dim=128)
            cfg = VectorStoreConfig(storage_path=store_tmp, collection_name="dim_kb", dimension=384, distance="cosine")
            with VectorStoreService(cfg) as store:
                with self.assertRaises(VectorDimensionMismatchError):
                    import_embeddings_to_qdrant(embeddings_dir=emb_dim, vector_store=store)

    def test_04_partial_batch_failure_and_interrupted_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as emb_tmp, tempfile.TemporaryDirectory() as store_tmp:
            _create_mini_artifacts(Path(emb_tmp), count=6)
            cfg = VectorStoreConfig(storage_path=store_tmp, collection_name="recover_kb", dimension=384, distance="cosine")
            with VectorStoreService(cfg) as store:
                store.ensure_collection()
                client = store.initialize()
                real_upsert = client.upsert
                calls = {"n": 0}

                def flaky_upsert(*args, **kwargs):
                    calls["n"] += 1
                    if calls["n"] == 2:
                        raise RuntimeError("Simulated interrupted batch write")
                    return real_upsert(*args, **kwargs)

                with patch.object(client, "upsert", side_effect=flaky_upsert):
                    m_partial = import_embeddings_to_qdrant(embeddings_dir=emb_tmp, vector_store=store, batch_size=2)
                self.assertEqual(m_partial.failed_batches, 1)
                self.assertEqual(m_partial.failed_records, 2)
                self.assertEqual(m_partial.collection_points_after, 4)

                # Recovery re-run inserts missing 2 points idempotently with zero duplicates
                m_recovered = import_embeddings_to_qdrant(embeddings_dir=emb_tmp, vector_store=store, batch_size=2)
                self.assertEqual(m_recovered.failed_records, 0)
                self.assertEqual(m_recovered.collection_points_after, 6)
                self.assertTrue(verify_stored_collection(store, embeddings_dir=emb_tmp)["valid"])

    def test_05_real_task10_7_artifacts_read_only_compatibility(self) -> None:
        # Read-only check verifying our real Task 10.7 artifacts match expected Settings
        cfg = Settings(_env_file=None)
        manifest = GenerationManifest.model_validate_json(
            (DEFAULT_EMBEDDINGS_DIR / "manifest.json").read_text(encoding="utf-8")
        )
        self.assertEqual(manifest.model_name, cfg.EMBEDDING_MODEL_NAME)
        self.assertEqual(manifest.model_revision, cfg.EMBEDDING_MODEL_REVISION)
        self.assertEqual(manifest.total_chunks_embedded, 1388)
        self.assertEqual(manifest.embedding_dimension, 384)
        self.assertEqual(len(chunk_id_to_point_id("chk_test_0000_abcdef")), 36)


if __name__ == "__main__":
    unittest.main()
