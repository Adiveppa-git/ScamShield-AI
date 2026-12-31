# ScamShield AI — Message Detection V3
# Phase 5C Reviewer Readiness Report

**Final Status:** `READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED`  
**Human Annotation Started / Completed:** **`false`** *(zero human annotations submitted; zero agreement metrics calculated)*  
**Directory:** `backend/datasets/processed/message_v3/india_sms/phase5c_annotation/`

---

## 1. Files Inspected (Read-Only Integrity Baseline)

| File | Size (B) | SHA-256 | Modified? |
|---|---:|---|---|
| `annotation_taxonomy_v1.json` | `2,229` | `69CADBA707DFEE7FB4B94F8E9E322BDCD71790B362A8AD128A224F5587EEC862` | No |
| `phase5b_reference_lookup.csv` | `307,149` | `B3C03B88D1B1848C7801E0496E4CB31E019BFD23E34966F82E4CED2E8D288093` | No |
| `reviewer_a_annotation.csv` | `195,742` | `7A6C9278574445E97EFF671381DA90FCE06956CF7D14BF3D007A79A11F95EBC4` | No |
| `reviewer_a_annotation.xlsx` | `122,720` | `E5F293852F51BE754A96F844BF8E8605C418C3B0C6B390DFF89E558A12873F95` | No |
| `reviewer_b_annotation.csv` | `195,742` | `7774BF63484CF6EB56DD4AC36200C188EEFC7E56FD0EAF3AA23DD86210C7F0E7` | No |
| `reviewer_b_annotation.xlsx` | `124,252` | `CF79961B7461A48750105D1B3E8795675FFA6E4F1B630CFC546E0521F1E01CE3` | No |
| `reconcile_dual_annotations.py` | `16,126` | `7D2DA274F9686EA52F60EF7AB771601020E0849AB16AC58F0AE4D6CC4DF066F9` | No |
| `REVIEWER_INSTRUCTIONS.md` | `17,731` → `19,283` | `4B3A76FA...` → `73A28035948D2CCDA32724C95BFA4D284AEC14385011124C056BD5E5FE239E2F` | Yes *(minimal doc clarifications only)* |

Also confirmed unchanged (read-only):
- Raw Indian Telecom CSV (`spam_ham_india.csv`): SHA-256 `E6A28126D1C4EC9D805A10CD89F2DE2BB63650532102E9F35AB05C909C3A79F3` — **MATCH**.
- Phase 5B uncertain queue (`india_sms_uncertain_review_queue.csv`): SHA-256 `052961EE712D014D663CE01A28C713478C8B58BD35188550536EF29018EE8EF5` — **MATCH**.
- `adjudication_queue_template.csv`: `76E13979812A5BA15532734F39D594FFD83CC791833A8072207917470415AF27` — **MATCH**.
- `phase5c_annotation_summary_report.json`: `EE0697ECD51F67F4BEBAA0F0E99E265B80ADB1F0B3E392BD7B27F1494F104842` — **MATCH**.

---

## 2. Read-Only Validation Results

| Check | Result | Evidence |
|---|---|---|
| Identical 780 unique `source_record_id`s across Ref, A CSV, B CSV, A XLSX, B XLSX | **PASS** | `780` rows / `780` unique in all 5 files (`all_sets_identical_780: true`) |
| Reviewer A matches reference order | **PASS** | `csv_a_matches_ref_order: true`, `xlsx_a_matches_csv_a_order: true` |
| Reviewer B shuffled order preserved | **PASS** | `b_is_shuffled_vs_a: true`, `xlsx_b_matches_csv_b_order: true`, only `2/780` rows share the same index by chance |
| Zero blind-label exposure in Reviewer A/B files | **PASS** | `0` forbidden columns (`original_label`, `proposed_label`, `binary_label`, `label_change`, `category_reason`, `quarantine_reason`) in CSV A, CSV B, XLSX A, XLSX B |
| All annotation fields blank & `review_status == "pending"` | **PASS** | `0` non-blank `reviewer_id`, `primary_label`, `subcategory`, `reason`, `evidence_confidence`; `0` non-`pending` rows across all 4 reviewer files |
| Excel workbook structure | **PASS** | Both workbooks have 4 sheets (`Instructions`, `Taxonomy`, `Annotations`, `Progress_Summary`), freeze pane `B2`, AutoFilter `A1:N781`, 3 conditional-formatting rules, 12 live summary formulas |
| Dropdown DataValidation rules match `annotation_taxonomy_v1.json` | **PASS** | `J2:J781` (`=Taxonomy!$A$2:$A$4`), `K2:K781` (`=Taxonomy!$B$2:$B$18`), `M2:M781` (`=Taxonomy!$E$2:$E$4`), `N2:N781` (`=Taxonomy!$F$2:$F$5`, `allow_blank: false`); `Taxonomy` sheet matches JSON 100% |
| Reconciliation refuses blank/incomplete submissions | **PASS** | Read-only run on blank `.xlsx` files into scratch dir returned exit `0`, `status: "AWAITING_HUMAN_ANNOTATIONS"`, `cohens_kappa_3class: null`, `cohens_kappa_binary_only: null` |
| Distinct `reviewer_id` guard present | **PASS** | Verified in `reconcile_dual_annotations.py` (`Independent review violated: both files share identical reviewer_id`); previously verified rejecting matching IDs with exit code `1` |

---

## 3. Documentation Improvements Applied

