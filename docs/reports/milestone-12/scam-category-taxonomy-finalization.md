# ScamShield AI — Milestone 12, Task 12.3: Scam Category Taxonomy Finalization Report

**Date:** 2026-12-31  
**Authoritative Taxonomy File:** `backend/datasets/processed/message_v3/category_dataset/taxonomy/scam_category_taxonomy_v2.json`  
**Preserved Previous Version:** `backend/datasets/processed/message_v3/category_dataset/taxonomy/scam_category_taxonomy_v1.json` (SHA-256 `64D93A7B088B0183...`, **unchanged**)  
**Annotation Queue Status:** `7,147` `pending` records — **`0` automatically assigned labels**  
**Status:** Taxonomy & annotation policy finalized; **ready for independent human annotation (not yet ready for model training)**

---

## 1. Final Category Definitions (`10` Training Classes + `1` Review-Only State)

### Confirmed Scam Categories (`8`)

| Rank | Category ID | Core Primary Fraudulent Objective | Required Observable Evidence |
|---:|---|---|---|
| 1 | `OTP_VERIFICATION` | Stealing OTP, 2FA, verification, or registration code | Request/coercion to reveal, forward, reply with, or enter a code |
| 2 | `PAYMENT_UPI` | Deceptive UPI collect, QR-to-receive, autopay mandate, or direct transfer | Instruction to send, approve, scan-to-receive, or enter payment PIN |
| 3 | `ACCOUNT_SUSPENSION` | Coercive threat of imminent account/SIM/utility freeze or disconnection | Suspension/block/cut-off threat paired with urgent external link/callback |
| 4 | `BANKING_FINANCIAL` | Card/CVV/netbanking/KYC harvest, fake loans, guaranteed investments, tax refunds | Deceptive financial credential ask, advance fee, or guaranteed-return claim |
| 5 | `IMPERSONATION` | Posing as friend/family/executive or authority/police/cyber-cell/support | Spoofed identity/emergency/legal threat or fake-support remote-access ask |
| 6 | `JOB_RECRUITMENT` | Fake job/task schemes, instant-hire funnels, or upfront recruitment fees | Unrealistic daily pay, WhatsApp/short-link funnel, or fee/deposit ask |
| 7 | `LOTTERY_PRIZE` | False claim of already winning a lottery, draw, giveaway, or prize | Unsolicited win claim paired with contact, PII, link, or claim-fee ask |
| 8 | `OTHER_SCAM` | Residual confirmed fraud/malware (e.g., standalone `.apk`, generic phishing) | Observable deceptive/malicious ask **and** categories 1–7 ruled out |

### Non-Scam Categories (`2`)

| Category ID | Definition |
|---|---|
| `PROMOTIONAL_SPAM` | Unwanted/bulk commercial marketing, sales, recharge offers, or coupons selling real products with no fraud |
| `LEGITIMATE` | Personal/work/academic chat, genuine OTP/bank/UPI/delivery/bill/HR notifications, and official safety advisories |

### Review-Only State (`1` — Never Trained)

| State ID | Definition |
|---|---|
| `UNCERTAIN` | Insufficient evidence (masked link/sender, truncated fragment, ambiguous chatter, unresolved dispute). **Explicitly excluded from `training_classes`.** |

*(Full inclusion criteria, exclusion criteria, positive/negative/borderline examples, common mistakes, and distinctions for all 11 entries live inside `scam_category_taxonomy_v2.json`.)*

---

## 2. Category Boundary Decisions (All 7 Confusing Pairs)

