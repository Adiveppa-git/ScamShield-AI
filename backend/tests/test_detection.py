"""Comprehensive unit and API tests for Task 6.4 ML detection APIs.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests/test_detection.py -v
"""

from __future__ import annotations

import hashlib
import json
import math
import secrets
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.core.security import create_access_token
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app
from app.ml.url_detection.feature_extraction import STATIC_FEATURE_COLUMNS
from app.services.detection_service import detect_email, detect_message, detect_url
from app.services.model_loader import (
    EXPECTED_EMAIL_FEATURES,
    EXPECTED_MESSAGE_FEATURES,
    EXPECTED_URL_FEATURES,
    ModelLoadError,
    load_all_models,
)

TEST_SECRET = secrets.token_urlsafe(48)

EXPECTED_MD5 = {
    "app/ml/saved_models/email/email_phishing_model.joblib": "2FD0AC45117A51EE3EE8DCA1EA49D45B",
    "datasets/processed/final/email/email_vectorizer.joblib": "A9D0F6ED8A8850DB4ED13E61DD83B288",
    "app/ml/saved_models/message/message_scam_model.joblib": "6231EE48CB46E4E2889B6788EB761DF8",
    "datasets/processed/final/message/message_vectorizer.joblib": "04371053DBFD690280FD9122950D748D",
    "app/ml/saved_models/url/url_phishing_model.joblib": "40997FE5A8310FC3D1F6A268846C293F",
    "datasets/processed/final/url/url_feature_columns.json": "C16D89A2C71E07885A71710C423DA5A9",
}


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


async def asgi_request(
    app,
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    raw_headers = [(b"host", b"testserver")]
    if json_body is not None:
        raw_headers.append((b"content-type", b"application/json"))
        raw_headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))
    if headers:
        for k, v in headers.items():
            raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 80),
    }
    sent = False
    messages = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    code = 0
    resp_body = b""
    for msg in messages:
        if msg["type"] == "http.response.start":
            code = msg["status"]
        elif msg["type"] == "http.response.body":
            resp_body += msg.get("body", b"")
    return code, resp_body.decode("utf-8", errors="replace")


class FakeUsersCollection:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]):
        for existing in self.docs:
            if existing["email"] == doc["email"]:
                raise DuplicateKeyError("dup")
        stored = dict(doc)
        stored["_id"] = ObjectId()
        self.docs.append(stored)
        return MagicMock(inserted_id=stored["_id"])

    async def find_one(self, query: dict[str, Any], projection: dict[str, int] | None = None):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                res = dict(doc)
                if projection and projection.get("hashed_password") == 0:
                    res.pop("hashed_password", None)
                return res
        return None


def assert_valid_probabilities(tc: unittest.TestCase, data: dict[str, Any]) -> None:
    probs = data.get("probabilities")
    tc.assertIsInstance(probs, dict)
    tc.assertEqual(len(probs), 2)
    for val in probs.values():
        tc.assertTrue(math.isfinite(val))
        tc.assertGreaterEqual(val, 0.0)
        tc.assertLessEqual(val, 1.0)
    tc.assertAlmostEqual(sum(probs.values()), 1.0, places=4)
    conf = data.get("confidence")
    tc.assertIsNotNone(conf)
    tc.assertTrue(math.isfinite(conf))
    tc.assertEqual(conf, probs[data["prediction"]])


