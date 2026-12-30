"""Regression tests for generic account compromise classification & email follow-up context.

Covers all 9 required scenarios:
    1. Generic hacked-account question does not assume WhatsApp.
    2. Generic hacked-account question does not assume banking.
    3. Follow-up "mail" correctly identifies email compromise (with all 7 email steps).
    4. Follow-up "Instagram" correctly identifies Instagram compromise.
    5. Follow-up "WhatsApp" correctly identifies WhatsApp compromise.
    6. Email compromise does not produce loan-hijacking guidance.
    7. Unknown attack mechanism remains undetermined.
    8. Explicitly introducing a separate banking incident can still change incident classification.
    9. Existing lottery-scam follow-up tests remain passing (also checked via full suite).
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
from app.services.llm import get_conversation_memory_manager


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        APP_ENV="development",
        JWT_SECRET_KEY="a" * 48,
        ASSISTANT_LLM_PROVIDER="none",
        ASSISTANT_LLM_API_KEY="",
        ASSISTANT_LLM_MODEL="",
        ASSISTANT_LLM_BASE_URL="",
    )


class GenericAccountCompromiseCorrectionTests(unittest.TestCase):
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
                user_id="generic-ato-user",
                payload=AssistantChatRequest(message=message, conversation_history=turns),
                settings=self.settings,
            )
        )

    def _turn1_history(self, query: str = "what i have to do if someone hacked my account"):
        r1 = self._ask(query)
        hist = [{"role": "user", "content": query}, {"role": "assistant", "content": r1.reply}]
        return r1, hist

    def test_01_and_02_generic_compromise_does_not_assume_whatsapp_or_banking(self) -> None:
        for q in (
            "what i have to do if someone hacked my account",
            "What should I do if someone hacked my account?",
        ):
            with self.subTest(q=q):
                r1 = self._ask(q)
                self.assertEqual(r1.intent, "hacked_account")
                self.assertEqual(r1.urgency, "high")
                self.assertEqual(r1.matched_category_id, "cat30_account_takeover_credential_theft")
                self.assertEqual(r1.matched_subcategory, "General Account Compromise")
                self.assertEqual(r1.scenario_context["affected_platforms"], [])
                self.assertEqual(r1.scenario_context["attack_mechanism"], "undetermined")
                low = r1.reply.lower()
                self.assertIn("suspected account compromise", low)
                self.assertIn("platform:** undetermined", low)
                self.assertIn("attack mechanism:** undetermined", low)
                self.assertIn("which account was compromised", low)
                # Must NOT assume WhatsApp recovery or loan hijacking or primary-email-first universally
                self.assertNotIn("whatsapp account takeover via code", low)
                self.assertNotIn("re-register your phone number", low)
                self.assertNotIn("pre-approved loan hijacking", low)
                self.assertNotIn("recover your primary email first", low)

    def test_03_and_06_followup_mail_identifies_email_without_loan_hijacking(self) -> None:
        for q in (
            "what i have to do if someone hacked my account",
            "What should I do if someone hacked my account?",
        ):
            _, hist = self._turn1_history(q)
            for fu in ("mail", "email"):
                with self.subTest(q=q, fu=fu):
                    r2 = self._ask(fu, hist)
                    self.assertEqual(r2.intent, "hacked_account")
                    self.assertEqual(r2.question_mode, "incident")
                    self.assertEqual(r2.urgency, "high")
                    self.assertEqual(r2.matched_category_id, "cat30_account_takeover_credential_theft")
                    self.assertEqual(r2.matched_subcategory, "Email Account Takeover")
                    self.assertEqual(r2.scenario_context["affected_platforms"], ["email"])
                    self.assertEqual(r2.scenario_context["attack_mechanism"], "undetermined")
                    low = r2.reply.lower()
                    self.assertIn("email account takeover", low)
                    self.assertNotIn("loan hijacking", low)
                    self.assertNotIn("online & mobile banking takeover", low)
                    # Verify all 7 email-specific recovery steps
                    for expected in (
                        "official provider recovery process",
                        "change the password using a trusted device",
                        "revoke unfamiliar active sessions",
                        "recovery email and phone settings",
                        "forwarding rules, filters, and unfamiliar app passwords",
                        "enable mfa",
                        "other accounts that depend on the compromised email",
                    ):
                        self.assertIn(expected, low, f"Missing {expected!r}")

    def test_04_followup_instagram_identifies_instagram_compromise(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("Instagram", hist)
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertEqual(r2.scenario_context["affected_platforms"], ["instagram"])
        self.assertEqual(r2.scenario_context["attack_mechanism"], "undetermined")
        self.assertIn("instagram", r2.reply.lower())
        self.assertNotIn("loan hijacking", r2.reply.lower())
        self.assertNotIn("faq.whatsapp.com", r2.reply.lower())

    def test_05_followup_whatsapp_identifies_whatsapp_compromise(self) -> None:
        _, hist = self._turn1_history()
        r2 = self._ask("WhatsApp", hist)
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertEqual(r2.scenario_context["affected_platforms"], ["whatsapp"])
        self.assertEqual(r2.scenario_context["attack_mechanism"], "undetermined")
        self.assertIn("whatsapp", r2.reply.lower())
        self.assertNotIn("loan hijacking", r2.reply.lower())
        self.assertNotIn("instagram.com/hacked", r2.reply.lower())

    def test_07_and_08_mechanism_undetermined_and_new_banking_incident_overrides(self) -> None:
        _, hist = self._turn1_history()
        r_bank = self._ask("Money was deducted from my bank account without my permission!", hist)
        self.assertEqual(r_bank.intent, "incident_money_lost")
        self.assertEqual(r_bank.question_mode, "incident")
        self.assertEqual(r_bank.urgency, "critical")
        self.assertIn("bank", r_bank.reply.lower())
        self.assertIn("1930", r_bank.reply.lower())


if __name__ == "__main__":
    unittest.main()
