"""Unit and optional live MongoDB integration tests for Task 6.3 authentication.

Run unit tests (no live MongoDB required):
    cd backend
    .\\venv\\Scripts\\python.exe -m unittest tests/test_auth.py -v

Run unit + live MongoDB integration tests (cleans up synthetic test records):
    $env:RUN_LIVE_MONGO_TESTS="1"
    .\\venv\\Scripts\\python.exe -m unittest tests/test_auth.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import sys
import unittest
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import jwt
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.database.mongodb import USERS_COLLECTION
from app.main import create_app


TEST_SECRET = secrets.token_urlsafe(48)
OTHER_SECRET = secrets.token_urlsafe(48)


async def asgi_request(
    app,
    method: str,
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], str]:
    """Send an HTTP request directly to an ASGI app without external test clients."""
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
    status_code = 0
    resp_headers: dict[str, str] = {}
    resp_body = b""
    for msg in messages:
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            resp_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in msg.get("headers", [])
            }
        elif msg["type"] == "http.response.body":
            resp_body += msg.get("body", b"")
    return status_code, resp_headers, resp_body.decode("utf-8", errors="replace")


class FakeUsersCollection:
    """In-memory async users collection simulating MongoDB's unique email index."""

    def __init__(self) -> None:
        self.docs: list[dict[str, Any]] = []

    async def insert_one(self, doc: dict[str, Any]):
        for existing in self.docs:
            if existing["email"] == doc["email"]:
                raise DuplicateKeyError("duplicate email")
        # Simulate async scheduling point for concurrent duplicate-registration tests
        await asyncio.sleep(0)
        for existing in self.docs:
            if existing["email"] == doc["email"]:
                raise DuplicateKeyError("duplicate email")
        stored = dict(doc)
        stored["_id"] = ObjectId()
        self.docs.append(stored)
        return MagicMock(inserted_id=stored["_id"])

    async def find_one(
        self, query: dict[str, Any], projection: dict[str, int] | None = None
    ) -> dict[str, Any] | None:
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                result = dict(doc)
                if projection and projection.get("hashed_password") == 0:
                    result.pop("hashed_password", None)
                return result
        return None


def build_test_app(*, ping_ok: bool = True):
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
    fake_db = MagicMock()
    fake_db.__getitem__.side_effect = lambda name: fake_users if name == USERS_COLLECTION else MagicMock()

    fake_client = MagicMock()
    if ping_ok:
        fake_client.admin.command = AsyncMock(return_value={"ok": 1.0})
    else:
        fake_client.admin.command = AsyncMock(side_effect=RuntimeError("down"))

    app.state.mongo_db = fake_db
    app.state.mongo_client = fake_client
    return app, cfg, fake_users


