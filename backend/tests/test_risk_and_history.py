"""Unit and optional live MongoDB integration tests for Task 6.5.

Covers:
    - Risk scoring (Low / Medium / High, 0 & 100 boundaries, invalid inputs,
      confidence-vs-risk separation, cross-channel consistency).
    - Explanations & safety recommendations.
    - Detection endpoint integration (risk fields + analysis_id persisted).
    - Analysis history CRUD read APIs (pagination, filtering, ObjectId check,
      404 missing, strict cross-user isolation, safe DB error handling).

Run unit tests (no live MongoDB required):
    cd backend
    .\\venv\\Scripts\\python.exe -m unittest tests/test_risk_and_history.py -v

Run including live MongoDB integration tests (auto-cleans synthetic records):
    $env:RUN_LIVE_MONGO_TESTS="1"
    .\\venv\\Scripts\\python.exe -m unittest tests/test_risk_and_history.py -v
"""

from __future__ import annotations

import json
import math
import os
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app
from app.services.model_loader import load_all_models
from app.services.risk_scoring_service import calculate_risk_assessment, map_risk_level

TEST_SECRET = secrets.token_urlsafe(48)


async def asgi_request(
    app,
    method: str,
    path: str,
    *,
    query_string: str = "",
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
        "query_string": query_string.encode("ascii"),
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
    status_code = 0
    resp_body = b""
    for msg in messages:
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
        elif msg["type"] == "http.response.body":
            resp_body += msg.get("body", b"")
    return status_code, resp_body.decode("utf-8", errors="replace")


class InMemoryUsers:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]):
        for d in self.docs:
            if d["email"] == doc["email"]:
                raise DuplicateKeyError("dup")
        stored = dict(doc)
        stored["_id"] = ObjectId()
        self.docs.append(stored)
        return MagicMock(inserted_id=stored["_id"])

    async def find_one(self, query: dict[str, Any], projection: dict[str, int] | None = None):
        for d in self.docs:
            if all(d.get(k) == v for k, v in query.items()):
                res = dict(d)
                if projection and projection.get("hashed_password") == 0:
                    res.pop("hashed_password", None)
                return res
        return None


class InMemoryCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = list(docs)

    def sort(self, keys):
        for key, direction in reversed(keys):
            self._docs.sort(key=lambda d: d[key], reverse=(direction < 0))
        return self

    def skip(self, n: int):
        self._docs = self._docs[n:]
        return self

    def limit(self, n: int):
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length: int | None = None):
        return self._docs[:length] if length is not None else list(self._docs)


class InMemoryHistory:
    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []
        self.fail_next = False

    def _maybe_fail(self):
        if self.fail_next:
            self.fail_next = False
            raise PyMongoError("simulated failure")

    async def insert_one(self, doc: dict[str, Any]):
        self._maybe_fail()
        stored = dict(doc)
        stored["_id"] = ObjectId()
        self.docs.append(stored)
        return MagicMock(inserted_id=stored["_id"])

    async def count_documents(self, query: dict[str, Any]) -> int:
        self._maybe_fail()
        return sum(1 for d in self.docs if all(d.get(k) == v for k, v in query.items()))

    def find(self, query: dict[str, Any]) -> InMemoryCursor:
        self._maybe_fail()
        matched = [dict(d) for d in self.docs if all(d.get(k) == v for k, v in query.items())]
        return InMemoryCursor(matched)

    async def find_one(self, query: dict[str, Any]):
        self._maybe_fail()
        for d in self.docs:
            if all(d.get(k) == v for k, v in query.items()):
                return dict(d)
        return None


