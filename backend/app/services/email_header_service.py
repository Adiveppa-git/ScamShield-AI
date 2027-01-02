"""Standalone RFC 5322 email header parser for Milestone 11, Task 11.2.

Scope (Tasks 11.2–11.8 ONLY):
    Extracts and safely normalizes `From`, `Reply-To`, `Return-Path`,
    `Received`, and `Message-ID`, performs conservative sender/reply-address
    mismatch comparisons, extracts/interprets SPF, DKIM, and DMARC (plus
    separate unverified ARC) claims using a fail-closed evidence trust model,
    and generates structured, explainable header indicators plus a conservative
    summary assessment.

Explicit non-goals (Task 11.9 / later):
    - NO final phishing probability or Email V1 risk-score integration.
    - NO API route wiring, frontend UI changes, or MongoDB persistence.
    - NO cryptographic DKIM verification or DNS/policy evaluation.
    - NO DNS, IP reputation, HTTP, or external network requests.
    - NO hardcoded trusted mail-server lists.
    - NO logging of raw headers, display names, signatures, or email addresses.
"""

from __future__ import annotations

import email.errors
import email.header
import email.policy
import hashlib
from dataclasses import dataclass, field
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from typing import Any

from app.schemas.detection import EMAIL_HEADERS_MAX_CHARS

MAX_DUPLICATE_HEADERS_PER_FIELD = 10
MAX_ADDRESSES_PER_FIELD = 20
MAX_RECEIVED_HEADERS = 20
MAX_RECEIVED_COMPONENT_LENGTH = 253
MAX_AUTH_HEADERS_PER_FIELD = 10
MAX_MESSAGE_ID_LENGTH = 320
MAX_DISPLAY_NAME_LENGTH = 256
MAX_EMAIL_ADDRESS_LENGTH = 320
MAX_LOCAL_PART_LENGTH = 64
MAX_DOMAIN_LENGTH = 253

_VALID_SPF_STATUSES = frozenset(
    {"pass", "fail", "softfail", "neutral", "temperror", "permerror", "none"}
)
SPF_TRUST_NOTE = (
    "SPF results extracted from submitted headers are NOT independently DNS-verified. "
    "Without an explicitly configured trusted-receiver policy, claims are classified as unverified."
)
_VALID_DKIM_STATUSES = frozenset(
    {"pass", "fail", "policy", "neutral", "temperror", "permerror", "none"}
)
DKIM_TRUST_NOTE = (
    "DKIM-Signature presence does NOT verify authenticity, and DKIM results in "
    "submitted headers are NOT cryptographically or DNS-verified in this task. "
    "Without an explicitly configured trusted-receiver policy, claims are classified as unverified."
)
MAX_DKIM_TOKEN_LENGTH = 64
MAX_HEADER_INDICATORS = 30
HEADER_SECURITY_LIMITATIONS: tuple[str, ...] = (
    "All header checks ran offline without DNS lookups, public-key retrieval, or independent cryptographic verification.",
    "Submitted headers can be forged or altered before trusted infrastructure receives them; missing authentication headers do not prove phishing.",
    "Indicators support human review only and do not produce a phishing probability or replace the Email V1 ML classifier.",
)
_VALID_DMARC_STATUSES = frozenset(
    {"pass", "fail", "bestguesspass", "none", "temperror", "permerror"}
)
_VALID_DMARC_POLICIES = frozenset({"none", "quarantine", "reject"})
DMARC_TRUST_NOTE = (
    "DMARC results extracted from submitted headers are NOT independently DNS-verified, "
    "and a published policy (e.g., p=reject) is distinct from the DMARC pass/fail result. "
    "Reported alignment is NOT independently calculated by this application. "
    "Without an explicitly configured trusted-receiver policy, claims are classified as unverified."
)

RECEIVED_TRUST_NOTE = (
    "Received headers can be forged or altered before trusted infrastructure "
    "receives the message. Do not treat unverified Received hops as authoritative."
)
MESSAGE_ID_IDENTITY_NOTE = (
    "The Message-ID domain does not prove sender identity, and an unusual domain "
    "alone is not evidence of phishing."
)
SENDER_MISMATCH_NOTE = (
    "Address or domain mismatches do not prove phishing. Legitimate forwarding, "
    "mailing services, shared inboxes, and bounce handlers can produce differences, "
    "and submitted headers are untrusted."
)

# Common multi-part public suffixes guarded against false subdomain matching (offline subset)
_MULTIPART_PUBLIC_SUFFIXES = frozenset(
    {
        "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk",
        "co.in", "net.in", "org.in", "gov.in", "ac.in", "edu.in",
        "com.au", "net.au", "org.au", "edu.au", "gov.au",
        "co.jp", "ne.jp", "or.jp", "co.nz", "com.br", "com.sg",
    }
)
# Known neutral third-party relay/ESP domain suffixes (informational context ONLY — never treated as verified!)
_THIRD_PARTY_MAIL_SUFFIXES = (
    "sendgrid.net",
    "mailgun.org",
    "amazonses.com",
    "rsgsv.net",
    "mcsv.net",
    "mandrillapp.com",
    "postmarkapp.com",
    "sparkpostmail.com",
    "bounces.google.com",
    "protection.outlook.com",
)

_RECEIVED_CLAUSE_KEYWORDS = frozenset({"from", "by", "with", "id", "for"})

_TARGET_HEADERS: tuple[tuple[str, str], ...] = (
    ("from", "From"),
    ("reply_to", "Reply-To"),
    ("return_path", "Return-Path"),
)

_ALLOWED_HEADER_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-")
_ALLOWED_DOMAIN_LABEL_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-")


class EmailHeaderParseError(ValueError):
    """Raised when raw email header input violates safety or input guards."""


@dataclass(frozen=True)
class EmailSenderHeadersResult:
    """Structured extraction result for Task 11.2 & Task 11.3 header fields."""

    from_addresses: list[str] = field(default_factory=list)
    from_display_names: list[str] = field(default_factory=list)
    reply_to_addresses: list[str] = field(default_factory=list)
    reply_to_display_names: list[str] = field(default_factory=list)
    return_path_addresses: list[str] = field(default_factory=list)
    field_presence: dict[str, bool] = field(
        default_factory=lambda: {"from": False, "reply_to": False, "return_path": False}
    )
    duplicate_fields: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)
    # Task 11.3 additive fields (`Received` & `Message-ID`)
    received_count: int = 0
    received_entries: list[dict[str, Any]] = field(default_factory=list)
    received_parse_warnings: list[str] = field(default_factory=list)
    received_trust_note: str = RECEIVED_TRUST_NOTE
    message_id: str | None = None
    message_id_domain: str | None = None
    message_id_present: bool = False
    message_id_valid: bool = False
    message_id_warnings: list[str] = field(default_factory=list)
    message_id_identity_note: str = MESSAGE_ID_IDENTITY_NOTE
    # Task 11.4 additive field (conservative sender / reply-address mismatch analysis)
    sender_mismatch_analysis: dict[str, Any] = field(default_factory=dict)
    # Task 11.5 additive field (offline SPF result extraction with fail-closed trust model)
    spf_analysis: dict[str, Any] = field(default_factory=dict)
    # Task 11.6 additive field (offline DKIM extraction & metadata analysis with fail-closed trust model)
    dkim_analysis: dict[str, Any] = field(default_factory=dict)
    # Task 11.7 additive field (offline DMARC extraction & ARC separation with fail-closed trust model)
    dmarc_analysis: dict[str, Any] = field(default_factory=dict)
    # Task 11.8 additive fields (structured explainable indicators + conservative summary)
    header_indicators: list[dict[str, Any]] = field(default_factory=list)
    header_security_summary: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_addresses": list(self.from_addresses),
            "from_display_names": list(self.from_display_names),
            "reply_to_addresses": list(self.reply_to_addresses),
            "reply_to_display_names": list(self.reply_to_display_names),
            "return_path_addresses": list(self.return_path_addresses),
            "field_presence": dict(self.field_presence),
            "duplicate_fields": list(self.duplicate_fields),
            "parse_warnings": list(self.parse_warnings),
            "received_count": self.received_count,
            "received_entries": [dict(entry) for entry in self.received_entries],
            "received_parse_warnings": list(self.received_parse_warnings),
            "received_trust_note": self.received_trust_note,
            "message_id": self.message_id,
            "message_id_domain": self.message_id_domain,
            "message_id_present": self.message_id_present,
            "message_id_valid": self.message_id_valid,
            "message_id_warnings": list(self.message_id_warnings),
            "message_id_identity_note": self.message_id_identity_note,
            "sender_mismatch_analysis": {
                k: (dict(v) if isinstance(v, dict) else v)
                for k, v in self.sender_mismatch_analysis.items()
            },
            "spf_analysis": dict(self.spf_analysis),
            "dkim_analysis": dict(self.dkim_analysis),
            "dmarc_analysis": dict(self.dmarc_analysis),
            "header_indicators": [dict(ind) for ind in self.header_indicators],
            "header_security_summary": dict(self.header_security_summary),
        }


def _add_warning(warnings: list[str], code: str) -> None:
    if code not in warnings:
        warnings.append(code)


def _strip_control_chars(text: str, warnings: list[str]) -> str:
    cleaned_chars: list[str] = []
    removed = False
    for ch in text:
        code = ord(ch)
        if code < 32 or code == 127:
            removed = True
            cleaned_chars.append(" ")
        else:
            cleaned_chars.append(ch)
    if removed:
        _add_warning(warnings, "control_chars_sanitized")
    return " ".join("".join(cleaned_chars).split())


def _is_valid_header_name(name: str) -> bool:
    return bool(name) and all(ch in _ALLOWED_HEADER_NAME_CHARS for ch in name)


def _prepare_header_block(raw_headers: str, warnings: list[str]) -> bytes:
    """Validate input guards and isolate the RFC 5322 header block before parsing."""
    if not isinstance(raw_headers, str):
        raise EmailHeaderParseError("Email headers must be provided as text.")
    if "\x00" in raw_headers:
        raise EmailHeaderParseError("Email headers contain invalid null bytes.")
    if len(raw_headers) > EMAIL_HEADERS_MAX_CHARS:
        raise EmailHeaderParseError(
            f"Email headers exceed the maximum allowed length of {EMAIL_HEADERS_MAX_CHARS} characters."
        )
    if not raw_headers.strip():
        raise EmailHeaderParseError("Email headers must not be empty.")

    normalized = raw_headers.replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = normalized.split("\n")

    # Skip leading blank lines if user copied extra whitespace above headers
    start_idx = 0
    while start_idx < len(raw_lines) and not raw_lines[start_idx].strip():
        start_idx += 1

    clean_lines: list[str] = []
    in_header = False
    for line in raw_lines[start_idx:]:
        # Stop at the first blank line so body text / injected fake headers are not parsed
        if not line.strip():
            _add_warning(warnings, "embedded_blank_line_stopped_header_block")
            break
        # Folded continuation line (starts with space or tab)
        if line[0] in (" ", "\t"):
            if in_header:
                clean_lines.append(line)
            else:
                _add_warning(warnings, "orphan_folded_line_skipped")
            continue
        # Standard header line must contain ':' with a valid field name
        colon = line.find(":")
        if colon <= 0 or not _is_valid_header_name(line[:colon].strip()):
            _add_warning(warnings, "malformed_header_line_skipped")
            in_header = False
            continue
        clean_lines.append(line)
        in_header = True

    if not clean_lines:
        _add_warning(warnings, "no_valid_header_lines_found")
        return b"\r\n"

    header_block = "\r\n".join(clean_lines) + "\r\n\r\n"
    return header_block.encode("utf-8", errors="replace")


