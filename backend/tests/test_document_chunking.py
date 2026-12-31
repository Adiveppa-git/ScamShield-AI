"""Comprehensive unit tests for Task 10.5 Document Chunking & Metadata Management.

Uses synthetic `IngestedDocument` objects (integrated with Task 10.4 ingestion).
"""

from __future__ import annotations

import sys
import time
import tracemalloc
import unittest
from pathlib import Path

from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.document_chunking import (
    ChunkingConfig,
    ChunkRecord,
    DocumentChunker,
    InvalidChunkingDocumentError,
    compute_chunk_content_hash,
    generate_deterministic_chunk_id,
)
from app.services.document_ingestion import DocumentIngestionService, IngestedDocument
from tests.test_document_ingestion import build_synthetic_pdf


class DocumentChunkingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ingester = DocumentIngestionService()
        self.chunker = DocumentChunker()

    # 1. Small document producing one chunk
    def test_small_document_produces_single_chunk(self) -> None:
        doc = self.ingester.ingest_bytes(
            b"Always verify unexpected UPI collect requests before entering your UPI PIN.",
            filename="upi_tip.txt",
            source_id="NPCI",
            source_reference="https://www.npci.org.in/",
        )
        res = self.chunker.chunk_document(doc)
        self.assertEqual(len(res.chunks), 1)
        chk = res.chunks[0]
        self.assertEqual(chk.chunk_index, 0)
        self.assertEqual(chk.total_chunks, 1)
        self.assertEqual(chk.document_id, doc.document_id)
        self.assertEqual(chk.source_id, "NPCI")
        self.assertEqual(chk.source_reference, "https://www.npci.org.in/")
        self.assertIsNone(chk.page_start)
        self.assertIsNone(chk.page_end)
        self.assertEqual(chk.metadata["page_reference_status"], "unavailable")

    # 2. Large document producing multiple chunks
    def test_large_document_produces_multiple_bounded_chunks(self) -> None:
        paragraphs = [
            f"Paragraph {i}: Phishing attackers often spoof trusted banks using urgent deadlines "
            f"and fake login portals at https://bank-alert-{i}.example/verify. Always confirm independently."
            for i in range(1, 35)
        ]
        doc = self.ingester.ingest_bytes(
            "\n\n".join(paragraphs).encode("utf-8"),
            filename="large_phishing_guide.txt",
            source_id="CISA",
        )
        res = self.chunker.chunk_document(doc)
        self.assertGreater(len(res.chunks), 2)
        for idx, chk in enumerate(res.chunks):
            self.assertEqual(chk.chunk_index, idx)
            self.assertEqual(chk.total_chunks, len(res.chunks))
            self.assertLessEqual(chk.estimated_token_count, self.chunker.config.max_chunk_tokens)
            self.assertEqual(chk.character_count, len(chk.chunk_text))

    # 3. Paragraph-aware splitting
    def test_paragraph_aware_splitting(self) -> None:
        para_a = "Alpha defense guideline. " * 20
        para_b = "Beta incident guideline. " * 20
        doc = self.ingester.ingest_bytes(
            f"{para_a}\n\n{para_b}".encode("utf-8"),
            filename="paras.txt",
            source_id="NIST",
        )
        cfg = ChunkingConfig(target_chunk_tokens=160, chunk_overlap_tokens=0, max_chunk_tokens=220)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertEqual(len(res.chunks), 2)
        self.assertIn("Alpha defense", res.chunks[0].chunk_text)
        self.assertNotIn("Beta incident", res.chunks[0].chunk_text)
        self.assertIn("Beta incident", res.chunks[1].chunk_text)

    # 4. Sentence-aware splitting
    def test_sentence_aware_splitting_preserves_abbreviations_and_urls(self) -> None:
        text = " ".join(
            f"Scenario {i}: Verify official alerts e.g. via https://www.cisa.gov/news-events. "
            f"Check IP indicators like 192.168.1.{50 + i} carefully. "
            f"Never share your one-time password with unsolicited callers. "
            f"Preserve screenshots and headers before blocking the sender. "
            f"Report financial fraud promptly to your bank's verified helpline."
            for i in range(1, 7)
        )
        doc = self.ingester.ingest_bytes(text.encode("utf-8"), filename="sentences.txt", source_id="CISA")
        cfg = ChunkingConfig(target_chunk_tokens=110, chunk_overlap_tokens=20, max_chunk_tokens=160)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 3)
        for chk in res.chunks:
            self.assertNotIn("https://www.cisa.", chk.chunk_text.split()[-1] if chk.chunk_text.endswith("cisa.") else "")

    # 5 & 6. Heading preservation & Markdown section handling
    def test_markdown_headings_and_section_isolation(self) -> None:
        md = (
            "# Account Security Guide\n\n"
            "## Instagram Recovery\n"
            "Use official Instagram recovery workflows and enable authenticator 2FA.\n\n"
            "## Banking Fraud Response\n"
            "Call your bank immediately to dispute unauthorized debit transactions.\n\n"
            "### Evidence Preservation\n"
            "Save transaction reference numbers and SMS alerts without deleting them.\n"
        )
        doc = self.ingester.ingest_bytes(md.encode("utf-8"), filename="sections.md", source_id="CERT_IN")
        res = self.chunker.chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 3)
        ig = next(c for c in res.chunks if "Instagram Recovery" in (c.section_title or ""))
        bank = next(c for c in res.chunks if "Banking Fraud Response" in (c.section_title or ""))
        ev = next(c for c in res.chunks if "Evidence Preservation" in (c.section_title or ""))
        self.assertEqual(ig.heading_path, ["Account Security Guide", "Instagram Recovery"])
        self.assertNotIn("Banking Fraud Response", ig.chunk_text)
        self.assertEqual(bank.heading_path, ["Account Security Guide", "Banking Fraud Response"])
        self.assertEqual(ev.heading_path, ["Account Security Guide", "Banking Fraud Response", "Evidence Preservation"])

    # 7. PDF page-reference preservation
    def test_pdf_page_reference_preservation(self) -> None:
        pages = [
            "Page one introduces phishing emails and fake sender domains. " * 10,
            "Page two covers SMS smishing scams and lottery lures. " * 10,
            "Page three explains QR code collect requests and UPI PIN safety. " * 10,
        ]
        pdf_bytes = build_synthetic_pdf(pages, title="Multi-Page Fraud Guide")
        doc = self.ingester.ingest_bytes(pdf_bytes, filename="guide.pdf", source_id="RBI")
        cfg = ChunkingConfig(target_chunk_tokens=160, chunk_overlap_tokens=0, max_chunk_tokens=240)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 3)
        self.assertEqual(res.chunks[0].page_start, 1)
        self.assertEqual(res.chunks[0].page_end, 1)
        self.assertEqual(res.chunks[0].metadata["page_reference_status"], "mapped")
        self.assertEqual(res.chunks[-1].page_end, 3)

    # 8. Chunk overlap
    def test_chunk_overlap_carries_context_without_unbounded_growth(self) -> None:
        paras = [f"Section sentence {i}: Protect accounts with unique passwords and MFA." for i in range(1, 18)]
        doc = self.ingester.ingest_bytes("\n\n".join(paras).encode("utf-8"), filename="overlap.txt", source_id="NIST")
        cfg = ChunkingConfig(target_chunk_tokens=100, chunk_overlap_tokens=30, max_chunk_tokens=150)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 3)
        self.assertFalse(res.chunks[0].metadata["overlap_applied"])
        self.assertTrue(any(c.metadata["overlap_applied"] for c in res.chunks[1:]))
        for chk in res.chunks:
            self.assertLessEqual(chk.estimated_token_count, cfg.max_chunk_tokens)

    # 9 & 10. Deterministic chunk IDs & changed document content
    def test_deterministic_ids_and_changed_content(self) -> None:
        doc1 = self.ingester.ingest_bytes(b"Always verify URLs before signing in to banking portals.", filename="a.txt", source_id="CISA")
        doc2 = self.ingester.ingest_bytes(b"Always verify URLs before signing in to banking portals.", filename="b.txt", source_id="CISA")
        doc3 = self.ingester.ingest_bytes(b"Always verify URLs before signing in to social portals.", filename="a.txt", source_id="CISA")

        r1 = self.chunker.chunk_document(doc1)
        r2 = self.chunker.chunk_document(doc2)
        r3 = self.chunker.chunk_document(doc3)
        self.assertEqual(r1.chunks[0].chunk_id, r2.chunks[0].chunk_id)
        self.assertNotEqual(r1.chunks[0].chunk_id, r3.chunks[0].chunk_id)

        cid_a = generate_deterministic_chunk_id(document_id=doc1.document_id, chunk_index=0, content_hash=r1.chunks[0].content_hash)
        cid_b = generate_deterministic_chunk_id(document_id=doc1.document_id, chunk_index=0, content_hash=r1.chunks[0].content_hash)
        self.assertEqual(cid_a, cid_b)

    # 11. Duplicate chunk detection
    def test_duplicate_chunk_detection_reports_skipped(self) -> None:
        dup_block = "Repeated warning: Never disclose your OTP, ATM PIN, or CVV to anyone calling you. " * 6
        text = f"## Part A\n{dup_block}\n\n## Part B\n{dup_block}"
        doc = self.ingester.ingest_bytes(text.encode("utf-8"), filename="dupes.md", source_id="RBI")
        # Disable heading inclusion so Part A and Part B produce identical chunk text hashes
        cfg = ChunkingConfig(include_heading_in_chunk=False, deduplicate_chunks=True)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertEqual(len(res.chunks), 1)
        self.assertEqual(len(res.skipped_duplicates), 1)
        self.assertEqual(res.skipped_duplicates[0].reason, "duplicate")
        self.assertEqual(res.chunks[0].chunk_index, 0)
        self.assertEqual(res.chunks[0].total_chunks, 1)

    # 12. Empty & OCR-required document handling
    def test_empty_and_ocr_required_documents_handled(self) -> None:
        blank_pdf = build_synthetic_pdf(["", ""])
        ocr_doc = self.ingester.ingest_bytes(blank_pdf, filename="scan.pdf", source_id="SRC")
        with self.assertRaises(InvalidChunkingDocumentError):
            self.chunker.chunk_document(ocr_doc)

        lenient = DocumentChunker(config=ChunkingConfig(reject_ocr_required=False))
        res = lenient.chunk_document(ocr_doc)
        self.assertEqual(res.chunks, [])
        self.assertTrue(any("OCR" in w for w in res.warnings))

        empty_doc = IngestedDocument(
            document_id="doc_txt_0000000000000000",
            source_id="SRC",
            filename="empty.txt",
            file_type="txt",
            title="Empty",
            extracted_text="   ",
            character_count=3,
            word_count=0,
            ingestion_timestamp="2026-12-30T00:00:00+00:00",
            extraction_status="partial",
            content_hash=compute_chunk_content_hash(""),
        )
        with self.assertRaises(InvalidChunkingDocumentError):
            self.chunker.chunk_document(empty_doc)

    # 13. Invalid metadata & config validation
    def test_invalid_config_and_chunk_metadata_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            ChunkingConfig(target_chunk_tokens=800, max_chunk_tokens=500)
        with self.assertRaises(ValidationError):
            ChunkingConfig(target_chunk_tokens=100, chunk_overlap_tokens=100)
        with self.assertRaises(ValidationError):
            ChunkRecord(
                chunk_id="chk_test_0000_abcdef123456",
                document_id="doc_txt_abcdef1234567890",
                source_id="SRC",
                filename="a.txt",
                file_type="txt",
                document_title="Title",
                page_start=5,
                page_end=2,
                chunk_index=0,
                total_chunks=1,
                chunk_text="Valid text content.",
                character_count=19,
                estimated_token_count=5,
                content_hash=compute_chunk_content_hash("Valid text content."),
                ingestion_timestamp="2026-12-30T00:00:00+00:00",
                extra_forbidden_field="boom",
            )
        with self.assertRaises(ValidationError):
            ChunkRecord(
                chunk_id="chk_test_0000_abcdef123456",
                document_id="doc_txt_abcdef1234567890",
                source_id="SRC",
                filename="a.txt",
                file_type="txt",
                document_title="Title",
                page_start=5,
                page_end=2,
                chunk_index=0,
                total_chunks=1,
                chunk_text="Valid text content.",
                character_count=19,
                estimated_token_count=5,
                content_hash=compute_chunk_content_hash("Valid text content."),
                ingestion_timestamp="2026-12-30T00:00:00+00:00",
            )

    # 14. Oversized paragraph splitting
    def test_oversized_paragraph_without_periods_splits_safely(self) -> None:
        huge = " ".join(f"token{i}" for i in range(600))
        doc = self.ingester.ingest_bytes(huge.encode("utf-8"), filename="huge.txt", source_id="SRC")
        cfg = ChunkingConfig(target_chunk_tokens=150, chunk_overlap_tokens=20, max_chunk_tokens=200)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 4)
        for chk in res.chunks:
            self.assertLessEqual(chk.estimated_token_count, cfg.max_chunk_tokens)

    # 15. Code & cybersecurity indicator preservation
    def test_code_and_indicator_preservation(self) -> None:
        md = (
            "# Malware Triage\n\n"
            "Inspect suspicious artifacts safely before execution:\n\n"
            "```bash\n"
            "sha256sum sample.bin\n"
            "grep -i 'c2.evil.example' logs.txt\n"
            "```\n\n"
            "Known synthetic indicator: `192.0.2.44` and https://www.cert-in.org.in/\n"
        )
        doc = self.ingester.ingest_bytes(md.encode("utf-8"), filename="triage.md", source_id="CERT_IN")
        res = self.chunker.chunk_document(doc)
        self.assertEqual(len(res.chunks), 1)
        chk = res.chunks[0]
        self.assertIn("sha256sum sample.bin", chk.chunk_text)
        self.assertIn("192.0.2.44", chk.chunk_text)
        self.assertIn("https://www.cert-in.org.in/", chk.chunk_text)
        self.assertTrue(chk.metadata["has_code"])
        self.assertTrue(chk.metadata["has_url_or_indicator"])

    # 16. Unicode & multilingual text
    def test_unicode_multilingual_chunking(self) -> None:
        text = "साइबर सुरक्षा चेतावनी: किसी को भी अपना OTP या UPI PIN न बताएं। " * 15
        doc = self.ingester.ingest_bytes(text.encode("utf-8"), filename="hindi.txt", source_id="INDIA_NCRP")
        cfg = ChunkingConfig(target_chunk_tokens=160, chunk_overlap_tokens=25, max_chunk_tokens=220)
        res = DocumentChunker(config=cfg).chunk_document(doc)
        self.assertGreaterEqual(len(res.chunks), 2)
        for chk in res.chunks:
            self.assertIn("साइबर", chk.chunk_text)

    # 17, 18, 19, 20. Configurable size/overlap, index consistency, traceability & embedding handoff
    def test_traceability_batch_and_embedding_payload(self) -> None:
        d1 = self.ingester.ingest_bytes(b"Document one covers credential stuffing and password reuse defense.", filename="d1.txt", source_id="NIST")
        d2 = self.ingester.ingest_bytes(b"Document two covers SIM swapping prevention with telecom PIN locks.", filename="d2.txt", source_id="CISA")
        results = self.chunker.chunk_documents([d1, d2])
        self.assertEqual(len(results), 2)
        for orig, res in zip([d1, d2], results):
            self.assertEqual(res.document_id, orig.document_id)
            payload = res.chunks[0].to_embedding_payload()
            self.assertEqual(payload["id"], res.chunks[0].chunk_id)
            self.assertEqual(payload["text"], res.chunks[0].chunk_text)
            self.assertEqual(payload["metadata"]["document_id"], orig.document_id)
            self.assertEqual(payload["metadata"]["source_id"], orig.source_id)
            self.assertEqual(payload["metadata"]["document_content_hash"], orig.content_hash)

    def test_large_document_chunking_perf_and_memory(self) -> None:
        text = "\n\n".join(
            f"Advisory section {i}: Verify caller identity, avoid remote-access apps, and report fraud."
            for i in range(1, 600)
        )
        doc = self.ingester.ingest_bytes(text.encode("utf-8"), filename="perf.txt", source_id="CISA")
        tracemalloc.start()
        t0 = time.perf_counter()
        res = self.chunker.chunk_document(doc)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertGreater(len(res.chunks), 10)
        self.assertLess(elapsed_ms, 5000.0)
        print(
            f"\n[CHUNK_LARGE_DOC] chars={doc.character_count} chunks={len(res.chunks)} "
            f"elapsed={elapsed_ms:.2f}ms peak_mem={peak_bytes / 1024:.1f}KB"
        )


if __name__ == "__main__":
    unittest.main()
