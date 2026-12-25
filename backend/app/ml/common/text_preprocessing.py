"""Shared deterministic text preprocessing helpers for ScamShield AI.

Reusable across both offline dataset preparation (Milestone 4), ML training
(Milestone 5), and future real-time inference (Milestone 6).

Unicode Policy:
    Applies canonical composition (`unicodedata.normalize("NFC", text)`).
    NFC standardizes canonically equivalent character sequences without
    stripping accents, currency symbols (`$`, `£`), punctuation, URLs,
    email addresses, numbers, HTML entities, or `U+FFFD` replacement markers.
"""

from __future__ import annotations

import math
import re
import unicodedata

# Strip non-printable ASCII control chars except \n, \r, and \t (handled as whitespace)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HORIZONTAL_WS_RE = re.compile(r"[ \t]+")
EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")


def to_safe_str(value: object) -> str:
    """Safely convert any input (including None / NaN) to a Python string."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value)


def normalize_unicode_nfc(text: str) -> str:
    """Apply deterministic Unicode NFC normalization without altering meaning."""
    return unicodedata.normalize("NFC", text)


def normalize_single_line(value: object) -> str:
    """Deterministically normalize single-line text while preserving content.

    Steps:
        1. Safe conversion (None/NaN -> "").
        2. Unicode NFC normalization.
        3. Normalize line endings (\\r\\n, \\r, \\n) and \\xa0 to ASCII space.
        4. Remove non-printable ASCII control characters.
        5. Collapse repeated horizontal spaces/tabs to a single space.
        6. Strip leading and trailing whitespace.
    """
    text = to_safe_str(value)
    if not text:
        return ""
    text = normalize_unicode_nfc(text)
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    text = text.replace("\xa0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    text = HORIZONTAL_WS_RE.sub(" ", text)
    return text.strip()


def normalize_multiline(value: object) -> str:
    """Deterministically normalize multiline text while preserving structure.

    Steps:
        1. Safe conversion (None/NaN -> "").
        2. Unicode NFC normalization.
        3. Normalize line endings (\\r\\n, \\r) to \\n and \\xa0 to ASCII space.
        4. Remove non-printable ASCII control characters.
        5. Collapse repeated horizontal spaces/tabs to a single space.
        6. Trim leading/trailing spaces on each line.
        7. Collapse 3+ consecutive newlines to a single blank line (\\n\\n).
        8. Strip leading and trailing whitespace.
    """
    text = to_safe_str(value)
    if not text:
        return ""
    text = normalize_unicode_nfc(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\xa0", " ")
    text = CONTROL_CHAR_RE.sub("", text)
    text = HORIZONTAL_WS_RE.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    text = EXCESS_NEWLINES_RE.sub("\n\n", text)
    return text.strip()
