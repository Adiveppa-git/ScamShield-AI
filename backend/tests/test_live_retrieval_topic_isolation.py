"""Regression tests for live cybersecurity retrieval accuracy & topic isolation.

Verifies:
    A. Direct answer on phone-number-only hacking risk (no generic intro).
    B. Payment-app opening PIN prompt (app-lock vs screen-lock vs UPI PIN, no UPI clone assumption).
    C. Instagram compromise with changed email (high-urgency recovery).
    D. SQL injection vs. XSS comparison (database vs browser scripts, reflected/stored/DOM XSS, defense).
    E. Clicked suspicious link without entering info (proportionate risk guidance).
    Multi-turn: Instagram hacked -> How do I recover it? -> What is SQL injection? ->
                Explain XSS. -> What should I do about my Instagram account?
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
from app.services.knowledge_retrieval import get_retriever, is_retrieval_domain_coherent


async def _chat(message: str, history: list[AssistantConversationTurn] | None = None):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id="live-iso-user",
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )


class LiveRetrievalAndTopicIsolationTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_phone_number_only_hack(self) -> None:
        r = await _chat("Can someone hack my phone just by knowing my phone number?")
        low = r.reply.lower()
        self.assertNotIn("i can answer cybersecurity, online fraud, privacy", low)
        self.assertIn("does not give someone access to your phone", low)
        self.assertIn("sim swap", low)
        self.assertIn("phishing", low)
        self.assertIn("account-recovery", low)
        self.assertIn("social engineering", low)
        self.assertIn("carrier", low)
        self.assertEqual(r.urgency, "low")

    async def test_b_payment_app_pin_when_opening(self) -> None:
        r = await _chat("My payment app asks for a PIN when opening. Is it safe?")
        low = r.reply.lower()
        self.assertNotEqual(r.matched_category_id, "cat11_upi_payment_app_fraud")
        self.assertIn("app-lock pin", low)
        self.assertIn("screen-lock pin", low)
        self.assertIn("upi pin", low)
        self.assertIn("app authentication", low)
        self.assertIn("payment authorization", low)
        self.assertIn("which pin is being requested", low)
        self.assertIn("do **not** need to reset your upi pin", low)
        self.assertIn("not assume compromise", low)
        self.assertEqual(r.urgency, "medium")

    async def test_c_instagram_accessed_email_changed(self) -> None:
        r = await _chat("Someone accessed my Instagram and changed my email. What should I do?")
        low = r.reply.lower()
        self.assertEqual(r.intent, "hacked_account")
        self.assertEqual(r.urgency, "high")
        self.assertIn("instagram", low)
        self.assertIn("email", low)
        self.assertIn("recovery", low)

    async def test_d_sqli_vs_xss_comparison(self) -> None:
        r = await _chat("What is the difference between SQL injection and XSS?")
        low = r.reply.lower()
        self.assertNotIn("instagram", low)
        self.assertNotEqual(r.intent, "hacked_account")
        self.assertIn("database", low)
        self.assertIn("browser", low)
        self.assertIn("reflected xss", low)
        self.assertIn("stored xss", low)
        self.assertIn("dom-based xss", low)
        self.assertIn("parameterized queries", low)
        self.assertIn("output encoding", low)
        self.assertIn("content security policy", low)
        self.assertIn("owasp.org", low)

    async def test_e_clicked_suspicious_link_nothing_entered(self) -> None:
        r = await _chat("I clicked a suspicious link, but didn't enter anything. Am I hacked?")
        low = r.reply.lower()
        self.assertIn("lower risk", low)
        self.assertIn("close", low)
        self.assertNotEqual(r.urgency, "critical")

    def test_instagram_retrieval_rejects_whatsapp_category(self) -> None:
        q = "Someone hacked my Instagram."
        for m in get_retriever().retrieve(q, top_k=3):
            if m.category_id == "cat05_whatsapp_telegram_scams":
                self.assertFalse(is_retrieval_domain_coherent(m, q))

    async def test_five_turn_topic_isolation_and_resume(self) -> None:
        hist: list[AssistantConversationTurn] = []

        # Turn 1: Instagram hacked (must NOT become WhatsApp takeover)
        t1_q = "Someone hacked my Instagram."
        t1 = await _chat(t1_q, hist)
        self.assertNotEqual(t1.matched_category_id, "cat05_whatsapp_telegram_scams")
        self.assertIn("instagram", t1.reply.lower())
        hist.extend([
            AssistantConversationTurn(role="user", content=t1_q),
            AssistantConversationTurn(role="assistant", content=t1.reply),
        ])

        # Turn 2: Follow-up on Instagram
        t2_q = "How do I recover it?"
        t2 = await _chat(t2_q, hist)
        self.assertEqual(t2.intent, "hacked_account")
        self.assertIn("instagram", t2.reply.lower())
        hist.extend([
            AssistantConversationTurn(role="user", content=t2_q),
            AssistantConversationTurn(role="assistant", content=t2.reply),
        ])

        # Turn 3: Standalone SQL injection (MUST isolate from Instagram)
        t3_q = "What is SQL injection?"
        t3 = await _chat(t3_q, hist)
        self.assertNotEqual(t3.intent, "hacked_account")
        self.assertNotIn("instagram", t3.reply.lower())
        self.assertIn("sql", t3.reply.lower())
        self.assertIn("database", t3.reply.lower())
        hist.extend([
            AssistantConversationTurn(role="user", content=t3_q),
            AssistantConversationTurn(role="assistant", content=t3.reply),
        ])

        # Turn 4: Standalone XSS (MUST isolate from Instagram)
        t4_q = "Explain XSS."
        t4 = await _chat(t4_q, hist)
        self.assertNotEqual(t4.intent, "hacked_account")
        self.assertNotIn("instagram", t4.reply.lower())
        self.assertIn("cross-site scripting", t4.reply.lower())
        hist.extend([
            AssistantConversationTurn(role="user", content=t4_q),
            AssistantConversationTurn(role="assistant", content=t4.reply),
        ])

        # Turn 5: Explicit return to Instagram incident
        t5_q = "What should I do about my Instagram account?"
        t5 = await _chat(t5_q, hist)
        self.assertEqual(t5.intent, "hacked_account")
        self.assertIn("instagram", t5.reply.lower())
        self.assertEqual(t5.urgency, "high")


if __name__ == "__main__":
    unittest.main()
