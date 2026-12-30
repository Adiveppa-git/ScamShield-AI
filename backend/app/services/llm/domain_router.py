"""Domain router separating cybersecurity, ScamShield project, mixed, and unknown queries (M4).

Prevents forcing unrelated general queries into project knowledge while allowing
both the cybersecurity RAG retriever and the project knowledge retriever to
contribute when a query genuinely spans both domains.

Zero circular imports (never imports `assistant_service.py`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

DomainRoute = Literal[
    "cybersecurity",
    "scamshield_project",
    "mixed",
    "general_or_unknown",
]

# Explicit signals referring to the ScamShield AI application itself
_PROJECT_STRONG_RE = re.compile(
    r"\b("
    r"scamshield(?:\s+ai)?|"
    r"hybrid\s+rag|our\s+assistant|the\s+assistant|this\s+assistant|"
    r"conversational\s+(?:context|memory)|gemini\s+integration|"
    r"this\s+(?:app|application|platform|system|website|tool|project|backend|frontend)|"
    r"analysis\s+history|history\s+ledger|past\s+scans?|previous\s+analysis|"
    r"account\s+reference\s+id|ss-[a-hj-np-z2-9]{4}-[a-hj-np-z2-9]{4}|"
    r"guided_local|api/v1|/detect/(?:email|message|url)|/health(?:/database)?|"
    r"risk\s+score|risk\s+level|risk\s+bands?|"
    r"ceas_08|phiusiil|argon2(?:id)?|pymongo|fastapi|uvicorn|tailwind(?:css)?|vite|"
    r"logistic\s+regression|multinomial\s+naive\s+bayes|random\s+forest|"
    r"tf-idf|16\s+static\s+(?:url\s+)?features|model\s+(?:metrics?|accuracy|recall|f1|bias)|"
    r"dashboard\s+(?:summary|statistics|stats|counts?)|"
    r"profile\s+page|edit\s+profile|jwt\s+(?:token|expiry)|"
    r"system\s+limitations?|tech(?:nology)?\s+stack|technologies|"
    r"which\s+(?:ml\s+)?algorithms?|how\s+(?:do|can)\s+i\s+(?:analy[sz]e|scan|check|access|find|view)\s+(?:a\s+|my\s+)?(?:suspicious\s+url|email|message|analysis\s+history|previous\s+analysis|dashboard|profile)"
    r")\b",
    re.IGNORECASE,
)

# Application-usage signals that imply ScamShield project ONLY without external incident cues
_PROJECT_WEAK_RE = re.compile(
    r"\b("
    r"backend|frontend|database|mongodb|collections?|indexes?|api\s+endpoints?|"
    r"endpoints?|routes?|dependencies|libraries|versions?|architecture|"
    r"deployment|deployed|vercel|render|admin\s+panel|export\s+(?:csv|pdf)|"
    r"rate\s+limit|http\s+(?:401|403|404|422|429|503)|swagger|openapi|gemini|"
    r"vector\s+database|limitations?|accuracy|precision|recall|f1\s+score|"
    r"where\s+can\s+i\s+find|how\s+does\s+(?:it|this)\s+work|what\s+does\s+it\s+store|"
    r"privacy\s+notice|zero[\s-]?visit|open\s+the\s+website\s+i\s+submit"
    r")\b",
    re.IGNORECASE,
)

# Cybersecurity / cyber-fraud / incident signals
_CYBER_STRONG_RE = re.compile(
    r"\b("
    r"phishing|smishing|vishing|spear[\s-]?phishing|ransomware|malware|spyware|"
    r"trojans?|keyloggers?|apk|botnet|ddos|sql\s+injection|xss|csrf|man[\s-]in[\s-]the[\s-]middle|"
    r"credential\s+stuffing|brute\s+force|sim\s+swap|social\s+engineering|"
    r"qr[\s-]?code\s+scams?|upi\s+(?:scam|fraud|pin)|collect\s+request|"
    r"otp\s+(?:scam|fraud|theft|shared)|cvv|sextort(?:ion)?|blackmail|extort(?:ion)?|"
    r"cyberstalking|deepfake|impersonat(?:e|ed|ion)|identity\s+theft|"
    r"hacked|account\s+takeover|compromised|unauthorized\s+(?:transaction|debit|login|access)|"
    r"money\s+(?:deducted|stolen|debited|lost)|suspicious\s+link|malicious\s+url|"
    r"fake\s+(?:job|website|email|loan|crypto|investment|support|helpline)|"
    r"data\s+breach|leaked\s+(?:photos?|pictures?|images?|passwords?|data)|"
    r"cybercrime|cyber\s+fraud|1930|cybercrime\.gov\.in|recover\s+(?:my\s+)?(?:instagram|whatsapp|facebook|gmail|email)|"
    r"csrf|ssrf|server[\s-]?side\s+request\s+forgery|fetching\s+user[\s-]?submitted\s+urls?|path\s+traversal|directory\s+traversal|api\s+security|rootkits?|stalkerware|"
    r"cyberbulying|cyberbullying|zero[\s-]?day|supply[\s-]?chain|ethical\s+hacking|penetration\s+testing|pentesting|"
    r"digital\s+certificates?|digital\s+forensics|incident\s+response|quishing|app[\s-]?lock|screen[\s-]?lock|"
    r"vpn|firewall|encryption|router\s+protection|wi[\s-]?fi\s+attacks?|usb\s+attacks?|badusb|"
    r"browser\s+hijack\w*|malicious\s+extensions?|windows\s+defender|aadhaar|pan\s+card|"
    r"location\s+tracking|browser\s+tracking|fake\s+recovery\s+agents?|notification\s+access|"
    r"accessibility\s+permission|session\s+hijack\w*|cookie\s+theft|doxx?ing|"
    r"scam(?:med|mer|s)?|fraud(?:ster|ulent|s)?|mfa|two[\s-]factor|2fa|password\s+manager"
    r")\b",
    re.IGNORECASE,
)

# Narrow phrases where "phishing" / "scam" / "URL" describe a ScamShield detection module
# rather than a standalone threat education or incident question.
_MIXED_DETECTION_BRIDGE_RE = re.compile(
    r"\b(detect(?:s|ing|ion)?|classif(?:y|ies|ied|ier|ication)|analy[sz](?:e|es|ing|ed)|scan(?:s|ning)?|flag(?:s|ged|ging)?|predict(?:s|ion)?|score(?:s|d|ing)?)\b",
    re.IGNORECASE,
)

_PERSONAL_INCIDENT_RE = re.compile(
    r"\b(i\s+(?:clicked|shared|paid|lost|got\s+scammed|installed|downloaded|received)|someone\s+(?:accessed|hacked|leaked|threatened|sent\s+me)|money\s+(?:was\s+|got\s+)?(?:deducted|stolen|debited)|recover\s+my\s+account)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DomainRoutingDecision:
    """Structured routing decision emitted by `DomainRouter.route()`."""

    domain: DomainRoute
    project_score: float
    cyber_score: float
    reasons: list[str] = field(default_factory=list)


class DomainRouter:
    """Deterministic, explainable domain router for M4 dual-RAG assistant."""

    def route(
        self,
        query: str,
        *,
        cyber_confidence: str | None = None,
        project_score_hint: float = 0.0,
    ) -> DomainRoutingDecision:
        """Classify a user query into `cybersecurity`, `scamshield_project`, `mixed`, or `general_or_unknown`."""
        text = (query or "").strip()
        if not text:
            return DomainRoutingDecision(
                domain="general_or_unknown",
                project_score=0.0,
                cyber_score=0.0,
                reasons=["empty_query"],
            )

        proj_strong = _PROJECT_STRONG_RE.findall(text)
        proj_weak = _PROJECT_WEAK_RE.findall(text)
        cyber_strong = _CYBER_STRONG_RE.findall(text)
        has_bridge = bool(_MIXED_DETECTION_BRIDGE_RE.search(text))
        is_incident = bool(_PERSONAL_INCIDENT_RE.search(text))

        p_score = min(1.0, len(proj_strong) * 0.55 + len(proj_weak) * 0.25 + (0.20 if project_score_hint >= 0.45 else 0.0))
        c_score = min(1.0, len(cyber_strong) * 0.50 + (0.35 if is_incident else 0.0))
        if cyber_confidence == "high":
            c_score = max(c_score, 0.55)
        elif cyber_confidence == "medium":
            c_score = max(c_score, 0.35)

        reasons: list[str] = []
        if proj_strong:
            reasons.append(f"project_strong:{len(proj_strong)}")
        if proj_weak:
            reasons.append(f"project_weak:{len(proj_weak)}")
        if cyber_strong:
            reasons.append(f"cyber_strong:{len(cyber_strong)}")
        if is_incident:
            reasons.append("personal_incident")
        if has_bridge:
            reasons.append("detection_bridge")

        # Personal incidents (e.g. "My Instagram was hacked", "Money deducted") stay strictly cybersecurity
        # unless the user explicitly asks about ScamShield itself too.
        if is_incident and not re.search(r"\bscamshield\b", text, re.IGNORECASE):
            return DomainRoutingDecision(
                domain="cybersecurity",
                project_score=round(p_score, 3),
                cyber_score=round(max(c_score, 0.8), 3),
                reasons=reasons + ["incident_priority_cyber"],
            )

        # Pure strong project questions without cybersecurity threat/education terms
        if proj_strong and not cyber_strong:
            return DomainRoutingDecision(
                domain="scamshield_project",
                project_score=round(p_score, 3),
                cyber_score=round(c_score, 3),
                reasons=reasons + ["explicit_project_query"],
            )

        # Genuine dual-domain (mixed): mentions ScamShield/project detection + cybersecurity concept
        # e.g. "How does ScamShield detect phishing emails?", "How does ScamShield check malicious URLs?"
        if (proj_strong or (proj_weak and has_bridge)) and cyber_strong:
            # Pure "How can I analyse a suspicious URL?" without asking about phishing concept broadly:
            if re.search(r"\bhow\s+(?:do|can)\s+i\s+(?:analy[sz]e|scan|check)\s+a\s+suspicious\s+(?:url|link|email|message)\b", text, re.IGNORECASE):
                return DomainRoutingDecision(
                    domain="scamshield_project",
                    project_score=round(max(p_score, 0.8), 3),
                    cyber_score=round(c_score, 3),
                    reasons=reasons + ["app_usage_howto"],
                )
            return DomainRoutingDecision(
                domain="mixed",
                project_score=round(max(p_score, 0.6), 3),
                cyber_score=round(max(c_score, 0.55), 3),
                reasons=reasons + ["dual_domain_overlap"],
            )

        # Weak-only project cue without cyber signals (e.g. "What technologies are used in the backend?")
        if proj_weak and not cyber_strong:
            if len(proj_weak) >= 1 and (
                re.search(r"\b(backend|frontend|mongodb|fastapi|api|endpoints?|risk\s+score|history|dashboard|profile|guided_local|gemini|limitations?|accuracy|recall|f1|deployment|deployed|rate\s+limit|401|429|503|zero[\s-]?visit|vector\s+database|admin\s+panel|export\s+(?:csv|pdf)|collections?|indexes?)\b", text, re.IGNORECASE)
                or project_score_hint >= 0.35
            ):
                return DomainRoutingDecision(
                    domain="scamshield_project",
                    project_score=round(max(p_score, 0.55), 3),
                    cyber_score=round(c_score, 3),
                    reasons=reasons + ["weak_project_app_cue"],
                )

        # Strong cybersecurity cue without project cues
        if cyber_strong or cyber_confidence in {"high", "medium"}:
            return DomainRoutingDecision(
                domain="cybersecurity",
                project_score=round(p_score, 3),
                cyber_score=round(max(c_score, 0.55), 3),
                reasons=reasons + ["cybersecurity_domain"],
            )

        # Fallback to project ONLY when retriever had strong match AND query asks about app/tool
        if project_score_hint >= 0.55 and re.search(r"\b(app|platform|system|tool|project|site|page|model|here)\b", text, re.IGNORECASE):
            return DomainRoutingDecision(
                domain="scamshield_project",
                project_score=round(project_score_hint, 3),
                cyber_score=round(c_score, 3),
                reasons=reasons + ["high_project_score_with_app_ref"],
            )

        return DomainRoutingDecision(
            domain="general_or_unknown",
            project_score=round(p_score, 3),
            cyber_score=round(c_score, 3),
            reasons=reasons + ["no_domain_signal"],
        )
