"""Unit & mocked-provider tests for Task 10.12 ContextPackage -> Gemini LLM Bridge.

NOTE: All Gemini SDK calls in this test suite are deterministically mocked.
Zero real API keys or live network requests are used here.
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
from app.services.context_assembly import assemble_from_hybrid_result
from app.services.llm.base_provider import (
    LLMAuthError,
    LLMConfigurationError,
    LLMGenerationRequest,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    LLMValidationError,
)
from app.services.llm.context_provider_bridge import (
    ContextLLMBridge,
    ProviderGenerationConfig,
)
from app.services.llm.gemini_provider import GeminiProvider
from app.services.llm.provider_factory import ProviderFactory
from app.services.semantic_retrieval import (
    HybridSearchHit,
    HybridSearchResult,
    StageTimingsMs,
)

FAKE_KEY = "AIzaFakeTask1012TestingKeyOnlyNotReal9876543210"
FAKE_MODEL = "gemini-test-flash"


class _CodedError(Exception):
    def __init__(self, message: str, code: int, headers: dict | None = None):
        super().__init__(message)
        self.code = code
        if headers is not None:
            self.response = SimpleNamespace(status_code=code, headers=headers)


class _FakeModels:
    def __init__(self, handler, count_handler=None):
        self._handler = handler
        self._count_handler = count_handler
        self.calls: list[dict] = []
        self.count_calls: list[dict] = []

    def generate_content(self, *, model: str, contents: str, config=None):
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self._handler(model=model, contents=contents, config=config)

    def count_tokens(self, *, model: str, contents: str):
        self.count_calls.append({"model": model, "contents": contents})
        if self._count_handler is None:
            return SimpleNamespace(total_tokens=42)
        return self._count_handler(model=model, contents=contents)


class _FakeClient:
    def __init__(self, handler, count_handler=None):
        self.models = _FakeModels(handler, count_handler=count_handler)


def _make_settings(**overrides) -> Settings:
    defaults = {
        "_env_file": None,
        "APP_ENV": "development",
        "JWT_SECRET_KEY": "z" * 40,
        "ASSISTANT_LLM_PROVIDER": "gemini",
        "ASSISTANT_LLM_FALLBACK": "guided_local",
        "GEMINI_ENABLED": True,
        "GEMINI_API_KEY": FAKE_KEY,
        "GEMINI_MODEL": FAKE_MODEL,
        "GEMINI_TIMEOUT_SECONDS": 20.0,
        "GEMINI_MAX_OUTPUT_TOKENS": 1024,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def _make_pkg(
    *,
    query: str = "buyer asked me to scan a QR code to receive a refund",
    retrieval_mode: str = "hybrid",
    degraded_mode: bool = False,
    fallback_reason: str | None = None,
    ood_rejected: bool = False,
    empty: bool = False,
):
    hits = (
        []
        if (ood_rejected or empty)
        else [
            HybridSearchHit(
                final_rank=1,
                chunk_id="chk_qr_001",
                point_id="pt_qr_001",
                document_id="doc_qr_001",
                source_id="NPCI",
                source_reference="https://www.npci.org.in/",
                filename="qr_scam.md",
                file_type="md",
                title="QR-Code Payment Fraud — Reverse-Payment QR Scam",
                section="Prevention",
                heading_path=["QR-Code Payment Fraud", "Prevention"],
                page_start=None,
                page_end=None,
                chunk_index=0,
                total_chunks=2,
                chunk_text="Never scan a QR code or enter your UPI PIN to receive money.",
                content_hash="abc123",
                dense_score=0.81,
                dense_rank=1,
                tfidf_score=0.45,
                tfidf_rank=1,
                bm25_score=0.66,
                bm25_rank=1,
                rrf_score=0.048,
                retrieval_methods=["dense", "tfidf", "bm25"],
                ranking_explanation="RRF=0.04800",
                metadata={"kb_domain": "cyber_fraud"},
            )
        ]
    )
    res = HybridSearchResult(
        hits=hits,
        query_used=query,
        expanded_terms=[],
        requested_mode="hybrid",
        retrieval_mode=retrieval_mode,  # type: ignore[arg-type]
        degraded_mode=degraded_mode,
        fallback_reason=fallback_reason,
        insufficient_evidence=len(hits) == 0,
        ood_rejected=ood_rejected,
        filters_applied={},
        rrf_k=60,
        candidate_counts={"merged_unique": len(hits)},
        timings_ms=StageTimingsMs(total_ms=10.0),
        model_name="BAAI/bge-small-en-v1.5",
        collection_name="scamshield_knowledge_base",
    )
    return assemble_from_hybrid_result(res)


class Task1012ContextProviderBridgeTests(unittest.TestCase):
    def test_01_provider_init_health_and_secret_safety(self) -> None:
        prov = GeminiProvider(api_key=FAKE_KEY, model=FAKE_MODEL, timeout_seconds=15.0, max_retries=1)
        self.assertTrue(prov.is_configured())
        health = prov.health_status()
        self.assertTrue(health["configured"])
        self.assertTrue(health["api_key_set"])
        self.assertEqual(health["model"], FAKE_MODEL)
        self.assertNotIn(FAKE_KEY, str(health))
        self.assertNotIn(FAKE_KEY, repr(prov))

    def test_02_missing_api_key_and_disabled_factory(self) -> None:
        pkg = _make_pkg()
        factory = ProviderFactory()
        bridge_missing = ContextLLMBridge(
            settings=_make_settings(GEMINI_API_KEY=""),
            provider_factory=factory,
        )
        resp_missing = bridge_missing.invoke(pkg)
        self.assertEqual(resp_missing.status, "error")
        self.assertEqual(resp_missing.error_code, "configuration_error")
        self.assertIn("GEMINI_API_KEY", resp_missing.error_message or "")

        bridge_disabled = ContextLLMBridge(
            settings=_make_settings(GEMINI_ENABLED=False),
            provider_factory=factory,
        )
        resp_disabled = bridge_disabled.invoke(pkg)
        self.assertEqual(resp_disabled.status, "error")
        self.assertEqual(resp_disabled.error_code, "disabled")

    def test_03_factory_selection_and_unsupported_provider(self) -> None:
        factory = ProviderFactory()
        sel_ok = factory.select_provider(_make_settings())
        self.assertTrue(sel_ok.available)
        self.assertEqual(sel_ok.provider_name, "gemini")

        sel_unsup = factory.select_provider(_make_settings(ASSISTANT_LLM_PROVIDER="openai_compatible"))
        self.assertFalse(sel_unsup.available)
        self.assertEqual(sel_unsup.error_code, "configuration_error")

    def test_04_context_package_validation_and_conversion(self) -> None:
        pkg = _make_pkg()
        bridge = ContextLLMBridge()
        with self.assertRaises(LLMValidationError):
            bridge.build_request("not_a_context_package")  # type: ignore[arg-type]

        req = bridge.build_request(pkg)
        self.assertEqual(req.context_id, pkg.context_id)
        self.assertEqual(req.retrieval_mode, "hybrid")
        self.assertEqual(req.source_references, pkg.source_references)
        self.assertIn("<retrieved_evidence>", req.user_prompt)
        self.assertIn("<untrusted_user_message>", req.user_prompt)
        self.assertIn("UNTRUSTED", req.trusted_system_instruction)
        self.assertIn("NPCI", req.user_prompt)

    def test_05_successful_mocked_invocation_and_token_accounting(self) -> None:
        fake_resp = SimpleNamespace(
            text="Never scan a QR code to receive money.",
            candidates=[SimpleNamespace(finish_reason="STOP")],
            usage_metadata=SimpleNamespace(
                prompt_token_count=128,
                candidates_token_count=11,
                total_token_count=139,
            ),
            response_id="gem_resp_123",
        )
        fake_client = _FakeClient(
            handler=lambda **_kw: fake_resp,
            count_handler=lambda **_kw: SimpleNamespace(total_tokens=124),
        )
        prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: fake_client,
        )
        pkg = _make_pkg()
        bridge = ContextLLMBridge(provider=prov)
        resp = bridge.invoke(pkg, generation_config=ProviderGenerationConfig(max_output_tokens=256))

        self.assertEqual(resp.status, "success")
        self.assertEqual(resp.provider_name, "gemini")
        self.assertEqual(resp.model_name, FAKE_MODEL)
        self.assertEqual(resp.finish_reason, "STOP")
        self.assertEqual(resp.provider_request_id, "gem_resp_123")
        self.assertEqual(resp.token_usage.context_estimated_tokens, pkg.estimated_token_usage)
        self.assertEqual(resp.token_usage.provider_counted_input_tokens, 124)
        self.assertEqual(resp.token_usage.token_count_source, "provider_count_tokens")
        self.assertEqual(resp.token_usage.actual_input_tokens, 128)
        self.assertEqual(resp.token_usage.actual_output_tokens, 11)
        self.assertEqual(resp.token_usage.actual_total_tokens, 139)
        self.assertEqual(resp.source_references[0].source_id, "NPCI")

        # Async wrapper also works cleanly
        async_resp = asyncio.run(bridge.invoke_async(pkg))
        self.assertEqual(async_resp.status, "success")

    def test_06_ood_empty_and_degraded_fallback_handling(self) -> None:
        called = {"n": 0}
        fake_client = _FakeClient(
            handler=lambda **_kw: (called.__setitem__("n", called["n"] + 1), SimpleNamespace(text="Should not run"))[1]
        )
        prov = GeminiProvider(api_key=FAKE_KEY, model=FAKE_MODEL, client_factory=lambda _k, _t: fake_client)
        bridge = ContextLLMBridge(provider=prov)

        ood_resp = bridge.invoke(_make_pkg(query="bake sourdough bread", ood_rejected=True))
        self.assertEqual(ood_resp.status, "skipped_ood")
        self.assertIsNone(ood_resp.text)
        self.assertEqual(called["n"], 0)

        empty_resp = bridge.invoke(_make_pkg(empty=True))
        self.assertEqual(empty_resp.status, "skipped_empty")
        self.assertIsNone(empty_resp.text)
        self.assertEqual(called["n"], 0)

        fb_pkg = _make_pkg(
            retrieval_mode="lexical_fallback",
            degraded_mode=True,
            fallback_reason="vector_store_error:RuntimeError",
        )
        fb_resp = bridge.invoke(fb_pkg)
        self.assertEqual(fb_resp.status, "success")
        self.assertEqual(fb_resp.retrieval_mode, "lexical_fallback")
        self.assertTrue(fb_resp.degraded_mode)
        self.assertEqual(fb_resp.fallback_reason, "vector_store_error:RuntimeError")
        self.assertEqual(called["n"], 1)

    def test_07_token_limit_exceeded_and_count_tokens_fallback(self) -> None:
        fake_client = _FakeClient(
            handler=lambda **_kw: SimpleNamespace(text="OK"),
            count_handler=lambda **_kw: SimpleNamespace(total_tokens=9000),
        )
        prov = GeminiProvider(api_key=FAKE_KEY, model=FAKE_MODEL, client_factory=lambda _k, _t: fake_client)
        bridge = ContextLLMBridge(provider=prov)
        resp = bridge.invoke(
            _make_pkg(),
            generation_config=ProviderGenerationConfig(model_context_limit=4096, max_output_tokens=512),
        )
        self.assertEqual(resp.status, "error")
        self.assertEqual(resp.error_code, "token_limit_exceeded")
        self.assertEqual(len(fake_client.models.calls), 0)

        # Token counter failure falls back honestly to heuristic estimate
        def _boom(**_kw):
            raise RuntimeError(f"count failed {FAKE_KEY}")

        fb_client = _FakeClient(handler=lambda **_kw: SimpleNamespace(text="OK"), count_handler=_boom)
        fb_prov = GeminiProvider(api_key=FAKE_KEY, model=FAKE_MODEL, client_factory=lambda _k, _t: fb_client)
        with self.assertRaises(LLMProviderError) as ct_err:
            fb_prov.count_tokens("hello")
        self.assertEqual(ct_err.exception.code, "provider_error")
        self.assertNotIn(FAKE_KEY, str(ct_err.exception))
        fb_resp = ContextLLMBridge(provider=fb_prov).invoke(_make_pkg())
        self.assertEqual(fb_resp.status, "success")
        self.assertIsNone(fb_resp.token_usage.provider_counted_input_tokens)
        self.assertEqual(fb_resp.token_usage.token_count_source, "heuristic_estimate")

    def test_08_error_classification_secret_redaction_and_malformed_response(self) -> None:
        cases = [
            (_CodedError(f"invalid key {FAKE_KEY}", 401), "auth_error", LLMAuthError),
            (_CodedError("rate limit exceeded", 429, headers={"Retry-After": "1.5"}), "rate_limit", LLMRateLimitError),
            (_CodedError("request timed out", 504), "timeout", LLMTimeoutError),
            (ConnectionError("connection reset"), "network_error", LLMProviderError),
            (_CodedError("model not found", 404), "configuration_error", LLMConfigurationError),
        ]
        for exc, expected_code, expected_cls in cases:
            prov = GeminiProvider(
                api_key=FAKE_KEY,
                model=FAKE_MODEL,
                max_retries=0,
                client_factory=lambda _k, _t, e=exc: _FakeClient(handler=lambda **_kw: (_ for _ in ()).throw(e)),
            )
            with self.assertRaises(expected_cls) as ctx:
                prov.generate_text(LLMGenerationRequest(prompt="hello"))
            self.assertEqual(ctx.exception.code, expected_code)
            self.assertNotIn(FAKE_KEY, str(ctx.exception))

        # Empty response
        empty_prov = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            client_factory=lambda _k, _t: _FakeClient(handler=lambda **_kw: SimpleNamespace(text="   ")),
        )
        with self.assertRaises(LLMProviderError) as ctx_empty:
            empty_prov.generate_text(LLMGenerationRequest(prompt="hello"))
        self.assertEqual(ctx_empty.exception.code, "empty_response")

        # Malformed response (None / non-string text)
        for bad_resp in (None, SimpleNamespace(text=12345), object()):
            bad_prov = GeminiProvider(
                api_key=FAKE_KEY,
                model=FAKE_MODEL,
                client_factory=lambda _k, _t, r=bad_resp: _FakeClient(handler=lambda **_kw: r),
            )
            with self.assertRaises(LLMProviderError) as ctx_bad:
                bad_prov.generate_text(LLMGenerationRequest(prompt="hello"))
            self.assertEqual(ctx_bad.exception.code, "provider_error")

    def test_09_bounded_retry_transient_only_and_no_retry_auth(self) -> None:
        sleeps: list[float] = []
        attempts = {"n": 0}

        def _transient_then_ok(**_kw):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise _CodedError("rate limit", 429, headers={"Retry-After": "1.0"})
            return SimpleNamespace(text="Recovered OK")

        prov_retry = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            max_retries=2,
            sleep_fn=sleeps.append,
            client_factory=lambda _k, _t: _FakeClient(handler=_transient_then_ok),
        )
        res = prov_retry.generate_text(LLMGenerationRequest(prompt="hello"))
        self.assertEqual(res.text, "Recovered OK")
        self.assertEqual(attempts["n"], 2)
        self.assertEqual(sleeps, [1.0])

        # Auth error must NOT be retried even when max_retries=2
        auth_attempts = {"n": 0}

        def _auth_fail(**_kw):
            auth_attempts["n"] += 1
            raise _CodedError("invalid api key", 401)

        prov_auth = GeminiProvider(
            api_key=FAKE_KEY,
            model=FAKE_MODEL,
            max_retries=2,
            sleep_fn=sleeps.append,
            client_factory=lambda _k, _t: _FakeClient(handler=_auth_fail),
        )
        with self.assertRaises(LLMAuthError):
            prov_auth.generate_text(LLMGenerationRequest(prompt="hello"))
        self.assertEqual(auth_attempts["n"], 1)


if __name__ == "__main__":
    unittest.main()
