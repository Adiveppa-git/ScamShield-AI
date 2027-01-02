# ScamShield AI — Milestone 12, Task 12.2: Category Dataset Preparation Report

**Date:** 2026-12-31  
**Workspace:** `backend/datasets/processed/message_v3/category_dataset/`  
**Taxonomy Version:** `scam_category_taxonomy_v1`  
**Final Training Dataset Created:** **`false`** *(intentionally deferred — zero human-verified 10-class category annotations exist yet under `scam_category_taxonomy_v1`)*  
**Privacy Guarantee:** Zero raw message texts, phone numbers, emails, OTPs, URLs, or personal identifiers appear in this report or in pipeline logs.

---

## 1. Dataset Sources Inspected

### Approved Local Real Sources Processed (Read-Only Inputs)

| Source ID | Path | License | Raw Rows | SHA-256 | Role |
|---|---|---|---:|---|---|
| `uci_sms_train` | `backend/datasets/processed/final/message/train.csv` | Existing baseline | `3,611` | `47FFC85EFAFECB9D...` | Real base |
| `uci_sms_val` | `backend/datasets/processed/final/message/validation.csv` | Existing baseline | `775` | `88563EBA2D344925...` | Real base |
| `mendeley_smishing_2022` | `backend/datasets/raw/message_v3/mendeley_smishing_2022/Dataset_5971.zip` | `CC BY 4.0` | `5,971` | `9BBF3188FDAD8149...` | Real base |
| `india_spam_sms_junioralive` | `backend/datasets/raw/message_v3/india_spam_sms_junioralive/spam_ham_india.csv` | `MIT` | `2,267` | `E6A28126D1C4EC9D...` | Real base |
| **Total Processed** | — | — | **`12,624`** | — | **100% real (`0` synthetic)** |

### Read-Only Exclusion Gates & Provenance References (Never Added to Pool)
- `uci_sms_test` (`test.csv`, `774` rows) — sealed benchmark exclusion gate.
- `message_modern_canary_v1.csv` (`200` rows, synthetic) — sealed smoke-check exclusion gate.
- `reviewer_a_annotation_completed.csv` (Phase 5C, `9/780` completed single-reviewer decisions; Reviewer B `0/780`) — read-only provenance lookup only (original Phase 5C files untouched).

### `rasheq/scam-shield-sms` Candidate Audit — **Decision: `HOLD`**
Audited directly via Hugging Face README (`HTTP 200`, `5,767` chars) and GitHub API (**no dataset files downloaded**):
- **HF Dataset Card License:** `cc-by-4.0` (v2.0.0, `48,382` total rows: `train=44,130`, `val=2,126`, `test=2,126`; 3-class `safe`/`spam`/`scam` + `family`, `channel`, `origin`, `source`).
- **Pipeline Repo License (`Mohamedrasheq/scam-shield`):** GitHub API reports **`spdx=NOASSERTION` (`Other`)** — custom/mixed code-vs-data licensing requires clarification.
- **ExAIS Check:** **ExAIS is NOT listed** among its 7 documented sources.
- **Documented Source Lineage:**
  1. IMC 2025 public smishing reports (`reportsmishing/Smishing-Dataset-IMC25`, **GitHub API verified `CC-BY-4.0`**) — `8,403` scam, `640` spam, `288` safe SMS.
  2. IMC 2025 English translations (`CC BY 4.0`) — `4,970` scam, `120` spam, `138` safe SMS.
  3. **Mishra & Soni (`Mendeley f45bkkt8pr.1`, `CC BY 4.0`)** — `4,584` safe, `382` spam, `126` scam SMS (**overlaps `5,086` rows with local UCI, including `763` rows in sealed `uci_test.csv`!**).
  4. NCSU SMS phishing data releases (`IEEE S&P 2024`, `MIT`) — `950` scam, `193` spam, `7` safe SMS.
  5. Nazario phishing corpus (`2015–2025`, `CC BY 4.0`) — `1,885` scam emails.
  6. Enron-Spam (public research corpus) — `2,500` safe, `1,193` spam, `95` scam emails.
  7. Written AI-generated messages (`CC BY 4.0`, `origin="written"`) — `12,298` safe, `2,197` spam, `7,404` scam.
- **Why Marked `HOLD`:** (a) overlaps our sealed `uci_test.csv` via Mishra & Soni, (b) repo root shows `NOASSERTION`, (c) applies AI re-labeling to ambiguous real records, and (d) blends email + synthetic chat. **Recommendation for Task 12.3:** pull clean primary SMS data directly from verified **`reportsmishing/Smishing-Dataset-IMC25` (`CC-BY-4.0`)** + NCSU (`MIT`) instead of importing the mixed aggregator wholesale.

