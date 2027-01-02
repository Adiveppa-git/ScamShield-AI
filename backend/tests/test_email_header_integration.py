"""End-to-end API integration tests for Milestone 11, Task 11.9.

Verifies `POST /api/v1/detect/email` with optional `raw_headers`:
- Additive `header_analysis` returned with all Task 11.2–11.8 sections.
- Email V1 prediction, confidence, probabilities, and risk_score strictly unchanged.
- Header-analysis failure never corrupts successful content-based detection.
- Raw headers and parsed personal data are NEVER persisted in MongoDB or logged.
- Authentication & user isolation remain intact.
- Zero DNS or network imports.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_integration.py -v
"""

from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from bson import ObjectId

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app
from app.schemas.detection import EMAIL_HEADERS_MAX_CHARS
from app.services.model_loader import load_all_models
from tests.test_detection import TEST_SECRET, FakeUsersCollection, asgi_request

SAMPLE_SUBJECT = "Weekly project sync"
SAMPLE_BODY = "Hi team, please review the agenda before tomorrow morning."
SAMPLE_VALID_HEADERS = (
    "From: Private Sender <private.sender@bank.example>\r\n"
    "Reply-To: Reply Collector <reply.collector@other.example>\r\n"
    "Return-Path: <bounce.secret@mail.bank.example>\r\n"
    "Message-ID: <unique-msg-999@bank.example>\r\n"
    "Received: from mail.bank.example by mx.receiver.example with ESMTPS id hop1; Mon, 31 Dec 2026 09:00:00 +0000\r\n"
    "Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=bank.example; "
    "dkim=pass header.d=bank.example header.s=sel1; dmarc=pass (p=reject sp=reject dis=none) header.from=bank.example"
)


class EmailHeaderIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.models = load_all_models()

    async def asyncSetUp(self) -> None:
        self.users_col = FakeUsersCollection()
        self.saved_history_docs: list[dict] = []

        async def _capture_insert(doc: dict):
            oid = ObjectId()
            stored = dict(doc)
            stored["_id"] = oid
            self.saved_history_docs.append(stored)
            return MagicMock(inserted_id=oid)

        async def _fake_find_one(query: dict, projection=None):
            for doc in self.saved_history_docs:
                if doc["_id"] == query.get("_id") and doc["user_id"] == query.get("user_id"):
                    return doc
            return None

        fake_history = MagicMock()
        fake_history.insert_one = AsyncMock(side_effect=_capture_insert)
        fake_history.find_one = AsyncMock(side_effect=_fake_find_one)
        fake_db = MagicMock()
        fake_db.__getitem__.side_effect = (
            lambda name: self.users_col
            if name == USERS_COLLECTION
            else (fake_history if name == ANALYSIS_HISTORY_COLLECTION else MagicMock())
        )
        self.settings = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://unused.invalid:27017",
            MONGODB_DATABASE="unused",
            JWT_SECRET_KEY=TEST_SECRET,
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=60,
        )
        self.app = create_app(self.settings)
        self.app.state.mongo_db = fake_db
        self.app.state.ml_models = self.models

        self.token_a = await self._register_login("user-a@example.com", "User A")
        self.token_b = await self._register_login("user-b@example.com", "User B")

    async def _register_login(self, email: str, name: str) -> str:
        code_r, _ = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/register",
            json_body={"name": name, "email": email, "password": "StrongPassword!123"},
        )
        self.assertEqual(code_r, 201)
        code_l, body_l = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": "StrongPassword!123"},
        )
        self.assertEqual(code_l, 200)
        return json.loads(body_l)["access_token"]

    async def test_01_without_headers_preserves_legacy_response(self) -> None:
        code, body = await asgi_request(
            self.app,
            "POST",
            "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY},
            headers={"Authorization": f"Bearer {self.token_a}"},
        )
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertIsNone(data.get("header_analysis"))
        self.assertEqual(data["detection_type"], "email")

    async def test_02_with_valid_headers_returns_full_analysis_and_unchanged_v1(self) -> None:
        auth = {"Authorization": f"Bearer {self.token_a}"}
        _, base_body = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY},
            headers=auth,
        )
        base = json.loads(base_body)

        code, hdr_body = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={
                "subject": SAMPLE_SUBJECT,
                "body": SAMPLE_BODY,
                "raw_headers": SAMPLE_VALID_HEADERS,
            },
            headers=auth,
        )
        self.assertEqual(code, 200)
        res = json.loads(hdr_body)

        # Email V1 prediction, confidence, probabilities & risk score MUST be identical
        for field in (
            "prediction", "predicted_class", "confidence", "model_confidence",
            "probabilities", "risk_score", "risk_level", "reasons",
            "suspicious_indicators", "explanation", "model_name",
        ):
            self.assertEqual(res[field], base[field], f"Unexpected change in {field}")

        ha = res["header_analysis"]
        self.assertIsInstance(ha, dict)
        self.assertTrue(ha["analysis_available"])
        for key in (
            "from_addresses", "reply_to_addresses", "return_path_addresses",
            "received_count", "received_entries", "message_id", "message_id_valid",
            "sender_mismatch_analysis", "spf_analysis", "dkim_analysis",
            "dmarc_analysis", "header_indicators", "header_security_summary",
        ):
            self.assertIn(key, ha)

        # Familiar provider must stay unverified (fail-closed)
        self.assertEqual(ha["spf_analysis"]["evidence_trust"], "unverified")
        self.assertEqual(ha["dkim_analysis"]["evidence_trust"], "unverified")
        self.assertEqual(ha["dmarc_analysis"]["evidence_trust"], "unverified")
        self.assertEqual(ha["sender_mismatch_analysis"]["from_reply_to"]["status"], "mismatch")

        # MongoDB history MUST NOT store raw_headers or header_analysis or personal emails
        saved = self.saved_history_docs[-1]
        saved_json = json.dumps(saved, default=str)
        self.assertNotIn("raw_headers", saved)
        self.assertNotIn("header_analysis", saved)
        self.assertNotIn("private.sender@bank.example", saved_json)
        self.assertNotIn("reply.collector@other.example", saved_json)
        self.assertNotIn("unique-msg-999@bank.example", saved_json)

        # Cross-user isolation: User B gets 404 on User A's saved analysis
        code_b, _ = await asgi_request(
            self.app, "GET", f"/api/v1/history/{res['analysis_id']}",
            headers={"Authorization": f"Bearer {self.token_b}"},
        )
        self.assertEqual(code_b, 404)

    async def test_03_missing_optional_headers_and_04_malformed_headers(self) -> None:
        auth = {"Authorization": f"Bearer {self.token_a}"}
        code_min, body_min = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": "Subject: Minimal"},
            headers=auth,
        )
        self.assertEqual(code_min, 200)
        ha_min = json.loads(body_min)["header_analysis"]
        self.assertTrue(ha_min["analysis_available"])
        self.assertEqual(ha_min["spf_analysis"]["evidence_trust"], "unavailable")

        code_mal, body_mal = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": "BrokenNoColonLine"},
            headers=auth,
        )
        self.assertEqual(code_mal, 200)
        ha_mal = json.loads(body_mal)["header_analysis"]
        self.assertTrue(ha_mal["analysis_available"])
        self.assertIn("malformed_header_line_skipped", ha_mal["parse_warnings"])

    async def test_05_oversized_and_06_null_byte_rejection(self) -> None:
        auth = {"Authorization": f"Bearer {self.token_a}"}
        code_big, _ = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={
                "subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY,
                "raw_headers": "X-Pad: " + ("a" * EMAIL_HEADERS_MAX_CHARS),
            },
            headers=auth,
        )
        self.assertEqual(code_big, 422)

        code_nul, _ = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={
                "subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY,
                "raw_headers": "From: a@example.com\x00Subject: Hi",
            },
            headers=auth,
        )
        self.assertEqual(code_nul, 422)

    async def test_18_header_analysis_failure_preserves_content_detection_and_20_no_raw_logs(self) -> None:
        auth = {"Authorization": f"Bearer {self.token_a}"}
        with patch(
            "app.api.v1.detection.parse_sender_headers",
            side_effect=RuntimeError("sensitive-internal-detail private.sender@bank.example"),
        ), self.assertLogs("scamshield_ai.detection", level="WARNING") as logs:
            code, body = await asgi_request(
                self.app, "POST", "/api/v1/detect/email",
                json_body={
                    "subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY,
                    "raw_headers": SAMPLE_VALID_HEADERS,
                },
                headers=auth,
            )

        self.assertEqual(code, 200)
        res = json.loads(body)
        self.assertEqual(res["detection_type"], "email")
        self.assertIn(res["prediction"], ("legitimate", "phishing"))
        self.assertFalse(res["header_analysis"]["analysis_available"])
        self.assertNotIn("sensitive-internal-detail", json.dumps(res))
        joined_logs = " ".join(logs.output)
        self.assertNotIn("private.sender@bank.example", joined_logs)
        self.assertNotIn("sensitive-internal-detail", joined_logs)

    async def test_21_requires_authentication(self) -> None:
        code, _ = await asgi_request(
            self.app, "POST", "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": SAMPLE_VALID_HEADERS},
        )
        self.assertEqual(code, 401)

    def test_22_no_dns_or_network_dependency(self) -> None:
        for rel in ("app/api/v1/detection.py", "app/services/email_header_service.py"):
            src = (BACKEND_DIR / rel).read_text(encoding="utf-8")
            tree = ast.parse(src)
            imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported.add(alias.name.split(".")[0])
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported.add(node.module.split(".")[0])
            forbidden = {"socket", "urllib", "http", "requests", "httpx", "dns", "dnspython", "aiohttp", "smtplib"}
            self.assertEqual(imported & forbidden, set(), rel)


if __name__ == "__main__":
    unittest.main()
