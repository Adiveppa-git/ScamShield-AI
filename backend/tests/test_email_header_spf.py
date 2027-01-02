"""Unit tests for Milestone 11, Task 11.5 — offline SPF authentication analysis.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_spf.py -v
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.detection import EMAIL_HEADERS_MAX_CHARS
from app.services.email_header_service import EmailHeaderParseError, parse_sender_headers


class EmailHeaderSpfTests(unittest.TestCase):
    def test_01_spf_pass_in_authentication_results(self) -> None:
        raw = (
            "From: alice@example.com\r\n"
            "Authentication-Results: mx.receiver.example; spf=pass smtp.mailfrom=alice@example.com smtp.helo=mail.example.com"
        )
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "pass")
        self.assertEqual(spf["evidence_trust"], "unverified")  # fail-closed default!
        self.assertEqual(spf["evidence_sources"], ["authentication_results"])
        self.assertEqual(spf["authenticated_domain"], "example.com")  # domain-only, no email leak!
        self.assertEqual(spf["helo_identity"], "mail.example.com")
        self.assertEqual(spf["authserv_id"], "mx.receiver.example")
        self.assertFalse(spf["conflicting_results"])
        self.assertNotIn("alice@example.com", spf["explanation"])

    def test_02_spf_fail_in_authentication_results(self) -> None:
        raw = "Authentication-Results: mx.example; spf=fail smtp.mailfrom=sender.example"
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "fail")
        self.assertEqual(spf["evidence_trust"], "unverified")
        self.assertEqual(spf["authenticated_domain"], "sender.example")

    def test_03_to_07_all_other_spf_statuses(self) -> None:
        for st in ("softfail", "neutral", "temperror", "permerror", "none"):
            raw = f"Authentication-Results: mx.example; spf={st} smtp.mailfrom=example.com"
            spf = parse_sender_headers(raw).spf_analysis
            self.assertEqual(spf["status"], st)
            self.assertEqual(spf["evidence_trust"], "unverified")

    def test_08_spf_unknown_or_malformed_result(self) -> None:
        raw = "Authentication-Results: mx.example; spf=bogus_status smtp.mailfrom=example.com"
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "unknown")
        self.assertIn("spf_unknown_or_malformed_result", spf["warnings"])

    def test_09_received_spf_pass(self) -> None:
        raw = "Received-SPF: pass (mx.example: domain designates 198.51.100.1) envelope-from=alice@example.com; helo=smtp.example.com"
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "pass")
        self.assertEqual(spf["evidence_trust"], "unverified")
        self.assertEqual(spf["evidence_sources"], ["received_spf"])
        self.assertEqual(spf["authenticated_domain"], "example.com")
        self.assertEqual(spf["helo_identity"], "smtp.example.com")
        self.assertIsNone(spf["authserv_id"])

    def test_10_received_spf_fail(self) -> None:
        raw = "Received-SPF: Fail envelope-from=spoofed.example; helo=bad.example"
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "fail")
        self.assertEqual(spf["evidence_trust"], "unverified")

    def test_11_missing_spf_evidence(self) -> None:
        spf = parse_sender_headers("From: alice@example.com\nSubject: Hi").spf_analysis
        self.assertEqual(spf["status"], "none")
        self.assertEqual(spf["evidence_trust"], "unavailable")
        self.assertEqual(spf["evidence_sources"], [])
        self.assertIn("spf_evidence_missing", spf["warnings"])

    def test_12_untrusted_familiar_provider_name_stays_unverified(self) -> None:
        for provider in ("mx.google.com", "protection.outlook.com", "mta.yahoo.com"):
            raw = f"Authentication-Results: {provider}; spf=pass smtp.mailfrom=bank.example"
            spf = parse_sender_headers(raw).spf_analysis
            self.assertEqual(spf["status"], "pass")
            self.assertEqual(spf["evidence_trust"], "unverified", f"{provider} must NOT be trusted implicitly!")
            self.assertIn("spf_evidence_unverified", spf["warnings"])

    def test_13_explicit_trusted_policy_marks_trusted(self) -> None:
        raw = "Authentication-Results: mx.corp-trusted.example; spf=pass smtp.mailfrom=partner.example"
        spf = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).spf_analysis
        self.assertEqual(spf["status"], "pass")
        self.assertEqual(spf["evidence_trust"], "trusted")
        self.assertNotIn("spf_evidence_unverified", spf["warnings"])

        # Received-SPF alone cannot become trusted even with trusted_authserv_ids configured
        spf_rec = parse_sender_headers(
            "Received-SPF: pass envelope-from=partner.example",
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).spf_analysis
        self.assertEqual(spf_rec["evidence_trust"], "unverified")

    def test_14_multiple_conflicting_spf_claims(self) -> None:
        raw = (
            "Authentication-Results: mx.corp-trusted.example; spf=pass smtp.mailfrom=example.com\n"
            "Received-SPF: fail envelope-from=example.com"
        )
        spf = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).spf_analysis
        self.assertEqual(spf["evidence_trust"], "conflicting")
        self.assertEqual(spf["status"], "unknown")
        self.assertTrue(spf["conflicting_results"])
        self.assertEqual(spf["observed_statuses"], ["fail", "pass"])
        self.assertIn("spf_conflicting_results", spf["warnings"])

    def test_15_multiple_consistent_spf_claims(self) -> None:
        raw = (
            "Authentication-Results: mx1.example; spf=pass smtp.mailfrom=example.com\n"
            "Received-SPF: pass envelope-from=example.com"
        )
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["status"], "pass")
        self.assertFalse(spf["conflicting_results"])
        self.assertEqual(spf["observed_statuses"], ["pass"])
        self.assertEqual(spf["evidence_sources"], ["authentication_results", "received_spf"])

    def test_16_missing_authenticated_domain(self) -> None:
        spf = parse_sender_headers("Authentication-Results: mx.example; spf=pass").spf_analysis
        self.assertEqual(spf["status"], "pass")
        self.assertIsNone(spf["authenticated_domain"])
        self.assertIn("spf_authenticated_domain_missing", spf["warnings"])

    def test_17_helo_and_18_authserv_id_extraction(self) -> None:
        raw = "Authentication-Results: relay-01.example 1; spf=softfail smtp.helo=host.sender.example smtp.mailfrom=bob@sender.example"
        spf = parse_sender_headers(raw).spf_analysis
        self.assertEqual(spf["authserv_id"], "relay-01.example")
        self.assertEqual(spf["helo_identity"], "host.sender.example")
        self.assertEqual(spf["authenticated_domain"], "sender.example")
        self.assertNotIn("bob@sender.example", str(spf["warnings"]))

    def test_19_oversized_input_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Authentication-Results: " + ("x" * EMAIL_HEADERS_MAX_CHARS))

    def test_20_null_byte_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Authentication-Results: mx.example; spf=pass\x00")

    def test_21_no_dns_or_network_dependency(self) -> None:
        src = (BACKEND_DIR / "app" / "services" / "email_header_service.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {"socket", "urllib", "http", "requests", "httpx", "dns", "dnspython", "aiohttp", "smtplib", "spf", "pyspf"}
        self.assertEqual(imported & forbidden, set())

    def test_22_existing_mismatch_output_unchanged_and_to_dict(self) -> None:
        raw = (
            "From: Bank <alerts@bank.example>\n"
            "Reply-To: scammer@other.example\n"
            "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=bank.example"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["status"], "mismatch")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["severity"], "medium")
        self.assertIn("spf_analysis", res.to_dict())


if __name__ == "__main__":
    unittest.main()