class DetectionModelAndAPITests(unittest.IsolatedAsyncioTestCase):
    """Tests covering model loading, inference, validation, auth, and regressions."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.models = load_all_models(BACKEND_DIR)

    def _build_app(self):
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://localhost:27017/",
            MONGODB_DATABASE="scamshield_ai",
            JWT_SECRET_KEY=TEST_SECRET,
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=60,
        )
        app = create_app(cfg)
        fake_users = FakeUsersCollection()
        fake_history = MagicMock()
        fake_history.insert_one = AsyncMock(side_effect=lambda _doc: MagicMock(inserted_id=ObjectId()))
        fake_db = MagicMock()
        fake_db.__getitem__.side_effect = (
            lambda name: fake_users if name == USERS_COLLECTION else (fake_history if name == ANALYSIS_HISTORY_COLLECTION else MagicMock())
        )
        fake_client = MagicMock()
        fake_client.admin.command = AsyncMock(return_value={"ok": 1.0})
        app.state.mongo_db = fake_db
        app.state.mongo_client = fake_client
        app.state.ml_models = self.models
        return app, cfg, fake_users

    async def _register_and_login(self, app) -> tuple[str, dict[str, Any]]:
        code_r, body_r = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/register",
            json_body={
                "name": "Detector Tester",
                "email": "detector@example.com",
                "password": "StrongPassword!123",
            },
        )
        self.assertEqual(code_r, 201)
        user = json.loads(body_r)
        code_l, body_l = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "detector@example.com", "password": "StrongPassword!123"},
        )
        self.assertEqual(code_l, 200)
        return json.loads(body_l)["access_token"], user

    # --- MODEL LOADING (1–5) ---
    def test_models_vectorizers_schema_and_md5_unchanged(self):
        self.assertEqual(self.models.email_n_features, EXPECTED_EMAIL_FEATURES)
        self.assertEqual(len(self.models.email_vectorizer.vocabulary_), EXPECTED_EMAIL_FEATURES)
        self.assertEqual(self.models.message_n_features, EXPECTED_MESSAGE_FEATURES)
        self.assertEqual(len(self.models.message_vectorizer.vocabulary_), EXPECTED_MESSAGE_FEATURES)
        self.assertEqual(self.models.url_n_features, EXPECTED_URL_FEATURES)
        self.assertEqual(list(self.models.url_feature_columns), STATIC_FEATURE_COLUMNS)

        for rel_path, expected in EXPECTED_MD5.items():
            actual = md5_file(BACKEND_DIR / rel_path)
            self.assertEqual(actual, expected, f"MD5 changed for {rel_path}")

    def test_missing_artifacts_fail_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ModelLoadError) as ctx:
                load_all_models(Path(tmp))
            self.assertIn("missing", str(ctx.exception).lower())

    # --- EMAIL SERVICE (6–10) ---
    def test_email_inference_legitimate_and_phishing(self):
        legit = detect_email(
            "Team meeting notes",
            "Hi team, here are the notes from this morning's standup. See you tomorrow.",
            self.models,
        )
        self.assertEqual(legit.detection_type, "email")
        self.assertEqual(legit.prediction, "legitimate")
        self.assertEqual(legit.predicted_class, 0)
        self.assertEqual(legit.suspicious_indicators, [])
        assert_valid_probabilities(self, legit.model_dump())

        phish = detect_email(
            "URGENT: Verify your account now",
            "Your account will be suspended today. Confirm your password at http://198.51.100.42/login/verify",
            self.models,
        )
        self.assertEqual(phish.prediction, "phishing")
        self.assertEqual(phish.predicted_class, 1)
        self.assertTrue(len(phish.suspicious_indicators) >= 2)
        assert_valid_probabilities(self, phish.model_dump())

    # --- MESSAGE SERVICE (11–15) ---
    def test_message_inference_legitimate_and_scam(self):
        legit = detect_message(
            "Hey, are we still meeting for coffee at 3pm?",
            self.models,
            channel="WhatsApp",
        )
        self.assertEqual(legit.detection_type, "message")
        self.assertEqual(legit.prediction, "legitimate")
        self.assertEqual(legit.predicted_class, 0)
        self.assertEqual(legit.channel, "WhatsApp")
        self.assertEqual(legit.suspicious_indicators, [])
        assert_valid_probabilities(self, legit.model_dump())

        scam = detect_message(
            "FREE PRIZE!! CONGRATS, you won £1000 cash voucher. Reply CLAIM now or call 08001234567!",
            self.models,
            channel="SMS",
        )
        self.assertEqual(scam.prediction, "scam")
        self.assertEqual(scam.predicted_class, 1)
        self.assertEqual(scam.channel, "SMS")
        self.assertTrue(len(scam.suspicious_indicators) >= 1)
        assert_valid_probabilities(self, scam.model_dump())

    # --- URL SERVICE (16–20) ---
    def test_url_inference_legitimate_and_phishing_and_feature_order(self):
        self.assertEqual(list(self.models.url_feature_columns), STATIC_FEATURE_COLUMNS)

        legit = detect_url("https://www.example.com", self.models)
        self.assertEqual(legit.detection_type, "url")
        self.assertEqual(legit.prediction, "legitimate")
        self.assertEqual(legit.predicted_class, 0)
        self.assertEqual(legit.suspicious_indicators, [])
        assert_valid_probabilities(self, legit.model_dump())

        phish = detect_url("http://198.51.100.42/login/verify?account=update", self.models)
        self.assertEqual(phish.prediction, "phishing")
        self.assertEqual(phish.predicted_class, 1)
        self.assertTrue(len(phish.suspicious_indicators) >= 2)
        assert_valid_probabilities(self, phish.model_dump())

    # --- API ENDPOINTS, VALIDATION, JWT PROTECTION & REGRESSIONS (21–29) ---
    async def test_api_auth_validation_responses_and_regressions(self):
        app, cfg, fake_users = self._build_app()
        token, user = await self._register_and_login(app)
        auth_headers = {"Authorization": f"Bearer {token}"}

        # Valid JWT calls to all 3 endpoints
        c_e, b_e = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/email",
            json_body={
                "subject": "Urgent password reset",
                "body": "Verify your account at http://198.51.100.42/login",
            },
            headers=auth_headers,
        )
        self.assertEqual(c_e, 200)
        d_e = json.loads(b_e)
        for key in ("detection_type", "prediction", "predicted_class", "confidence", "probabilities", "suspicious_indicators", "model_name"):
            self.assertIn(key, d_e)
        self.assertNotIn("joblib", b_e)
        self.assertNotIn("C:\\", b_e)
        assert_valid_probabilities(self, d_e)

        c_m, b_m = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/message",
            json_body={
                "text": "Urgent! Share your OTP to stop account suspension.",
                "channel": "whatsapp",
            },
            headers=auth_headers,
        )
        self.assertEqual(c_m, 200)
        d_m = json.loads(b_m)
        self.assertEqual(d_m["channel"], "WhatsApp")
        self.assertTrue(any("OTP" in ind for ind in d_m["suspicious_indicators"]))
        assert_valid_probabilities(self, d_m)

        c_u, b_u = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/url",
            json_body={"url": "http://198.51.100.42/login/verify?account=update"},
            headers=auth_headers,
        )
        self.assertEqual(c_u, 200)
        d_u = json.loads(b_u)
        self.assertEqual(d_u["detection_type"], "url")
        self.assertIn("bias", (d_u.get("limitations_note") or "").lower())
        assert_valid_probabilities(self, d_u)

        # Validation failures (422)
        c_empty_e, _ = await asgi_request(
            app, "POST", "/api/v1/detect/email", json_body={"subject": "  ", "body": ""}, headers=auth_headers
        )
        c_empty_m, _ = await asgi_request(
            app, "POST", "/api/v1/detect/message", json_body={"text": "   "}, headers=auth_headers
        )
        c_bad_u1, _ = await asgi_request(
            app, "POST", "/api/v1/detect/url", json_body={"url": "ftp://example.com"}, headers=auth_headers
        )
        c_bad_u2, _ = await asgi_request(
            app, "POST", "/api/v1/detect/url", json_body={"url": "not a url"}, headers=auth_headers
        )
        self.assertEqual([c_empty_e, c_empty_m, c_bad_u1, c_bad_u2], [422, 422, 422, 422])

        # Auth rejection on all 3 routes: missing, invalid, expired JWT
        expired, _ = create_access_token(user["id"], cfg, expires_delta=timedelta(seconds=-5))
        sample_bodies = {
            "/api/v1/detect/email": {"subject": "Hi", "body": "Test"},
            "/api/v1/detect/message": {"text": "Hello"},
            "/api/v1/detect/url": {"url": "https://www.example.com"},
        }
        for path, body in sample_bodies.items():
            c_no, _ = await asgi_request(app, "POST", path, json_body=body)
            c_inv, _ = await asgi_request(
                app, "POST", path, json_body=body, headers={"Authorization": "Bearer invalid.jwt.token"}
            )
            c_exp, _ = await asgi_request(
                app, "POST", path, json_body=body, headers={"Authorization": f"Bearer {expired}"}
            )
            self.assertEqual((c_no, c_inv, c_exp), (401, 401, 401), f"Auth failed on {path}")

        # Inactive user rejected with 403
        fake_users.docs[0]["is_active"] = False
        for path, body in sample_bodies.items():
            c_inact, _ = await asgi_request(app, "POST", path, json_body=body, headers=auth_headers)
            self.assertEqual(c_inact, 403, f"Inactive user check failed on {path}")

        # Existing health & auth endpoints remain operational
        c_h, _ = await asgi_request(app, "GET", "/health")
        c_db, _ = await asgi_request(app, "GET", "/health/database")
        self.assertEqual((c_h, c_db), (200, 200))

        # Detection and history endpoints are registered in OpenAPI
        spec_paths = set(app.openapi().get("paths", {}).keys())
        self.assertIn("/api/v1/detect/email", spec_paths)
        self.assertIn("/api/v1/detect/message", spec_paths)
        self.assertIn("/api/v1/detect/url", spec_paths)
        self.assertIn("/api/v1/history", spec_paths)
        self.assertIn("/api/v1/history/{analysis_id}", spec_paths)


if __name__ == "__main__":
    unittest.main()
