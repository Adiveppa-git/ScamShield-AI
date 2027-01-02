"""Unit and API tests for Milestone 11, Task 11.1 — Email Header Input Support.

Verifies optional `raw_headers` validation, backward compatibility, privacy-minimal
MongoDB persistence (raw headers NEVER stored), and unchanged Email V1 ML predictions.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_email_header_input.py -v
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app
from app.schemas.detection import EMAIL_HEADERS_MAX_CHARS, EmailDetectionRequest
from app.services.model_loader import load_all_models
from tests.test_detection import TEST_SECRET, FakeUsersCollection, asgi_request

SAMPLE_SUBJECT = "Weekly engineering standup notes"
SAMPLE_BODY = "Hi team, please review the agenda before tomorrow's sync at 10am."
SAMPLE_HEADERS = (
    "From: Alice <alice@example.com>\r\n"
    "To: Team <team@example.com>\r\n"
    "Subject: Weekly engineering standup notes\r\n"
    "Date: Mon, 31 Dec 2026 09:00:00 +0000\r\n"
    "Message-ID: <msg-123@example.com>"
)


class EmailHeaderSchemaTests(unittest.TestCase):
    def test_existing_request_without_headers_is_valid(self) -> None:
        req = EmailDetectionRequest(subject=SAMPLE_SUBJECT, body=SAMPLE_BODY)
        self.assertIsNone(req.raw_headers)

    def test_explicit_none_headers_is_valid(self) -> None:
        req = EmailDetectionRequest(subject=SAMPLE_SUBJECT, body=SAMPLE_BODY, raw_headers=None)
        self.assertIsNone(req.raw_headers)

    def test_valid_raw_headers_accepted_and_trimmed(self) -> None:
        req = EmailDetectionRequest(
            subject=SAMPLE_SUBJECT,
            body=SAMPLE_BODY,
            raw_headers=f"\n{SAMPLE_HEADERS}\n",
        )
        self.assertEqual(req.raw_headers, SAMPLE_HEADERS)

    def test_empty_and_whitespace_headers_rejected(self) -> None:
        for bad in ("", "   ", "\r\n\t "):
            with self.assertRaises(ValidationError):
                EmailDetectionRequest(subject=SAMPLE_SUBJECT, body=SAMPLE_BODY, raw_headers=bad)

    def test_oversized_headers_rejected_and_boundary_accepted(self) -> None:
        exact = "X-Test: " + ("a" * (EMAIL_HEADERS_MAX_CHARS - 8))
        self.assertEqual(len(exact), EMAIL_HEADERS_MAX_CHARS)
        req = EmailDetectionRequest(subject=SAMPLE_SUBJECT, body=SAMPLE_BODY, raw_headers=exact)
        self.assertEqual(len(req.raw_headers or ""), EMAIL_HEADERS_MAX_CHARS)

        over = "X-Test: " + ("a" * (EMAIL_HEADERS_MAX_CHARS - 7))
        self.assertEqual(len(over), EMAIL_HEADERS_MAX_CHARS + 1)
        with self.assertRaises(ValidationError):
            EmailDetectionRequest(subject=SAMPLE_SUBJECT, body=SAMPLE_BODY, raw_headers=over)

    def test_null_byte_headers_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            EmailDetectionRequest(
                subject=SAMPLE_SUBJECT,
                body=SAMPLE_BODY,
                raw_headers="From: user@example.com\x00Subject: Hi",
            )


class EmailHeaderAPITests(unittest.IsolatedAsyncioTestCase):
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

        fake_history = MagicMock()
        fake_history.insert_one = AsyncMock(side_effect=_capture_insert)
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

        code_r, _ = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/register",
            json_body={
                "name": "Header Tester",
                "email": "header-test@example.com",
                "password": "StrongPassword!123",
            },
        )
        self.assertEqual(code_r, 201)
        code_l, body_l = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "header-test@example.com", "password": "StrongPassword!123"},
        )
        self.assertEqual(code_l, 200)
        token = json.loads(body_l)["access_token"]
        self.auth_headers = {"Authorization": f"Bearer {token}"}

    async def test_email_v1_prediction_unchanged_and_headers_not_persisted(self) -> None:
        code_base, body_base = await asgi_request(
            self.app,
            "POST",
            "/api/v1/detect/email",
            json_body={"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY},
            headers=self.auth_headers,
        )
        self.assertEqual(code_base, 200)
        res_base = json.loads(body_base)

        code_hdr, body_hdr = await asgi_request(
            self.app,
            "POST",
            "/api/v1/detect/email",
            json_body={
                "subject": SAMPLE_SUBJECT,
                "body": SAMPLE_BODY,
                "raw_headers": SAMPLE_HEADERS,
            },
            headers=self.auth_headers,
        )
        self.assertEqual(code_hdr, 200)
        res_hdr = json.loads(body_hdr)

        # ML prediction, confidence, probabilities, risk & explanation MUST be identical
        for field in (
            "detection_type",
            "prediction",
            "predicted_class",
            "confidence",
            "model_confidence",
            "probabilities",
            "risk_score",
            "risk_level",
            "reasons",
            "suspicious_indicators",
            "explanation",
            "model_name",
        ):
            self.assertEqual(res_hdr[field], res_base[field], f"Field changed: {field}")

        # Verify raw_headers NEVER stored in MongoDB history document
        self.assertEqual(len(self.saved_history_docs), 2)
        saved_doc = self.saved_history_docs[-1]
        saved_serialized = json.dumps(saved_doc, default=str)
        self.assertNotIn("raw_headers", saved_doc)
        self.assertNotIn("msg-123@example.com", saved_serialized)
        self.assertNotIn("alice@example.com", saved_serialized)
        self.assertEqual(saved_doc["input_summary"], self.saved_history_docs[0]["input_summary"])

    async def test_api_rejects_empty_oversized_and_null_byte_headers(self) -> None:
        invalid_payloads = [
            {"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": ""},
            {"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": "   \n  "},
            {"subject": SAMPLE_SUBJECT, "body": SAMPLE_BODY, "raw_headers": "From: a@b\x00.com"},
            {
                "subject": SAMPLE_SUBJECT,
                "body": SAMPLE_BODY,
                "raw_headers": "X-Pad: " + ("z" * (EMAIL_HEADERS_MAX_CHARS + 10)),
            },
        ]
        for payload in invalid_payloads:
            code, _ = await asgi_request(
                self.app,
                "POST",
                "/api/v1/detect/email",
                json_body=payload,
                headers=self.auth_headers,
            )
            self.assertEqual(code, 422, f"Expected 422 for payload with len={len(payload['raw_headers'])}")
        self.assertEqual(len(self.saved_history_docs), 0)

    async def test_api_requires_subject_or_body_even_with_headers(self) -> None:
        code, _ = await asgi_request(
            self.app,
            "POST",
            "/api/v1/detect/email",
            json_body={"subject": "", "body": "", "raw_headers": SAMPLE_HEADERS},
            headers=self.auth_headers,
        )
        self.assertEqual(code, 422)


if __name__ == "__main__":
    unittest.main()