def _decode_display_name(raw_name: str, warnings: list[str]) -> str:
    """Safely decode RFC 2047 encoded words and normalize display-name text."""
    if not raw_name:
        return ""
    unfolded = raw_name.replace("\r", " ").replace("\n", " ")
    # Strip balanced outer quotes if left over by email.utils
    stripped = unfolded.strip()
    if len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"':
        stripped = stripped[1:-1]

    decoded_parts: list[str] = []
    try:
        chunks = email.header.decode_header(stripped)
        for chunk, charset in chunks:
            if isinstance(chunk, bytes):
                enc = charset or "utf-8"
                try:
                    decoded_parts.append(chunk.decode(enc, errors="replace"))
                except LookupError:
                    _add_warning(warnings, "unknown_display_name_charset")
                    decoded_parts.append(chunk.decode("utf-8", errors="replace"))
            else:
                decoded_parts.append(str(chunk))
    except (ValueError, TypeError, email.errors.HeaderParseError):
        _add_warning(warnings, "display_name_decode_fallback")
        decoded_parts.append(stripped)

    combined = _strip_control_chars("".join(decoded_parts), warnings)
    # Remove any balanced quotes exposed after decoding
    if len(combined) >= 2 and combined[0] == '"' and combined[-1] == '"':
        combined = combined[1:-1].strip()
    if len(combined) > MAX_DISPLAY_NAME_LENGTH:
        _add_warning(warnings, "display_name_truncated")
        combined = combined[:MAX_DISPLAY_NAME_LENGTH]
    return combined


def _is_valid_domain(domain: str) -> bool:
    if not domain or len(domain) > MAX_DOMAIN_LENGTH:
        return False
    if domain.startswith(".") or domain.endswith(".") or ".." in domain:
        return False
    labels = domain.split(".")
    if len(labels) < 2:
        return False
    for label in labels:
        if not label or len(label) > 63:
            return False
        if label.startswith("-") or label.endswith("-"):
            return False
        if not all(ch in _ALLOWED_DOMAIN_LABEL_CHARS for ch in label):
            # Support IDN / internationalized Unicode domain labels conservatively
            if not all(ord(ch) > 127 or ch in _ALLOWED_DOMAIN_LABEL_CHARS for ch in label):
                return False
    return True


def _normalize_email_address(raw_addr: str, warnings: list[str]) -> str | None:
    """Safely normalize an email address for comparison without unbounded regexes."""
    if not raw_addr:
        return None
    addr = raw_addr.strip()
    # Unwrap angle brackets if present
    while len(addr) >= 2 and addr[0] == "<" and addr[-1] == ">":
        addr = addr[1:-1].strip()
    if not addr:
        return None
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in addr):
        _add_warning(warnings, "malformed_address_skipped")
        return None
    if len(addr) > MAX_EMAIL_ADDRESS_LENGTH:
        _add_warning(warnings, "oversized_address_skipped")
        return None
    if addr.count("@") != 1:
        _add_warning(warnings, "malformed_address_skipped")
        return None
    local, domain = addr.split("@", 1)
    if not local or len(local) > MAX_LOCAL_PART_LENGTH:
        _add_warning(warnings, "malformed_address_skipped")
        return None
    if local.startswith(".") or local.endswith(".") or ".." in local:
        _add_warning(warnings, "malformed_address_skipped")
        return None
    domain_norm = domain.lower()
    if not _is_valid_domain(domain_norm):
        _add_warning(warnings, "malformed_address_skipped")
        return None
    return f"{local.lower()}@{domain_norm}"


def _coerce_header_str(raw_val: Any) -> str:
    """Safely convert compat32 `str` or `email.header.Header` values to Unicode `str`."""
    if isinstance(raw_val, str):
        return raw_val
    if isinstance(raw_val, bytes):
        return raw_val.decode("utf-8", errors="replace")
    try:
        chunks = email.header.decode_header(raw_val)
        parts: list[str] = []
        for chunk, charset in chunks:
            if isinstance(chunk, bytes):
                enc = charset or "utf-8"
                try:
                    parts.append(chunk.decode(enc, errors="replace"))
                except LookupError:
                    parts.append(chunk.decode("utf-8", errors="replace"))
            else:
                parts.append(str(chunk))
        return "".join(parts)
    except (ValueError, TypeError, email.errors.HeaderParseError):
        return str(raw_val)


def _extract_addresses_and_names(
    raw_values: list[Any],
    field_key: str,
    warnings: list[str],
    *,
    include_display_names: bool,
) -> tuple[list[str], list[str]]:
    addresses: list[str] = []
    display_names: list[str] = []

    if len(raw_values) > MAX_DUPLICATE_HEADERS_PER_FIELD:
        _add_warning(warnings, f"{field_key}_duplicate_headers_truncated")
        raw_values = raw_values[:MAX_DUPLICATE_HEADERS_PER_FIELD]

    for raw_val in raw_values:
        val_str = _coerce_header_str(raw_val)
        unfolded = val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " ").strip()
        if not unfolded:
            _add_warning(warnings, f"{field_key}_empty_value")
            continue

        # Handle RFC 5321 null reverse-path (`Return-Path: <>`) gracefully
        if field_key == "return_path" and unfolded == "<>":
            _add_warning(warnings, "return_path_null_bounce")
            continue

        # Check for obvious malformed unparseable angle-bracket syntax
        if "<" in unfolded and ">" not in unfolded:
            _add_warning(warnings, "malformed_address_skipped")
            continue

        pairs = getaddresses([unfolded])
        if not pairs:
            _add_warning(warnings, f"{field_key}_no_address_found")
            continue

        for raw_name, raw_addr in pairs:
            if len(addresses) >= MAX_ADDRESSES_PER_FIELD:
                _add_warning(warnings, f"{field_key}_addresses_truncated")
                break
            norm_addr = _normalize_email_address(raw_addr, warnings)
            if norm_addr is None:
                continue
            addresses.append(norm_addr)
            if include_display_names:
                name = _decode_display_name(raw_name, warnings)
                display_names.append(name)

        if not addresses and include_display_names:
            # Capture warning when value had text but yielded no valid address
            _add_warning(warnings, f"{field_key}_no_valid_address_extracted")

    return addresses, display_names


def _strip_comments_for_clause_scan(text: str) -> str:
    """Replace top-level RFC 5322 parenthetical comments with spaces safely (bounded)."""
    out: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            out.append(" ")
        elif ch == ")":
            if depth > 0:
                depth -= 1
            out.append(" ")
        elif depth == 0:
            out.append(ch)
        else:
            out.append(" ")
    return " ".join("".join(out).split())


def _clean_received_token(value: str, entry_warnings: list[str]) -> str | None:
    cleaned = _strip_control_chars(value, entry_warnings).strip(" ;,")
    if not cleaned:
        return None
    if len(cleaned) > MAX_RECEIVED_COMPONENT_LENGTH:
        _add_warning(entry_warnings, "received_component_truncated")
        cleaned = cleaned[:MAX_RECEIVED_COMPONENT_LENGTH]
    return cleaned


def _parse_single_received(raw_val: Any, index: int, is_duplicate: bool) -> dict[str, Any]:
    """Conservatively parse one `Received` header without regex backtracking or DNS."""
    entry_warnings: list[str] = []
    val_str = _coerce_header_str(raw_val)
    unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), entry_warnings)

    timestamp: str | None = None
    timestamp_valid = False
    clause_part = unfolded

    if not unfolded:
        _add_warning(entry_warnings, "received_empty_value")
        clause_part = ""
    else:
        semi_pos = unfolded.rfind(";")
        if semi_pos != -1:
            clause_part = unfolded[:semi_pos].strip()
            raw_date = unfolded[semi_pos + 1 :].strip()
            if not raw_date:
                _add_warning(entry_warnings, "received_missing_timestamp")
            else:
                try:
                    dt = parsedate_to_datetime(raw_date)
                    if dt is None or dt.tzinfo is None:
                        _add_warning(entry_warnings, "received_timestamp_ambiguous_timezone")
                    elif not (1970 <= dt.year <= 2100):
                        _add_warning(entry_warnings, "received_timestamp_out_of_range")
                    else:
                        timestamp = dt.isoformat()
                        timestamp_valid = True
                except (TypeError, ValueError, IndexError, OverflowError):
                    _add_warning(entry_warnings, "received_invalid_timestamp")
        else:
            _add_warning(entry_warnings, "received_missing_timestamp")

    # Bounded keyword scan over comment-stripped tokens (`from`, `by`, `with`, `id`, `for`)
    components: dict[str, str] = {}
    if clause_part:
        scan_text = _strip_comments_for_clause_scan(clause_part)
        tokens = scan_text.split()
        cur_key: str | None = None
        buf: list[str] = []
        for tok in tokens:
            low_tok = tok.lower()
            if low_tok in _RECEIVED_CLAUSE_KEYWORDS and low_tok not in components:
                if cur_key is not None and buf:
                    components[cur_key] = " ".join(buf)
                cur_key = low_tok
                buf = []
            elif cur_key is not None:
                buf.append(tok)
        if cur_key is not None and buf:
            components[cur_key] = " ".join(buf)

    from_host = _clean_received_token(components["from"], entry_warnings) if "from" in components else None
    by_host = _clean_received_token(components["by"], entry_warnings) if "by" in components else None
    with_proto = _clean_received_token(components["with"], entry_warnings) if "with" in components else None
    hop_id = _clean_received_token(components["id"], entry_warnings) if "id" in components else None

    for_addr: str | None = None
    if "for" in components:
        raw_for = components["for"].strip()
        parsed_for = _normalize_email_address(raw_for, entry_warnings)
        if parsed_for is not None:
            for_addr = parsed_for

    missing_components: list[str] = []
    if from_host is None:
        missing_components.append("from")
    if by_host is None:
        missing_components.append("by")
    if with_proto is None:
        missing_components.append("with")
    if hop_id is None:
        missing_components.append("id")
    if not timestamp_valid:
        missing_components.append("timestamp")

    if not any((from_host, by_host, with_proto, hop_id, timestamp_valid)):
        _add_warning(entry_warnings, "received_malformed_or_unrecognized")

    if is_duplicate:
        _add_warning(entry_warnings, "received_duplicate_entry")

    return {
        "index": index,
        "from_host": from_host,
        "by_host": by_host,
        "with_protocol": with_proto,
        "id": hop_id,
        "for_address": for_addr,
        "timestamp": timestamp,
        "timestamp_valid": timestamp_valid,
        "missing_components": missing_components,
        "is_duplicate": is_duplicate,
        "trust_status": "unverified",
        "warnings": entry_warnings,
    }


