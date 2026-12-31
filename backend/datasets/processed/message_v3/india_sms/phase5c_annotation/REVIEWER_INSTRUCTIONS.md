# ScamShield AI — Message Detection V3 (Phase 5C)
# Human Reviewer Instruction Guide

**Applies to:** Independent dual annotation of the 780-row Phase 5C uncertain review queue (`reviewer_a_annotation.xlsx` / `.csv` and `reviewer_b_annotation.xlsx` / `.csv`)  
**Taxonomy Version:** `phase5c_annotation_v1` ([annotation_taxonomy_v1.json](annotation_taxonomy_v1.json))  
**Target Agreement:** Cohen's $\kappa \ge 0.85$ across independent reviewers (computed only after both files are submitted)

---

## 1. Golden Rules (Read Before Starting)

1. **Annotate independently (blind review).** Do NOT discuss messages with the other reviewer or look at the other reviewer's file until both files are submitted. Raw dataset `spam`/`ham` labels are intentionally hidden to prevent bias.
2. **Never visit, open, or resolve any URL.** Rely strictly on the anonymized message text and structural tokens (see Section 5).
3. **Never assume raw spam = scam.** Unsolicited marketing messages (ads, offers, sales) are annoying, *not* automatically fraud.
4. **Never assume official-sounding keywords = safe OR dangerous.** Words like `OTP`, `KYC`, `Rs`, `UPI`, `blocked`, `refund`, `urgent`, or `delivery` appear in both real alerts and scams. **Judge the action requested and deceptive intent, not isolated keywords.**
5. **Never guess or invent missing context.** If you cannot tell whether a message is fraudulent or benign without knowing the sender header, actual URL destination, or missing thread context, label it **`uncertain`**.
6. **Never use message length as a cue.** Real alerts and legitimate promos can be long; real phishing lures can be short.
7. **Complete every required field** on every row you mark `completed`: `reviewer_id`, `primary_label`, `subcategory`, `reason`, `evidence_confidence`, and `review_status`.

---

## 2. Quick Decision Flow

```mermaid
flowchart TD
    A["Read anonymized message carefully"] --> B{"Is there enough context to judge intent without guessing?"}
    B -- No --> U["Label: uncertain<br/>Subcategory: Insufficient evidence / ambiguous"]
    B -- Yes --> C{"Does it deceive, impersonate, coerce urgent unsafe action, or ask for credentials / money / APK / remote access / suspicious task?"}
    C -- Yes --> S["Label: scam (1)<br/>Pick 1 of 8 scam subcategories"]
    C -- No --> D{"Is it clearly a non-deceptive advisory, OTP notice, bank/delivery/job update, personal message, or clearly identified legitimate brand promotion?"}
    D -- Yes --> L["Label: legitimate (0)<br/>Pick 1 of 8 legitimate categories"]
    D -- "Unsure / unverified sender or shortlink" --> U
```

---

## 3. Label & Subcategory Reference

### A. Primary Labels
| Primary Label | Binary | Meaning |
|---|---|---|
| **`scam`** | `1` | Clear deceptive lure, impersonation, urgency-coerced unsafe action, credential/OTP/PIN/CVV theft, malicious URL/APK, advance fee, fake job/task, or investment fraud. |
| **`legitimate`** | `0` | Genuine, non-deceptive notification, advisory, personal/work message, or ordinary non-fraudulent brand/telecom/retail promotion with no fraudulent ask. |
| **`uncertain`** | *(null)* | Insufficient evidence from anonymized text alone to reliably classify as `scam` or `legitimate` (unverified sender, ambiguous promo/link, truncated text, unclear group context). |

### B. Scam Subcategories *(required when `primary_label = scam`)*
- `UPI/payment fraud`
- `OTP theft`
- `KYC/bank impersonation`
- `Investment fraud`
- `Job/task fraud`
- `Malicious URL/APK`
- `Government impersonation`
- `Other confirmed fraud`

### C. Legitimate Categories *(required when `primary_label = legitimate`)*
- `Telecom promotions`
- `Retail promotions`
- `Bank notifications`
- `OTP notifications`
- `Delivery updates`
- `Government advisories`
- `Employment notifications`
- `Personal messages`

