# ScamShield AI — Category Annotation Guidelines (v1)

**Taxonomy File:** `../taxonomy/scam_category_taxonomy_v1.json`  
**Applies To:** `category_annotation_queue.csv`  
**Status:** Ready for independent human review (NO automated category pseudo-labeling permitted)

---

## 1. Core Golden Rules

1. **Read the whole sanitized message — never label from keywords alone.**  
   Mentions of `OTP`, `UPI`, `bank`, `job`, `suspended`, `delivery`, or `call` occur in **both** legitimate transactional alerts and scams.
2. **Do NOT assume legacy binary labels (`spam`, `scam`, `Smishing`) imply a specific scam category.**  
   Legacy Indian Telecom SMS even mislabeled genuine OTPs and CERT-In/RBI advisories as `spam`.
3. **Never open, visit, or resolve URLs.** Use only the sanitized message text and structural tokens (`<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`, `<URL_APK>`, `<URL_IP>`).
4. **Use `UNCERTAIN` honestly when evidence is insufficient.** `UNCERTAIN` is a **review-only state** (never a model training class).
5. **Dual-review independence:** Reviewer A and Reviewer B must work independently without viewing each other's annotations or legacy raw labels. A single human reviewer must **never** be recorded as two independent reviewers.

---

## 2. Allowed Labels

### Confirmed Scam Categories (8)
1. **`OTP_VERIFICATION`** — Lures seeking OTPs, 2FA codes, PINs, or WhatsApp registration codes.
2. **`PAYMENT_UPI`** — Deceptive UPI collect/QR-to-receive/autopay-mandate/advance-transfer scams.
3. **`LOTTERY_PRIZE`** — Fake lottery, lucky-draw, giveaway, or prize claims requiring fees/contact.
4. **`JOB_RECRUITMENT`** — Fake jobs, daily-earning task scams, deposit/registration-fee recruitment.
5. **`BANKING_FINANCIAL`** — Fake loans, investment/crypto schemes, card/CVV/netbanking/tax-refund lures.
6. **`IMPERSONATION`** — Posing as friend/family/CEO/police/cyber-cell/government/tech-support.
7. **`ACCOUNT_SUSPENSION`** — Threats to block/suspend/deactivate bank, SIM, utility, or online accounts.
8. **`OTHER_SCAM`** — Confirmed fraud/malware/APK/phishing outside categories 1–7.

### Non-Scam Categories (2)
9. **`PROMOTIONAL_SPAM`** — Unwanted commercial marketing/ads/coupons selling real products without fraud.
10. **`LEGITIMATE`** — Normal personal/work chat, genuine OTP/bank/UPI/delivery/bill/HR notices, official advisories.

### Review-Only State (Never Trained)
11. **`UNCERTAIN`** — Insufficient context, masked sender/link ambiguity, truncated fragments, or unresolved disputes.

---

## 3. Multi-Intent & Primary-Category Precedence

When a single confirmed scam message contains **multiple scam intents**, assign **exactly one** `primary_category` using this precedence order and record additional intents in `secondary_category`:

1. `OTP_VERIFICATION` *(highest immediate credential-theft risk)*
2. `PAYMENT_UPI`
3. `ACCOUNT_SUSPENSION`
4. `BANKING_FINANCIAL`
5. `IMPERSONATION`
6. `JOB_RECRUITMENT`
7. `LOTTERY_PRIZE`
8. `OTHER_SCAM`

*Example:* `"Your bank account will be suspended tonight. Reply with the OTP to keep it active."`  
→ `primary_category = OTP_VERIFICATION`, `secondary_category = ACCOUNT_SUSPENSION`.

*(Precedence applies ONLY to confirmed scams — a legitimate OTP alert from a bank is `LEGITIMATE`.)*

---

## 4. Required Annotation Fields & Review Statuses

- **`confidence`:** `high` | `medium` | `low`
- **`reviewer_id`:** Unique ID per human reviewer (e.g., `REV_01`, `REV_02`)
- **`evidence_reason`:** Brief factual justification citing observable text cues (required for every `reviewed` row)
- **`review_status`:**
  - `pending` — not yet reviewed
  - `reviewed` — completed by reviewer with valid label & evidence
  - `disagreement` — dual-review mismatch awaiting 3rd adjudicator
  - `quarantined` — malformed, truncated, unparseable, or policy-blocked
