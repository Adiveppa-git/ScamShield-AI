"""Unit tests for the isolated Google Gemini M1 foundation (`app.services.llm`).

All external Gemini API calls are mocked — zero real API keys or network access
are required for this test suite.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.llm import (
    GeminiProvider,
    GeminiService,
    LLMAuthError,
    LLMConfigurationError,
    LLMGenerationRequest,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMValidationError,
    build_gemini_service,
    redact_secret_value,
)

FAKE_KEY = "AIzaFakeSecretKeyForUnitTestingOnly1234567890"
FAKE_MODEL = "gemini-test-flash"


class _FakeModels:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[dict] = []

    def generate_content(self, *, model: str, contents: str, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self._handler(model=model, contents=contents, config=config)


class _FakeClient:
    def __init__(self, handler):
        self.models = _FakeModels(handler)


def _make_settings(**overrides) -> Settings:
    defaults = {
        "_env_file": None,
        "APP_ENV": "development",
        "JWT_SECRET_KEY": "m" * 40,
        "ASSISTANT_LLM_PROVIDER": "none",
        "ASSISTANT_LLM_FALLBACK": "guided_local",
        "GEMINI_API_KEY": "",
        "GEMINI_MODEL": "",
        "GEMINI_ENABLED": False,
        "GEMINI_TIMEOUT_SECONDS": 30.0,
        "GEMINI_MAX_OUTPUT_TOKENS": 2048,
    }
    defaults.update(overrides)
    return Settings(**defaults)


class _CodedError(Exception):
    def __init__(self, message: str, code: int):
        super().__init__(message)
        self.code = code


class GeminiFoundationUnitTests(unittest.TestCase):
    def test_01_provider_initialization_and_safe_repr(self) -> None:
        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            timeout_seconds=15.0,
            default_max_output_tokens=1024,
        )
        self.assertTrue(prov.is_configured())
        self.assertEqual(prov.provider_name, "gemini")
        self.assertNotIn(FAKE_KEY, repr(prov))
        self.assertIn(FAKE_MODEL, repr(prov))

        unconfigured = GeminiProvider(api_key="", model="")
        self.assertFalse(unconfigured.is_configured())
        self.assertNotIn("AIza", repr(unconfigured))

    def test_02_missing_api_key_and_missing_model(self) -> None:
        no_key = GeminiProvider(api_key="", model=FAKE_MODEL)
        with self.assertRaises(LLMConfigurationError) as ctx1:
            no_key.generate_text(LLMGenerationRequest(prompt="Hello"))
        self.assertEqual(ctx1.exception.code, "configuration_error")

        no_model = GeminiProvider(api_key=FAKE_KEY, model="")
        with self.assertRaises(LLMConfigurationError) as ctx2:
            no_model.generate_text(LLMGenerationRequest(prompt="Hello"))
        self.assertEqual(ctx2.exception.code, "configuration_error")

    def test_03_successful_generation_and_normalization(self) -> None:
        fake_response = SimpleNamespace(
            text="  OK — phishing is a social-engineering attack.  ",
            candidates=[SimpleNamespace(finish_reason="STOP")],
            usage_metadata=SimpleNamespace(
                prompt_token_count=12,
                candidates_token_count=9,
                total_token_count=21,
            ),
        )
        fake_client = _FakeClient(lambda **_kw: fake_response)
        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            timeout_seconds=20.0,
            default_max_output_tokens=512,
            client_factory=lambda _k, _t: fake_client,
        )
        svc = GeminiService(
            provider=prov,
            enabled=True,
            fallback_mode="guided_local",
            max_output_tokens=512,
            timeout_seconds=20.0,
        )
        result = svc.generate("Define phishing.", system_instruction="Be concise.", max_output_tokens=9999)
        self.assertEqual(result.text, "OK — phishing is a social-engineering attack.")
        self.assertEqual(result.provider, "gemini")
        self.assertEqual(result.model, FAKE_MODEL)
        self.assertEqual(result.finish_reason, "STOP")
        self.assertEqual(result.input_tokens, 12)
        self.assertEqual(result.output_tokens, 9)
        self.assertEqual(result.total_tokens, 21)
        self.assertEqual(result.fallback_mode, "guided_local")
        self.assertGreaterEqual(result.latency_ms, 0.0)
        # Ensure configured max_output_tokens capped the oversized request (9999 -> 512)
        called_cfg = fake_client.models.calls[0]["config"]
        cfg_max = getattr(called_cfg, "max_output_tokens", None)
        if cfg_max is None and isinstance(called_cfg, dict):
            cfg_max = called_cfg.get("max_output_tokens")
        self.assertEqual(cfg_max, 512)

        # Async wrapper also works cleanly
        async_result = asyncio.run(svc.generate_async("Ping"))
        self.assertEqual(async_result.provider, "gemini")
        self.assertTrue(async_result.text)

    def test_04_empty_and_invalid_inputs(self) -> None:
        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(lambda **_kw: SimpleNamespace(text="OK")),
        )
        svc = GeminiService(provider=prov, enabled=True)
        for bad_prompt in ("", "   ", "\n\t"):
            with self.assertRaises(LLMValidationError):
                svc.generate(bad_prompt)
        with self.assertRaises(LLMValidationError):
            svc.generate("a" * 8001)
        with self.assertRaises(LLMValidationError):
            svc.generate("hi", max_output_tokens=0)
        with self.assertRaises(LLMValidationError):
            svc.generate("hi", temperature=2.5)

    def test_05_invalid_api_credentials_never_leak_key(self) -> None:
        def _boom(**_kw):
            raise _CodedError(f"API key not valid: {FAKE_KEY}", code=401)

        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(_boom),
        )
        with self.assertRaises(LLMAuthError) as ctx:
            prov.generate_text(LLMGenerationRequest(prompt="Hi"))
        self.assertEqual(ctx.exception.code, "auth_error")
        self.assertFalse(ctx.exception.retryable)
        self.assertNotIn(FAKE_KEY, str(ctx.exception))

    def test_06_timeout_handling(self) -> None:
        def _timeout(**_kw):
            raise TimeoutError(f"Request timed out with key={FAKE_KEY}")

        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(_timeout),
        )
        with self.assertRaises(LLMTimeoutError) as ctx:
            prov.generate_text(LLMGenerationRequest(prompt="Hi"))
        self.assertEqual(ctx.exception.code, "timeout")
        self.assertTrue(ctx.exception.retryable)
        self.assertNotIn(FAKE_KEY, str(ctx.exception))

    def test_07_rate_limit_handling(self) -> None:
        def _quota(**_kw):
            raise _CodedError("RESOURCE_EXHAUSTED: quota exceeded", code=429)

        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(_quota),
        )
        with self.assertRaises(LLMRateLimitError) as ctx:
            prov.generate_text(LLMGenerationRequest(prompt="Hi"))
        self.assertEqual(ctx.exception.code, "rate_limit")
        self.assertTrue(ctx.exception.retryable)

    def test_08_provider_network_and_empty_response_errors(self) -> None:
        prov_net = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(
                lambda **_kw: (_ for _ in ()).throw(ConnectionError("connection reset by peer"))
            ),
        )
        with self.assertRaises(LLMProviderError) as ctx_net:
            prov_net.generate_text(LLMGenerationRequest(prompt="Hi"))
        self.assertEqual(ctx_net.exception.code, "network_error")
        self.assertTrue(ctx_net.exception.retryable)

        prov_empty = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(lambda **_kw: SimpleNamespace(text="   ")),
        )
        with self.assertRaises(LLMProviderError) as ctx_empty:
            prov_empty.generate_text(LLMGenerationRequest(prompt="Hi"))
        self.assertEqual(ctx_empty.exception.code, "empty_response")

    def test_09_secret_redaction_helper(self) -> None:
        raw = (
            f"Error x-goog-api-key: {FAKE_KEY} Authorization: Bearer secretToken12345 "
            "url=https://example.com?key=MyHiddenKey98765"
        )
        cleaned = redact_secret_value(raw, known_secrets=(FAKE_KEY,))
        self.assertNotIn(FAKE_KEY, cleaned)
        self.assertNotIn("secretToken12345", cleaned)
        self.assertNotIn("MyHiddenKey98765", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_10_guided_local_fallback_default_and_disabled_behavior(self) -> None:
        settings = _make_settings()
        self.assertFalse(settings.GEMINI_ENABLED)
        self.assertEqual(settings.ASSISTANT_LLM_FALLBACK, "guided_local")
        svc = build_gemini_service(settings)
        status = svc.get_status()
        self.assertFalse(status.enabled)
        self.assertFalse(status.configured)
        self.assertEqual(status.fallback_mode, "guided_local")

        with self.assertRaises(LLMConfigurationError) as ctx:
            svc.generate("Hello")
        self.assertIn("guided_local", str(ctx.exception))

        conn = svc.check_connectivity()
        self.assertFalse(conn["ok"])
        self.assertEqual(conn["error_code"], "disabled")
        self.assertEqual(conn["fallback_mode"], "guided_local")

    def test_11_connectivity_check_success_and_error_paths(self) -> None:
        ok_prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(lambda **_kw: SimpleNamespace(text="OK")),
        )
        ok_svc = GeminiService(provider=ok_prov, enabled=True)
        res_ok = ok_svc.check_connectivity()
        self.assertTrue(res_ok["ok"])
        self.assertEqual(res_ok["response_preview"], "OK")
        self.assertNotIn(FAKE_KEY, str(res_ok))

        bad_prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(
                lambda **_kw: (_ for _ in ()).throw(_CodedError(f"bad key {FAKE_KEY}", 403))
            ),
        )
        bad_svc = GeminiService(provider=bad_prov, enabled=True)
        res_bad = bad_svc.check_connectivity()
        self.assertFalse(res_bad["ok"])
        self.assertEqual(res_bad["error_code"], "auth_error")
        self.assertNotIn(FAKE_KEY, str(res_bad))


if __name__ == "__main__":
    unittest.main()
