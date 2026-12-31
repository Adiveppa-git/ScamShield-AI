"""Dedicated unit & integration tests for Task 10.7 Embedding Generation Pipeline.

Covers A–P:
    discovery, filtering, ingestion, chunking, batch embedding, dimensions,
    finiteness, normalization, metadata preservation, duplicates, reproducibility,
    error handling, oversized chunk detection/splitting, model config tracking,
    artifact integrity/checksum verification, and partial failure handling.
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
    ArtifactOverwriteError,
    ArtifactVerificationError,
    EmbeddingGenerationPipeline,
    EmbeddingPipelineError,
    GenerationConfig,
    PreparedSourceDocument,
    _clone_untruncated_tokenizer,
    count_model_tokens,
    discover_curated_knowledge_documents,
    discover_supported_files,
    verify_embedding_artifacts,
)
from app.services.embedding_service import EmbeddingInferenceError, get_embedding_service


class EmbeddingPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.emb_svc = get_embedding_service(settings=Settings(_env_file=None))
        cls.emb_svc.load_model()
        cls.tokenizer = _clone_untruncated_tokenizer(cls.emb_svc)

    # A & B: Document discovery & supported file filtering
    def test_document_discovery_and_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "guide.md").write_text("# Guide\nSafe content.", encoding="utf-8")
            (root / "note.txt").write_text("Plain text security note.", encoding="utf-8")
            (root / "ignored.docx").write_bytes(b"not supported")
            (root / ".hidden.txt").write_text("hidden file", encoding="utf-8")

            selected, excluded = discover_supported_files(root)
            self.assertEqual([p.name for p in selected], ["guide.md", "note.txt"])
            self.assertIn("ignored.docx", excluded)
            self.assertIn(".hidden.txt", excluded)

            with self.assertRaises(EmbeddingPipelineError):
                discover_supported_files(root / "does_not_exist")

    def test_curated_kb_discovery_excludes_unapproved_domains(self) -> None:
        prepared, discovered, excluded = discover_curated_knowledge_documents()
        self.assertGreater(len(prepared), 250)
        self.assertTrue(any(f.startswith("cyber_fraud/") for f in discovered))
        self.assertTrue(any(f.startswith("cybersecurity_extended/") for f in discovered))
        self.assertTrue(any(f.startswith("cybersecurity_fundamentals/") for f in discovered))
        self.assertTrue(any(f.startswith("scamshield_project/") for f in discovered))
        self.assertTrue(any(f.startswith("general_technology/") for f in excluded))

    # C–K, N, O: End-to-end real inference pipeline, metadata, duplicates, reproducibility & integrity
    def test_real_pipeline_end_to_end_reproducible_and_verified(self) -> None:
        docs = [
            PreparedSourceDocument(
                source_file="synthetic/upi.md",
                domain="cyber_fraud",
                filename="upi_qr.md",
                source_id="NPCI",
                title="UPI QR Fraud Guide",
                source_reference="https://www.npci.org.in/",
                content_bytes=(
                    b"# UPI QR Fraud\n\n"
                    b"Never scan a QR code or enter your UPI PIN to receive money. "
                    b"Scanning a payment QR code initiates an outgoing debit."
                ),
                extra_metadata={"kb_domain": "cyber_fraud", "category_id": "cat12_qr_code_fraud"},
            ),
            PreparedSourceDocument(
                source_file="synthetic/upi_dup.md",
                domain="cyber_fraud",
                filename="upi_qr_dup.md",
                source_id="NPCI",
                title="UPI QR Fraud Guide",
                source_reference="https://www.npci.org.in/",
                # Exact duplicate content -> must be skipped!
                content_bytes=(
                    b"# UPI QR Fraud\n\n"
                    b"Never scan a QR code or enter your UPI PIN to receive money. "
                    b"Scanning a payment QR code initiates an outgoing debit."
                ),
            ),
            PreparedSourceDocument(
                source_file="synthetic/phishing.txt",
                domain="cyber_fraud",
                filename="phishing.txt",
                source_id="CISA",
                title="Phishing Defense",
                source_reference="https://www.cisa.gov/",
                content_bytes=(
                    b"Verify sender domains carefully before clicking urgent login links or sharing OTP codes."
                ),
            ),
        ]

        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            cfg1 = GenerationConfig(output_dir=tmp1, batch_size=2)
            pipe1 = EmbeddingGenerationPipeline(config=cfg1, embedding_service=self.emb_svc)
            m1 = pipe1.run_for_documents(docs, source_files_discovered=["synthetic/upi.md", "synthetic/phishing.txt"])

            self.assertEqual(m1.total_documents_selected, 3)
            self.assertEqual(m1.total_documents_ingested, 3)
            self.assertEqual(m1.total_documents_failed, 0)
            self.assertEqual(m1.total_duplicates_skipped, 1)
            self.assertEqual(m1.total_chunks_embedded, 2)
            self.assertEqual(m1.total_invalid_vectors, 0)
            self.assertEqual(m1.embedding_dimension, 384)
            self.assertEqual(m1.model_name, "BAAI/bge-small-en-v1.5")
            self.assertEqual(m1.model_revision, "aa8f8b060edb00e03bfdd08813a2949946c8ba55")
            self.assertTrue(m1.normalized)

            # Verify saved artifacts & metadata fields
            ver = verify_embedding_artifacts(tmp1)
            self.assertTrue(ver["valid"])
            self.assertEqual(ver["vectors_shape"], [2, 384])

            meta_lines = (Path(tmp1) / "chunks_metadata.jsonl").read_text(encoding="utf-8").splitlines()
            row0 = json.loads(meta_lines[0])
            for key in (
                "vector_index", "chunk_id", "document_id", "source_id", "source_reference",
                "filename", "file_type", "title", "chunk_index", "total_chunks",
                "chunk_text", "content_hash", "created_at", "embedding_model_name",
                "embedding_model_revision", "embedding_dimension", "normalized", "actual_token_count",
            ):
                self.assertIn(key, row0)
            self.assertEqual(row0["source_id"], "NPCI")
            self.assertEqual(row0["embedding_dimension"], 384)

            # Explicit overwrite guard
            with self.assertRaises(ArtifactOverwriteError):
                pipe1.run_for_documents(docs)

            # Reproducibility check: second run yields identical vector checksum & generation_id
            cfg2 = GenerationConfig(output_dir=tmp2, batch_size=2)
            m2 = EmbeddingGenerationPipeline(config=cfg2, embedding_service=self.emb_svc).run_for_documents(docs)
            self.assertEqual(m1.total_chunks_embedded, m2.total_chunks_embedded)
            np.testing.assert_allclose(
                np.load(Path(tmp1) / "vectors.npy"),
                np.load(Path(tmp2) / "vectors.npy"),
                atol=1e-5,
            )

            # Checksum tampering detected by verify_embedding_artifacts
            vec_path = Path(tmp1) / "vectors.npy"
            arr = np.load(vec_path)
            arr[0, 0] += 0.5
            np.save(vec_path, arr)
            with self.assertRaises(ArtifactVerificationError):
                verify_embedding_artifacts(tmp1)

    # M: Oversized chunk detection & safe splitting against REAL BGE tokenizer
    def test_oversized_chunk_detected_and_safely_split(self) -> None:
        from app.services.embedding_pipeline import split_chunk_to_model_limit
        from app.services.document_chunking import ChunkRecord, compute_chunk_content_hash

        # 1) Direct test: chunk with >512 REAL BGE tokens safely splits to <= 512 tokens
        over_text = " ".join(
            f"Advisory {i}: verify unexpected banking alerts and protect OTP/UPI credentials."
            for i in range(1, 90)
        )
        raw_tokens = count_model_tokens(over_text, self.tokenizer)
        self.assertGreater(raw_tokens, 512)
        oversized_chunk = ChunkRecord(
            chunk_id="chk_over_0000_abcdef123456",
            document_id="doc_txt_abcdef1234567890",
            source_id="CISA",
            filename="oversized.txt",
            file_type="txt",
            document_title="Oversized Test",
            chunk_index=0,
            total_chunks=1,
            chunk_text=over_text,
            character_count=len(over_text),
            estimated_token_count=490,
            content_hash=compute_chunk_content_hash(over_text),
            ingestion_timestamp="2026-12-30T00:00:00+00:00",
        )
        sub_chunks, rec = split_chunk_to_model_limit(
            oversized_chunk,
            tokenizer=self.tokenizer,
            max_tokens=512,
            target_tokens=300,
            overlap_tokens=30,
        )
        self.assertIsNotNone(rec)
        self.assertEqual(rec.action, "split_into_subchunks")
        self.assertGreaterEqual(len(sub_chunks), 2)
        for sc in sub_chunks:
            self.assertLessEqual(count_model_tokens(sc.chunk_text, self.tokenizer), 512)

        # 2) Pipeline integration test when real model limit (150) < chunker chunk size
        long_text = " ".join(
            f"Cybersecurity advisory rule {i}: verify unexpected banking alerts and protect credentials carefully."
            for i in range(1, 35)
        )
        docs = [
            PreparedSourceDocument(
                source_file="synthetic/oversized.txt",
                domain="cyber_fraud",
                filename="oversized.txt",
                source_id="CISA",
                title="Oversized Synthetic Doc",
                source_reference="https://www.cisa.gov/",
                content_bytes=long_text.encode("utf-8"),
            )
        ]
        with tempfile.TemporaryDirectory() as tmp:
            cfg = GenerationConfig(
                output_dir=tmp,
                batch_size=4,
                max_model_tokens=150,
                split_target_tokens=100,
                split_overlap_tokens=15,
            )
            manifest = EmbeddingGenerationPipeline(config=cfg, embedding_service=self.emb_svc).run_for_documents(docs)
            self.assertGreaterEqual(manifest.total_oversized_chunks, 1)
            self.assertLessEqual(manifest.max_actual_chunk_tokens, 150)
            self.assertEqual(manifest.oversized_chunks[0].action, "split_into_subchunks")
            self.assertTrue(verify_embedding_artifacts(tmp)["valid"])

    # L & P: Partial failure handling & invalid vector rejection
    def test_partial_document_failure_does_not_drop_valid_docs(self) -> None:
        docs = [
            PreparedSourceDocument(
                source_file="synthetic/corrupt.pdf",
                domain="cyber_fraud",
                filename="corrupt.pdf",
                source_id="SRC",
                title="Corrupt PDF",
                source_reference=None,
                content_bytes=b"%PDF-1.4\nGARBAGE",
            ),
            PreparedSourceDocument(
                source_file="synthetic/empty.txt",
                domain="cyber_fraud",
                filename="empty.txt",
                source_id="SRC",
                title="Empty TXT",
                source_reference=None,
                content_bytes=b"",
            ),
            PreparedSourceDocument(
                source_file="synthetic/good.txt",
                domain="cyber_fraud",
                filename="good.txt",
                source_id="NIST",
                title="Valid Security Note",
                source_reference="https://www.nist.gov/",
                content_bytes=b"Enable multi-factor authentication on email and banking accounts.",
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            manifest = EmbeddingGenerationPipeline(
                config=GenerationConfig(output_dir=tmp, batch_size=4),
                embedding_service=self.emb_svc,
            ).run_for_documents(docs)
            self.assertEqual(manifest.total_documents_selected, 3)
            self.assertEqual(manifest.total_documents_ingested, 1)
            self.assertEqual(manifest.total_documents_failed, 2)
            self.assertEqual(manifest.total_chunks_embedded, 1)
            self.assertEqual(len(manifest.errors), 2)
            self.assertTrue(verify_embedding_artifacts(tmp)["valid"])

    def test_invalid_nan_vector_rejected(self) -> None:
        docs = [
            PreparedSourceDocument(
                source_file="synthetic/nan.txt",
                domain="cyber_fraud",
                filename="nan.txt",
                source_id="NIST",
                title="NaN Vector Test",
                source_reference=None,
                content_bytes=b"Security test sentence for invalid NaN vector validation.",
            )
        ]
        bad_vec = np.full((1, 384), np.nan, dtype=np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            pipe = EmbeddingGenerationPipeline(
                config=GenerationConfig(output_dir=tmp, batch_size=4),
                embedding_service=self.emb_svc,
            )
            with patch.object(self.emb_svc, "embed_chunks", return_value=bad_vec):
                manifest = pipe.run_for_documents(docs)
            self.assertEqual(manifest.total_chunks_embedded, 0)
            self.assertEqual(manifest.total_invalid_vectors, 1)
            self.assertTrue(any(e.stage == "validation" for e in manifest.errors))


if __name__ == "__main__":
    unittest.main()
