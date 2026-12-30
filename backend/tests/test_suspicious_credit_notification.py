"""Regression tests for suspicious credit notifications and payment fraud context.

Covers:
    1. Exact live query classification (standalone & after financial_loss).
    2. ₹200 / Rs 200 / Rs. 200 / 200rs / 200 rupees / INR 200 variations.
    3. Credit SMS without actual bank credit.
    4. Fake payment screenshot.
    5. Refund pressure after an unverified notification (Conversation 1).
    6. UPI collect request.
    7. Unauthorized debit transition (Conversation 3).
    8. Genuine pending transaction with UTR/RRN (not assumed fraud).
    9. Confirmed payment visible in bank statement (Conversation 4).
   10. Context isolation from unrelated active incidents (e.g., Instagram hacked).
   11. Multi-turn follow-up with no refund requested (Conversation 2).
   12. Severity classification (medium / high / critical-or-high / low).
   13. No false financial loss assumption on unverified credit notifications.
   14. No unsafe UPI PIN instructions (never enter PIN to receive money).
   15. No fabricated live transaction verification claim.
   16. Single follow-up question check (does not ask multiple questions).
   17. Exact Scenario A response structure (title, 8 steps, 1930, cybercrime.gov.in).
   18. All 9 natural-language prompt variations recognized cleanly.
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
from app.services.assistant_service import classify_question, handle_assistant_chat
from app.services.llm import get_conversation_memory_manager


async def _chat(
    message: str,
    history: list[AssistantConversationTurn] | None = None,
    user_id: str = "susp-credit-user",
):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id=user_id,
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )


def _assert_scenario_a_structure(tc: unittest.TestCase, resp, expected_amt: str | None = None) -> None:
    low = resp.reply.lower()
    tc.assertEqual(resp.intent, "suspicious_credit_notification")
    tc.assertEqual(resp.urgency, "medium")
    tc.assertEqual(resp.matched_category_name, "payment_fraud")
    tc.assertFalse((resp.scenario_context or {}).get("money_lost"))
    tc.assertNotIn("financial_loss", (resp.scenario_context or {}).get("incident_types") or [])
    tc.assertNotIn("active financial loss situation", low)
    tc.assertIn("suspicious payment notification", low)
    tc.assertIn("unverified", low)
    for num in ("1.", "2.", "3.", "4.", "5.", "6.", "7.", "8."):
        tc.assertIn(num, resp.reply)
    tc.assertIn("do not return or transfer", low)
    tc.assertIn("never enter your upi pin to receive money", low)
    tc.assertIn("1930", low)
    tc.assertIn("https://cybercrime.gov.in/", low)
    tc.assertIn("notification alone does not prove", low)
    # Single follow-up question only
    tc.assertEqual(resp.reply.count("?"), 1, f"Expected exactly 1 question in reply:\n{resp.reply}")
    if expected_amt:
        tc.assertIn(expected_amt, resp.reply)


class SuspiciousCreditNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        mgr = get_conversation_memory_manager()
        for i in range(1, 25):
            mgr.reset(user_id=f"susp-credit-{i}", session_id="default")

    async def test_01_exact_live_query_standalone_and_after_financial_loss(self) -> None:
        q = (
            "Someone called me and said he paid 200rs to my account and I got message "
            "notification as credited but in my account the money is not visible."
        )
        r_standalone = await _chat(q, user_id="susp-credit-1")
        _assert_scenario_a_structure(self, r_standalone, expected_amt="₹200")
        inc = (r_standalone.scenario_context or {}).get("incident_state") or {}
        self.assertEqual(inc.get("incident_type"), "suspicious_credit_notification")
        self.assertEqual(inc.get("payment_verification_status"), "unverified")

        # Must NOT get overridden by a prior financial_loss incident!
        h = [
            AssistantConversationTurn(role="user", content="Money was deducted from my bank account without my permission."),
            AssistantConversationTurn(role="assistant", content="Contact your bank immediately."),
        ]
        r_after_fin = await _chat(q, h, user_id="susp-credit-2")
        _assert_scenario_a_structure(self, r_after_fin, expected_amt="₹200")

    async def test_02_inr_amount_variations(self) -> None:
        variants = [
            "Someone claims they sent ₹200 to my account.",
            "Someone said they transferred Rs 200, but I didn't receive it.",
            "Someone said they sent Rs. 200, but I cannot see it.",
            "Someone claimed they paid 200 rupees, but my balance has not increased.",
            "Someone said they sent INR 200, but my bank app shows nothing.",
            "Someone called saying he paid 200rs, but money is not visible.",
        ]
        for q in variants:
            with self.subTest(query=q):
                r = await _chat(q, user_id="susp-credit-3")
                _assert_scenario_a_structure(self, r, expected_amt="₹200")

    async def test_03_credit_sms_without_actual_bank_credit(self) -> None:
        r = await _chat("I received a credit SMS, but my balance has not increased.", user_id="susp-credit-4")
        _assert_scenario_a_structure(self, r)

    async def test_04_fake_payment_screenshot(self) -> None:
        r = await _chat("Someone sent me a fake payment screenshot.", user_id="susp-credit-5")
        _assert_scenario_a_structure(self, r)

    async def test_05_conversation_1_refund_pressure_upgrade(self) -> None:
        uid = "susp-credit-6"
        q1 = "Someone said they sent ₹200, but I cannot see it."
        r1 = await _chat(q1, user_id=uid)
        _assert_scenario_a_structure(self, r1, expected_amt="₹200")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("He is asking me to send it back.", h, user_id=uid)
        low2 = r2.reply.lower()
        self.assertEqual(r2.intent, "suspicious_refund_request")
        self.assertEqual(r2.urgency, "high")
        self.assertEqual(r2.matched_category_name, "payment_fraud")
        self.assertIn("do **not** return or transfer ₹200", low2)
        self.assertIn("1930", low2)
        self.assertIn("https://cybercrime.gov.in/", low2)
        inc2 = (r2.scenario_context or {}).get("incident_state") or {}
        self.assertEqual(inc2.get("payment_verification_status"), "refund_requested")

    async def test_06_upi_collect_request(self) -> None:
        r = await _chat(
            "I received a UPI collect request to refund money I never received.",
            user_id="susp-credit-7",
        )
        self.assertEqual(r.intent, "suspicious_refund_request")
        self.assertEqual(r.urgency, "high")
        self.assertIn("never scan a qr code or enter your upi pin", r.reply.lower())

    async def test_07_conversation_3_unauthorized_debit_transition(self) -> None:
        uid = "susp-credit-8"
        q1 = "Someone said they sent ₹200, but I cannot see it."
        r1 = await _chat(q1, user_id=uid)
        _assert_scenario_a_structure(self, r1, expected_amt="₹200")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("Now ₹5,000 has been deducted without my permission.", h, user_id=uid)
        low2 = r2.reply.lower()
        self.assertEqual(r2.intent, "incident_money_lost")
        self.assertEqual(r2.question_mode, "incident")
        self.assertIn(r2.urgency, {"critical", "high"})
        self.assertIn("1930", low2)
        self.assertIn("https://cybercrime.gov.in/", low2)

    async def test_08_genuine_pending_payment_not_assumed_fraud(self) -> None:
        r = await _chat(
            "I have a genuine UTR transaction reference for ₹500, but my bank status is pending.",
            user_id="susp-credit-9",
        )
        low = r.reply.lower()
        self.assertNotEqual(r.intent, "suspicious_credit_notification")
        self.assertNotEqual(r.intent, "incident_money_lost")
        self.assertEqual(r.urgency, "low")
        self.assertIn("does **not** automatically mean the payment is fraudulent", low)
        self.assertIn("official banking", low)
        self.assertIn("utr", low)

    async def test_09_conversation_4_confirmed_visible_in_bank_statement(self) -> None:
        uid = "susp-credit-10"
        q1 = "Someone said they sent ₹200, but I cannot see it."
        r1 = await _chat(q1, user_id=uid)
        _assert_scenario_a_structure(self, r1, expected_amt="₹200")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("It is now visible in my bank statement.", h, user_id=uid)
        low2 = r2.reply.lower()
        self.assertEqual(r2.intent, "suspicious_credit_notification")
        self.assertEqual(r2.urgency, "low")
        self.assertIn("no longer treated as an unverified notification", low2)
        self.assertIn("cannot independently verify live bank settlement", low2)
        inc2 = (r2.scenario_context or {}).get("incident_state") or {}
        self.assertEqual(inc2.get("payment_verification_status"), "verified_received")

    async def test_10_context_isolation_from_unrelated_active_incident(self) -> None:
        uid = "susp-credit-11"
        q1 = "My Instagram account was hacked."
        r1 = await _chat(q1, user_id=uid)
        self.assertEqual(r1.intent, "hacked_account")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("Someone sent me a fake payment screenshot.", h, user_id=uid)
        _assert_scenario_a_structure(self, r2)
        self.assertNotIn("instagram.com/hacked", r2.reply.lower())

    async def test_11_conversation_2_no_refund_requested(self) -> None:
        uid = "susp-credit-12"
        q1 = "Someone said they sent ₹200, but I cannot see it."
        r1 = await _chat(q1, user_id=uid)
        _assert_scenario_a_structure(self, r1, expected_amt="₹200")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("He did not ask me to return anything.", h, user_id=uid)
        low2 = r2.reply.lower()
        self.assertEqual(r2.intent, "suspicious_credit_notification")
        self.assertEqual(r2.urgency, "medium")
        self.assertIn("did **not** ask you to return", low2)
        self.assertIn("24–48 hours", low2)
        self.assertNotIn("active refund pressure", low2)
        inc2 = (r2.scenario_context or {}).get("incident_state") or {}
        self.assertEqual(inc2.get("payment_verification_status"), "no_refund_requested")

    async def test_12_severity_levels_distinct(self) -> None:
        r_unv = await _chat("I got a payment received notification, but no transaction appears.", user_id="susp-credit-13")
        r_ref = await _chat("The sender is asking me to refund money that I never received.", user_id="susp-credit-14")
        r_deb = await _chat("₹5,000 was deducted from my bank account without my permission.", user_id="susp-credit-15")
        r_pen = await _chat("My UTR transaction reference is still pending in my bank app.", user_id="susp-credit-16")
        self.assertEqual(r_unv.urgency, "medium")
        self.assertEqual(r_ref.urgency, "high")
        self.assertIn(r_deb.urgency, {"high", "critical"})
        self.assertEqual(r_pen.urgency, "low")

    async def test_13_no_false_financial_loss_assumption(self) -> None:
        r = await _chat("UPI payment notification received, but money is not visible.", user_id="susp-credit-17")
        sc = r.scenario_context or {}
        self.assertEqual(r.intent, "suspicious_credit_notification")
        self.assertFalse(sc.get("money_lost"))
        self.assertNotIn("financial_loss", sc.get("incident_types") or [])
        self.assertNotIn("unauthorized_debit", sc.get("incident_types") or [])

    async def test_14_no_unsafe_upi_pin_instructions(self) -> None:
        for q in (
            "I received a credit SMS, but my balance has not increased.",
            "The sender is asking me to refund money that I never received.",
        ):
            with self.subTest(query=q):
                r = await _chat(q, user_id="susp-credit-18")
                low = r.reply.lower()
                self.assertIn("never", low)
                self.assertIn("upi pin", low)
                sanitized = (
                    low.replace("never enter your upi pin to receive", "")
                    .replace("never scan a qr code or enter your upi pin to receive", "")
                )
                self.assertNotIn("enter your upi pin to receive", sanitized)

    async def test_15_no_fabricated_transaction_verification(self) -> None:
        r1 = await _chat("Someone says money was credited, but my bank app shows nothing.", user_id="susp-credit-19")
        self.assertNotIn("i verified your bank", r1.reply.lower())
        self.assertNotIn("your transaction succeeded", r1.reply.lower())
        self.assertNotIn("confirmed in your bank", r1.reply.lower())

    async def test_16_all_nine_natural_language_variations(self) -> None:
        expected_a = [
            "Someone said they transferred money, but I didn't receive it.",
            "I received a credit SMS, but my balance has not increased.",
            "Someone claims they sent ₹200 to my account.",
            "I got a payment received notification, but no transaction appears.",
            "A stranger called saying they paid me.",
            "Someone sent me a fake payment screenshot.",
            "UPI payment notification received, but money is not visible.",
            "Someone says money was credited, but my bank app shows nothing.",
        ]
        for q in expected_a:
            with self.subTest(query=q):
                intent, _ = classify_question(q)
                self.assertEqual(intent, "suspicious_credit_notification")
                r = await _chat(q, user_id="susp-credit-20")
                _assert_scenario_a_structure(self, r)

        refund_q = "The sender is asking me to refund money that I never received."
        self.assertEqual(classify_question(refund_q)[0], "suspicious_refund_request")
        rr = await _chat(refund_q, user_id="susp-credit-21")
        self.assertEqual(rr.intent, "suspicious_refund_request")
        self.assertEqual(rr.urgency, "high")

    async def test_17_exact_live_failure_a_no_credit_appears(self) -> None:
        q = "Someone claims to have sent ₹200, but no credit appears."
        self.assertEqual(classify_question(q)[0], "suspicious_credit_notification")
        r = await _chat(q, user_id="susp-credit-22")
        _assert_scenario_a_structure(self, r, expected_amt="₹200")
        inc = (r.scenario_context or {}).get("incident_state") or {}
        self.assertEqual(inc.get("incident_type"), "suspicious_credit_notification")
        self.assertEqual(inc.get("payment_verification_status"), "unverified")

    async def test_18_exact_live_failure_b_and_all_verified_followups(self) -> None:
        q1 = "Someone claims to have sent ₹200, but no credit appears."
        r1 = await _chat(q1, user_id="susp-credit-23")
        _assert_scenario_a_structure(self, r1, expected_amt="₹200")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        followups = [
            "The ₹200 eventually appears in your actual bank statement.",
            "The money is visible now.",
            "It has appeared in my bank statement.",
            "I received the ₹200.",
            "The payment is credited now.",
            "I checked my bank account and the amount is there.",
        ]
        for fq in followups:
            with self.subTest(followup=fq):
                r2 = await _chat(fq, h, user_id="susp-credit-23")
                low2 = r2.reply.lower()
                self.assertEqual(r2.intent, "suspicious_credit_notification")
                self.assertEqual(r2.urgency, "low")
                self.assertFalse((r2.scenario_context or {}).get("money_lost"))
                self.assertNotIn("kyc", low2)
                self.assertNotIn("document fraud", low2)
                self.assertNotIn("fake payment-screenshot fraud", low2)
                self.assertNotIn("suspicious payment notification\n\n**urgency:** medium", low2)
                self.assertIn("appears to have been received", low2)
                self.assertIn("₹200", r2.reply)
                inc2 = (r2.scenario_context or {}).get("incident_state") or {}
                self.assertEqual(inc2.get("payment_verification_status"), "verified_received")

    async def test_19_bare_it_appeared_without_payment_context_not_inferred(self) -> None:
        q1 = "My Instagram account was hacked."
        r1 = await _chat(q1, user_id="susp-credit-24")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        r2 = await _chat("it appeared", h, user_id="susp-credit-24")
        inc2 = (r2.scenario_context or {}).get("incident_state") or {}
        self.assertNotEqual(inc2.get("payment_verification_status"), "verified_received")
        self.assertNotIn("appears to have been received", r2.reply.lower())

    async def test_20_india_specific_terminology_and_unrelated_prior_context(self) -> None:
        q1 = "What is SQL injection?"
        r1 = await _chat(q1, user_id="susp-credit-20")
        h = [
            AssistantConversationTurn(role="user", content=q1),
            AssistantConversationTurn(role="assistant", content=r1.reply),
        ]
        ra = await _chat("Someone claims to have sent ₹200, but no credit appears.", h, user_id="susp-credit-20")
        _assert_scenario_a_structure(self, ra, expected_amt="₹200")
        for forbidden in ("$200", "usd", "wire transfer", "zelle", "venmo", "cash app"):
            self.assertNotIn(forbidden, ra.reply.lower())
        rb = await _chat("Caller asks the user to return the ₹200.", h + [
            AssistantConversationTurn(role="user", content="Someone claims to have sent ₹200, but no credit appears."),
            AssistantConversationTurn(role="assistant", content=ra.reply),
        ], user_id="susp-credit-20")
        self.assertEqual(rb.intent, "suspicious_refund_request")
        self.assertEqual(rb.urgency, "high")
        self.assertIn("₹200", rb.reply)
        self.assertIn("upi", rb.reply.lower())


if __name__ == "__main__":
    unittest.main()