| Confusing Pair | Decisive Boundary Rule (Primary Objective, Not Keywords) |
|---|---|
| `OTP_VERIFICATION` vs `BANKING_FINANCIAL` | Requests OTP/2FA/verification code (even under bank pretext) → **`OTP_VERIFICATION`** (+ secondary `BANKING_FINANCIAL`). Requests card/CVV/KYC/loan/investment without OTP → **`BANKING_FINANCIAL`**. |
| `PAYMENT_UPI` vs `BANKING_FINANCIAL` | Core action is UPI/QR-to-receive/collect/mandate/payment PIN → **`PAYMENT_UPI`**. Traditional card/loan/investment/tax/netbanking lure without UPI/QR ask → **`BANKING_FINANCIAL`**. |
| `LOTTERY_PRIZE` vs `PROMOTIONAL_SPAM` | Fabricates an *already-won* prize/draw → **`LOTTERY_PRIZE`**. Normal retail discount, coupon, or "stand a chance" promo → **`PROMOTIONAL_SPAM`**. |
| `JOB_RECRUITMENT` vs `LEGITIMATE` | Unrealistic daily pay, instant WhatsApp/short-link funnel, or upfront fee/deposit → **`JOB_RECRUITMENT`**. Routine interview/HR update with no fee/deception → **`LEGITIMATE`**. |
| `IMPERSONATION` vs `ACCOUNT_SUSPENSION` | Core pressure is imminent freeze/block/disconnection → **`ACCOUNT_SUSPENSION`**. Core tactic is spoofed person/authority/emergency/support without routine suspension threat → **`IMPERSONATION`**. |
| `PROMOTIONAL_SPAM` vs `LEGITIMATE` | Unsolicited commercial advertising/sales → **`PROMOTIONAL_SPAM`**. Personal/work chat, transactional alerts, or official safety advisories → **`LEGITIMATE`**. |
| `OTHER_SCAM` vs Categories 1–7 | Check categories 1–7 first. Assign **`OTHER_SCAM`** only when confirmed fraudulent/malicious and genuinely outside 1–7. |

---

## 3. Multi-Intent Precedence Policy

- **Strategy:** Single `primary_category` + mandatory `secondary_category` retention (comma-separated, never silently discarded).
- **Precedence Order (confirmed scams only):**  
  `OTP_VERIFICATION (1)` → `PAYMENT_UPI (2)` → `ACCOUNT_SUSPENSION (3)` → `BANKING_FINANCIAL (4)` → `IMPERSONATION (5)` → `JOB_RECRUITMENT (6)` → `LOTTERY_PRIZE (7)` → `OTHER_SCAM (8)`.
- **Evidence Rule:** `evidence_reason` must explicitly justify **both** `primary_category` and every `secondary_category`.
- **Unresolved Multi-Intent Rule:** If reviewers cannot confirm whether a coercive fraudulent intent exists vs. benign context, label **`UNCERTAIN`**.

| Canonical Worked Scenario | `primary_category` | `secondary_category` |
|---|---|---|
| Fake bank employee requesting OTP | `OTP_VERIFICATION` | `IMPERSONATION,BANKING_FINANCIAL` |
| Fake job recruiter demanding UPI registration fee | `PAYMENT_UPI` | `JOB_RECRUITMENT` |
| Fake prize notification requesting UPI claim fee | `PAYMENT_UPI` | `LOTTERY_PRIZE` |
| Impersonated bank alert threatening account suspension | `ACCOUNT_SUSPENSION` | `IMPERSONATION,BANKING_FINANCIAL` |

---

## 4. Annotation Quality Policy

- **Independent Dual Review:** Two distinct human reviewers (`unique reviewer_id`) annotate blind without seeing partner labels or legacy raw binary spam/ham labels. A single human must **never** be represented as two independent reviewers.
- **Confidence Levels:** `high` | `medium` | `low` (explicitly defined in v2).
- **Required Evidence:** Every non-pending annotation must cite observable cues in `sanitized_message` (no URL visits).
- **Disagreement Resolution:** Any primary-category mismatch → `review_status="disagreement"` → 3rd independent adjudicator → unresolved becomes `UNCERTAIN`.
- **Quarantine Criteria:** Empty/truncated/media artifacts, conflicting legacy binary duplicates, residual raw PII, or out-of-scope unreadable scripts.
- **Cohen's $\kappa$ Requirements:** Compute **only** on genuinely independent dual-reviewed overlap (`n ≥ 50` pilot, `n ≥ 200` release; target **`κ ≥ 0.85`**). Report 10-class + `UNCERTAIN` $\kappa$, binary scam vs. non-scam $\kappa$, exact `n`, and unresolved disagreements. Never fabricate statistics.

---

## 5. Class Imbalance & Minimum Data Requirements

| Tier | Human-Verified Examples / Category | Independent `group_key` Clusters / Category | Test Split Floor / Category |
|---|---:|---:|---:|
| **Prototype Minimum** | `150` | `120` | `~22` (report wide CIs) |
| **Preferred Production-Candidate Target** | `300–500` | `250–400` | `≥ 45` |