---

## 2. Taxonomy & Annotation Rules (`scam_category_taxonomy_v1.json`)

- **Confirmed Scam Classes (8):** `OTP_VERIFICATION`, `PAYMENT_UPI`, `LOTTERY_PRIZE`, `JOB_RECRUITMENT`, `BANKING_FINANCIAL`, `IMPERSONATION`, `ACCOUNT_SUSPENSION`, `OTHER_SCAM`.
- **Non-Scam Classes (2):** `PROMOTIONAL_SPAM`, `LEGITIMATE`.
- **Review-Only State (never a training class):** `UNCERTAIN`.
- **Every category defines:** description, inclusion criteria, exclusion criteria, positive examples, and counterexamples.
- **Multi-intent & Precedence Policy:** Single `primary_category` chosen by highest-risk immediate theft vector (`OTP_VERIFICATION` → `PAYMENT_UPI` → `ACCOUNT_SUSPENSION` → `BANKING_FINANCIAL` → `IMPERSONATION` → `JOB_RECRUITMENT` → `LOTTERY_PRIZE` → `OTHER_SCAM`), with additional confirmed intents retained in `secondary_category`. Precedence applies **only** to confirmed scams — benign messages mentioning OTP/UPI/banking/jobs/suspension remain `LEGITIMATE`.
- **Review Rules:** Dual independent human reviewers required (`min_target_cohens_kappa = 0.85`); evidence reason mandatory; disagreements marked `disagreement` for 3rd-party adjudication (unresolved → `UNCERTAIN`); single reviewer must never be represented as two independent reviewers; binary legacy labels must **never** be mechanically converted into scam categories.

---

## 3. Cleaning & Normalization Operations

Executed via isolated script `prepare_category_dataset.py`:
- **Total raw records inspected:** `12,624`
- **Mojibake safely repaired:** `155` rows (strict latin-1 → UTF-8 round-trip only when zero `\ufffd` chars introduced)
- **Unicode NFC + whitespace/line-ending normalization** applied across all rows.
- **Usability breakdown:**
  - `ok`: **`12,525`**
  - `truncated_too_short`: `53`
  - `punctuation_only`: `39`
  - `whatsapp_artifact`: `6`
  - `empty_or_null`: `1`
- **Original raw files:** Completely untouched (verified via SHA-256).

---

## 4. Deduplication & Overlap Results

| Metric | Count |
|---|---:|
| Eligible usable records before exact dedup (excluding sealed eval overlaps) | `11,642` |
| **Excluded due to sealed evaluation overlap** (`uci_test` exact/Jaccard ≥ 0.80) | **`883`** |
| **Excluded due to `canary_v1` overlap** | **`0`** |
| **Exact duplicates removed** (normalized sanitized SHA-256) | **`4,495`** |
| **Deduplicated unique real records retained** | **`7,147`** |
| **Unique template/near-duplicate `group_key` clusters** | **`6,909`** |
| Template-variant groups (same masked template w/ `<NUM>`) | `137` |
| Near-duplicate pairs (token Jaccard ≥ 0.80) | `107` |
| Cross-source exact duplicate groups (lineage preserved in `all_sources_seen`) | `4,110` |
| Conflicting legacy binary-label groups | **`0`** |

*(Exact duplicate check in `deduplicated_messages.csv`: **0 duplicates remain**.)*

---

## 5. PII Protection Results

Deterministic masking applied in safe precedence order (UPI/Email/URL → Card → PAN/Aadhaar → OTP context → Phone/Shortcode → Long Account/Ref ID → Social Handle → Conservative Salutation Name):

| Masked PII Type | Token Occurrences Replaced | Placeholder(s) Used |
|---|---:|---|
| URLs (incl. bare `http://`/`https://` prefixes) | `1,119` | `<URL_APK>`, `<URL_IP>`, `<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>` |
| Phone numbers & call/txt shortcodes | `1,066` | `<PHONE>` |
| Long account/order/reference numbers (9–18 digits) | `108` | `<ACCT>` |
| Personal names (salutation-based, generic words preserved) | `66` | `<NAME>` |
| Email addresses | `30` | `<EMAIL>` |
| Social handles | `25` | `<HANDLE>` |
| Card-like numbers (13–19 digits, run before Aadhaar) | `15` | `<CARD>` |
| OTP / verification codes in explicit context | `1` | `<OTP>` |
| **Residual raw PII matches after scrubbing** | **`0` (`{}`)** | Passed across all `12,624` cleaned & `7,147` deduplicated rows |

