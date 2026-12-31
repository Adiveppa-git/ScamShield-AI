# ScamShield AI — Message Detection V3 (Phase 5C)
# Reviewer Onboarding Guide

**Launch Status:** `READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED`  
**Queue Size:** `780` anonymized uncertain messages  
**Companions:** [REVIEWER_INSTRUCTIONS.md](REVIEWER_INSTRUCTIONS.md) · [annotation_taxonomy_v1.json](annotation_taxonomy_v1.json) · [ANNOTATION_PROGRESS_TRACKER.md](ANNOTATION_PROGRESS_TRACKER.md)

---

## 1. Assigned Files (Independent Blind Dual Review)

| Role | Primary Excel Workbook | Alternative CSV Template | Row Order |
|---|---|---|---|
| **Reviewer A** | `reviewer_a_annotation.xlsx` | `reviewer_a_annotation.csv` | Source order |
| **Reviewer B** | `reviewer_b_annotation.xlsx` | `reviewer_b_annotation.csv` | Deterministically shuffled (`seed=20261231`) |

> **Do NOT touch:** `phase5b_reference_lookup.csv`, `adjudication_queue_template.csv`, `annotation_taxonomy_v1.json`, any Phase 5B file, or any raw dataset. Reviewer A and Reviewer B must work **solely** inside their own assigned file.

---

## 2. Independence, Confidentiality & Safety Rules

1. **Zero collaboration before submission:** Do not discuss specific rows, share screenshots, compare progress labels, or view the partner reviewer's workbook until **both** completed files are submitted to the coordinator.
2. **Blinded labels stay blinded:** Original raw `spam`/`ham` labels are intentionally excluded. Do not attempt to look them up in `phase5b_reference_lookup.csv` or the raw dataset.
3. **Never visit any URL:** Every link has been replaced with a structural token (`<URL_SHORT>`, `<URL_HTTPS>`, `<URL_HTTP>`, `<URL_APK>`, `<URL_IP>`). Do not search, open, or resolve domains from memory.
4. **Never delete, insert, or reorder rows** and **never edit `source_record_id`** or any dark-navy read-only columns (`A`–`H`).
5. **No synthetic or automated labeling:** Every decision must be read and entered by a human reviewer.

---

## 3. Opening & Completing Your Excel Workbook

1. Open **only your assigned file** (`reviewer_a_annotation.xlsx` or `reviewer_b_annotation.xlsx`) in Microsoft Excel or LibreOffice Calc.
   - Save a personal working copy **without** overwriting the other reviewer's file (e.g., `reviewer_a_annotation_<YOUR_ID>.xlsx`).
2. Read the **`Instructions`** sheet first.
3. Keep the **`Taxonomy`** sheet open as a quick reference for valid categories.
4. Work on the **`Annotations`** sheet (780 records, rows `2`–`781`):
   - **Dark-navy columns (`A`–`H`) — READ-ONLY:** `source_record_id`, `raw_row_number`, `source_id`, `group_key`, `language_tag`, `url_tokens_present`, `pii_masked_types`, `text_anonymized`.
   - **Blue columns (`I`–`N`) — FILL THESE FOR EVERY ROW:**
     | Column | Field | Requirement |
     |---|---|---|
     | `I` | `reviewer_id` | Enter **one consistent unique ID** on all 780 rows (e.g., `REV_A_01` or `REV_B_01`). **Must differ** between Reviewer A and Reviewer B. |
     | `J` | `primary_label` | Dropdown: `scam`, `legitimate`, or `uncertain`. *(Conditional formatting highlights red / green / amber.)* |
     | `K` | `subcategory` | Dropdown: **must match `primary_label`!** *(See caveat below.)* |
     | `L` | `reason` | One concise sentence citing observable evidence in `text_anonymized`. |
     | `M` | `evidence_confidence` | Dropdown: `high`, `medium`, or `low`. |
     | `N` | `review_status` | Change from `pending` to **`completed`** when finished (`skipped_unclear` only if unreadable/corrupted). |
