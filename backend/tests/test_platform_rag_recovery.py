"""Regression tests for platform-specific multi-entity RAG response quality.

Covers all 8 required scenarios:
    1. Instagram-only account takeover.
    2. WhatsApp-only account takeover.
    3. Facebook-only account takeover.
    4. All three platforms (Instagram, WhatsApp, Facebook) in one query.
    5. Compromised primary email.
    6. Account takeover with financial loss (India & GLOBAL separation).
    7. Hypothetical account takeover question.
    8. Multi-turn follow-up asking for WhatsApp recovery steps.
"""

from __future__ import annotations

import asyncio
import re
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.schemas.assistant import AssistantChatRequest, AssistantConversationTurn
from app.services.assistant_service import handle_assistant_chat
from app.services.response_composer import validate_response_safety

_CRED_SOLICITATION_RE = re.compile(
    r"(?i)\b(?:please\s+(?:send|share|tell|provide|enter)\s+(?:me\s+)?(?:your|the)\s+"
    r"(?:password|otp|upi\s*pin|atm\s*pin|cvv|recovery\s+code|full\s+account\s+number))\b"
)


def _test_settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="development",
        JWT_SECRET_KEY="x" * 48,
        ASSISTANT_LLM_PROVIDER="none",
        ASSISTANT_LLM_API_KEY="",
        ASSISTANT_LLM_MODEL="",
        ASSISTANT_LLM_BASE_URL="",
    )


class PlatformSpecificRAGRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = _test_settings()

    def _ask(self, message: str, history: list[dict[str, str]] | None = None):
        turns = [
            AssistantConversationTurn(role=h["role"], content=h["content"])
            for h in (history or [])
        ]
        payload = AssistantChatRequest(message=message, conversation_history=turns)
        return asyncio.run(
            handle_assistant_chat(None, user_id="rag-platform-test", payload=payload, settings=self.settings)
        )

    def _assert_safe_and_honest(self, reply: str, region_code: str = "GLOBAL") -> None:
        self.assertIsNone(_CRED_SOLICITATION_RE.search(reply), f"Asked for sensitive creds: {reply}")
        self.assertNotIn("live-verified and working", reply.lower())
        _, flags = validate_response_safety(reply, region_code=region_code)
        self.assertNotIn("credential_request_detected", flags)
        self.assertNotIn("unsupported_guarantee_detected", flags)
        self.assertNotIn("blocked_unsafe_url", flags)
        self.assertNotIn("cross_region_india_leak", flags)

    def test_1_instagram_only_account_takeover(self) -> None:
        resp = self._ask("My Instagram account was hacked. How do I recover it?")
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "incident")
        self.assertEqual(resp.matched_category_id, "cat30_account_takeover_credential_theft")
        self.assertEqual(resp.scenario_context["affected_platforms"], ["instagram"])
        self.assertEqual(resp.scenario_context["platform_selection_mode"], "single")

        reply = resp.reply
        self.assertIn("**Instagram Recovery**", reply)
        self.assertIn("https://www.instagram.com/hacked/", reply)
        self.assertIn("https://help.instagram.com/", reply)
        self.assertIn("1. ", reply)
        self.assertIn("After regaining access:", reply)
        self.assertIn("reference link only; not live-verified", reply)
        # Focused single-platform guidance: must NOT pull in other platforms' sections
        self.assertNotIn("**WhatsApp Recovery**", reply)
        self.assertNotIn("**Facebook Recovery**", reply)
        self.assertNotIn("https://www.facebook.com/hacked/", reply)
        self.assertNotIn("https://faq.whatsapp.com/", reply)
        # No India-specific 1930 leak on country-unspecified query
        self.assertNotIn("1930", reply)
        self._assert_safe_and_honest(reply)

    def test_2_whatsapp_only_account_takeover(self) -> None:
        resp = self._ask("Someone accessed my WhatsApp account without permission. How do I recover it?")
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "incident")
        self.assertEqual(resp.matched_category_id, "cat30_account_takeover_credential_theft")
        self.assertEqual(resp.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertEqual(resp.scenario_context["platform_selection_mode"], "single")

        reply = resp.reply
        self.assertIn("**WhatsApp Recovery**", reply)
        self.assertIn("https://faq.whatsapp.com/", reply)
        self.assertIn("re-register using your own phone number", reply.lower())
        self.assertIn("two-step verification pin", reply.lower())
        self.assertIn("linked devices", reply.lower())
        self.assertIn("After regaining access:", reply)
        self.assertNotIn("**Instagram Recovery**", reply)
        self.assertNotIn("**Facebook Recovery**", reply)
        self.assertNotIn("1930", reply)
        self._assert_safe_and_honest(reply)

    def test_3_facebook_only_account_takeover(self) -> None:
        resp = self._ask("My Facebook account was hacked and locked out.")
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "incident")
        self.assertEqual(resp.matched_category_id, "cat30_account_takeover_credential_theft")
        self.assertEqual(resp.scenario_context["affected_platforms"], ["facebook"])
        self.assertEqual(resp.scenario_context["platform_selection_mode"], "single")

        reply = resp.reply
        self.assertIn("**Facebook Recovery**", reply)
        self.assertIn("https://www.facebook.com/hacked/", reply)
        self.assertIn("https://www.facebook.com/help/", reply)
        self.assertIn("ad accounts", reply.lower())
        self.assertIn("After regaining access:", reply)
        self.assertNotIn("**Instagram Recovery**", reply)
        self.assertNotIn("**WhatsApp Recovery**", reply)
        self.assertNotIn("1930", reply)
        self._assert_safe_and_honest(reply)

    def test_4_all_three_platforms_in_one_query(self) -> None:
        q = "Someone accessed my Instagram, WhatsApp or Facebook account. How can I recover it?"
        resp = self._ask(q)
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "incident")
        self.assertEqual(resp.urgency, "high")
        self.assertEqual(resp.scenario_context["affected_platforms"], [])
        self.assertEqual(resp.scenario_context["alternative_platforms"], ["instagram", "whatsapp", "facebook"])
        self.assertEqual(resp.scenario_context["platform_selection_mode"], "multiple_alternatives")
        self.assertFalse(resp.scenario_context["is_multi_incident"])
        self.assertLess(len(resp.reply), 4000)

        reply = resp.reply
        # Must NOT generate three full recovery procedures for unresolved alternatives
        self.assertNotIn("**Instagram Recovery**", reply)
        self.assertNotIn("**WhatsApp Recovery**", reply)
        self.assertNotIn("**Facebook Recovery**", reply)
        self.assertIn("which account was compromised", reply.lower())
        # Must NOT leak India-specific 1930 into a general GLOBAL account recovery answer
        self.assertNotIn("1930", reply)
        self.assertNotIn("cybercrime.gov.in", reply)
        self._assert_safe_and_honest(reply)

    def test_5_compromised_primary_email(self) -> None:
        resp = self._ask("Someone logged into my Gmail email account and changed settings.")
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "incident")
        self.assertEqual(resp.scenario_context["affected_platforms"], ["email"])
        reply = resp.reply
        self.assertIn("**Email Account Recovery**", reply)
        self.assertIn("forwarding rules", reply.lower())
        self.assertIn("app passwords", reply.lower())
        self.assertIn("connected third-party applications", reply.lower())
        self.assertIn("After regaining access:", reply)
        # No fabricated provider-specific URLs invented
        self.assertNotIn("https://www.instagram.com/hacked/", reply)
        self.assertNotIn("https://www.facebook.com/hacked/", reply)
        self.assertNotIn("1930", reply)
        self._assert_safe_and_honest(reply)

    def test_6_account_takeover_with_financial_loss(self) -> None:
        # India-specific financial loss combined with Instagram takeover
        r_in = self._ask("Someone hacked my Instagram account and money was deducted from my bank account in India.")
        self.assertEqual(r_in.intent, "hacked_account")
        self.assertEqual(r_in.urgency, "critical")
        self.assertEqual(r_in.region, "IN")
        self.assertIn("**Instagram Recovery**", r_in.reply)
        self.assertIn("https://www.instagram.com/hacked/", r_in.reply)
        self.assertIn("1930", r_in.reply)
        self.assertIn("financial cyber fraud only", r_in.reply.lower())
        self.assertIn("https://cybercrime.gov.in/", r_in.reply)
        # No duplicate identical helpline note
        self.assertEqual(r_in.reply.lower().count("1930"), 1)
        self._assert_safe_and_honest(r_in.reply, region_code="IN")

        # US financial loss combined with Instagram takeover must NOT leak India 1930
        r_us = self._ask("Someone hacked my Instagram account and money was deducted from my bank account in the United States.")
        self.assertEqual(r_us.region, "US")
        self.assertEqual(r_us.urgency, "critical")
        self.assertIn("**Instagram Recovery**", r_us.reply)
        self.assertIn("https://www.ic3.gov/", r_us.reply)
        self.assertNotIn("1930", r_us.reply)
        self.assertNotIn("cybercrime.gov.in", r_us.reply)
        self._assert_safe_and_honest(r_us.reply, region_code="US")

    def test_7_hypothetical_account_takeover_question(self) -> None:
        resp = self._ask("What if my Instagram gets hacked?")
        self.assertEqual(resp.intent, "hacked_account")
        self.assertEqual(resp.question_mode, "hypothetical")
        self.assertEqual(resp.urgency, "low")
        self.assertEqual(resp.scenario_context["affected_platforms"], ["instagram"])
        reply = resp.reply
        self.assertIn("assuming this has not happened", reply.lower())
        self.assertIn("**Instagram Recovery**", reply)
        self.assertIn("https://www.instagram.com/hacked/", reply)
        self.assertNotIn("**WhatsApp Recovery**", reply)
        self.assertNotIn("**Facebook Recovery**", reply)
        self.assertNotIn("1930", reply)
        self._assert_safe_and_honest(reply)

    def test_8_followup_asking_for_whatsapp_recovery_steps(self) -> None:
        first = self._ask("My account was hacked.")
        self.assertIn("which account was compromised", first.reply.lower())

        second = self._ask(
            "WhatsApp",
            history=[
                {"role": "user", "content": "My account was hacked."},
                {"role": "assistant", "content": first.reply},
            ],
        )
        self.assertEqual(second.intent, "hacked_account")
        self.assertEqual(second.question_mode, "incident")
        self.assertEqual(second.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertEqual(second.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**WhatsApp Recovery**", second.reply)
        self.assertIn("https://faq.whatsapp.com/", second.reply)
        self.assertIn("two-step verification pin", second.reply.lower())
        self.assertIn("linked devices", second.reply.lower())
        self.assertNotIn("**Instagram Recovery**", second.reply)
        self.assertNotIn("**Facebook Recovery**", second.reply)
        self.assertNotIn("1930", second.reply)
        self._assert_safe_and_honest(second.reply)


if __name__ == "__main__":
    unittest.main()
