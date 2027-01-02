# Category Dataset Data Quality Report (Task 12.2)

**Taxonomy Version:** `scam_category_taxonomy_v1`  
**Final Training Dataset Created:** `false` *(deferred — zero verified 10-class human annotations exist yet)*  
**Privacy Rule:** Zero raw message texts or unmasked PII values appear in this report.

## 1. Summary Counts

- **Total raw records inspected (approved real sources):** `12,624`
  - `uci_sms_train`: `3,611`
  - `uci_sms_val`: `775`
  - `mendeley_smishing_2022`: `5,971`
  - `india_spam_sms_junioralive`: `2,267`
- **Mojibake repaired rows:** `155`
- **Usability breakdown:** `{"ok": 12525, "truncated_too_short": 53, "punctuation_only": 39, "whatsapp_artifact": 6, "empty_or_null": 1}`
- **Excluded overlaps vs. sealed evaluation sets:** `{"uci_test": 883}` *(prevents leakage into `uci_test.csv` and `message_modern_canary_v1.csv`)*
- **Exact duplicates removed:** `4,495`
- **Deduplicated real records:** **`7,147`** (`0` synthetic)
- **Unique template/near-dup `group_key` clusters:** **`6,909`**
- **Template-variant groups:** `137`
- **Near-duplicate pairs (Jaccard ≥ 0.80):** `107`
- **Cross-source exact duplicate groups:** `4,110`
- **Conflicting legacy binary-label groups (quarantined):** `0`

## 2. PII Masking & Residual Audit

- **Masked token occurrences:** `{"phone": 1066, "url": 1119, "email": 30, "account_or_id": 108, "personal_name": 66, "handle": 25, "card": 15, "otp": 1}`
- **Residual raw PII matches after scrubbing:** `{}`

## 3. Source, Language & Legacy Binary Polarity (Deduplicated Pool)

- **Primary source retained:** `{"uci_sms_train": 175, "uci_sms_val": 42, "mendeley_smishing_2022": 4945, "india_spam_sms_junioralive": 1985}`
- **Language distribution:** `{"en": 7128, "numeric_or_symbol": 1, "en_in_mixed": 18}`
- **Legacy binary polarity (reference only — NOT category labels):** `{"legit": 5609, "non_legit": 1538}`

## 4. Human Annotation Queue Status

- **Queue rows (`category_annotation_queue.csv`):** `7,147`
- **Review status breakdown:** `{"pending": 7147}`
- **Existing Phase 5C Reviewer A provenance rows carried forward (read-only):** `8`
- **Verified `scam_category_taxonomy_v1` labels:** **`0` across all 10 training classes**
- **Artificial class balancing applied:** `false` (no oversampling/duplication performed)

## 5. Remaining Limitations

- Zero messages have completed dual-reviewer 10-class annotation under `scam_category_taxonomy_v1`.
- `final/category_training_dataset.csv` is intentionally NOT created to avoid presenting unlabelled/pseudo-labelled records as a completed training dataset.
- Real India-specific modern scam volume (`UPI`, `QR`, `OTP theft`, `account suspension`, `digital arrest`) remains scarce in existing approved local sources and requires targeted real collection + dual review.
