# ScamShield AI — Message Detection V3 (Phase 5C)
# Reviewer Handover Package (Independent Dual Annotation)

**Status:** `READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED`  
**Queue Size:** `780` anonymized uncertain SMS records  
**Labels:** `scam` (`1`) · `legitimate` (`0`) · `uncertain` (`null`)  
**Taxonomy:** `phase5c_annotation_v1` ([annotation_taxonomy_v1.json](annotation_taxonomy_v1.json))

---

## 1. Reviewer Assignments

### Reviewer A
- **Workbook to open:** `reviewer_a_annotation.xlsx` *(CSV alternative: `reviewer_a_annotation.csv`)*
- **Row order:** Source order (`780` unique records, rows `2`–`781`)
- **Required reading before starting:**
  1. [REVIEWER_INSTRUCTIONS.md](REVIEWER_INSTRUCTIONS.md)
  2. [REVIEWER_ONBOARDING.md](REVIEWER_ONBOARDING.md)
- **Reviewer ID:** Enter **one unique consistent ID** on all `780` rows (e.g., `REV_01`).
- **Task:** Independently annotate all `780` records inside your own saved copy (e.g., `reviewer_a_annotation_REV_01.xlsx`). Do **not** overwrite the blank master template.

### Reviewer B
- **Workbook to open:** `reviewer_b_annotation.xlsx` *(CSV alternative: `reviewer_b_annotation.csv`)*
- **Row order:** Deterministically shuffled (`seed=20261231`, same `780` unique records)
- **Required reading before starting:**
  1. [REVIEWER_INSTRUCTIONS.md](REVIEWER_INSTRUCTIONS.md)
  2. [REVIEWER_ONBOARDING.md](REVIEWER_ONBOARDING.md)
- **Reviewer ID:** Enter a **different unique consistent ID** on all `780` rows (e.g., `REV_02`). *Matching Reviewer A/B IDs are rejected during reconciliation.*
- **Task:** Independently annotate all `780` records inside your own saved copy (e.g., `reviewer_b_annotation_REV_02.xlsx`). Do **not** overwrite the blank master template.

> **Do NOT distribute to Reviewers A or B before both complete:** `phase5b_reference_lookup.csv`, `adjudication_queue_template.csv`, raw datasets, or the partner reviewer's file.

---

## 2. Mandatory Rules for Both Reviewers

1. **Complete all required editable columns (`I`–`N`)** for every row:
   - `reviewer_id` (consistent unique ID per reviewer)
   - `primary_label` (`scam`, `legitimate`, or `uncertain`)
   - `subcategory` (must match `primary_label` — double-check because Excel displays all 17 options in one combined dropdown)
   - `reason` (concise evidence observed in `text_anonymized`)
   - `evidence_confidence` (`high`, `medium`, or `low`)
   - `review_status` (change from `pending` to `completed`; use `skipped_unclear` only if unreadable)
2. **Use `uncertain` whenever evidence is insufficient.** Never guess or force ambiguous rows (masked URLs, missing sender headers, stock-tip messages without explicit fraud, loan/gaming gray zones, or short fragments) into `scam` or `legitimate`.
3. **Never visit, click, or resolve any URLs.** Work strictly from the anonymized text and structural tokens (`<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`, `<URL_APK>`, `<URL_IP>`).
4. **Never discuss answers or share screenshots before both files are submitted.**
5. **Never inspect or open the other reviewer's workbook.**
6. **Never edit, delete, reorder, or rename `source_record_id` or columns `A`–`H`.**
7. **Never auto-label or generate synthetic answers.** Every decision must be entered manually by the assigned human reviewer.

---

## 3. Safe Submission Instructions

1. Verify on the **`Progress_Summary`** sheet inside your workbook:
   - `Total Records in Queue` = **`780`**
   - `Status: pending` = **`0`**
   - `Label: (blank / unannotated)` = **`0`**
2. Save your file as `.xlsx` (or UTF-8 `.csv` if using the CSV alternative) with your Reviewer ID in the filename:
   - Reviewer A: `reviewer_a_annotation_REV_01.xlsx` *(replace `REV_01` with your actual ID)*
   - Reviewer B: `reviewer_b_annotation_REV_02.xlsx` *(replace `REV_02` with your actual ID)*
3. Return **only your own completed file** directly to the project owner / dataset coordinator (do not copy the other reviewer on the submission).
4. Do **not** run `reconcile_dual_annotations.py` until **both** completed files have been received.

---

## 4. Post-Submission Owner Workflow (After Both Files Arrive)

1. Verify SHA-256 checksums of both submitted files and record submission metadata in [ANNOTATION_PROGRESS_TRACKER.md](ANNOTATION_PROGRESS_TRACKER.md).
2. Run the existing reconciliation script:
   ```powershell
   python backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconcile_dual_annotations.py `
     --reviewer-a <completed_reviewer_a.xlsx_or_csv> `
     --reviewer-b <completed_reviewer_b.xlsx_or_csv> `
     --reference backend/datasets/processed/message_v3/india_sms/phase5c_annotation/phase5b_reference_lookup.csv `
     --output-dir backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reconciled_output
   ```
3. Review generated outputs:
   - **3-class Cohen's $\kappa$** (`scam`, `legitimate`, `uncertain`) & Landis & Koch band (project target: $\kappa \ge 0.85$)
   - **Binary-only Cohen's $\kappa$** (`scam`, `legitimate`)
   - **3×3 Confusion Matrix**
   - **Subcategory Exact Agreement Rate**
   - **Unanimous Consensus File:** `reconciled_consensus.csv`
   - **Disagreement Adjudication Queue:** `adjudication_queue.csv` (route every disagreement to a **3rd independent adjudicator**; keep unresolved ambiguity as `uncertain`)