### D. Uncertain Subcategory *(when `primary_label = uncertain`)*
- `Insufficient evidence / ambiguous` *(or leave blank)*

---

## 4. How to Distinguish Each Message Type

### 4.1 Genuine Scams vs. Ordinary Promotional Messages
*(Telecom, retail, e-commerce, loan, and gaming/contest messages)*

| Signal | Likely **Genuine Scam (`scam`)** | Ordinary **Promotion (`legitimate`)** | Label **`uncertain`** When… |
|---|---|---|---|
| **Core ask** | Demands deposit/fee to unlock a job, prize, or refund; steals credentials/OTP/PIN; pushes `.apk` or WhatsApp/Telegram contact for easy money | Advertises a sale, discount, recharge pack, OTT bundle, coupon, or product launch with normal T&C | Real-money gaming/rummy bonuses, aggressive loan/credit offers, or prize quizzes where sender legitimacy cannot be checked from text alone |
| **Impersonation & realism** | Claims famous brand is *"urgently recruiting"* with unrealistic daily pay (`Rs 1,000–7,000/day`); threatens account freeze for skipping an offer | Consistent brand product messaging (e.g., data pack validity, B1G1 eyewear sale, seasonal discount, store address) | Generic `"Congrats! Pre-approved Rs 50,000 loan! Click <URL_HTTP>"` — could be bulk marketing **or** advance-fee/phishing loan lure |
| **Contact channel** | Redirects to personal WhatsApp/Telegram (`wa.me`, personal `<PHONE>`) or random shortener for job/prize/KYC | Directs to known app/store, official toll-free/USSD (`*121#`), or clearly branded self-care channel | Contains only `<URL_SHORT>` or `<URL_HTTP>` with aggressive urgency and no verifiable sender identity |
| **Deceptive bait** | *"No interview, no investment, guaranteed daily income"*; *"You won a car/lottery — pay fee to claim"* | Clear commercial terms (`TnC apply`, pack price, validity, discount %) | *"Win cash / welcome bonus on first deposit"* or paid SMS quiz (`Reply A/B @ Rs 5/Ans`) — mark **`uncertain`** unless clear deception is present |

> **Policy Note on Promotions:** Do **not** automatically mark every promotion as `legitimate` *or* every promotion as `scam`. Label an ordinary, clearly non-deceptive retail or telecom promotion (`Buy 1 Get 1`, seasonal discount, `Rs 239 unlimited 5G recharge`) as `legitimate` (`Retail promotions` / `Telecom promotions`) **only** when the message itself shows no deceptive bait, off-platform contact coercion, or credential/fee ask. If a **masked URL**, **third-party loan offer**, **credit-card broker**, **real-money gaming/rummy bonus**, or **paid SMS contest** lacks sender/domain evidence to confirm legitimacy vs. deception, keep it **`uncertain`**.

---

### 4.2 Genuine Bank / UPI Alerts vs. KYC & Payment Fraud

| Signal | **Genuine Bank Notification (`legitimate`)** | **KYC / Bank / UPI Scam (`scam`)** |
|---|---|---|
| **Purpose** | Informs you of a completed event: debit, credit, salary, failed-payment reversal, bill due, statement ready, or security warning | Pressures you to act immediately to *prevent* blocking/suspension or to *approve/scan* something to **receive** money |
| **Credentials / PIN** | Never asks you to enter UPI PIN to receive funds, share CVV/OTP/password, or click a shortlink to "verify" | Asks for OTP, ATM PIN, CVV, netbanking login, UPI PIN/collect approval for a refund, or remote-access app (`AnyDesk`/`TeamViewer`) |
| **Safety wording** | Often adds *"If not done by you, call the official number on the back of your card"* or *"Do not share OTP"* | Creates panic (*"Account/SIM/PAN blocked in 2 hours!"*, *"Electricity cut tonight!"*) + forces immediate click on `<URL_SHORT>` / `<URL_HTTP>` / `<URL_APK>` |
| **Links** | Either no link, or directs you to use the official app | Pushes shortened/IP/APK/unverified HTTP links asking for login or KYC upload |

