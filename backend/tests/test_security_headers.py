"""Regression tests for HTTP security headers (Milestone 9, Task 9.4)."""

from __future__ import annotations

import secrets
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.main import create_app


async def asgi_get_with_headers(app, path: str) -> tuple[int, dict[str, str]]:
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [(b"host", b"testserver")],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 80),
    }
    sent = False
    status_code = 0
    resp_headers: dict[str, str] = {}

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code, resp_headers
        if message["type"] == "http.response.start":
            status_code = message["status"]
            resp_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in message.get("headers", [])
            }

    await app(scope, receive, send)
    return status_code, resp_headers


class SecurityHeadersTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            APP_ENV="testing",
            MONGODB_URL="mongodb://localhost:27017/",
            MONGODB_DATABASE="scamshield_ai_test",
            JWT_SECRET_KEY=secrets.token_urlsafe(48),
        )
        self.app = create_app(self.settings)

    async def test_health_sets_defensive_security_headers(self) -> None:
        status, headers = await asgi_get_with_headers(self.app, "/health")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("x-frame-options"), "DENY")
        self.assertEqual(headers.get("referrer-policy"), "strict-origin-when-cross-origin")

    async def test_api_v1_sets_no_store_even_on_401(self) -> None:
        status, headers = await asgi_get_with_headers(self.app, "/api/v1/auth/me")
        self.assertEqual(status, 401)
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("x-frame-options"), "DENY")
        self.assertEqual(headers.get("referrer-policy"), "strict-origin-when-cross-origin")
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertIn("bearer", headers.get("www-authenticate", "").lower())


if __name__ == "__main__":
    unittest.main()
