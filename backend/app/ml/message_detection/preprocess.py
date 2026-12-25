"""Milestone 4, Task 4.2 — Message Dataset Cleaning (SMS Spam Collection).

Reads the original raw SMS Spam Collection file using `csv.QUOTE_NONE` (so
unescaped double quotes cannot merge records), verifies all 5,574 rows are
loaded, applies conservative text and whitespace cleaning while preserving the
original message text, labels (`ham`/`spam`), punctuation, numbers, currency
symbols, URLs, and scam keywords, retains all duplicate records for documented
handling before train/test splitting, and writes:

    backend/datasets/processed/message/messages_cleaned.csv

No label encoding, train/test split, TF-IDF vectorization, or model training
is performed here.
"""

from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

import pandas as pd

# Resolve project paths relative to this script location
BACKEND_DIR = Path(__file__).resolve().parents[3]
RAW_PATH = BACKEND_DIR / "datasets" / "raw" / "message" / "extracted" / "SMSSpamCollection"
OUTPUT_DIR = BACKEND_DIR / "datasets" / "processed" / "message"
CLEANED_PATH = OUTPUT_DIR / "messages_cleaned.csv"

EXPECTED_RAW_ROWS = 5574
VALID_LABELS = {"ham", "spam"}

# Remove ASCII control characters except \n, \r, and \t (whitespace handled separately)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HORIZONTAL_WS_RE = re.compile(r"[ \t]+")
URL_SUBSTRING_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
SCAM_KEYWORD_RE = re.compile(
    r"\b(?:free|win|winner|urgent|prize|claim|bank|account|otp|verify|call|txt|text|cash|awarded)\b",
    re.IGNORECASE,
)


