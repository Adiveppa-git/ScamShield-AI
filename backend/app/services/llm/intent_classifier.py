"""Unified, reusable cybersecurity intent & domain classifier (Mini-ChatGPT Upgrade).

Separates independent axes so a platform mention, delivery channel, or threat
indicator can NEVER silently turn into an unverified attack mechanism or compromise:
    - `domain_category`  (21 canonical categories)
    - `question_mode`    (`educational`, `hypothetical`, `incident`, `troubleshooting`, `project_info`, `account_history`, `general`)
    - `platform`         (compromised account platform ONLY, when established)
    - `delivery_channel` (message/email/app channel where a lure arrived)
    - `attack_mechanism` (strictly `undetermined` unless explicit evidence exists)
    - `threat_indicators` (suspicious link, payment link, urgency, attachment, etc.)
    - `urgency`          (`critical`, `high`, `medium`, `low`)

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

DomainCategory = Literal[
    "general_cybersecurity_education",
    "email_compromise",
    "messaging_app_compromise",
    "social_media_compromise",
    "banking_payment_fraud",
    "identity_theft",
    "phishing",
    "malicious_urls",
    "malware_ransomware",
    "online_shopping_scams",
    "job_recruitment_scams",
    "investment_crypto_scams",
    "lottery_prize_scams",
    "romance_impersonation_scams",
    "business_email_compromise",
    "data_breaches",
    "privacy_exposure",
    "account_recovery",
    "cybercrime_reporting",
    "general_non_cybersecurity",
    "scamshield_project",
]

UrgencyLevel = Literal["critical", "high", "medium", "low"]

_PROJECT_RE = re.compile(
    r"(?i)\b(?:scamshield(?:\s+ai)?|this\s+(?:app|platform|system|project)|analysis\s+history|dashboard\s+(?:summary|stats)|account\s+reference\s+id|guided_local|/api/v1|/detect/(?:email|message|url)|ceas_08|phiusiil|argon2(?:id)?|16\s+static\s+(?:url\s+)?features|which\s+technologies|tech(?:nology)?\s+stack)\b"
)
_REPORTING_RE = re.compile(
    r"(?i)\b(?:where\s+(?:to|can\s+i|should\s+i)\s+report|how\s+(?:to|do\s+i)\s+report|cybercrime\.gov\.in|helpline\s+1930|\b1930\b|file\s+(?:a\s+)?cyber(?:crime)?\s+complaint|police\s+complaint|ic3\.gov|action\s+fraud)\b"
)
_FUNDAMENTALS_RE = re.compile(
    r"(?i)\b(?:encryption|encrypted|decrypt|https|ssl|tls|vpn|firewall|authentication\s+vs\s+authorization|authorization|authentication|password\s+(?:manager|hygiene|security|strength)|multi[\s-]?factor|two[\s-]?factor|\bmfa\b|\b2fa\b|digital\s+footprint|browser\s+security|safe\s+browsing|cookies?|tracking|zero[\s-]?trust|passkeys?|digital\s+certificates?|ethical\s+hacking|penetration\s+testing|pentesting|digital\s+forensics|incident\s+response|vulnerability\s+and\s+exploit|cve|sql\s+injection|sqli|xss|cross[\s-]?site\s+scripting|csrf|ssrf|path\s+traversal|api\s+security|ddos|botnet|dns\s+spoofing|man[\s-]in[\s-]the[\s-]middle|mitm|zero[\s-]?day|supply[\s-]?chain|windows\s+defender|3-2-1\s+backup)\b"
)
_BANKING_RE = re.compile(
    r"(?i)\b(?:upi|qr[\s-]?code|collect\s+request|bank(?:ing)?\s+(?:fraud|account|scam|debit|credit)|"
    r"unauthorized\s+(?:transaction|debit|payment|transfer)|"
    r"money\s+(?:deducted|stolen|debited|lost|credited)|"
    r"(?:account|card|upi|wallet)\s+(?:got|was|has\s+been)\s+(?:deducted|debited|drained)|"
    r"credited\s+(?:to|into)\s+(?:my\s+)?(?:bank\s+)?account|unexpected\s+(?:credit|deposit)|"
    r"(?:received|got)\s+(?:some\s+|unknown\s+|unexpected\s+)?money\b.{0,35}\bunexpected(?:ly)?|"
    r"credit\s+card|debit\s+card|cvv|atm\s+pin|net[\s-]?banking|wire\s+transfer|refund\s+scam|loan\s+(?:app|scam|fraud)|"
    r"fake\s+payment\s+screenshot|fake\s+customer\s+care|app[\s-]?lock\s+pin|pin\s+to\s+open\s+(?:the\s+)?app|payment\s+apps?\s+are?\s+asking\s+for\s+pin)\b"
)
_BEC_RE = re.compile(
    r"(?i)\b(?:business\s+email\s+compromise|\bbec\b|ceo\s+fraud|vendor\s+invoice|supplier\s+bank\s+change|fake\s+invoice|wire\s+instruction\s+change)\b"
)
_LOTTERY_RE = re.compile(
    r"(?i)\b(?:lottery|lotto|sweepstakes|prize\s+win|won\s+(?:a\s+|the\s+)?(?:lottery|prize|jackpot)|lucky\s+draw)\b"
)
_JOB_RE = re.compile(
    r"(?i)\b(?:fake\s+job|job\s+(?:offer\s+)?scam|internship\s+scam|recruitment\s+fraud|task[\s-]?based\s+(?:job|scam)|paid\s+likes?)\b"
)
_INVEST_CRYPTO_RE = re.compile(
    r"(?i)\b(?:crypto(?:currency)?\s+(?:scam|fraud|wallet)|bitcoin\s+scam|investment\s+scam|trading\s+(?:scam|app)|ponzi|pig\s+butchering|guaranteed\s+returns?)\b"
)
_SHOPPING_RE = re.compile(
    r"(?i)\b(?:shopping\s+scam|fake\s+(?:store|shop|website\s+order|e-?commerce)|"
    r"never\s+(?:received|delivered)\s+(?:order|product)|online\s+order\s+scam|counterfeit|"
    r"(?:order(?:ing|ed)?|buy(?:ing)?|purchas(?:e|ing))\b.{0,40}\b(?:instagram|facebook|social|link|pre[\s-]?payment|advance\s+payment|dress|clothes|shoes|product|item))\b"
)
_COLLAB_RE = re.compile(
    r"(?i)\b(?:brand\s+collaboration|collaboration\s+offer|collab\s+offer|paid\s+sponsorship|"
    r"influencer\s+(?:offer|deal|scam)|creator\s+(?:offer|deal|campaign))\b"
)
_ROMANCE_IMPERSONATION_RE = re.compile(
    r"(?i)\b(?:romance\s+scamm?\w*|catfish(?:ing)?|dating\s+scamm?\w*|impersonat(?:e|ed|ion)|fake\s+(?:profile|officer|police|customs))\b"
)
_MALWARE_RE = re.compile(
    r"(?i)\b(?:ransomware|malware|spyware|trojan|keylogger|virus|malicious\s+apk|unknown\s+apk|suspicious\s+(?:app|download|file)|infected\s+(?:phone|pc|laptop|device))\b"
)
_BREACH_RE = re.compile(
    r"(?i)\b(?:data\s+breach|company\s+leaked|database\s+leak|exposed\s+in\s+a\s+breach|breached\s+password)\b"
)
_PRIVACY_RE = re.compile(
    r"(?i)\b(?:private\s+photos?|personal\s+photos?|intimate\s+images?|leaked\s+photos?|sextort(?:ion)?|deepfake|cyberstalk(?:ing)?|harassment|blackmail|doxx(?:ing)?|personal\s+information\s+exposed)\b"
)
_IDENTITY_RE = re.compile(
    r"(?i)\b(?:identity\s+theft|stole\s+my\s+identity|aadhaar|pan\s+card|kyc\s+fraud|fake\s+account\s+in\s+my\s+name)\b"
)
_URL_RE = re.compile(
    r"(?i)\b(?:malicious\s+url|suspicious\s+(?:url|link|website)|payment\s+link|phishing\s+link|look[\s-]?alike\s+domain|shortened\s+link|opened\s+(?:a\s+|the\s+)?link|clicked\s+(?:a\s+|the\s+)?link)\b"
)
_PHISHING_RE = re.compile(
    r"(?i)\b(?:phish(?:ing|ed)?|phising|smishing|vishing|spear[\s-]?phishing|clone\s+phishing|spoofed\s+email|fake\s+email)\b"
)
_COMPROMISE_RE = re.compile(
    r"(?i)\b(?:hack(?:ed|er|ing)?|compromised|account\s+takeover|taken\s+over|account\s+is\s+gone|lost\s+access|changed\s+my\s+password|unauthorized\s+login|someone\s+(?:is\s+in|got\s+into|accessed|logged\s+into)\s+my|mail\s+is\s+not\s+safe|recover\s+(?:my\s+)?account)\b"
)
_INDICATORS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("suspicious_payment_link", re.compile(r"(?i)\bpayment\s+links?\b")),
    ("suspicious_link", re.compile(r"(?i)\b(?:suspicious|unknown|phishing|fake)\s+(?:links?|urls?)\b")),
    ("urgency_pressure", re.compile(r"(?i)\b(?:urgent|immediately|expires?\s+today|final\s+warning|suspended)\b")),
    ("credential_request", re.compile(r"(?i)\b(?:password|otp|pin|cvv|login\s+details|verification\s+code)\b")),
    ("unexpected_attachment", re.compile(r"(?i)\b(?:attachment|apk|zip\s+file|invoice\.pdf)\b")),
    ("upfront_fee", re.compile(r"(?i)\b(?:processing\s+fee|registration\s+fee|claim\s+fee|pay\s+first|tax\s+fee)\b")),
    ("password_changed", re.compile(r"(?i)\bchanged\s+my\s+password\b")),
)
_CHANNELS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("whatsapp", re.compile(r"(?i)\b(?:whatsapp|whatsap|wa)\b")),
    ("telegram", re.compile(r"(?i)\btelegram\b")),
    ("instagram", re.compile(r"(?i)\b(?:instagram|instagrm|insta|ig)\b")),
    ("facebook", re.compile(r"(?i)\b(?:facebook|facebok|fb)\b")),
    ("email", re.compile(r"(?i)\b(?:email|e-?mail|mail|gmail|outlook|yahoo\s*mail|hotmail|mailbox)\b")),
    ("sms", re.compile(r"(?i)\b(?:sms|text\s+message)\b")),
)


@dataclass(frozen=True)
class UnifiedClassification:
    """Structured multi-axis classification separating domain, platform, channel & mechanism."""

    domain_category: DomainCategory
    platform: str | None = None
    delivery_channel: str | None = None
    social_platform: str | None = None
    payment_channel: str | None = None
    transaction_direction: Literal["none", "debited", "credited", "requested", "transferred"] = "none"
    attack_mechanism: str = "undetermined"
    threat_indicators: list[str] = field(default_factory=list)
    urgency: UrgencyLevel = "low"
    is_compromise_established: bool = False


class UnifiedIntentClassifier:
    """Deterministic, reusable multi-axis classifier across all 21 assistant domains."""

    def classify(
        self,
        text: str,
        *,
        active_platform: str | None = None,
        active_channel: str | None = None,
    ) -> UnifiedClassification:
        raw = (text or "").strip()
        if not raw:
            return UnifiedClassification(domain_category="general_non_cybersecurity")

        indicators = [name for name, pat in _INDICATORS if pat.search(raw)]
        channels = [name for name, pat in _CHANNELS if pat.search(raw)]
        primary_channel = channels[0] if channels else active_channel
        social_plat = next((c for c in channels if c in {"instagram", "facebook"}), None)
        pay_chan = (
            "bank_account"
            if re.search(r"(?i)\bbank\s+account\b", raw)
            else "upi"
            if re.search(r"(?i)\bupi\b", raw)
            else "card"
            if re.search(r"(?i)\b(?:debit|credit)\s+card\b", raw)
            else None
        )
        if re.search(r"(?i)\b(?:money\s+(?:was\s+|got\s+)?(?:deducted|debited|stolen|lost)|(?:account|card|upi|wallet)\s+(?:got|was|has\s+been)\s+(?:deducted|debited|drained)|unauthorized\s+(?:transaction|debit|payment))\b", raw):
            tx_dir: Literal["none", "debited", "credited", "requested", "transferred"] = "debited"
        elif re.search(r"(?i)\b(?:i\s+(?:already\s+)?(?:paid|transferred|sent)\s+(?:money|funds|them)|i\s+made\s+(?:the\s+|a\s+)?payment)\b", raw):
            tx_dir = "transferred"
        elif re.search(r"(?i)\b(?:credited\s+(?:to|into)\s+(?:my\s+)?(?:bank\s+)?account|money\s+(?:was\s+|got\s+)?credited|unexpected\s+(?:credit|deposit)|(?:received|got)\s+(?:some\s+|unknown\s+|unexpected\s+)?money\b.{0,35}\bunexpected(?:ly)?)\b", raw):
            tx_dir = "credited"
        elif re.search(r"(?i)\b(?:asking\s+(?:me\s+)?(?:to\s+)?pay|asking\s+for\s+(?:pre[\s-]?payment|advance|upfront|\d+%)|pre[\s-]?payment|advance\s+payment|upfront\s+fee)\b", raw):
            tx_dir = "requested"
        else:
            tx_dir = "none"
        has_compromise = bool(_COMPROMISE_RE.search(raw))

        # 1. Explicit ScamShield AI project questions
        if _PROJECT_RE.search(raw):
            return UnifiedClassification(
                domain_category="scamshield_project",
                delivery_channel=primary_channel,
                threat_indicators=indicators,
                urgency="low",
            )

        # 2. Explicit account compromise (differentiating email / messaging / social / generic)
        if has_compromise:
            plat = channels[0] if channels else active_platform
            if plat == "email":
                cat: DomainCategory = "email_compromise"
            elif plat in {"whatsapp", "telegram", "sms"}:
                cat = "messaging_app_compromise"
            elif plat in {"instagram", "facebook"}:
                cat = "social_media_compromise"
            else:
                cat = "account_recovery"
            return UnifiedClassification(
                domain_category=cat,
                platform=plat,
                delivery_channel=None if plat else primary_channel,
                attack_mechanism="undetermined",
                threat_indicators=indicators,
                urgency="high",
                is_compromise_established=True,
            )

        # 3. Specific fraud/threat domains (never promote delivery channel to compromised platform!)
        if _BEC_RE.search(raw):
            return UnifiedClassification("business_email_compromise", delivery_channel=primary_channel, threat_indicators=indicators, urgency="high")
        if _REPORTING_RE.search(raw) and not _BANKING_RE.search(raw):
            return UnifiedClassification("cybercrime_reporting", delivery_channel=primary_channel, threat_indicators=indicators, urgency="medium")
        if _PRIVACY_RE.search(raw):
            return UnifiedClassification("privacy_exposure", delivery_channel=primary_channel, threat_indicators=indicators, urgency="high")
        if _MALWARE_RE.search(raw):
            return UnifiedClassification("malware_ransomware", delivery_channel=primary_channel, threat_indicators=indicators, urgency="high")
        if _LOTTERY_RE.search(raw):
            return UnifiedClassification("lottery_prize_scams", delivery_channel=primary_channel, threat_indicators=indicators, urgency="medium" if not indicators else "high")
        if _JOB_RE.search(raw):
            return UnifiedClassification("job_recruitment_scams", delivery_channel=primary_channel, threat_indicators=indicators, urgency="medium")
        if _INVEST_CRYPTO_RE.search(raw):
            return UnifiedClassification("investment_crypto_scams", delivery_channel=primary_channel, threat_indicators=indicators, urgency="medium")
        if _COLLAB_RE.search(raw):
            return UnifiedClassification(
                "romance_impersonation_scams" if _ROMANCE_IMPERSONATION_RE.search(raw) else "job_recruitment_scams",
                delivery_channel=primary_channel,
                social_platform=social_plat,
                payment_channel=pay_chan,
                transaction_direction=tx_dir,
                threat_indicators=indicators,
                urgency="medium",
            )
        if _SHOPPING_RE.search(raw):
            return UnifiedClassification(
                "online_shopping_scams",
                delivery_channel=primary_channel,
                social_platform=social_plat,
                payment_channel=pay_chan,
                transaction_direction=tx_dir,
                threat_indicators=indicators,
                urgency="medium",
            )
        if _ROMANCE_IMPERSONATION_RE.search(raw):
            return UnifiedClassification("romance_impersonation_scams", delivery_channel=primary_channel, social_platform=social_plat, payment_channel=pay_chan, transaction_direction=tx_dir, threat_indicators=indicators, urgency="medium")
        if _IDENTITY_RE.search(raw):
            return UnifiedClassification("identity_theft", delivery_channel=primary_channel, social_platform=social_plat, payment_channel=pay_chan, transaction_direction=tx_dir, threat_indicators=indicators, urgency="high")
        if _BREACH_RE.search(raw):
            return UnifiedClassification("data_breaches", delivery_channel=primary_channel, social_platform=social_plat, payment_channel=pay_chan, transaction_direction=tx_dir, threat_indicators=indicators, urgency="medium")
        if _BANKING_RE.search(raw):
            is_urgent = tx_dir in {"debited", "transferred"}
            return UnifiedClassification(
                "banking_payment_fraud",
                delivery_channel=primary_channel,
                social_platform=social_plat,
                payment_channel=pay_chan,
                transaction_direction=tx_dir,
                threat_indicators=indicators,
                urgency="critical" if is_urgent else "high" if (tx_dir == "credited" and indicators) else "medium",
            )
        if _URL_RE.search(raw):
            return UnifiedClassification("malicious_urls", delivery_channel=primary_channel, threat_indicators=indicators, urgency="high" if indicators else "medium")
        if _PHISHING_RE.search(raw):
            return UnifiedClassification("phishing", delivery_channel=primary_channel, threat_indicators=indicators, urgency="medium")
        if _FUNDAMENTALS_RE.search(raw):
            return UnifiedClassification("general_cybersecurity_education", delivery_channel=primary_channel, threat_indicators=indicators, urgency="low")

        return UnifiedClassification(
            domain_category="general_non_cybersecurity",
            delivery_channel=primary_channel,
            threat_indicators=indicators,
            urgency="low",
        )
