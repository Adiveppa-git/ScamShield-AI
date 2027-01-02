"""Milestone 12 Task 12.2 — Isolated Category Dataset Preparation Pipeline.

Reads ONLY verified legally approved local real datasets (read-only):
  - UCI SMS train.csv & validation.csv (test.csv is a READ-ONLY exclusion gate)
  - Mendeley Dataset_5971.zip (CC BY 4.0)
  - Indian Telecom SMS spam_ham_india.csv (MIT)
  - Phase 5C reviewer_a_annotation_completed.csv (READ-ONLY provenance reference)
  - message_modern_canary_v1.csv (READ-ONLY exclusion gate)

Never modifies raw files, Phase 5B/5C files, ML artifacts, .env, or MongoDB.
Never prints sensitive message content.
Never auto-converts binary spam/smishing labels into scam categories.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[5]
WORKSPACE = Path(__file__).resolve().parent
TAXONOMY_PATH = WORKSPACE / "taxonomy" / "scam_category_taxonomy_v1.json"

INTERMEDIATE_DIR = WORKSPACE / "intermediate"
REVIEW_DIR = WORKSPACE / "review"
REPORTS_DIR = WORKSPACE / "reports"

# Read-only input paths
UCI_TRAIN = REPO_ROOT / "backend/datasets/processed/final/message/train.csv"
UCI_VAL = REPO_ROOT / "backend/datasets/processed/final/message/validation.csv"
UCI_TEST = REPO_ROOT / "backend/datasets/processed/final/message/test.csv"
MENDELEY_ZIP = REPO_ROOT / "backend/datasets/raw/message_v3/mendeley_smishing_2022/Dataset_5971.zip"
INDIA_CSV = REPO_ROOT / "backend/datasets/raw/message_v3/india_spam_sms_junioralive/spam_ham_india.csv"
CANARY_CSV = REPO_ROOT / "backend/datasets/evaluation/message_modern_canary_v1.csv"
PHASE5C_REV_A = (
    REPO_ROOT
    / "backend/datasets/processed/message_v3/india_sms/phase5c_annotation/reviewer_a_annotation_completed.csv"
)

# ---------------------------------------------------------------------------
# Regex definitions for cleaning, language, and PII masking
# ---------------------------------------------------------------------------
MOJIBAKE_MARKERS = ("â€™", "â€œ", "â€", "Ã©", "Ã¨", "Ã", "Â£", "Â ", "â‚¹", "ï¿½")

WA_ARTIFACT_RE = re.compile(
    r"^\s*[\ufeff\u200e\u200f?]*<\s*media omitted\s*>\s*$"
    r"|^\s*[\ufeff\u200e\u200f?]*this message was deleted\.?\s*$"
    r"|^\s*[\ufeff\u200e\u200f?]*you deleted this message\.?\s*$",
    re.I,
)
NULL_LIKE_RE = re.compile(r"^\s*(?:null|nan|none|n/a)?\s*$", re.I)
PUNCT_ONLY_RE = re.compile(r"^[\W_]+$", re.UNICODE)

SHORTENER_DOMAINS = (
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "rb.gy", "cutt.ly",
    "is.gd", "shorturl.at", "tiny.cc", "forms.gle", "wa.me", "t.me", "amzn.to",
    "rebrand.ly", "lnkd.in", "bitly.com", "s.id", "v.gd", "clck.ru", "shorte.st",
    "j.mp", "bl.ink", "1drv.ms", "u.to", "linktr.ee", "m.me", "b.link", "t.ly",
    "dlvr.it", "ift.tt", "buff.ly", "snip.ly",
)

URL_RE = re.compile(
    r"(?:https?://[^\s<>\"')\]}]+|www\.[^\s<>\"')\]}]+|"
    r"\b(?:[a-zA-Z0-9-]+\.)+(?:com|in|net|org|co\.in|co\.uk|uk|us|io|xyz|top|info|biz|ly|me|gl|cc|to|ru|live|online|site|shop|club|vip|link|click|app|apk)(?:/[^\s<>\"')\]}]*)?)",
    re.I,
)
IP_URL_HOST_RE = re.compile(r"^https?://(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/|$)", re.I)
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
UPI_ID_RE = re.compile(
    r"\b[a-zA-Z0-9._-]{2,48}@(?:okaxis|okicici|oksbi|okhdfcbank|ybl|ibl|axl|paytm|upi|apl|fbl|kotak|sbi|icici|hdfc|boi|pnb|indus|federal|rbl|barodampay|jupiteraxis|sliceaxis|postbank|airtel|jio|hsbc|citi|dbs|idfcbank|aubank|yesbank)\b",
    re.I,
)
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
AADHAAR_RE = re.compile(r"\b[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}\b")
CARD_GROUPED_RE = re.compile(r"\b(?:\d{4}[\s-]){3}\d{1,4}\b")
CARD_PLAIN_RE = re.compile(r"\b\d{13,19}\b")
OTP_CTX_RE = re.compile(
    r"(\b(?:otp|one[\s-]time[\s-]?password|verification\s+code|security\s+code|login\s+code|registration\s+code|2fa\s+code|passcode|pin\s+code|mpin|cvv)\b"
    r"(?:\s+(?:is|code|for\s+\w+|number))?\s*[:=\-]?\s*)(\d{4,8})\b",
    re.I,
)
PHONE_INTL_RE = re.compile(
    r"(?<!\w)(?:\+91[\s.-]?[6-9]\d{4}[\s.-]?\d{5}|\+44[\s.-]?\d{3,4}[\s.-]?\d{3}[\s.-]?\d{3,4}|\+1[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}|\+\d{1,3}[\s.-]?\d{6,12})(?!\w)"
)
PHONE_10_RE = re.compile(r"(?<!\d)(?:0?[6-9]\d{9}|0\d{2,4}[\s-]\d{6,8})(?!\d)")
UK_MOBILE_RE = re.compile(r"(?<!\d)07\d{9}(?!\d)")
SHORTCODE_CTX_RE = re.compile(
    r"(\b(?:call|text|txt|sms|dial|ring|reply(?:\s+to)?|stop(?:\s+to)?|contact)\s+(?:on\s+|at\s+|us\s+on\s+|to\s+)?)(\d{5,8})(?!\d)",
    re.I,
)
LONG_ACCT_RE = re.compile(r"(?<!\d)\d{9,18}(?!\d)")
HANDLE_RE = re.compile(r"(?<![\w<])@[a-zA-Z][a-zA-Z0-9_]{2,30}\b")
SALUTATION_NAME_RE = re.compile(
    r"\b(Dear|Hi|Hello|Hey)\s+([A-Z][a-z]{2,18}(?:\s+[A-Z][a-z]{2,18})?)(?=[,!.\s])"
)
NON_NAME_WORDS = {
    "Customer", "Customers", "User", "Users", "Member", "Members", "Sir", "Madam",
    "Maam", "Friend", "Friends", "Winner", "Applicant", "Subscriber", "Valued",
    "Client", "Partner", "Team", "All", "Everyone", "Holder", "Account", "Owner",
    "Student", "Candidate", "Player", "Shopper", "Buyer", "Seller", "Guest",
    "Investor", "Caller", "There", "Mom", "Dad", "Bro", "Sis", "Boss", "Flipkart",
    "Amazon", "Paytm", "Phonepe", "Google", "Netflix", "Airtel", "Jio", "Vodafone",
    "Bank", "Hdfc", "Icici", "Sbi", "Axis", "Kotak", "Pnb", "Rbi",
}
HINGLISH_MARKERS = re.compile(
    r"\b(?:aapka|aapke|aapko|apna|apni|karo|karein|karen|hai|hain|nahi|nhi|mera|meri|paisa|paise|rupaye|bhai|yaar|kya|kaise|abhi|jaldi|bhejo|batao)\b",
    re.I,
)
STOP_TOKEN_RE = re.compile(r"[a-z0-9<>_]{2,}")
PLACEHOLDER_RE = re.compile(r"<(?:URL_(?:APK|IP|SHORT|HTTPS|HTTP)|EMAIL|UPI_ID|GOV_ID|CARD|OTP|PHONE|ACCT|HANDLE|NAME|NUM)>")
RESIDUAL_URL_RE = re.compile(r"https?://|\bwww\.[a-z0-9-]+", re.I)
RESIDUAL_EMAIL_RE = EMAIL_RE
RESIDUAL_PHONE_RE = re.compile(r"(?<!\d)(?:\+\d{8,13}|[6-9]\d{9}|07\d{9})(?!\d)")
RESIDUAL_CARD_RE = re.compile(r"\b(?:\d{4}[\s-]){3}\d{4}\b|\b\d{13,19}\b")
RESIDUAL_UPI_RE = UPI_ID_RE
RESIDUAL_PAN_RE = PAN_RE
RESIDUAL_AADHAAR_RE = AADHAAR_RE
RESIDUAL_LONG_NUM_RE = re.compile(r"(?<!\d)\d{10,18}(?!\d)")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def repair_mojibake(text: str) -> Tuple[str, bool]:
    if not any(m in text for m in MOJIBAKE_MARKERS):
        return text, False
    try:
        fixed = text.encode("latin-1").decode("utf-8")
        if "\ufffd" in fixed:
            return text, False
        if fixed != text and not any(m in fixed for m in MOJIBAKE_MARKERS):
            return fixed, True
        return fixed, fixed != text
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text, False


def normalize_text(text: str) -> Tuple[str, bool]:
    text = text.replace("\ufeff", "").replace("\u200e", "").replace("\u200f", "")
    text, repaired = repair_mojibake(text)
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r"[ ]{2,}", " ", text).strip()
    return text, repaired


def classify_language(text: str) -> str:
    stripped = PLACEHOLDER_RE.sub("", text)
    alpha = [ch for ch in stripped if ch.isalpha()]
    if not alpha:
        return "numeric_or_symbol"
    latin = sum(1 for ch in alpha if ord(ch) < 0x0250)
    if latin / len(alpha) < 0.70:
        return "non_latin_script"
    if HINGLISH_MARKERS.search(stripped):
        return "en_in_mixed"
    return "en"


def assess_usability(text: str) -> Tuple[bool, str]:
    if not text or NULL_LIKE_RE.match(text):
        return False, "empty_or_null"
    if WA_ARTIFACT_RE.match(text):
        return False, "whatsapp_artifact"
    if PUNCT_ONLY_RE.match(text):
        return False, "punctuation_only"
    alnum = [c for c in text if c.isalnum()]
    if len(alnum) < 3:
        return False, "truncated_too_short"
    return True, "ok"


def _classify_url_token(raw_url: str) -> str:
    low = raw_url.lower().rstrip(".,;:!?")
    if ".apk" in low.split("?")[0]:
        return "<URL_APK>"
    if IP_URL_HOST_RE.match(low):
        return "<URL_IP>"
    host = re.sub(r"^https?://", "", low).split("/")[0].split("?")[0]
    host_no_www = host[4:] if host.startswith("www.") else host
    if any(host_no_www == sd or host_no_www.endswith("." + sd) for sd in SHORTENER_DOMAINS):
        return "<URL_SHORT>"
    if low.startswith("https://"):
        return "<URL_HTTPS>"
    return "<URL_HTTP>"


def mask_pii(text: str) -> Tuple[str, Dict[str, int]]:
    counts: Dict[str, int] = defaultdict(int)

    # 1. URLs (skip strings that look like email domains inside emails by protecting emails first!)
    def repl_email(m: re.Match) -> str:
        counts["email"] += 1
        return "<EMAIL>"

    def repl_upi(m: re.Match) -> str:
        counts["upi_id"] += 1
        return "<UPI_ID>"

    # UPI IDs first (specific PSP handles), then generic emails
    text = UPI_ID_RE.sub(repl_upi, text)
    text = EMAIL_RE.sub(repl_email, text)

    def repl_url(m: re.Match) -> str:
        raw = m.group(0)
        # Do not match bare words after already-masked tokens
        if raw.startswith("<") or raw.endswith(">"):
            return raw
        counts["url"] += 1
        return _classify_url_token(raw)

    text = URL_RE.sub(repl_url, text)

    # Also catch raw IP URLs or bare http:// / https:// prefixes that URL_RE skips
    ip_url_re = re.compile(r"https?://(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/[^\s<>\"')\]}]*)?", re.I)
    def repl_ip_url(m: re.Match) -> str:
        counts["url"] += 1
        return "<URL_IP>"
    text = ip_url_re.sub(repl_ip_url, text)

    bare_scheme_re = re.compile(r"https?://(?=\s|$|[.,;:!?])", re.I)
    def repl_bare_scheme(m: re.Match) -> str:
        counts["url"] += 1
        return "<URL_HTTPS>" if m.group(0).lower().startswith("https") else "<URL_HTTP>"
    text = bare_scheme_re.sub(repl_bare_scheme, text)

    # 2. Card numbers (BEFORE Aadhaar so 16-digit cards are not partially matched as 12-digit Aadhaar!)
    def repl_card(m: re.Match) -> str:
        counts["card"] += 1
        return "<CARD>"
    text = CARD_GROUPED_RE.sub(repl_card, text)
    text = CARD_PLAIN_RE.sub(repl_card, text)

    # 3. Gov IDs: PAN & Aadhaar
    def repl_gov(m: re.Match) -> str:
        counts["gov_id"] += 1
        return "<GOV_ID>"
    text = PAN_RE.sub(repl_gov, text)
    text = AADHAAR_RE.sub(repl_gov, text)

    # 4. OTP / PIN in explicit context
    def repl_otp(m: re.Match) -> str:
        counts["otp"] += 1
        return f"{m.group(1)}<OTP>"
    text = OTP_CTX_RE.sub(repl_otp, text)

    # 5. Phones (international, 10-digit IN/UK, call/txt shortcodes)
    def repl_phone(m: re.Match) -> str:
        counts["phone"] += 1
        return "<PHONE>"
    text = PHONE_INTL_RE.sub(repl_phone, text)
    text = UK_MOBILE_RE.sub(repl_phone, text)
    text = PHONE_10_RE.sub(repl_phone, text)

    def repl_shortcode(m: re.Match) -> str:
        counts["phone"] += 1
        return f"{m.group(1)}<PHONE>"
    text = SHORTCODE_CTX_RE.sub(repl_shortcode, text)

    # 6. Long bank/account/reference numbers (9-18 digits)
    def repl_acct(m: re.Match) -> str:
        counts["account_or_id"] += 1
        return "<ACCT>"
    text = LONG_ACCT_RE.sub(repl_acct, text)

    # 7. Social handles
    def repl_handle(m: re.Match) -> str:
        counts["handle"] += 1
        return "<HANDLE>"
    text = HANDLE_RE.sub(repl_handle, text)

    # 8. Conservative personal name masking after salutation
    def repl_name(m: re.Match) -> str:
        sal, candidate = m.group(1), m.group(2)
        parts = candidate.split()
        if any(p in NON_NAME_WORDS for p in parts):
            return m.group(0)
        counts["personal_name"] += 1
        return f"{sal} <NAME>"
    text = SALUTATION_NAME_RE.sub(repl_name, text)

    return text, dict(counts)


def audit_residual_pii(text: str) -> Dict[str, int]:
    """Counts residual raw PII patterns without returning sensitive text."""
    # Ignore already-masked angle-bracket tokens
    scrubbed_tokens = PLACEHOLDER_RE.sub(" ", text)
    hits: Dict[str, int] = {}
    for label, rx in (
        ("url", RESIDUAL_URL_RE),
        ("email", RESIDUAL_EMAIL_RE),
        ("upi_id", RESIDUAL_UPI_RE),
        ("pan", RESIDUAL_PAN_RE),
        ("aadhaar", RESIDUAL_AADHAAR_RE),
        ("card", RESIDUAL_CARD_RE),
        ("phone", RESIDUAL_PHONE_RE),
        ("long_num", RESIDUAL_LONG_NUM_RE),
    ):
        found = rx.findall(scrubbed_tokens)
        if found:
            hits[label] = len(found)
    return hits


def exact_norm_key(text: str) -> str:
    t = text.lower()
    t = re.sub(r"\s+", " ", t).strip()
    return sha256_text(t)


def template_key(sanitized: str) -> str:
    t = sanitized.lower()
    t = re.sub(r"\d+(?:[.,]\d+)?", "<NUM>", t)
    t = re.sub(r"[^\w\s<>]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return sha256_text(t)[:16]


def token_set(sanitized: str) -> Set[str]:
    return set(STOP_TOKEN_RE.findall(sanitized.lower()))


def binary_polarity(source_id: str, raw_label: str) -> str:
    lbl = raw_label.strip().lower()
    if lbl in ("ham", "legitimate", "safe"):
        return "legit"
    if lbl in ("spam", "scam", "smishing"):
        return "non_legit"
    return "unknown"


# ---------------------------------------------------------------------------
# Disjoint-Set Union for template / near-duplicate clustering
# ---------------------------------------------------------------------------
class UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if ra < rb:
                self.parent[rb] = ra
            else:
                self.parent[ra] = rb


def cluster_near_duplicates(texts: List[str], threshold: float = 0.80) -> Tuple[List[str], int, int]:
    """Returns (group_keys, template_variant_groups, near_dup_pairs)."""
    n = len(texts)
    uf = UnionFind(n)
    tmpl_buckets: Dict[str, List[int]] = defaultdict(list)
    tok_sets: List[Set[str]] = []
    inv_idx: Dict[str, List[int]] = defaultdict(list)

    for i, t in enumerate(texts):
        tk = template_key(t)
        tmpl_buckets[tk].append(i)
        ts = token_set(t)
        tok_sets.append(ts)
        for tok in ts:
            inv_idx[tok].append(i)

    template_variant_groups = 0
    for idxs in tmpl_buckets.values():
        if len(idxs) > 1:
            template_variant_groups += 1
            first = idxs[0]
            for j in idxs[1:]:
                uf.union(first, j)

    # Inverted index Jaccard >= threshold (skip ultra-common tokens > 600 postings for speed)
    near_dup_pairs = 0
    max_df = 600
    for i in range(n):
        ts_i = tok_sets[i]
        if len(ts_i) < 4:
            continue
        candidates: Dict[int, int] = defaultdict(int)
        for tok in ts_i:
            postings = inv_idx[tok]
            if len(postings) > max_df:
                continue
            for j in postings:
                if j > i:
                    candidates[j] += 1
        len_i = len(ts_i)
        for j, inter in candidates.items():
            len_j = len(tok_sets[j])
            if inter / max(len_i, len_j) < threshold:
                continue
            union_sz = len_i + len_j - inter
            if union_sz > 0 and (inter / union_sz) >= threshold:
                near_dup_pairs += 1
                uf.union(i, j)

    groups: Dict[int, str] = {}
    keys: List[str] = []
    for i in range(n):
        r = uf.find(i)
        if r not in groups:
            groups[r] = "grp_" + sha256_text(texts[r].lower())[:12]
        keys.append(groups[r])
    return keys, template_variant_groups, near_dup_pairs


def build_sealed_index(path: Path, text_col: str) -> Tuple[Set[str], List[Set[str]]]:
    exact_hashes: Set[str] = set()
    token_sets_list: List[Set[str]] = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            raw = row.get(text_col, "") or ""
            norm, _ = normalize_text(raw)
            if not norm:
                continue
            exact_hashes.add(exact_norm_key(norm))
            san, _ = mask_pii(norm)
            exact_hashes.add(exact_norm_key(san))
            ts = token_set(san)
            if len(ts) >= 4:
                token_sets_list.append(ts)
    return exact_hashes, token_sets_list


def check_sealed_overlap(
    raw_norm: str, sanitized: str, exact_set: Set[str], tok_list: List[Set[str]], threshold: float = 0.80
) -> bool:
    if exact_norm_key(raw_norm) in exact_set or exact_norm_key(sanitized) in exact_set:
        return True
    ts = token_set(sanitized)
    if len(ts) < 4:
        return False
    len_i = len(ts)
    for other in tok_list:
        len_o = len(other)
        if min(len_i, len_o) / max(len_i, len_o) < threshold:
            continue
        inter = len(ts & other)
        if inter / (len_i + len_o - inter) >= threshold:
            return True
    return False


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------
@dataclass
class RawRec:
    source_dataset: str
    source_file_sha256: str
    raw_row_number: int
    raw_text: str
    legacy_label: str
    license_spdx: str
    is_synthetic: bool


def load_approved_sources() -> Tuple[List[RawRec], Dict[str, str]]:
    records: List[RawRec] = []
    hashes: Dict[str, str] = {}

    # 1. UCI train & validation ONLY (test.csv strictly sealed!)
    for src_id, path in (("uci_sms_train", UCI_TRAIN), ("uci_sms_val", UCI_VAL)):
        h = sha256_file(path)
        hashes[src_id] = h
        with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
            for idx, r in enumerate(csv.DictReader(f), start=2):
                records.append(RawRec(
                    source_dataset=src_id,
                    source_file_sha256=h,
                    raw_row_number=idx,
                    raw_text=r.get("message_original") or r.get("message") or "",
                    legacy_label=r.get("original_label") or r.get("label") or "",
                    license_spdx="UCI_BASELINE",
                    is_synthetic=False,
                ))

    # 2. Mendeley Dataset_5971.zip (CC BY 4.0)
    mh = sha256_file(MENDELEY_ZIP)
    hashes["mendeley_smishing_2022"] = mh
    with zipfile.ZipFile(MENDELEY_ZIP) as zf:
        csv_name = [n for n in zf.namelist() if n.endswith(".csv")][0]
        raw_lines = zf.read(csv_name).decode("utf-8", errors="replace").splitlines()
        for idx, r in enumerate(csv.DictReader(raw_lines), start=2):
            records.append(RawRec(
                source_dataset="mendeley_smishing_2022",
                source_file_sha256=mh,
                raw_row_number=idx,
                raw_text=r.get("TEXT") or "",
                legacy_label=r.get("LABEL") or "",
                license_spdx="CC-BY-4.0",
                is_synthetic=False,
            ))

    # 3. Indian Telecom SMS (MIT)
    ih = sha256_file(INDIA_CSV)
    hashes["india_spam_sms_junioralive"] = ih
    with INDIA_CSV.open("r", encoding="utf-8", errors="replace", newline="") as f:
        for idx, r in enumerate(csv.DictReader(f), start=2):
            records.append(RawRec(
                source_dataset="india_spam_sms_junioralive",
                source_file_sha256=ih,
                raw_row_number=idx,
                raw_text=r.get("Msg") or "",
                legacy_label=r.get("Label") or "",
                license_spdx="MIT",
                is_synthetic=False,
            ))

    return records, hashes


def load_phase5c_reviewer_a_provenance() -> Dict[str, dict]:
    """Read-only map keyed by lowercased exact normalized sanitized text hash."""
    out: Dict[str, dict] = {}
    if not PHASE5C_REV_A.exists():
        return out
    with PHASE5C_REV_A.open("r", encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            lbl = (r.get("primary_label") or "").strip().lower()
            if not lbl:
                continue
            sid = (r.get("source_record_id") or "").strip()
            out[sid] = {
                "source_record_id": sid,
                "legacy_phase5c_label": lbl,
                "legacy_phase5c_subcategory": (r.get("subcategory") or "").strip(),
                "legacy_phase5c_reviewer_id": (r.get("reviewer_id") or "").strip(),
                "legacy_phase5c_confidence": (r.get("evidence_confidence") or "").strip(),
                "legacy_phase5c_reason": (r.get("reason") or "").strip(),
            }
    return out


def main() -> None:
    taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    allowed_statuses = set(taxonomy["allowed_review_statuses"])
    assert "pending" in allowed_statuses

    INTERMEDIATE_DIR.mkdir(parents=True, exist_ok=True)
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # Load sealed exclusion gates (NEVER included in output)
    uci_test_exact, uci_test_toks = build_sealed_index(UCI_TEST, "message_original")
    canary_exact, canary_toks = build_sealed_index(CANARY_CSV, "text")

    raw_recs, source_hashes = load_approved_sources()
    phase5c_rev_a = load_phase5c_reviewer_a_provenance()

    # Build Phase 5C raw-row -> source_record_id lookup by matching india_sms_rXXXX
    cleaned_rows: List[dict] = []
    pii_totals: Counter = Counter()
    residual_pii_totals: Counter = Counter()
    lang_counts: Counter = Counter()
    usability_counts: Counter = Counter()
    source_raw_counts: Counter = Counter()
    mojibake_repaired_total = 0
    sealed_overlap_counts: Counter = Counter()

    for i, rec in enumerate(raw_recs, start=1):
        source_raw_counts[rec.source_dataset] += 1
        norm, repaired = normalize_text(rec.raw_text)
        if repaired:
            mojibake_repaired_total += 1
        usable, quality_flag = assess_usability(norm)
        usability_counts[quality_flag] += 1

        sanitized, pii_c = mask_pii(norm) if norm else ("", {})
        for k, v in pii_c.items():
            pii_totals[k] += v
        if sanitized:
            res = audit_residual_pii(sanitized)
            for k, v in res.items():
                residual_pii_totals[k] += v

        lang = classify_language(sanitized) if usable else "unusable"
        lang_counts[lang] += 1

        overlap_flag = "none"
        if usable:
            if check_sealed_overlap(norm, sanitized, uci_test_exact, uci_test_toks):
                overlap_flag = "uci_test"
                sealed_overlap_counts["uci_test"] += 1
            elif check_sealed_overlap(norm, sanitized, canary_exact, canary_toks):
                overlap_flag = "canary_v1"
                sealed_overlap_counts["canary_v1"] += 1

        # Preserve Phase 5C Reviewer A provenance strictly for matching India SMS raw row numbers
        p5c_meta = {}
        if rec.source_dataset == "india_spam_sms_junioralive":
            candidate_id = f"india_sms_r{rec.raw_row_number - 1:04d}"
            p5c_meta = phase5c_rev_a.get(candidate_id, {})

        cleaned_rows.append({
            "record_id": f"catmsg_{i:06d}",
            "source_dataset": rec.source_dataset,
            "source_file_sha256": rec.source_file_sha256[:16],
            "raw_row_number": rec.raw_row_number,
            "license_spdx": rec.license_spdx,
            "is_synthetic": "false",
            "sanitized_message": sanitized,
            "legacy_label_ref": rec.legacy_label.strip(),
            "legacy_binary_polarity": binary_polarity(rec.source_dataset, rec.legacy_label),
            "language_tag": lang,
            "mojibake_repaired": "true" if repaired else "false",
            "is_usable": "true" if usable else "false",
            "quality_flag": quality_flag,
            "sealed_eval_overlap": overlap_flag,
            "pii_masked_types": ",".join(sorted(pii_c.keys())),
            "exact_hash_sanitized": exact_norm_key(sanitized) if sanitized else "",
            "template_hash": template_key(sanitized) if sanitized else "",
            "legacy_phase5c_id": p5c_meta.get("source_record_id", ""),
            "legacy_phase5c_label": p5c_meta.get("legacy_phase5c_label", ""),
            "legacy_phase5c_subcategory": p5c_meta.get("legacy_phase5c_subcategory", ""),
            "legacy_phase5c_reviewer_id": p5c_meta.get("legacy_phase5c_reviewer_id", ""),
            "legacy_phase5c_confidence": p5c_meta.get("legacy_phase5c_confidence", ""),
            "legacy_phase5c_reason": p5c_meta.get("legacy_phase5c_reason", ""),
        })

    # Write intermediate/cleaned_messages.csv
    cleaned_path = INTERMEDIATE_DIR / "cleaned_messages.csv"
    with cleaned_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cleaned_rows[0].keys()))
        w.writeheader()
        w.writerows(cleaned_rows)

    # Deduplicate usable, non-sealed-overlapping rows ONLY
    eligible = [
        r for r in cleaned_rows
        if r["is_usable"] == "true" and r["sealed_eval_overlap"] == "none"
    ]
    by_exact: Dict[str, List[dict]] = defaultdict(list)
    for r in eligible:
        by_exact[r["exact_hash_sanitized"]].append(r)

    dedup_rows: List[dict] = []
    exact_dup_removed = 0
    conflict_groups = 0
    cross_source_groups = 0

    for h, grp in by_exact.items():
        # Prefer richer provenance order: india_spam_sms_junioralive > mendeley > uci_val > uci_train
        priority = {
            "india_spam_sms_junioralive": 0,
            "mendeley_smishing_2022": 1,
            "uci_sms_val": 2,
            "uci_sms_train": 3,
        }
        grp_sorted = sorted(grp, key=lambda x: (priority.get(x["source_dataset"], 9), x["raw_row_number"]))
        rep = dict(grp_sorted[0])
        exact_dup_removed += len(grp) - 1

        sources_seen = sorted({g["source_dataset"] for g in grp})
        if len(sources_seen) > 1:
            cross_source_groups += 1
        pols = {g["legacy_binary_polarity"] for g in grp if g["legacy_binary_polarity"] != "unknown"}
        has_conflict = len(pols) > 1
        if has_conflict:
            conflict_groups += 1

        # Preserve any Phase 5C Reviewer A metadata present across duplicate copies
        for g in grp_sorted:
            if g["legacy_phase5c_id"]:
                for fk in (
                    "legacy_phase5c_id", "legacy_phase5c_label", "legacy_phase5c_subcategory",
                    "legacy_phase5c_reviewer_id", "legacy_phase5c_confidence", "legacy_phase5c_reason",
                ):
                    rep[fk] = g[fk]
                break

        rep["duplicate_cluster_size"] = len(grp)
        rep["all_sources_seen"] = "|".join(sources_seen)
        rep["has_binary_label_conflict"] = "true" if has_conflict else "false"
        dedup_rows.append(rep)

    # Sort deterministically by record_id before near-duplicate clustering
    dedup_rows.sort(key=lambda r: r["record_id"])
    group_keys, tmpl_variant_groups, near_dup_pairs = cluster_near_duplicates(
        [r["sanitized_message"] for r in dedup_rows], threshold=0.80
    )
    for r, gk in zip(dedup_rows, group_keys):
        r["group_key"] = gk

    dedup_path = INTERMEDIATE_DIR / "deduplicated_messages.csv"
    with dedup_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(dedup_rows[0].keys()))
        w.writeheader()
        w.writerows(dedup_rows)

    # Build review/category_annotation_queue.csv
    # NO automatic conversion of binary spam/smishing labels into scam categories!
    queue_fields = [
        "record_id",
        "sanitized_message",
        "source_dataset",
        "all_sources_seen",
        "license_spdx",
        "is_synthetic",
        "language_tag",
        "group_key",
        "has_binary_label_conflict",
        "primary_category",
        "secondary_category",
        "confidence",
        "reviewer_id",
        "evidence_reason",
        "review_status",
        "legacy_binary_label_ref",
        "legacy_phase5c_id",
        "legacy_phase5c_label",
        "legacy_phase5c_subcategory",
        "legacy_phase5c_reviewer_id",
        "legacy_phase5c_reason",
    ]
    queue_rows: List[dict] = []
    queue_status_counts: Counter = Counter()
    for r in dedup_rows:
        # Quarantine conflicting binary-label clusters and non-Latin unusable-for-EN rows explicitly
        if r["has_binary_label_conflict"] == "true":
            status = "quarantined"
            reason_note = "conflicting_legacy_binary_labels"
        else:
            status = "pending"
            reason_note = ""
        queue_status_counts[status] += 1
        queue_rows.append({
            "record_id": r["record_id"],
            "sanitized_message": r["sanitized_message"],
            "source_dataset": r["source_dataset"],
            "all_sources_seen": r["all_sources_seen"],
            "license_spdx": r["license_spdx"],
            "is_synthetic": r["is_synthetic"],
            "language_tag": r["language_tag"],
            "group_key": r["group_key"],
            "has_binary_label_conflict": r["has_binary_label_conflict"],
            "primary_category": "",
            "secondary_category": "",
            "confidence": "",
            "reviewer_id": "",
            "evidence_reason": reason_note,
            "review_status": status,
            "legacy_binary_label_ref": r["legacy_label_ref"],
            "legacy_phase5c_id": r["legacy_phase5c_id"],
            "legacy_phase5c_label": r["legacy_phase5c_label"],
            "legacy_phase5c_subcategory": r["legacy_phase5c_subcategory"],
            "legacy_phase5c_reviewer_id": r["legacy_phase5c_reviewer_id"],
            "legacy_phase5c_reason": r["legacy_phase5c_reason"],
        })

    queue_path = REVIEW_DIR / "category_annotation_queue.csv"
    with queue_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=queue_fields)
        w.writeheader()
        w.writerows(queue_rows)

    dedup_source_counts = Counter(r["source_dataset"] for r in dedup_rows)
    dedup_lang_counts = Counter(r["language_tag"] for r in dedup_rows)
    dedup_polarity_counts = Counter(r["legacy_binary_polarity"] for r in dedup_rows)
    dedup_unique_groups = len({r["group_key"] for r in dedup_rows})
    p5c_matched = sum(1 for r in queue_rows if r["legacy_phase5c_id"])

    metrics = {
        "pipeline_version": "task_12_2_v1",
        "taxonomy_version": taxonomy["schema_version"],
        "sources_processed": dict(source_raw_counts),
        "source_file_sha256": source_hashes,
        "total_raw_records": len(raw_recs),
        "mojibake_repaired_rows": mojibake_repaired_total,
        "usability_flags": dict(usability_counts),
        "sealed_eval_overlaps_excluded": dict(sealed_overlap_counts),
        "eligible_before_exact_dedup": len(eligible),
        "exact_duplicates_removed": exact_dup_removed,
        "deduplicated_records": len(dedup_rows),
        "unique_group_keys": dedup_unique_groups,
        "template_variant_groups": tmpl_variant_groups,
        "near_dup_pairs_jaccard_ge_080": near_dup_pairs,
        "cross_source_exact_dup_groups": cross_source_groups,
        "binary_label_conflict_groups": conflict_groups,
        "pii_masked_token_counts": dict(pii_totals),
        "residual_pii_after_scrubbing": dict(residual_pii_totals),
        "language_distribution_cleaned": dict(lang_counts),
        "language_distribution_dedup": dict(dedup_lang_counts),
        "dedup_source_distribution": dict(dedup_source_counts),
        "dedup_legacy_binary_polarity": dict(dedup_polarity_counts),
        "real_count": len(dedup_rows),
        "synthetic_count": 0,
        "queue_status_counts": dict(queue_status_counts),
        "phase5c_reviewer_a_provenance_preserved": p5c_matched,
        "verified_category_labelled_rows": {c: 0 for c in taxonomy["training_classes"]},
        "final_training_dataset_created": False,
        "final_training_dataset_reason": "Zero human-verified 10-class category annotations exist under scam_category_taxonomy_v1.",
        "outputs": {
            "cleaned_messages_csv": {"bytes": cleaned_path.stat().st_size, "sha256": sha256_file(cleaned_path)},
            "deduplicated_messages_csv": {"bytes": dedup_path.stat().st_size, "sha256": sha256_file(dedup_path)},
            "category_annotation_queue_csv": {"bytes": queue_path.stat().st_size, "sha256": sha256_file(queue_path)},
        },
    }

    metrics_path = REPORTS_DIR / "category_data_quality_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    # Write reports/category_data_quality_report.md (counts only — zero raw message content!)
    md = [
        "# Category Dataset Data Quality Report (Task 12.2)",
        "",
        f"**Taxonomy Version:** `{taxonomy['schema_version']}`  ",
        "**Final Training Dataset Created:** `false` *(deferred — zero verified 10-class human annotations exist yet)*  ",
        "**Privacy Rule:** Zero raw message texts or unmasked PII values appear in this report.",
        "",
        "## 1. Summary Counts",
        "",
        f"- **Total raw records inspected (approved real sources):** `{metrics['total_raw_records']:,}`",
        f"  - `uci_sms_train`: `{source_raw_counts['uci_sms_train']:,}`",
        f"  - `uci_sms_val`: `{source_raw_counts['uci_sms_val']:,}`",
        f"  - `mendeley_smishing_2022`: `{source_raw_counts['mendeley_smishing_2022']:,}`",
        f"  - `india_spam_sms_junioralive`: `{source_raw_counts['india_spam_sms_junioralive']:,}`",
        f"- **Mojibake repaired rows:** `{mojibake_repaired_total:,}`",
        f"- **Usability breakdown:** `{json.dumps(dict(usability_counts))}`",
        f"- **Excluded overlaps vs. sealed evaluation sets:** `{json.dumps(dict(sealed_overlap_counts))}` *(prevents leakage into `uci_test.csv` and `message_modern_canary_v1.csv`)*",
        f"- **Exact duplicates removed:** `{exact_dup_removed:,}`",
        f"- **Deduplicated real records:** **`{len(dedup_rows):,}`** (`0` synthetic)",
        f"- **Unique template/near-dup `group_key` clusters:** **`{dedup_unique_groups:,}`**",
        f"- **Template-variant groups:** `{tmpl_variant_groups:,}`",
        f"- **Near-duplicate pairs (Jaccard ≥ 0.80):** `{near_dup_pairs:,}`",
        f"- **Cross-source exact duplicate groups:** `{cross_source_groups:,}`",
        f"- **Conflicting legacy binary-label groups (quarantined):** `{conflict_groups:,}`",
        "",
        "## 2. PII Masking & Residual Audit",
        "",
        f"- **Masked token occurrences:** `{json.dumps(dict(pii_totals))}`",
        f"- **Residual raw PII matches after scrubbing:** `{json.dumps(dict(residual_pii_totals))}`",
        "",
        "## 3. Source, Language & Legacy Binary Polarity (Deduplicated Pool)",
        "",
        f"- **Primary source retained:** `{json.dumps(dict(dedup_source_counts))}`",
        f"- **Language distribution:** `{json.dumps(dict(dedup_lang_counts))}`",
        f"- **Legacy binary polarity (reference only — NOT category labels):** `{json.dumps(dict(dedup_polarity_counts))}`",
        "",
        "## 4. Human Annotation Queue Status",
        "",
        f"- **Queue rows (`category_annotation_queue.csv`):** `{len(queue_rows):,}`",
        f"- **Review status breakdown:** `{json.dumps(dict(queue_status_counts))}`",
        f"- **Existing Phase 5C Reviewer A provenance rows carried forward (read-only):** `{p5c_matched}`",
        "- **Verified `scam_category_taxonomy_v1` labels:** **`0` across all 10 training classes**",
        "- **Artificial class balancing applied:** `false` (no oversampling/duplication performed)",
        "",
        "## 5. Remaining Limitations",
        "",
        "- Zero messages have completed dual-reviewer 10-class annotation under `scam_category_taxonomy_v1`.",
        "- `final/category_training_dataset.csv` is intentionally NOT created to avoid presenting unlabelled/pseudo-labelled records as a completed training dataset.",
        "- Real India-specific modern scam volume (`UPI`, `QR`, `OTP theft`, `account suspension`, `digital arrest`) remains scarce in existing approved local sources and requires targeted real collection + dual review.",
    ]
    (REPORTS_DIR / "category_data_quality_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps({
        "total_raw": len(raw_recs),
        "eligible": len(eligible),
        "exact_dup_removed": exact_dup_removed,
        "dedup_rows": len(dedup_rows),
        "unique_groups": dedup_unique_groups,
        "sealed_excluded": dict(sealed_overlap_counts),
        "conflicts": conflict_groups,
        "residual_pii": dict(residual_pii_totals),
        "p5c_matched": p5c_matched,
    }))


if __name__ == "__main__":
    main()
