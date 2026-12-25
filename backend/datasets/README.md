# ScamShield AI - Dataset Documentation

## 1. Overview

This directory contains the raw datasets collected for the ScamShield AI project.

The datasets support three detection modules:
- Email phishing detection
- SMS and social-media scam message detection
- Malicious URL detection

The original downloaded datasets are preserved without modification.

## 2. Dataset Summary

| Dataset | Records | Columns | Missing Cells | Duplicate Rows |
|---|---:|---:|---:|---:|
| CEAS_08 Email | 39,154 | 7 | 490 | 0 |
| SMS Spam Collection | 5,572 | 2 | 0 | 403 |
| PhiUSIIL URL | 235,795 | 56 | 0 | 0 |

Total records collected: 280,521.

## 3. Email Dataset - CEAS_08

- File: raw/email/CEAS_08.csv
- Source: Zenodo, record 8339691
- Records: 39,154
- Columns: 7
- Label column: label
- Label 0: Legitimate
- Label 1: Phishing
- Missing receiver values: 462
- Missing subject values: 28
- Duplicate rows: 0

## 4. SMS Spam Collection

- File: raw/message/extracted/SMSSpamCollection
- Source: UCI Machine Learning Repository
- Records: 5,572
- Columns: 2
- Label column: label
- ham: Legitimate (4,825)
- spam: Spam (747)
- Missing values: 0
- Duplicate rows: 403

Duplicate messages will be investigated during preprocessing.

## 5. URL Dataset - PhiUSIIL

- File: raw/url/extracted/PhiUSIIL_Phishing_URL_Dataset.csv
- Source: UCI Machine Learning Repository
- Records: 235,795
- Columns: 56
- Label column: label
- Label 0: Phishing (100,945)
- Label 1: Legitimate (134,850)
- Missing values: 0
- Duplicate rows: 0

The dataset contains both URL-derived and webpage-derived features.
The initial URL detection model will use only features that can be
reproduced from the submitted URL without visiting the website.

## 6. Dataset Quality Observations

### Email
- 490 missing cells across receiver and subject.
- No duplicate rows.
- Label distribution is moderately balanced.

### SMS
- No missing values.
- 403 duplicate rows.
- Dataset has a higher proportion of legitimate messages.

### URL
- No missing values.
- No duplicate rows.
- URL and webpage features must be separated before model training.

## 7. Data Handling Rules

1. Preserve original raw datasets.
2. Perform cleaning only on separate processed copies.
3. Do not open submitted URLs during URL analysis.
4. Investigate duplicate messages before deciding how to handle them.
5. Avoid data leakage during training and evaluation.
6. Verify label mappings separately for each dataset.
7. Record all preprocessing decisions.

## 8. Licensing and Attribution

- CEAS_08: Refer to the original Zenodo record and its stated license.
- SMS Spam Collection: UCI Machine Learning Repository, CC BY 4.0.
- PhiUSIIL: Refer to the UCI dataset page for its license and citation requirements.

Check the original source terms before redistributing datasets.

## 9. Verification

Automated dataset verification script:

datasets/verify_datasets.py

Inventory file:

datasets/dataset_inventory.csv

All three datasets passed the initial verification checks.

## 10. Current Status

Dataset collection and initial inspection are completed.

Next milestone: Data cleaning and preprocessing.
