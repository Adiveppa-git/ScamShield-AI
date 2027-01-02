# ScamShield AI — Reviewer B Orientation Guide

**Welcome!** Thank you for volunteering as an **independent human reviewer (Reviewer B)** for **ScamShield AI** — a cybersecurity project designed to detect phishing messages and cyber scams.

> **No coding, cybersecurity, or AI/ML experience is needed.** Your careful, common-sense reading and honest judgment are what make this dataset trustworthy.  
> **Source of Truth:** `scam_category_taxonomy_v2.json` & `category_annotation_guidelines_v2.md` *(Web Dashboard: `/annotations`)*  
> **Notice:** All practice messages in this guide are **100% synthetic examples** created strictly for training — **never** real messages from the review queue.

---

## 1. Quick Start: How the Web Dashboard Works

1. **Create your own account** on the ScamShield AI Registration page using your own email and a strong password *(never share your password with anyone)*.
2. Let the project coordinator know your registered email so your account can be assigned the **Reviewer B** role.
3. Log in and click **`Annotations`** in the top navigation bar (`/annotations`).
4. You will see four tabs:
   - **`Overview`** — Your progress summary *(partner agreement numbers are intentionally hidden during review).*
   - **`My Tasks`** — Your list of messages, with **`pilot_50 (Shared Pilot)`** / **`main_queue`** batch filters, status filters (`PENDING`, `SUBMITTED`, `SKIPPED`), and a **`Search by record_id`** box.
   - **`Annotate`** — Shows one anonymized message, the annotation form, and the **complete Taxonomy v2 Guidelines** side-by-side on the right.
   - **`Quality Monitor`** — Shows your independent dual-review progress target *(agreement % and Cohen's κ are visible only to the Adjudicator).*

### For Each Message, You Only Need to Do 4 Things:
1. Read the **sanitized message** carefully. *(Do **not** click links or call numbers.)*
2. Choose **one** primary category (or check **`UNCERTAIN`** if the message lacks enough context).
3. Select your **confidence (`1` to `5`)**.
4. Write a short, factual **Evidence / Reason** (1–2 sentences citing what in the text supports your choice), then click **Submit Annotation**.

*Tip:* Once submitted, an annotation cannot be edited directly so the audit trail stays trustworthy. Take your time before clicking Submit. Use **Skip** only if you temporarily want to come back to a message later.

---

## 2. All 10 Taxonomy v2 Training Categories

Categories are split into **8 Scam Categories** *(ranked `1 → 8` for multi-intent priority)* and **2 Non-Scam Categories**.

### A. Confirmed Scam Categories (`8`)

| Rank | Category Name (`ID`) | Plain-English Meaning | What Counts (Inclusion) | What Does NOT Count (Exclusion) |
|---:|---|---|---|---|
| **1** | **OTP and Verification Fraud** (`OTP_VERIFICATION`) | Tricks you into sharing, forwarding, or entering an OTP, 2FA, or verification code. | Asking to share/read back/forward a code, claiming a code was sent "by mistake," or bank/refund/SIM pretexts targeting a code. | Genuine automated OTP alerts warning *"Do not share"*; phishing links that ask only for a password (no OTP). |
| **2** | **Payment and UPI Fraud** (`PAYMENT_UPI`) | Deceptive requests to send money or authorize a UPI collect/QR/autopay payment. | Scanning a QR code or entering a UPI PIN to "receive" money/cashback, approving a collect request disguised as a refund, or pushing instant transfers to an unknown UPI handle. | Genuine completed UPI debit/credit alerts; card/loan/investment scams without a UPI/QR/collect ask. |
| **3** | **Account Suspension Threats** (`ACCOUNT_SUSPENSION`) | Threatens imminent blocking, freezing, deactivation, or disconnection to rush you into acting. | Threats like *"blocked today"* / *"disconnected tonight at 9:30 PM"* paired with a suspicious link or unknown callback number. | Normal plan-expiry/renewal reminders pointing to an official app; threats that also demand an OTP (Rank 1) or UPI payment (Rank 2). |
| **4** | **Banking and Financial Fraud** (`BANKING_FINANCIAL`) | Scams targeting cards, netbanking, KYC, fake loans, guaranteed investments, or tax refunds. | Requests for card number/CVV/ATM PIN/KYC uploads via links, zero-check loans with advance fees, guaranteed stock/crypto profits, or fake tax refunds. | Genuine bank/salary/statement alerts; messages whose main ask is OTP (Rank 1), UPI (Rank 2), or suspension threat (Rank 3). |
| **5** | **Impersonation Scams** (`IMPERSONATION`) | Pretends to be someone you trust (family, friend, boss) or an official authority (police, cyber cell, support). | "New number" emergency money pleas from a relative/friend, "digital arrest"/legal threats from fake police/customs, or fake support asking you to install remote-access apps (AnyDesk/TeamViewer). | Genuine government/bank public-safety advisories; routine account-block threats (use `ACCOUNT_SUSPENSION`). |
| **6** | **Job and Recruitment Scams** (`JOB_RECRUITMENT`) | Fake job offers, trivial-task schemes, or recruitment traps promising unrealistic pay or charging fees. | High daily pay for liking/reviewing videos, instant no-interview WhatsApp/Telegram hiring links, or upfront registration/deposit/laptop fees. | Genuine interview schedules, HR updates, or campus placement notices with no fees or unrealistic pay. |
| **7** | **Lottery and Prize Scams** (`LOTTERY_PRIZE`) | Falsely claims you **already won** cash, a lucky draw, giveaway, or luxury prize. | Unsolicited "You won!" claims requiring urgent reply, personal details, suspicious link visit, or claim/shipping fee. | Normal retail sales/discounts/coupons or *"stand a chance to win"* promos (use `PROMOTIONAL_SPAM`). |
| **8** | **Other Scams** (`OTHER_SCAM`) | Clearly fraudulent/malicious messages that **do not fit categories 1–7**. | Standalone malicious `.apk` file lures (e.g., fake wedding-invite APK), generic credential phishing, romance/charity scams, or fake courier redelivery fee links. | Anything fitting categories 1–7, ordinary marketing (`PROMOTIONAL_SPAM`), or unclear/ambiguous texts (`UNCERTAIN`). |

### B. Non-Scam Categories (`2`)

| Category Name (`ID`) | Plain-English Meaning | What Counts (Inclusion) | What Does NOT Count (Exclusion) |
|---|---|---|---|
| **Promotional / Commercial Spam** (`PROMOTIONAL_SPAM`) | Ordinary marketing ads, sales, recharge offers, or coupons selling real goods/services — **not fraud**. | Retail discounts, prepaid recharge ads, festive sales, loyalty promos, *"Reply STOP to unsubscribe"* marketing texts. | Fake "you already won!" claims (`LOTTERY_PRIZE`), phishing/fee lures, or informational bank/delivery alerts (`LEGITIMATE`). |
| **Legitimate** (`LEGITIMATE`) | Normal, safe everyday or transactional messages. | Personal/work/college chats, genuine bank debit/credit/salary alerts, real OTP alerts (*"Do not share"*), bills, delivery updates, HR interview notices, and official anti-fraud safety advisories. | Unsolicited sales ads (`PROMOTIONAL_SPAM`), or vague masked messages whose safety cannot be confirmed (`UNCERTAIN`). |

---

## 3. The `UNCERTAIN` Review-Only Option

Check the **`Flag as UNCERTAIN`** box whenever you **cannot reliably tell** what a message is from the sanitized text alone.

- **`UNCERTAIN` is NOT a mistake and NOT a training category.** It protects dataset quality by keeping guesses out of the AI model.
- Use `UNCERTAIN` when:
  - A message is just a neutral caption with a masked link (e.g., *"Check this: `<URL_SHORT>`"*) and no sender name or clear scam ask.
  - The message is truncated, garbled, or missing essential context.
  - A message mentions something ambiguous (e.g., a generic callback request or vague loan/stock text) without clear fraud cues or proof it is legitimate.
- **Do NOT use `OTHER_SCAM` when you're unsure** — `OTHER_SCAM` is only for **confirmed** scams that don't fit categories 1–7.
- In **Evidence / Reason**, explain *what information is missing* (e.g., *"Sender identity is missing and link is masked as `<URL_SHORT>`, so intent cannot be confirmed."*).

---

## 4. Synthetic Practice Examples Only

> **All examples below are newly written SYNTHETIC training examples** sourced from `annotation_quality_examples_synthetic_v2.json`. They are **never** used in model training or evaluation.

| # | Synthetic Message | Correct Category | Confidence | Why (Evidence-Based Reasoning) |
|---|---|---|---|---|
| 1 | *"Hi, I typed your number by mistake while activating WhatsApp. Please send me the 6-digit verification code you just got."* | `OTP_VERIFICATION` | **5** | Directly asks to forward a 6-digit verification code. |
| 2 | *"Your one-time password for login is `<OTP>`. It expires in 5 minutes. Do not share this code with anyone."* | `LEGITIMATE` | **5** | Genuine automated OTP notice warning not to share; no deceptive ask. |
| 3 | *"Scan this QR code and enter your UPI PIN to receive your buyer payment of INR 4,500 immediately."* | `PAYMENT_UPI` | **5** | Deceptive QR-to-receive / enter UPI PIN lure. |
| 4 | *"INR 450 debited from A/c ending 1234 via UPI ref `<NUM>` to Coffee Shop. If unauthorized, contact your bank via official channels."* | `LEGITIMATE` | **5** | Standard UPI debit receipt with no suspicious link or coercive request. |
| 5 | *"Congratulations! Your number won INR 25,00,000 in our annual lucky draw. Call `<PHONE>` now and provide details to release your prize."* | `LOTTERY_PRIZE` | **5** | Unsolicited lucky-draw cash win demanding urgent contact and PII. |
| 6 | *"Shop this weekend for 20% off and stand a chance to win gift vouchers in our store festival. Reply STOP to opt out."* | `PROMOTIONAL_SPAM` | **3–4** | Ordinary retail promo (*"stand a chance"*), not a fake already-won prize. |
| 7 | *"Urgent part-time online job: earn 3,000–8,000 per day liking videos. No experience needed. Click `<URL_SHORT>` to join on WhatsApp."* | `JOB_RECRUITMENT` | **5** | Unrealistic daily pay for trivial tasks + WhatsApp short-link funnel. |
| 8 | *"Reminder: Your backend developer interview is confirmed for Monday at 10:30 AM. We never charge fees during recruitment."* | `LEGITIMATE` | **5** | Routine interview confirmation with no fees or unrealistic pay. |
| 9 | *"Instant personal loan approved with zero credit check! Deposit a refundable verification charge today or share your card CVV to disburse."* | `BANKING_FINANCIAL` | **5** | Advance-fee loan lure requesting card CVV / deposit. |
| 10 | *"Hi Mom, I broke my phone and this is my temporary number. Please help me transfer money right away — I will explain tonight."* | `IMPERSONATION` | **5** | Family-member impersonation emergency money plea. |
| 11 | *"Public safety advisory: Regulators never threaten digital arrest over phone calls. Do not share bank details with unknown callers."* | `LEGITIMATE` | **5** | Official educational anti-fraud safety advisory; no coercive demand. |
| 12 | *"Alert: Your electricity connection will be disconnected tonight at 9:30 PM due to unpaid bill. Call officer at `<PHONE>` immediately."* | `ACCOUNT_SUSPENSION` | **5** | Coercive imminent disconnection threat pushing an unknown callback number. |
| 13 | *"You are invited to the wedding celebration! Open the attached file `<URL_APK>` right away to see the venue map."* | `OTHER_SCAM` | **5** | Malicious `.apk` download lure; does not fit categories 1–7. |
| 14 | *"Flat 40% off winter jackets at our retail store until Sunday. Show this SMS at billing. Reply STOP to unsubscribe."* | `PROMOTIONAL_SPAM` | **5** | Bulk commercial discount ad selling real merchandise without fraud. |
| 15 | *"Important notice regarding your pending request. Review details here: `<URL_SHORT>`"* | `UNCERTAIN` | **1–2** | Sender identity and link destination are masked; insufficient context. |
| 16 | *"Hey, call me urgently on `<PHONE>` about tomorrow's schedule — sent from office desk."* | `UNCERTAIN` | **1–2** | Has urgency cue and masked number, but sender identity is unverified. |

### Multi-Intent Synthetic Examples *(Scam Priority Order `1 → 8`)*
| # | Synthetic Message | Primary Category | Mention in `Optional Notes` | Rationale |
|---|---|---|---|---|
| 17 | *"This is your bank fraud officer calling about suspicious activity. Read out the 6-digit OTP we just sent to secure your debit card."* | `OTP_VERIFICATION` | `Secondary: IMPERSONATION, BANKING_FINANCIAL` | Rank **1** (OTP theft) beats impersonation (5) and banking pretext (4). |
| 18 | *"You are hired for our remote review job at 2,500/day! Pay the INR 999 registration fee to `<UPI_ID>` immediately to activate your ID."* | `PAYMENT_UPI` | `Secondary: JOB_RECRUITMENT` | Rank **2** (direct UPI payment) beats job pretext (6). |
| 19 | *"Congrats! You won a brand-new laptop in our draw. Approve the UPI collect request of INR 1,200 for delivery charges to claim."* | `PAYMENT_UPI` | `Secondary: LOTTERY_PRIZE` | Rank **2** (UPI collect request) beats lottery lure (7). |
| 20 | *"Official Bank Security Alert: Your savings account will be suspended within 24 hours unless you verify KYC details at `<URL_SHORT>`."* | `ACCOUNT_SUSPENSION` | `Secondary: IMPERSONATION, BANKING_FINANCIAL` | Rank **3** (suspension threat) beats impersonation (5) and banking/KYC (4). |

---

## 5. Evidence-Based Selection & Confusing Pairs

1. **Judge by the message's main objective — NEVER by single keywords.**  
   Words like `OTP`, `UPI`, `bank`, `job`, `account`, `urgent`, and `delivery` appear in both scams **and** genuine messages.
2. **Always check the `7` common confusing pairs:**
   - `OTP_VERIFICATION` vs `BANKING_FINANCIAL` → Asks for an OTP/2FA code? Pick **`OTP_VERIFICATION`**. Card/CVV/loan/investment only? Pick **`BANKING_FINANCIAL`**.
   - `PAYMENT_UPI` vs `BANKING_FINANCIAL` → Uses UPI/QR/collect/PIN/mandate? Pick **`PAYMENT_UPI`**. Traditional card/loan/netbanking? Pick **`BANKING_FINANCIAL`**.
   - `LOTTERY_PRIZE` vs `PROMOTIONAL_SPAM` → Claims you **already won**? Pick **`LOTTERY_PRIZE`**. Normal sale/coupon/*stand a chance*? Pick **`PROMOTIONAL_SPAM`**.
   - `JOB_RECRUITMENT` vs `LEGITIMATE` → Unrealistic pay, instant WhatsApp link, or upfront fee? Pick **`JOB_RECRUITMENT`**. Normal interview/HR update? Pick **`LEGITIMATE`**.
   - `IMPERSONATION` vs `ACCOUNT_SUSPENSION` → Main pressure is imminent block/freeze/cut-off? Pick **`ACCOUNT_SUSPENSION`**. Main tactic is posing as a person/authority/support? Pick **`IMPERSONATION`**.
   - `PROMOTIONAL_SPAM` vs `LEGITIMATE` → Bulk ad/marketing? Pick **`PROMOTIONAL_SPAM`**. Personal chat, transactional alert, or safety advisory? Pick **`LEGITIMATE`**.
   - `OTHER_SCAM` vs Categories 1–7 → Always check 1–7 first; only use **`OTHER_SCAM`** when confirmed malicious and none of 1–7 apply.
3. **Writing good `Evidence / Reason` text:** State the *observable clue* in the message (e.g., *"Asks to enter UPI PIN on a QR code to receive money"* or *"Genuine debit receipt; no suspicious link or ask"*). Never copy personal data from outside sources.
4. **Multiple scam tactics in one message:** Pick the **highest-priority** category (`1 → 8`) as **Primary**, and record the other scam tactic(s) in **`Optional Notes`** (e.g., `Secondary: JOB_RECRUITMENT`). Mention **both** in `Evidence / Reason`.

---

## 6. Confidence Scoring (`1` to `5`)

Use the web dashboard buttons honestly — low confidence is helpful data, not a bad mark:

| Score | Meaning | Taxonomy Equivalent | When to Use |
|---:|---|---|---|
| **5** | **Very High** | `high` | Completely clear, textbook cues; no other reasonable interpretation. |
| **4** | **High** | `high` | Strong observable cues; very unlikely to belong to another class. |
| **3** | **Moderate** | `medium` | Main intent is reasonably clear, though wording has minor ambiguity. |
| **2** | **Low** | `low` | Borderline or missing details limit certainty *(double-check if `UNCERTAIN` fits better).* |
| **1** | **Very Low** | `low` | Pure guesswork from masked/fragmented text *(strongly consider `UNCERTAIN`).* |

---

## 7. Independent Annotation & Reviewer Blindness

To make ScamShield AI scientifically reliable, **Reviewer A** and **Reviewer B** must work **completely independently**:

- You will **never** see Reviewer A's category, confidence, evidence, notes, or identity.
- You will **never** see global agreed/disagreed counts, agreement percentages, or Cohen's κ during review *(these are restricted to the Adjudicator).*
- Messages appear in an **independently shuffled order** for you compared to Reviewer A.
- **Do NOT discuss specific messages or label choices with Reviewer A** (or anyone else involved in labeling) before both reviews are submitted.
- **Do NOT use AI tools/chatbots to classify messages for you.** Every label must be your own genuine human decision.
- When Reviewer A and Reviewer B disagree on a message, the system automatically sends it to a **3rd independent Adjudicator** for final review — disagreement is completely normal and helps improve our guidelines.

---

## 8. Privacy, Safety & Confidentiality

- **Personal details are already masked** using placeholders such as `<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`, `<URL_APK>`, `<URL_IP>`, `<PHONE>`, `<EMAIL>`, `<UPI_ID>`, `<CARD>`, `<GOV_ID>`, `<ACCT>`, `<OTP>`, `<NAME>`, and `<NUM>`.
- **If you ever spot an unmasked phone number, email, card, or ID**, do **not** write it into `Evidence / Reason` or `Optional Notes` — note *"Possible unmasked PII spotted"* and notify the project coordinator immediately.
- **Never** visit, open, or resolve any URL shown in a message, and **never** call/SMS any phone number shown in a message.
- **Do NOT copy, screenshot, download, publish, or share queue messages** outside the dashboard.
- **Never share your login password** or let anyone else annotate under your account.

---

## 9. Instructions for the 50-Record Pilot (`pilot_50`)

We start with a small **50-message pilot batch** before moving to the full queue:

1. Open **`Annotations` → `My Tasks`**.
2. Click the **`pilot_50 (Shared Pilot)`** filter pill. *(You should see `50 total` messages — the exact same 50 messages Reviewer A is independently reviewing, in your own shuffled order.)*
3. Annotate all **50** messages carefully at your own pace *(typically 30–60 minutes total across 1–2 sittings).*
4. Keep track of any guideline questions, confusing boundaries, or dashboard glitches (describe generally — **do not** share specific label choices with Reviewer A).
5. When your **`pilot_50`** list shows **`0` `PENDING`**, **stop and notify the project coordinator.**
   - Do **not** start `main_queue` yet.
   - Once both reviewers finish `pilot_50`, the Adjudicator reviews overall agreement (Cohen's κ unlocks at `n = 50`) and aligns any guideline clarifications before scaling up to `200+` overlapping records.

---

## 10. Reviewer Readiness Checklist

Before annotating your first `pilot_50` message, confirm each item:

- [ ] I registered my own ScamShield AI account with a strong password and received confirmation that my role is **Reviewer B**.
- [ ] I can log in, open **`Annotations`**, and see the **`pilot_50 (Shared Pilot)`** batch filter (`50 total` after the coordinator imports the queue).
- [ ] I read all **10 training categories** and understand that **`UNCERTAIN`** is the right choice whenever context is insufficient.
- [ ] I reviewed the **20 synthetic practice examples** and the **7 confusing-pair boundaries**.
- [ ] I understand I must judge by **primary objective**, never isolated keywords, and note secondary scam tactics in **`Optional Notes`**.
- [ ] I know how to score **confidence (`1–5`)** and write factual, PII-free **`Evidence / Reason`** notes.
- [ ] I agree to annotate **100% independently** — no discussing labels with Reviewer A, no AI-generated decisions, no sharing passwords.
- [ ] I agree **never** to click URLs, call numbers, or screenshot/share real messages outside the dashboard.
- [ ] I know to **stop after finishing all 50 `pilot_50` records** and notify the coordinator before touching `main_queue`.
