"""Reusable static URL feature extraction and validation module.

Designed for identical execution during training (Milestone 5) and future
real-time inference (Milestone 6). Uses Python standard-library parsing ONLY:
    - ZERO network requests
    - ZERO DNS lookups
    - ZERO webpage fetching or external reputation calls
    - ZERO corpus-derived leakage features (`URLSimilarityIndex`, etc.)
"""

from __future__ import annotations

import ipaddress
import math
import re
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pandas as pd

STATIC_FEATURE_COLUMNS: list[str] = [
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

BINARY_FEATURE_COLUMNS: list[str] = [
    "has_ip_address",
    "has_at_symbol",
    "has_suspicious_pattern",
    "is_https",
    "is_http",
    "has_url_encoding",
    "has_punycode",
]

PERCENT_ENCODING_RE = re.compile(r"%[0-9a-fA-F]{2}")
SUSPICIOUS_PATTERN_RE = re.compile(
    r"(?:login|signin|verify|account|update|secure|confirm|password|webscr|suspend|billing)",
    re.IGNORECASE,
)


def _safe_url_str(url: object) -> str:
    if url is None:
        return ""
    if isinstance(url, float) and math.isnan(url):
        return ""
    return str(url)


def is_valid_ip_host(hostname: str) -> bool:
    """Return True if hostname is a syntactically valid IPv4 or IPv6 address."""
    if not hostname:
        return False
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        return False


def count_subdomains(hostname: str, is_ip: bool) -> int:
    """Conservative dot-label subdomain count without external PSL lookups."""
    if not hostname or is_ip:
        return 0
    labels = [part for part in hostname.strip(".").split(".") if part]
    return max(len(labels) - 2, 0)


def extract_static_url_features(url: object) -> dict[str, int]:
    """Extract the 16 reproducible static URL features purely from a URL string.

    Malformed URLs and empty/None inputs are handled safely without raising.
    """
    text = _safe_url_str(url)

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


def validate_url_feature_dataframe(df: pd.DataFrame) -> dict[str, object]:
    """Validate schema, numeric integrity, binary values, and full reproducibility."""
    missing_cols = [c for c in ["URL", "label"] + STATIC_FEATURE_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required URL feature columns: {missing_cols}")

    nan_counts = {c: int(df[c].isnull().sum()) for c in STATIC_FEATURE_COLUMNS}
    inf_counts = {
        c: int(np.isinf(pd.to_numeric(df[c], errors="coerce").fillna(0)).sum())
        for c in STATIC_FEATURE_COLUMNS
    }
    neg_counts = {
        c: int((pd.to_numeric(df[c], errors="coerce") < 0).sum())
        for c in STATIC_FEATURE_COLUMNS
    }
    invalid_binary = {
        c: sorted(set(pd.to_numeric(df[c], errors="coerce").dropna().unique()) - {0, 1})
        for c in BINARY_FEATURE_COLUMNS
    }
    both_schemes = int(((df["is_https"] == 1) & (df["is_http"] == 1)).sum())
    neither_scheme = int(((df["is_https"] == 0) & (df["is_http"] == 0)).sum())

    # Full-dataset reproducibility comparison against fresh extraction
    fresh_df = pd.DataFrame(
        [extract_static_url_features(u) for u in df["URL"].astype(str).tolist()],
        columns=STATIC_FEATURE_COLUMNS,
    )
    repro_mismatches = {}
    for col in STATIC_FEATURE_COLUMNS:
        orig_vals = pd.to_numeric(df[col], errors="raise").astype("int64").to_numpy()
        fresh_vals = fresh_df[col].astype("int64").to_numpy()
        diff = int((orig_vals != fresh_vals).sum())
        if diff > 0:
            repro_mismatches[col] = diff

    return {
        "rows": int(len(df)),
        "cols": int(df.shape[1]),
        "nan_total": int(sum(nan_counts.values())),
        "inf_total": int(sum(inf_counts.values())),
        "negative_total": int(sum(neg_counts.values())),
        "invalid_binary": {k: v for k, v in invalid_binary.items() if v},
        "both_schemes_count": both_schemes,
        "neither_scheme_count": neither_scheme,
        "repro_mismatches_by_col": repro_mismatches,
        "repro_exact_match": len(repro_mismatches) == 0,
    }