def _parse_received_headers(raw_values: list[str]) -> tuple[int, list[dict[str, Any]], list[str]]:
    """Parse up to MAX_RECEIVED_HEADERS occurrences preserving original order."""
    agg_warnings: list[str] = []
    total_count = len(raw_values)
    if total_count == 0:
        return 0, [], agg_warnings

    if total_count > MAX_RECEIVED_HEADERS:
        _add_warning(agg_warnings, "received_headers_truncated")
        to_parse = raw_values[:MAX_RECEIVED_HEADERS]
    else:
        to_parse = raw_values

    seen_hashes: set[str] = set()
    entries: list[dict[str, Any]] = []
    for idx, raw_val in enumerate(to_parse):
        val_str = _coerce_header_str(raw_val)
        norm_key = " ".join(val_str.replace("\r", " ").replace("\n", " ").split()).lower()
        digest = hashlib.sha256(norm_key.encode("utf-8", errors="replace")).hexdigest()
        is_dup = bool(norm_key) and digest in seen_hashes
        if norm_key:
            seen_hashes.add(digest)
        entry = _parse_single_received(raw_val, idx, is_dup)
        entries.append(entry)
        for w in entry["warnings"]:
            _add_warning(agg_warnings, w)

    if any(e["is_duplicate"] for e in entries):
        _add_warning(agg_warnings, "received_duplicate_entries_detected")

    return total_count, entries, agg_warnings


def _parse_message_id_header(raw_values: list[str]) -> tuple[str | None, str | None, bool, bool, list[str]]:
    """Conservatively validate `Message-ID` and extract its domain portion."""
    warnings: list[str] = []
    if not raw_values:
        _add_warning(warnings, "message_id_missing")
        return None, None, False, False, warnings

    if len(raw_values) > 1:
        _add_warning(warnings, "message_id_duplicate")

    first_str = _coerce_header_str(raw_values[0])
    first = _strip_control_chars(first_str.replace("\r", " ").replace("\n", " "), warnings).strip()
    if not first:
        _add_warning(warnings, "message_id_empty")
        return None, None, True, False, warnings

    if len(first) > MAX_MESSAGE_ID_LENGTH:
        _add_warning(warnings, "message_id_oversized")
        return None, None, True, False, warnings

    # Conservative RFC 5322 msg-id syntax check: `<local@domain>` with no whitespace
    if not (first.startswith("<") and first.endswith(">")):
        _add_warning(warnings, "message_id_malformed")
        return None, None, True, False, warnings

    inner = first[1:-1]
    if not inner or any(ord(ch) <= 32 or ord(ch) == 127 for ch in inner) or "<" in inner or ">" in inner:
        _add_warning(warnings, "message_id_malformed")
        return None, None, True, False, warnings

    if inner.count("@") != 1:
        _add_warning(warnings, "message_id_malformed")
        return None, None, True, False, warnings

    local_part, domain_part = inner.split("@", 1)
    if not local_part or len(local_part) > 128 or not domain_part:
        _add_warning(warnings, "message_id_malformed")
        return None, None, True, False, warnings

    domain_norm = domain_part.lower()
    # Allow bracketed domain-literal conservatively (`[127.0.0.1]`) as structurally valid but unusual
    is_domain_literal = domain_norm.startswith("[") and domain_norm.endswith("]") and len(domain_norm) > 2
    if is_domain_literal:
        _add_warning(warnings, "message_id_unusual_domain_structure")
        return f"<{local_part}@{domain_norm}>", domain_norm, True, True, warnings

    if not _is_valid_domain(domain_norm):
        _add_warning(warnings, "message_id_malformed")
        return None, None, True, False, warnings

    labels = domain_norm.split(".")
    if len(labels) >= 5 or any(lbl.isdigit() for lbl in labels):
        _add_warning(warnings, "message_id_unusual_domain_structure")

    return f"<{local_part}@{domain_norm}>", domain_norm, True, True, warnings


def _domain_of(addr: str) -> str:
    return addr.rsplit("@", 1)[1].lower() if "@" in addr else ""


def _unique_domains(addresses: list[str]) -> list[str]:
    seen: list[str] = []
    for addr in addresses:
        dom = _domain_of(addr)
        if dom and dom not in seen:
            seen.append(dom)
    return seen


def _has_non_ascii_domain(domains: list[str]) -> bool:
    return any(any(ord(ch) > 127 for ch in dom) for dom in domains)


def _is_subdomain_relation(domain_a: str, domain_b: str) -> bool:
    """Return True if one domain is a strict subdomain of the other (offline safe check)."""
    if not domain_a or not domain_b or domain_a == domain_b:
        return False
    a_labels = domain_a.split(".")
    b_labels = domain_b.split(".")
    if len(a_labels) < 2 or len(b_labels) < 2:
        return False
    short, long_ = (a_labels, b_labels) if len(a_labels) < len(b_labels) else (b_labels, a_labels)
    short_dom = ".".join(short)
    if short_dom in _MULTIPART_PUBLIC_SUFFIXES:
        return False
    return long_[-len(short) :] == short


def _matches_third_party_mail_service(domain: str) -> bool:
    return any(domain == suf or domain.endswith(f".{suf}") for suf in _THIRD_PARTY_MAIL_SUFFIXES)


def _analyze_from_reply_to(
    from_addresses: list[str],
    reply_to_addresses: list[str],
    duplicate_fields: list[str],
) -> dict[str, Any]:
    from_domains = _unique_domains(from_addresses)
    reply_domains = _unique_domains(reply_to_addresses)
    reasons: list[str] = []

    if _has_non_ascii_domain(from_domains + reply_domains):
        reasons.append("internationalized_domain_present")

    if not from_addresses or not reply_to_addresses:
        if not from_addresses:
            reasons.append("from_missing_or_unparsed")
        if not reply_to_addresses:
            reasons.append("reply_to_missing_or_unparsed")
        return {
            "status": "unavailable",
            "domain_mismatch": None,
            "address_mismatch": None,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "From versus Reply-To comparison is unavailable because at least one address is missing or unparsed.",
            "from_domains": from_domains,
            "reply_to_domains": reply_domains,
        }

    # Ambiguous when multiple addresses or duplicate headers exist — never pick an arbitrary identity
    if (
        len(from_addresses) > 1
        or len(reply_to_addresses) > 1
        or "from" in duplicate_fields
        or "reply_to" in duplicate_fields
    ):
        if len(from_addresses) > 1:
            reasons.append("multiple_from_addresses")
        if len(reply_to_addresses) > 1:
            reasons.append("multiple_reply_to_addresses")
        if "from" in duplicate_fields:
            reasons.append("duplicate_from_header")
        if "reply_to" in duplicate_fields:
            reasons.append("duplicate_reply_to_header")
        return {
            "status": "ambiguous",
            "domain_mismatch": None,
            "address_mismatch": None,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "Multiple or duplicate From/Reply-To entries prevent a single unambiguous address comparison.",
            "from_domains": from_domains,
            "reply_to_domains": reply_domains,
        }

    f_addr = from_addresses[0]
    r_addr = reply_to_addresses[0]
    f_dom = from_domains[0]
    r_dom = reply_domains[0]

    if f_addr == r_addr:
        reasons.append("from_reply_to_exact_match")
        return {
            "status": "match",
            "domain_mismatch": False,
            "address_mismatch": False,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "Normalized From and Reply-To addresses match.",
            "from_domains": from_domains,
            "reply_to_domains": reply_domains,
        }

    if f_dom == r_dom:
        reasons.append("from_reply_to_local_part_mismatch")
        return {
            "status": "mismatch",
            "domain_mismatch": False,
            "address_mismatch": True,
            "severity": "low",
            "reason_codes": reasons,
            "explanation": "From and Reply-To share the same domain but use different local parts (common in support/team mailboxes).",
            "from_domains": from_domains,
            "reply_to_domains": reply_domains,
        }

    reasons.append("from_reply_to_domain_mismatch")
    return {
        "status": "mismatch",
        "domain_mismatch": True,
        "address_mismatch": True,
        "severity": "medium",
        "reason_codes": reasons,
        "explanation": "From and Reply-To use different domains. This can happen legitimately, or in reply-redirection lures; it does not prove phishing.",
        "from_domains": from_domains,
        "reply_to_domains": reply_domains,
    }


def _analyze_from_return_path(
    from_addresses: list[str],
    return_path_addresses: list[str],
    duplicate_fields: list[str],
    parse_warnings: list[str],
) -> dict[str, Any]:
    from_domains = _unique_domains(from_addresses)
    rp_domains = _unique_domains(return_path_addresses)
    reasons: list[str] = []

    if _has_non_ascii_domain(from_domains + rp_domains):
        reasons.append("internationalized_domain_present")

    if not from_addresses or not return_path_addresses:
        if not from_addresses:
            reasons.append("from_missing_or_unparsed")
        if not return_path_addresses:
            if "return_path_null_bounce" in parse_warnings:
                reasons.append("return_path_null_bounce")
            else:
                reasons.append("return_path_missing_or_unparsed")
        return {
            "status": "unavailable",
            "domain_mismatch": None,
            "address_mismatch": None,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "From versus Return-Path comparison is unavailable because at least one address is missing, empty, or unparsed.",
            "from_domains": from_domains,
            "return_path_domains": rp_domains,
        }

    if (
        len(from_addresses) > 1
        or len(return_path_addresses) > 1
        or "from" in duplicate_fields
        or "return_path" in duplicate_fields
    ):
        if len(from_addresses) > 1:
            reasons.append("multiple_from_addresses")
        if len(return_path_addresses) > 1:
            reasons.append("multiple_return_path_addresses")
        if "from" in duplicate_fields:
            reasons.append("duplicate_from_header")
        if "return_path" in duplicate_fields:
            reasons.append("duplicate_return_path_header")
        return {
            "status": "ambiguous",
            "domain_mismatch": None,
            "address_mismatch": None,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "Multiple or duplicate From/Return-Path entries prevent a single unambiguous domain comparison.",
            "from_domains": from_domains,
            "return_path_domains": rp_domains,
        }

    f_addr = from_addresses[0]
    rp_addr = return_path_addresses[0]
    f_dom = from_domains[0]
    rp_dom = rp_domains[0]

    if f_dom == rp_dom:
        reasons.append("from_return_path_domain_match")
        return {
            "status": "match",
            "domain_mismatch": False,
            "address_mismatch": (f_addr != rp_addr),
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "Normalized From and Return-Path domains match.",
            "from_domains": from_domains,
            "return_path_domains": rp_domains,
        }

    if _is_subdomain_relation(f_dom, rp_dom):
        reasons.append("from_return_path_subdomain_difference")
        return {
            "status": "mismatch",
            "domain_mismatch": True,
            "address_mismatch": True,
            "severity": "informational",
            "reason_codes": reasons,
            "explanation": "From and Return-Path share a parent/subdomain relationship, which is common for legitimate bounce and mailing systems.",
            "from_domains": from_domains,
            "return_path_domains": rp_domains,
        }

    is_esp = _matches_third_party_mail_service(rp_dom)
    is_forward_like = any(
        tok in rp_addr for tok in ("+caf_=", "srs0=", "srs1=", "bounce", "forward", "list")
    )
    reasons.append("from_return_path_domain_mismatch")
    if is_esp:
        reasons.append("possible_third_party_mail_service")
    if is_forward_like:
        reasons.append("possible_forwarding_or_bounce_pattern")

    return {
        "status": "mismatch",
        "domain_mismatch": True,
        "address_mismatch": True,
        "severity": "informational" if (is_esp or is_forward_like) else "low",
        "reason_codes": reasons,
        "explanation": (
            "From and Return-Path use different domains. Third-party email services, "
            "mailing lists, and forwarding routinely cause this difference; it does not prove phishing."
        ),
        "from_domains": from_domains,
        "return_path_domains": rp_domains,
    }