*Because anonymization masks sender headers and real domains, if a bank, loan, or recharge alert looks mostly normal but directs you to click `<URL_SHORT>` or `<URL_HTTP>` without enough text evidence to rule out spoofing, choose **`uncertain`** rather than guessing.*

---

### 4.3 Genuine OTP Notifications vs. OTP Theft

| Signal | **Genuine OTP Notification (`legitimate`)** | **OTP Theft / Account Takeover (`scam`)** |
|---|---|---|
| **Message direction** | Automated one-way delivery: `"<OTP> is your OTP to login to <App>. Valid for 10 mins. Do not share with anyone."` | Asks *you* to read back, forward, type on a link, or share an OTP/6-digit code with a caller, buyer, or "support agent" |
| **Urgency / pretext** | Neutral expiration timer (`valid for 10/15 mins`), no threat | Pretext to hijack: *"Send me the code I accidentally sent you"*, *"Share OTP to cancel debit / confirm refund / vote for my entry"* |
| **Presence of `"OTP"`** | **Completely normal** — real OTPs must **NOT** be labeled `scam` | Scam only when the message *harvests or lures you into sharing* the OTP |

*If an otherwise genuine-looking one-way OTP message includes a masked `<URL_SHORT>` (e.g., `"If this was not you click <URL_SHORT>"`) with no request to share the code, do **NOT** automatically mark it `scam`. Choose `legitimate` (`OTP notifications`) if clearly standard automated wording, or **`uncertain`** if missing sender/domain context leaves genuine spoofing doubt.*

---

### 4.4 Delivery Updates & Government Advisories vs. Impersonation

| Type | **`legitimate`** | **`scam`** |
|---|---|---|
| **Delivery / courier / tickets** | Neutral status: order shipped, out for delivery, delivered, e-invoice ready, M-ticket booked, pickup rescheduled (`AWB:<ORDER_ID>`) | Demands urgent customs/redelivery fee via `<URL_SHORT>`, asks for card/CVV to unlock parcel, or claims fake address issue with phishing link |
| **Government / regulator advisories** | Awareness alerts warning **against** fraud (e.g., CERT-In bot-removal advice, RBI *"Do not click unknown links"*, UIDAI official info, DoT/TRAI fake-call warnings, helpline `1930`) | **Threatens** arrest, legal action, SIM/Aadhaar/PAN disconnection, unpaid e-challan, or fake tax refund **with a payment/APK/shortlink demand** |

> **Important Trap:** Messages mentioning `"fake jobs"`, `"SIM will be blocked"`, `"cashback links"`, or `"bot removal"` can be **legitimate government/telco awareness warnings**. Read whether the message is *warning you not to fall for a scam* (`legitimate` → `Government advisories`) vs. *trying to scare you into clicking/paying* (`scam` → `Government impersonation` / `KYC/bank impersonation`).

---

### 4.5 Ambiguous / Insufficient-Evidence Messages (`uncertain`)

Use **`uncertain`** (`Insufficient evidence / ambiguous`) when **any** of the following apply:
1. **Unverifiable sender + generic link:** e.g., `"Click <URL_SHORT> to share feedback"` or `"Check your balance by clicking <URL_SHORT>"` where the real domain/header is masked and phishing vs. genuine telecom cannot be confirmed from text alone.
2. **Investment & WhatsApp stock-tip messages:** **A stock-tip message, market commentary, or WhatsApp investing-group update alone is NOT proof of fraud.** Label it **`uncertain`** (`Insufficient evidence / ambiguous`) unless clear fraudulent intent is directly visible inside that single message (e.g., guaranteed-return deposit demand, advance/unlock fee, credential ask, or explicit impersonation lure). Never infer surrounding group history that is not present in the row.
3. **Aggressive commercial spam in a gray zone:** e.g., third-party loan brokers (`pre-approved cash loan`), paid SMS trivia contests, or real-money gaming deposit bonuses without clear evidence of fraud vs. licensed marketing.
4. **Ultra-short / fragment / missing-context text:** e.g., `"At 373"`, `"Call back"`, `"Ok"`, `"null"`, `"Yes now it's working"` (cannot establish scam vs. benign standalone).
5. **Truncated / corrupted text:** residual garbled characters where key intent words are missing.
6. **Workplace/training links with unknown sender:** e.g., `"Administrator assigned 1 course, click <URL_HTTPS>"` with no way to verify the employer.

