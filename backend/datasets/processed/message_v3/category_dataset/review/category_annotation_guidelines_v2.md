# ScamShield AI — Category Annotation Guidelines (v2 — Finalized)

**Authoritative Taxonomy:** `../taxonomy/scam_category_taxonomy_v2.json` *(preserves v1 intact at `../taxonomy/scam_category_taxonomy_v1.json`)*  
**Applies To:** `category_annotation_queue.csv` (`7,147` pending real deduplicated records — zero auto-assigned labels)  
**Status:** Finalized taxonomy ready for independent human dual annotation

---

## 1. Core Annotation Rules

1. **Judge by primary fraudulent objective — never by isolated keywords.**  
   Words like `OTP`, `UPI`, `bank`, `job`, `suspended`, `delivery`, `urgent`, and `call` appear in **both** legitimate transactional SMS and scams.
2. **Never convert legacy binary labels (`spam`/`scam`/`Smishing`) automatically** into specific scam categories.
3. **Never visit, click, or resolve URLs.** Rely solely on `sanitized_message` and placeholders (`<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`, `<URL_APK>`, `<URL_IP>`, `<PHONE>`, `<OTP>`, `<UPI_ID>`, `<CARD>`, `<GOV_ID>`, `<ACCT>`, `<NAME>`).
4. **Use `UNCERTAIN` honestly** whenever sender identity or link destination cannot be determined from the sanitized text. `UNCERTAIN` is **review-only** (never trained).
5. **Independent dual review:** Reviewer A and Reviewer B must annotate blindly with distinct `reviewer_id`s. One person must never act as two independent reviewers.

---

## 2. Finalized Classes (`10` Training Classes + `1` Review-Only State)

### Confirmed Scam Categories (`8`)
1. `OTP_VERIFICATION` *(precedence rank 1)* — Requests/coerces sharing or entering OTP/2FA/registration code.
2. `PAYMENT_UPI` *(rank 2)* — UPI collect, QR-to-receive, autopay mandate, or direct payment-PIN/transfer lure.
3. `ACCOUNT_SUSPENSION` *(rank 3)* — Coercive threat to block/freeze/disconnect bank, SIM, utility, or online account.
4. `BANKING_FINANCIAL` *(rank 4)* — Card/CVV/netbanking/KYC harvest, fake loans, guaranteed investment/crypto returns, fake tax refunds.
5. `IMPERSONATION` *(rank 5)* — Friend/relative/executive emergency plea, authority/police/cyber-cell/digital-arrest intimidation, or fake support remote-access lure.
6. `JOB_RECRUITMENT` *(rank 6)* — Unrealistic daily-pay tasks, WhatsApp/Telegram instant-hire funnel, or upfront job fee/deposit.
7. `LOTTERY_PRIZE` *(rank 7)* — False claim of already winning a lottery, lucky draw, giveaway, or prize needing fee/contact.
8. `OTHER_SCAM` *(rank 8)* — Residual confirmed scam (e.g., standalone `.apk` lure, generic phishing, romance/parcel-fee scam) not matching 1–7.

### Non-Scam Categories (`2`)
9. `PROMOTIONAL_SPAM` — Unwanted commercial ads/sales/coupons selling real products without fraud.
10. `LEGITIMATE` — Personal/work/academic chat, genuine OTP/bank/UPI/delivery/bill/HR notices, official safety advisories.

### Review-Only State (`1`)
11. `UNCERTAIN` — Insufficient context, ambiguous masked link, truncated fragment, or unresolved disagreement (**never trained**).

---

## 3. Confusing Boundary Quick-Reference

| Confusing Pair | Decisive Question |
|---|---|
| `OTP_VERIFICATION` vs `BANKING_FINANCIAL` | Does it ask for an OTP/2FA/verification code? → **`OTP_VERIFICATION`** (even if bank pretext). Card/CVV/loan/investment only? → **`BANKING_FINANCIAL`**. |
| `PAYMENT_UPI` vs `BANKING_FINANCIAL` | Does it use UPI/QR/collect/mandate/payment PIN? → **`PAYMENT_UPI`**. Traditional card/loan/investment/netbanking? → **`BANKING_FINANCIAL`**. |
| `LOTTERY_PRIZE` vs `PROMOTIONAL_SPAM` | Claims you already won a prize/draw? → **`LOTTERY_PRIZE`**. Normal discount/sale/coupon? → **`PROMOTIONAL_SPAM`**. |
| `JOB_RECRUITMENT` vs `LEGITIMATE` | Unrealistic daily pay, instant WhatsApp funnel, or upfront fee? → **`JOB_RECRUITMENT`**. Normal interview/HR notice with no fee? → **`LEGITIMATE`**. |
| `IMPERSONATION` vs `ACCOUNT_SUSPENSION` | Core pressure is imminent block/freeze/disconnect? → **`ACCOUNT_SUSPENSION`**. Core tactic is spoofed person/authority/support? → **`IMPERSONATION`**. |
| `PROMOTIONAL_SPAM` vs `LEGITIMATE` | Unsolicited commercial marketing/ad? → **`PROMOTIONAL_SPAM`**. Personal chat, transactional alert, or safety advisory? → **`LEGITIMATE`**. |
| `OTHER_SCAM` vs Categories 1–7 | Only choose **`OTHER_SCAM`** after confirming **none** of 1–7 fit. |

---

## 4. Multi-Intent Rules & Worked Cases

- Assign **one** `primary_category` using precedence ranks `1 → 8` (scams only).
- **Never discard secondary intents:** record all additional confirmed scam intents in `secondary_category` (comma-separated).
- `evidence_reason` must justify **both** primary and secondary labels.
- Unresolved ambiguity → `UNCERTAIN`.

| Multi-Intent Scenario | `primary_category` | `secondary_category` |
|---|---|---|
| Fake bank employee requesting OTP | `OTP_VERIFICATION` | `IMPERSONATION,BANKING_FINANCIAL` |
| Fake job recruiter demanding UPI registration fee | `PAYMENT_UPI` | `JOB_RECRUITMENT` |
| Fake prize notice asking UPI claim fee | `PAYMENT_UPI` | `LOTTERY_PRIZE` |
| Impersonated bank alert threatening account suspension | `ACCOUNT_SUSPENSION` | `IMPERSONATION,BANKING_FINANCIAL` |

---

## 5. Confidence, Quarantine & Inter-Annotator Agreement

- **Confidence:** `high` (unambiguous cues) · `medium` (clear objective, minor ambiguity) · `low` (borderline — prefer `UNCERTAIN` if evidence is weak).
- **Statuses:** `pending` · `reviewed` · `disagreement` · `quarantined`.
- **Quarantine:** malformed/truncated/media artifacts, conflicting legacy duplicate polarity, detected residual PII, or out-of-scope unreadable scripts.
- **Disagreements:** mismatch → `disagreement` → 3rd independent adjudicator → unresolved becomes `UNCERTAIN`.
- **Cohen's $\kappa$:** compute **only** on genuinely independent dual-reviewed overlap (`n ≥ 50` pilot, `n ≥ 200` release, target `κ ≥ 0.85`). Report 10-class + `UNCERTAIN` $\kappa$, binary scam vs. non-scam $\kappa$, exact `n`, and disagreement count. Never invent agreement statistics.
