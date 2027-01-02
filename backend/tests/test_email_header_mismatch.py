"""Unit tests for Milestone 11, Task 11.4 — sender & reply-address mismatch analysis.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_mismatch.py -v
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.detection_service import detect_email
from app.services.email_header_service import SENDER_MISMATCH_NOTE, parse_sender_headers
from app.services.model_loader import load_all_models


class EmailHeaderMismatchTests(unittest.TestCase):
    def test_01_matching_from_and_reply_to(self) -> None:
        raw = "From: Alice <alice@example.com>\nReply-To: Alice <alice@example.com>"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "match")
        self.assertFalse(m["domain_mismatch"])
        self.assertFalse(m["address_mismatch"])
        self.assertEqual(m["severity"], "informational")
        self.assertIn("from_reply_to_exact_match", m["reason_codes"])

    def test_02_different_from_and_reply_to_domains(self) -> None:
        raw = "From: Bank Alert <alerts@bank.example>\nReply-To: collector@other.example"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "mismatch")
        self.assertTrue(m["domain_mismatch"])
        self.assertTrue(m["address_mismatch"])
        self.assertEqual(m["severity"], "medium")
        self.assertIn("from_reply_to_domain_mismatch", m["reason_codes"])
        self.assertIn("does not prove phishing", m["explanation"].lower())
        # Ensure zero raw PII leaks inside explanation/reason_codes
        self.assertNotIn("collector@other.example", m["explanation"])
        self.assertNotIn("alerts@bank.example", " ".join(m["reason_codes"]))

    def test_03_different_local_parts_same_domain(self) -> None:
        raw = "From: no-reply@example.com\nReply-To: support@example.com"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "mismatch")
        self.assertFalse(m["domain_mismatch"])
        self.assertTrue(m["address_mismatch"])
        self.assertEqual(m["severity"], "low")
        self.assertIn("from_reply_to_local_part_mismatch", m["reason_codes"])

    def test_04_matching_from_and_return_path_domains(self) -> None:
        raw = "From: news@example.com\nReturn-Path: <bounces@example.com>"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m["status"], "match")
        self.assertFalse(m["domain_mismatch"])
        self.assertTrue(m["address_mismatch"])
        self.assertEqual(m["severity"], "informational")

    def test_05_different_from_and_return_path_domains(self) -> None:
        raw = "From: alice@example.com\nReturn-Path: <mailer@unrelated.org>"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m["status"], "mismatch")
        self.assertTrue(m["domain_mismatch"])
        self.assertTrue(m["address_mismatch"])
        self.assertEqual(m["severity"], "low")
        self.assertIn("from_return_path_domain_mismatch", m["reason_codes"])

    def test_06_missing_reply_to(self) -> None:
        raw = "From: alice@example.com\nReturn-Path: <alice@example.com>"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "unavailable")
        self.assertIsNone(m["domain_mismatch"])
        self.assertEqual(m["severity"], "informational")
        self.assertIn("reply_to_missing_or_unparsed", m["reason_codes"])

    def test_07_missing_return_path_and_null_bounce(self) -> None:
        m_miss = parse_sender_headers("From: alice@example.com").sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m_miss["status"], "unavailable")
        self.assertIn("return_path_missing_or_unparsed", m_miss["reason_codes"])

        m_null = parse_sender_headers("From: alice@example.com\nReturn-Path: <>").sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m_null["status"], "unavailable")
        self.assertIn("return_path_null_bounce", m_null["reason_codes"])

    def test_08_missing_from(self) -> None:
        raw = "Reply-To: help@example.com\nReturn-Path: <bounce@example.com>"
        analysis = parse_sender_headers(raw).sender_mismatch_analysis
        self.assertEqual(analysis["from_reply_to"]["status"], "unavailable")
        self.assertEqual(analysis["from_return_path"]["status"], "unavailable")
        self.assertIn("from_missing_or_unparsed", analysis["from_reply_to"]["reason_codes"])

    def test_09_multiple_from_addresses(self) -> None:
        raw = "From: a@example.com, b@example.org\nReply-To: a@example.com"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "ambiguous")
        self.assertIsNone(m["domain_mismatch"])
        self.assertIn("multiple_from_addresses", m["reason_codes"])

    def test_10_multiple_reply_to_addresses(self) -> None:
        raw = "From: a@example.com\nReply-To: r1@example.com, r2@example.org"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "ambiguous")
        self.assertIn("multiple_reply_to_addresses", m["reason_codes"])

    def test_11_ambiguous_duplicate_headers(self) -> None:
        raw = "From: a@example.com\nReturn-Path: <b1@example.com>\nReturn-Path: <b2@example.org>"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m["status"], "ambiguous")
        self.assertIsNone(m["domain_mismatch"])
        self.assertIn("duplicate_return_path_header", m["reason_codes"])

    def test_12_case_insensitive_domain_comparison(self) -> None:
        raw = "From: Alice@Example.COM\nReply-To: alice@EXAMPLE.com\nReturn-Path: <b@eXaMpLe.CoM>"
        a = parse_sender_headers(raw).sender_mismatch_analysis
        self.assertEqual(a["from_reply_to"]["status"], "match")
        self.assertEqual(a["from_return_path"]["status"], "match")

    def test_13_display_name_differences_without_address_mismatch(self) -> None:
        raw = 'From: "PayPal Support" <alice@example.com>\nReply-To: "Alice" <alice@example.com>'
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "match")
        self.assertFalse(m["address_mismatch"])

    def test_14_internationalized_domain_handling(self) -> None:
        raw = "From: alice@exämple.de\nReply-To: alice@exämple.de"
        m = parse_sender_headers(raw).sender_mismatch_analysis["from_reply_to"]
        self.assertEqual(m["status"], "match")
        self.assertIn("internationalized_domain_present", m["reason_codes"])

    def test_15_malformed_email_addresses(self) -> None:
        raw = "From: Bad <@@invalid>\nReply-To: ok@example.com\nReturn-Path: <also-bad>"
        a = parse_sender_headers(raw).sender_mismatch_analysis
        self.assertEqual(a["from_reply_to"]["status"], "unavailable")
        self.assertEqual(a["from_return_path"]["status"], "unavailable")

    def test_16_empty_header_fields(self) -> None:
        raw = "From:\nReply-To:\nReturn-Path:"
        a = parse_sender_headers(raw).sender_mismatch_analysis
        self.assertEqual(a["from_reply_to"]["status"], "unavailable")
        self.assertEqual(a["from_return_path"]["status"], "unavailable")

    def test_17_legitimate_third_party_mailing_service_and_subdomain(self) -> None:
        raw_esp = "From: news@company.example\nReturn-Path: <u12345@em1.sendgrid.net>"
        m_esp = parse_sender_headers(raw_esp).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m_esp["status"], "mismatch")
        self.assertEqual(m_esp["severity"], "informational")
        self.assertIn("possible_third_party_mail_service", m_esp["reason_codes"])

        raw_sub = "From: updates@company.example\nReturn-Path: <b@bounce.company.example>"
        m_sub = parse_sender_headers(raw_sub).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m_sub["status"], "mismatch")
        self.assertEqual(m_sub["severity"], "informational")
        self.assertIn("from_return_path_subdomain_difference", m_sub["reason_codes"])

    def test_18_forwarding_pattern_and_multipart_suffix_guard(self) -> None:
        raw_fwd = "From: alice@sender.example\nReturn-Path: <user+caf_=bob=dest.example@mail.fwd.org>"
        m_fwd = parse_sender_headers(raw_fwd).sender_mismatch_analysis["from_return_path"]
        self.assertEqual(m_fwd["status"], "mismatch")
        self.assertEqual(m_fwd["severity"], "informational")
        self.assertIn("possible_forwarding_or_bounce_pattern", m_fwd["reason_codes"])

        # Ensure `a.co.in` and `b.co.in` are NOT falsely treated as subdomain-related!
        raw_cc = "From: x@a.co.in\nReturn-Path: <y@b.co.in>"
        m_cc = parse_sender_headers(raw_cc).sender_mismatch_analysis["from_return_path"]
        self.assertNotIn("from_return_path_subdomain_difference", m_cc["reason_codes"])

    def test_19_no_network_or_dns_dependency(self) -> None:
        src = (BACKEND_DIR / "app" / "services" / "email_header_service.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"socket", "urllib", "http", "requests", "httpx", "dns", "dnspython", "aiohttp", "smtplib"}
        self.assertEqual(imported & forbidden, set())

    def test_20_email_v1_prediction_unchanged_and_note_present(self) -> None:
        res_hdr = parse_sender_headers("From: a@example.com\nReply-To: b@other.example")
        self.assertEqual(res_hdr.sender_mismatch_analysis["overall_note"], SENDER_MISMATCH_NOTE)
        self.assertIn("sender_mismatch_analysis", res_hdr.to_dict())

        models = load_all_models()
        pred = detect_email("Standup notes", "Hi team, agenda attached for tomorrow's sync.", models)
        self.assertEqual(pred.detection_type, "email")
        self.assertIn(pred.prediction, ("legitimate", "phishing"))


if __name__ == "__main__":
    unittest.main()