---

## 5. Reading Anonymization Tokens

All personal data and raw URLs were replaced before review so you can inspect patterns safely:

| Token | Meaning | How to Treat It |
|---|---|---|
| `<URL_SHORT>` | Shortened link (e.g., `bit.ly`, `wa.me`, branded short domain) | Higher ambiguity/risk cue *only* if paired with urgency, money, login, or job lures |
| `<URL_HTTPS>` | Full `https://` link | **Not** automatically safe — phishing sites also use HTTPS |
| `<URL_HTTP>` | Unencrypted `http://` link | Slightly weaker security hygiene; still judge intent + context |
| `<URL_APK>` | Link ending in `.apk` | Strong malicious-app cue unless clearly an official verified source |
| `<URL_IP>` | Raw IP-address link | Strong phishing/suspicious-link cue |
| `<PHONE>` | Masked mobile/phone number | Neutral alone; suspicious if tied to fake job/KYC/emergency callback |
| `<EMAIL>` | Masked email address | Neutral alone |
| `<ORDER_ID>` / `<ACCT>` | Masked courier AWB, order ID, or long numeric ID | Typical in transactional/delivery/support notices |
| `<OTP>` | Masked 4–8 digit verification code | Normal in real OTP notifications; judge whether message *asks you to share it* |
| `<NAME>` | Masked personal name | Neutral privacy mask |
| `<HANDLE>` | Masked `@username` handle | Context-dependent (legit support vs. social/Telegram scam) |

> **Missing Sender & Masked Domain Rule:** All URL tokens hide the original domain and SMS sender IDs are absent from this dataset. Whenever your `scam` vs. `legitimate` decision depends on *knowing whether the link or sender is genuinely official*—and the message wording itself does not resolve intent—label the row **`uncertain`**.

---

## 6. Worked Calibration Examples

*(Illustrative anonymized patterns modeled on Phase 5A/5B edge cases — **do NOT copy blindly**; read each real row individually.)*

| Example Message (Anonymized) | Primary Label | Subcategory | Confidence | Why |
|---|---|---|---|---|
| *"Beware of fake calls claiming that your registered mobile number will be blocked. Report at `<URL_HTTPS>` - Dept of Telecom"* | `legitimate` | `Government advisories` | `high` | Official anti-scam warning, **not** threatening the user or asking for OTP/money |
| *"`<OTP>` is your OTP to login into `<App>`. Valid for 15 mins. Do not share with anyone."* | `legitimate` | `OTP notifications` | `high` | Standard one-way OTP delivery with explicit safety warning |
| *"Delivered: Your order `<ORDER_ID>` was delivered today."* | `legitimate` | `Delivery updates` | `high` | Neutral completed delivery notice, no fee or credential ask |
| *"Dear, `<Brand>` urgently recruiting for part-time jobs, earn Rs 1000-3000/day, click joining: `<URL_SHORT>`"* | `scam` | `Job/task fraud` | `high` | Classic unrealistic daily-pay job lure using impersonation and off-platform link |
| *"Your KYC is expired and account will be blocked tonight. Update PAN now at `<URL_SHORT>` or share OTP."* | `scam` | `KYC/bank impersonation` | `high` | Coerced urgency + unverified link + credential ask |
| *"Install electricity_bill.apk `<URL_APK>` immediately or power will be disconnected."* | `scam` | `Malicious URL/APK` | `high` | Threat + sideloaded APK request |
| *"Add my assistant `<NAME>`'s WhatsApp for daily stock buy/sell updates."* | `uncertain` | `Insufficient evidence / ambiguous` | `low` | A stock-tip or WhatsApp group pointer alone is NOT proof of fraud without deceptive guarantee, fee demand, or credential ask |
| *"Deposit Rs 10,000 today into our VIP pool for guaranteed 5x return in 7 days — pay Rs 1,500 unlock fee to withdraw."* | `scam` | `Investment fraud` | `high` | Explicit guaranteed-return deposit and advance/unlock fee inside the message |
| *"Congrats! Pre-qualified cash loan up to Rs 50,000, no paperwork! Click `<URL_HTTP>`"* | `uncertain` | `Insufficient evidence / ambiguous` | `low` | Bulk lender marketing vs. advance-fee loan scam cannot be verified without sender/domain |
| *"Rs 5500 welcome bonus in your Rummy account on first deposit. Click `<URL_SHORT>`"* | `uncertain` | `Insufficient evidence / ambiguous` | `medium` | Aggressive real-money gaming promotion; not classic credential phishing without deceptive pretext |
| *"Hi! Check your balance by a single click `<URL_SHORT>`"* | `uncertain` | `Insufficient evidence / ambiguous` | `low` | Masked shortlink + missing sender header; cannot tell real telco vs. spoofed SMS |
| *"At 373"* / *"Good morning, investors"* | `uncertain` | `Insufficient evidence / ambiguous` | `low` | Insufficient standalone context to judge intent |