class RiskScoringUnitTests(unittest.TestCase):
    """Pure unit tests for Task 6.5 risk scoring methodology and boundaries."""

    def test_low_medium_high_and_separation_from_confidence(self):
        # Clean legitimate -> Low risk (not confidence * 100)
        low = calculate_risk_assessment(
            detection_type="url",
            prediction="legitimate",
            model_confidence=0.995,
            suspicious_indicators=[],
        )
        self.assertEqual(low.risk_level, "Low")
        self.assertEqual(low.risk_score, 0)

        # Flagged with moderate confidence and 0 indicators -> Medium (NOT 95 or 100)
        med = calculate_risk_assessment(
            detection_type="url",
            prediction="phishing",
            model_confidence=0.95,
            suspicious_indicators=[],
        )
        self.assertEqual(med.risk_level, "Medium")
        self.assertEqual(med.risk_score, 62)
        self.assertNotEqual(med.risk_score, 95)

        # Flagged with strong confidence + multiple severe indicators -> High (100)
        high = calculate_risk_assessment(
            detection_type="url",
            prediction="phishing",
            model_confidence=1.0,
            suspicious_indicators=[
                "Uses unencrypted HTTP instead of HTTPS.",
                "Uses an IP address directly as the hostname.",
                "Contains an '@' symbol in the URL, which can obscure the actual host.",
                "Uses punycode ('xn--') encoding in the hostname (possible lookalike domain).",
            ],
        )
        self.assertEqual(high.risk_level, "High")
        self.assertEqual(high.risk_score, 100)

        # Legitimate content NEVER reaches High even with many indicators
        legit_warn = calculate_risk_assessment(
            detection_type="email",
            prediction="legitimate",
            model_confidence=0.51,
            suspicious_indicators=[
                "Uses urgency or deadline-pressure phrasing.",
                "References credentials, account verification, or sensitive personal/financial information.",
                "Contains an unencrypted HTTP link.",
                "Mentions account suspension, locking, deactivation, or unauthorized activity.",
                "Contains an embedded link using a raw IP address instead of a domain name.",
            ],
        )
        self.assertEqual(legit_warn.risk_level, "Medium")
        self.assertLessEqual(legit_warn.risk_score, 59)

    def test_boundaries_and_consistency_across_channels(self):
        self.assertEqual(map_risk_level(0), "Low")
        self.assertEqual(map_risk_level(29), "Low")
        self.assertEqual(map_risk_level(30), "Medium")
        self.assertEqual(map_risk_level(69), "Medium")
        self.assertEqual(map_risk_level(70), "High")
        self.assertEqual(map_risk_level(100), "High")

        scores = [
            calculate_risk_assessment(
                detection_type=ch,
                prediction="phishing" if ch != "message" else "scam",
                model_confidence=0.80,
                suspicious_indicators=["Uses urgency or deadline-pressure phrasing."],
            ).risk_score
            for ch in ("email", "message", "url")
        ]
        self.assertEqual(scores[0], scores[1])
        self.assertEqual(scores[1], scores[2])

    def test_invalid_and_non_finite_values_rejected(self):
        for bad_conf in (math.nan, math.inf, -math.inf, -0.1, 1.01, True):
            with self.assertRaises(ValueError):
                calculate_risk_assessment(
                    detection_type="email",
                    prediction="phishing",
                    model_confidence=bad_conf,  # type: ignore[arg-type]
                )
        for bad_score in (-1, 101, math.nan, math.inf, True):
            with self.assertRaises(ValueError):
                map_risk_level(bad_score)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            calculate_risk_assessment(
                detection_type="fax",  # type: ignore[arg-type]
                prediction="phishing",
                model_confidence=0.5,
            )


