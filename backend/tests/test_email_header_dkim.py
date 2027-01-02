"""Unit tests for Milestone 11, Task 11.6 — offline DKIM extraction and analysis.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_dkim.py -v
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


class EmailHeaderDkimTests(unittest.TestCase):
    def test_01_dkim_pass_in_authentication_results(self) -> None:
        raw = (
            "From: alice@example.com\r\n"
            "Authentication-Results: mx.receiver.example; dkim=pass header.i=alice@example.com header.s=sel2026 header.d=Example.COM"
        )
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertEqual(dkim["status"], "pass")
        self.assertEqual(dkim["evidence_trust"], "unverified")  # fail-closed default
        self.assertFalse(dkim["signature_present"])
        self.assertEqual(dkim["signature_count"], 0)
        self.assertEqual(dkim["evidence_sources"], ["authentication_results"])
        self.assertEqual(dkim["signing_domains"], ["example.com"])
        self.assertEqual(dkim["selectors"], ["sel2026"])
        self.assertEqual(dkim["authentication_service_ids"], ["mx.receiver.example"])
        self.assertNotIn("alice@example.com", str(dkim))  # domain-only!

    def test_02_dkim_fail_in_authentication_results(self) -> None:
        raw = "Authentication-Results: mx.example; dkim=fail header.d=sender.example header.s=s1"
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertEqual(dkim["status"], "fail")
        self.assertEqual(dkim["evidence_trust"], "unverified")

    def test_03_to_07_other_dkim_statuses(self) -> None:
        for st in ("policy", "neutral", "temperror", "permerror", "none"):
            raw = f"Authentication-Results: mx.example; dkim={st} header.d=example.com"
            dkim = parse_sender_headers(raw).dkim_analysis
            self.assertEqual(dkim["status"], st)
            self.assertEqual(dkim["evidence_trust"], "unverified")

    def test_08_unknown_or_malformed_dkim_result(self) -> None:
        raw = "Authentication-Results: mx.example; dkim=invalid_val header.d=example.com"
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertEqual(dkim["status"], "unknown")
        self.assertIn("dkim_unknown_or_malformed_result", dkim["warnings"])

    def test_09_to_12_dkim_signature_metadata_extraction(self) -> None:
        raw = (
            "DKIM-Signature: v=1; a=rsa-sha256; d=Mailer.Example.ORG; s=k2026;\r\n"
            " i=user@Mailer.Example.ORG; bh=FAKEBODYHASH==; b=FAKESIGPAYLOAD=="
        )
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertTrue(dkim["signature_present"])
        self.assertEqual(dkim["signature_count"], 1)
        sig = dkim["signatures"][0]
        self.assertEqual(sig["signing_domain"], "mailer.example.org")
        self.assertEqual(sig["selector"], "k2026")
        self.assertEqual(sig["identity_domain"], "mailer.example.org")
        self.assertEqual(sig["algorithm"], "rsa-sha256")
        self.assertFalse(sig["cryptographically_verified"])
        # Raw signature `b=` / `bh=` payloads and personal email NEVER exposed!
        self.assertNotIn("FAKESIGPAYLOAD", str(dkim))
        self.assertNotIn("FAKEBODYHASH", str(dkim))
        self.assertNotIn("user@mailer.example.org", str(dkim))

    def test_13_multiple_dkim_signatures(self) -> None:
        raw = (
            "DKIM-Signature: v=1; a=rsa-sha256; d=first.example; s=s1; b=sig1\n"
            "DKIM-Signature: v=1; a=ed25519-sha256; d=second.example; s=s2; b=sig2"
        )
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertTrue(dkim["signature_present"])
        self.assertEqual(dkim["signature_count"], 2)
        self.assertEqual(dkim["signing_domains"], ["first.example", "second.example"])
        self.assertEqual(dkim["selectors"], ["s1", "s2"])

    def test_14_missing_dkim_evidence(self) -> None:
        dkim = parse_sender_headers("From: alice@example.com\nSubject: Hi").dkim_analysis
        self.assertEqual(dkim["status"], "none")
        self.assertEqual(dkim["evidence_trust"], "unavailable")
        self.assertFalse(dkim["signature_present"])
        self.assertEqual(dkim["signature_count"], 0)
        self.assertIn("dkim_evidence_missing", dkim["warnings"])

    def test_15_signature_presence_without_auth_result_never_trusted(self) -> None:
        raw = "DKIM-Signature: v=1; a=rsa-sha256; d=bank.example; s=s1; b=sig1"
        dkim = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dkim_analysis
        self.assertTrue(dkim["signature_present"])
        self.assertEqual(dkim["status"], "none")
        self.assertEqual(dkim["evidence_trust"], "unverified")
        self.assertIn("dkim_signature_unverified_no_auth_result", dkim["warnings"])

    def test_16_multiple_conflicting_dkim_claims(self) -> None:
        raw = (
            "Authentication-Results: mx.corp-trusted.example; dkim=pass header.d=a.example\n"
            "Authentication-Results: mx2.example; dkim=fail header.d=b.example"
        )
        dkim = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dkim_analysis
        self.assertEqual(dkim["status"], "unknown")
        self.assertEqual(dkim["evidence_trust"], "conflicting")
        self.assertTrue(dkim["conflicting_results"])
        self.assertEqual(dkim["observed_statuses"], ["fail", "pass"])
        self.assertIn("dkim_conflicting_results", dkim["warnings"])

    def test_17_multiple_consistent_dkim_claims(self) -> None:
        raw = (
            "DKIM-Signature: v=1; a=rsa-sha256; d=example.com; s=s1; b=sig1\n"
            "Authentication-Results: mx1.example; dkim=pass header.d=example.com header.s=s1\n"
            "Authentication-Results: mx2.example; dkim=pass header.d=example.com header.s=s1"
        )
        dkim = parse_sender_headers(raw).dkim_analysis
        self.assertEqual(dkim["status"], "pass")
        self.assertFalse(dkim["conflicting_results"])
        self.assertEqual(dkim["observed_statuses"], ["pass"])
        self.assertEqual(dkim["evidence_sources"], ["authentication_results", "dkim_signature"])

    def test_18_and_19_familiar_providers_remain_unverified_without_policy(self) -> None:
        for provider in ("mx.google.com", "protection.outlook.com", "mta.yahoo.com"):
            raw = f"Authentication-Results: {provider}; dkim=pass header.d=bank.example"
            dkim = parse_sender_headers(raw).dkim_analysis
            self.assertEqual(dkim["status"], "pass")
            self.assertEqual(dkim["evidence_trust"], "unverified", f"{provider} must remain unverified!")
            self.assertIn("dkim_evidence_unverified", dkim["warnings"])

        # Explicit trust policy DOES work when caller passes trusted_authserv_ids
        dkim_trusted = parse_sender_headers(
            "Authentication-Results: mx.corp-trusted.example; dkim=pass header.d=partner.example",
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dkim_analysis
        self.assertEqual(dkim_trusted["evidence_trust"], "trusted")

    def test_20_oversized_input_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("DKIM-Signature: " + ("x" * EMAIL_HEADERS_MAX_CHARS))

    def test_21_null_byte_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("DKIM-Signature: v=1; d=a.example\x00; b=sig")

    def test_22_no_dns_network_or_crypto_verification_imports(self) -> None:
        src = (BACKEND_DIR / "app" / "services" / "email_header_service.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        forbidden = {
            "socket", "urllib", "http", "requests", "httpx", "dns", "dnspython",
            "aiohttp", "smtplib", "dkim", "dkimpy", "cryptography", "nacl",
        }
        self.assertEqual(imported & forbidden, set())

    def test_23_and_24_existing_spf_and_mismatch_unchanged(self) -> None:
        raw = (
            "From: Bank <alerts@bank.example>\n"
            "Reply-To: scammer@other.example\n"
            "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=bank.example; dkim=pass header.d=bank.example"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.spf_analysis["status"], "pass")
        self.assertEqual(res.spf_analysis["evidence_trust"], "unverified")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["status"], "mismatch")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["severity"], "medium")
        self.assertIn("dkim_analysis", res.to_dict())


if __name__ == "__main__":
    unittest.main()
