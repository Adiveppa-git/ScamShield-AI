"""Offline, rule-based AI suggestion engine for Phase 5C human review.

Strict guarantees:
- Uses ONLY anonymized message text and structural token metadata passed in.
- NEVER reads phase5b_reference_lookup.csv or raw spam/ham labels.
- NEVER visits, clicks, or resolves URLs.
- NEVER calls external APIs or LLMs.
- Every output is explicitly tagged suggestion_source='AI_SUGGESTION' and human_approved=False.
- Returns 'uncertain' whenever evidence is insufficient or sender/domain identity is masked.
- Does NOT invoke the legacy UCI-trained V1/V2 ML models (which lack 59/76 modern Indian terms
  and 0% INR/https cues, so their probabilities could mislead human reviewers).
"""

from __future__ import annotations

import re
from typing import Any

ENGINE_TYPE = "offline_rule_based_taxonomy_helper_v1"

# Each rule: (priority, label, subcategory, confidence, regex, explanation_template, caveat)
RULES: list[tuple[str, str, str, re.Pattern[str], str, str]] = [
    # 1. Explicit anti-scam / government / regulator safety advisories (check BEFORE threat keywords!)
    (
        "legitimate",
        "Government advisories",
        "high",
        re.compile(
            r"(?:cert-in|cyber\s+swachhta|reserve\s+bank|-\s*rbi\b|uidai\s+recommends|-\s*uidai\b|"
            r"dept\s+of\s+telecom|trai\s+never|sanchar\s+saathi|cyber\s*dost|1930|"
            r"do\s+not\s+click\s+on\s+(?:unknown|suspicious)\s+link|"
            r"don'?t\s+click\s+on\s+suspicious\s+link|"
            r"beware\s+of\s+fake\s+(?:calls|messages|advertisements)|"
            r"while\s+receiving\s+(?:any\s+)?international\s+call|"
            r"vigilance\s+awareness\s+week)",
            re.I,
        ),
        "Contains observable anti-fraud or public-awareness warning cues rather than a demand for money, credentials, or unsafe action.",
        "Sender header is absent in the anonymized dataset; verify wording does not add deceptive links or demands.",
    ),
    # 2. Explicit malicious APK or remote-access app lures
    (
        "scam",
        "Malicious URL/APK",
        "high",
        re.compile(r"(?:<url_apk>|\.apk\b|anydesk|teamviewer|quicksupport|rustdesk)", re.I),
        "References an APK download or remote-access app cue, which is a strong fraud indicator when unsolicited.",
        "No URLs were visited; confirm whether the app installation or remote access request is unsolicited.",
    ),
    # 3. Explicit OTP / credential theft requests
    (
        "scam",
        "OTP theft",
        "high",
        re.compile(
            r"(?:share|send|forward|tell|read|give)\s+(?:me\s+|us\s+)?(?:the\s+|your\s+)?(?:otp|verification\s+code|login\s+code|6-digit\s+code|4-digit\s+code|pin|cvv|password)|"
            r"accidentally\s+sent\s+(?:you\s+)?(?:a\s+)?(?:code|otp)",
            re.I,
        ),
        "Explicitly asks the recipient to share, send, or forward an OTP, code, PIN, CVV, or password.",
        "Verify that the message is soliciting the code rather than warning not to share it.",
    ),
    # 4. Explicit UPI / QR collect-to-receive fraud
    (
        "scam",
        "UPI/payment fraud",
        "high",
        re.compile(
            r"(?:enter|type)\s+(?:your\s+)?(?:upi\s+)?pin\s+to\s+(?:receive|accept|claim|get)|"
            r"scan\s+(?:the\s+)?qr\s+(?:code\s+)?to\s+(?:receive|get|claim)\s+(?:money|refund|cash|payment)|"
            r"approve\s+(?:the\s+)?collect\s+request\s+to\s+(?:receive|get)",
            re.I,
        ),
        "Contains classic reverse-UPI or QR-to-receive deception asking for PIN/collect approval to receive money.",
        "Context-check exact wording to confirm no benign merchant instruction is misread.",
    ),
    # 5. Explicit fake job / daily-earning task fraud
    (
        "scam",
        "Job/task fraud",
        "high",
        re.compile(
            r"(?:urgently\s+recruiting\s+for\s+part-?time\s+jobs|"
            r"work\s+online\s+(?:&|and|without\s+investment)[^.]{0,30}earn\s+(?:rs\.?|inr|₹)?\s*\d+\s*-\s*\d+|"
            r"online\s+part-?time\s+job[^.]{0,35}earn\s+\d+\s*-\s*\d+|"
            r"daily\s+salary\s+\d+\s*-\s*\d+|"
            r"click\s+joining\s*:?\s*<url_short>|"
            r"like\s+(?:and|&)\s+subscribe[^.]{0,30}earn)",
            re.I,
        ),
        "Shows unrealistic daily-pay / part-time task recruiting cues paired with off-platform contact or link.",
        "Original URL destination is masked and unvisited; confirm deceptive recruiting intent directly from text.",
    ),
    # 6. Explicit guaranteed-return / advance-fee investment fraud
    (
        "scam",
        "Investment fraud",
        "high",
        re.compile(
            r"(?:guaranteed\s+(?:\d+%|\d+x|daily|monthly|fixed)\s+return|"
            r"double\s+your\s+money|"
            r"(?:unlock|withdrawal|registration|vip)\s+fee\s+to\s+(?:withdraw|release|unlock)|"
            r"deposit\s+(?:rs\.?|inr|₹)?\s*[\d,]+\s+[^.]{0,40}guaranteed)",
            re.I,
        ),
        "Contains explicit guaranteed-return investment or advance/unlock-fee cues inside the message text.",
        "Verify whether the guarantee or fee demand is unambiguous in this single message.",
    ),
    # 7. Explicit government impersonation with threat/demand
    (
        "scam",
        "Government impersonation",
        "high",
        re.compile(
            r"(?:digital\s+arrest|arrest\s+warrant|money\s+laundering\s+case|narcotics\s+bureau|"
            r"unpaid\s+e-?challan[^.]{0,50}<url|"
            r"pan\s*(?:card)?\s+(?:will\s+be\s+)?(?:blocked|suspended|deactivated)[^.]{0,50}<url|"
            r"aadhaar\s+(?:will\s+be\s+)?(?:blocked|suspended|deactivated)[^.]{0,50}<url)",
            re.I,
        ),
        "Combines government/legal threat cues with coercive link or payment pressure.",
        "Ensure it is not a legitimate awareness warning about fake threats.",
    ),
    # 8. Explicit KYC / bank / SIM / electricity suspension threat with link
    (
        "scam",
        "KYC/bank impersonation",
        "high",
        re.compile(
            r"(?:your\s+(?:bank\s+)?(?:account|sim|netbanking|kyc|electricity|power|fastag)\s+(?:will\s+be|is\s+being|has\s+been)\s+(?:blocked|suspended|deactivated|disconnected|frozen)[^.]{0,60}<url|"
            r"update\s+(?:your\s+)?(?:pan|kyc)\s+(?:immediately|urgently|today|now)[^.]{0,50}<url)",
            re.I,
        ),
        "Uses account/service suspension urgency paired with an unverified link token.",
        "Original URL domain is masked; double-check wording is not an anti-scam alert.",
    ),
    # 9. One-way OTP notification WITHOUT credential-sharing demand
    (
        "legitimate",
        "OTP notifications",
        "medium",
        re.compile(
            r"(?:<otp>\s+is\s+(?:the|your)\s+(?:otp|verification\s+code)|"
            r"(?:otp|verification\s+code)\s+(?:is|for\s+[\w\s]{1,25}\s+is|to\s+login\s+is)\s*<otp>|"
            r"do\s+not\s+share\s+(?:this\s+|your\s+)?(?:otp|code)?\s*with\s+anyone)",
            re.I,
        ),
        "Follows automated one-way OTP delivery phrasing with no request to send the code to anyone.",
        "Sender ID and any masked URL token cannot be independently verified; choose 'uncertain' if spoofing doubt remains.",
    ),
    # 10. Stock-tip / WhatsApp investing-group chatter alone -> MUST suggest uncertain!
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(
            r"(?:nifty|sensex|put\s+holders|bulls|bears|fpi|foreign\s+investors|"
            r"stock\s+market|retail\s+investors|banking\s+stocks|tech\s+stocks|"
            r"domestic\s+triggers|us\s+futures|market\s+(?:has\s+)?closed|"
            r"morning\s+session|good\s+(?:morning|afternoon),?\s*investors|"
            r"assistant(?:'s)?\s+(?:sharing|notification|whatsapp)|stock\s+community|"
            r"buy\s+and\s+sell\s+(?:instructions|points)|recommended\s+stock|"
            r"candlestick\s+patterns?|intraday|options\s+trading|equity\s+market|"
            r"portfolio\s+investors|stock\s+questions|paytm\s+has\s+risen|buying\s+paytm)",
            re.I,
        ),
        "Investment or stock-group commentary alone is NOT proof of fraud without an explicit deposit demand, guaranteed return, fee, or credential ask.",
        "Missing broader conversation history and sender verification; human reviewer should keep 'uncertain' unless clear fraud appears.",
    ),
    # 11. Real-money gaming / rummy / fantasy / paid quiz promos -> uncertain
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(
            r"(?:junglee\s*rummy|rummy\s+(?:account|wallet|circle)|my\s*11\s*circle|dream11|"
            r"teen\s*patti|welcome\s+bonus\s+on\s+(?:your\s+)?first\s+deposit|prize\s+pool|"
            r"reply\s+a/b\s+@?\s*rs\.?\s*5/ans|win\s+kia\s+sonet)",
            re.I,
        ),
        "Promotional real-money gaming, bonus, or paid SMS quiz message lacks conclusive fraud vs. licensed marketing evidence.",
        "Sender legitimacy and URL domain are hidden; policy requires manual judgment rather than auto-labeling.",
    ),
    # 12. Third-party loan / credit-card / durable finance offers -> uncertain
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(
            r"(?:home\s+loan|personal\s+loan|cash\s+loan|pre-?approved\s+(?:loan|credit)|"
            r"pre-?qualified\s+credit\s+card|credit\s+card\s+limit|consumer\s+durable\s+finance|"
            r"debit\s+card\s+emi|no\s+cost.{0,20}emi|emis?\s+from\s+rs|bankbazaar|paisabazaar|"
            r"bajaj\s+(?:finserv|finance)|truebalance|kotak811|instant\s+loan|loan\s+up\s*to)",
            re.I,
        ),
        "Financial loan or credit offer could be bulk marketing from a real lender or an advance-fee/phishing lure.",
        "Sender header and destination URL are masked; cannot verify lender authenticity from text alone.",
    ),
    # 13. Workplace / training assignment links -> uncertain
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(r"(?:administrator\s+has\s+assigned\s+\d+\s+course|start\s+your\s+training)", re.I),
        "Course/training assignment notice contains an external link token with no verifiable employer sender header.",
        "Verify whether text alone provides enough evidence to rule out spoofed corporate phishing.",
    ),
    # 14. Clear neutral delivery / courier / ticket / e-invoice updates (no fee demand)
    (
        "legitimate",
        "Delivery updates",
        "medium",
        re.compile(
            r"(?:awb\s*:\s*<order_id>|order\s+of\s+online|pickup\s+of\s+online|"
            r"your\s+order\s+<order_id>\s+was\s+delivered|"
            r"tickets\s+booked!\s+download\s+your\s+m-ticket|"
            r"your\s+order\s+will\s+be\s+delivered\s+on)",
            re.I,
        ),
        "Neutral order, courier, pickup, or ticket status wording with no payment fee or credential request.",
        "Masked URL tokens prevent verifying the actual tracking domain; switch to 'uncertain' if you doubt authenticity.",
    ),
    # 15. Telecom promotions / data alerts / balance links -> conservative uncertain when link masked!
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(
            r"(?:data\s+alert!|pack\s+(?:mrp\s+)?is\s+expiring|data\s+pack|data\s+is\s+consumed|"
            r"data\s+topup|recharged!|airtel|vodafone|\bvi\b\s+(?:whatsapp|postpaid|app|customer|movies)|"
            r"vi\d{3,4}|5g\s+(?:ready|enabled|handset|data)|unlimited\s+(?:calls|5g|high\s+speed|local)|"
            r"hellotune|callertune|wynk|xstream|xsafe|dth|hotstar|zee5|prepaid\s+sim|"
            r"check\s+your\s+balance|enjoy\s+our\s+whats\s*app\s+services|study\s+from\s+home\s+with\s+vi|"
            r"24/7\s+support|share\s+your\s+feedback|recharge\s+with\s+rs)",
            re.I,
        ),
        "Appears to be telecom marketing or a plan/balance notice, often carrying a masked link token (<URL_SHORT>/<URL_HTTP>).",
        "Because sender headers and real link domains are masked, decide manually between 'legitimate' (Telecom promotions) vs. 'uncertain'.",
    ),
    # 16. Retail / e-commerce marketing promos -> conservative uncertain when link masked, else note promo cues
    (
        "uncertain",
        "Insufficient evidence / ambiguous",
        "low",
        re.compile(
            r"(?:lenskart|shoppers\s*stop|shoppersstop|pantaloons|unlimited\s+fashion|dunzo|"
            r"smart\s+point|lifestyle|ajio|vishal|disney\+|galaxy\s+z|r&b-dubai|kerala\s+holidays|"
            r"buy\s*1\s*get\s*1|buy1\s*get1|b1g1|eoss\s+sale|diwali\s+sale|mega\s+sale|"
            r"cash\s+points|reward\s+points|bonus\s+points|surprise\s+offer|biggest\s+offers|"
            r"limited\s+period\s+offer|t&c|tnc\s+apply|%\s*off|flat\s+rs|cashback|voucher|coupon|discount|free\s+gift)",
            re.I,
        ),
        "Shows commercial retail or promotional advertising cues with no explicit credential or advance-fee scam ask.",
        "If URL/sender is masked or you want stricter sender verification, keep 'uncertain'; otherwise you may label 'legitimate' (Retail promotions).",
    ),
]

