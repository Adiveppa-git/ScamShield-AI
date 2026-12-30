"""Regression tests for live platform isolation and multi-turn conversation context.

Covers all 10 required scenarios (plus 'all three' and 'email' follow-ups) against
actual composed responses returned by `handle_assistant_chat()`:
    1. Alternative-platform initial query ("Instagram, WhatsApp or Facebook").
    2. Assistant asks for platform clarification (and stays under 4000 chars).
    3. User replies "instagram" -> Instagram recovery ONLY.
    4. User replies "WhatsApp" -> WhatsApp recovery ONLY.
    5. User replies "Facebook" -> Facebook recovery ONLY.
    6. User confirms two compromised platforms ("Instagram and Facebook").
    7. User requests comparison of three platforms (educational, no assumed compromise).
    8. User changes their answer ("instagram" -> "Actually, I meant WhatsApp").
    9. User says "none of these" -> no Instagram/WhatsApp/Facebook recovery procedures.
   10. Unrelated new topic after platform clarification ("How do QR code scams work?").
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.schemas.assistant import AssistantChatRequest, AssistantConversationTurn
from app.services.assistant_service import handle_assistant_chat


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="development",
        JWT_SECRET_KEY="c" * 48,
        ASSISTANT_LLM_PROVIDER="none",
        ASSISTANT_LLM_API_KEY="",
        ASSISTANT_LLM_MODEL="",
        ASSISTANT_LLM_BASE_URL="",
    )


class PlatformContextIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = _settings()
        self.alt_query = "Someone accessed my Instagram, WhatsApp or Facebook account. How can I recover it?"

    def _ask(self, message: str, history: list[dict[str, str]] | None = None):
        turns = [
            AssistantConversationTurn(role=h["role"], content=h["content"])
            for h in (history or [])
        ]
        payload = AssistantChatRequest(message=message, conversation_history=turns)
        return asyncio.run(
            handle_assistant_chat(None, user_id="ctx-isolation-test", payload=payload, settings=self.settings)
        )

    def _turn1_history(self) -> tuple[object, list[dict[str, str]]]:
        r1 = self._ask(self.alt_query)
        hist = [
            {"role": "user", "content": self.alt_query},
            {"role": "assistant", "content": r1.reply},
        ]
        return r1, hist

    def test_01_and_02_alternative_platform_query_asks_clarification(self) -> None:
        r1 = self._ask(self.alt_query)
        self.assertEqual(r1.intent, "hacked_account")
        self.assertEqual(r1.question_mode, "incident")
        self.assertEqual(r1.scenario_context["affected_platforms"], [])
        self.assertEqual(
            r1.scenario_context["alternative_platforms"],
            ["instagram", "whatsapp", "facebook"],
        )
        self.assertEqual(r1.scenario_context["platform_selection_mode"], "multiple_alternatives")
        self.assertFalse(r1.scenario_context["is_multi_incident"])
        self.assertLess(len(r1.reply), 4000)
        self.assertIn("which account was compromised", r1.reply.lower())
        self.assertNotIn("**Instagram Recovery**", r1.reply)
        self.assertNotIn("**WhatsApp Recovery**", r1.reply)
        self.assertNotIn("**Facebook Recovery**", r1.reply)
        self.assertNotIn("https://www.instagram.com/hacked/", r1.reply)
        self.assertNotIn("https://www.facebook.com/hacked/", r1.reply)
        self.assertNotIn("https://faq.whatsapp.com/", r1.reply)

    def test_03_followup_instagram_only(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("instagram", hist)
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertEqual(r2.scenario_context["affected_platforms"], ["instagram"])
        self.assertEqual(r2.scenario_context["alternative_platforms"], [])
        self.assertEqual(r2.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**Instagram Recovery**", r2.reply)
        self.assertIn("https://www.instagram.com/hacked/", r2.reply)
        self.assertNotIn("**WhatsApp Recovery**", r2.reply)
        self.assertNotIn("**Facebook Recovery**", r2.reply)
        self.assertNotIn("https://faq.whatsapp.com/", r2.reply)
        self.assertNotIn("https://www.facebook.com/hacked/", r2.reply)

    def test_04_followup_whatsapp_only(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("WhatsApp", hist)
        self.assertEqual(r2.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertEqual(r2.scenario_context["alternative_platforms"], [])
        self.assertEqual(r2.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**WhatsApp Recovery**", r2.reply)
        self.assertIn("https://faq.whatsapp.com/", r2.reply)
        self.assertNotIn("**Instagram Recovery**", r2.reply)
        self.assertNotIn("**Facebook Recovery**", r2.reply)

    def test_05_followup_facebook_only(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("Facebook", hist)
        self.assertEqual(r2.scenario_context["affected_platforms"], ["facebook"])
        self.assertEqual(r2.scenario_context["alternative_platforms"], [])
        self.assertEqual(r2.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**Facebook Recovery**", r2.reply)
        self.assertIn("https://www.facebook.com/hacked/", r2.reply)
        self.assertNotIn("**Instagram Recovery**", r2.reply)
        self.assertNotIn("**WhatsApp Recovery**", r2.reply)

    def test_06_followup_two_confirmed_platforms(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("Instagram and Facebook", hist)
        self.assertEqual(r2.scenario_context["affected_platforms"], ["instagram", "facebook"])
        self.assertEqual(r2.scenario_context["platform_selection_mode"], "multiple_confirmed")
        self.assertIn("**Instagram Recovery**", r2.reply)
        self.assertIn("**Facebook Recovery**", r2.reply)
        self.assertNotIn("**WhatsApp Recovery**", r2.reply)

    def test_07_comparison_of_three_platforms_educational(self) -> None:
        r = self._ask("Compare recovery steps for Instagram, WhatsApp and Facebook")
        self.assertEqual(r.question_mode, "educational")
        self.assertTrue(r.scenario_context["is_comparison"])
        self.assertEqual(r.scenario_context["affected_platforms"], [])
        self.assertEqual(
            r.scenario_context["comparison_platforms"],
            ["instagram", "whatsapp", "facebook"],
        )
        self.assertIn("**Instagram Recovery**", r.reply)
        self.assertIn("**WhatsApp Recovery**", r.reply)
        self.assertIn("**Facebook Recovery**", r.reply)
        self.assertIn("No Compromise Assumed", r.reply)

    def test_08_user_changes_answer(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("instagram", hist)
        hist.extend([
            {"role": "user", "content": "instagram"},
            {"role": "assistant", "content": r2.reply},
        ])
        r3 = self._ask("Actually, I meant WhatsApp", hist)
        self.assertEqual(r3.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertEqual(r3.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**WhatsApp Recovery**", r3.reply)
        self.assertIn("https://faq.whatsapp.com/", r3.reply)
        self.assertNotIn("**Instagram Recovery**", r3.reply)
        self.assertNotIn("**Facebook Recovery**", r3.reply)

    def test_09_user_says_none_of_these(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("none of these", hist)
        self.assertEqual(r2.scenario_context["affected_platforms"], [])
        self.assertEqual(r2.scenario_context["alternative_platforms"], [])
        self.assertEqual(r2.scenario_context["platform_selection_mode"], "none_selected")
        self.assertNotIn("**Instagram Recovery**", r2.reply)
        self.assertNotIn("**WhatsApp Recovery**", r2.reply)
        self.assertNotIn("**Facebook Recovery**", r2.reply)
        self.assertIn("which platform, bank, or online service was affected", r2.reply.lower())

    def test_10_unrelated_new_topic_after_clarification(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("How do QR code scams work?", hist)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.matched_category_id, "cat12_qr_code_fraud")
        self.assertEqual(r2.scenario_context["affected_platforms"], [])
        self.assertNotIn("**Instagram Recovery**", r2.reply)
        self.assertNotIn("**WhatsApp Recovery**", r2.reply)
        self.assertNotIn("**Facebook Recovery**", r2.reply)

    def test_11_followup_all_three_and_email(self) -> None:
        _, hist = self._turn1_history()
        r_all = self._ask("all three", hist)
        self.assertEqual(
            r_all.scenario_context["affected_platforms"],
            ["instagram", "whatsapp", "facebook"],
        )
        self.assertEqual(r_all.scenario_context["platform_selection_mode"], "multiple_confirmed")
        self.assertIn("**Instagram Recovery**", r_all.reply)
        self.assertIn("**WhatsApp Recovery**", r_all.reply)
        self.assertIn("**Facebook Recovery**", r_all.reply)

        r_email = self._ask("email", hist)
        self.assertEqual(r_email.scenario_context["affected_platforms"], ["email"])
        self.assertEqual(r_email.scenario_context["platform_selection_mode"], "single")
        self.assertIn("**Email Account Recovery**", r_email.reply)
        self.assertNotIn("**Instagram Recovery**", r_email.reply)
        self.assertNotIn("**WhatsApp Recovery**", r_email.reply)
        self.assertNotIn("**Facebook Recovery**", r_email.reply)


if __name__ == "__main__":
    unittest.main()
