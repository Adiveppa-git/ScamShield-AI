"""Unit tests for Milestone 11, Task 11.8 — unified explainable header indicators.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_indicators.py -v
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
from app.services.email_header_service import MAX_HEADER_INDICATORS, parse_sender_headers
from app.services.model_loader import load_all_models

REQUIRED_INDICATOR_KEYS = {
    "code",
    "category",
    "severity",
    "title",
    "description",
    "evidence_source",
    "evidence_trust",
    "confidence",
    "recommendation",
}


class EmailHeaderIndicatorsTests(unittest.TestCase):
    def _codes(self, res) -> set[str]:
        return {ind["code"] for ind in res.header_indicators}

    def test_01_no_suspicious_indicators_when_clean_and_trusted(self) -> None:
        raw = (
            "From: alice@example.com\n"
            "Reply-To: alice@example.com\n"
            "Return-Path: <alice@example.com>\n"
            "Message-ID: <m1@example.com>\n"
            "Received: from a.example by mx.trusted.example with ESMTPS id r1; Mon, 31 Dec 2026 09:00:00 +0000\n"
            "Authentication-Results: mx.trusted.example; spf=pass smtp.mailfrom=example.com; "
            "dkim=pass header.d=example.com; dmarc=pass (p=reject) header.from=example.com"
        )
        res = parse_sender_headers(raw, trusted_authserv_ids=frozenset({"mx.trusted.example"}))
        s = res.header_security_summary
        self.assertEqual(s["assessment"], "no_significant_indicators")
        self.assertEqual(s["high_count"], 0)
        self.assertEqual(s["medium_count"], 0)
        self.assertEqual(s["low_count"], 0)

    def test_02_from_reply_to_mismatch_indicator(self) -> None:
        res = parse_sender_headers("From: a@bank.example\nReply-To: b@evil.example")
        ind = next(i for i in res.header_indicators if i["code"] == "FROM_REPLY_TO_DOMAIN_MISMATCH")
        self.assertEqual(ind["category"], "sender_identity")
        self.assertEqual(ind["severity"], "medium")
        self.assertEqual(set(ind.keys()), REQUIRED_INDICATOR_KEYS)

    def test_03_from_return_path_mismatch_indicator(self) -> None:
        res = parse_sender_headers("From: a@bank.example\nReturn-Path: <x@unrelated.org>")
        self.assertIn("FROM_RETURN_PATH_DOMAIN_MISMATCH", self._codes(res))

    def test_04_multiple_sender_ambiguity(self) -> None:
        res = parse_sender_headers("From: a@example.com, b@example.org")
        self.assertIn("AMBIGUOUS_OR_MULTIPLE_SENDER_HEADERS", self._codes(res))

    def test_05_malformed_received_indicator(self) -> None:
        res = parse_sender_headers("From: a@example.com\nReceived: garbage line")
        self.assertIn("MALFORMED_RECEIVED_HEADER", self._codes(res))

    def test_06_missing_message_id_indicator(self) -> None:
        res = parse_sender_headers("From: a@example.com")
        ind = next(i for i in res.header_indicators if i["code"] == "MISSING_MESSAGE_ID")
        self.assertEqual(ind["severity"], "info")

    def test_07_and_08_spf_failure_and_unverified_claim(self) -> None:
        raw_fail = "Authentication-Results: mx.example; spf=fail smtp.mailfrom=example.com"
        ind_unv = next(i for i in parse_sender_headers(raw_fail).header_indicators if i["code"] == "SPF_REPORTED_FAIL")
        self.assertEqual(ind_unv["severity"], "medium")  # capped when unverified!
        self.assertEqual(ind_unv["evidence_trust"], "unverified")
        self.assertEqual(ind_unv["confidence"], "low")

        ind_tr = next(
            i
            for i in parse_sender_headers(raw_fail, trusted_authserv_ids=frozenset({"mx.example"})).header_indicators
            if i["code"] == "SPF_REPORTED_FAIL"
        )
        self.assertEqual(ind_tr["severity"], "high")
        self.assertEqual(ind_tr["evidence_trust"], "trusted")

        raw_pass = "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=example.com"
        self.assertIn("SPF_CLAIM_UNVERIFIED", self._codes(parse_sender_headers(raw_pass)))

    def test_09_conflicting_spf_claims(self) -> None:
        raw = "Authentication-Results: mx.example; spf=pass\nReceived-SPF: fail"
        ind = next(i for i in parse_sender_headers(raw).header_indicators if i["code"] == "SPF_CONFLICTING_RESULTS")
        self.assertEqual(ind["severity"], "medium")
        self.assertEqual(ind["evidence_trust"], "conflicting")

    def test_10_dkim_failure_indicator(self) -> None:
        raw = "Authentication-Results: mx.example; dkim=fail header.d=example.com"
        ind = next(i for i in parse_sender_headers(raw).header_indicators if i["code"] == "DKIM_REPORTED_FAIL")
        self.assertEqual(ind["severity"], "medium")
        self.assertEqual(ind["evidence_trust"], "unverified")

    def test_11_dkim_signature_without_verified_result(self) -> None:
        raw = "DKIM-Signature: v=1; a=rsa-sha256; d=example.com; s=s1; b=sig"
        ind = next(i for i in parse_sender_headers(raw).header_indicators if i["code"] == "DKIM_SIGNATURE_UNVERIFIED")
        self.assertEqual(ind["severity"], "info")
        self.assertEqual(ind["evidence_trust"], "unverified")

    def test_12_conflicting_dkim_claims(self) -> None:
        raw = "Authentication-Results: mx1.example; dkim=pass\nAuthentication-Results: mx2.example; dkim=fail"
        self.assertIn("DKIM_CONFLICTING_RESULTS", self._codes(parse_sender_headers(raw)))

    def test_13_and_14_dmarc_failure_and_unverified_claim(self) -> None:
        raw_fail = "Authentication-Results: mx.example; dmarc=fail header.from=example.com"
        ind = next(i for i in parse_sender_headers(raw_fail).header_indicators if i["code"] == "DMARC_REPORTED_FAIL")
        self.assertEqual(ind["severity"], "medium")
        self.assertEqual(ind["evidence_trust"], "unverified")

        raw_pass = "Authentication-Results: mx.google.com; dmarc=pass (p=reject spf=pass dkim=pass) header.from=example.com"
        codes = self._codes(parse_sender_headers(raw_pass))
        self.assertIn("DMARC_CLAIM_UNVERIFIED", codes)
        self.assertIn("DMARC_ALIGNMENT_REPORTED", codes)

    def test_15_missing_authentication_evidence_insufficient_evidence(self) -> None:
        res = parse_sender_headers("From: alice@example.com\nMessage-ID: <m1@example.com>")
        codes = self._codes(res)
        self.assertIn("SPF_EVIDENCE_MISSING", codes)
        self.assertIn("DKIM_EVIDENCE_MISSING", codes)
        self.assertIn("DMARC_EVIDENCE_MISSING", codes)
        self.assertEqual(res.header_security_summary["assessment"], "insufficient_evidence")
        self.assertEqual(res.header_security_summary["high_count"], 0)

    def test_16_duplicate_indicator_suppression(self) -> None:
        raw = (
            "From: a@example.com\n"
            "From: b@example.org\n"
            "Received: garbage\n"
            "Received: more garbage\n"
            "Received: garbage"
        )
        codes = [i["code"] for i in parse_sender_headers(raw).header_indicators]
        self.assertEqual(len(codes), len(set(codes)))

    def test_17_and_18_summary_counts_match_indicators(self) -> None:
        raw = (
            "From: secret.alice@bank.example\n"
            "Reply-To: secret.bob@other.example\n"
            "Authentication-Results: mx.example; spf=fail smtp.mailfrom=bank.example; dkim=fail; dmarc=fail"
        )
        res = parse_sender_headers(raw)
        s = res.header_security_summary
        self.assertEqual(s["indicator_count"], len(res.header_indicators))
        self.assertEqual(s["high_count"] + s["medium_count"] + s["low_count"] + s["info_count"], s["indicator_count"])
        self.assertEqual(s["assessment"], "indicators_detected")

    def test_19_no_raw_email_addresses_in_explanations(self) -> None:
        raw = (
            "From: private.alice@bank.example\n"
            "Reply-To: private.bob@other.example\n"
            "Return-Path: <private.rp@third.example>\n"
            "Authentication-Results: mx.example; spf=fail smtp.mailfrom=private.rp@third.example; "
            "dkim=fail header.i=private.alice@bank.example; dmarc=fail header.from=private.alice@bank.example"
        )
        blob = str(parse_sender_headers(raw).header_indicators).lower()
        for addr in ("private.alice@bank.example", "private.bob@other.example", "private.rp@third.example"):
            self.assertNotIn(addr, blob)

    def test_20_indicator_output_size_limits(self) -> None:
        raw = (
            "From: a@example.com\n"
            "From: b@example.org\n"
            "Reply-To: c@other.example\n"
            "Return-Path: <d@third.example>\n"
            "Received: garbage\n"
            "Message-ID: bad\n"
            "Authentication-Results: mx.example; spf=fail; dkim=fail; dmarc=fail"
        )
        res = parse_sender_headers(raw)
        self.assertLessEqual(len(res.header_indicators), MAX_HEADER_INDICATORS)
        self.assertIn("header_indicators", res.to_dict())
        self.assertIn("header_security_summary", res.to_dict())

    def test_21_no_network_or_dns_dependency(self) -> None:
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

    def test_22_and_23_existing_analyses_and_email_v1_unchanged(self) -> None:
        raw = (
            "From: Bank <alerts@bank.example>\n"
            "Reply-To: other@evil.example\n"
            "Authentication-Results: mx.google.com; spf=pass; dkim=pass; dmarc=pass"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.spf_analysis["status"], "pass")
        self.assertEqual(res.dkim_analysis["status"], "pass")
        self.assertEqual(res.dmarc_analysis["status"], "pass")
        self.assertEqual(res.sender_mismatch_analysis["from_reply_to"]["status"], "mismatch")

        models = load_all_models()
        pred = detect_email("Standup notes", "Hi team, agenda attached for tomorrow's sync.", models)
        self.assertEqual(pred.detection_type, "email")
        self.assertIn(pred.prediction, ("legitimate", "phishing"))


if __name__ == "__main__":
    unittest.main()
