"""Regression tests for live testing incident classification & context correction.

Covers:
    - Turn 1: "I received a suspicious WhatsApp message saying I won a lottery."
    - Turn 2: "It contains a payment link." -> keeps Lottery / Prize Scam (NO ATO)
    - Turn 3: "Should I click it?" -> advises not to click, independent verification (NO ATO)
    - Turn 4: "What should I do if I already opened it?" -> staged link exposure guidance (NO ATO)
    - WhatsApp platform mention without account takeover.
    - Actual confirmed WhatsApp account takeover (still works!).
    - Explicit user correction of incident type.
    - Multiple incident types in one conversation.
    - Context retention without incident promotion.
    - General phishing question ("What is phishing, and how can I identify a phishing message?")
      with all 6 indicators, clone phishing as one subtype, and no duplicate MFA advice.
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
from app.services.conversation_context import build_conversation_state
from app.services.llm import get_conversation_memory_manager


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


class LiveIncidentContextCorrectionTests(unittest.TestCase):
    def setUp(self) -> None:
        get_conversation_memory_manager().clear_all()
        self.settings = _settings()

    def _ask(self, message: str, history: list[dict[str, str]] | None = None):
        turns = [
            AssistantConversationTurn(role=h["role"], content=h["content"])
            for h in (history or [])
        ]
        return asyncio.run(
            handle_assistant_chat(
                None,
                user_id="live-corr-user",
                payload=AssistantChatRequest(message=message, conversation_history=turns),
                settings=self.settings,
            )
        )

    def test_01_lottery_scam_four_turn_conversation_never_promotes_to_ato(self) -> None:
        t1 = "I received a suspicious WhatsApp message saying I won a lottery."
        r1 = self._ask(t1)
        self.assertEqual(r1.matched_category_id, "cat25_lottery_prize_sweepstakes")
        self.assertEqual(r1.scenario_context["affected_platforms"], [])
        self.assertNotIn("account_takeover", r1.scenario_context["incident_types"])
        self.assertNotIn("Account Takeover — WhatsApp", r1.reply)
        hist = [{"role": "user", "content": t1}, {"role": "assistant", "content": r1.reply}]

        # Turn 2: payment link
        t2 = "It contains a payment link."
        r2 = self._ask(t2, hist)
        self.assertEqual(r2.matched_category_id, "cat25_lottery_prize_sweepstakes")
        self.assertNotEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.scenario_context["affected_platforms"], [])
        self.assertNotIn("account_takeover", r2.scenario_context["incident_types"])
        self.assertIn("lottery / prize scam", r2.reply.lower())
        self.assertIn("suspicious payment link", r2.reply.lower())
        self.assertIn("not established", r2.reply.lower())
        self.assertNotIn("account takeover — whatsapp", r2.reply.lower())
        self.assertNotIn("re-register your phone number", r2.reply.lower())
        hist += [{"role": "user", "content": t2}, {"role": "assistant", "content": r2.reply}]

        # Turn 3: should I click it?
        t3 = "Should I click it?"
        r3 = self._ask(t3, hist)
        self.assertEqual(r3.matched_category_id, "cat25_lottery_prize_sweepstakes")
        self.assertNotEqual(r3.intent, "hacked_account")
        self.assertIn("do not click", r3.reply.lower())
        self.assertIn("official", r3.reply.lower())
        self.assertIn("not established", r3.reply.lower())
        self.assertNotIn("account takeover — whatsapp", r3.reply.lower())
        hist += [{"role": "user", "content": t3}, {"role": "assistant", "content": r3.reply}]

        # Turn 4: what if I already opened it?
        t4 = "What should I do if I already opened it?"
        r4 = self._ask(t4, hist)
        self.assertEqual(r4.matched_category_id, "cat25_lottery_prize_sweepstakes")
        self.assertNotEqual(r4.intent, "hacked_account")
        low4 = r4.reply.lower()
        self.assertIn("close", low4)
        self.assertIn("passwords", low4)
        self.assertIn("otp", low4)
        self.assertIn("apk", low4)
        self.assertIn("1930", low4)
        self.assertIn("https://cybercrime.gov.in/", low4)
        self.assertIn("evidence", low4)
        self.assertNotIn("account takeover — whatsapp", low4)
        self.assertNotIn("re-register your phone number", low4)

    def test_02_whatsapp_channel_mention_without_account_takeover(self) -> None:
        hist = [
            {
                "role": "user",
                "content": "I received a suspicious WhatsApp message saying I won a lottery.",
            }
        ]
        cs = build_conversation_state(hist)
        self.assertEqual(cs.affected_platforms, [])
        self.assertIn("whatsapp", cs.channel_platforms)
        self.assertIn("lottery_prize_scam", cs.scam_topics)
        self.assertNotIn("account_takeover", cs.incident_types)

    def test_03_confirmed_whatsapp_account_takeover_still_works(self) -> None:
        t1 = "Someone hacked my WhatsApp."
        r1 = self._ask(t1)
        self.assertEqual(r1.intent, "hacked_account")
        self.assertEqual(r1.question_mode, "incident")
        self.assertEqual(r1.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertIn("whatsapp", r1.reply.lower())

    def test_04_explicit_user_correction_of_incident_type(self) -> None:
        hist = [
            {
                "role": "user",
                "content": "I received a suspicious WhatsApp message saying I won a lottery.",
            },
            {
                "role": "assistant",
                "content": "Lottery scam overview.",
            },
            {
                "role": "user",
                "content": "Actually, it is a fake job offer scam, not a lottery.",
            },
        ]
        cs = build_conversation_state(hist)
        self.assertEqual(cs.affected_platforms, [])
        self.assertIn("job_scam", cs.scam_topics)
        self.assertNotIn("lottery_prize_scam", cs.scam_topics)

    def test_05_multiple_incident_types_in_one_conversation(self) -> None:
        hist = [
            {"role": "user", "content": "I received a suspicious WhatsApp message saying I won a lottery."},
            {"role": "assistant", "content": "Lottery scam guidance."},
            {"role": "user", "content": "Someone also hacked my Instagram account and changed my password."},
        ]
        cs = build_conversation_state(hist)
        self.assertIn("lottery_prize_scam", cs.scam_topics)
        self.assertIn("account_takeover", cs.incident_types)
        self.assertEqual(cs.affected_platforms, ["instagram"])
        self.assertIn("whatsapp", cs.channel_platforms)

    def test_06_general_phishing_question_covers_all_indicators_without_dup_mfa(self) -> None:
        r = self._ask("What is phishing, and how can I identify a phishing message?")
        self.assertEqual(r.intent, "phishing_email")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_subcategory, "General Phishing Overview")
        low = r.reply.lower()
        for expected in (
            "phishing",
            "sender impersonation",
            "suspicious links",
            "urgency and threats",
            "unexpected attachments",
            "requests for credentials or payment",
            "look-alike domains",
            "clone phishing",
            "one subtype",
        ):
            self.assertIn(expected, low, f"Missing {expected!r}")
        # Ensure prevention section has no duplicated MFA bullet and clean numbering 1..6
        self.assertEqual(low.count("multi-factor authentication (mfa)"), 1)
        for num in range(1, 7):
            self.assertIn(f"\n{num}. ", r.reply)


if __name__ == "__main__":
    unittest.main()