5. Check the **`Progress_Summary`** sheet periodically—live formulas update automatically as you save.

> **Important Workbook Caveat (Subcategory Dropdown):** Excel shows all 17 subcategories inside one combined dropdown (`Taxonomy!$B$2:$B$18`) rather than filtering dynamically by `primary_label`. Double-check that:
> - `scam` rows use one of the **8 scam subcategories** (`UPI/payment fraud`, `OTP theft`, `KYC/bank impersonation`, `Investment fraud`, `Job/task fraud`, `Malicious URL/APK`, `Government impersonation`, `Other confirmed fraud`).
> - `legitimate` rows use one of the **8 legitimate categories** (`Telecom promotions`, `Retail promotions`, `Bank notifications`, `OTP notifications`, `Delivery updates`, `Government advisories`, `Employment notifications`, `Personal messages`).
> - `uncertain` rows use **`Insufficient evidence / ambiguous`** (or leave blank).
> Any mismatch triggers `VALIDATION_FAILED` when `reconcile_dual_annotations.py` runs.

---

## 4. Choosing Labels & Writing Evidence-Based Reasons

Before starting your full batch, review **every section** of [REVIEWER_INSTRUCTIONS.md](REVIEWER_INSTRUCTIONS.md), especially:
- **Promotions (`Telecom` / `Retail`):** Do not auto-label all promotions `legitimate` or `scam`. Use `uncertain` when a masked link, third-party loan offer, gaming bonus, or paid contest lacks sender/deception evidence.
- **Investment & WhatsApp stock-tip messages:** A stock-tip message or market commentary alone is **NOT** proof of fraud—label it `uncertain` unless clear fraudulent intent (e.g., guaranteed-return deposit demand, advance/unlock fee, credential ask) appears inside the message.
- **OTPs & Government advisories:** One-way OTPs (`"do not share"`) and anti-scam warnings (CERT-In, RBI, UIDAI, DoT, TRAI) are **`legitimate`**, not `scam`.
- **Masked URLs & missing sender headers:** When intent cannot be determined without verifying the masked domain/sender, choose **`uncertain`**.

**Good vs. Weak `reason` examples:**
- Good: `"Requests off-platform WhatsApp contact for Rs 1000-3000/day part-time job with brand impersonation"`
- Good: `"One-way OTP notice with 15-min expiry and do-not-share warning; no credential ask"`
- Good: `"Stock-tip commentary only; no deposit demand, guaranteed return, or fraudulent pretext visible"`
- Good: `"Masked <URL_SHORT> for balance check without sender header; insufficient evidence to confirm authenticity"`
- Weak: `"Looks spammy"`, `"Too long"`, `"Raw spam"`, `"Maybe scam"`

---

## 5. Saving & Submitting Completed Files

1. Save as **`.xlsx`** (preserving formulas & formatting) — do **not** overwrite the original blank template if you want a clean backup; submit your completed copy to the coordinator with a clear filename containing your Reviewer ID.
2. Confirm on **`Progress_Summary`**:
   - `Status: pending` = `0`
   - `Label: (blank / unannotated)` = `0`
   - `Total Records in Queue` = `780`
3. Record your submission date, file name, and counts in [ANNOTATION_PROGRESS_TRACKER.md](ANNOTATION_PROGRESS_TRACKER.md) **without** entering your label breakdown if the other reviewer has not yet submitted.
4. Once **both** files are submitted, the coordinator runs `reconcile_dual_annotations.py` to validate taxonomy compliance, calculate Cohen's $\kappa$, emit `reconciled_consensus.csv`, and quarantine every disagreement into `adjudication_queue.csv` for a 3rd adjudicator.

---

## 6. CSV Alternative (Optional)

If annotating in a CSV editor instead of Excel, follow the exact same rules using `reviewer_a_annotation.csv` / `reviewer_b_annotation.csv`:
- Save in **UTF-8** encoding.
- Preserve exact quoting, commas, header names, and all `780` rows.
- Exact spelling & capitalization must match [annotation_taxonomy_v1.json](annotation_taxonomy_v1.json).