*(Note: A unit-test catch found 16-digit grouped cards were initially partially consumed by the 12-digit Aadhaar regex; fixed by ordering `CARD` before `AADHAAR` and verified via `pytest`. Also caught and masked 3 bare `http://`/`https://` prefixes.)*

### Residual Privacy Risk Note
Rule-based masking cannot guarantee 100% recall on unstructured person names inside mid-sentence prose, rare international phone formats, or obfuscated/spaced identifiers. Treat sanitized files as de-identified research artifacts, not guaranteed anonymous for public redistribution without spot audit.

---

## 6. Category & Source Distribution (Deduplicated Pool, `n = 7,147`)

- **Real vs. Synthetic:** **`7,147` real (`100%`) / `0` synthetic (`0%`)**.
- **Primary Source Retained** *(cross-source duplicates prefer `india_spam_sms_junioralive > mendeley > uci_val > uci_train`; full lineage in `all_sources_seen`)*:
  - `mendeley_smishing_2022`: `4,945`
  - `india_spam_sms_junioralive`: `1,985`
  - `uci_sms_train`: `175`
  - `uci_sms_val`: `42`
- **Language Distribution:** `en`: `7,128` · `en_in_mixed`: `18` · `numeric_or_symbol`: `1`
- **Legacy Binary Polarity (Reference Only — NOT Category Labels):** `legit`: `5,609` · `non_legit`: `1,538`
- **Verified `scam_category_taxonomy_v1` Counts:**

| Category | Verified Human Count | Status |
|---|---:|---|
| `OTP_VERIFICATION` | `0` | **Insufficient (pending human annotation)** |
| `PAYMENT_UPI` | `0` | **Insufficient (pending human annotation)** |
| `LOTTERY_PRIZE` | `0` | **Insufficient (pending human annotation)** |
| `JOB_RECRUITMENT` | `0` | **Insufficient (pending human annotation)** |
| `BANKING_FINANCIAL` | `0` | **Insufficient (pending human annotation)** |
| `IMPERSONATION` | `0` | **Insufficient (pending human annotation)** |
| `ACCOUNT_SUSPENSION` | `0` | **Insufficient (pending human annotation)** |
| `OTHER_SCAM` | `0` | **Insufficient (pending human annotation)** |
| `PROMOTIONAL_SPAM` | `0` | **Insufficient (pending human annotation)** |
| `LEGITIMATE` | `0` | **Insufficient (pending human annotation)** |

*(No artificial class balancing, oversampling, or duplicate injection performed.)*

---

## 7. Human Annotation Status

- **`review/category_annotation_queue.csv`:** **`7,147` rows** (`pending: 7,147`, `reviewed: 0`, `disagreement: 0`, `quarantined: 0`).
- **No automated category assignment:** `primary_category` is blank (`""`) for all `7,147` rows; legacy binary labels remain segregated in `legacy_binary_label_ref`.
- **Phase 5C Reviewer A provenance preserved (read-only):** **`8` of `9`** completed Reviewer A decisions (`india_sms_r*`) matched eligible deduplicated records and are stored in `legacy_phase5c_*` columns without modifying original Phase 5C files or silently remapping labels across taxonomies. The `9th` (`india_sms_r0013`) was marked `truncated_too_short` (`< 3` alphanumeric characters) in `cleaned_messages.csv` (`catmsg_010370`) and excluded from the usable queue.
- **Reviewer B (Phase 5C):** Remains `0/780` completed (`pending`); Cohen's $\kappa$ remains **`null`**.

---

## 8. Dataset Quality Findings

1. **High cleanliness & zero leakage:** `0` exact duplicates, `0` sealed `uci_test`/`canary_v1` overlaps, `0` residual PII hits, `0` binary polarity conflicts, and `100%` real provenance inside `deduplicated_messages.csv`.
2. **Primary bottleneck is labels, not cleaning:** Existing legal local data provides `7,147` unique sanitized messages (`6,909` template groups), **but `0` human-verified 10-class category labels**.
3. **Modern Indian scam scarcity remains:** Even among the `1,538` legacy `non_legit` messages, most derive from UK/global Mendeley/UCI corpora and noisy Indian telecom promos rather than modern UPI/QR/OTP/account-suspension attacks.

---