### A. Minimal Clarifications to `REVIEWER_INSTRUCTIONS.md` *(no taxonomy change)*
1. **Investment & WhatsApp stock-tip messages (Sections 4.5 & 6):** Explicitly clarified that **a stock-tip message, market commentary, or WhatsApp investing-group update alone is NOT proof of fraud**—label **`uncertain`** unless clear fraudulent intent (guaranteed-return deposit demand, advance/unlock fee, credential ask, or explicit impersonation lure) appears inside that message. Replaced the previous borderline calibration example with two unambiguous contrasting examples (`uncertain` stock-tip pointer vs. `scam` guaranteed-return advance-fee pool).
2. **Ordinary telecom/retail, loan & gaming promotions (Section 4.1):** Tightened wording so non-deceptive retail/telecom promotions are neither auto-labeled `legitimate` nor `scam`, and explicitly grouped third-party loan offers, credit-card brokers, real-money gaming bonuses, and paid SMS contests under **`uncertain`** when sender/deception evidence is unavailable.
3. **Bank alerts with masked URLs (Section 4.2):** Clarified that anonymization hides sender headers and domains; alerts pushing `<URL_SHORT>`/`<URL_HTTP>` without enough text evidence to rule out spoofing belong in **`uncertain`**.
4. **One-way OTPs with `<URL_SHORT>` (Section 4.3):** Clarified that an automated one-way OTP containing `"If this was not you click <URL_SHORT>"` with no request to share the code must **not** be auto-marked `scam` (`legitimate` vs. `uncertain` if spoofing doubt remains).
5. **Missing sender & masked domain rule (Section 5):** Added an explicit rule calling out that `<URL_HTTPS>`, `<URL_SHORT>`, and `<URL_HTTP>` hide real domains—default to `uncertain` whenever domain authenticity determines the verdict.
6. **Non-cascading Excel dropdown warning (Section 7):** Documented that Excel shows all 17 subcategories in one combined list and instructed reviewers to verify alignment with `primary_label`.

### B. New Launch Documents Created
- **`REVIEWER_ONBOARDING.md`** (`7,265` B, SHA-256 `2746E1A619FAFA078EAA4B4DD62F2A166849A9C2EE253935857AA20BBA0C53F2`) — step-by-step guide covering independent assignments, Excel/CSV completion, required fields, evidence-based reason writing, safety rules, non-cascading dropdown warning, and submission steps.
- **`ANNOTATION_PROGRESS_TRACKER.md`** (`3,507` B, SHA-256 `ECB5837A6C10146670D447A6DD6AE5C400804061E7F6157C24224E2C2F3634BD`) — blank tracking table for Reviewer A, Reviewer B, post-submission Cohen's $\kappa$, 3rd-party adjudication, and sign-off checklist. Zero invented names, counts, or results.

---

## 4. Unresolved Issues / Known Caveats (Documented, Not Altered)

1. **Non-cascading Excel subcategory dropdown:** `K2:K781` uses a single combined list (`Taxonomy!$B$2:$B$18`) containing all 17 subcategories so Excel/LibreOffice cross-compatibility stays reliable without brittle `INDIRECT` formulas. Any cross-category mistake is strictly caught during reconciliation by `reconcile_dual_annotations.py`. Workbooks were **not** modified to avoid disturbing verified template hashes.
2. **Inherent anonymization limitation:** Because URLs are replaced with structural tokens (`<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`) and telecom sender headers are absent from the source CSV, a substantial share of promotional/link rows will legitimately remain **`uncertain`**. Reviewers must preserve those as `uncertain` rather than guessing.
3. **Human annotation not yet performed:** Real-world Cohen's $\kappa$ cannot be computed until two independent human reviewers submit completed files.

---

## 5. Exact Instructions for Starting Independent Annotation

1. **Assign two distinct human reviewers** (e.g., `REV_A_01` and `REV_B_01`) and share:
   - [REVIEWER_ONBOARDING.md](REVIEWER_ONBOARDING.md)
   - [REVIEWER_INSTRUCTIONS.md](REVIEWER_INSTRUCTIONS.md)
   - **Reviewer A only:** `reviewer_a_annotation.xlsx` *(or `.csv`)*
   - **Reviewer B only:** `reviewer_b_annotation.xlsx` *(or `.csv`)*
2. **Do NOT share** `phase5b_reference_lookup.csv` or partner files with either reviewer before both submit.
3. Each reviewer fills **columns `I`–`N`** on all `780` rows, sets `review_status = completed`, verifies `Progress_Summary` shows `pending = 0` and `(blank) = 0`, saves their copy, and submits it to the coordinator.
4. Coordinator logs both submission dates, filenames, and SHA-256 hashes in [ANNOTATION_PROGRESS_TRACKER.md](ANNOTATION_PROGRESS_TRACKER.md), then runs:
   ```powershell
   python backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconcile_dual_annotations.py `
     --reviewer-a <completed_reviewer_a.xlsx_or_csv> `
     --reviewer-b <completed_reviewer_b.xlsx_or_csv> `
     --reference backend/datasets/processed/message_v3/india_sms/phase5c_annotation/phase5b_reference_lookup.csv `
     --output-dir backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconciled_output
   ```
5. Review `annotation_agreement_report.json` (actual Cohen's $\kappa$) and route every record in `adjudication_queue.csv` to a **3rd independent adjudicator** (distinct from Reviewers A and B).

---

## 6. Protection Confirmation

- Raw datasets, Phase 5B outputs, reviewer `.xlsx`/`.csv` files, `annotation_taxonomy_v1.json`, `reconcile_dual_annotations.py`, and `phase5b_reference_lookup.csv`: **100% unmodified**.
- ML models, vectorizers, production code, MongoDB, `.env`, and Git state: **untouched**.
- No synthetic or fabricated reviewer agreement calculated. No dataset merge or training performed.
- **Status:** **`READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED`**
