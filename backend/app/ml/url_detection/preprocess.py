"""Milestone 4, Task 4.3 — Malicious URL Dataset Cleaning & Static Features.

Reads the original PhiUSIIL Phishing URL Dataset without modifying it,
excludes ALL metadata, corpus-leakage, webpage-fetched, HTML/JS/redirect, and
uncertain precomputed columns, computes reproducible static URL-only features
using Python standard-library parsing (`urllib.parse`, `ipaddress`, `re`) with
ZERO network requests, preserves all 235,795 original rows in:

    backend/datasets/processed/url/urls_cleaned.csv

and, because conflicting labels across duplicate URLs == 0, also writes a
separate deduplicated candidate file for Task 4.6 review:

    backend/datasets/processed/url/urls_dedup_candidate.csv

No TF-IDF, train/test split, model selection, or ML training is performed here.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

# Resolve project paths relative to this script location
BACKEND_DIR = Path(__file__).resolve().parents[3]
RAW_PATH = (
    BACKEND_DIR
    / "datasets"
    / "raw"
    / "url"
    / "extracted"
    / "PhiUSIIL_Phishing_URL_Dataset.csv"
)
OUTPUT_DIR = BACKEND_DIR / "datasets" / "processed" / "url"
CLEANED_PATH = OUTPUT_DIR / "urls_cleaned.csv"
DEDUP_CANDIDATE_PATH = OUTPUT_DIR / "urls_dedup_candidate.csv"

VALID_LABELS = {0, 1}
PERCENT_ENCODING_RE = re.compile(r"%[0-9a-fA-F]{2}")
SUSPICIOUS_PATTERN_RE = re.compile(
    r"(?:login|signin|verify|account|update|secure|confirm|password|webscr|suspend|billing)",
    re.IGNORECASE,
)

STATIC_FEATURE_COLUMNS = [
    "url_length",
    "domain_length",
    "num_dots",
    "num_hyphens",
    "num_digits",
    "num_special_chars",
    "num_subdomains",
    "has_ip_address",
    "has_at_symbol",
    "has_suspicious_pattern",
    "is_https",
    "is_http",
    "path_length",
    "num_query_params",
    "has_url_encoding",
    "has_punycode",
]


def md5_file(path: Path) -> str:
    """Compute uppercase MD5 hex digest for integrity verification."""
    hasher = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest().upper()


def is_valid_ip_host(hostname: str) -> bool:
    """Return True if hostname parses as a valid IPv4 or IPv6 address."""
    if not hostname:
        return False
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def count_subdomains(hostname: str, is_ip: bool) -> int:
    """Conservative dot-based subdomain count without external PSL lookups."""
    if not hostname or is_ip:
        return 0
    labels = [part for part in hostname.strip(".").split(".") if part]
    return max(len(labels) - 2, 0)


def extract_static_url_features(url: str) -> dict[str, int]:
    """Extract reproducible static features purely from the URL string.

    Never opens, visits, fetches, or resolves the URL over the network.
    Handles malformed URLs safely without raising unhandled exceptions.
    """
    text = str(url) if url is not None else ""

    try:
        parsed = urlsplit(text)
        scheme = (parsed.scheme or "").lower()
        hostname = parsed.hostname or ""
        path = parsed.path or ""
        query = parsed.query or ""
        num_query_params = len(parse_qs(query, keep_blank_values=True)) if query else 0
    except ValueError:
        scheme = ""
        hostname = ""
        path = ""
        query = ""
        num_query_params = 0

    is_ip = is_valid_ip_host(hostname)
    has_double_slash_after_scheme = "//" in (path + query)
    has_kw = bool(SUSPICIOUS_PATTERN_RE.search(path + "?" + query)) if (path or query) else False
    has_punycode = "xn--" in hostname.lower()
    has_suspicious = int(has_double_slash_after_scheme or has_kw or has_punycode)

    return {
        "url_length": len(text),
        "domain_length": len(hostname),
        "num_dots": text.count("."),
        "num_hyphens": text.count("-"),
        "num_digits": sum(1 for ch in text if "0" <= ch <= "9"),
        "num_special_chars": sum(1 for ch in text if not ch.isalnum()),
        "num_subdomains": count_subdomains(hostname, is_ip),
        "has_ip_address": int(is_ip),
        "has_at_symbol": int("@" in text),
        "has_suspicious_pattern": has_suspicious,
        "is_https": int(scheme == "https"),
        "is_http": int(scheme == "http"),
        "path_length": len(path),
        "num_query_params": num_query_params,
        "has_url_encoding": int(bool(PERCENT_ENCODING_RE.search(text))),
        "has_punycode": int(has_punycode),
    }


def clean_url_dataset(
    raw_path: Path = RAW_PATH,
    cleaned_path: Path = CLEANED_PATH,
    dedup_path: Path = DEDUP_CANDIDATE_PATH,
) -> dict[str, object]:
    """Load, audit, extract static features, validate, and save URL dataset."""
    if not raw_path.exists():
        raise FileNotFoundError(f"Raw dataset not found: {raw_path}")

    raw_md5_before = md5_file(raw_path)
    raw_df = pd.read_csv(raw_path)

    raw_rows, raw_cols = raw_df.shape
    raw_missing = int(raw_df.isnull().sum().sum())
    raw_full_dupes = int(raw_df.duplicated().sum())

    if "URL" not in raw_df.columns or "label" not in raw_df.columns:
        raise ValueError("Required columns 'URL' and/or 'label' missing from raw CSV.")

    if raw_df["label"].isnull().any() or not set(raw_df["label"].unique()).issubset(VALID_LABELS):
        raise ValueError(f"Unexpected label values: {raw_df['label'].unique().tolist()}")

    # Preserve original URL strings verbatim
    urls = raw_df["URL"].astype(str)
    orig_is_https = raw_df["IsHTTPS"].astype("int64") if "IsHTTPS" in raw_df.columns else None

    # Duplicate URL checks (exact and case+trim only; never strip path/query/trailing slash)
    exact_dup_extra = int(urls.duplicated().sum())
    exact_dup_mask_all = urls.duplicated(keep=False)
    exact_dup_rows_all = int(exact_dup_mask_all.sum())
    exact_dup_groups = int(urls[exact_dup_mask_all].nunique())
    exact_dup_extra_by_label = {
        str(k): int(v)
        for k, v in raw_df.loc[urls.duplicated(), "label"].value_counts().sort_index().to_dict().items()
    }
    exact_dup_conflicts = int(
        (raw_df.loc[exact_dup_mask_all].groupby("URL")["label"].nunique() > 1).sum()
    )

    urls_norm = urls.str.strip().str.lower()
    norm_dup_extra = int(urls_norm.duplicated().sum())
    norm_dup_conflicts = int(
        (
            raw_df.assign(_un=urls_norm)
            .loc[urls_norm.duplicated(keep=False)]
            .groupby("_un")["label"]
            .nunique()
            > 1
        ).sum()
    )

    # Extract reproducible static URL features (local string parsing only; ZERO network calls)
    features_list = [extract_static_url_features(u) for u in urls.tolist()]
    features_df = pd.DataFrame(features_list, columns=STATIC_FEATURE_COLUMNS)

    cleaned_df = pd.concat(
        [
            pd.DataFrame({"URL": urls, "label": raw_df["label"].astype("int64")}),
            features_df,
        ],
        axis=1,
    )

    # Compare original IsHTTPS vs recomputed parsed scheme
    https_mismatch_total = 0
    https_mismatch_by_label: dict[str, int] = {}
    orig_https_by_label: dict[str, dict[str, int]] = {}
    if orig_is_https is not None:
        mm_mask = orig_is_https != cleaned_df["is_https"]
        https_mismatch_total = int(mm_mask.sum())
        https_mismatch_by_label = {
            str(k): int(v)
            for k, v in cleaned_df.loc[mm_mask, "label"].value_counts().sort_index().to_dict().items()
        }
        orig_https_by_label = {
            str(lbl): {
                str(val): int(cnt)
                for val, cnt in grp["orig_https"].value_counts().sort_index().to_dict().items()
            }
            for lbl, grp in pd.DataFrame(
                {"label": cleaned_df["label"], "orig_https": orig_is_https}
            ).groupby("label")
        }

    # Save primary cleaned CSV preserving ALL original rows
    cleaned_path.parent.mkdir(parents=True, exist_ok=True)
    cleaned_df.to_csv(cleaned_path, index=False, encoding="utf-8", lineterminator="\n")

    # Save deduplicated candidate ONLY when zero label conflicts exist
    dedup_written = False
    dedup_rows = 0
    dedup_md5 = ""
    if exact_dup_conflicts == 0:
        dedup_df = cleaned_df.drop_duplicates(subset=["URL"], keep="first").reset_index(drop=True)
        dedup_df.to_csv(dedup_path, index=False, encoding="utf-8", lineterminator="\n")
        dedup_written = True
        dedup_rows = int(len(dedup_df))
        dedup_md5 = md5_file(dedup_path)

    # Verify raw checksum unchanged
    raw_md5_after = md5_file(raw_path)
    if raw_md5_after != raw_md5_before:
        raise RuntimeError("RAW DATASET CHECKSUM CHANGED! Aborting.")

    # Reload validation
    reloaded = pd.read_csv(cleaned_path, encoding="utf-8", keep_default_na=False)
    expected_out_cols = ["URL", "label"] + STATIC_FEATURE_COLUMNS
    if list(reloaded.columns) != expected_out_cols:
        raise ValueError(f"Output columns mismatch: {list(reloaded.columns)}")
    if len(reloaded) != raw_rows:
        raise ValueError(f"Output row count mismatch: {len(reloaded)} vs {raw_rows}")
    if int(reloaded.isnull().sum().sum()) != 0:
        raise ValueError("Unexpected nulls detected in cleaned output.")

    reloaded["label"] = reloaded["label"].astype("int64")
    if not set(reloaded["label"].unique()).issubset(VALID_LABELS):
        raise ValueError(f"Unexpected labels in output: {reloaded['label'].unique().tolist()}")

    # Verify reproducibility on 500 sampled rows (covering phishing, legit, IP, @, encoded, mismatch)
    sample_idx = list(range(0, len(reloaded), max(len(reloaded) // 500, 1)))[:500]
    repro_mismatches = 0
    for i in sample_idx:
        recomputed = extract_static_url_features(reloaded.loc[i, "URL"])
        for col in STATIC_FEATURE_COLUMNS:
            if int(reloaded.loc[i, col]) != int(recomputed[col]):
                repro_mismatches += 1

    # Feature positive counts for report
    binary_feature_counts = {
        col: int(reloaded[col].astype("int64").sum())
        for col in [
            "has_ip_address",
            "has_at_symbol",
            "has_suspicious_pattern",
            "is_https",
            "is_http",
            "has_url_encoding",
            "has_punycode",
        ]
    }
    scheme_by_label = {
        str(lbl): {
            "http": int(grp["is_http"].astype("int64").sum()),
            "https": int(grp["is_https"].astype("int64").sum()),
        }
        for lbl, grp in reloaded.groupby("label")
    }

    return {
        "raw_rows": int(raw_rows),
        "raw_cols": int(raw_cols),
        "cleaned_rows": int(len(reloaded)),
        "cleaned_cols": int(reloaded.shape[1]),
        "raw_missing": raw_missing,
        "raw_full_dupes": raw_full_dupes,
        "labels": {
            str(k): int(v)
            for k, v in reloaded["label"].value_counts().sort_index().to_dict().items()
        },
        "exact_dup_extra": exact_dup_extra,
        "exact_dup_rows_all": exact_dup_rows_all,
        "exact_dup_groups": exact_dup_groups,
        "exact_dup_extra_by_label": exact_dup_extra_by_label,
        "exact_dup_conflicts": exact_dup_conflicts,
        "norm_dup_extra": norm_dup_extra,
        "norm_dup_conflicts": norm_dup_conflicts,
        "orig_https_by_label": orig_https_by_label,
        "scheme_by_label": scheme_by_label,
        "https_mismatch_total": https_mismatch_total,
        "https_mismatch_by_label": https_mismatch_by_label,
        "binary_feature_counts": binary_feature_counts,
        "repro_sample_size": len(sample_idx),
        "repro_mismatches": repro_mismatches,
        "raw_md5_before": raw_md5_before,
        "raw_md5_after": raw_md5_after,
        "raw_unchanged": raw_md5_before == raw_md5_after,
        "cleaned_path": str(cleaned_path),
        "cleaned_size_bytes": int(cleaned_path.stat().st_size),
        "cleaned_md5": md5_file(cleaned_path),
        "dedup_written": dedup_written,
        "dedup_path": str(dedup_path) if dedup_written else "",
        "dedup_rows": dedup_rows,
        "dedup_size_bytes": int(dedup_path.stat().st_size) if dedup_written else 0,
        "dedup_md5": dedup_md5,
    }


if __name__ == "__main__":
    res = clean_url_dataset()
    print("=" * 65)
    print("SCAMSHIELD AI - URL DATASET CLEANING (TASK 4.3)")
    print("=" * 65)
    print(f"Raw shape             : ({res['raw_rows']}, {res['raw_cols']})")
    print(f"Cleaned shape         : ({res['cleaned_rows']}, {res['cleaned_cols']})")
    print(f"Raw missing           : {res['raw_missing']}")
    print(f"Raw full-row dupes    : {res['raw_full_dupes']}")
    print(f"Labels                : {res['labels']}")
    print(f"Exact URL dupes       : extra={res['exact_dup_extra']}, all={res['exact_dup_rows_all']}, groups={res['exact_dup_groups']}, by_label={res['exact_dup_extra_by_label']}, conflicts={res['exact_dup_conflicts']}")
    print(f"Case+trim URL dupes   : extra={res['norm_dup_extra']}, conflicts={res['norm_dup_conflicts']}")
    print(f"Orig IsHTTPS by label : {res['orig_https_by_label']}")
    print(f"Parsed scheme/label   : {res['scheme_by_label']}")
    print(f"IsHTTPS mismatches    : {res['https_mismatch_total']} {res['https_mismatch_by_label']}")
    print(f"Binary feature counts : {res['binary_feature_counts']}")
    print(f"Repro check (500 rows): mismatches={res['repro_mismatches']}")
    print(f"Raw MD5 before        : {res['raw_md5_before']}")
    print(f"Raw MD5 after         : {res['raw_md5_after']}")
    print(f"Raw unchanged         : {res['raw_unchanged']}")
    print(f"Cleaned CSV           : {res['cleaned_path']} ({res['cleaned_size_bytes']} B, MD5={res['cleaned_md5']})")
    print(f"Dedup candidate CSV   : {res['dedup_path']} (rows={res['dedup_rows']}, {res['dedup_size_bytes']} B, MD5={res['dedup_md5']})")