def analyze_sender_mismatches(
    from_addresses: list[str],
    reply_to_addresses: list[str],
    return_path_addresses: list[str],
    duplicate_fields: list[str],
    parse_warnings: list[str],
) -> dict[str, Any]:
    """Build conservative offline comparison results without risk scoring."""
    return {
        "from_reply_to": _analyze_from_reply_to(
            from_addresses, reply_to_addresses, duplicate_fields
        ),
        "from_return_path": _analyze_from_return_path(
            from_addresses, return_path_addresses, duplicate_fields, parse_warnings
        ),
        "overall_note": SENDER_MISMATCH_NOTE,
    }


def _extract_domain_only_token(raw_val: str, warnings: list[str]) -> str | None:
    """Extract only a normalized domain/host token (never expose full personal emails)."""
    if not raw_val:
        return None
    cleaned = _strip_control_chars(raw_val, warnings).strip(" <>\"';,()")
    if not cleaned:
        return None
    if "@" in cleaned:
        cleaned = cleaned.rsplit("@", 1)[1].strip(" <>\"';,()")
    cleaned = cleaned.lower()
    if not cleaned or len(cleaned) > MAX_DOMAIN_LENGTH:
        return None
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in cleaned):
        return None
    return cleaned


def _normalize_spf_status(raw_status: str, warnings: list[str]) -> str:
    status = raw_status.strip(" ;,()\"'").lower()
    if status in _VALID_SPF_STATUSES:
        return status
    _add_warning(warnings, "spf_unknown_or_malformed_result")
    return "unknown"


def _parse_auth_results_spf(
    raw_values: list[Any],
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Extract SPF claims from `Authentication-Results` headers (bounded, offline)."""
    claims: list[dict[str, Any]] = []
    if len(raw_values) > MAX_AUTH_HEADERS_PER_FIELD:
        _add_warning(warnings, "auth_results_headers_truncated")
        raw_values = raw_values[:MAX_AUTH_HEADERS_PER_FIELD]

    for raw_val in raw_values:
        val_str = _coerce_header_str(raw_val)
        unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), warnings)
        if not unfolded:
            continue
        scan_text = _strip_comments_for_clause_scan(unfolded)
        segments = [seg.strip() for seg in scan_text.split(";") if seg.strip()]
        if not segments:
            continue

        # First segment before ';' is authserv-id (optionally followed by version digits)
        authserv_tok = segments[0].split()[0].strip(" ;,()").lower() if segments[0].split() else ""
        # Guard against malformed header that starts directly with `spf=` (missing authserv-id)
        if "=" in authserv_tok:
            authserv_id: str | None = None
            result_segments = segments
            _add_warning(warnings, "spf_missing_authserv_id")
        else:
            authserv_id = authserv_tok[:MAX_DOMAIN_LENGTH] if authserv_tok else None
            result_segments = segments[1:]

        for seg in result_segments:
            tokens = seg.split()
            if not tokens:
                continue
            first_tok = tokens[0].lower()
            if not first_tok.startswith("spf="):
                continue

            raw_status = tokens[0].split("=", 1)[1] if "=" in tokens[0] else ""
            status = _normalize_spf_status(raw_status, warnings)

            auth_domain: str | None = None
            helo_id: str | None = None
            for tok in tokens[1:]:
                if "=" not in tok:
                    continue
                k, v = tok.split("=", 1)
                kl = k.strip().lower()
                if kl in ("smtp.mailfrom", "envelope-from"):
                    auth_domain = _extract_domain_only_token(v, warnings)
                elif kl in ("smtp.helo", "smtp.ehlo", "helo", "ehlo"):
                    helo_id = _extract_domain_only_token(v, warnings)

            claims.append(
                {
                    "source": "authentication_results",
                    "status": status,
                    "authenticated_domain": auth_domain,
                    "helo_identity": helo_id,
                    "authserv_id": authserv_id,
                }
            )
    return claims


def _parse_received_spf_claims(
    raw_values: list[Any],
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Extract SPF claims from `Received-SPF` headers (RFC 7208 style, bounded)."""
    claims: list[dict[str, Any]] = []
    if len(raw_values) > MAX_AUTH_HEADERS_PER_FIELD:
        _add_warning(warnings, "received_spf_headers_truncated")
        raw_values = raw_values[:MAX_AUTH_HEADERS_PER_FIELD]

    for raw_val in raw_values:
        val_str = _coerce_header_str(raw_val)
        unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), warnings)
        if not unfolded:
            _add_warning(warnings, "received_spf_empty_value")
            continue

        scan_text = _strip_comments_for_clause_scan(unfolded)
        tokens = scan_text.split()
        if not tokens:
            continue

        raw_status = tokens[0].rstrip(":;")
        status = _normalize_spf_status(raw_status, warnings)

        auth_domain: str | None = None
        helo_id: str | None = None
        for tok in tokens[1:]:
            if "=" not in tok:
                continue
            k, v = tok.split("=", 1)
            kl = k.strip().lower().lstrip("(")
            if kl in ("envelope-from", "smtp.mailfrom"):
                auth_domain = _extract_domain_only_token(v, warnings)
            elif kl in ("helo", "ehlo", "smtp.helo"):
                helo_id = _extract_domain_only_token(v, warnings)

        # Received-SPF has no trusted authserv-id binding -> always unverified
        claims.append(
            {
                "source": "received_spf",
                "status": status,
                "authenticated_domain": auth_domain,
                "helo_identity": helo_id,
                "authserv_id": None,
            }
        )
    return claims


def analyze_spf_results(
    auth_results_raw: list[Any],
    received_spf_raw: list[Any],
    *,
    trusted_authserv_ids: frozenset[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Analyze SPF claims from headers using a fail-closed evidence trust model.

    If `trusted_authserv_ids` is None or empty (the default), NO provider name
    (e.g., Gmail, Outlook, Yahoo) is implicitly trusted — extracted claims are
    always classified as `unverified` (or `conflicting` when statuses disagree).
    """
    warnings: list[str] = []
    trust_policy = frozenset(
        s.strip().lower() for s in (trusted_authserv_ids or ()) if isinstance(s, str) and s.strip()
    )

    claims = _parse_auth_results_spf(auth_results_raw, warnings)
    claims.extend(_parse_received_spf_claims(received_spf_raw, warnings))

    if not claims:
        _add_warning(warnings, "spf_evidence_missing")
        return {
            "status": "none",
            "evidence_trust": "unavailable",
            "evidence_sources": [],
            "authenticated_domain": None,
            "helo_identity": None,
            "authserv_id": None,
            "conflicting_results": False,
            "observed_statuses": [],
            "warnings": warnings,
            "explanation": "No SPF authentication results were found in Authentication-Results or Received-SPF headers.",
        }

    sources: list[str] = []
    for c in claims:
        if c["source"] not in sources:
            sources.append(c["source"])

    observed_statuses = sorted({c["status"] for c in claims})
    conflicting = len(observed_statuses) > 1

    # Choose metadata from first trusted claim if any, otherwise first claim (safe display only)
    trusted_claims = [
        c
        for c in claims
        if c["source"] == "authentication_results"
        and c["authserv_id"] is not None
        and c["authserv_id"] in trust_policy
    ]
    ref_claim = trusted_claims[0] if trusted_claims else claims[0]

    auth_domain = next((c["authenticated_domain"] for c in ([ref_claim] + claims) if c["authenticated_domain"]), None)
    helo_id = next((c["helo_identity"] for c in ([ref_claim] + claims) if c["helo_identity"]), None)
    authserv_id = ref_claim["authserv_id"] or next((c["authserv_id"] for c in claims if c["authserv_id"]), None)

    if auth_domain is None:
        _add_warning(warnings, "spf_authenticated_domain_missing")

    if conflicting:
        _add_warning(warnings, "spf_conflicting_results")
        return {
            "status": "unknown",
            "evidence_trust": "conflicting",
            "evidence_sources": sources,
            "authenticated_domain": auth_domain,
            "helo_identity": helo_id,
            "authserv_id": authserv_id,
            "conflicting_results": True,
            "observed_statuses": observed_statuses,
            "warnings": warnings,
            "explanation": (
                "Multiple conflicting SPF results were observed across authentication headers. "
                "None of the conflicting claims was selected automatically. " + SPF_TRUST_NOTE
            ),
        }

    single_status = observed_statuses[0]
    if trusted_claims:
        evidence_trust = "trusted"
        explanation = (
            f"SPF result '{single_status}' matched an explicitly configured trusted "
            "authentication service identifier. Note: no independent DNS verification was performed."
        )
    else:
        evidence_trust = "unverified"
        _add_warning(warnings, "spf_evidence_unverified")
        explanation = (
            f"SPF claim '{single_status}' was extracted from unverified header evidence. "
            + SPF_TRUST_NOTE
        )

    return {
        "status": single_status,
        "evidence_trust": evidence_trust,
        "evidence_sources": sources,
        "authenticated_domain": auth_domain,
        "helo_identity": helo_id,
        "authserv_id": authserv_id,
        "conflicting_results": False,
        "observed_statuses": observed_statuses,
        "warnings": warnings,
        "explanation": explanation,
    }


def _normalize_dkim_status(raw_status: str, warnings: list[str]) -> str:
    status = raw_status.strip(" ;,()\"'").lower()
    if status in _VALID_DKIM_STATUSES:
        return status
    _add_warning(warnings, "dkim_unknown_or_malformed_result")
    return "unknown"


def _clean_dkim_tag_token(raw_val: str, warnings: list[str]) -> str | None:
    cleaned = _strip_control_chars(raw_val, warnings).strip(" <>\"';,()")
    if not cleaned:
        return None
    if len(cleaned) > MAX_DKIM_TOKEN_LENGTH:
        _add_warning(warnings, "dkim_token_truncated")
        cleaned = cleaned[:MAX_DKIM_TOKEN_LENGTH]
    return cleaned.lower()


def _parse_auth_results_dkim(
    raw_values: list[Any],
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Extract DKIM claims from `Authentication-Results` headers (bounded, offline)."""
    claims: list[dict[str, Any]] = []
    if len(raw_values) > MAX_AUTH_HEADERS_PER_FIELD:
        _add_warning(warnings, "auth_results_headers_truncated")
        raw_values = raw_values[:MAX_AUTH_HEADERS_PER_FIELD]

    for raw_val in raw_values:
        val_str = _coerce_header_str(raw_val)
        unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), warnings)
        if not unfolded:
            continue
        scan_text = _strip_comments_for_clause_scan(unfolded)
        segments = [seg.strip() for seg in scan_text.split(";") if seg.strip()]
        if not segments:
            continue

        authserv_tok = segments[0].split()[0].strip(" ;,()").lower() if segments[0].split() else ""
        if "=" in authserv_tok:
            authserv_id: str | None = None
            result_segments = segments
            _add_warning(warnings, "dkim_missing_authserv_id")
        else:
            authserv_id = authserv_tok[:MAX_DOMAIN_LENGTH] if authserv_tok else None
            result_segments = segments[1:]

        for seg in result_segments:
            tokens = seg.split()
            if not tokens:
                continue
            first_tok = tokens[0].lower()
            if not first_tok.startswith("dkim="):
                continue

            raw_status = tokens[0].split("=", 1)[1] if "=" in tokens[0] else ""
            status = _normalize_dkim_status(raw_status, warnings)

            signing_domain: str | None = None
            selector: str | None = None
            identity_domain: str | None = None
            for tok in tokens[1:]:
                if "=" not in tok:
                    continue
                k, v = tok.split("=", 1)
                kl = k.strip().lower()
                if kl in ("header.d", "d"):
                    signing_domain = _extract_domain_only_token(v, warnings)
                elif kl in ("header.s", "s"):
                    selector = _clean_dkim_tag_token(v, warnings)
                elif kl in ("header.i", "i"):
                    # Domain-only extraction avoids exposing personal email addresses
                    identity_domain = _extract_domain_only_token(v, warnings)

            claims.append(
                {
                    "source": "authentication_results",
                    "status": status,
                    "signing_domain": signing_domain,
                    "selector": selector,
                    "identity_domain": identity_domain,
                    "authserv_id": authserv_id,
                }
            )
    return claims


