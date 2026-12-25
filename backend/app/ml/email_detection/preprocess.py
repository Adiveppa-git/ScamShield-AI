"""Milestone 4, Task 4.1 — Email Dataset Cleaning (CEAS_08).

Reads the original raw email dataset without modifying it, applies conservative
text and whitespace cleaning that preserves URLs and phishing punctuation,
handles missing `receiver` and `subject` values without dropping valid emails,
and writes the cleaned dataset to:

    backend/datasets/processed/email/email_cleaned.csv

No train/test split, TF-IDF vectorization, or model training is performed here.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pandas as pd

# Resolve project paths relative to this script location
BACKEND_DIR = Path(__file__).resolve().parents[3]
RAW_PATH = BACKEND_DIR / "datasets" / "raw" / "email" / "CEAS_08.csv"
OUTPUT_DIR = BACKEND_DIR / "datasets" / "processed" / "email"
CLEANED_PATH = OUTPUT_DIR / "email_cleaned.csv"

EXPECTED_COLUMNS = ["sender", "receiver", "date", "subject", "body", "label", "urls"]
VALID_LABELS = {0, 1}
VALID_URLS_FLAGS = {0, 1}

# Remove ASCII control characters except \n, \r, and \t (whitespace handled separately)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HORIZONTAL_WS_RE = re.compile(r"[ \t]+")
EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")
URL_SUBSTRING_RE = re.compile(r"https?://|www\.", re.IGNORECASE)


def md5_file(path: Path) -> str:
    """Compute uppercase MD5 hex digest for integrity verification."""
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def clean_single_line(value: object) -> str:
    """Clean single-line header fields (sender, receiver, date, subject)."""
    if pd.isna(value):
        return ""
    text = str(value)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = text.replace("\xa0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    text = HORIZONTAL_WS_RE.sub(" ", text)
    return text.strip()


def clean_body(value: object) -> str:
    """Conservatively clean email body while preserving URLs and punctuation."""
    if pd.isna(value):
        return ""
    text = str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\xa0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    text = HORIZONTAL_WS_RE.sub(" ", text)
    # Trim leading/trailing spaces on each line without collapsing line structure
    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = EXCESS_NEWLINES_RE.sub("\n\n", text)
    return text.strip()


def clean_email_dataset(
    raw_path: Path = RAW_PATH,
    output_path: Path = CLEANED_PATH,
) -> dict[str, object]:
    """Load, inspect, clean, validate, and save CEAS_08 email dataset."""
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw dataset not found: {raw_path}")

    raw_md5_before = md5_file(raw_path)
    raw_df = pd.read_csv(raw_path)

    # Validate expected schema before cleaning
    if list(raw_df.columns) != EXPECTED_COLUMNS:
        raise ValueError(
            f"Unexpected columns: {list(raw_df.columns)} (expected {EXPECTED_COLUMNS})"
        )

    raw_stats = {
        "rows": int(len(raw_df)),
        "cols": int(raw_df.shape[1]),
        "missing_by_col": {k: int(v) for k, v in raw_df.isnull().sum().to_dict().items()},
        "missing_total": int(raw_df.isnull().sum().sum()),
        "exact_duplicates": int(raw_df.duplicated().sum()),
        "subject_body_duplicates_raw": int(
            raw_df.duplicated(subset=["subject", "body"]).sum()
        ),
        "labels": {
            str(k): int(v)
            for k, v in raw_df["label"].value_counts(dropna=False).sort_index().to_dict().items()
        },
        "urls_in_body": int(
            raw_df["body"].fillna("").astype(str).str.contains(URL_SUBSTRING_RE).sum()
        ),
        "raw_md5_before": raw_md5_before,
    }

    # Validate labels & urls flags strictly (fail loudly rather than dropping silently)
    if raw_df["label"].isnull().any() or not set(raw_df["label"].unique()).issubset(VALID_LABELS):
        raise ValueError(f"Unexpected label values found: {raw_df['label'].unique().tolist()}")
    if raw_df["urls"].isnull().any() or not set(raw_df["urls"].unique()).issubset(VALID_URLS_FLAGS):
        raise ValueError(f"Unexpected urls flag values found: {raw_df['urls'].unique().tolist()}")

    cleaned_df = pd.DataFrame(
        {
            "sender": raw_df["sender"].apply(clean_single_line),
            "receiver": raw_df["receiver"].apply(clean_single_line),
            "date": raw_df["date"].apply(clean_single_line),
            "subject": raw_df["subject"].apply(clean_single_line),
            "body": raw_df["body"].apply(clean_body),
            "label": raw_df["label"].astype("int64"),
            "urls": raw_df["urls"].astype("int64"),
        }
    )

    # Identify and remove only invalid records (empty/missing body after cleaning)
    empty_body_mask = cleaned_df["body"] == ""
    removed_empty_body = int(empty_body_mask.sum())
    if removed_empty_body > 0:
        cleaned_df = cleaned_df.loc[~empty_body_mask].reset_index(drop=True)

    # Exact full-row deduplication (preserving distinct deliveries)
    exact_dupes_post_clean = int(cleaned_df.duplicated().sum())
    if exact_dupes_post_clean > 0:
        cleaned_df = cleaned_df.drop_duplicates().reset_index(drop=True)

    # Report (but do NOT drop) normalized (subject, body) duplicates for Milestone 5 awareness
    norm_sb_dupes = int(cleaned_df.duplicated(subset=["subject", "body"]).sum())
    dup_sb_df = cleaned_df[cleaned_df.duplicated(subset=["subject", "body"], keep=False)]
    norm_sb_conflicts = (
        int((dup_sb_df.groupby(["subject", "body"])["label"].nunique() > 1).sum())
        if len(dup_sb_df) > 0
        else 0
    )

    # Save cleaned CSV with UTF-8 encoding and LF line endings
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(output_path, index=False, encoding="utf-8", lineterminator="\n")

    # Verify raw file integrity unchanged
    raw_md5_after = md5_file(raw_path)
    if raw_md5_after != raw_md5_before:
        raise RuntimeError("RAW DATASET CHECKSUM CHANGED! Aborting.")

    # Round-trip reload validation (keep_default_na=False checks true missing strings)
    reloaded = pd.read_csv(output_path, keep_default_na=False)
    reloaded["label"] = reloaded["label"].astype("int64")
    reloaded["urls"] = reloaded["urls"].astype("int64")

    ctrl_remaining = {
        col: int(reloaded[col].astype(str).apply(lambda x: bool(CONTROL_CHAR_RE.search(x))).sum())
        for col in ["sender", "receiver", "date", "subject", "body"]
    }

    cleaned_stats = {
        "rows": int(len(reloaded)),
        "cols": int(reloaded.shape[1]),
        "removed_empty_body": removed_empty_body,
        "removed_exact_dupes": exact_dupes_post_clean,
        "empty_strings_by_col": {
            col: int((reloaded[col].astype(str) == "").sum())
            for col in ["sender", "receiver", "date", "subject", "body"]
        },
        "nulls_default_read_by_col": {
            k: int(v) for k, v in pd.read_csv(output_path).isnull().sum().to_dict().items()
        },
        "nulls_keep_default_na_false": int(reloaded.isnull().sum().sum()),
        "exact_duplicates_final": int(reloaded.duplicated().sum()),
        "subject_body_duplicates_retained": norm_sb_dupes,
        "subject_body_label_conflicts": norm_sb_conflicts,
        "labels": {
            str(k): int(v)
            for k, v in reloaded["label"].value_counts(dropna=False).sort_index().to_dict().items()
        },
        "urls_in_body": int(
            reloaded["body"].astype(str).str.contains(URL_SUBSTRING_RE).sum()
        ),
        "control_chars_remaining": ctrl_remaining,
        "raw_md5_after": raw_md5_after,
        "raw_unchanged": raw_md5_before == raw_md5_after,
        "output_path": str(output_path),
    }

    return {"raw": raw_stats, "cleaned": cleaned_stats}


if __name__ == "__main__":
    results = clean_email_dataset()
    raw_s = results["raw"]
    cln_s = results["cleaned"]
    print("=" * 65)
    print("SCAMSHIELD AI - EMAIL DATASET CLEANING (TASK 4.1)")
    print("=" * 65)
    print(f"Raw shape       : ({raw_s['rows']}, {raw_s['cols']})")
    print(f"Cleaned shape   : ({cln_s['rows']}, {cln_s['cols']})")
    print(f"Raw missing     : {raw_s['missing_total']} {raw_s['missing_by_col']}")
    print(f"Cleaned empty   : {cln_s['empty_strings_by_col']}")
    print(f"Nulls (NA=False): {cln_s['nulls_keep_default_na_false']}")
    print(f"Nulls (default) : {cln_s['nulls_default_read_by_col']}")
    print(f"Exact dupes     : raw={raw_s['exact_duplicates']}, removed={cln_s['removed_exact_dupes']}, final={cln_s['exact_duplicates_final']}")
    print(f"(subj,body) dup : retained={cln_s['subject_body_duplicates_retained']}, label_conflicts={cln_s['subject_body_label_conflicts']}")
    print(f"Empty bodies rm : {cln_s['removed_empty_body']}")
    print(f"Raw labels      : {raw_s['labels']}")
    print(f"Cleaned labels  : {cln_s['labels']}")
    print(f"URLs in body    : raw={raw_s['urls_in_body']}, cleaned={cln_s['urls_in_body']}")
    print(f"Control chars   : {cln_s['control_chars_remaining']}")
    print(f"Raw MD5 before  : {raw_s['raw_md5_before']}")
    print(f"Raw MD5 after   : {cln_s['raw_md5_after']}")
    print(f"Raw unchanged   : {cln_s['raw_unchanged']}")
    print(f"Saved output    : {cln_s['output_path']}")