---

## 7. Filling Out the Workbook (`Annotations` Sheet)

For every row:
1. **`reviewer_id`**: Use one consistent unique ID across the **entire file** (e.g., `REV_01` for Reviewer A, `REV_02` for Reviewer B). *The reconciliation tool rejects files that share the same `reviewer_id`.*
2. **`primary_label`**: Select from dropdown (`scam`, `legitimate`, or `uncertain`).
3. **`subcategory`**: Select a matching subcategory from Section 3. *(Workbook note: Excel displays all 17 subcategories in one combined dropdown list; verify that `scam` rows use one of the 8 scam subcategories, `legitimate` rows use one of the 8 legitimate categories, and `uncertain` rows use `Insufficient evidence / ambiguous` or blank. Mismatches are rejected by `reconcile_dual_annotations.py`.)*
4. **`reason`**: Write one concise sentence naming the **observable evidence** in the message (e.g., `"Requests off-platform WhatsApp contact for Rs 1000-3000/day task job"` or `"Neutral OTP notice with do-not-share warning"`).
5. **`evidence_confidence`**:
   - **`high`**: Unambiguous intent visible directly in the text.
   - **`medium`**: Strong cues, but minor missing context (e.g., masked link/sender).
   - **`low`**: Ambiguous, borderline, or truncated text (most `low` rows should be `uncertain`).
6. **`review_status`**: Change from `pending` to **`completed`** when finished (use `skipped_unclear` only if unreadable/corrupted).

---

## 8. Submission, Agreement Check & Adjudication

1. Save your completed file (`reviewer_a_annotation.xlsx`/`.csv` and `reviewer_b_annotation.xlsx`/`.csv`) **without** renaming `source_record_id` or deleting rows.
2. Run the reconciliation tool:
   ```powershell
   python backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconcile_dual_annotations.py `
     --reviewer-a <completed_reviewer_a.xlsx_or_csv> `
     --reviewer-b <completed_reviewer_b.xlsx_or_csv> `
     --reference backend/datasets/processed/message_v3/india_sms/phase5c_annotation/phase5b_reference_lookup.csv `
     --output-dir backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconciled_output
   ```
3. **Output handling:**
   - **`reconciled_consensus.csv`**: Records where both reviewers agreed on `primary_label`.
   - **`adjudication_queue.csv`**: **All disagreements** (`scam` vs `legitimate`, or binary vs `uncertain`) quarantined automatically for a **3rd adjudicator**.
   - **`annotation_agreement_report.json`**: Reports 3-class Cohen's $\kappa$, binary-only Cohen's $\kappa$, confusion matrix, and subcategory agreement rate.
4. **Adjudication rule:** The 3rd adjudicator reviews `adjudication_queue.csv` (which shows both reviewers' reasoning plus original reference metadata). If reasonable doubt remains even after adjudication, **keep the final label as `uncertain`**—never force it into `scam` or `legitimate`.
