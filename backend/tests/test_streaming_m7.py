"""Mocked unit and integration tests for M7: Assistant SSE Streaming Endpoint.

Verifies:
    - Authentication required (401 without Bearer JWT).
    - SSE framing (`format_sse_event`), chunking (`chunk_reply_for_sse`), and
      client-safe source sanitization (no internal IDs or non-HTTPS URLs).
    - Full staged SSE lifecycle: `status` -> `meta` -> `delta`+ -> `done`.
    - M6 validation runs BEFORE emitting any text deltas (unsafe/fabricated Gemini
      output never leaks into streamed `delta` chunks).
    - Client disconnect stops streaming cleanly.
    - Provider timeout emits safe `error` SSE event.
    - Concurrent overlapping request for same user emits `CONCURRENT_REQUEST`.
    - Per-user rate limit enforced on `/api/v1/assistant/chat/stream`.
    - Backward compatibility of `POST /api/v1/assistant/chat`.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.v1.assistant import (
    _get_user_stream_lock,
    _sanitize_sources_for_client,
    chunk_reply_for_sse,
    format_sse_event,
)
from app.core.config import Settings
from app.core.security import create_access_token
from app.main import create_app
from app.services.assistant_security import assistant_rate_limiter
from app.services.llm import (
    BaseLLMProvider,
    LLMGenerationRequest,
    LLMGenerationResult,
    LLMOrchestrator,
    ProviderFactory,
    get_conversation_memory_manager,
)


class _FakeUsers:
    def __init__(self, doc: dict) -> None:
        self._doc = doc

    async def find_one(self, query: dict, _proj=None):
        uid = query.get("_id")
        if str(uid) == str(self._doc["_id"]):
            return self._doc
        return None


class _FakeDB:
    def __init__(self, user_doc: dict) -> None:
        self._users = _FakeUsers(user_doc)

    def __getitem__(self, name: str):
        if name == "users":
            return self._users
        raise KeyError(name)


def _parse_sse(raw: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for frame in raw.split("\n\n"):
        if not frame.strip():
            continue
        ev = "message"
        data_lines: list[str] = []
        for line in frame.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((ev, json.loads("\n".join(data_lines))))
    return events


async def _asgi_post(
    app,
    path: str,
    body: dict,
    headers: dict[str, str] | None = None,
    *,
    disconnect_immediately: bool = False,
) -> tuple[int, dict[str, str], str]:
    raw_body = json.dumps(body).encode("utf-8")
    hdr_list = [(b"content-type", b"application/json")]
    for k, v in (headers or {}).items():
        hdr_list.append((k.lower().encode("latin-1"), v.encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "headers": hdr_list,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    sent_once = False
    never_disconnect = asyncio.Event()

    async def receive():
        nonlocal sent_once
        if not sent_once:
            sent_once = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        if disconnect_immediately:
            return {"type": "http.disconnect"}
        await never_disconnect.wait()
        return {"type": "http.disconnect"}

    status_code = 500
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for k, v in message.get("headers", []):
                resp_headers[k.decode("latin-1").lower()] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            if message.get("body"):
                chunks.append(message["body"])

    await app(scope, receive, send)
    return status_code, resp_headers, b"".join(chunks).decode("utf-8", errors="replace")


class _StubGemini(BaseLLMProvider):
    provider_name = "gemini"

    def __init__(self, text: str) -> None:
        self._text = text

    def is_configured(self) -> bool:
        return True

    def generate_text(self, request: LLMGenerationRequest) -> LLMGenerationResult:
        return LLMGenerationResult(text=self._text, provider="gemini", model="gemini-m7", latency_ms=2.0)


class StreamingEndpointM7Tests(unittest.TestCase):
    def setUp(self) -> None:
        from bson import ObjectId
        from datetime import datetime, timezone

        assistant_rate_limiter.reset()
        get_conversation_memory_manager().clear_all()
        self.user_id = str(ObjectId())
        now = datetime.now(timezone.utc)
        self.user_doc = {
            "_id": ObjectId(self.user_id),
            "name": "M7 Stream Tester",
            "email": "m7@example.com",
            "is_active": True,
            "created_at": now,
            "updated_at": now,
        }
        self.settings = Settings(
            _env_file=None,
            APP_ENV="development",
            JWT_SECRET_KEY="s" * 48,
            ASSISTANT_LLM_PROVIDER="none",
            ASSISTANT_RATE_LIMIT_REQUESTS=10,
            ASSISTANT_RATE_LIMIT_WINDOW_SECONDS=60,
        )
        self.app = create_app(self.settings)
        self.app.state.mongo_db = _FakeDB(self.user_doc)
        token, _ = create_access_token(self.user_id, self.settings)
        self.auth_headers = {"Authorization": f"Bearer {token}"}

    def test_01_sse_helpers_and_source_sanitization(self) -> None:
        frame = format_sse_event("delta!", {"text": "Hello"})
        self.assertTrue(frame.startswith("event: delta\n"))
        self.assertTrue(frame.endswith("\n\n"))

        chunks = chunk_reply_for_sse("one two three four five six seven eight nine ten", words_per_chunk=4)
        self.assertGreaterEqual(len(chunks), 3)
        self.assertEqual("".join(chunks), "one two three four five six seven eight nine ten")

        sanitized = _sanitize_sources_for_client(
            [
                {
                    "source_id": "PLATFORM_INSTAGRAM",
                    "organization": "Instagram Official Support",
                    "url": "https://www.instagram.com/hacked/",
                    "attribution_category": "official_source",
                },
                {
                    "source_id": "UNSAFE_JS",
                    "organization": "Evil Link",
                    "url": "javascript:alert(1)",
                },
                {
                    "source_id": "PROJECT:proj_1:backend/app/main.py",
                    "organization": "backend/app/main.py",
                    "url": "",
                    "attribution_category": "project_source",
                },
            ]
        )
        self.assertEqual(len(sanitized), 3)
        self.assertNotIn("source_id", sanitized[0])
        self.assertEqual(sanitized[1]["url"], "")  # non-HTTPS stripped
        self.assertEqual(sanitized[2]["category"], "project_source")

    def test_02_stream_requires_authentication(self) -> None:
        code, _, _ = asyncio.run(
            _asgi_post(self.app, "/api/v1/assistant/chat/stream", {"message": "What is phishing?"})
        )
        self.assertEqual(code, 401)

    def test_03_stream_completes_with_status_meta_deltas_done(self) -> None:
        code, headers, raw = asyncio.run(
            _asgi_post(
                self.app,
                "/api/v1/assistant/chat/stream",
                {"message": "How do QR code scams work?"},
                headers=self.auth_headers,
            )
        )
        self.assertEqual(code, 200)
        self.assertIn("text/event-stream", headers.get("content-type", ""))
        events = _parse_sse(raw)
        names = [e[0] for e in events]
        self.assertEqual(names[0], "status")
        self.assertIn("meta", names)
        self.assertIn("delta", names)
        self.assertEqual(names[-1], "done")

        meta = dict(events)["meta"]
        self.assertEqual(meta["mode"], "guided_local")
        reconstructed = "".join(d["text"] for ev, d in events if ev == "delta")
        self.assertIn("qr", reconstructed.lower())

    def test_04_m6_validation_runs_before_streaming_deltas(self) -> None:
        gem_settings = Settings(
            _env_file=None,
            APP_ENV="development",
            JWT_SECRET_KEY="s" * 48,
            ASSISTANT_LLM_PROVIDER="gemini",
            GEMINI_ENABLED=True,
            GEMINI_API_KEY="AIzaFakeM7StreamTestKey1234567890",
            GEMINI_MODEL="gemini-m7",
        )
        app = create_app(gem_settings)
        app.state.mongo_db = _FakeDB(self.user_doc)
        token, _ = create_access_token(self.user_id, gem_settings)
        orch = LLMOrchestrator(
            settings=gem_settings,
            provider_factory=ProviderFactory(
                gemini_factory=lambda _s: _StubGemini(
                    "Click https://evil-phish.example/steal and share your OTP."
                )
            ),
        )
        with patch("app.services.assistant_service.build_llm_orchestrator", return_value=orch):
            code, _, raw = asyncio.run(
                _asgi_post(
                    app,
                    "/api/v1/assistant/chat/stream",
                    {"message": "How do QR code scams work?"},
                    headers={"Authorization": f"Bearer {token}"},
                )
            )
        self.assertEqual(code, 200)
        events = _parse_sse(raw)
        streamed_text = "".join(d["text"] for ev, d in events if ev == "delta")
        self.assertNotIn("evil-phish.example", streamed_text)
        meta = dict(events)["meta"]
        self.assertEqual(meta["mode"], "guided_local")

    def test_05_timeout_emits_safe_error_event(self) -> None:
        with patch(
            "app.api.v1.assistant.handle_assistant_chat",
            new=AsyncMock(side_effect=asyncio.TimeoutError()),
        ):
            code, _, raw = asyncio.run(
                _asgi_post(
                    self.app,
                    "/api/v1/assistant/chat/stream",
                    {"message": "How do QR code scams work?"},
                    headers=self.auth_headers,
                )
            )
        self.assertEqual(code, 200)
        events = _parse_sse(raw)
        err_events = [d for ev, d in events if ev == "error"]
        self.assertEqual(len(err_events), 1)
        self.assertEqual(err_events[0]["code"], "TIMEOUT")

    def test_06_concurrent_request_same_user_blocked(self) -> None:
        lock = _get_user_stream_lock(self.user_id)

        async def _run():
            async with lock:
                return await _asgi_post(
                    self.app,
                    "/api/v1/assistant/chat/stream",
                    {"message": "What is phishing?"},
                    headers=self.auth_headers,
                )

        code, _, raw = asyncio.run(_run())
        self.assertEqual(code, 200)
        events = _parse_sse(raw)
        err_events = [d for ev, d in events if ev == "error"]
        self.assertEqual(len(err_events), 1)
        self.assertEqual(err_events[0]["code"], "CONCURRENT_REQUEST")

    def test_07_rate_limit_and_non_streaming_backward_compat(self) -> None:
        # Backward compatibility of POST /api/v1/assistant/chat
        code_ok, _, body_ok = asyncio.run(
            _asgi_post(
                self.app,
                "/api/v1/assistant/chat",
                {"message": "How do QR code scams work?"},
                headers=self.auth_headers,
            )
        )
        self.assertEqual(code_ok, 200)
        self.assertEqual(json.loads(body_ok)["mode"], "guided_local")

        # Exhaust rate limit
        for _ in range(9):
            assistant_rate_limiter.check_and_record(self.user_id, max_requests=10, window_seconds=60)
        code_429, _, _ = asyncio.run(
            _asgi_post(
                self.app,
                "/api/v1/assistant/chat/stream",
                {"message": "What is phishing?"},
                headers=self.auth_headers,
            )
        )
        self.assertEqual(code_429, 429)

    def test_08_client_disconnect_stops_stream_cleanly(self) -> None:
        code, headers, raw = asyncio.run(
            _asgi_post(
                self.app,
                "/api/v1/assistant/chat/stream",
                {"message": "How do QR code scams work?"},
                headers=self.auth_headers,
                disconnect_immediately=True,
            )
        )
        self.assertEqual(code, 200)
        self.assertIn("text/event-stream", headers.get("content-type", ""))
        self.assertEqual(_parse_sse(raw), [])


if __name__ == "__main__":
    unittest.main()
