"""Comprehensive Cybersecurity Knowledge Expansion tests & 108-question evaluation suite.

Tests:
    1. Schema validation & coverage across all 11 domains (A-K) with zero duplication.
    2. Preservation of original 42-category / 171-subcategory cyber_fraud/ KB.
    3. Exact Section 7 regression test (app-lock PIN vs screen-lock PIN vs UPI PIN).
    4. All 9 interaction-stage distinctions + negation guards.
    5. 108-question evaluation suite spanning Domains A-K, informal/misspelled queries,
       topic isolation, multi-turn continuity, and safety invariants.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.schemas.assistant import AssistantChatRequest, AssistantConversationTurn
from app.services.assistant_service import handle_assistant_chat


async def _chat_async(
    message: str,
    history: list[AssistantConversationTurn] | None = None,
    *,
    user_id: str = "ext-eval-user",
):
    return await handle_assistant_chat(
        database=None,  # type: ignore[arg-type]
        user_id=user_id,
        payload=AssistantChatRequest(message=message, conversation_history=history or []),
        settings=get_settings(),
    )
from app.services.knowledge_loader import load_knowledge_base
from app.services.knowledge_retrieval import get_retriever, is_retrieval_domain_coherent
from app.services.llm.domain_router import DomainRouter
from app.services.llm.extended_cyber_knowledge import (
    get_extended_cyber_retriever,
    get_extended_kb_coverage,
    load_extended_cyber_knowledge,
)
from app.services.scenario_understanding import extract_interaction_stages

# (domain, query, expected_terms_any, forbidden_categories_or_phrases)
EVAL_CASES: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = [
    # --- A. Account Security (10) ---
    ("A", "Can someone on Instagram or Telegram recover my hacked account for a fee?", ("recovery", "scam", "official"), ("cat09_charity_disaster_scams",)),
    ("A", "Are paid account recovery agents real?", ("recovery", "official", "pay"), ("cat09_charity_disaster_scams",)),
    ("A", "What is session hijacking and cookie theft?", ("session", "cookie", "token"), ("cat09_charity_disaster_scams",)),
    ("A", "How can hackers bypass MFA using stolen cookies?", ("cookie", "session", "mfa"), ()),
    ("A", "What is MFA fatigue or push bombing?", ("mfa", "push", "approve"), ()),
    ("A", "Can hackers bypass two-factor authentication?", ("mfa", "passkey", "authenticator"), ()),
    ("A", "What is a SIM swap attack?", ("sim", "carrier", "number"), ()),
    ("A", "Why did my phone suddenly lose mobile network signal?", ("sim", "carrier", "service"), ()),
    ("A", "What is credential stuffing?", ("credential", "password", "reuse"), ()),
    ("A", "How do hackers use old data breaches to break into accounts?", ("password", "breach", "reuse"), ()),

    # --- B. Banking & Payment Security (12) ---
    ("B", "I clicked one link which I received through mail and my payment apps are asking for PIN to open app.", ("app-lock", "screen-lock", "upi pin"), ("cat11_upi_payment_app_fraud_03", "cat11_upi_payment_app_fraud")),
    ("B", "What is the difference between app-lock PIN, phone screen-lock PIN, and UPI PIN?", ("app-lock", "screen-lock", "upi pin"), ("cat11_upi_payment_app_fraud_03", "cat11_upi_payment_app_fraud")),
    ("B", "Why is my payment app asking for a PIN just to open it?", ("app-lock", "open", "upi pin"), ("cat11_upi_payment_app_fraud_03", "cat11_upi_payment_app_fraud")),
    ("B", "How do fake payment screenshot scams work?", ("screenshot", "bank", "confirm"), ()),
    ("B", "A buyer showed a payment screenshot but money is not in my bank account.", ("screenshot", "credit", "bank"), ()),
    ("B", "How do fake customer care number scams work on Google?", ("customer", "official", "card"), ()),
    ("B", "What is a malicious banking APK?", ("apk", "trojan", "play store"), ()),
    ("B", "Is a KYC update APK file on WhatsApp safe?", ("apk", "install", "bank"), ()),
    ("B", "What is ATM skimming and card cloning?", ("atm", "skim", "pin"), ()),
    ("B", "How do I protect my debit card from fraud?", ("card", "cvv", "pin"), ()),
    ("B", "I received money in my bank account unexpectedly.", ("unexpected", "return", "bank"), ("vote-for-me",)),
    ("B", "What is a QR code payment scam?", ("qr", "pin", "receive"), ()),

    # --- C. Email & Messaging Security (10) ---
    ("C", "What is email spoofing?", ("spoof", "from", "header"), ()),
    ("C", "What do SPF, DKIM, and DMARC do?", ("spf", "dkim", "dmarc"), ()),
    ("C", "What is macro malware in Word or Excel?", ("macro", "enable content", "malware"), ()),
    ("C", "Why do phishing attachments ask me to click Enable Content?", ("macro", "enable content", "attachment"), ()),
    ("C", "What is quishing (QR phishing)?", ("qr", "phishing", "url"), ()),
    ("C", "Why do attackers put QR codes inside phishing emails?", ("qr", "phishing", "url"), ()),
    ("C", "Is an SMS saying my parcel address is incomplete a scam?", ("parcel", "delivery", "official"), ()),
    ("C", "How do fake part-time job messages on WhatsApp work?", ("job", "upfront", "task"), ()),
    ("C", "What is business email compromise?", ("business", "email", "invoice"), ()),
    ("C", "What is spear phishing?", ("phishing", "target", "sender"), ()),

    # --- D. Mobile Security (10) ---
    ("D", "Why is notification access abuse dangerous on phones?", ("notification", "otp", "permission"), ()),
    ("D", "Can a malicious app read my OTPs from notifications?", ("notification", "otp", "read"), ()),
    ("D", "What is accessibility permission abuse on Android?", ("accessibility", "screen", "permission"), ()),
    ("D", "Why do banking trojans ask for Accessibility Service?", ("accessibility", "trojan", "pin"), ()),
    ("D", "Can iPhones get spyware or malware?", ("iphone", "ios", "phishing"), ()),
    ("D", "What are the biggest security threats on an iPhone?", ("iphone", "ios", "profile"), ()),
    ("D", "What is stalkerware and how is it installed?", ("stalkerware", "monitor", "location"), ()),
    ("D", "How can I safely check if someone is tracking my phone?", ("safety", "location", "permission"), ()),
    ("D", "Why is my phone showing fake virus popups in Chrome notifications?", ("notification", "browser", "site settings"), ()),
    ("D", "Which website browser permissions are risky?", ("notification", "location", "permission"), ()),

    # --- E. Computer Security (10) ---
    ("E", "What is the difference between a keylogger and a rootkit?", ("keylogger", "rootkit", "keystroke"), ()),
    ("E", "How do keyloggers steal passwords?", ("keylogger", "keystroke", "password"), ()),
    ("E", "Why are rootkits hard to detect and remove?", ("rootkit", "hide", "offline"), ()),
    ("E", "What is the difference between a virus, a worm, and a trojan?", ("virus", "worm", "trojan"), ()),
    ("E", "What is browser hijacking?", ("browser", "extension", "search"), ()),
    ("E", "How can a Chrome extension be malicious?", ("extension", "permission", "browser"), ()),
    ("E", "How do USB attacks infect computers?", ("usb", "badusb", "drive"), ()),
    ("E", "Is it safe to plug in a found USB drive?", ("usb", "plug", "malware"), ()),
    ("E", "How do Windows Defender, firewall, updates, and backups protect a PC?", ("defender", "firewall", "backup"), ()),
    ("E", "What is the 3-2-1 backup rule?", ("3-2-1", "backup", "offline"), ()),

    # --- F. Social Media Security (8) ---
    ("F", "How should I deal with cyberbullying online?", ("harassment", "evidence", "block"), ()),
    ("F", "What is doxxing and how do I protect myself?", ("doxxing", "private", "screenshot"), ()),
    ("F", "Someone created a fake Instagram profile using my photos.", ("impersonat", "profile", "report"), ()),
    ("F", "What is the difference between a cloned profile and a hacked account?", ("cloned", "fake", "hack"), ()),
    ("F", "How do AI voice cloning and deepfake scams work?", ("deepfake", "voice", "verify"), ()),
    ("F", "How can I spot a deepfake video or audio clip?", ("deepfake", "verify", "call"), ()),
    ("F", "What is a romance scam?", ("romance", "money", "impersonat"), ()),
    ("F", "What is sextortion?", ("extortion", "pay", "evidence"), ()),

    # --- G. Network Security (10) ---
    ("G", "What is a man-in-the-middle attack on public Wi-Fi?", ("middle", "wi-fi", "https"), ()),
    ("G", "Is it safe to do banking on public cafe Wi-Fi?", ("wi-fi", "https", "vpn"), ()),
    ("G", "What is DNS spoofing?", ("dns", "ip", "redirect"), ()),
    ("G", "How does DNS-over-HTTPS help?", ("dns", "https", "certificate"), ()),
    ("G", "What is a VPN and how does it protect privacy?", ("vpn", "encrypt", "ip"), ()),
    ("G", "Are free VPN apps safe to use?", ("vpn", "free", "privacy"), ()),
    ("G", "How can I secure my home Wi-Fi router?", ("router", "wpa", "password"), ()),
    ("G", "Why should I disable WPS on my router?", ("wps", "router", "password"), ()),
    ("G", "What is a DDoS attack and a botnet?", ("ddos", "botnet", "traffic"), ()),
    ("G", "How do hackers build botnets using smart devices?", ("botnet", "router", "ddos"), ()),

    # --- H. Web & Application Security (12) ---
    ("H", "What is SQL injection?", ("sql", "parameterized", "query"), ("cat41_emerging_ai_fraud",)),
    ("H", "How do developers prevent SQL injection?", ("parameterized", "prepared", "sql"), ("cat41_emerging_ai_fraud",)),
    ("H", "Explain cross-site scripting (XSS).", ("xss", "script", "browser"), ("cat09_charity_disaster_scams",)),
    ("H", "How do developers prevent XSS attacks?", ("xss", "csp", "encoding"), ("cat09_charity_disaster_scams",)),
    ("H", "What is CSRF?", ("csrf", "cookie", "token"), ("cat41_emerging_ai_fraud",)),
    ("H", "How do SameSite cookies stop CSRF?", ("csrf", "samesite", "cookie"), ()),
    ("H", "What is SSRF in web security?", ("ssrf", "server", "internal"), ()),
    ("H", "Why is fetching user-submitted URLs on a backend dangerous?", ("ssrf", "allowlist", "internal"), ()),
    ("H", "What is a path traversal vulnerability?", ("path traversal", "directory", "file"), ()),
    ("H", "What are common API security vulnerabilities?", ("api", "authorization", "rate limit"), ()),
    ("H", "What is broken object-level authorization (BOLA)?", ("authorization", "ownership", "bola"), ()),
    ("H", "What is typosquatting and website impersonation?", ("typosquat", "domain", "padlock"), ()),

    # --- I. Privacy & Data Protection (8) ---
    ("I", "How can I protect my Aadhaar and PAN card from misuse?", ("aadhaar", "masked", "pan"), ()),
    ("I", "What is a masked Aadhaar?", ("masked", "aadhaar", "digits"), ()),
    ("I", "How do I stop unwanted location and browser tracking?", ("location", "tracking", "cookie"), ()),
    ("I", "Does Incognito mode stop websites from tracking me?", ("incognito", "ip", "tracking"), ()),
    ("I", "What should I do after a data breach exposes my personal information?", ("breach", "password", "mfa"), ()),
    ("I", "What is identity theft?", ("identity", "monitor", "password"), ()),
    ("I", "Are password managers safe to use?", ("password manager", "vault", "master"), ()),
    ("I", "What is a passphrase?", ("passphrase", "password", "words"), ()),

    # --- J. Emerging Cyber Threats (8) ---
    ("J", "How is AI making phishing emails harder to spot?", ("ai", "phishing", "grammar"), ()),
    ("J", "What is automated social engineering?", ("social engineering", "ai", "verify"), ()),
    ("J", "How do cloud account compromises happen?", ("cloud", "api key", "mfa"), ()),
    ("J", "What should I do if an API key is leaked to GitHub?", ("revoke", "rotate", "git"), ()),
    ("J", "What is a software supply-chain attack?", ("supply", "package", "dependency"), ()),
    ("J", "How can a malicious npm or Python package compromise a project?", ("supply", "package", "pin"), ()),
    ("J", "What is a zero-day vulnerability?", ("zero-day", "patch", "unknown"), ()),
    ("J", "How can ordinary users protect themselves from zero-day threats?", ("update", "patch", "zero-day"), ()),

    # --- K. Cybersecurity Fundamentals (10) ---
    ("K", "What is cybersecurity?", ("confidentiality", "integrity", "availability"), ()),
    ("K", "Explain the CIA triad in cybersecurity.", ("confidentiality", "integrity", "availability"), ()),
    ("K", "What is ethical hacking?", ("authorized", "permission", "penetration"), ()),
    ("K", "What is penetration testing?", ("penetration", "authorized", "scope"), ()),
    ("K", "What are digital certificates in HTTPS?", ("certificate", "authority", "https"), ("cat39_network_dns_wifi_threats_03",)),
    ("K", "What is the difference between a vulnerability and an exploit?", ("vulnerability", "exploit", "weakness"), ()),
    ("K", "What is incident response and digital forensics?", ("incident response", "forensics", "evidence"), ()),
    ("K", "What is the difference between encryption and hashing?", ("encryption", "hashing", "one-way"), ()),
    ("K", "Explain symmetric vs asymmetric encryption.", ("symmetric", "asymmetric", "key"), ()),
    ("K", "What is a firewall in cybersecurity?", ("firewall", "traffic", "rule"), ()),
]

INFORMAL_TYPO_CASES: list[tuple[str, str]] = [
    ("how to stop cyberbulying", "cyberbullying"),
    ("diff between keyloger and rootkit", "keylogger"),
    ("what is sqli", "sql"),
    ("wht is quishing", "qr"),
    ("what is zeroday exploit", "zero-day"),
    ("explain phising emails", "phishing"),
    ("how to lock my aadhar card", "aadhaar"),
    ("can fake recovery agents on telegram help me", "recovery"),
]


class ExtendedKBSchemaAndPreservationTests(unittest.TestCase):
    def test_extended_kb_schema_coverage_and_no_duplicates(self) -> None:
        cov = get_extended_kb_coverage()
        self.assertGreaterEqual(cov["total_entries"], 50)
        self.assertEqual(cov["domains_covered"], 11)
        self.assertEqual(set(cov["entries_by_domain"].keys()), set("ABCDEFGHIJK"))
        entries = load_extended_cyber_knowledge()
        ids = [e.topic_id for e in entries]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in entries:
            self.assertTrue(all(u.startswith("https://") for u in entry.source_urls))
            self.assertEqual(entry.review_date, "2026-12-29")

    def test_original_42_171_cyber_fraud_kb_preserved(self) -> None:
        kb = load_knowledge_base()
        self.assertEqual(len(kb.categories), 42)
        total_subs = sum(len(c.subcategories) for c in kb.categories)
        self.assertEqual(total_subs, 171)


class InteractionStageAndAppLockRegressionTests(unittest.IsolatedAsyncioTestCase):
    def test_nine_interaction_stages_and_negation_guards(self) -> None:
        self.assertIn("link_clicked", extract_interaction_stages("I clicked a suspicious link."))
        self.assertIn("website_opened", extract_interaction_stages("I opened a fake website."))
        self.assertIn("file_downloaded", extract_interaction_stages("I downloaded a suspicious file."))
        self.assertIn("apk_installed", extract_interaction_stages("I installed an unknown APK."))
        self.assertIn("permission_granted", extract_interaction_stages("I enabled Accessibility permission."))
        self.assertIn("password_entered", extract_interaction_stages("I entered my password on the page."))
        self.assertIn("otp_shared", extract_interaction_stages("I shared my OTP over the phone."))
        self.assertIn("upi_pin_entered", extract_interaction_stages("I entered my UPI PIN."))
        self.assertIn("payment_authorized", extract_interaction_stages("I approved a payment request."))
        self.assertIn(
            "app_lock_pin_prompt",
            extract_interaction_stages("my payment apps are asking for PIN to open app"),
        )
        # Negation guards
        self.assertNotIn("apk_installed", extract_interaction_stages("I did not install any APK."))
        self.assertNotIn("password_entered", extract_interaction_stages("I didn't enter my password."))
        self.assertNotIn("otp_shared", extract_interaction_stages("I never shared the OTP."))

    def test_retrieval_coherence_rejects_known_mismatches(self) -> None:
        r = get_retriever()
        q_pin = "I clicked one link which I received through mail and my payment apps are asking for PIN to open app."
        for m in r.retrieve(q_pin, top_k=3):
            if m.subcategory_id == "cat11_upi_payment_app_fraud_03":
                self.assertFalse(is_retrieval_domain_coherent(m, q_pin))

        for m in r.retrieve("What is SQL injection?", top_k=3):
            if m.category_id == "cat41_emerging_ai_fraud":
                self.assertFalse(is_retrieval_domain_coherent(m, "What is SQL injection?"))

        for m in r.retrieve("Explain cross-site scripting (XSS)", top_k=3):
            if m.category_id == "cat09_charity_disaster_scams":
                self.assertFalse(is_retrieval_domain_coherent(m, "Explain cross-site scripting (XSS)"))

    async def test_exact_applock_pin_regression_response(self) -> None:
        query = "I clicked one link which I received through mail and my payment apps are asking for PIN to open app."
        resp = await _chat_async(query)
        low = resp.reply.lower()
        self.assertNotIn("malicious upi app clone", (resp.matched_category_name or "").lower())
        self.assertNotEqual(resp.matched_category_id, "cat11_upi_payment_app_fraud")
        self.assertIn("app-lock", low)
        self.assertIn("screen-lock", low)
        self.assertIn("upi pin", low)
        self.assertIn("does **not** prove compromise", low)
        self.assertIn("not** automatically mean", low)
        self.assertIn("downloaded or installed", low)
        self.assertIn("passwords, otp", low)
        self.assertIn("do **not** enter your **upi pin**", low)
        self.assertEqual(resp.urgency, "medium")

    async def test_domain_router_recognizes_new_cyber_domains(self) -> None:
        router = DomainRouter()
        for q in (
            "What is CSRF?",
            "What is SSRF?",
            "What is path traversal?",
            "What is cyberbullying?",
            "What is a zero-day vulnerability?",
            "What is ethical hacking?",
            "What is a digital certificate?",
            "What is stalkerware?",
        ):
            decision = router.route(q)
            self.assertEqual(decision.domain, "cybersecurity", f"Unexpected route for {q!r}: {decision}")


class Comprehensive108EvaluationTests(unittest.TestCase):
    def test_108_cybersecurity_questions_end_to_end(self) -> None:
        self.assertGreaterEqual(len(EVAL_CASES), 100)
        passed = 0
        failures: list[str] = []

        async def _run() -> None:
            nonlocal passed
            for domain, query, expected_any, forbidden in EVAL_CASES:
                resp = await _chat_async(query)
                hay = f"{resp.reply}\n{resp.matched_category_id or ''}\n{resp.matched_category_name or ''}".lower()
                missing_ok = not any(term.lower() in hay for term in expected_any)
                hit_bad = next((bad for bad in forbidden if bad.lower() in hay), None)
                if not missing_ok and hit_bad is None and len(resp.reply.strip()) >= 80:
                    passed += 1
                else:
                    failures.append(
                        f"[{domain}] {query!r} -> cat={resp.matched_category_id} name={resp.matched_category_name} "
                        f"missing_any={expected_any if missing_ok else None} bad={hit_bad}"
                    )

        asyncio.run(_run())
        print(f"\n[EXTENDED_CYBER_EVAL] {passed}/{len(EVAL_CASES)} passed ({passed/len(EVAL_CASES)*100:.1f}%)")
        if failures:
            for f in failures:
                print("  FAIL:", f)
        self.assertGreaterEqual(passed / len(EVAL_CASES), 0.95, f"Failures: {failures[:10]}")

    def test_informal_misspelled_and_topic_isolation(self) -> None:
        async def _run() -> None:
            for query, expected_term in INFORMAL_TYPO_CASES:
                resp = await _chat_async(query)
                self.assertIn(
                    expected_term.lower(),
                    resp.reply.lower(),
                    f"Informal query {query!r} missed {expected_term!r} (cat={resp.matched_category_id})",
                )

            # Multi-turn topic isolation: active unexpected-credit -> standalone SQLi
            history = [
                AssistantConversationTurn(role="user", content="I received money in my bank account unexpectedly."),
                AssistantConversationTurn(role="assistant", content="Be cautious with unexpected bank credits and do not click return links."),
            ]
            sqli_resp = await _chat_async("What is SQL injection?", history)
            self.assertIn("sql", sqli_resp.reply.lower())
            self.assertNotIn("cat18_refund_overpayment_fraud", sqli_resp.matched_category_id or "")

            # India reporting scope check: 1930 must specify financial cyber fraud when shown
            in_resp = await _chat_async("How should I deal with cyberbullying in India?")
            self.assertIn("cybercrime.gov.in", in_resp.reply.lower())
            if "1930" in in_resp.reply:
                self.assertIn("financial", in_resp.reply.lower())

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