class RiskAndHistoryUnitAPITests(unittest.IsolatedAsyncioTestCase):
    """End-to-end ASGI unit tests with in-memory users & history collections."""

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
        users = InMemoryUsers()
        history = InMemoryHistory()
        db = MagicMock()
        db.__getitem__.side_effect = (
            lambda name: users
            if name == USERS_COLLECTION
            else (history if name == ANALYSIS_HISTORY_COLLECTION else MagicMock())
        )
        client = MagicMock()
        client.admin.command = AsyncMock(return_value={"ok": 1.0})
        app.state.mongo_db = db
        app.state.mongo_client = client
        app.state.ml_models = self.models
        return app, users, history

    async def _create_user_token(self, app, email: str) -> str:
        c_r, _ = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/register",
            json_body={"name": "History User", "email": email, "password": "StrongPassword!123"},
        )
        self.assertEqual(c_r, 201)
        c_l, b_l = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": "StrongPassword!123"},
        )
        self.assertEqual(c_l, 200)
        return json.loads(b_l)["access_token"]

    async def test_detection_risk_fields_history_persistence_privacy_and_isolation(self):
        app, _, history = self._build_app()
        tok_a = await self._create_user_token(app, "usera@example.com")
        tok_b = await self._create_user_token(app, "userb@example.com")
        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        secret_email_body = "Confidential-Token-XYZ-999 verify password at http://198.51.100.42/login"
        c_e, b_e = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/email",
            json_body={"subject": "URGENT: Verify account", "body": secret_email_body},
            headers=hdr_a,
        )
        self.assertEqual(c_e, 200)
        d_e = json.loads(b_e)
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
            "recommended_action",
            "analysis_id",
        ):
            self.assertIn(field, d_e)
        self.assertEqual(d_e["risk_level"], "High")
        self.assertIsNotNone(d_e["analysis_id"])

        # Raw sensitive email text must NOT be retained in MongoDB history
        saved_json = json.dumps(history.docs[0], default=str)
        self.assertNotIn("Confidential-Token-XYZ-999", saved_json)

        secret_msg = "MySecretMsg444! FREE PRIZE win cash now!"
        c_m, b_m = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/message",
            json_body={"text": secret_msg, "channel": "SMS"},
            headers=hdr_a,
        )
        self.assertEqual(c_m, 200)
        d_m = json.loads(b_m)
        self.assertIn("risk_score", d_m)
        self.assertNotIn("MySecretMsg444", json.dumps(history.docs[1], default=str))

        c_u, b_u = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/url",
            json_body={"url": "https://www.example.com?token=SecretQueryToken777"},
            headers=hdr_a,
        )
        self.assertEqual(c_u, 200)
        d_u = json.loads(b_u)
        self.assertIn("risk_score", d_u)
        self.assertNotIn("SecretQueryToken777", json.dumps(history.docs[2], default=str))

        # Pagination (limit=2 -> page 1 has 2 items, page 2 has 1 item)
        c_p1, b_p1 = await asgi_request(
            app, "GET", "/api/v1/history", query_string="page=1&limit=2", headers=hdr_a
        )
        self.assertEqual(c_p1, 200)
        p1 = json.loads(b_p1)
        self.assertEqual(p1["total"], 3)
        self.assertEqual(p1["total_pages"], 2)
        self.assertEqual(len(p1["items"]), 2)
        # Newest first: URL record should appear first
        self.assertEqual(p1["items"][0]["id"], d_u["analysis_id"])

        c_p2, b_p2 = await asgi_request(
            app, "GET", "/api/v1/history", query_string="page=2&limit=2", headers=hdr_a
        )
        self.assertEqual(c_p2, 200)
        self.assertEqual(len(json.loads(b_p2)["items"]), 1)

        # Filtering by detection_type
        c_f, b_f = await asgi_request(
            app, "GET", "/api/v1/history", query_string="detection_type=email", headers=hdr_a
        )
        self.assertEqual(c_f, 200)
        f_data = json.loads(b_f)
        self.assertEqual(f_data["total"], 1)
        self.assertEqual(f_data["items"][0]["id"], d_e["analysis_id"])

        # Owner single-record retrieval
        c_one, b_one = await asgi_request(
            app, "GET", f"/api/v1/history/{d_e['analysis_id']}", headers=hdr_a
        )
        self.assertEqual(c_one, 200)
        self.assertEqual(json.loads(b_one)["id"], d_e["analysis_id"])

        # User B isolation: empty list & 404 on User A's record
        c_b_list, b_b_list = await asgi_request(app, "GET", "/api/v1/history", headers=hdr_b)
        self.assertEqual(c_b_list, 200)
        self.assertEqual(json.loads(b_b_list)["total"], 0)
        c_b_one, _ = await asgi_request(
            app, "GET", f"/api/v1/history/{d_e['analysis_id']}", headers=hdr_b
        )
        self.assertEqual(c_b_one, 404)

        # Missing valid ObjectId -> 404, invalid ObjectId -> 400
        c_miss, _ = await asgi_request(app, "GET", f"/api/v1/history/{ObjectId()}", headers=hdr_a)
        c_bad, _ = await asgi_request(app, "GET", "/api/v1/history/not-an-objectid", headers=hdr_a)
        self.assertEqual((c_miss, c_bad), (404, 400))

        # Excessive limit rejected (422)
        c_lim, _ = await asgi_request(
            app, "GET", "/api/v1/history", query_string="limit=500", headers=hdr_a
        )
        self.assertEqual(c_lim, 422)

        # Unauthenticated history calls rejected (401)
        c_u1, _ = await asgi_request(app, "GET", "/api/v1/history")
        c_u2, _ = await asgi_request(app, "GET", f"/api/v1/history/{d_e['analysis_id']}")
        self.assertEqual((c_u1, c_u2), (401, 401))

        # Simulated DB error handled safely (503, no traceback/creds)
        history.fail_next = True
        c_err_save, b_err_save = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/url",
            json_body={"url": "https://www.example.com"},
            headers=hdr_a,
        )
        self.assertEqual(c_err_save, 503)
        self.assertNotIn("PyMongoError", b_err_save)
        self.assertNotIn("simulated failure", b_err_save)

        history.fail_next = True
        c_err_list, _ = await asgi_request(app, "GET", "/api/v1/history", headers=hdr_a)
        self.assertEqual(c_err_list, 503)