def _parse_dkim_signature_headers(
    raw_values: list[Any],
    warnings: list[str],
) -> tuple[int, list[dict[str, Any]]]:
    """Extract safe metadata ONLY from `DKIM-Signature` headers (never `b=`/`bh=`)."""
    total_count = len(raw_values)
    if total_count == 0:
        return 0, []

    if total_count > MAX_AUTH_HEADERS_PER_FIELD:
        _add_warning(warnings, "dkim_signature_headers_truncated")
        to_parse = raw_values[:MAX_AUTH_HEADERS_PER_FIELD]
    else:
        to_parse = raw_values

    signatures: list[dict[str, Any]] = []
    for idx, raw_val in enumerate(to_parse):
        val_str = _coerce_header_str(raw_val)
        unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), warnings)
        if not unfolded:
            _add_warning(warnings, "dkim_signature_empty")
            continue

        tags: dict[str, str] = {}
        for part in unfolded.split(";"):
            part = part.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            kl = k.strip().lower()
            # Explicitly ignore cryptographic signature (`b=`) and body hash (`bh=`) payloads
            if kl in ("d", "s", "i", "a"):
                tags[kl] = v.strip()

        signing_domain = _extract_domain_only_token(tags["d"], warnings) if "d" in tags else None
        selector = _clean_dkim_tag_token(tags["s"], warnings) if "s" in tags else None
        identity_domain = _extract_domain_only_token(tags["i"], warnings) if "i" in tags else None
        algorithm = _clean_dkim_tag_token(tags["a"], warnings) if "a" in tags else None

        if signing_domain is None:
            _add_warning(warnings, "dkim_signature_missing_domain")
        if selector is None:
            _add_warning(warnings, "dkim_signature_missing_selector")

        signatures.append(
            {
                "index": idx,
                "signing_domain": signing_domain,
                "selector": selector,
                "identity_domain": identity_domain,
                "algorithm": algorithm,
                "cryptographically_verified": False,
            }
        )

    return total_count, signatures


def _append_unique(items: list[str], value: str | None) -> None:
    if value and value not in items:
        items.append(value)


