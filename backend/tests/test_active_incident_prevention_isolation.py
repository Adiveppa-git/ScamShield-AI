"""Regression tests for active-incident vs. independent preventive question isolation.

Covers:
    1. Facebook hacked -> "How can I protect Instagram?" (exact live failure!).
    2. Instagram hacked -> "How do I secure my Facebook account?".
    3. Facebook hacked -> "How can I protect my Gmail?".
    4. Facebook hacked -> "How do I secure my Android phone?".
    5. Facebook hacked -> General 2FA education ("What is two-factor authentication?").
    6. Facebook hacked -> Explicit Facebook recovery follow-up ("What should I do about Facebook?").
    7. Facebook hacked -> Instagram explicitly hacked (combined FB+IG recovery).
    8. Both Facebook and Instagram explicitly compromised.
    9. Facebook hacked -> Unrelated phishing education ("How do phishing attacks work?").
   10. Instagram prevention must NOT create a compromise incident in state/memory.
   11. Preventive questions must NOT receive account recovery / active-override responses.
   12. Active incident memory must survive unrelated preventive/educational questions.
   13. Short natural preventive phrasing ("How do I secure my phone?", "How can I prevent account hacking?").
   14. Legitimate active-incident follow-ups continue working ("What should I do next?",
       "I already changed my password.", "I lost access to my recovery email.",
       "The hacker changed my phone number.").
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.schemas.assistant import AssistantChatRequest, AssistantConversationTurn
from app.services.assistant_service import handle_assistant_chat
from app.services.conversation_context import build_conversation_state
from app.services.llm import get_conversation_memory_manager


async def _chat(
    message: str,
    history: list[AssistantConversationTurn] | None = None,
    user_id: str = "prev-iso-user",
):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id=user_id,
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )


def _assert_not_active_override(tc: unittest.TestCase, reply: str) -> None:
    low = reply.lower()
    tc.assertNotIn("to keep guidance focused on your active", low)
    tc.assertNotIn("facebook.com/hacked", low)
    tc.assertNotIn("instagram.com/hacked", low)


class ActiveIncidentPreventionIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        mgr = get_conversation_memory_manager()
        for i in range(1, 20):
            mgr.reset(user_id=f"prev-iso-{i}", session_id="default")

    async def test_01_exact_three_turn_fb_protect_instagram_resume_fb(self) -> None:
        uid = "prev-iso-1"
        h: list[AssistantConversationTurn] = []

        # Turn 1: Facebook compromised
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, h, user_id=uid)
        self.assertEqual(r1.intent, "hacked_account")
        self.assertEqual(r1.question_mode, "incident")
        self.assertIn("facebook.com/hacked", r1.reply.lower())
        h.extend([
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ])

        # Turn 2: Short preventive Instagram question (NO "my" / NO "account"!)
        q2 = "How can I protect Instagram?"
        r2 = await _chat(q2, h, user_id=uid)
        low2 = r2.reply.lower()
        sc2 = r2.scenario_context or {}
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.urgency, "low")
        self.assertEqual(sc2.get("affected_platforms"), [])
        self.assertEqual(sc2.get("incident_types"), [])
        _assert_not_active_override(self, r2.reply)
        self.assertNotIn("facebook", low2)
        for req in (
            "unique, strong password",
            "two-factor authentication",
            "login activity",
            "recovery email",
            "connected application permissions",
            "phishing",
            "accounts center",
            "help.instagram.com",
        ):
            self.assertIn(req, low2)
        h.extend([
            AssistantConversationTurn(role="user", content=q2),
            AssistantConversationTurn(role="assistant", content=r2.reply),
        ])

        # Turn 3: Explicit Facebook resumption — ONLY Facebook!
        q3 = "What should I do about Facebook?"
        r3 = await _chat(q3, h, user_id=uid)
        low3 = r3.reply.lower()
        sc3 = r3.scenario_context or {}
        self.assertEqual(r3.intent, "hacked_account")
        self.assertEqual(r3.question_mode, "incident")
        self.assertEqual(sc3.get("affected_platforms"), ["facebook"])
        self.assertFalse(sc3.get("is_multi_incident"))
        self.assertIn("facebook.com/hacked", low3)
        self.assertNotIn("instagram", low3)

    async def test_02_instagram_hacked_then_facebook_protection(self) -> None:
        uid = "prev-iso-2"
        q1 = "My Instagram account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("How do I secure my Facebook account?", h, user_id=uid)
        _assert_not_active_override(self, r2.reply)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.urgency, "low")
        self.assertIn("facebook", r2.reply.lower())
        self.assertIn("help.instagram.com" if False else "facebook.com/help", r2.reply.lower())
        self.assertNotIn("instagram", r2.reply.lower())

    async def test_03_facebook_hacked_then_gmail_protection(self) -> None:
        uid = "prev-iso-3"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("How can I protect my Gmail?", h, user_id=uid)
        low2 = r2.reply.lower()
        _assert_not_active_override(self, r2.reply)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.urgency, "low")
        self.assertIn("gmail", low2)
        self.assertIn("support.google.com/accounts", low2)
        self.assertNotIn("facebook", low2)

    async def test_04_facebook_hacked_then_android_phone_security(self) -> None:
        uid = "prev-iso-4"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("How do I secure my Android phone?", h, user_id=uid)
        low2 = r2.reply.lower()
        _assert_not_active_override(self, r2.reply)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.urgency, "low")
        self.assertIn("android", low2)
        self.assertIn("google play protect", low2)
        self.assertIn("find my device", low2)
        self.assertNotIn("facebook", low2)

    async def test_05_facebook_hacked_then_general_2fa_education(self) -> None:
        uid = "prev-iso-5"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("What is two-factor authentication?", h, user_id=uid)
        _assert_not_active_override(self, r2.reply)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.matched_category_id, "fundamentals:fund_mfa")
        self.assertNotIn("facebook", r2.reply.lower())

    async def test_06_facebook_hacked_then_explicit_facebook_followup(self) -> None:
        uid = "prev-iso-6"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("What should I do about Facebook?", h, user_id=uid)
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertIn("facebook.com/hacked", r2.reply.lower())

    async def test_07_facebook_hacked_then_instagram_explicitly_hacked(self) -> None:
        uid = "prev-iso-7"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("Now my Instagram account was hacked too.", h, user_id=uid)
        low2 = r2.reply.lower()
        sc2 = r2.scenario_context or {}
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertEqual(sorted(sc2.get("affected_platforms") or []), ["facebook", "instagram"])
        self.assertIn("facebook.com/hacked", low2)
        self.assertIn("instagram.com/hacked", low2)

    async def test_08_both_facebook_and_instagram_compromised(self) -> None:
        r = await _chat("Someone hacked both my Facebook and Instagram accounts.", user_id="prev-iso-8")
        low = r.reply.lower()
        sc = r.scenario_context or {}
        self.assertEqual(r.intent, "hacked_account")
        self.assertEqual(r.question_mode, "incident")
        self.assertEqual(sorted(sc.get("affected_platforms") or []), ["facebook", "instagram"])
        self.assertIn("facebook.com/hacked", low)
        self.assertIn("instagram.com/hacked", low)

    async def test_09_facebook_hacked_then_phishing_education(self) -> None:
        uid = "prev-iso-9"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("How do phishing attacks work?", h, user_id=uid)
        _assert_not_active_override(self, r2.reply)
        self.assertEqual(r2.intent, "phishing_email")
        self.assertEqual(r2.question_mode, "educational")

    async def test_10_instagram_prevention_creates_no_compromise_incident(self) -> None:
        h = [
            AssistantConversationTurn(role="user", content="My Facebook account was hacked."),
            AssistantConversationTurn(role="assistant", content="Start recovery at https://www.facebook.com/hacked/"),
            AssistantConversationTurn(role="user", content="How can I protect Instagram?"),
            AssistantConversationTurn(role="assistant", content="Enable 2FA in Instagram Accounts Center."),
        ]
        state = build_conversation_state(h)
        self.assertEqual(state.affected_platforms, ["facebook"])
        self.assertEqual(state.platform_incidents, {"facebook": ["account_takeover"]})
        self.assertNotIn("instagram", state.affected_platforms)
        self.assertNotIn("instagram", state.platform_incidents)

    async def test_11_preventive_questions_never_receive_recovery_responses(self) -> None:
        uid = "prev-iso-11"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        for q in (
            "How can I protect Instagram?",
            "How do I secure my phone?",
            "How can I prevent account hacking?",
        ):
            with self.subTest(query=q):
                r = await _chat(q, h, user_id=uid)
                _assert_not_active_override(self, r.reply)
                self.assertEqual(r.question_mode, "educational")
                self.assertEqual(r.urgency, "low")
                self.assertNotIn("high-urgency", r.reply.lower())

    async def test_12_active_incident_survives_multiple_unrelated_questions(self) -> None:
        uid = "prev-iso-12"
        h: list[AssistantConversationTurn] = []
        for q in (
            "My Facebook account was hacked.",
            "How can I protect Instagram?",
            "How do I secure my phone?",
            "What is two-factor authentication?",
        ):
            r = await _chat(q, h, user_id=uid)
            h.extend([
                AssistantConversationTurn(role="user", content=q),
                AssistantConversationTurn(role="assistant", content=r.reply),
            ])
        r_resume = await _chat("What should I do about Facebook?", h, user_id=uid)
        self.assertEqual(r_resume.intent, "hacked_account")
        self.assertEqual(r_resume.question_mode, "incident")
        self.assertEqual((r_resume.scenario_context or {}).get("affected_platforms"), ["facebook"])
        self.assertIn("facebook.com/hacked", r_resume.reply.lower())
        self.assertNotIn("instagram", r_resume.reply.lower())

    async def test_13_short_preventive_phrasings_standalone(self) -> None:
        for q in ("How do I secure my phone?", "How can I prevent account hacking?"):
            with self.subTest(query=q):
                r = await _chat(q, user_id="prev-iso-13")
                self.assertEqual(r.question_mode, "educational")
                self.assertEqual(r.urgency, "low")
                self.assertIn("preventive", r.reply.lower())

    async def test_14_legitimate_active_incident_followups_still_work(self) -> None:
        uid = "prev-iso-14"
        q1 = "My Facebook account was hacked."
        r1 = await _chat(q1, user_id=uid)
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        for followup in (
            "What should I do next?",
            "I already changed my password.",
            "I lost access to my recovery email.",
            "The hacker changed my phone number.",
        ):
            with self.subTest(followup=followup):
                rf = await _chat(followup, h, user_id=uid)
                self.assertEqual(rf.question_mode, "incident")
                self.assertEqual(rf.intent, "hacked_account")


if __name__ == "__main__":
    unittest.main()
