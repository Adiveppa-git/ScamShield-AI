"""Real-runtime unit & persistence tests for Task 10.8 Vector Database (Qdrant local).

Uses isolated temporary directories ONLY — never modifies `backend/artifacts/rag_embeddings/`
and never inserts the full 1,388-vector knowledge base (reserved for Task 10.9).
"""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np
from pydantic import ValidationError
from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.vector_store_service import (
    VectorDimensionMismatchError,
    VectorStoreConfig,
    VectorStoreConfigError,
    VectorStoreService,
    chunk_id_to_point_id,
    get_vector_store_service,
    validate_vector,
)


def _unit_vec(seed: int, dim: int = 384) -> list[float]:
    rng = np.random.default_rng(seed)
    v = rng.standard_normal(dim).astype(np.float32)
    v /= np.linalg.norm(v)
    return v.tolist()


class VectorStoreServiceTests(unittest.TestCase):
    def test_01_centralized_config_and_validation(self) -> None:
        cfg = VectorStoreConfig.from_settings(Settings(_env_file=None))
        self.assertEqual(cfg.provider, "qdrant_local")
        self.assertEqual(cfg.collection_name, "scamshield_knowledge_base")
        self.assertEqual(cfg.dimension, 384)
        self.assertEqual(cfg.distance, "cosine")
        self.assertTrue(cfg.storage_path.endswith("vector_store"))

        with self.assertRaises(ValidationError):
            VectorStoreConfig(storage_path="x", collection_name="bad name!", dimension=384, distance="cosine")
        with self.assertRaises(ValidationError):
            VectorStoreConfig(storage_path="x", collection_name="valid_col", dimension=384, distance="manhattan")
        with self.assertRaises(ValidationError):
            VectorStoreConfig(storage_path="x", collection_name="valid_col", dimension=384, provider="chromadb")

    def test_02_deterministic_chunk_id_to_uuid(self) -> None:
        id1 = chunk_id_to_point_id("chk_634e6f810ab2_0000_2554a7a78e6d")
        id2 = chunk_id_to_point_id("chk_634e6f810ab2_0000_2554a7a78e6d")
        id3 = chunk_id_to_point_id("chk_634e6f810ab2_0001_9999aaaa1111")
        self.assertEqual(id1, id2)
        self.assertNotEqual(id1, id3)
        with self.assertRaises(VectorStoreConfigError):
            chunk_id_to_point_id("   ")

    def test_03_init_collection_metadata_persistence_and_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = VectorStoreConfig(
                storage_path=tmp,
                collection_name="test_scamshield_kb",
                dimension=384,
                distance="cosine",
            )
            t0 = time.perf_counter()
            with VectorStoreService(cfg) as svc:
                self.assertTrue(svc.is_open)
                health = svc.check_health()
                self.assertTrue(health["healthy"])
                self.assertEqual(health["mode"], "embedded_local")

                # Create collection & confirm config
                info = svc.ensure_collection()
                self.assertEqual(info["collection_name"], "test_scamshield_kb")
                self.assertEqual(info["dimension"], 384)
                self.assertEqual(info["distance"], "cosine")
                self.assertEqual(info["points_count"], 0)

                # Idempotent retrieval of existing collection
                info_again = svc.ensure_collection()
                self.assertEqual(info_again["collection_name"], "test_scamshield_kb")

                # Small controlled 3-vector compatibility test with full native metadata
                client = svc.initialize()
                samples = [
                    (
                        "chk_test_0000_aaa111",
                        validate_vector(_unit_vec(101), expected_dimension=384),
                        {
                            "chunk_id": "chk_test_0000_aaa111",
                            "document_id": "doc_md_1111",
                            "source_id": "NPCI",
                            "filename": "upi_qr.md",
                            "file_type": "md",
                            "title": "UPI QR Fraud",
                            "section": "Warning Signs",
                            "heading_path": ["UPI QR Fraud", "Warning Signs"],
                            "page_start": None,
                            "page_end": None,
                            "chunk_index": 0,
                            "content_hash": "a" * 64,
                            "embedding_model_name": "BAAI/bge-small-en-v1.5",
                            "embedding_model_revision": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
                            "normalized": True,
                            "score_hint": 0.91,
                            "metadata": {"kb_domain": "cyber_fraud", "regions": ["IN", "GLOBAL"]},
                        },
                    ),
                    (
                        "chk_test_0001_bbb222",
                        validate_vector(_unit_vec(202), expected_dimension=384),
                        {
                            "chunk_id": "chk_test_0001_bbb222",
                            "document_id": "doc_pdf_2222",
                            "source_id": "CISA",
                            "filename": "phishing.pdf",
                            "file_type": "pdf",
                            "title": "Phishing Defense",
                            "section": "Prevention",
                            "heading_path": ["Phishing Defense", "Prevention"],
                            "page_start": 1,
                            "page_end": 2,
                            "chunk_index": 1,
                            "content_hash": "b" * 64,
                            "embedding_model_name": "BAAI/bge-small-en-v1.5",
                            "embedding_model_revision": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
                            "normalized": True,
                            "metadata": {"kb_domain": "cyber_fraud", "regions": ["US", "GLOBAL"]},
                        },
                    ),
                    (
                        "chk_test_0002_ccc333",
                        validate_vector(_unit_vec(303), expected_dimension=384),
                        {
                            "chunk_id": "chk_test_0002_ccc333",
                            "document_id": "doc_txt_3333",
                            "source_id": "NIST",
                            "filename": "mfa.txt",
                            "file_type": "txt",
                            "title": "MFA Basics",
                            "section": None,
                            "heading_path": [],
                            "page_start": None,
                            "page_end": None,
                            "chunk_index": 0,
                            "content_hash": "c" * 64,
                            "normalized": True,
                            "metadata": {"kb_domain": "cybersecurity_fundamentals"},
                        },
                    ),
                ]
                client.upsert(
                    collection_name="test_scamshield_kb",
                    points=[
                        PointStruct(id=chunk_id_to_point_id(cid), vector=vec, payload=payload)
                        for cid, vec, payload in samples
                    ],
                )
                stats = svc.get_collection_stats()
                self.assertEqual(stats["points_count"], 3)

            # Confirm resource cleanup released client handle
            self.assertFalse(svc.is_open)

            # Reopen persistent storage in a brand-new VectorStoreService instance
            with VectorStoreService(cfg) as reopened:
                re_info = reopened.ensure_collection()
                self.assertEqual(re_info["points_count"], 3)
                self.assertEqual(re_info["dimension"], 384)
                self.assertEqual(re_info["distance"], "cosine")

                # Verify metadata filtering + native nested dict/list preservation
                r_client = reopened.initialize()
                hits = r_client.query_points(
                    collection_name="test_scamshield_kb",
                    query=_unit_vec(101),
                    query_filter=Filter(
                        must=[FieldCondition(key="source_id", match=MatchValue(value="NPCI"))]
                    ),
                    limit=3,
                ).points
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0].payload["chunk_id"], "chk_test_0000_aaa111")
                self.assertEqual(hits[0].payload["heading_path"], ["UPI QR Fraud", "Warning Signs"])
                self.assertEqual(hits[0].payload["metadata"]["regions"], ["IN", "GLOBAL"])
                self.assertIsNone(hits[0].payload["page_start"])
                self.assertGreater(hits[0].score, 0.99)

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            print(f"\n[QDRANT_LOCAL_TEST] 3-vec init+upsert+reopen+filter elapsed={elapsed_ms:.2f}ms")

    def test_04_dimension_distance_and_vector_validation(self) -> None:
        with self.assertRaises(VectorDimensionMismatchError):
            validate_vector([0.1, 0.2, 0.3], expected_dimension=384)
        with self.assertRaises(VectorDimensionMismatchError):
            validate_vector([float("nan")] * 384, expected_dimension=384)

        with tempfile.TemporaryDirectory() as tmp:
            cfg = VectorStoreConfig(storage_path=tmp, collection_name="dim_check_col", dimension=384, distance="cosine")
            with VectorStoreService(cfg) as svc:
                svc.ensure_collection()
                with self.assertRaises(VectorDimensionMismatchError):
                    svc.ensure_collection(dimension=128)
                with self.assertRaises(VectorStoreConfigError):
                    svc.ensure_collection(distance="euclid")
                with self.assertRaises(VectorStoreConfigError):
                    svc.get_collection_info("nonexistent_collection")

    def test_05_service_cache_returns_same_instance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = VectorStoreConfig(storage_path=tmp, collection_name="cache_col", dimension=384, distance="cosine")
            s1 = get_vector_store_service(cfg)
            s2 = get_vector_store_service(cfg)
            self.assertIs(s1, s2)


if __name__ == "__main__":
    unittest.main()
