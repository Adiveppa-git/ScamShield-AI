"""Reusable message text normalization and un-fitted TF-IDF factory.

Designed for identical execution during training (Milestone 5) and future
real-time inference (Milestone 6). Preserves original casing, punctuation,
currency symbols, numbers, phone numbers, URLs, HTML entities, and scam cues.
"""

from __future__ import annotations

from typing import Literal

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ml.common.text_preprocessing import normalize_single_line

MESSAGE_TFIDF_WORD_CONFIG: dict[str, object] = {
    "analyzer": "word",
    "ngram_range": (1, 2),
    "min_df": 2,
    "max_df": 0.95,
    "max_features": 10000,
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

MESSAGE_TFIDF_CHAR_CONFIG: dict[str, object] = {
    "analyzer": "char_wb",
    "ngram_range": (3, 5),
    "min_df": 2,
    "max_df": 0.95,
    "max_features": 15000,
    "lowercase": True,
    "strip_accents": None,
    "sublinear_tf": True,
    "norm": "l2",
    "use_idf": True,
    "smooth_idf": True,
    "dtype": np.float32,
}


def normalize_message_text(message: object) -> str:
    """Deterministically normalize SMS/social-media message text (Unicode NFC)."""
    return normalize_single_line(message)


def build_message_tfidf_vectorizer(
    mode: Literal["word", "char_wb"] = "word",
) -> TfidfVectorizer:
    """Return an un-fitted TfidfVectorizer configured for message classification.

    IMPORTANT: Fit ONLY on the training split after Task 4.6 completes.
    """
    if mode == "word":
        return TfidfVectorizer(**MESSAGE_TFIDF_WORD_CONFIG)
    if mode == "char_wb":
        return TfidfVectorizer(**MESSAGE_TFIDF_CHAR_CONFIG)
    raise ValueError(f"Unsupported message TF-IDF mode: {mode!r} (expected 'word' or 'char_wb').")
