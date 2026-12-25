"""Reusable email text normalization and un-fitted TF-IDF factory.

Designed for identical execution during training (Milestone 5) and future
real-time inference (Milestone 6). Does NOT fit any vectorizer on data and
does NOT use `receiver` missingness as a classification feature.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ml.common.text_preprocessing import normalize_multiline, normalize_single_line

EMAIL_TFIDF_WORD_CONFIG: dict[str, object] = {
    "analyzer": "word",
    "ngram_range": (1, 2),
    "min_df": 2,
    "max_df": 0.95,
    "max_features": 20000,
    "lowercase": True,
    "strip_accents": None,
    "stop_words": None,
    "token_pattern": r"(?u)\b\w+\b",
    "sublinear_tf": True,
    "norm": "l2",
    "use_idf": True,
    "smooth_idf": True,
    "dtype": np.float32,
}

EMAIL_TFIDF_CHAR_CONFIG: dict[str, object] = {
    "analyzer": "char_wb",
    "ngram_range": (3, 5),
    "min_df": 3,
    "max_df": 0.95,
    "max_features": 30000,
    "lowercase": True,
    "strip_accents": None,
    "sublinear_tf": True,
    "norm": "l2",
    "use_idf": True,
    "smooth_idf": True,
    "dtype": np.float32,
}


def normalize_email_subject(subject: object) -> str:
    """Normalize email subject as a single-line Unicode NFC string."""
    return normalize_single_line(subject)


def normalize_email_body(body: object) -> str:
    """Normalize email body preserving URLs, punctuation, and U+FFFD markers."""
    return normalize_multiline(body)


def combine_email_text(subject: object, body: object) -> str:
    """Build deterministic combined email text suitable for TF-IDF.

    Format:
        - Both present : "Subject: <subject_normalized>\\n\\n<body_normalized>"
        - Subject empty: "<body_normalized>"
        - Body empty   : "Subject: <subject_normalized>" (defensive inference case)
        - Both empty   : ""

    Intentionally excludes `receiver` to prevent missingness-based bias.
    """
    subj_norm = normalize_email_subject(subject)
    body_norm = normalize_email_body(body)
    if subj_norm and body_norm:
        return f"Subject: {subj_norm}\n\n{body_norm}"
    if body_norm:
        return body_norm
    if subj_norm:
        return f"Subject: {subj_norm}"
    return ""


def build_email_tfidf_vectorizer(
    mode: Literal["word", "char_wb"] = "word",
) -> TfidfVectorizer:
    """Return an un-fitted TfidfVectorizer configured for email classification.

    IMPORTANT: Fit ONLY on the training split after Task 4.6 completes.
    """
    if mode == "word":
        return TfidfVectorizer(**EMAIL_TFIDF_WORD_CONFIG)
    if mode == "char_wb":
        return TfidfVectorizer(**EMAIL_TFIDF_CHAR_CONFIG)
    raise ValueError(f"Unsupported email TF-IDF mode: {mode!r} (expected 'word' or 'char_wb').")
