# ScamShield AI — Message Detection V3 (Phase 5C)
# Annotation Progress Tracker

> **Status:** `READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED`  
> **Important:** All reviewer progress fields below are **intentionally blank**. Do NOT enter estimated, synthetic, or pre-filled counts. Update **only** with verified human submission facts. Keep Reviewer A and Reviewer B label distributions hidden from one another until **both** files are submitted.

---

## 1. Queue Baseline

| Field | Value |
|---|---|
| Dataset Source ID | `india_spam_sms_junioralive` |
| Source Queue File | `india_sms_uncertain_review_queue.csv` |
| Queue Record Count | `780` |
| Taxonomy Version | `phase5c_annotation_v1` |
| Target Agreement | Cohen's $\kappa \ge 0.85$ |
| Current Status | `READY_FOR_HUMAN_REVIEW_NO_ANNOTATIONS_SUBMITTED` |

---

## 2. Independent Dual-Annotation Assignment

| Field | Reviewer A | Reviewer B |
|---|---|---|
| Reviewer ID *(must be unique & distinct)* | | |
| Reviewer Name / Role *(optional)* | | |
| Assigned File | `reviewer_a_annotation.xlsx` / `.csv` | `reviewer_b_annotation.xlsx` / `.csv` |
| Row Order | Source order (`780` rows) | Shuffled (`seed=20261231`, `780` rows) |
| Onboarding Guide Read? (`Yes/No`) | | |
| Reviewer Instructions Read? (`Yes/No`) | | |
| Annotation Start Date (UTC / IST) | | |
| Last Checkpoint Date | | |
| Rows Completed (`0–780`) | | |
| Rows Pending (`0–780`) | | |
| Rows `skipped_unclear` | | |
| Final Submission Date | | |
| Submitted Filename | | |
| Submitted File SHA-256 | | |
| Independence Confirmed? (`Yes/No`) | | |

---

## 3. Reconciliation & Agreement Check *(Populate ONLY After Both Files Submitted)*

| Metric | Value |
|---|---|
| Reconciliation Run Date | |
| Reconciliation Script Used | `reconcile_dual_annotations.py` |
| Validation Passed? (`Yes/No`) | |
| Validation Errors (if any) | |
| Overlapping Completed Records (`n`) | |
| 3-Class Observed Agreement ($P_o$) | |
| 3-Class Expected Agreement ($P_e$) | |
| **3-Class Cohen's $\kappa$** (`scam`/`legitimate`/`uncertain`) | |
| Landis & Koch Band | |
| Meets Project Target ($\kappa \ge 0.85$)? | |
| Binary-Only Cohen's $\kappa$ (`scam`/`legitimate`) | |
| Subcategory Exact Agreement Rate | |
| Unanimous Consensus Records (`reconciled_consensus.csv`) | |
| Quarantined Disagreements (`adjudication_queue.csv`) | |
| — `binary_conflict_scam_vs_legitimate` | |
| — `binary_vs_uncertain` | |

---

## 4. Third-Party Adjudication *(Populate ONLY If Disagreements Exist)*

| Field | Value |
|---|---|
| Adjudicator ID *(distinct from A & B)* | |
| Adjudication Start Date | |
| Adjudication Completion Date | |
| Final Resolved `scam` (`1`) | |
| Final Resolved `legitimate` (`0`) | |
| Retained as `uncertain` (`null`) | |
| Adjudication Output Filename | |
| Adjudication File SHA-256 | |

---

## 5. Final Sign-Off Checklist *(Leave Unchecked Until Complete)*

- [ ] Both independent reviewers completed all `780` records with distinct `reviewer_id` values.
- [ ] Zero blank `primary_label`, `reason`, `evidence_confidence`, or `pending` rows remain.
- [ ] `reconcile_dual_annotations.py` passed validation with zero errors.
- [ ] Actual Cohen's $\kappa$ calculated and logged from real human submissions.
- [ ] All disagreements quarantined and adjudicated (ambiguous cases retained as `uncertain`).
- [ ] Raw datasets, Phase 5B files, and V1/V2 ML artifacts re-verified untouched.
- [ ] Ready for coordinator approval before any dataset merge or training phase.