## 9. Leakage Prevention Strategy (Ready for Task 12.3+)

- **Pre-split sealed benchmark exclusion:** `883` rows overlapping `uci_test.csv` (`n=774`) were excluded **before** building `deduplicated_messages.csv` and `category_annotation_queue.csv`; `canary_v1` (`n=200`) verified `0` overlaps.
- **Template-family grouping:** Every row carries a Union-Find `group_key` uniting exact templates (`<NUM>`-masked) and token Jaccard ≥ `0.80` near-duplicates (`6,909` clusters across `7,147` rows). Downstream splits **must** use `StratifiedGroupKFold` on `group_key` so related templates never split across train/val/test.
- **Synthetic isolation:** `is_synthetic="false"` enforced for 100% of real rows; any future synthetic augmentation must live in a separate train-only file.
- **Existing V1/V2 splits untouched:** `backend/datasets/processed/final/message/{train,validation,test}.csv` hashes verified unchanged.

---

## 10. Files Created

Inside `backend/datasets/processed/message_v3/category_dataset/`:
- `taxonomy/scam_category_taxonomy_v1.json` — authoritative 10-class + `UNCERTAIN` taxonomy schema
- `review/category_annotation_guidelines.md` — concise blind-review annotation guide
- `prepare_category_dataset.py` — reproducible cleaning, PII-masking, dedup & queue script
- `test_category_pipeline.py` — automated verification suite (`7/7` tests)
- `intermediate/cleaned_messages.csv` (`3,553,205` B, SHA-256 `DB78AAE490AF2EC4...`, `12,624` rows)
- `intermediate/deduplicated_messages.csv` (`2,461,145` B, SHA-256 `CF57B04048B68697...`, `7,147` rows)
- `review/category_annotation_queue.csv` (`1,592,575` B, SHA-256 `AD1BA3676040272A...`, `7,147` rows)
- `reports/category_data_quality_metrics.json` — machine-readable quality & PII metrics
- `reports/category_data_quality_report.md` — counts-only summary report

**Intentionally NOT Created:** `final/category_training_dataset.csv` and `final/category_dataset_manifest.json` (deferred until human-verified dual-review category labels exist).

---

## 11. Verification & Integrity Results

- **Automated test suite (`pytest -v test_category_pipeline.py`):** **`7 passed in 0.30s`**
  - Taxonomy structure & rules (`UNCERTAIN` excluded from `training_classes`)
  - PII masking unit test (UPI, email, phones, OTP, 16-digit card, PAN, Aadhaar, short URL, APK URL, personal name)
  - Generic salutation preservation (`Dear Customer,`)
  - Unicode/whitespace normalization & artifact usability checks
  - Near-duplicate / template clustering
  - Zero exact dupes, zero sealed overlap, zero synthetic, zero residual PII in `deduplicated_messages.csv`
  - Queue conformance, zero auto-assigned category labels, and no premature `final/category_training_dataset.csv`
- **Protected baseline hashes:** **`25 / 25` UNCHANGED** (`uci` raw zip + splits, Mendeley zip, India raw CSV, `canary_v1`, Phase 5B files, Phase 5C Reviewer A/B files & taxonomy, all `7` ML models/vectorizers/feature schemas, and `backend/.env`).
- **Application code, MongoDB, RAG & Git state:** Untouched (no `git add`/`commit`/`push`/`reset`/cleanup executed).

---

## 12. Remaining Blockers for Task 12.3

1. **Human dual-annotation required:** Prioritize annotating the **`1,538` `non_legit` candidates** plus a stratified sample of **`legit` / hard transactional alerts** from `category_annotation_queue.csv` under `scam_category_taxonomy_v1` (achieving target Cohen's $\kappa \ge 0.85$ with two distinct human reviewers).
2. **Primary external real scam acquisition:** Fetch and audit verified **`reportsmishing/Smishing-Dataset-IMC25` (`CC-BY-4.0`)** and NCSU (`MIT`) directly (plus ethical anonymized Indian advisories from CERT-In/RBI/NPCI/CyberDost/I4C) to close the `PAYMENT_UPI`, `OTP_VERIFICATION`, `ACCOUNT_SUSPENSION`, `BANKING_FINANCIAL`, and `IMPERSONATION` volume gaps before training.
3. **Final split & manifest freeze:** Only once verified counts reach ≥ 150 (prototype) / 300–500 (production candidate) unique `group_key` clusters per category should `final/category_training_dataset.csv` and `final/category_dataset_manifest.json` be generated.