- **Split Strategy:** `StratifiedGroupKFold` (`70/15/15`) grouped by `group_key`, keeping validation and test splits **100% real** (`is_synthetic == false`) and sealed from `uci_test.csv` and `message_modern_canary_v1.csv`.
- **Underrepresented Categories:** Prefer ethical real-data collection (`reportsmishing/Smishing-Dataset-IMC25` `CC-BY-4.0`, anonymized advisories, consented scrubbed SMS) and `class_weight='balanced'` / threshold tuning. **Never** duplicate messages or fabricate labels to inflate counts; mark classes below `150` as `UNDERPOWERED`.

---

## 6. Illustrative Synthetic Example Coverage

- **File:** `backend/datasets/processed/message_v3/category_dataset/review/annotation_quality_examples_synthetic_v2.json`
- **Records:** **`20` newly written synthetic illustrative examples** (`SYN_EX_01`–`SYN_EX_20`)
- **Explicit Isolation Flags (file-level & every record):** `is_synthetic: true`, `illustrative_only: true`, `never_use_for_training_or_eval: true`
- **Coverage Verified:** All `10` training classes + `UNCERTAIN` covered; includes `positive`, `negative`, `borderline`, and all `4` canonical `multi_intent` scenarios. Never mixed into real-world training or evaluation data.

---

## 7. Taxonomy Version Changes (`v1` → `v2`)

- **`scam_category_taxonomy_v1.json`:** **Preserved byte-for-byte unchanged** (`64D93A7B088B0183...`).
- **`scam_category_taxonomy_v2.json`:** Added `required_evidence`, `negative_examples`, `borderline_examples`, `common_annotation_mistakes`, and `distinction_from_similar_categories` to all 11 entries; added `category_boundary_rules` (7 pairs), expanded `multi_intent_policy` (4 worked cases + unresolved fallback), formal `annotation_quality_policy`, `class_imbalance_and_data_requirements`, `pipeline_compatibility`, and `changelog_from_v1`.
- **`category_annotation_guidelines_v2.md`:** Created matching v2 reviewer guide (preserving v1 guide untouched).
- **Backward Compatibility:** Preserves exact `10` `training_classes`, `UNCERTAIN` exclusion, `allowed_review_statuses`, `annotation_confidence_levels`, and queue CSV schema columns.

---

## 8. Automated Test Results

Executed `pytest -v test_taxonomy_v2.py test_category_pipeline.py`:
- **`14 passed in 0.44s`** (`7` new Task 12.3 taxonomy v2 tests + `7` Task 12.2 pipeline regression tests):
  - Unique category IDs & exact `10` training classes
  - `UNCERTAIN` excluded from `training_classes` and flagged `is_training_class=False`
  - Every category complete (all required fields) with zero duplicate definitions
  - Precedence rules exact permutation (`1..8`) of the `8` scam classes; `None` for non-scam/`UNCERTAIN`
  - All `7` confusing boundary pairs defined
  - Schema compatibility with `v1` and `category_annotation_queue.csv` (`7,147` `pending`, `0` auto-assigned labels)
  - All `20` synthetic examples tagged, valid, and covering all `11` labels + all `4` example kinds

---

## 9. Protected Artifact Integrity

- **`30 / 30` protected baseline SHA-256 hashes UNCHANGED** (`CHANGED=[]`):
  - All `25` Task 12.2 protected files (raw UCI/Mendeley/India CSV, V1/V2 splits, `canary_v1`, Phase 5B/5C files & annotations, `7/7` ML artifacts, `backend/.env`)
  - All `5` Task 12.2 workspace baseline files (`scam_category_taxonomy_v1.json`, `category_annotation_guidelines.md`, `category_annotation_queue.csv`, `cleaned_messages.csv`, `deduplicated_messages.csv`)
- No automatic labels applied; no backend/frontend detection logic, MongoDB, or Git state changed.

---

## 10. Readiness Assessment for Task 12.4

- **Taxonomy & Annotation Governance:** **READY** (`v2` finalized, validated, test-covered, backward-compatible).
- **Training Data Readiness:** **NOT READY** (`0 / 7,147` real rows dual-annotated under `v2`).
- **Required Next Step (Task 12.4):** Launch blind dual-reviewer annotation on a prioritized batch (e.g., `1,538` legacy `non_legit` candidates + stratified `legit` alerts), verify pilot Cohen's $\kappa \ge 0.85$ (`n ≥ 50` overlap), and acquire primary verified real SMS scams (`reportsmishing/Smishing-Dataset-IMC25` `CC-BY-4.0`) + anonymized Indian advisories to satisfy per-category floors before any model development or training begins.
