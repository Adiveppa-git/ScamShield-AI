"""Comprehensive 35+ scenario evaluation suite for all six Quick Help buttons.

Covers:
    - Exact frontend button-to-message contract verification (ScamShieldAssistant.jsx).
    - Minimum 5 scenarios per button x 6 buttons = 30 scenarios.
    - 5 combined multi-turn incident workflows.
    - Natural follow-ups ('What should I do now?', 'I already clicked it.',
      'I shared my OTP.', 'Money was deducted.', 'How can I recover my account?',
      'Is my phone safe?', 'What if I already paid?', 'Can I get my money back?').
    - Topic isolation, secret-data protection, and non-guarantee invariants.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.schemas.assistant import AssistantChatRequest, AssistantConversationTurn
from app.services.assistant_service import handle_assistant_chat

# Exact messages wired in frontend/src/components/assistant/ScamShieldAssistant.jsx
BTN_SUSPICIOUS_LINK = "I clicked a suspicious link. What should I do to protect my phone and accounts?"
BTN_MONEY_DEDUCTED = "Money was deducted from my bank account without my permission. How can I stop further transactions and report it?"
BTN_PHOTOS_LEAKED = "My private photos have been shared online without permission. How can I protect myself and get them removed?"
BTN_OTP_SHARED = "I accidentally shared my OTP or banking details. What should I do immediately?"
BTN_ACCOUNT_HACKED = "Someone accessed my Instagram, WhatsApp or Facebook account. How can I recover it?"
BTN_FAKE_JOB = "I paid money for a fake job or internship. How can I recover and report it?"


async def _chat(message: str, history: list[AssistantConversationTurn] | None = None):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id="qh-eval-user",
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )


class QuickHelpFrontendContractTests(unittest.TestCase):
    def test_all_six_exact_button_messages_present_in_frontend(self) -> None:
        jsx = (
            REPO_ROOT / "frontend" / "src" / "components" / "assistant" / "ScamShieldAssistant.jsx"
        ).read_text(encoding="utf-8")
        for msg in (
            BTN_SUSPICIOUS_LINK,
            BTN_MONEY_DEDUCTED,
            BTN_PHOTOS_LEAKED,
            BTN_OTP_SHARED,
            BTN_ACCOUNT_HACKED,
            BTN_FAKE_JOB,
        ):
            self.assertIn(msg, jsx, f"Missing exact button prompt in ScamShieldAssistant.jsx: {msg}")
        self.assertIn("onClick={() => submitMessage(message)}", jsx)
        self.assertIn("assistantService.streamMessage", jsx)


class QuickHelpSixButtonEvaluationTests(unittest.IsolatedAsyncioTestCase):
    # --- Button 1: Clicked a suspicious link (5 scenarios) ---
    async def test_b1_01_button_initial(self) -> None:
        r = await _chat(BTN_SUSPICIOUS_LINK)
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_link_only")
        self.assertIn("lower risk", low)
        self.assertIn("password", low)
        self.assertIn("otp", low)
        self.assertIn("download", low)

    async def test_b1_02_only_opened_is_phone_safe(self) -> None:
        h = [
            AssistantConversationTurn(role="user", content=BTN_SUSPICIOUS_LINK),
            AssistantConversationTurn(role="assistant", content=(await _chat(BTN_SUSPICIOUS_LINK)).reply),
        ]
        r = await _chat("I only opened the link and didn't enter anything. Is my phone safe?", h)
        low = r.reply.lower()
        self.assertIn("generally **low**", low)
        self.assertNotIn("clickfix", low)

    async def test_b1_03_downloaded_file(self) -> None:
        r = await _chat("I clicked a suspicious link and downloaded a file from it.")
        self.assertIn("download", r.reply.lower())

    async def test_b1_04_installed_apk(self) -> None:
        r = await _chat("I installed an unknown APK after clicking a suspicious link.")
        low = r.reply.lower()
        self.assertTrue("apk" in low or "uninstall" in low or "disconnect" in low)

    async def test_b1_05_already_clicked_it_followup(self) -> None:
        h = [
            AssistantConversationTurn(role="user", content="I received a suspicious message saying I won a lottery. It contains a payment link."),
            AssistantConversationTurn(role="assistant", content="Do not click the suspicious payment link."),
        ]
        r = await _chat("I already clicked it.", h)
        self.assertNotEqual(r.intent, "hacked_account")
        self.assertTrue("close" in r.reply.lower() or "password" in r.reply.lower())

    # --- Button 2: Money deducted from my bank (5 scenarios) ---
    async def test_b2_01_button_initial(self) -> None:
        r = await _chat(BTN_MONEY_DEDUCTED)
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_money_lost")
        self.assertEqual(r.urgency, "critical")
        self.assertIn("contact your bank", low)
        self.assertIn("1930", low)
        self.assertIn("cybercrime.gov.in", low)
        self.assertIn("never share", low)

    async def test_b2_02_upi_money_back_followup(self) -> None:
        first = await _chat(BTN_MONEY_DEDUCTED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_MONEY_DEDUCTED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("UPI, I did not authorize it. Can I get my money back?", h)
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_money_lost")
        self.assertIn("not guaranteed", low)
        self.assertIn("npci.org.in", low)
        self.assertIn("1930", low)
        self.assertIn("recovery scam", low)

    async def test_b2_03_card_unauthorized_debit(self) -> None:
        r = await _chat("Money was deducted from my credit card without my permission.")
        low = r.reply.lower()
        self.assertEqual(r.urgency, "critical")
        self.assertIn("card", low)

    async def test_b2_04_multiple_transactions(self) -> None:
        r = await _chat("Multiple unauthorized transactions were deducted from my bank account!")
        self.assertEqual(r.urgency, "critical")
        self.assertIn("bank", r.reply.lower())

    async def test_b2_05_redacts_secrets_in_debit_report(self) -> None:
        r = await _chat("Money was deducted! My OTP was 482910 and PIN 1234.")
        self.assertTrue(r.sensitive_data_redacted)
        self.assertNotIn("482910", r.reply)

    # --- Button 3: Personal photos leaked (5 scenarios) ---
    async def test_b3_01_button_initial(self) -> None:
        r = await _chat(BTN_PHOTOS_LEAKED)
        low = r.reply.lower()
        self.assertEqual(r.intent, "leaked_photos_privacy")
        self.assertIn("evidence", low)
        self.assertIn("stopncii", low)
        self.assertIn("take it down", low)
        self.assertIn("do not send, attach", low)

    async def test_b3_02_minor_followup(self) -> None:
        first = await _chat(BTN_PHOTOS_LEAKED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_PHOTOS_LEAKED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("It involves someone under 18.", h)
        low = r.reply.lower()
        self.assertEqual(r.intent, "leaked_photos_privacy")
        self.assertEqual(r.urgency, "critical")
        self.assertIn("takeitdown.ncmec.org", low)
        self.assertNotIn("stopncii.org", low)

    async def test_b3_03_blackmail_threat(self) -> None:
        r = await _chat("Someone is threatening to leak my private photos and blackmailing me for money.")
        low = r.reply.lower()
        self.assertEqual(r.intent, "leaked_photos_privacy")
        self.assertIn("do not pay", low)

    async def test_b3_04_deepfake_intimate_images(self) -> None:
        r = await _chat("Someone made deepfake intimate images of me and shared them online.")
        self.assertEqual(r.intent, "leaked_photos_privacy")
        self.assertIn("evidence", r.reply.lower())

    async def test_b3_05_direct_under_18_no_stopncii(self) -> None:
        r = await _chat("Private photos of a minor under 18 were shared online.")
        low = r.reply.lower()
        self.assertEqual(r.urgency, "critical")
        self.assertIn("takeitdown.ncmec.org", low)
        self.assertNotIn("stopncii.org", low)

    # --- Button 4: Shared OTP or bank details (5 scenarios) ---
    async def test_b4_01_button_initial(self) -> None:
        r = await _chat(BTN_OTP_SHARED)
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_otp_bank")
        self.assertIn("otp", low)
        self.assertIn("bank", low)
        self.assertIn("never share", low)

    async def test_b4_02_netbanking_password_unsure_debit(self) -> None:
        first = await _chat(BTN_OTP_SHARED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_OTP_SHARED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("I actually shared my net banking password and I am unsure if money was debited.", h)
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_otp_bank")
        self.assertIn("password", low)
        self.assertIn("unsure", low)

    async def test_b4_03_card_cvv_shared(self) -> None:
        r = await _chat("I accidentally shared my credit card number and CVV with a fake caller.")
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_otp_bank")
        self.assertIn("card", low)

    async def test_b4_04_upi_pin_shared(self) -> None:
        r = await _chat("I shared my UPI PIN by mistake.")
        low = r.reply.lower()
        self.assertEqual(r.intent, "incident_otp_bank")
        self.assertIn("upi pin", low)

    async def test_b4_05_remote_access_app_installed(self) -> None:
        r = await _chat("A caller told me to install AnyDesk and share my screen for bank verification.")
        low = r.reply.lower()
        self.assertTrue("remote" in low or "uninstall" in low or "disconnect" in low)

    # --- Button 5: Social media account hacked (5 scenarios) ---
    async def test_b5_01_button_initial_asks_platform(self) -> None:
        r = await _chat(BTN_ACCOUNT_HACKED)
        low = r.reply.lower()
        self.assertEqual(r.intent, "hacked_account")
        self.assertIn("which account was compromised", low)
        self.assertNotIn("instagram.com/hacked", low)
        self.assertNotIn("facebook.com/hacked", low)

    async def test_b5_02_followup_instagram(self) -> None:
        first = await _chat(BTN_ACCOUNT_HACKED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_ACCOUNT_HACKED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("Instagram", h)
        low = r.reply.lower()
        self.assertIn("instagram.com/hacked", low)
        self.assertNotIn("facebook.com/hacked", low)
        self.assertNotIn("faq.whatsapp.com", low)

    async def test_b5_03_followup_whatsapp(self) -> None:
        first = await _chat(BTN_ACCOUNT_HACKED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_ACCOUNT_HACKED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("WhatsApp", h)
        low = r.reply.lower()
        self.assertIn("faq.whatsapp.com", low)
        self.assertIn("linked devices", low)

    async def test_b5_04_followup_facebook(self) -> None:
        first = await _chat(BTN_ACCOUNT_HACKED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_ACCOUNT_HACKED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("Facebook", h)
        low = r.reply.lower()
        self.assertIn("facebook.com/hacked", low)
        self.assertNotIn("instagram.com/hacked", low)

    async def test_b5_05_followup_telegram(self) -> None:
        first = await _chat(BTN_ACCOUNT_HACKED)
        h = [
            AssistantConversationTurn(role="user", content=BTN_ACCOUNT_HACKED),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("Telegram", h)
        low = r.reply.lower()
        self.assertIn("telegram.org/faq", low)
        self.assertIn("two-step verification", low)
        self.assertNotIn("faq.whatsapp.com", low)

    # --- Button 6: Fake job offer scam (5 scenarios) ---
    async def test_b6_01_button_initial(self) -> None:
        r = await _chat(BTN_FAKE_JOB)
        low = r.reply.lower()
        self.assertEqual(r.intent, "job_recruitment_scam")
        self.assertIn("verify the company", low)
        self.assertIn("1930", low)
        self.assertIn("cybercrime.gov.in", low)
        self.assertIn("did you only receive", low)

    async def test_b6_02_registration_fee_request(self) -> None:
        r = await _chat("A recruiter is asking for a registration fee for a work from home job offer.")
        low = r.reply.lower()
        self.assertTrue("job" in low or "fee" in low or "recruiter" in low)

    async def test_b6_03_fake_internship_documents(self) -> None:
        r = await _chat("I paid a training fee for a fake internship and sent my ID documents.")
        low = r.reply.lower()
        self.assertIn("1930", low)
        self.assertIn("cybercrime.gov.in", low)

    async def test_b6_04_security_deposit_scam(self) -> None:
        r = await _chat("A fake recruitment agency asked me to pay a security deposit before joining.")
        low = r.reply.lower()
        self.assertTrue("fee" in low or "deposit" in low or "bank" in low)

    async def test_b6_05_what_if_already_paid_followup(self) -> None:
        first = await _chat("I got a suspicious job offer asking for a training fee.")
        h = [
            AssistantConversationTurn(role="user", content="I got a suspicious job offer asking for a training fee."),
            AssistantConversationTurn(role="assistant", content=first.reply),
        ]
        r = await _chat("What if I already paid?", h)
        self.assertTrue("bank" in r.reply.lower() or "1930" in r.reply.lower())

    # --- 5 Combined Multi-Turn Incident Workflows ---
    async def test_combined_01_link_to_bank_details_to_next(self) -> None:
        h: list[AssistantConversationTurn] = []
        r1 = await _chat(BTN_SUSPICIOUS_LINK, h)
        h += [AssistantConversationTurn(role="user", content=BTN_SUSPICIOUS_LINK), AssistantConversationTurn(role="assistant", content=r1.reply)]
        r2 = await _chat("Yes, I entered my bank details.", h)
        self.assertEqual(r2.intent, "incident_otp_bank")
        h += [AssistantConversationTurn(role="user", content="Yes, I entered my bank details."), AssistantConversationTurn(role="assistant", content=r2.reply)]
        r3 = await _chat("What should I do now?", h)
        self.assertEqual(r3.intent, "incident_otp_bank")
        self.assertNotIn("simply **receiving** a suspicious link", r3.reply.lower())

    async def test_combined_02_link_to_financial_loss_to_refund(self) -> None:
        h: list[AssistantConversationTurn] = []
        r1 = await _chat(BTN_SUSPICIOUS_LINK, h)
        h += [AssistantConversationTurn(role="user", content=BTN_SUSPICIOUS_LINK), AssistantConversationTurn(role="assistant", content=r1.reply)]
        r2 = await _chat("Money was deducted.", h)
        self.assertEqual(r2.intent, "incident_money_lost")
        self.assertEqual(r2.urgency, "critical")
        h += [AssistantConversationTurn(role="user", content="Money was deducted."), AssistantConversationTurn(role="assistant", content=r2.reply)]
        r3 = await _chat("Can I get my money back?", h)
        self.assertIn("not guaranteed", r3.reply.lower())
        self.assertIn("1930", r3.reply.lower())

    async def test_combined_03_fake_job_to_otp_shared(self) -> None:
        h: list[AssistantConversationTurn] = []
        r1 = await _chat(BTN_FAKE_JOB, h)
        h += [AssistantConversationTurn(role="user", content=BTN_FAKE_JOB), AssistantConversationTurn(role="assistant", content=r1.reply)]
        r2 = await _chat("I shared my OTP too.", h)
        self.assertEqual(r2.intent, "incident_otp_bank")
        self.assertIn("otp", r2.reply.lower())

    async def test_combined_04_link_to_social_media_hacked(self) -> None:
        h: list[AssistantConversationTurn] = []
        r1 = await _chat(BTN_SUSPICIOUS_LINK, h)
        h += [AssistantConversationTurn(role="user", content=BTN_SUSPICIOUS_LINK), AssistantConversationTurn(role="assistant", content=r1.reply)]
        r2 = await _chat("My Instagram account got hacked after clicking it.", h)
        self.assertEqual(r2.intent, "hacked_account")
        self.assertIn("instagram", r2.reply.lower())

    async def test_combined_05_account_compromise_to_photos_leaked(self) -> None:
        h: list[AssistantConversationTurn] = []
        r1 = await _chat(BTN_ACCOUNT_HACKED, h)
        h += [AssistantConversationTurn(role="user", content=BTN_ACCOUNT_HACKED), AssistantConversationTurn(role="assistant", content=r1.reply)]
        r2 = await _chat("Instagram", h)
        h += [AssistantConversationTurn(role="user", content="Instagram"), AssistantConversationTurn(role="assistant", content=r2.reply)]
        r3 = await _chat("Now my private photos were leaked from that account.", h)
        self.assertEqual(r3.intent, "leaked_photos_privacy")
        self.assertIn("stopncii", r3.reply.lower())


if __name__ == "__main__":
    unittest.main()