def md5_file(path: Path) -> str:
    """Compute uppercase MD5 hex digest for integrity verification."""
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def clean_message_text(value: object) -> str:
    """Conservatively clean message text without removing scam indicators."""
    if pd.isna(value):
        return ""
    text = str(value)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = text.replace("\xa0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    text = HORIZONTAL_WS_RE.sub(" ", text)
    return text.strip()


def clean_message_dataset(
    raw_path: Path = RAW_PATH,
    output_path: Path = CLEANED_PATH,
) -> dict[str, object]:
    """Load, inspect, clean, validate, and save SMS Spam Collection dataset."""
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw dataset not found: {raw_path}")

    raw_md5_before = md5_file(raw_path)

    # Mandatory QUOTE_NONE parsing so literal double quotes do not merge rows
    raw_df = pd.read_csv(
        raw_path,
        sep="\t",
        header=None,
        names=["label", "message"],
        quoting=csv.QUOTE_NONE,
        encoding="utf-8",
    )

    # Fail immediately if row count does not match expected 5,574 records
    if len(raw_df) != EXPECTED_RAW_ROWS:
        raise ValueError(
            f"Expected {EXPECTED_RAW_ROWS} records with QUOTE_NONE, got {len(raw_df)}. "
            "Stopping without modifying or dropping records."
        )

    # Check missing values and labels strictly
    if raw_df["label"].isnull().any() or raw_df["message"].isnull().any():
        raise ValueError(
            f"Unexpected missing values in raw dataset: {raw_df.isnull().sum().to_dict()}"
        )

    raw_df["label"] = raw_df["label"].astype(str).str.strip()
    unexpected_labels = set(raw_df["label"].unique()) - VALID_LABELS
    if unexpected_labels:
        raise ValueError(f"Unexpected labels found: {sorted(unexpected_labels)}")

    raw_messages = raw_df["message"].astype(str)
    cleaned_messages = raw_messages.apply(clean_message_text)

    # Preserve original message alongside cleaned message (and keep string labels)
    cleaned_df = pd.DataFrame(
        {
            "label": raw_df["label"],
            "message_original": raw_messages,
            "message": cleaned_messages,
        }
    )

    # Verify no empty/whitespace-only messages exist; remove only if truly empty
    empty_mask = cleaned_df["message"] == ""
    removed_empty = int(empty_mask.sum())
    if removed_empty > 0:
        cleaned_df = cleaned_df.loc[~empty_mask].reset_index(drop=True)

    # Duplicates are intentionally retained here and documented for pre-split handling
    raw_dupes = int(raw_df.duplicated(subset=["label", "message"]).sum())
    raw_dupes_by_label = {
        str(k): int(v)
        for k, v in raw_df[raw_df.duplicated(subset=["label", "message"])]["label"]
        .value_counts()
        .to_dict()
        .items()
    }
    raw_unique_msgs = int(raw_df["message"].nunique())
    raw_conflicts = int((raw_df.groupby("message")["label"].nunique() > 1).sum())

    cleaned_dupes = int(cleaned_df.duplicated(subset=["label", "message"]).sum())
    cleaned_dupes_by_label = {
        str(k): int(v)
        for k, v in cleaned_df[cleaned_df.duplicated(subset=["label", "message"])]["label"]
        .value_counts()
        .to_dict()
        .items()
    }
    cleaned_unique_msgs = int(cleaned_df["message"].nunique())
    cleaned_conflicts = int((cleaned_df.groupby("message")["label"].nunique() > 1).sum())

    # Save cleaned CSV with standard RFC 4180 quoting so literal quotes round-trip safely
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(
        output_path,
        index=False,
        encoding="utf-8",
        lineterminator="\n",
        quoting=csv.QUOTE_MINIMAL,
    )

    # Confirm raw file remains unchanged
    raw_md5_after = md5_file(raw_path)
    if raw_md5_after != raw_md5_before:
        raise RuntimeError("RAW DATASET CHECKSUM CHANGED! Aborting.")

    # Round-trip reload validation
    reloaded = pd.read_csv(output_path, keep_default_na=False, encoding="utf-8")
    if list(reloaded.columns) != ["label", "message_original", "message"]:
        raise ValueError(f"Reloaded columns mismatch: {list(reloaded.columns)}")
    if len(reloaded) != len(cleaned_df):
        raise ValueError(f"Reloaded row count mismatch: {len(reloaded)} vs {len(cleaned_df)}")
    if not (reloaded["label"].astype(str).equals(cleaned_df["label"].astype(str))):
        raise ValueError("Round-trip mismatch in `label` column.")
    if not (reloaded["message_original"].astype(str).equals(cleaned_df["message_original"].astype(str))):
        raise ValueError("Round-trip mismatch in `message_original` column.")
    if not (reloaded["message"].astype(str).equals(cleaned_df["message"].astype(str))):
        raise ValueError("Round-trip mismatch in `message` column.")

    # Count preserved indicators
    indicator_chars = ["!", "?", "$", "£", "%", "+", "*", ":", '"']
    char_counts_raw = {ch: int(raw_messages.str.count(re.escape(ch)).sum()) for ch in indicator_chars}
    char_counts_clean = {
        ch: int(reloaded["message"].astype(str).str.count(re.escape(ch)).sum())
        for ch in indicator_chars
    }

    return {
        "raw_rows": int(len(raw_df)),
        "cleaned_rows": int(len(reloaded)),
        "raw_cols": int(raw_df.shape[1]),
        "cleaned_cols": int(reloaded.shape[1]),
        "removed_empty": removed_empty,
        "labels_raw": {str(k): int(v) for k, v in raw_df["label"].value_counts().to_dict().items()},
        "labels_cleaned": {
            str(k): int(v) for k, v in reloaded["label"].value_counts().to_dict().items()
        },
        "raw_dupes": raw_dupes,
        "raw_dupes_by_label": raw_dupes_by_label,
        "raw_unique_msgs": raw_unique_msgs,
        "raw_conflicts": raw_conflicts,
        "cleaned_dupes": cleaned_dupes,
        "cleaned_dupes_by_label": cleaned_dupes_by_label,
        "cleaned_unique_msgs": cleaned_unique_msgs,
        "cleaned_conflicts": cleaned_conflicts,
        "rows_modified_by_cleaning": int((raw_messages != cleaned_messages).sum()),
        "urls_raw": int(raw_messages.str.contains(URL_SUBSTRING_RE).sum()),
        "urls_cleaned": int(reloaded["message"].astype(str).str.contains(URL_SUBSTRING_RE).sum()),
        "keywords_raw": int(raw_messages.str.contains(SCAM_KEYWORD_RE).sum()),
        "keywords_cleaned": int(reloaded["message"].astype(str).str.contains(SCAM_KEYWORD_RE).sum()),
        "digits_raw": int(raw_messages.str.contains(r"\d", regex=True).sum()),
        "digits_cleaned": int(reloaded["message"].astype(str).str.contains(r"\d", regex=True).sum()),
        "char_counts_raw": char_counts_raw,
        "char_counts_clean": char_counts_clean,
        "control_chars_remaining": int(
            reloaded["message"].astype(str).apply(lambda x: bool(CONTROL_CHAR_RE.search(x))).sum()
        ),
        "multi_spaces_remaining": int(
            reloaded["message"].astype(str).str.contains(r"  +", regex=True).sum()
        ),
        "lead_trail_remaining": int(
            (reloaded["message"].astype(str) != reloaded["message"].astype(str).str.strip()).sum()
        ),
        "raw_md5_before": raw_md5_before,
        "raw_md5_after": raw_md5_after,
        "raw_unchanged": raw_md5_before == raw_md5_after,
        "output_path": str(output_path),
        "output_size_bytes": int(output_path.stat().st_size),
        "output_md5": md5_file(output_path),
    }


if __name__ == "__main__":
    r = clean_message_dataset()
    print("=" * 65)
    print("SCAMSHIELD AI - MESSAGE DATASET CLEANING (TASK 4.2)")
    print("=" * 65)
    print(f"Raw shape          : ({r['raw_rows']}, {r['raw_cols']})")
    print(f"Cleaned shape      : ({r['cleaned_rows']}, {r['cleaned_cols']})")
    print(f"Rows modified      : {r['rows_modified_by_cleaning']}")
    print(f"Empty removed      : {r['removed_empty']}")
    print(f"Raw labels         : {r['labels_raw']}")
    print(f"Cleaned labels     : {r['labels_cleaned']}")
    print(f"Raw exact dupes    : {r['raw_dupes']} {r['raw_dupes_by_label']} | unique={r['raw_unique_msgs']} | conflicts={r['raw_conflicts']}")
    print(f"Cleaned exact dupes: {r['cleaned_dupes']} {r['cleaned_dupes_by_label']} | unique={r['cleaned_unique_msgs']} | conflicts={r['cleaned_conflicts']}")
    print(f"URLs in message    : raw={r['urls_raw']} | cleaned={r['urls_cleaned']}")
    print(f"Scam keywords      : raw={r['keywords_raw']} | cleaned={r['keywords_cleaned']}")
    print(f"Digits in message  : raw={r['digits_raw']} | cleaned={r['digits_cleaned']}")
    print(f"Punctuation match  : {r['char_counts_raw'] == r['char_counts_clean']}")
    print(f"Ctrl / multi-sp / lt remaining: {r['control_chars_remaining']} / {r['multi_spaces_remaining']} / {r['lead_trail_remaining']}")
    print(f"Raw MD5 before     : {r['raw_md5_before']}")
    print(f"Raw MD5 after      : {r['raw_md5_after']}")
    print(f"Raw unchanged      : {r['raw_unchanged']}")
    print(f"Output path        : {r['output_path']}")
    print(f"Output size (bytes): {r['output_size_bytes']}")
    print(f"Output MD5         : {r['output_md5']}")
