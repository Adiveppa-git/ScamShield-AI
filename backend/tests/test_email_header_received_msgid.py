"""Unit tests for Milestone 11, Task 11.3 — `Received` and `Message-ID` header analysis.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_received_msgid.py -v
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
from app.services.email_header_service import (
    MAX_RECEIVED_HEADERS,
    MESSAGE_ID_IDENTITY_NOTE,
    RECEIVED_TRUST_NOTE,
    EmailHeaderParseError,
    parse_sender_headers,
)


class ReceivedAndMessageIdTests(unittest.TestCase):
    def test_01_one_valid_received_header(self) -> None:
        raw = (
            "From: alice@example.com\r\n"
            "Received: from mail.sender.example (mail.sender.example [198.51.100.10])\r\n"
            " by mx.receiver.example with ESMTPS id abc123def\r\n"
            " for <bob@receiver.example>; Mon, 31 Dec 2026 09:00:00 +0000"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, 1)
        self.assertEqual(len(res.received_entries), 1)
        hop = res.received_entries[0]
        self.assertEqual(hop["index"], 0)
        self.assertEqual(hop["from_host"], "mail.sender.example")
        self.assertEqual(hop["by_host"], "mx.receiver.example")
        self.assertEqual(hop["with_protocol"], "ESMTPS")
        self.assertEqual(hop["id"], "abc123def")
        self.assertEqual(hop["for_address"], "bob@receiver.example")
        self.assertTrue(hop["timestamp_valid"])
        self.assertEqual(hop["timestamp"], "2026-12-31T09:00:00+00:00")
        self.assertEqual(hop["missing_components"], [])
        self.assertFalse(hop["is_duplicate"])
        self.assertEqual(hop["trust_status"], "unverified")
        self.assertEqual(res.received_trust_note, RECEIVED_TRUST_NOTE)

    def test_02_multiple_received_headers_and_03_order_preservation(self) -> None:
        raw = (
            "From: alice@example.com\n"
            "Received: from relay2.example by mx.dest.example with ESMTPS id hop2; Mon, 31 Dec 2026 09:05:00 +0000\n"
            "Received: from relay1.example by relay2.example with ESMTP id hop1; Mon, 31 Dec 2026 09:02:00 +0000\n"
            "Received: from client.example by relay1.example with SMTP id hop0; Mon, 31 Dec 2026 09:00:00 +0000"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, 3)
        self.assertEqual([e["id"] for e in res.received_entries], ["hop2", "hop1", "hop0"])
        self.assertEqual([e["index"] for e in res.received_entries], [0, 1, 2])
        self.assertEqual([e["by_host"] for e in res.received_entries], ["mx.dest.example", "relay2.example", "relay1.example"])

    def test_04_missing_received_header(self) -> None:
        raw = "From: alice@example.com\nSubject: No received"
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, 0)
        self.assertEqual(res.received_entries, [])
        self.assertEqual(res.received_parse_warnings, [])

    def test_05_malformed_received_header(self) -> None:
        raw = "From: alice@example.com\nReceived: completely garbage text without structure"
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, 1)
        hop = res.received_entries[0]
        self.assertIn("received_malformed_or_unrecognized", hop["warnings"])
        self.assertIn("received_missing_timestamp", hop["warnings"])
        self.assertIsNone(hop["from_host"])
        self.assertIsNone(hop["by_host"])
        self.assertFalse(hop["timestamp_valid"])

    def test_06_missing_received_components(self) -> None:
        raw = "From: alice@example.com\nReceived: by mx.receiver.example; Mon, 31 Dec 2026 09:00:00 +0000"
        res = parse_sender_headers(raw)
        hop = res.received_entries[0]
        self.assertIsNone(hop["from_host"])
        self.assertEqual(hop["by_host"], "mx.receiver.example")
        self.assertIn("from", hop["missing_components"])
        self.assertIn("with", hop["missing_components"])
        self.assertIn("id", hop["missing_components"])
        self.assertNotIn("by", hop["missing_components"])
        self.assertNotIn("timestamp", hop["missing_components"])

    def test_07_duplicate_received_headers(self) -> None:
        line = "Received: from a.example by b.example with ESMTP id dup1; Mon, 31 Dec 2026 09:00:00 +0000"
        raw = f"From: alice@example.com\n{line}\n{line}"
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, 2)
        self.assertFalse(res.received_entries[0]["is_duplicate"])
        self.assertTrue(res.received_entries[1]["is_duplicate"])
        self.assertIn("received_duplicate_entries_detected", res.received_parse_warnings)

    def test_08_received_header_cap(self) -> None:
        hops = [
            f"Received: from h{i}.example by h{i+1}.example with ESMTP id id{i}; Mon, 31 Dec 2026 09:00:00 +0000"
            for i in range(MAX_RECEIVED_HEADERS + 6)
        ]
        raw = "From: alice@example.com\n" + "\n".join(hops)
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_count, MAX_RECEIVED_HEADERS + 6)
        self.assertEqual(len(res.received_entries), MAX_RECEIVED_HEADERS)
        self.assertIn("received_headers_truncated", res.received_parse_warnings)

    def test_09_valid_received_timestamp(self) -> None:
        raw = "Received: from a.example by b.example with ESMTP id t1; Mon, 31 Dec 2026 14:30:15 +0530"
        res = parse_sender_headers(raw)
        hop = res.received_entries[0]
        self.assertTrue(hop["timestamp_valid"])
        self.assertEqual(hop["timestamp"], "2026-12-31T14:30:15+05:30")

    def test_10_invalid_received_timestamp(self) -> None:
        raw = "Received: from a.example by b.example with ESMTP id t2; not-a-real-timestamp"
        res = parse_sender_headers(raw)
        hop = res.received_entries[0]
        self.assertFalse(hop["timestamp_valid"])
        self.assertIsNone(hop["timestamp"])
        self.assertIn("received_invalid_timestamp", hop["warnings"])

    def test_11_valid_message_id_and_12_domain_extraction(self) -> None:
        raw = "From: alice@example.com\nMessage-ID: <202612310900.abc123@Mail.Example.ORG>"
        res = parse_sender_headers(raw)
        self.assertTrue(res.message_id_present)
        self.assertTrue(res.message_id_valid)
        self.assertEqual(res.message_id, "<202612310900.abc123@mail.example.org>")
        self.assertEqual(res.message_id_domain, "mail.example.org")
        self.assertEqual(res.message_id_warnings, [])
        self.assertEqual(res.message_id_identity_note, MESSAGE_ID_IDENTITY_NOTE)

    def test_13_missing_message_id(self) -> None:
        res = parse_sender_headers("From: alice@example.com")
        self.assertFalse(res.message_id_present)
        self.assertFalse(res.message_id_valid)
        self.assertIsNone(res.message_id)
        self.assertIsNone(res.message_id_domain)
        self.assertIn("message_id_missing", res.message_id_warnings)

    def test_14_empty_message_id(self) -> None:
        res = parse_sender_headers("From: alice@example.com\nMessage-ID:   ")
        self.assertTrue(res.message_id_present)
        self.assertFalse(res.message_id_valid)
        self.assertIsNone(res.message_id)
        self.assertIn("message_id_empty", res.message_id_warnings)

    def test_15_duplicate_message_id(self) -> None:
        raw = (
            "From: alice@example.com\n"
            "Message-ID: <first@example.com>\n"
            "Message-ID: <second@example.org>"
        )
        res = parse_sender_headers(raw)
        self.assertTrue(res.message_id_present)
        self.assertTrue(res.message_id_valid)
        self.assertEqual(res.message_id, "<first@example.com>")
        self.assertIn("message_id_duplicate", res.message_id_warnings)

    def test_16_malformed_message_id(self) -> None:
        for bad in ("not-bracketed@example.com", "<missing-domain>", "<two@@example.com>", "<sp ace@example.com>", "<>"):
            res = parse_sender_headers(f"From: alice@example.com\nMessage-ID: {bad}")
            self.assertTrue(res.message_id_present, bad)
            self.assertFalse(res.message_id_valid, bad)
            self.assertIsNone(res.message_id, bad)
            self.assertIn("message_id_malformed", res.message_id_warnings, bad)

    def test_17_message_id_with_unusual_domain(self) -> None:
        raw = "From: alice@example.com\nMessage-ID: <abc123@[198.51.100.5]>"
        res = parse_sender_headers(raw)
        self.assertTrue(res.message_id_present)
        self.assertTrue(res.message_id_valid)
        self.assertEqual(res.message_id_domain, "[198.51.100.5]")
        self.assertIn("message_id_unusual_domain_structure", res.message_id_warnings)

        raw_deep = "From: alice@example.com\nMessage-ID: <abc@a.b.c.123.example.com>"
        res_deep = parse_sender_headers(raw_deep)
        self.assertTrue(res_deep.message_id_valid)
        self.assertIn("message_id_unusual_domain_structure", res_deep.message_id_warnings)

    def test_18_forged_looking_received_treated_as_untrusted(self) -> None:
        raw = (
            "From: alice@example.com\n"
            "Received: from trusted.bank.example (verified!) by localhost with ESMTP id fake1; Mon, 31 Dec 2026 09:00:00 +0000"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.received_entries[0]["trust_status"], "unverified")
        self.assertIn("forged", res.received_trust_note.lower())
        # Ensure no raw PII leaks into warning codes
        self.assertNotIn("alice@example.com", " ".join(res.received_parse_warnings))
        self.assertNotIn("trusted.bank.example", " ".join(res.received_parse_warnings))

    def test_19_oversized_input_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Received: " + ("x" * EMAIL_HEADERS_MAX_CHARS))

    def test_20_null_byte_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("Received: from a\x00.example by b.example\nMessage-ID: <a@b.com>")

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
        forbidden = {"socket", "urllib", "http", "requests", "httpx", "dns", "dnspython", "aiohttp", "smtplib"}
        self.assertEqual(imported & forbidden, set())

    def test_22_to_dict_contains_all_additive_fields(self) -> None:
        res = parse_sender_headers("From: a@example.com").to_dict()
        for key in (
            "received_count",
            "received_entries",
            "received_parse_warnings",
            "received_trust_note",
            "message_id",
            "message_id_domain",
            "message_id_present",
            "message_id_valid",
            "message_id_warnings",
            "message_id_identity_note",
        ):
            self.assertIn(key, res)


if __name__ == "__main__":
    unittest.main()