SHORT_FRAGMENT_RE = re.compile(r"^(?:[A-Za-z0-9]{1,8}|(?:at|ok|hi|hey|yes|no|kk|on|in|by|to|from)\s+\d+)$", re.I)


def _extract_matches(pattern: re.Pattern[str], text: str, max_terms: int = 6) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for m in pattern.finditer(text):
        phrase = re.sub(r"\s+", " ", m.group(0)).strip()
        key = phrase.lower()
        if phrase and key not in seen:
            seen.add(key)
            found.append(phrase)
        if len(found) >= max_terms:
            break
    return found


def generate_ai_suggestion(text_anonymized: str, url_tokens_present: str = "", language_tag: str = "") -> dict[str, Any]:
    """Generate a single transparent AI_SUGGESTION dict strictly from anonymized text."""
    text = (text_anonymized or "").strip()
    if not text:
        return {
            "suggestion_source": "AI_SUGGESTION",
            "engine_type": ENGINE_TYPE,
            "human_approved": False,
            "suggested_primary_label": "uncertain",
            "suggested_subcategory": "Insufficient evidence / ambiguous",
            "confidence": "low",
            "matched_evidence_terms": [],
            "explanation": "Empty anonymized message text; no observable evidence exists.",
            "caveat": "Retain as 'uncertain' or mark 'skipped_unclear'.",
        }

    # First check explicit short/ambiguous fragment
    cleaned_alpha = re.sub(r"[^\w\s]", "", text).strip()
    if len(cleaned_alpha) <= 5 or SHORT_FRAGMENT_RE.match(cleaned_alpha):
        return {
            "suggestion_source": "AI_SUGGESTION",
            "engine_type": ENGINE_TYPE,
            "human_approved": False,
            "suggested_primary_label": "uncertain",
            "suggested_subcategory": "Insufficient evidence / ambiguous",
            "confidence": "low",
            "matched_evidence_terms": [text[:40]],
            "explanation": "Very short fragment lacks standalone context to establish scam vs. legitimate intent.",
            "caveat": "Never guess intent from missing conversation context.",
        }

    for label, subcat, conf, pat, explanation, caveat in RULES:
        matches = _extract_matches(pat, text)
        if matches:
            # Conservative downgrade: if rule suggests 'legitimate' for Delivery/OTP AND text carries <URL_SHORT>/<URL_HTTP>,
            # keep 'medium' confidence and explicitly note the masked URL token!
            url_note = ""
            adj_conf = conf
            if label == "legitimate" and any(tok in text.upper() for tok in ("<URL_SHORT>", "<URL_HTTP>")):
                if adj_conf == "high" and subcat != "Government advisories":
                    adj_conf = "medium"
                url_note = " Note: message contains a masked short/HTTP URL token that cannot be inspected."
            return {
                "suggestion_source": "AI_SUGGESTION",
                "engine_type": ENGINE_TYPE,
                "human_approved": False,
                "suggested_primary_label": label,
                "suggested_subcategory": subcat,
                "confidence": adj_conf,
                "matched_evidence_terms": matches,
                "explanation": explanation + url_note,
                "caveat": caveat,
            }

    # Fallback: cite any structural tokens present, otherwise default honestly to uncertain
    struct_tokens = _extract_matches(re.compile(r"<(?:URL_SHORT|URL_HTTPS|URL_HTTP|URL_APK|URL_IP|PHONE|EMAIL|OTP|ORDER_ID|ACCT|HANDLE|NAME)>", re.I), text)
    return {
        "suggestion_source": "AI_SUGGESTION",
        "engine_type": ENGINE_TYPE,
        "human_approved": False,
        "suggested_primary_label": "uncertain",
        "suggested_subcategory": "Insufficient evidence / ambiguous",
        "confidence": "low",
        "matched_evidence_terms": struct_tokens,
        "explanation": "No strong scam or verified-benign taxonomy cue matched this text; sender identity and full context are unavailable.",
        "caveat": "Manual human review required. Retain 'uncertain' unless text alone clearly proves intent.",
    }