class AuthUnitTests(unittest.IsolatedAsyncioTestCase):
    """Isolated unit and ASGI tests for Task 6.3 authentication logic."""

    def test_argon2_hashing_and_verification(self):
        plain = "Str0ng-Test-Password!"
        hashed = hash_password(plain)
        self.assertNotEqual(hashed, plain)
        self.assertTrue(hashed.startswith("$argon2id$"))
        self.assertTrue(verify_password(plain, hashed))
        self.assertFalse(verify_password("Wrong-Password!", hashed))
        self.assertFalse(verify_password("", hashed))
        self.assertFalse(verify_password(plain, "not-a-valid-hash"))

    def test_jwt_config_rejects_weak_and_placeholder_secrets(self):
        with self.assertRaises(ValueError):
            Settings(_env_file=None, JWT_SECRET_KEY="short")
        with self.assertRaises(ValueError):
            Settings(
                _env_file=None,
                JWT_SECRET_KEY="replace-with-a-strong-random-secret-key-min-32-chars",
            )
        with self.assertRaises(ValueError):
            Settings(_env_file=None, APP_ENV="production", JWT_SECRET_KEY="")
        with self.assertRaises(ValueError):
            Settings(_env_file=None, JWT_ALGORITHM="none")

    def test_jwt_create_decode_expired_bad_sig_and_alg_confusion(self):
        cfg = Settings(
            _env_file=None,
            JWT_SECRET_KEY=TEST_SECRET,
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=30,
        )
        token, expires_in = create_access_token("507f1f77bcf86cd799439011", cfg)
        self.assertEqual(expires_in, 1800)

        payload = decode_access_token(token, cfg)
        self.assertEqual(payload["sub"], "507f1f77bcf86cd799439011")
        self.assertEqual(payload["type"], "access")

        # Expired token rejected
        expired_token, _ = create_access_token(
            "507f1f77bcf86cd799439011", cfg, expires_delta=timedelta(seconds=-10)
        )
        with self.assertRaises(InvalidTokenError):
            decode_access_token(expired_token, cfg)

        # Invalid signature rejected
        other_cfg = Settings(_env_file=None, JWT_SECRET_KEY=OTHER_SECRET, JWT_ALGORITHM="HS256")
        with self.assertRaises(InvalidTokenError):
            decode_access_token(token, other_cfg)

        # Algorithm confusion ('none' and mismatched 'HS512') rejected
        none_token = jwt.encode(
            {"sub": "507f1f77bcf86cd799439011", "type": "access", "iat": 1, "exp": 9999999999},
            "",
            algorithm="none",
        )
        with self.assertRaises(InvalidTokenError):
            decode_access_token(none_token, cfg)

        hs512_token = jwt.encode(
            {"sub": "507f1f77bcf86cd799439011", "type": "access", "iat": 1, "exp": 9999999999},
            TEST_SECRET,
            algorithm="HS512",
        )
        with self.assertRaises(InvalidTokenError):
            decode_access_token(hs512_token, cfg)

    async def test_register_normalizes_email_hashes_password_and_hides_secrets(self):
        app, _, fake_users = build_test_app()
        code, _, body = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/register",
            json_body={
                "name": "  Test User  ",
                "email": "  Test.User@Example.COM  ",
                "password": "A-strong-password-1",
            },
        )
        self.assertEqual(code, 201)
        data = json.loads(body)
        self.assertEqual(data["name"], "Test User")
        self.assertEqual(data["email"], "test.user@example.com")
        self.assertTrue(data["is_active"])
        self.assertNotIn("password", data)
        self.assertNotIn("hashed_password", data)
        self.assertNotIn("A-strong-password-1", body)

        stored = fake_users.docs[0]
        self.assertEqual(stored["email"], "test.user@example.com")
        self.assertTrue(stored["hashed_password"].startswith("$argon2id$"))
        self.assertNotEqual(stored["hashed_password"], "A-strong-password-1")
        self.assertIn("created_at", stored)
        self.assertIn("updated_at", stored)
        self.assertTrue(stored["is_active"])

    async def test_duplicate_email_and_concurrent_registration(self):
        app, _, fake_users = build_test_app()
        payload = {
            "name": "Race User",
            "email": "Race@Example.com",
            "password": "A-strong-password-2",
        }
        r1, r2 = await asyncio.gather(
            asgi_request(app, "POST", "/api/v1/auth/register", json_body=payload),
            asgi_request(app, "POST", "/api/v1/auth/register", json_body=payload),
        )
        codes = sorted([r1[0], r2[0]])
        self.assertEqual(codes, [201, 409])
        self.assertEqual(len(fake_users.docs), 1)

        # Subsequent uppercase duplicate also returns 409
        dup_code, _, dup_body = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/register",
            json_body={
                "name": "Race User 2",
                "email": "RACE@EXAMPLE.COM",
                "password": "Another-strong-password",
            },
        )
        self.assertEqual(dup_code, 409)
        self.assertEqual(json.loads(dup_body)["error"]["code"], "CONFLICT")

    async def test_validation_rejects_empty_name_bad_email_and_short_password(self):
        app, _, _ = build_test_app()
        for bad_payload in (
            {"name": "   ", "email": "a@example.com", "password": "A-strong-password"},
            {"name": "Valid", "email": "not-an-email", "password": "A-strong-password"},
            {"name": "Valid", "email": "a@example.com", "password": "short"},
        ):
            code, _, _ = await asgi_request(
                app, "POST", "/api/v1/auth/register", json_body=bad_payload
            )
            self.assertEqual(code, 422)

    async def test_login_me_wrong_password_missing_token_and_inactive_user(self):
        app, cfg, fake_users = build_test_app()
        await asgi_request(
            app,
            "POST",
            "/api/v1/auth/register",
            json_body={
                "name": "Alice Test",
                "email": "alice@example.com",
                "password": "CorrectPassword123!",
            },
        )

        # Successful login (case-insensitive email)
        code_ok, _, body_ok = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "  ALICE@Example.com ", "password": "CorrectPassword123!"},
        )
        self.assertEqual(code_ok, 200)
        token_data = json.loads(body_ok)
        self.assertEqual(token_data["token_type"], "bearer")
        self.assertEqual(token_data["expires_in"], 3600)
        self.assertNotIn("hashed_password", body_ok)
        self.assertNotIn("password", token_data["user"])
        token = token_data["access_token"]

        # Wrong password & unknown email return identical generic 401 message
        code_bad_pw, hdr_pw, body_bad_pw = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "alice@example.com", "password": "WrongPassword!"},
        )
        code_no_user, _, body_no_user = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "nobody@example.com", "password": "WrongPassword!"},
        )
        self.assertEqual(code_bad_pw, 401)
        self.assertEqual(code_no_user, 401)
        self.assertEqual(hdr_pw.get("www-authenticate"), "Bearer")
        self.assertEqual(
            json.loads(body_bad_pw)["error"]["message"],
            json.loads(body_no_user)["error"]["message"],
        )

        # Protected /api/v1/auth/me with valid Bearer token
        code_me, _, body_me = await asgi_request(
            app,
            "GET",
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(code_me, 200)
        me_data = json.loads(body_me)
        self.assertEqual(me_data["email"], "alice@example.com")
        self.assertNotIn("hashed_password", body_me)

        # Missing Bearer token -> 401
        code_missing, hdr_missing, _ = await asgi_request(app, "GET", "/api/v1/auth/me")
        self.assertEqual(code_missing, 401)
        self.assertEqual(hdr_missing.get("www-authenticate"), "Bearer")

        # Expired token -> 401
        expired, _ = create_access_token(me_data["id"], cfg, expires_delta=timedelta(seconds=-5))
        code_exp, _, _ = await asgi_request(
            app,
            "GET",
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired}"},
        )
        self.assertEqual(code_exp, 401)

        # Tampered / wrong-signature token -> 401
        code_tampered, _, _ = await asgi_request(
            app,
            "GET",
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token[:-4]}XXXX"},
        )
        self.assertEqual(code_tampered, 401)

        # Deactivate user -> /me returns 403 and login returns generic 401
        fake_users.docs[0]["is_active"] = False
        code_inactive_me, _, _ = await asgi_request(
            app,
            "GET",
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(code_inactive_me, 403)
        code_inactive_login, _, _ = await asgi_request(
            app,
            "POST",
            "/api/v1/auth/login",
            json_body={"email": "alice@example.com", "password": "CorrectPassword123!"},
        )
        self.assertEqual(code_inactive_login, 401)

    async def test_health_and_openapi_regression_no_secret_exposure(self):
        app, _, _ = build_test_app()
        code_h, _, _ = await asgi_request(app, "GET", "/health")
        code_db, _, _ = await asgi_request(app, "GET", "/health/database")
        self.assertEqual(code_h, 200)
        self.assertEqual(code_db, 200)

        spec_str = json.dumps(app.openapi())
        self.assertIn("/api/v1/auth/register", spec_str)
        self.assertIn("/api/v1/auth/login", spec_str)
        self.assertIn("/api/v1/auth/me", spec_str)
        self.assertNotIn(TEST_SECRET, spec_str)


@unittest.skipUnless(
    os.environ.get("RUN_LIVE_MONGO_TESTS") == "1",
    "Live MongoDB auth integration tests skipped (set RUN_LIVE_MONGO_TESTS=1 to run).",
)
class AuthLiveMongoDBIntegrationTests(unittest.IsolatedAsyncioTestCase):
    """Live MongoDB auth tests with guaranteed cleanup of synthetic test users."""

    async def test_live_register_duplicate_login_me_inactive_and_cleanup(self):
        cfg = Settings()
        app = create_app(cfg)
        unique_email = f"task63_test_{uuid.uuid4().hex[:12]}@example.com"
        password = "LiveIntegrationPassword!99"

        async with app.router.lifespan_context(app):
            try:
                # 1. Register user
                code_reg, _, body_reg = await asgi_request(
                    app,
                    "POST",
                    "/api/v1/auth/register",
                    json_body={"name": "Live Test User", "email": f"  {unique_email.upper()}  ", "password": password},
                )
                self.assertEqual(code_reg, 201)
                reg_user = json.loads(body_reg)
                self.assertEqual(reg_user["email"], unique_email)
                self.assertNotIn("hashed_password", body_reg)

                # Verify MongoDB actually stores Argon2id hash (not plaintext)
                stored = await app.state.mongo_db[USERS_COLLECTION].find_one({"email": unique_email})
                self.assertIsNotNone(stored)
                self.assertTrue(stored["hashed_password"].startswith("$argon2id$"))
                self.assertNotEqual(stored["hashed_password"], password)

                # 2. Duplicate registration returns 409 via unique index
                code_dup, _, _ = await asgi_request(
                    app,
                    "POST",
                    "/api/v1/auth/register",
                    json_body={"name": "Dup User", "email": unique_email, "password": password},
                )
                self.assertEqual(code_dup, 409)

                # 3. Concurrent duplicate registration with a second unique email
                race_email = f"task63_race_{uuid.uuid4().hex[:12]}@example.com"
                r1, r2 = await asyncio.gather(
                    asgi_request(
                        app,
                        "POST",
                        "/api/v1/auth/register",
                        json_body={"name": "Race A", "email": race_email, "password": password},
                    ),
                    asgi_request(
                        app,
                        "POST",
                        "/api/v1/auth/register",
                        json_body={"name": "Race B", "email": race_email, "password": password},
                    ),
                )
                self.assertEqual(sorted([r1[0], r2[0]]), [201, 409])

                # 4. Login & access /api/v1/auth/me
                code_login, _, body_login = await asgi_request(
                    app,
                    "POST",
                    "/api/v1/auth/login",
                    json_body={"email": unique_email, "password": password},
                )
                self.assertEqual(code_login, 200)
                token = json.loads(body_login)["access_token"]

                code_me, _, body_me = await asgi_request(
                    app,
                    "GET",
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(code_me, 200)
                self.assertEqual(json.loads(body_me)["email"], unique_email)

                # 5. Inactive account rejected
                await app.state.mongo_db[USERS_COLLECTION].update_one(
                    {"email": unique_email}, {"$set": {"is_active": False}}
                )
                code_inact, _, _ = await asgi_request(
                    app,
                    "GET",
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {token}"},
                )
                self.assertEqual(code_inact, 403)

                # 6. /health and /health/database still work
                c_h, _, _ = await asgi_request(app, "GET", "/health")
                c_db, _, _ = await asgi_request(app, "GET", "/health/database")
                self.assertEqual(c_h, 200)
                self.assertEqual(c_db, 200)
            finally:
                await app.state.mongo_db[USERS_COLLECTION].delete_many(
                    {"email": {"$regex": r"^task63_(test|race)_.*@example\.com$"}}
                )


if __name__ == "__main__":
    unittest.main()
