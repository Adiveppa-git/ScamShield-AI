"""Regression tests for 2FA/MFA education and platform-specific incident memory.

Covers:
    1. Two-factor authentication definition ("What is two-factor authentication?").
    2. 2FA shorthand ("What is 2FA?").
    3. MFA definition ("Explain MFA.") — not MFA fatigue attack.
    4. Two-step verification explanation ("How does two-step verification work?").
    5. Why 2FA matters ("Why do I need two-factor authentication?").
    6. Authentication vs Authorization preserved distinctly.
    7. OTP vs 2FA distinction ("Is OTP the same as 2FA?").
    8. Exact 3-turn: Facebook recovery -> Instagram preventive protection ->
       Facebook incident resumption (ONLY Facebook, NO combined FB+IG guide).
    9. Per-platform incident memory (`platform_incidents` keeps Instagram clean).
   10. Explicitly confirmed multi-platform compromise combines both platforms.
   11. Multi-platform compromise followed by single-platform query scopes properly.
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
    user_id: str = "tfa-mem-test-user",
):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id=user_id,
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )


def _assert_full_2fa_guide(tc: unittest.TestCase, reply: str) -> None:
    low = reply.lower()
    # Must NOT return AuthN vs AuthZ only, generic intro, or MFA fatigue attack
    tc.assertNotIn("i can answer cybersecurity, online fraud, privacy", low)
    tc.assertNotIn("flooding a user's phone with mfa push requests", low)
    tc.assertLess(len(reply), 4000)
    for required in (
        "something you know",
        "something you have",
        "something you are",
        "authenticator app",
        "security key",
        "fingerprint",
        "facial recognition",
        "2fa vs. mfa",
        "instagram",
        "passkey",
        "sms",
        "sim swap",
        "authentication vs. authorization",
        "otp vs. 2fa",
    ):
        tc.assertIn(required, low)


class TwoFactorAuthAndPlatformMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        mgr = get_conversation_memory_manager()
        for uid in ("tfa-mem-test-user", "tfa-3turn", "tfa-multi", "tfa-multi-scope"):
            mgr.reset(user_id=uid, session_id="default")

    async def test_01_what_is_two_factor_authentication(self) -> None:
        r = await _chat("What is two-factor authentication?")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.urgency, "low")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        _assert_full_2fa_guide(self, r.reply)

    async def test_02_what_is_2fa(self) -> None:
        r = await _chat("What is 2FA?")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        _assert_full_2fa_guide(self, r.reply)

    async def test_03_explain_mfa(self) -> None:
        r = await _chat("Explain MFA.")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        self.assertIn("two or more independent verification factors", r.reply.lower())
        _assert_full_2fa_guide(self, r.reply)

    async def test_04_how_does_two_step_verification_work(self) -> None:
        r = await _chat("How does two-step verification work?")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        _assert_full_2fa_guide(self, r.reply)

    async def test_05_why_do_i_need_two_factor_authentication(self) -> None:
        r = await _chat("Why do I need two-factor authentication?")
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        _assert_full_2fa_guide(self, r.reply)

    async def test_06_authentication_vs_authorization_preserved(self) -> None:
        r = await _chat("What is the difference between authentication and authorization?")
        low = r.reply.lower()
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_auth_vs_authz")
        self.assertIn("who you are", low)
        self.assertIn("what you are allowed", low)

    async def test_07_otp_vs_2fa_distinction(self) -> None:
        r = await _chat("Is OTP the same as 2FA?")
        low = r.reply.lower()
        self.assertEqual(r.question_mode, "educational")
        self.assertEqual(r.matched_category_id, "fundamentals:fund_mfa")
        self.assertIn("not automatically the same as 2fa", low)
        self.assertIn("single-use code", low)
        self.assertIn("otp-only login is single-factor", low)
        _assert_full_2fa_guide(self, r.reply)

    async def test_08_exact_three_turn_fb_ig_protect_fb_resume(self) -> None:
        uid = "tfa-3turn"
        history: list[AssistantConversationTurn] = []

        # Turn 1: Facebook compromised
        q1 = "My Facebook account was hacked. How do I recover it?"
        r1 = await _chat(q1, history, user_id=uid)
        self.assertEqual(r1.intent, "hacked_account")
        self.assertEqual(r1.question_mode, "incident")
        self.assertIn("facebook.com/hacked", r1.reply.lower())
        self.assertNotIn("instagram", r1.reply.lower())
        history.append(AssistantConversationTurn(role="user", content=q1))
        history.append(AssistantConversationTurn(role="assistant", content=r1.reply))

        # Turn 2: Instagram preventive protection (NOT compromised)
        q2 = "How can I protect my Instagram account?"
        r2 = await _chat(q2, history, user_id=uid)
        self.assertEqual(r2.question_mode, "educational")
        self.assertEqual(r2.urgency, "low")
        self.assertIn("instagram", r2.reply.lower())
        self.assertIn("help.instagram.com", r2.reply.lower())
        self.assertNotIn("facebook", r2.reply.lower())
        self.assertNotIn("instagram.com/hacked", r2.reply.lower())
        history.append(AssistantConversationTurn(role="user", content=q2))
        history.append(AssistantConversationTurn(role="assistant", content=r2.reply))

        # Turn 3: Resume Facebook incident — ONLY Facebook, NO combined guide!
        q3 = "What should I do about my Facebook account?"
        r3 = await _chat(q3, history, user_id=uid)
        low3 = r3.reply.lower()
        sc3 = r3.scenario_context or {}
        self.assertEqual(r3.intent, "hacked_account")
        self.assertEqual(r3.question_mode, "incident")
        self.assertEqual(sc3.get("affected_platforms"), ["facebook"])
        self.assertFalse(sc3.get("is_multi_incident"))
        self.assertIn("facebook.com/hacked", low3)
        self.assertNotIn("combined incident guidance", low3)
        self.assertNotIn("instagram", low3)
        self.assertNotIn("instagram.com/hacked", low3)

    async def test_09_per_platform_incident_memory_keeps_instagram_clean(self) -> None:
        history = [
            AssistantConversationTurn(role="user", content="My Facebook account was hacked. How do I recover it?"),
            AssistantConversationTurn(role="assistant", content="Start compromised-account recovery at https://www.facebook.com/hacked/"),
            AssistantConversationTurn(role="user", content="How can I protect my Instagram account?"),
            AssistantConversationTurn(role="assistant", content="Use a unique password and enable 2FA in Instagram Accounts Center."),
        ]
        state = build_conversation_state(history)
        self.assertEqual(state.affected_platforms, ["facebook"])
        self.assertEqual(state.platform_incidents, {"facebook": ["account_takeover"]})
        self.assertNotIn("instagram", state.affected_platforms)
        self.assertNotIn("instagram", state.platform_incidents)
        self.assertEqual(state.incident_state.social_platform, "facebook")

    async def test_10_explicitly_confirmed_multi_platform_compromise(self) -> None:
        r = await _chat(
            "Both my Facebook and Instagram accounts were hacked.",
            user_id="tfa-multi",
        )
        low = r.reply.lower()
        sc = r.scenario_context or {}
        self.assertEqual(r.intent, "hacked_account")
        self.assertEqual(r.question_mode, "incident")
        self.assertEqual(sorted(sc.get("affected_platforms") or []), ["facebook", "instagram"])
        self.assertIn("facebook.com/hacked", low)
        self.assertIn("instagram.com/hacked", low)

    async def test_11_multi_platform_compromise_then_single_platform_followup(self) -> None:
        uid = "tfa-multi-scope"
        history: list[AssistantConversationTurn] = []

        q1 = "Both my Facebook and Instagram accounts were hacked."
        r1 = await _chat(q1, history, user_id=uid)
        self.assertIn("facebook.com/hacked", r1.reply.lower())
        self.assertIn("instagram.com/hacked", r1.reply.lower())
        history.append(AssistantConversationTurn(role="user", content=q1))
        history.append(AssistantConversationTurn(role="assistant", content=r1.reply))

        q2 = "What should I do about my Facebook account?"
        r2 = await _chat(q2, history, user_id=uid)
        low2 = r2.reply.lower()
        sc2 = r2.scenario_context or {}
        self.assertEqual(r2.intent, "hacked_account")
        self.assertEqual(r2.question_mode, "incident")
        self.assertEqual(sc2.get("affected_platforms"), ["facebook"])
        self.assertIn("facebook.com/hacked", low2)
        self.assertNotIn("instagram.com/hacked", low2)


if __name__ == "__main__":
    unittest.main()
