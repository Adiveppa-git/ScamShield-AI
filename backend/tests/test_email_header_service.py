"""Unit tests for Milestone 11, Task 11.2 — `From`, `Reply-To`, `Return-Path` parser.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_service.py -v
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
    MAX_ADDRESSES_PER_FIELD,
    MAX_DUPLICATE_HEADERS_PER_FIELD,
    EmailHeaderParseError,
    parse_sender_headers,
)


class EmailHeaderServiceTests(unittest.TestCase):
    def test_01_normal_from_reply_to_return_path(self) -> None:
        raw = (
            "From: Alice Sender <Alice.Sender@Example.COM>\r\n"
            "Reply-To: Support Desk <Help@Example.org>\r\n"
            "Return-Path: <Bounces+123@Mail.Example.COM>\r\n"
            "Subject: Hello"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice.sender@example.com"])
        self.assertEqual(res.from_display_names, ["Alice Sender"])
        self.assertEqual(res.reply_to_addresses, ["help@example.org"])
        self.assertEqual(res.reply_to_display_names, ["Support Desk"])
        self.assertEqual(res.return_path_addresses, ["bounces+123@mail.example.com"])
        self.assertEqual(res.field_presence, {"from": True, "reply_to": True, "return_path": True})
        self.assertEqual(res.duplicate_fields, [])
        self.assertEqual(res.parse_warnings, [])

    def test_02_missing_reply_to(self) -> None:
        raw = "From: alice@example.com\nReturn-Path: <bounce@example.com>"
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice@example.com"])
        self.assertEqual(res.reply_to_addresses, [])
        self.assertEqual(res.reply_to_display_names, [])
        self.assertEqual(res.return_path_addresses, ["bounce@example.com"])
        self.assertEqual(res.field_presence, {"from": True, "reply_to": False, "return_path": True})
        self.assertEqual(res.parse_warnings, [])

    def test_03_missing_return_path(self) -> None:
        raw = "From: alice@example.com\nReply-To: reply@example.com"
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice@example.com"])
        self.assertEqual(res.reply_to_addresses, ["reply@example.com"])
        self.assertEqual(res.return_path_addresses, [])
        self.assertEqual(res.field_presence, {"from": True, "reply_to": True, "return_path": False})
        self.assertEqual(res.parse_warnings, [])

    def test_04_missing_all_three_fields(self) -> None:
        raw = "Subject: Status update\nDate: Mon, 31 Dec 2026 09:00:00 +0000"
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, [])
        self.assertEqual(res.reply_to_addresses, [])
        self.assertEqual(res.return_path_addresses, [])
        self.assertEqual(res.field_presence, {"from": False, "reply_to": False, "return_path": False})
        self.assertEqual(res.duplicate_fields, [])

    def test_05_folded_multiline_header_values(self) -> None:
        raw = (
            "From: Security Operations\r\n"
            "  Team <secops@example.com>\r\n"
            "Reply-To: Incident\r\n"
            "\tResponse <ir@example.org>\r\n"
            "Return-Path:\r\n"
            " <bounce@example.com>"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["secops@example.com"])
        self.assertEqual(res.from_display_names, ["Security Operations Team"])
        self.assertEqual(res.reply_to_addresses, ["ir@example.org"])
        self.assertEqual(res.reply_to_display_names, ["Incident Response"])
        self.assertEqual(res.return_path_addresses, ["bounce@example.com"])

    def test_06_encoded_and_internationalized_display_names(self) -> None:
        # "José García" in RFC 2047 UTF-8 Base64 + direct UTF-8 display name
        raw = (
            "From: =?UTF-8?B?Sm9zw6kgR2FyY8OtYQ==?= <jose@example.com>\r\n"
            "Reply-To: =?UTF-8?Q?A=C3=A9ro_Support?= <support@example.fr>\r\n"
            "Return-Path: <bounce@example.com>"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["jose@example.com"])
        self.assertEqual(res.from_display_names, ["José García"])
        self.assertEqual(res.reply_to_addresses, ["support@example.fr"])
        self.assertEqual(res.reply_to_display_names, ["Aéro Support"])

    def test_07_quoted_display_names(self) -> None:
        raw = (
            'From: "Doe, Jane (Support)" <jane@example.com>\r\n'
            'Reply-To: "Billing, Desk" <billing@example.com>'
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["jane@example.com"])
        self.assertEqual(res.from_display_names, ["Doe, Jane (Support)"])
        self.assertEqual(res.reply_to_addresses, ["billing@example.com"])
        self.assertEqual(res.reply_to_display_names, ["Billing, Desk"])

    def test_08_multiple_from_addresses(self) -> None:
        raw = "From: Alice <alice@example.com>, Bob <bob@example.org>"
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice@example.com", "bob@example.org"])
        self.assertEqual(res.from_display_names, ["Alice", "Bob"])

    def test_09_multiple_reply_to_addresses(self) -> None:
        raw = (
            "From: sender@example.com\n"
            "Reply-To: Help <help@example.com>, Sales <sales@example.org>"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.reply_to_addresses, ["help@example.com", "sales@example.org"])
        self.assertEqual(res.reply_to_display_names, ["Help", "Sales"])

    def test_10_duplicate_from_headers(self) -> None:
        raw = "From: alice@example.com\nFrom: bob@example.org"
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice@example.com", "bob@example.org"])
        self.assertIn("from", res.duplicate_fields)

    def test_11_duplicate_reply_to_headers(self) -> None:
        raw = "From: a@example.com\nReply-To: r1@example.com\nReply-To: r2@example.org"
        res = parse_sender_headers(raw)
        self.assertEqual(res.reply_to_addresses, ["r1@example.com", "r2@example.org"])
        self.assertIn("reply_to", res.duplicate_fields)

    def test_12_duplicate_return_path_headers(self) -> None:
        raw = "From: a@example.com\nReturn-Path: <b1@example.com>\nReturn-Path: <b2@example.org>"
        res = parse_sender_headers(raw)
        self.assertEqual(res.return_path_addresses, ["b1@example.com", "b2@example.org"])
        self.assertIn("return_path", res.duplicate_fields)

    def test_13_malformed_email_addresses_and_null_bounce(self) -> None:
        raw = (
            "From: Bad <not-an-email>\n"
            "Reply-To: Broken <a@@b.com>\n"
            "Return-Path: <>"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, [])
        self.assertEqual(res.reply_to_addresses, [])
        self.assertEqual(res.return_path_addresses, [])
        self.assertIn("malformed_address_skipped", res.parse_warnings)
        self.assertIn("return_path_null_bounce", res.parse_warnings)
        self.assertTrue(res.field_presence["return_path"])

    def test_14_empty_header_values(self) -> None:
        raw = "From:\nReply-To:   \nReturn-Path: "
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, [])
        self.assertEqual(res.reply_to_addresses, [])
        self.assertEqual(res.return_path_addresses, [])
        self.assertIn("from_empty_value", res.parse_warnings)
        self.assertIn("reply_to_empty_value", res.parse_warnings)
        self.assertIn("return_path_empty_value", res.parse_warnings)

    def test_15_null_byte_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("From: alice@example.com\x00\nSubject: Hi")

    def test_16_oversized_and_empty_input_rejection(self) -> None:
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("")
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers("   \r\n  ")
        oversized = "X-Pad: " + ("a" * EMAIL_HEADERS_MAX_CHARS)
        with self.assertRaises(EmailHeaderParseError):
            parse_sender_headers(oversized)

    def test_17_header_injection_and_malformed_lines(self) -> None:
        raw = (
            "MalformedLineNoColon\n"
            "From: Alice <alice@example.com>\n"
            "\n"
            "From: Attacker <evil@attacker.invalid>\n"
            "Return-Path: <evil@attacker.invalid>"
        )
        res = parse_sender_headers(raw)
        self.assertEqual(res.from_addresses, ["alice@example.com"])
        self.assertEqual(res.return_path_addresses, [])
        self.assertIn("malformed_header_line_skipped", res.parse_warnings)
        self.assertIn("embedded_blank_line_stopped_header_block", res.parse_warnings)
        # Ensure warning strings NEVER leak PII or raw values
        joined_warnings = " ".join(res.parse_warnings)
        self.assertNotIn("alice@example.com", joined_warnings)
        self.assertNotIn("attacker.invalid", joined_warnings)

    def test_18_duplicate_and_address_caps_enforced(self) -> None:
        dup_from = "\n".join(f"From: user{i}@example.com" for i in range(MAX_DUPLICATE_HEADERS_PER_FIELD + 5))
        res_dup = parse_sender_headers(dup_from)
        self.assertEqual(len(res_dup.from_addresses), MAX_DUPLICATE_HEADERS_PER_FIELD)
        self.assertIn("from_duplicate_headers_truncated", res_dup.parse_warnings)

        many_addrs = "Reply-To: " + ", ".join(f"u{i}@example.com" for i in range(MAX_ADDRESSES_PER_FIELD + 5))
        res_many = parse_sender_headers(many_addrs)
        self.assertEqual(len(res_many.reply_to_addresses), MAX_ADDRESSES_PER_FIELD)
        self.assertIn("reply_to_addresses_truncated", res_many.parse_warnings)

    def test_19_no_network_or_dns_dependencies(self) -> None:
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


if __name__ == "__main__":
    unittest.main()
