"""Unit and optional live MongoDB integration tests for Task 8.1 Dashboard APIs.

Covers:
    - GET /api/v1/dashboard/summary (empty user zeros, populated exact aggregation,
      per-channel/risk/prediction counts, strict cross-user isolation).
    - GET /api/v1/dashboard/recent (ordering, limit bounds 1..20, invalid limit 422).
    - Authentication enforcement (missing/invalid/expired JWT -> 401, inactive -> 403).
    - Safe error handling on PyMongoError (503 with no internal details leaked).
    - Live MongoDB end-to-end test (RUN_LIVE_MONGO_TESTS=1) with guaranteed cleanup.

Run unit tests (no live MongoDB required):
    cd backend
    .\\venv\\Scripts\\python.exe -m unittest tests/test_dashboard.py -v

Run including live MongoDB integration tests:
    $env:RUN_LIVE_MONGO_TESTS="1"
    .\\venv\\Scripts\\python.exe -m unittest tests/test_dashboard.py -v
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.core.security import create_access_token
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app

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


class InMemoryListCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = list(docs)

    def sort(self, keys):
        for key, direction in reversed(keys):
            self._docs.sort(key=lambda d: d[key], reverse=(direction < 0))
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
        self.last_pipeline: list[dict[str, Any]] | None = None

    def _maybe_fail(self) -> None:
        if self.fail_next:
            self.fail_next = False
            raise PyMongoError("simulated mongodb outage details")

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> InMemoryListCursor:
        self._maybe_fail()
        self.last_pipeline = pipeline
        owner_oid = pipeline[0]["$match"]["user_id"]
        matched = [d for d in self.docs if d.get("user_id") == owner_oid]

        def group_counts(field: str) -> list[dict[str, Any]]:
            counts: dict[str, int] = {}
            for doc in matched:
                key = doc.get(field)
                if isinstance(key, str):
                    counts[key] = counts.get(key, 0) + 1
            return [{"_id": k, "count": v} for k, v in counts.items()]

        total = [{"count": len(matched)}] if matched else []
        facet_doc = {
            "total": total,
            "by_type": group_counts("detection_type"),
            "by_risk_level": group_counts("risk_level"),
            "by_prediction": group_counts("prediction"),
        }
        return InMemoryListCursor([facet_doc])

    def find(self, query: dict[str, Any], projection: dict[str, int] | None = None) -> InMemoryListCursor:
        self._maybe_fail()
        matched = []
        for d in self.docs:
            if all(d.get(k) == v for k, v in query.items()):
                if projection:
                    item = {"_id": d["_id"]}
                    for k, include in projection.items():
                        if include and k in d:
                            item[k] = d[k]
                    matched.append(item)
                else:
                    matched.append(dict(d))
        return InMemoryListCursor(matched)


class DashboardUnitTests(unittest.IsolatedAsyncioTestCase):
    """Unit tests using an in-memory database matching PyMongo AsyncDatabase contract."""

    def setUp(self) -> None:
        self.settings = Settings(
            APP_ENV="testing",
            MONGODB_URL="mongodb://localhost:27017/",
            MONGODB_DATABASE="scamshield_ai_test",
            JWT_SECRET_KEY=TEST_SECRET,
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=60,
        )
        self.users = InMemoryUsers()
        self.history = InMemoryHistory()
        self.fake_db = MagicMock()
        self.fake_db.__getitem__.side_effect = lambda name: (
            self.users if name == USERS_COLLECTION else self.history
        )
        self.app = create_app(self.settings)
        self.app.state.settings = self.settings
        self.app.state.mongo_db = self.fake_db

    async def _register_and_login(self, name: str, email: str, password: str) -> tuple[str, str]:
        status, reg_body = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/register",
            json_body={"name": name, "email": email, "password": password},
        )
        self.assertEqual(status, 201, reg_body)
        user_id = json.loads(reg_body)["id"]

        status, login_body = await asgi_request(
            self.app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": email, "password": password},
        )
        self.assertEqual(status, 200, login_body)
        token = json.loads(login_body)["access_token"]
        return user_id, token

    def _seed_record(
        self,
        user_id: str,
        *,
        detection_type: str,
        prediction: str,
        risk_score: int,
        risk_level: str,
        minutes_ago: int = 0,
    ) -> str:
        oid = ObjectId()
        self.history.docs.append(
            {
                "_id": oid,
                "user_id": ObjectId(user_id),
                "detection_type": detection_type,
                "prediction": prediction,
                "risk_score": risk_score,
                "risk_level": risk_level,
                "created_at": datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
            }
        )
        return str(oid)

    async def test_auth_required_and_inactive_user_forbidden(self) -> None:
        # Missing token -> 401
        for path in ("/api/v1/dashboard/summary", "/api/v1/dashboard/recent"):
            status, _ = await asgi_request(self.app, "GET", path)
            self.assertEqual(status, 401)

        # Invalid token -> 401
        status, _ = await asgi_request(
            self.app,
            "GET",
            "/api/v1/dashboard/summary",
            headers={"Authorization": "Bearer not-a-valid-jwt"},
        )
        self.assertEqual(status, 401)

        # Expired token -> 401
        user_id, _ = await self._register_and_login(
            "Expired User", "expired@example.com", "StrongPass!123"
        )
        expired_token, _ = create_access_token(
            subject=user_id,
            settings=self.settings,
            expires_delta=timedelta(minutes=-5),
        )
        status, _ = await asgi_request(
            self.app,
            "GET",
            "/api/v1/dashboard/summary",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        self.assertEqual(status, 401)

        # Inactive user -> 403
        self.users.docs[0]["is_active"] = False
        valid_token, _ = create_access_token(
            subject=user_id,
            settings=self.settings,
            expires_delta=timedelta(minutes=30),
        )
        status, _ = await asgi_request(
            self.app,
            "GET",
            "/api/v1/dashboard/summary",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        self.assertEqual(status, 403)

    async def test_empty_user_returns_zeroed_summary_and_empty_recent(self) -> None:
        _, token = await self._register_and_login(
            "Fresh User", "fresh@example.com", "StrongPass!123"
        )
        headers = {"Authorization": f"Bearer {token}"}

        s_status, s_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/summary", headers=headers
        )
        self.assertEqual(s_status, 200, s_body)
        summary = json.loads(s_body)
        self.assertEqual(
            summary,
            {
                "total_analyses": 0,
                "by_type": {"email": 0, "message": 0, "url": 0},
                "by_risk_level": {"low": 0, "medium": 0, "high": 0},
                "phishing_count": 0,
                "scam_count": 0,
                "flagged_count": 0,
                "legitimate_count": 0,
            },
        )

        r_status, r_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/recent", headers=headers
        )
        self.assertEqual(r_status, 200, r_body)
        self.assertEqual(json.loads(r_body), {"items": []})

    async def test_populated_summary_recent_ordering_and_user_isolation(self) -> None:
        user_a_id, token_a = await self._register_and_login(
            "Alice", "alice@example.com", "StrongPass!123"
        )
        user_b_id, token_b = await self._register_and_login(
            "Bob", "bob@example.com", "StrongPass!123"
        )

        # Seed 6 records for Alice across all channels, predictions, and risk bands
        ids = [
            self._seed_record(
                user_a_id, detection_type="email", prediction="phishing", risk_score=88, risk_level="High", minutes_ago=1
            ),
            self._seed_record(
                user_a_id, detection_type="email", prediction="legitimate", risk_score=10, risk_level="Low", minutes_ago=2
            ),
            self._seed_record(
                user_a_id, detection_type="message", prediction="scam", risk_score=76, risk_level="High", minutes_ago=3
            ),
            self._seed_record(
                user_a_id, detection_type="message", prediction="legitimate", risk_score=38, risk_level="Medium", minutes_ago=4
            ),
            self._seed_record(
                user_a_id, detection_type="url", prediction="phishing", risk_score=92, risk_level="High", minutes_ago=5
            ),
            self._seed_record(
                user_a_id, detection_type="url", prediction="legitimate", risk_score=5, risk_level="Low", minutes_ago=6
            ),
        ]
        # Seed 1 record for Bob to confirm Alice never sees Bob's data
        self._seed_record(
            user_b_id, detection_type="url", prediction="phishing", risk_score=99, risk_level="High", minutes_ago=0
        )

        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        # Alice summary
        s_status, s_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/summary", headers=headers_a
        )
        self.assertEqual(s_status, 200, s_body)
        summary_a = json.loads(s_body)
        self.assertEqual(summary_a["total_analyses"], 6)
        self.assertEqual(summary_a["by_type"], {"email": 2, "message": 2, "url": 2})
        self.assertEqual(summary_a["by_risk_level"], {"low": 2, "medium": 1, "high": 3})
        self.assertEqual(summary_a["phishing_count"], 2)
        self.assertEqual(summary_a["scam_count"], 1)
        self.assertEqual(summary_a["flagged_count"], 3)
        self.assertEqual(summary_a["legitimate_count"], 3)

        # Verify pipeline begins with strict $match user_id
        self.assertIsNotNone(self.history.last_pipeline)
        self.assertEqual(
            self.history.last_pipeline[0],
            {"$match": {"user_id": ObjectId(user_a_id)}},
        )

        # Alice recent default limit=5 in descending created_at order
        r_status, r_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/recent", headers=headers_a
        )
        self.assertEqual(r_status, 200, r_body)
        items_a = json.loads(r_body)["items"]
        self.assertEqual(len(items_a), 5)
        self.assertEqual([item["id"] for item in items_a], ids[:5])

        # Custom limit=2
        r2_status, r2_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/recent", query_string="limit=2", headers=headers_a
        )
        self.assertEqual(r2_status, 200, r2_body)
        self.assertEqual([item["id"] for item in json.loads(r2_body)["items"]], ids[:2])

        # Invalid limits -> 422
        for bad_q in ("limit=0", "limit=21", "limit=abc"):
            bad_status, _ = await asgi_request(
                self.app, "GET", "/api/v1/dashboard/recent", query_string=bad_q, headers=headers_a
            )
            self.assertEqual(bad_status, 422, bad_q)

        # Bob sees only his own 1 record
        sb_status, sb_body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/summary", headers=headers_b
        )
        self.assertEqual(sb_status, 200, sb_body)
        self.assertEqual(json.loads(sb_body)["total_analyses"], 1)

    async def test_database_error_returns_safe_503(self) -> None:
        _, token = await self._register_and_login(
            "Err User", "err@example.com", "StrongPass!123"
        )
        headers = {"Authorization": f"Bearer {token}"}

        self.history.fail_next = True
        status, body = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/summary", headers=headers
        )
        self.assertEqual(status, 503, body)
        self.assertNotIn("simulated mongodb outage", body.lower())

        self.history.fail_next = True
        status2, body2 = await asgi_request(
            self.app, "GET", "/api/v1/dashboard/recent", headers=headers
        )
        self.assertEqual(status2, 503, body2)
        self.assertNotIn("simulated mongodb outage", body2.lower())


@unittest.skipUnless(
    os.getenv("RUN_LIVE_MONGO_TESTS") == "1",
    "Set RUN_LIVE_MONGO_TESTS=1 to run live MongoDB dashboard integration tests.",
)
class LiveMongoDashboardTests(unittest.IsolatedAsyncioTestCase):
    """End-to-end live MongoDB integration tests for Task 8.1 (strictly auto-cleaned)."""

    async def test_live_dashboard_aggregation_and_isolation(self) -> None:
        from app.core.config import get_settings
        from app.database.mongodb import close_mongo_client, connect_to_mongodb
        from app.services.model_loader import load_all_models

        settings = get_settings()
        app = create_app(settings)
        client, database = await connect_to_mongodb(settings)
        app.state.settings = settings
        app.state.mongo_client = client
        app.state.mongo_db = database
        app.state.ml_models = load_all_models()

        tag = uuid.uuid4().hex[:10]
        email_a = f"dash_a_{tag}@example.com"
        email_b = f"dash_b_{tag}@example.com"
        password = f"DashTest!{tag}"
        created_user_oids: list[ObjectId] = []

        try:
            # Register User A & B
            for name, email in (("Dash Alice", email_a), ("Dash Bob", email_b)):
                st, body = await asgi_request(
                    app,
                    "POST",
                    "/api/v1/auth/register",
                    json_body={"name": name, "email": email, "password": password},
                )
                self.assertEqual(st, 201, body)
                created_user_oids.append(ObjectId(json.loads(body)["id"]))

            _, login_a = await asgi_request(
                app, "POST", "/api/v1/auth/login", json_body={"email": email_a, "password": password}
            )
            _, login_b = await asgi_request(
                app, "POST", "/api/v1/auth/login", json_body={"email": email_b, "password": password}
            )
            headers_a = {"Authorization": f"Bearer {json.loads(login_a)['access_token']}"}
            headers_b = {"Authorization": f"Bearer {json.loads(login_b)['access_token']}"}

            # User A empty state
            st, body = await asgi_request(app, "GET", "/api/v1/dashboard/summary", headers=headers_a)
            self.assertEqual(st, 200, body)
            self.assertEqual(json.loads(body)["total_analyses"], 0)

            # Run 3 real detections (email, message, url) as User A
            created_ids: list[str] = []
            st, body = await asgi_request(
                app,
                "POST",
                "/api/v1/detect/email",
                json_body={
                    "subject": "Urgent: Verify your account",
                    "body": "Your account will be suspended today. Click http://verify-login.example.com to confirm password.",
                },
                headers=headers_a,
            )
            self.assertEqual(st, 200, body)
            email_res = json.loads(body)
            created_ids.append(email_res["analysis_id"])

            st, body = await asgi_request(
                app,
                "POST",
                "/api/v1/detect/message",
                json_body={"text": "Hey, are we still meeting at 4pm for the project review?", "channel": "SMS"},
                headers=headers_a,
            )
            self.assertEqual(st, 200, body)
            msg_res = json.loads(body)
            created_ids.append(msg_res["analysis_id"])

            st, body = await asgi_request(
                app,
                "POST",
                "/api/v1/detect/url",
                json_body={"url": "https://www.wikipedia.org/wiki/Computer_security"},
                headers=headers_a,
            )
            self.assertEqual(st, 200, body)
            url_res = json.loads(body)
            created_ids.append(url_res["analysis_id"])

            # Verify User A live MongoDB aggregation matches individual predictions
            st, body = await asgi_request(app, "GET", "/api/v1/dashboard/summary", headers=headers_a)
            self.assertEqual(st, 200, body)
            summary_a = json.loads(body)
            self.assertEqual(summary_a["total_analyses"], 3)
            self.assertEqual(summary_a["by_type"], {"email": 1, "message": 1, "url": 1})
            expected_preds = [email_res["prediction"], msg_res["prediction"], url_res["prediction"]]
            self.assertEqual(summary_a["phishing_count"], expected_preds.count("phishing"))
            self.assertEqual(summary_a["scam_count"], expected_preds.count("scam"))
            self.assertEqual(summary_a["legitimate_count"], expected_preds.count("legitimate"))
            self.assertEqual(
                summary_a["flagged_count"],
                summary_a["phishing_count"] + summary_a["scam_count"],
            )
            self.assertEqual(
                summary_a["by_risk_level"]["low"]
                + summary_a["by_risk_level"]["medium"]
                + summary_a["by_risk_level"]["high"],
                3,
            )

            # Verify User A recent records newest-first
            st, body = await asgi_request(
                app, "GET", "/api/v1/dashboard/recent", query_string="limit=5", headers=headers_a
            )
            self.assertEqual(st, 200, body)
            recent_items = json.loads(body)["items"]
            self.assertEqual(len(recent_items), 3)
            self.assertEqual([item["id"] for item in recent_items], list(reversed(created_ids)))

            # Verify strict cross-user isolation for User B
            st, body = await asgi_request(app, "GET", "/api/v1/dashboard/summary", headers=headers_b)
            self.assertEqual(st, 200, body)
            self.assertEqual(json.loads(body)["total_analyses"], 0)
            st, body = await asgi_request(app, "GET", "/api/v1/dashboard/recent", headers=headers_b)
            self.assertEqual(st, 200, body)
            self.assertEqual(json.loads(body)["items"], [])
        finally:
            if created_user_oids:
                await database[ANALYSIS_HISTORY_COLLECTION].delete_many(
                    {"user_id": {"$in": created_user_oids}}
                )
                await database[USERS_COLLECTION].delete_many(
                    {"_id": {"$in": created_user_oids}}
                )
            await close_mongo_client(client)


if __name__ == "__main__":
    unittest.main()