@unittest.skipUnless(
    os.environ.get("RUN_LIVE_MONGO_TESTS") == "1",
    "Live MongoDB history integration test skipped (set RUN_LIVE_MONGO_TESTS=1 to run).",
)
class RiskAndHistoryLiveIntegrationTests(unittest.IsolatedAsyncioTestCase):
    """Live MongoDB integration test verifying persistence and cross-user isolation."""

    async def test_live_detection_persistence_and_user_isolation(self):
        cfg = Settings()
        app = create_app(cfg)
        tag = uuid.uuid4().hex[:10]
        email_a = f"t65_a_{tag}@example.com"
        email_b = f"t65_b_{tag}@example.com"
        pw = "LiveHistoryTest!2026"

        async with app.router.lifespan_context(app):
            try:
                for em in (email_a, email_b):
                    c, _ = await asgi_request(
                        app,
                        "POST",
                        "/api/v1/auth/register",
                        json_body={"name": "Live Hist", "email": em, "password": pw},
                    )
                    self.assertEqual(c, 201)

                _, ba = await asgi_request(
                    app, "POST", "/api/v1/auth/login", json_body={"email": email_a, "password": pw}
                )
                _, bb = await asgi_request(
                    app, "POST", "/api/v1/auth/login", json_body={"email": email_b, "password": pw}
                )
                hdr_a = {"Authorization": f"Bearer {json.loads(ba)['access_token']}"}
                hdr_b = {"Authorization": f"Bearer {json.loads(bb)['access_token']}"}

                c_det, b_det = await asgi_request(
                    app,
                    "POST",
                    "/api/v1/detect/url",
                    json_body={"url": "http://198.51.100.42/login/verify?account=update"},
                    headers=hdr_a,
                )
                self.assertEqual(c_det, 200)
                det = json.loads(b_det)
                rec_id = det["analysis_id"]
                self.assertTrue(ObjectId.is_valid(rec_id))
                self.assertEqual(det["risk_level"], "High")

                # Owner reads it
                c_get_a, b_get_a = await asgi_request(
                    app, "GET", f"/api/v1/history/{rec_id}", headers=hdr_a
                )
                self.assertEqual(c_get_a, 200)
                self.assertEqual(json.loads(b_get_a)["risk_score"], det["risk_score"])

                # Other user cannot read or list it
                c_get_b, _ = await asgi_request(
                    app, "GET", f"/api/v1/history/{rec_id}", headers=hdr_b
                )
                c_list_b, b_list_b = await asgi_request(app, "GET", "/api/v1/history", headers=hdr_b)
                self.assertEqual(c_get_b, 404)
                self.assertEqual(c_list_b, 200)
                self.assertEqual(json.loads(b_list_b)["total"], 0)
            finally:
                users_col = app.state.mongo_db[USERS_COLLECTION]
                hist_col = app.state.mongo_db[ANALYSIS_HISTORY_COLLECTION]
                user_docs = await users_col.find(
                    {"email": {"$in": [email_a, email_b]}}
                ).to_list(length=10)
                oids = [d["_id"] for d in user_docs]
                if oids:
                    await hist_col.delete_many({"user_id": {"$in": oids}})
                await users_col.delete_many({"email": {"$in": [email_a, email_b]}})


if __name__ == "__main__":
    unittest.main()