def analyze_dkim_results(
    auth_results_raw: list[Any],
    dkim_sig_raw: list[Any],
    *,
    trusted_authserv_ids: frozenset[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Extract offline DKIM metadata & auth claims using a fail-closed trust model.

    A `DKIM-Signature` header alone is NOT verification and NEVER produces
    `evidence_trust = "trusted"`. No DNS lookups or public-key checks are performed.
    """
    warnings: list[str] = []
    trust_policy = frozenset(
        s.strip().lower() for s in (trusted_authserv_ids or ()) if isinstance(s, str) and s.strip()
    )

    sig_count, signatures = _parse_dkim_signature_headers(dkim_sig_raw, warnings)
    sig_present = sig_count > 0
    claims = _parse_auth_results_dkim(auth_results_raw, warnings)

    sources: list[str] = []
    if claims:
        sources.append("authentication_results")
    if sig_present:
        sources.append("dkim_signature")

    signing_domains: list[str] = []
    selectors: list[str] = []
    authserv_ids: list[str] = []
    for sig in signatures:
        _append_unique(signing_domains, sig["signing_domain"])
        _append_unique(selectors, sig["selector"])
    for c in claims:
        _append_unique(signing_domains, c["signing_domain"])
        _append_unique(selectors, c["selector"])
        _append_unique(authserv_ids, c["authserv_id"])

    # Case 1: Neither signature nor Authentication-Results claim
    if not sig_present and not claims:
        _add_warning(warnings, "dkim_evidence_missing")
        return {
            "status": "none",
            "evidence_trust": "unavailable",
            "signature_present": False,
            "signature_count": 0,
            "signatures": [],
            "evidence_sources": [],
            "signing_domains": [],
            "selectors": [],
            "authentication_service_ids": [],
            "conflicting_results": False,
            "observed_statuses": [],
            "warnings": warnings,
            "explanation": "No DKIM-Signature header or DKIM Authentication-Results claim was found. Missing DKIM alone does not indicate phishing.",
        }

    # Case 2: Signature metadata present, but NO Authentication-Results claim
    if sig_present and not claims:
        _add_warning(warnings, "dkim_signature_unverified_no_auth_result")
        return {
            "status": "none",
            "evidence_trust": "unverified",
            "signature_present": True,
            "signature_count": sig_count,
            "signatures": signatures,
            "evidence_sources": sources,
            "signing_domains": signing_domains,
            "selectors": selectors,
            "authentication_service_ids": [],
            "conflicting_results": False,
            "observed_statuses": [],
            "warnings": warnings,
            "explanation": (
                "DKIM-Signature header metadata is present, but no DKIM authentication result "
                "was reported. " + DKIM_TRUST_NOTE
            ),
        }

    observed_statuses = sorted({c["status"] for c in claims})
    conflicting = len(observed_statuses) > 1
    trusted_claims = [
        c
        for c in claims
        if c["authserv_id"] is not None and c["authserv_id"] in trust_policy
    ]

    if conflicting:
        _add_warning(warnings, "dkim_conflicting_results")
        return {
            "status": "unknown",
            "evidence_trust": "conflicting",
            "signature_present": sig_present,
            "signature_count": sig_count,
            "signatures": signatures,
            "evidence_sources": sources,
            "signing_domains": signing_domains,
            "selectors": selectors,
            "authentication_service_ids": authserv_ids,
            "conflicting_results": True,
            "observed_statuses": observed_statuses,
            "warnings": warnings,
            "explanation": (
                "Multiple conflicting DKIM results were observed across authentication headers. "
                "None of the conflicting claims was selected automatically. " + DKIM_TRUST_NOTE
            ),
        }

    single_status = observed_statuses[0]
    if trusted_claims:
        evidence_trust = "trusted"
        explanation = (
            f"DKIM result '{single_status}' matched an explicitly configured trusted "
            "authentication service identifier. Note: no independent cryptographic or DNS verification was performed."
        )
    else:
        evidence_trust = "unverified"
        _add_warning(warnings, "dkim_evidence_unverified")
        explanation = (
            f"DKIM claim '{single_status}' was extracted from unverified header evidence. "
            + DKIM_TRUST_NOTE
        )

    return {
        "status": single_status,
        "evidence_trust": evidence_trust,
        "signature_present": sig_present,
        "signature_count": sig_count,
        "signatures": signatures,
        "evidence_sources": sources,
        "signing_domains": signing_domains,
        "selectors": selectors,
        "authentication_service_ids": authserv_ids,
        "conflicting_results": False,
        "observed_statuses": observed_statuses,
        "warnings": warnings,
        "explanation": explanation,
    }


def _normalize_dmarc_status(raw_status: str, warnings: list[str]) -> str:
    status = raw_status.strip(" ;,()\"'").lower()
    if status in _VALID_DMARC_STATUSES:
        return status
    _add_warning(warnings, "dmarc_unknown_or_malformed_result")
    return "unknown"


def _clean_dmarc_policy(raw_val: str, warnings: list[str]) -> str | None:
    cleaned = _strip_control_chars(raw_val, warnings).strip(" <>\"';,()").lower()
    if not cleaned:
        return None
    if cleaned in _VALID_DMARC_POLICIES:
        return cleaned
    _add_warning(warnings, "dmarc_unknown_policy_value")
    return cleaned[:MAX_DKIM_TOKEN_LENGTH]


def _parse_dmarc_claims_from_header_list(
    raw_values: list[Any],
    source_name: str,
    warnings: list[str],
) -> list[dict[str, Any]]:
    """Extract DMARC claims from `Authentication-Results` or `ARC-Authentication-Results`.

    Note: Preserves parenthetical key=value metadata inside the `dmarc=` segment so
    standard RFC 8601 forms like `dmarc=pass (p=REJECT sp=NONE dis=NONE) header.from=...`
    are parsed accurately without losing policy/disposition tags.
    """
    claims: list[dict[str, Any]] = []
    if len(raw_values) > MAX_AUTH_HEADERS_PER_FIELD:
        _add_warning(warnings, f"{source_name}_headers_truncated")
        raw_values = raw_values[:MAX_AUTH_HEADERS_PER_FIELD]

    for raw_val in raw_values:
        val_str = _coerce_header_str(raw_val)
        unfolded = _strip_control_chars(val_str.replace("\r\n", " ").replace("\r", " ").replace("\n", " "), warnings)
        if not unfolded:
            continue

        # Split on ';' at top level without discarding parentheses inside dmarc segment
        segments = [seg.strip() for seg in unfolded.split(";") if seg.strip()]
        if not segments:
            continue

        # Optional leading `i=<hop>` in ARC-Authentication-Results before authserv-id
        start_seg = 0
        authserv_id: str | None = None
        first_tokens = segments[0].split()
        if source_name == "arc_authentication_results" and first_tokens and first_tokens[0].lower().startswith("i="):
            first_tokens = first_tokens[1:]
        if first_tokens:
            lead = first_tokens[0].strip(" ;,()").lower()
            if "=" in lead:
                _add_warning(warnings, "dmarc_missing_authserv_id")
            else:
                authserv_id = lead[:MAX_DOMAIN_LENGTH] if lead else None
                start_seg = 1

        for seg in segments[start_seg:]:
            # Flatten parentheses into spaces ONLY for bounded key=value token extraction
            flat_seg = seg.replace("(", " ").replace(")", " ")
            tokens = flat_seg.split()
            if not tokens:
                continue
            if not tokens[0].lower().startswith("dmarc="):
                continue

            raw_status = tokens[0].split("=", 1)[1] if "=" in tokens[0] else ""
            status = _normalize_dmarc_status(raw_status, warnings)

            header_from_domain: str | None = None
            disposition: str | None = None
            published_policy: str | None = None
            subdomain_policy: str | None = None
            spf_align: str | None = None
            dkim_align: str | None = None

            for tok in tokens[1:]:
                if "=" not in tok:
                    continue
                k, v = tok.split("=", 1)
                kl = k.strip().lower()
                if kl == "header.from":
                    header_from_domain = _extract_domain_only_token(v, warnings)
                elif kl in ("disposition", "dis"):
                    disposition = _clean_dkim_tag_token(v, warnings)
                elif kl == "p":
                    published_policy = _clean_dmarc_policy(v, warnings)
                elif kl == "sp":
                    subdomain_policy = _clean_dmarc_policy(v, warnings)
                elif kl in ("spf", "aspf"):
                    spf_align = _clean_dkim_tag_token(v, warnings)
                elif kl in ("dkim", "adkim"):
                    dkim_align = _clean_dkim_tag_token(v, warnings)

            claims.append(
                {
                    "source": source_name,
                    "status": status,
                    "header_from_domain": header_from_domain,
                    "disposition": disposition,
                    "published_policy": published_policy,
                    "subdomain_policy": subdomain_policy,
                    "spf_alignment": spf_align,
                    "dkim_alignment": dkim_align,
                    "authserv_id": authserv_id,
                }
            )
    return claims


def analyze_dmarc_results(
    auth_results_raw: list[Any],
    arc_auth_results_raw: list[Any],
    *,
    trusted_authserv_ids: frozenset[str] | set[str] | None = None,
) -> dict[str, Any]:
    """Extract offline DMARC claims from `Authentication-Results` and separate ARC headers.

    ARC claims are NEVER promoted to `trusted` via `trusted_authserv_ids` in this task.
    Published policy (`p=`) is strictly separated from the reported DMARC pass/fail result.
    Alignment fields reflect ONLY values reported in headers (never independently computed).
    """
    warnings: list[str] = []
    trust_policy = frozenset(
        s.strip().lower() for s in (trusted_authserv_ids or ()) if isinstance(s, str) and s.strip()
    )

    claims = _parse_dmarc_claims_from_header_list(auth_results_raw, "authentication_results", warnings)
    arc_claims = _parse_dmarc_claims_from_header_list(arc_auth_results_raw, "arc_authentication_results", warnings)
    if arc_claims:
        _add_warning(warnings, "arc_evidence_unverified")

    all_claims = claims + arc_claims
    if not all_claims:
        _add_warning(warnings, "dmarc_evidence_missing")
        return {
            "status": "none",
            "evidence_trust": "unavailable",
            "evidence_sources": [],
            "header_from_domain": None,
            "disposition": None,
            "published_policy": None,
            "subdomain_policy": None,
            "spf_alignment": None,
            "dkim_alignment": None,
            "alignment_source": "not_reported",
            "authentication_service_ids": [],
            "conflicting_results": False,
            "observed_statuses": [],
            "warnings": warnings,
            "explanation": "No DMARC authentication results were found in Authentication-Results or ARC-Authentication-Results headers. Missing DMARC alone does not indicate phishing.",
        }

    sources: list[str] = []
    authserv_ids: list[str] = []
    for c in all_claims:
        _append_unique(sources, c["source"])
        _append_unique(authserv_ids, c["authserv_id"])

    observed_statuses = sorted({c["status"] for c in all_claims})
    conflicting = len(observed_statuses) > 1

    # Only ordinary Authentication-Results claims can match explicit trusted_authserv_ids
    trusted_claims = [
        c
        for c in claims
        if c["authserv_id"] is not None and c["authserv_id"] in trust_policy
    ]
    ref = trusted_claims[0] if trusted_claims else all_claims[0]
    order = [ref] + all_claims

    header_from_domain = next((c["header_from_domain"] for c in order if c["header_from_domain"]), None)
    disposition = next((c["disposition"] for c in order if c["disposition"]), None)
    published_policy = next((c["published_policy"] for c in order if c["published_policy"]), None)
    subdomain_policy = next((c["subdomain_policy"] for c in order if c["subdomain_policy"]), None)
    spf_alignment = next((c["spf_alignment"] for c in order if c["spf_alignment"]), None)
    dkim_alignment = next((c["dkim_alignment"] for c in order if c["dkim_alignment"]), None)
    alignment_source = "reported_header_claim" if (spf_alignment or dkim_alignment) else "not_reported"

    if conflicting:
        _add_warning(warnings, "dmarc_conflicting_results")
        return {
            "status": "unknown",
            "evidence_trust": "conflicting",
            "evidence_sources": sources,
            "header_from_domain": header_from_domain,
            "disposition": disposition,
            "published_policy": published_policy,
            "subdomain_policy": subdomain_policy,
            "spf_alignment": spf_alignment,
            "dkim_alignment": dkim_alignment,
            "alignment_source": alignment_source,
            "authentication_service_ids": authserv_ids,
            "conflicting_results": True,
            "observed_statuses": observed_statuses,
            "warnings": warnings,
            "explanation": (
                "Multiple conflicting DMARC results were observed across authentication/ARC headers. "
                "None of the conflicting claims was selected automatically. " + DMARC_TRUST_NOTE
            ),
        }

    single_status = observed_statuses[0]
    if trusted_claims:
        evidence_trust = "trusted"
        explanation = (
            f"DMARC result '{single_status}' matched an explicitly configured trusted "
            "authentication service identifier. Note: published policy and alignment are reported header claims only, "
            "with no independent DNS evaluation."
        )
    else:
        evidence_trust = "unverified"
        _add_warning(warnings, "dmarc_evidence_unverified")
        explanation = (
            f"DMARC claim '{single_status}' was extracted from unverified header evidence. "
            + DMARC_TRUST_NOTE
        )

    return {
        "status": single_status,
        "evidence_trust": evidence_trust,
        "evidence_sources": sources,
        "header_from_domain": header_from_domain,
        "disposition": disposition,
        "published_policy": published_policy,
        "subdomain_policy": subdomain_policy,
        "spf_alignment": spf_alignment,
        "dkim_alignment": dkim_alignment,
        "alignment_source": alignment_source,
        "authentication_service_ids": authserv_ids,
        "conflicting_results": False,
        "observed_statuses": observed_statuses,
        "warnings": warnings,
        "explanation": explanation,
    }


def _make_indicator(
    *,
    code: str,
    category: str,
    severity: str,
    title: str,
    description: str,
    evidence_source: str,
    evidence_trust: str,
    confidence: str,
    recommendation: str,
) -> dict[str, Any]:
    return {
        "code": code,
        "category": category,
        "severity": severity,
        "title": title,
        "description": description,
        "evidence_source": evidence_source,
        "evidence_trust": evidence_trust,
        "confidence": confidence,
        "recommendation": recommendation,
    }


def generate_header_indicators(
    *,
    from_addresses: list[str] | None = None,
    reply_to_addresses: list[str] | None = None,
    field_presence: dict[str, bool],
    duplicate_fields: list[str],
    parse_warnings: list[str],
    received_count: int,
    received_entries: list[dict[str, Any]],
    received_parse_warnings: list[str],
    message_id_present: bool,
    message_id_valid: bool,
    message_id_warnings: list[str],
    sender_mismatch_analysis: dict[str, Any],
    spf_analysis: dict[str, Any],
    dkim_analysis: dict[str, Any],
    dmarc_analysis: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build bounded, deduplicated, explainable header indicators + summary assessment.

    Strictly conservative & offline:
    - Never assigns `high` severity based solely on missing headers.
    - Never treats unverified auth failures as confirmed failures.
    - Never includes raw personal email addresses or full raw header strings.
    - Never emits a final phishing probability or risk score.
    """
    indicators: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    def _add(item: dict[str, Any]) -> None:
        code = item["code"]
        if code in seen_codes or len(indicators) >= MAX_HEADER_INDICATORS:
            return
        seen_codes.add(code)
        indicators.append(item)

    # --- 1. Sender identity indicators ---
    fr = sender_mismatch_analysis.get("from_reply_to") or {}
    fr_codes = set(fr.get("reason_codes") or ())
    if fr.get("status") == "mismatch" and fr.get("domain_mismatch") is True:
        _add(
            _make_indicator(
                code="FROM_REPLY_TO_DOMAIN_MISMATCH",
                category="sender_identity",
                severity="medium",
                title="From and Reply-To domains differ",
                description=(
                    "Observed by sender mismatch analysis: the normalized From and Reply-To headers use different domains. "
                    "Evidence is unverified (submitted headers may be altered). Replies could be routed to a separate organization, "
                    "though legitimate services sometimes do this."
                ),
                evidence_source="sender_mismatch_analysis.from_reply_to",
                evidence_trust="unverified",
                confidence="medium",
                recommendation="Verify the reply-to domain carefully via an independent trusted channel before responding.",
            )
        )
    elif fr.get("status") == "mismatch" and fr.get("address_mismatch") is True:
        _add(
            _make_indicator(
                code="FROM_REPLY_TO_LOCAL_PART_MISMATCH",
                category="sender_identity",
                severity="low",
                title="From and Reply-To use different addresses on the same domain",
                description=(
                    "Observed by sender mismatch analysis: From and Reply-To share the same domain but use different local parts. "
                    "Evidence is unverified. Support and team inboxes commonly behave this way, so treat this as a minor cue."
                ),
                evidence_source="sender_mismatch_analysis.from_reply_to",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Confirm the intended reply destination if the message requests sensitive action.",
            )
        )

    rp = sender_mismatch_analysis.get("from_return_path") or {}
    rp_codes = set(rp.get("reason_codes") or ())
    if rp.get("status") == "mismatch" and rp.get("domain_mismatch") is True:
        if "from_return_path_subdomain_difference" in rp_codes:
            _add(
                _make_indicator(
                    code="FROM_RETURN_PATH_SUBDOMAIN_DIFF",
                    category="sender_identity",
                    severity="info",
                    title="From and Return-Path use related subdomains",
                    description=(
                        "Observed by sender mismatch analysis: From and Return-Path share a parent/subdomain relationship. "
                        "Evidence is unverified. Legitimate bounce and bulk-mail servers frequently use dedicated subdomains."
                    ),
                    evidence_source="sender_mismatch_analysis.from_return_path",
                    evidence_trust="unverified",
                    confidence="low",
                    recommendation="No action needed solely for this subdomain pattern; review other authentication cues.",
                )
            )
        elif "possible_third_party_mail_service" in rp_codes or "possible_forwarding_or_bounce_pattern" in rp_codes:
            _add(
                _make_indicator(
                    code="FROM_RETURN_PATH_ESP_OR_FORWARD",
                    category="sender_identity",
                    severity="info",
                    title="From and Return-Path differ (third-party mail/forwarding pattern)",
                    description=(
                        "Observed by sender mismatch analysis: Return-Path uses a different domain consistent with a third-party "
                        "mail service or forwarding pattern. Evidence is unverified; domain suffixes alone never prove authenticity."
                    ),
                    evidence_source="sender_mismatch_analysis.from_return_path",
                    evidence_trust="unverified",
                    confidence="low",
                    recommendation="Check whether you expect mail from this sender through a mailing service or forwarder.",
                )
            )
        else:
            _add(
                _make_indicator(
                    code="FROM_RETURN_PATH_DOMAIN_MISMATCH",
                    category="sender_identity",
                    severity="low",
                    title="From and Return-Path domains differ",
                    description=(
                        "Observed by sender mismatch analysis: the From and Return-Path headers use different domains. "
                        "Evidence is unverified. Forwarding, mailing lists, and legitimate bulk senders can also cause this difference."
                    ),
                    evidence_source="sender_mismatch_analysis.from_return_path",
                    evidence_trust="unverified",
                    confidence="low",
                    recommendation="Review alongside SPF/DMARC results and email content before trusting urgent requests.",
                )
            )

    if (
        fr.get("status") == "ambiguous"
        or rp.get("status") == "ambiguous"
        or bool(duplicate_fields)
        or "multiple_from_addresses" in fr_codes
        or len(from_addresses or ()) > 1
        or len(reply_to_addresses or ()) > 1
    ):
        _add(
            _make_indicator(
                code="AMBIGUOUS_OR_MULTIPLE_SENDER_HEADERS",
                category="sender_identity",
                severity="low",
                title="Multiple or duplicate sender headers detected",
                description=(
                    "Observed by sender header parsing: multiple addresses or duplicate From/Reply-To/Return-Path headers were present. "
                    "Evidence is unverified. Ambiguous sender headers prevent a single unambiguous identity comparison."
                ),
                evidence_source="sender_header_parser",
                evidence_trust="unverified",
                confidence="medium",
                recommendation="Treat sender identity with caution and verify the message through an independent channel.",
            )
        )

    if not field_presence.get("from", False):
        _add(
            _make_indicator(
                code="MISSING_FROM_HEADER",
                category="sender_identity",
                severity="low",
                title="From header is missing",
                description=(
                    "Observed by sender header parsing: no From header was present in the submitted block. "
                    "Evidence is unavailable. Missing headers may reflect incomplete copy/paste rather than malicious intent."
                ),
                evidence_source="sender_header_parser",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Confirm that complete raw email headers were copied from the mail client.",
            )
        )

    if any(w in parse_warnings for w in ("malformed_address_skipped", "from_no_valid_address_extracted", "malformed_header_line_skipped")):
        _add(
            _make_indicator(
                code="MALFORMED_SENDER_HEADER",
                category="sender_identity",
                severity="low",
                title="Malformed sender or header line skipped",
                description=(
                    "Observed by sender header parsing: one or more header lines or addresses did not conform to standard syntax. "
                    "Evidence is unverified. Malformed headers can arise from copy/paste truncation or deliberate obfuscation."
                ),
                evidence_source="sender_header_parser",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Re-copy the full raw headers cleanly and inspect other warning signs.",
            )
        )

    # --- 2. Routing indicators (`Received` & `Message-ID`) ---
    if any(w in received_parse_warnings for w in ("received_malformed_or_unrecognized", "received_invalid_timestamp", "received_empty_value")):
        _add(
            _make_indicator(
                code="MALFORMED_RECEIVED_HEADER",
                category="routing",
                severity="low",
                title="Malformed or unusual Received header entry",
                description=(
                    "Observed by Received header analysis: one or more relay entries had unrecognized structure or an invalid timestamp. "
                    "Evidence is unverified because Received headers can be forged before trusted servers receive the message."
                ),
                evidence_source="received_headers",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Avoid relying solely on submitted routing hops; verify the message via official channels.",
            )
        )

    if "received_duplicate_entries_detected" in received_parse_warnings:
        _add(
            _make_indicator(
                code="DUPLICATE_RECEIVED_HEADERS",
                category="routing",
                severity="low",
                title="Duplicate Received header entries detected",
                description=(
                    "Observed by Received header analysis: identical Received lines appeared more than once. "
                    "Evidence is unverified. Duplicates may occur due to relay loops, copy/paste mistakes, or header tampering."
                ),
                evidence_source="received_headers",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Confirm the original headers were copied completely without repeated lines.",
            )
        )

    # Check structural timestamp inversion only when >= 2 valid timestamps exist
    valid_ts = [e["timestamp"] for e in received_entries if e.get("timestamp_valid") and e.get("timestamp")]
    if len(valid_ts) >= 2 and any(valid_ts[i] < valid_ts[i + 1] for i in range(len(valid_ts) - 1)):
        _add(
            _make_indicator(
                code="RECEIVED_TIMESTAMP_ORDER_ANOMALY",
                category="routing",
                severity="low",
                title="Non-chronological Received header timestamps",
                description=(
                    "Observed by Received header analysis: a newer (higher) hop lists an earlier timestamp than a lower hop. "
                    "Evidence is unverified. Clock skew across servers can legitimately cause this, as can altered headers."
                ),
                evidence_source="received_headers",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Consider alongside other indicators; do not treat minor clock drift as proof of phishing.",
            )
        )

    if received_count == 0:
        _add(
            _make_indicator(
                code="MISSING_RECEIVED_HEADERS",
                category="routing",
                severity="info",
                title="No Received headers present",
                description=(
                    "Observed by Received header analysis: zero Received hops were supplied. "
                    "Evidence is unavailable. Users often copy only partial headers, so absence alone is not suspicious."
                ),
                evidence_source="received_headers",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Include the full raw header block if routing context is needed.",
            )
        )

    if not message_id_present:
        _add(
            _make_indicator(
                code="MISSING_MESSAGE_ID",
                category="routing",
                severity="info",
                title="Message-ID header is missing",
                description=(
                    "Observed by Message-ID analysis: no Message-ID header was found. "
                    "Evidence is unavailable. Missing Message-ID does not prove phishing on its own."
                ),
                evidence_source="message_id",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Check whether the header block was truncated when copied.",
            )
        )
    elif not message_id_valid or "message_id_duplicate" in message_id_warnings:
        _add(
            _make_indicator(
                code="MALFORMED_OR_DUPLICATE_MESSAGE_ID",
                category="routing",
                severity="low",
                title="Malformed or duplicate Message-ID header",
                description=(
                    "Observed by Message-ID analysis: the Message-ID failed basic structural checks or appeared more than once. "
                    "Evidence is unverified. Unusual formatting alone does not prove phishing."
                ),
                evidence_source="message_id",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Treat as a minor structural anomaly and review other sender and content cues.",
            )
        )

    # --- 3. SPF indicators ---
    spf_st = spf_analysis.get("status", "none")
    spf_tr = spf_analysis.get("evidence_trust", "unavailable")
    if spf_tr == "conflicting":
        _add(
            _make_indicator(
                code="SPF_CONFLICTING_RESULTS",
                category="spf",
                severity="medium",
                title="Conflicting SPF results reported",
                description=(
                    "Observed by SPF analysis: multiple authentication headers reported disagreeing SPF statuses. "
                    "Evidence is conflicting and not independently DNS-verified."
                ),
                evidence_source="spf_analysis",
                evidence_trust="conflicting",
                confidence="low",
                recommendation="Do not trust any single SPF claim in these headers; verify sender legitimacy independently.",
            )
        )
    elif spf_tr == "unavailable":
        _add(
            _make_indicator(
                code="SPF_EVIDENCE_MISSING",
                category="spf",
                severity="info",
                title="No SPF result present in headers",
                description=(
                    "Observed by SPF analysis: no SPF claim was found in Authentication-Results or Received-SPF. "
                    "Evidence is unavailable. Missing SPF evidence alone does not indicate phishing."
                ),
                evidence_source="spf_analysis",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Rely on other verified signals or inspect headers from the receiving mail server.",
            )
        )
    elif spf_st == "fail":
        sev = "high" if spf_tr == "trusted" else "medium"
        conf = "medium" if spf_tr == "trusted" else "low"
        _add(
            _make_indicator(
                code="SPF_REPORTED_FAIL",
                category="spf",
                severity=sev,
                title="Reported SPF failure",
                description=(
                    f"Observed by SPF analysis: a header reports spf=fail (evidence trust: {spf_tr}; no independent DNS check). "
                    "Forwarding or unauthorized sending can both trigger SPF failures, so this warrants closer review."
                ),
                evidence_source="spf_analysis",
                evidence_trust=spf_tr,
                confidence=conf,
                recommendation="Check for legitimate forwarding and verify any sensitive request independently.",
            )
        )
    elif spf_st == "softfail":
        _add(
            _make_indicator(
                code="SPF_REPORTED_SOFTFAIL",
                category="spf",
                severity="low",
                title="Reported SPF softfail",
                description=(
                    f"Observed by SPF analysis: a header reports spf=softfail (evidence trust: {spf_tr}; no independent DNS check). "
                    "The sending host may not be explicitly authorized by the domain."
                ),
                evidence_source="spf_analysis",
                evidence_trust=spf_tr,
                confidence="low",
                recommendation="Review sender mismatch cues and avoid acting on urgent links before verifying.",
            )
        )
    elif spf_tr == "unverified":
        _add(
            _make_indicator(
                code="SPF_CLAIM_UNVERIFIED",
                category="spf",
                severity="info",
                title="Unverified SPF claim in headers",
                description=(
                    f"Observed by SPF analysis: header claims spf={spf_st}, but no trusted receiver policy verified the header source. "
                    "Evidence is unverified and must not be treated as proof of authenticity."
                ),
                evidence_source="spf_analysis",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Do not rely on an unverified SPF pass claim alone to trust this email.",
            )
        )

    # --- 4. DKIM indicators ---
    dkim_st = dkim_analysis.get("status", "none")
    dkim_tr = dkim_analysis.get("evidence_trust", "unavailable")
    dkim_sig_present = bool(dkim_analysis.get("signature_present"))
    if dkim_tr == "conflicting":
        _add(
            _make_indicator(
                code="DKIM_CONFLICTING_RESULTS",
                category="dkim",
                severity="medium",
                title="Conflicting DKIM results reported",
                description=(
                    "Observed by DKIM analysis: multiple headers reported disagreeing DKIM statuses. "
                    "Evidence is conflicting and not cryptographically verified offline."
                ),
                evidence_source="dkim_analysis",
                evidence_trust="conflicting",
                confidence="low",
                recommendation="Do not rely on a single DKIM claim; verify the sender via a trusted channel.",
            )
        )
    elif dkim_sig_present and dkim_st == "none":
        _add(
            _make_indicator(
                code="DKIM_SIGNATURE_UNVERIFIED",
                category="dkim",
                severity="info",
                title="DKIM signature present without authentication result",
                description=(
                    "Observed by DKIM analysis: DKIM-Signature metadata is present, but no DKIM authentication result was reported "
                    "and no cryptographic verification was performed. Evidence is unverified."
                ),
                evidence_source="dkim_analysis",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Do not treat signature presence alone as proof that the email is authentic.",
            )
        )
    elif dkim_tr == "unavailable":
        _add(
            _make_indicator(
                code="DKIM_EVIDENCE_MISSING",
                category="dkim",
                severity="info",
                title="No DKIM evidence present in headers",
                description=(
                    "Observed by DKIM analysis: no DKIM-Signature or DKIM authentication result was found. "
                    "Evidence is unavailable. Missing DKIM alone does not prove phishing."
                ),
                evidence_source="dkim_analysis",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Evaluate the email using its body content, sender alignment, and other cues.",
            )
        )
    elif dkim_st == "fail":
        sev = "high" if dkim_tr == "trusted" else "medium"
        conf = "medium" if dkim_tr == "trusted" else "low"
        _add(
            _make_indicator(
                code="DKIM_REPORTED_FAIL",
                category="dkim",
                severity=sev,
                title="Reported DKIM failure",
                description=(
                    f"Observed by DKIM analysis: a header reports dkim=fail (evidence trust: {dkim_tr}; no independent cryptographic check). "
                    "Mailing-list edits or tampering can both cause DKIM failures."
                ),
                evidence_source="dkim_analysis",
                evidence_trust=dkim_tr,
                confidence=conf,
                recommendation="Verify message authenticity independently before trusting attachments or links.",
            )
        )
    elif dkim_tr == "unverified":
        _add(
            _make_indicator(
                code="DKIM_CLAIM_UNVERIFIED",
                category="dkim",
                severity="info",
                title="Unverified DKIM claim in headers",
                description=(
                    f"Observed by DKIM analysis: header claims dkim={dkim_st}, but no trusted receiver policy verified the header source. "
                    "Evidence is unverified and does not independently prove authenticity."
                ),
                evidence_source="dkim_analysis",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Do not rely on an unverified DKIM pass claim alone to trust this email.",
            )
        )

    # --- 5. DMARC indicators ---
    dmarc_st = dmarc_analysis.get("status", "none")
    dmarc_tr = dmarc_analysis.get("evidence_trust", "unavailable")
    if dmarc_tr == "conflicting":
        _add(
            _make_indicator(
                code="DMARC_CONFLICTING_RESULTS",
                category="dmarc",
                severity="medium",
                title="Conflicting DMARC results reported",
                description=(
                    "Observed by DMARC analysis: multiple headers (Authentication-Results / ARC) reported disagreeing DMARC statuses. "
                    "Evidence is conflicting and not independently DNS-verified."
                ),
                evidence_source="dmarc_analysis",
                evidence_trust="conflicting",
                confidence="low",
                recommendation="Treat conflicting DMARC claims cautiously and confirm the sender through an official channel.",
            )
        )
    elif dmarc_tr == "unavailable":
        _add(
            _make_indicator(
                code="DMARC_EVIDENCE_MISSING",
                category="dmarc",
                severity="info",
                title="No DMARC result present in headers",
                description=(
                    "Observed by DMARC analysis: no DMARC claim was found in Authentication-Results or ARC-Authentication-Results. "
                    "Evidence is unavailable. Missing DMARC alone does not indicate phishing."
                ),
                evidence_source="dmarc_analysis",
                evidence_trust="unavailable",
                confidence="low",
                recommendation="Assess sender trustworthiness using content and independent verification.",
            )
        )
    elif dmarc_st == "fail":
        sev = "high" if dmarc_tr == "trusted" else "medium"
        conf = "medium" if dmarc_tr == "trusted" else "low"
        _add(
            _make_indicator(
                code="DMARC_REPORTED_FAIL",
                category="dmarc",
                severity=sev,
                title="Reported DMARC failure",
                description=(
                    f"Observed by DMARC analysis: a header reports dmarc=fail (evidence trust: {dmarc_tr}; no independent DNS check). "
                    "A reported failure warrants caution, though it does not independently prove phishing."
                ),
                evidence_source="dmarc_analysis",
                evidence_trust=dmarc_tr,
                confidence=conf,
                recommendation="Avoid clicking links or sharing sensitive info until sender identity is confirmed independently.",
            )
        )
    elif dmarc_tr == "unverified":
        _add(
            _make_indicator(
                code="DMARC_CLAIM_UNVERIFIED",
                category="dmarc",
                severity="info",
                title="Unverified DMARC claim in headers",
                description=(
                    f"Observed by DMARC analysis: header claims dmarc={dmarc_st}, but no trusted receiver policy verified the header source. "
                    "Evidence is unverified and published policy does not imply a passing result."
                ),
                evidence_source="dmarc_analysis",
                evidence_trust="unverified",
                confidence="low",
                recommendation="Do not treat an unverified DMARC claim alone as proof of safety.",
            )
        )

    if dmarc_analysis.get("alignment_source") == "reported_header_claim":
        spf_al = dmarc_analysis.get("spf_alignment")
        dkim_al = dmarc_analysis.get("dkim_alignment")
        if spf_al or dkim_al:
            _add(
                _make_indicator(
                    code="DMARC_ALIGNMENT_REPORTED",
                    category="dmarc",
                    severity="info",
                    title="Reported SPF/DKIM alignment metadata present",
                    description=(
                        "Observed by DMARC analysis: alignment values were reported by the submitted header "
                        f"(evidence trust: {dmarc_tr}; not independently calculated by this application)."
                    ),
                    evidence_source="dmarc_analysis",
                    evidence_trust=dmarc_tr,
                    confidence="low",
                    recommendation="Review alignment alongside trusted receiver evidence when available.",
                )
            )

    # --- Summary Assessment ---
    high_cnt = sum(1 for i in indicators if i["severity"] == "high")
    med_cnt = sum(1 for i in indicators if i["severity"] == "medium")
    low_cnt = sum(1 for i in indicators if i["severity"] == "low")
    info_cnt = sum(1 for i in indicators if i["severity"] == "info")
    actionable = high_cnt + med_cnt + low_cnt

    all_auth_unavailable = (
        spf_tr == "unavailable" and dkim_tr == "unavailable" and dmarc_tr == "unavailable"
    )
    if actionable > 0:
        assessment = "indicators_detected"
    elif all_auth_unavailable and received_count == 0:
        assessment = "insufficient_evidence"
    else:
        assessment = "no_significant_indicators"

    summary = {
        "indicator_count": len(indicators),
        "high_count": high_cnt,
        "medium_count": med_cnt,
        "low_count": low_cnt,
        "info_count": info_cnt,
        "assessment": assessment,
        "limitations": list(HEADER_SECURITY_LIMITATIONS),
    }
    return indicators, summary


def parse_sender_headers(
    raw_headers: str,
    *,
    trusted_authserv_ids: frozenset[str] | set[str] | None = None,
) -> EmailSenderHeadersResult:
    """Extract sender, routing, Message-ID, mismatch checks, SPF/DKIM/DMARC, and indicators.

    Raises:
        EmailHeaderParseError: If input is not a string, is empty/whitespace-only,
            contains null bytes, or exceeds `EMAIL_HEADERS_MAX_CHARS` (25,000 chars).

    Note:
        Display names are untrusted and are NEVER treated as verified identities.
        Missing `Reply-To` or `Return-Path` values are normal and NOT treated as malicious.
        `Received` headers can be forged or altered before trusted infrastructure receives them.
        The `Message-ID` domain does not prove sender identity.
    """
    warnings: list[str] = []
    header_bytes = _prepare_header_block(raw_headers, warnings)

    parser = BytesParser(policy=email.policy.compat32)
    message = parser.parsebytes(header_bytes, headersonly=True)

    field_presence: dict[str, bool] = {}
    duplicate_fields: list[str] = []
    extracted_addr: dict[str, list[str]] = {}
    extracted_names: dict[str, list[str]] = {}

    for field_key, header_name in _TARGET_HEADERS:
        raw_values = message.get_all(header_name) or []
        present = len(raw_values) > 0
        field_presence[field_key] = present
        if len(raw_values) > 1:
            duplicate_fields.append(field_key)

        addrs, names = _extract_addresses_and_names(
            raw_values,
            field_key,
            warnings,
            include_display_names=(field_key != "return_path"),
        )
        extracted_addr[field_key] = addrs
        extracted_names[field_key] = names

    # Task 11.3: `Received` & `Message-ID`
    received_raw = message.get_all("Received") or []
    received_count, received_entries, received_warnings = _parse_received_headers(received_raw)

    msg_id_raw = message.get_all("Message-ID") or []
    msg_id, msg_id_domain, msg_id_present, msg_id_valid, msg_id_warnings = _parse_message_id_header(msg_id_raw)

    # Task 11.4: conservative sender / reply-address mismatch analysis
    mismatch_analysis = analyze_sender_mismatches(
        extracted_addr["from"],
        extracted_addr["reply_to"],
        extracted_addr["return_path"],
        duplicate_fields,
        warnings,
    )

    # Task 11.5: offline SPF result extraction with fail-closed trust model
    auth_results_raw = message.get_all("Authentication-Results") or []
    received_spf_raw = message.get_all("Received-SPF") or []
    spf_analysis = analyze_spf_results(
        auth_results_raw,
        received_spf_raw,
        trusted_authserv_ids=trusted_authserv_ids,
    )

    # Task 11.6: offline DKIM metadata & auth result extraction with fail-closed trust model
    dkim_sig_raw = message.get_all("DKIM-Signature") or []
    dkim_analysis = analyze_dkim_results(
        auth_results_raw,
        dkim_sig_raw,
        trusted_authserv_ids=trusted_authserv_ids,
    )

    # Task 11.7: offline DMARC & separate ARC extraction with fail-closed trust model
    arc_auth_results_raw = message.get_all("ARC-Authentication-Results") or []
    dmarc_analysis = analyze_dmarc_results(
        auth_results_raw,
        arc_auth_results_raw,
        trusted_authserv_ids=trusted_authserv_ids,
    )

    # Task 11.8: unified explainable suspicious header indicators & conservative summary
    header_indicators, header_security_summary = generate_header_indicators(
        from_addresses=extracted_addr["from"],
        reply_to_addresses=extracted_addr["reply_to"],
        field_presence=field_presence,
        duplicate_fields=duplicate_fields,
        parse_warnings=warnings,
        received_count=received_count,
        received_entries=received_entries,
        received_parse_warnings=received_warnings,
        message_id_present=msg_id_present,
        message_id_valid=msg_id_valid,
        message_id_warnings=msg_id_warnings,
        sender_mismatch_analysis=mismatch_analysis,
        spf_analysis=spf_analysis,
        dkim_analysis=dkim_analysis,
        dmarc_analysis=dmarc_analysis,
    )

    return EmailSenderHeadersResult(
        from_addresses=extracted_addr["from"],
        from_display_names=extracted_names["from"],
        reply_to_addresses=extracted_addr["reply_to"],
        reply_to_display_names=extracted_names["reply_to"],
        return_path_addresses=extracted_addr["return_path"],
        field_presence=field_presence,
        duplicate_fields=duplicate_fields,
        parse_warnings=warnings,
        received_count=received_count,
        received_entries=received_entries,
        received_parse_warnings=received_warnings,
        received_trust_note=RECEIVED_TRUST_NOTE,
        message_id=msg_id,
        message_id_domain=msg_id_domain,
        message_id_present=msg_id_present,
        message_id_valid=msg_id_valid,
        message_id_warnings=msg_id_warnings,
        message_id_identity_note=MESSAGE_ID_IDENTITY_NOTE,
        sender_mismatch_analysis=mismatch_analysis,
        spf_analysis=spf_analysis,
        dkim_analysis=dkim_analysis,
        dmarc_analysis=dmarc_analysis,
        header_indicators=header_indicators,
        header_security_summary=header_security_summary,
    )
