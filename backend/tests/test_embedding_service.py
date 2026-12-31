"""Real-inference unit & integration tests for Task 10.6 Embedding Service.

Uses REAL CPU ONNX inference via `fastembed` and `BAAI/bge-small-en-v1.5`
(pinned revision `aa8f8b060edb00e03bfdd08813a2949946c8ba55`) — NO mocking of
the embedding model.
"""

from __future__ import annotations

import os
import sys
import time
import tracemalloc
import unittest
from pathlib import Path

import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.document_chunking import DocumentChunker
from app.services.document_ingestion import DocumentIngestionService
from app.services.embedding_service import (
    EmbeddingConfig,
    EmbeddingService,
    EmbeddingValidationError,
    cosine_similarity,
    get_embedding_service,
)


def _dir_size_mb(path_str: str | None) -> float | None:
    if not path_str or not os.path.isdir(path_str):
        return None
    total = 0
    for root, _, files in os.walk(path_str):
        for fname in files:
            fpath = os.path.join(root, fname)
            if not os.path.islink(fpath):
                total += os.path.getsize(fpath)
    return round(total / (1024 * 1024), 2)


class EmbeddingServiceRealInferenceTests(unittest.TestCase):
    """Executes real ONNX CPU inference once per class to keep RAM & runtime light."""

    service: EmbeddingService
    load_elapsed_ms: float

    @classmethod
    def setUpClass(cls) -> None:
        cls.service = get_embedding_service(settings=Settings(_env_file=None))
        t0 = time.perf_counter()
        cls.service.load_model()
        cls.load_elapsed_ms = (time.perf_counter() - t0) * 1000.0
        size_mb = _dir_size_mb(cls.service._resolved_model_path)
        print(
            f"\n[EMBED_MODEL_LOAD] model={cls.service.config.model_name} "
            f"rev={cls.service.config.model_revision} dim={cls.service.config.dimension} "
            f"device={cls.service.config.device} load_ms={cls.load_elapsed_ms:.2f} "
            f"snapshot_mb={size_mb}"
        )

    def test_01_model_config_and_singleton_cache(self) -> None:
        info = self.service.get_model_info()
        self.assertTrue(info["loaded"])
        self.assertEqual(info["model_name"], "BAAI/bge-small-en-v1.5")
        self.assertEqual(info["model_revision"], "aa8f8b060edb00e03bfdd08813a2949946c8ba55")
        self.assertEqual(info["device"], "cpu")
        self.assertEqual(info["dimension"], 384)
        self.assertTrue(info["normalize"])

        same_svc = get_embedding_service(settings=Settings(_env_file=None))
        self.assertIs(same_svc, self.service)

    def test_02_single_query_and_document_embedding(self) -> None:
        tracemalloc.start()
        t0 = time.perf_counter()
        q_vec = self.service.embed_query("Someone sent me a QR code asking for my UPI PIN to receive money.")
        q_ms = (time.perf_counter() - t0) * 1000.0
        _, q_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        t1 = time.perf_counter()
        d_vec = self.service.embed_document(
            "UPI QR code fraud occurs when a scammer tricks a victim into scanning a payment QR code "
            "and entering their UPI PIN, debiting money instead of crediting it."
        )
        d_ms = (time.perf_counter() - t1) * 1000.0

        self.assertEqual(q_vec.shape, (384,))
        self.assertEqual(d_vec.shape, (384,))
        self.assertEqual(q_vec.dtype, np.float32)
        self.assertTrue(np.all(np.isfinite(q_vec)))
        self.assertTrue(np.all(np.isfinite(d_vec)))
        self.assertAlmostEqual(float(np.linalg.norm(q_vec)), 1.0, places=4)
        self.assertAlmostEqual(float(np.linalg.norm(d_vec)), 1.0, places=4)
        print(
            f"[EMBED_SINGLE] query_ms={q_ms:.2f} doc_ms={d_ms:.2f} "
            f"query_peak_kb={q_peak / 1024:.1f}"
        )

    def test_03_batch_embedding_and_consistency(self) -> None:
        texts = [
            "Phishing emails imitate banks to steal login passwords and OTP codes.",
            "Two-factor authentication protects accounts using a password plus an authenticator app.",
            "Ransomware encrypts victim files and demands cryptocurrency payment for decryption.",
            "SIM swapping transfers a victim's phone number to an attacker's SIM card.",
            "Never install remote-access apps like AnyDesk at an unknown caller's request.",
            "Homemade pasta dough combines flour, eggs, olive oil, and a pinch of salt.",
        ]
        t0 = time.perf_counter()
        mat = self.service.embed_documents(texts, batch_size=4)
        batch_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(mat.shape, (len(texts), 384))
        self.assertEqual(mat.dtype, np.float32)
        self.assertTrue(np.all(np.isfinite(mat)))
        norms = np.linalg.norm(mat, axis=1)
        np.testing.assert_allclose(norms, np.ones(len(texts)), atol=1e-4)
        print(f"[EMBED_BATCH] n={len(texts)} batch_size=4 batch_ms={batch_ms:.2f}")

    def test_04_semantic_similarity_cybersecurity_vs_unrelated(self) -> None:
        q = self.service.embed_query("How do scammers steal money using fake UPI QR codes?")
        rel = self.service.embed_document(
            "Fraudsters send payment QR codes claiming the victim will receive a refund, "
            "but scanning and entering the UPI PIN actually sends money out of the bank account."
        )
        mod = self.service.embed_document(
            "Strong unique passwords and authenticator-based multi-factor authentication help protect online accounts."
        )
        unrel = self.service.embed_document(
            "Tomato plants need six hours of sunlight daily, regular watering, and well-drained garden soil."
        )

        sim_rel = cosine_similarity(q, rel)
        sim_mod = cosine_similarity(q, mod)
        sim_unrel = cosine_similarity(q, unrel)

        self.assertGreater(sim_rel, sim_unrel + 0.15)
        self.assertGreater(sim_rel, sim_mod)
        print(
            f"[EMBED_SIMILARITY] relevant={sim_rel:.4f} general_cyber={sim_mod:.4f} "
            f"unrelated={sim_unrel:.4f}"
        )

    def test_05_repeated_inference_consistency(self) -> None:
        sample = "Check domain spelling carefully before entering credentials on a banking portal."
        v1 = self.service.embed_document(sample)
        v2 = self.service.embed_document(sample)
        np.testing.assert_allclose(v1, v2, atol=1e-5)

    def test_06_unnormalized_option_supported(self) -> None:
        cfg = EmbeddingConfig.from_settings(Settings(_env_file=None, EMBEDDING_NORMALIZE=False))
        svc = EmbeddingService(config=cfg)
        svc._model = self.service.load_model()  # reuse already-loaded CPU ONNX session
        vec = svc.embed_document("Cybersecurity normalization test sentence.")
        self.assertEqual(vec.shape, (384,))
        self.assertTrue(np.all(np.isfinite(vec)))

    def test_07_chunk_record_integration_task_10_5(self) -> None:
        ing = DocumentIngestionService()
        doc = ing.ingest_bytes(
            (
                "# Phishing Defense\n\n"
                "Verify sender domains independently before clicking links or entering passwords.\n\n"
                "## Reporting\n\n"
                "Report online cybercrime at https://cybercrime.gov.in/ and financial fraud via 1930 in India.\n"
            ).encode("utf-8"),
            filename="defense.md",
            source_id="CERT_IN",
        )
        chunks = DocumentChunker().chunk_document(doc).chunks
        self.assertGreaterEqual(len(chunks), 2)
        single_vec = self.service.embed_chunk(chunks[0])
        batch_mat = self.service.embed_chunks(chunks)
        self.assertEqual(single_vec.shape, (384,))
        self.assertEqual(batch_mat.shape, (len(chunks), 384))
        np.testing.assert_allclose(single_vec, batch_mat[0], atol=1e-4)

    def test_08_invalid_and_empty_inputs_rejected(self) -> None:
        for bad in ("", "   ", "\n\t"):
            with self.assertRaises(EmbeddingValidationError):
                self.service.embed_query(bad)
            with self.assertRaises(EmbeddingValidationError):
                self.service.embed_document(bad)
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_query("bad\x00null")
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_query(123)  # type: ignore[arg-type]
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_documents([])
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_documents("single string not list")  # type: ignore[arg-type]
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_documents(["valid", "   "])
        with self.assertRaises(EmbeddingValidationError):
            self.service.embed_chunks([])
        with self.assertRaises(EmbeddingValidationError):
            EmbeddingService(config=EmbeddingConfig.from_settings(Settings(_env_file=None, EMBEDDING_DEVICE="gpu")))


if __name__ == "__main__":
    unittest.main()
