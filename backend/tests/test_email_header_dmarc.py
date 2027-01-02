"""Unit tests for Milestone 11, Task 11.7 — offline DMARC & ARC analysis.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_dmarc.py -v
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


class EmailHeaderDmarcTests(unittest.TestCase):
    def test_01_dmarc_pass_with_policy_and_alignment(self) -> None:
        raw = (
            "From: alice@example.com\r\n"
            "Authentication-Results: mx.receiver.example;\r\n"
            " dmarc=pass (p=REJECT sp=QUARANTINE dis=NONE spf=pass dkim=pass) header.from=Alice@Example.COM"
        )
        d = parse_sender_headers(raw).dmarc_analysis
        self.assertEqual(d["status"], "pass")
        self.assertEqual(d["evidence_trust"], "unverified")  # fail-closed default
        self.assertEqual(d["evidence_sources"], ["authentication_results"])
        self.assertEqual(d["header_from_domain"], "example.com")  # domain-only!
        self.assertEqual(d["published_policy"], "reject")
        self.assertEqual(d["subdomain_policy"], "quarantine")
        self.assertEqual(d["disposition"], "none")
        self.assertEqual(d["spf_alignment"], "pass")
        self.assertEqual(d["dkim_alignment"], "pass")
        self.assertEqual(d["alignment_source"], "reported_header_claim")
        self.assertEqual(d["authentication_service_ids"], ["mx.receiver.example"])
        self.assertNotIn("alice@example.com", str(d).lower())

    def test_02_dmarc_fail_distinct_from_policy(self) -> None:
        raw = "Authentication-Results: mx.example; dmarc=fail (p=reject sp=reject dis=reject) header.from=bank.example"
        d = parse_sender_headers(raw).dmarc_analysis
        self.assertEqual(d["status"], "fail")
        self.assertEqual(d["published_policy"], "reject")
        self.assertEqual(d["disposition"], "reject")
        self.assertEqual(d["evidence_trust"], "unverified")

    def test_03_to_06_other_dmarc_statuses(self) -> None:
        for st in ("bestguesspass", "none", "temperror", "permerror"):
            raw = f"Authentication-Results: mx.example; dmarc={st} header.from=example.com"
            d = parse_sender_headers(raw).dmarc_analysis
            self.assertEqual(d["status"], st)
            self.assertEqual(d["evidence_trust"], "unverified")

    def test_07_unknown_or_malformed_dmarc_result(self) -> None:
        raw = "Authentication-Results: mx.example; dmarc=weird header.from=example.com"
        d = parse_sender_headers(raw).dmarc_analysis
        self.assertEqual(d["status"], "unknown")
        self.assertIn("dmarc_unknown_or_malformed_result", d["warnings"])

    def test_08_to_13_unparenthesized_fields_extraction(self) -> None:
        raw = (
            "Authentication-Results: mx.example; "
            "dmarc=fail p=quarantine sp=none disposition=quarantine aspf=fail adkim=pass header.from=org.example"
        )
        d = parse_sender_headers(raw).dmarc_analysis
        self.assertEqual(d["header_from_domain"], "org.example")
        self.assertEqual(d["disposition"], "quarantine")
        self.assertEqual(d["published_policy"], "quarantine")
        self.assertEqual(d["subdomain_policy"], "none")
        self.assertEqual(d["spf_alignment"], "fail")
        self.assertEqual(d["dkim_alignment"], "pass")
        self.assertEqual(d["alignment_source"], "reported_header_claim")

    def test_14_multiple_consistent_dmarc_claims(self) -> None:
        raw = (
            "Authentication-Results: mx1.example; dmarc=pass header.from=example.com\n"
            "Authentication-Results: mx2.example; dmarc=pass header.from=example.com"
        )
        d = parse_sender_headers(raw).dmarc_analysis
        self.assertEqual(d["status"], "pass")
        self.assertFalse(d["conflicting_results"])
        self.assertEqual(d["observed_statuses"], ["pass"])

    def test_15_conflicting_dmarc_claims(self) -> None:
        raw = (
            "Authentication-Results: mx.corp-trusted.example; dmarc=pass header.from=example.com\n"
            "ARC-Authentication-Results: i=1; arc.relay.example; dmarc=fail header.from=example.com"
        )
        d = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dmarc_analysis
        self.assertEqual(d["status"], "unknown")
        self.assertEqual(d["evidence_trust"], "conflicting")
        self.assertTrue(d["conflicting_results"])
        self.assertEqual(d["observed_statuses"], ["fail", "pass"])
        self.assertIn("dmarc_conflicting_results", d["warnings"])
        self.assertIn("arc_evidence_unverified", d["warnings"])

    def test_16_missing_dmarc_evidence(self) -> None:
        d = parse_sender_headers("From: alice@example.com\nSubject: Hi").dmarc_analysis
        self.assertEqual(d["status"], "none")
        self.assertEqual(d["evidence_trust"], "unavailable")
        self.assertEqual(d["evidence_sources"], [])
        self.assertEqual(d["alignment_source"], "not_reported")
        self.assertIn("dmarc_evidence_missing", d["warnings"])

    def test_17_and_19_familiar_providers_remain_unverified(self) -> None:
        for provider in ("mx.google.com", "protection.outlook.com", "mta.yahoo.com"):
            raw = f"Authentication-Results: {provider}; dmarc=pass (p=reject) header.from=bank.example"
            d = parse_sender_headers(raw).dmarc_analysis
            self.assertEqual(d["status"], "pass")
            self.assertEqual(d["evidence_trust"], "unverified", f"{provider} must remain unverified!")
            self.assertIn("dmarc_evidence_unverified", d["warnings"])

        d_trusted = parse_sender_headers(
            "Authentication-Results: mx.corp-trusted.example; dmarc=pass header.from=partner.example",
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dmarc_analysis
        self.assertEqual(d_trusted["evidence_trust"], "trusted")

    def test_18_arc_kept_separate_and_unverified_even_with_trusted_policy(self) -> None:
        raw = "ARC-Authentication-Results: i=1; mx.corp-trusted.example; dmarc=pass (p=reject) header.from=partner.example"
        d = parse_sender_headers(
            raw,
            trusted_authserv_ids=frozenset({"mx.corp-trusted.example"}),
        ).dmarc_analysis
        self.assertEqual(d["status"], "pass")
        self.assertEqual(d["evidence_trust"], "unverified")  # ARC never elevated implicitly!
        self.assertEqual(d["evidence_sources"], ["arc_authentication_results"])
        self.assertIn("arc_evidence_unverified", d["warnings"])

    def test_20_oversized_input_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Authentication-Results: " + ("x" * EMAIL_HEADERS_MAX_CHARS))

    def test_21_null_byte_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Authentication-Results: mx.example; dmarc=pass\x00")

    def test_22_no_dns_or_network_dependency(self) -> None:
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
            "aiohttp", "smtplib", "dkim", "dkimpy", "dmarc", "checkdmarc", "cryptography",
        }
        self.assertEqual(imported & forbidden, set())

    def test_23_to_25_existing_spf_dkim_and_mismatch_unchanged(self) -> None:
        raw = (
            "From: Bank <alerts@bank.example>\n"
            "Reply-To: scammer@other.example\n"
            "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=bank.example; "
            "dkim=pass header.d=bank.example; dmarc=pass (p=reject) header.from=bank.example"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.spf_analysis["status"], "pass")
        self.assertEqual(res.spf_analysis["evidence_trust"], "unverified")
        self.assertEqual(res.dkim_analysis["status"], "pass")
        self.assertEqual(res.dkim_analysis["evidence_trust"], "unverified")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["status"], "mismatch")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["severity"], "medium")
        self.assertIn("dmarc_analysis", res.to_dict())


if __name__ == "__main__":
    unittest.main()
