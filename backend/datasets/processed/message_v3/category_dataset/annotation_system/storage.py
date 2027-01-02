"""Isolated, blind, auditable storage & quality engine (Milestone 13 Task 13.1).

Design guarantees:
  - Original `category_annotation_queue.csv` is opened STRICTLY READ-ONLY.
  - Reviewers NEVER see legacy binary labels, partner labels, partner identities,
    or any automated category guesses.
  - One reviewer_id can NEVER complete both independent review slots for a message.
  - Duplicate submissions by the same slot/reviewer for the same record are rejected.
  - Append-only audit log records hashes/metadata only — ZERO raw message text logged.
  - No hardcoded secrets or credentials anywhere in source or UI code.
  - Fail-closed training export refuses to write unless Task 12.4 gates AND
    release Cohen's kappa >= 0.85 (n >= 200 overlap) pass.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import os
import random
import re
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CATEGORY_DATASET_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = CATEGORY_DATASET_DIR.parents[4]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.message_categorization.contracts import (
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomySpec,
    TaxonomyValidationError,
    load_taxonomy_spec,
)
from app.ml.message_categorization.validation import validate_approved_dataset

DEFAULT_QUEUE_PATH = CATEGORY_DATASET_DIR / "review" / "category_annotation_queue.csv"
DEFAULT_TAXONOMY_PATH = CATEGORY_DATASET_DIR / "taxonomy" / "scam_category_taxonomy_v2.json"
DEFAULT_STATE_DIR = CATEGORY_DATASET_DIR / "annotation_system" / "state"
DEFAULT_EXPORT_PATH = CATEGORY_DATASET_DIR / "final" / "category_training_dataset.csv"
DEFAULT_CREDENTIALS_ENV = "SCAMSHIELD_ANNOTATION_CREDS_JSON"

# Exact required annotation statuses
STATUS_PENDING = "PENDING"
STATUS_REVIEWED_ONCE = "REVIEWED_ONCE"
STATUS_DUAL_REVIEWED = "DUAL_REVIEWED"
STATUS_AGREED = "AGREED"
STATUS_DISAGREED = "DISAGREED"
STATUS_ADJUDICATION_REQUIRED = "ADJUDICATION_REQUIRED"
STATUS_UNCERTAIN = "UNCERTAIN"
STATUS_APPROVED = "APPROVED"

VALID_STATUSES: tuple[str, ...] = (
    STATUS_PENDING,
    STATUS_REVIEWED_ONCE,
    STATUS_DUAL_REVIEWED,
    STATUS_AGREED,
    STATUS_DISAGREED,
    STATUS_ADJUDICATION_REQUIRED,
    STATUS_UNCERTAIN,
    STATUS_APPROVED,
)

PILOT_OVERLAP_TARGET = 50
RELEASE_OVERLAP_TARGET = 200
TARGET_KAPPA = 0.85
VALID_SLOTS = frozenset({"REVIEWER_A", "REVIEWER_B", "ADJUDICATOR"})

# Minimal residual-PII defense-in-depth mask if raw-looking tokens appear
_PLACEHOLDER_RE = re.compile(r"<(?:URL_[A-Z]+|EMAIL|UPI_ID|GOV_ID|CARD|OTP|PHONE|ACCT|HANDLE|NAME|NUM)>")
_EXTRA_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
_EXTRA_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s.-]?[6-9]\d{9}|[6-9]\d{9})(?!\d)")


class AnnotationError(RuntimeError):
    """Base error for annotation workflow failures."""


class AuthorizationError(PermissionError):
    """Raised when a reviewer credential or role is invalid."""


class ReviewerIndependenceError(AnnotationError):
    """Raised when a single reviewer attempts both independent review slots."""


class DuplicateSubmissionError(AnnotationError):
    """Raised when the same slot/reviewer submits twice for the same message."""


class ExportRefusedError(AnnotationError):
    """Raised when training export fails readiness or quality gates."""


@dataclass(frozen=True)
class ReviewerSession:
    """Authenticated reviewer session (never serialized with credentials)."""

    slot: str
    reviewer_id: str
    reviewer_id_hash: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hash_id(reviewer_id: str) -> str:
    return hashlib.sha256(reviewer_id.strip().lower().encode("utf-8")).hexdigest()[:16]


def _hash_passcode(passcode: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256",
        passcode.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()


def make_credential_record(slot: str, reviewer_id: str, passcode: str, salt: str) -> dict[str, str]:
    """Helper to generate a hashed credential entry without storing plaintext secrets."""
    norm_slot = slot.strip().upper()
    if norm_slot not in VALID_SLOTS:
        raise ValueError(f"Invalid slot {slot!r} (expected one of {sorted(VALID_SLOTS)}).")
    return {
        "slot": norm_slot,
        "reviewer_id": reviewer_id.strip(),
        "salt": salt,
        "passcode_hash": _hash_passcode(passcode, salt),
    }


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, sort_keys=True)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _append_jsonl(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def _mask_display_pii(text: str) -> str:
    """Defense-in-depth display scrubber ensuring no stray phone/email leaks to reviewers."""
    parts: list[str] = []
    pos = 0
    for m in _PLACEHOLDER_RE.finditer(text):
        seg = text[pos:m.start()]
        seg = _EXTRA_EMAIL_RE.sub("<EMAIL>", seg)
        seg = _EXTRA_PHONE_RE.sub("<PHONE>", seg)
        parts.append(seg)
        parts.append(m.group(0))
        pos = m.end()
    tail = text[pos:]
    tail = _EXTRA_EMAIL_RE.sub("<EMAIL>", tail)
    tail = _EXTRA_PHONE_RE.sub("<PHONE>", tail)
    parts.append(tail)
    return "".join(parts)


def compute_cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Compute unweighted Cohen's kappa on paired independent reviewer labels."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    cats = sorted(set(labels_a) | set(labels_b))
    if len(cats) == 1:
        # Degenerate single-category case: undefined chance-corrected agreement
        return None
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    ca = Counter(labels_a)
    cb = Counter(labels_b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    if pe >= 1.0:
        return None
    return (po - pe) / (1.0 - pe)


class AnnotationStore:
    """File-backed, blind, auditable annotation manager for the 7,147-record queue."""

    def __init__(
        self,
        *,
        queue_path: Path = DEFAULT_QUEUE_PATH,
        taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
        state_dir: Path = DEFAULT_STATE_DIR,
        credentials: list[dict[str, str]] | None = None,
        shuffle_seed: int = 20261231,
    ) -> None:
        self.queue_path = Path(queue_path)
        self.taxonomy_path = Path(taxonomy_path)
        self.state_dir = Path(state_dir)
        self.taxonomy: TaxonomySpec = load_taxonomy_spec(self.taxonomy_path)
        tax_raw = json.loads(self.taxonomy_path.read_text(encoding="utf-8"))
        self.confidence_levels: tuple[str, ...] = tuple(
            tax_raw.get("annotation_confidence_levels", ("high", "medium", "low"))
        )
        self.shuffle_seed = shuffle_seed

        self.records_file = self.state_dir / "annotations.json"
        self.audit_log_file = self.state_dir / "annotation_history.jsonl"
        self._credentials: list[dict[str, str]] = (
            list(credentials) if credentials is not None else self._load_env_credentials()
        )

        # Load read-only queue (excluding any synthetic records defensively)
        self._queue_rows: dict[str, dict[str, str]] = {}
        self._order_a: list[str] = []
        self._load_queue_readonly()
        rng = random.Random(self.shuffle_seed)
        self._order_b: list[str] = list(self._order_a)
        rng.shuffle(self._order_b)

        self._state: dict[str, dict[str, Any]] = self._load_state()

    def _load_env_credentials(self) -> list[dict[str, str]]:
        """Load hashed reviewer credentials from env path (never hardcoded in repo)."""
        raw_path = os.environ.get(DEFAULT_CREDENTIALS_ENV, "").strip()
        if not raw_path:
            return []
        cred_path = Path(raw_path)
        if not cred_path.is_file():
            return []
        data = json.loads(cred_path.read_text(encoding="utf-8"))
        return list(data) if isinstance(data, list) else []

    def _load_queue_readonly(self) -> None:
        if not self.queue_path.is_file():
            raise AnnotationError(f"Annotation queue not found: {self.queue_path}")
        with self.queue_path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                is_synth = (row.get("is_synthetic") or "").strip().lower()
                if is_synth != "false":
                    continue
                rid = (row.get("record_id") or "").strip()
                if not rid or rid in self._queue_rows:
                    continue
                # Store ONLY non-legacy fields in memory for strict reviewer blindness!
                self._queue_rows[rid] = {
                    "record_id": rid,
                    "sanitized_message": _mask_display_pii(row.get("sanitized_message") or ""),
                    "group_key": (row.get("group_key") or "").strip(),
                    "language_tag": (row.get("language_tag") or "").strip(),
                    "source_dataset": (row.get("source_dataset") or "").strip(),
                    "is_synthetic": "false",
                }
                self._order_a.append(rid)

    def _load_state(self) -> dict[str, dict[str, Any]]:
        if not self.records_file.is_file():
            return {}
        data = json.loads(self.records_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}

    def _save_state(self) -> None:
        _atomic_write_json(self.records_file, self._state)

    def _append_audit(
        self,
        *,
        event_type: str,
        record_id: str,
        slot: str,
        reviewer_id_hash: str,
        status_after: str,
        note: str = "",
    ) -> None:
        # ZERO raw message text or plaintext reviewer IDs logged!
        _append_jsonl(
            self.audit_log_file,
            {
                "timestamp_utc": _utc_now(),
                "event_type": event_type,
                "record_id": record_id,
                "slot": slot,
                "reviewer_id_hash": reviewer_id_hash,
                "status_after": status_after,
                "note": note,
            },
        )

    def authenticate_reviewer(self, slot: str, reviewer_id: str, passcode: str) -> ReviewerSession:
        norm_slot = (slot or "").strip().upper()
        rid = (reviewer_id or "").strip()
        if norm_slot not in VALID_SLOTS or not rid or not passcode:
            raise AuthorizationError("Valid slot, reviewer_id, and passcode are required.")
        if not self._credentials:
            raise AuthorizationError(
                f"No authorized reviewer credentials configured ({DEFAULT_CREDENTIALS_ENV})."
            )
        for cred in self._credentials:
            if cred.get("slot") != norm_slot or cred.get("reviewer_id") != rid:
                continue
            expected_hash = cred.get("passcode_hash", "")
            salt = cred.get("salt", "")
            candidate_hash = _hash_passcode(passcode, salt)
            if expected_hash and hmac.compare_digest(candidate_hash, expected_hash):
                return ReviewerSession(
                    slot=norm_slot,
                    reviewer_id=rid,
                    reviewer_id_hash=_hash_id(rid),
                )
        raise AuthorizationError("Invalid reviewer credentials or unauthorized role.")

    def _derive_status(self, entry: dict[str, Any]) -> str:
        if entry.get("flagged_for_adjudication"):
            return STATUS_ADJUDICATION_REQUIRED
        adj = entry.get("adjudication")
        if adj:
            adj_cat = adj["primary_category"]
            if adj_cat == "UNCERTAIN":
                return STATUS_UNCERTAIN
            return STATUS_APPROVED
        ra = entry.get("reviews", {}).get("REVIEWER_A")
        rb = entry.get("reviews", {}).get("REVIEWER_B")
        if ra and rb:
            # Skip counts as incomplete review; treat only non-skipped as dual-reviewed
            if ra["action"] == "skip" or rb["action"] == "skip":
                return STATUS_REVIEWED_ONCE if (ra["action"] != "skip" or rb["action"] != "skip") else STATUS_PENDING
            if ra["primary_category"] == rb["primary_category"]:
                if ra["primary_category"] == "UNCERTAIN":
                    return STATUS_UNCERTAIN
                return STATUS_APPROVED
            return STATUS_DISAGREED
        if (ra and ra["action"] != "skip") or (rb and rb["action"] != "skip"):
            return STATUS_REVIEWED_ONCE
        return STATUS_PENDING

    def get_record_status(self, record_id: str) -> str:
        entry = self._state.get(record_id)
        if not entry:
            return STATUS_PENDING
        return entry.get("status", STATUS_PENDING)

    def _public_blind_view(self, record_id: str) -> dict[str, Any]:
        """Strictly blind view: ZERO legacy labels, ZERO partner labels, ZERO guesses."""
        row = self._queue_rows[record_id]
        return {
            "record_id": row["record_id"],
            "sanitized_message": row["sanitized_message"],
            "group_key": row["group_key"],
            "language_tag": row["language_tag"],
            "source_dataset": row["source_dataset"],
        }

    def get_next_record(self, session: ReviewerSession) -> dict[str, Any] | None:
        if session.slot == "ADJUDICATOR":
            for rid in self._order_a:
                status = self.get_record_status(rid)
                if status in (STATUS_DISAGREED, STATUS_ADJUDICATION_REQUIRED):
                    entry = self._state.get(rid, {})
                    revs = entry.get("reviews", {})
                    # Show anonymized slot decisions only — NEVER reviewer identities!
                    slot_a = revs.get("REVIEWER_A")
                    slot_b = revs.get("REVIEWER_B")
                    view = self._public_blind_view(rid)
                    view["status"] = status
                    view["slot_a_decision"] = (
                        {
                            "primary_category": slot_a.get("primary_category"),
                            "secondary_category": slot_a.get("secondary_category"),
                            "confidence": slot_a.get("confidence"),
                            "evidence_reason": slot_a.get("evidence_reason"),
                        }
                        if slot_a
                        else None
                    )
                    view["slot_b_decision"] = (
                        {
                            "primary_category": slot_b.get("primary_category"),
                            "secondary_category": slot_b.get("secondary_category"),
                            "confidence": slot_b.get("confidence"),
                            "evidence_reason": slot_b.get("evidence_reason"),
                        }
                        if slot_b
                        else None
                    )
                    return view
            return None

        order = self._order_a if session.slot == "REVIEWER_A" else self._order_b
        for rid in order:
            entry = self._state.get(rid, {})
            if session.slot in entry.get("reviews", {}):
                continue
            # Also block returning a record where the same reviewer_id already reviewed the other slot
            other_slot = "REVIEWER_B" if session.slot == "REVIEWER_A" else "REVIEWER_A"
            other_rev = entry.get("reviews", {}).get(other_slot)
            if other_rev and other_rev.get("reviewer_id_hash") == session.reviewer_id_hash:
                continue
            return self._public_blind_view(rid)
        return None

    def _validate_category_payload(
        self,
        primary_category: str,
        secondary_category: str,
        confidence: str,
        evidence_reason: str,
    ) -> tuple[str, str, str, str]:
        pcat = (primary_category or "").strip()
        allowed_all = set(self.taxonomy.training_classes) | set(self.taxonomy.review_only_states)
        if pcat not in allowed_all:
            raise TaxonomyValidationError(
                f"Invalid category {pcat!r}; expected one of {sorted(allowed_all)}."
            )
        sec_clean = ""
        if secondary_category and secondary_category.strip():
            sec_parts = [s.strip() for s in secondary_category.split(",") if s.strip()]
            for sp in sec_parts:
                if sp not in self.taxonomy.training_class_set:
                    raise TaxonomyValidationError(f"Invalid secondary category {sp!r}.")
            sec_clean = ",".join(sec_parts)
        conf = (confidence or "").strip().lower()
        if conf not in self.confidence_levels:
            raise TaxonomyValidationError(
                f"Invalid confidence {confidence!r}; expected one of {list(self.confidence_levels)}."
            )
        reason = (evidence_reason or "").strip()
        if not reason:
            raise AnnotationError("evidence_reason is required for non-skipped annotations.")
        return pcat, sec_clean, conf, reason

    def submit_review(
        self,
        session: ReviewerSession,
        record_id: str,
        *,
        action: str = "submit",  # "submit" | "skip" | "flag_adjudication"
        primary_category: str = "",
        secondary_category: str = "",
        confidence: str = "",
        evidence_reason: str = "",
    ) -> str:
        if session.slot not in ("REVIEWER_A", "REVIEWER_B"):
            raise AuthorizationError("Only REVIEWER_A or REVIEWER_B may call submit_review().")
        if record_id not in self._queue_rows:
            raise AnnotationError(f"Unknown or excluded record_id: {record_id}")

        entry = self._state.setdefault(
            record_id,
            {"record_id": record_id, "reviews": {}, "flagged_for_adjudication": False, "status": STATUS_PENDING},
        )
        reviews = entry["reviews"]

        # Prevent duplicate submission from same slot
        if session.slot in reviews:
            raise DuplicateSubmissionError(
                f"Duplicate submission blocked for {record_id} in slot {session.slot}."
            )

        # Prevent same human reviewer completing BOTH independent review slots
        other_slot = "REVIEWER_B" if session.slot == "REVIEWER_A" else "REVIEWER_A"
        other = reviews.get(other_slot)
        if other and other.get("reviewer_id_hash") == session.reviewer_id_hash:
            raise ReviewerIndependenceError(
                f"Reviewer independence violated: same reviewer cannot review both slots for {record_id}."
            )

        if action == "skip":
            reviews[session.slot] = {
                "action": "skip",
                "reviewer_id_hash": session.reviewer_id_hash,
                "timestamp_utc": _utc_now(),
                "evidence_reason": (evidence_reason or "").strip(),
            }
            entry["status"] = self._derive_status(entry)
            self._save_state()
            self._append_audit(
                event_type="REVIEW_SKIPPED",
                record_id=record_id,
                slot=session.slot,
                reviewer_id_hash=session.reviewer_id_hash,
                status_after=entry["status"],
            )
            return entry["status"]

        if action == "flag_adjudication":
            reason = (evidence_reason or "").strip()
            if not reason:
                raise AnnotationError("evidence_reason is required when flagging for adjudication.")
            reviews[session.slot] = {
                "action": "flag_adjudication",
                "reviewer_id_hash": session.reviewer_id_hash,
                "timestamp_utc": _utc_now(),
                "evidence_reason": reason,
            }
            entry["flagged_for_adjudication"] = True
            entry["status"] = STATUS_ADJUDICATION_REQUIRED
            self._save_state()
            self._append_audit(
                event_type="FLAGGED_ADJUDICATION",
                record_id=record_id,
                slot=session.slot,
                reviewer_id_hash=session.reviewer_id_hash,
                status_after=entry["status"],
            )
            return entry["status"]

        if action != "submit":
            raise AnnotationError(f"Unsupported action: {action!r}")

        pcat, sec_clean, conf, reason = self._validate_category_payload(
            primary_category, secondary_category, confidence, evidence_reason
        )
        reviews[session.slot] = {
            "action": "submit",
            "primary_category": pcat,
            "secondary_category": sec_clean,
            "confidence": conf,
            "evidence_reason": reason,
            "reviewer_id_hash": session.reviewer_id_hash,
            "timestamp_utc": _utc_now(),
        }
        entry["status"] = self._derive_status(entry)
        self._save_state()
        self._append_audit(
            event_type="REVIEW_SUBMITTED",
            record_id=record_id,
            slot=session.slot,
            reviewer_id_hash=session.reviewer_id_hash,
            status_after=entry["status"],
            note=f"category={pcat}",
        )
        return entry["status"]

    def submit_adjudication(
        self,
        session: ReviewerSession,
        record_id: str,
        *,
        primary_category: str,
        secondary_category: str = "",
        confidence: str = "high",
        evidence_reason: str,
    ) -> str:
        if session.slot != "ADJUDICATOR":
            raise AuthorizationError("Only ADJUDICATOR may submit adjudication decisions.")
        entry = self._state.get(record_id)
        if not entry:
            raise AnnotationError(f"No pending review entry for {record_id}.")
        revs = entry.get("reviews", {})
        if any(r.get("reviewer_id_hash") == session.reviewer_id_hash for r in revs.values()):
            raise ReviewerIndependenceError("Adjudicator must be distinct from Reviewers A and B.")
        pcat, sec_clean, conf, reason = self._validate_category_payload(
            primary_category, secondary_category, confidence, evidence_reason
        )
        entry["adjudication"] = {
            "primary_category": pcat,
            "secondary_category": sec_clean,
            "confidence": conf,
            "evidence_reason": reason,
            "reviewer_id_hash": session.reviewer_id_hash,
            "timestamp_utc": _utc_now(),
        }
        entry["flagged_for_adjudication"] = False
        entry["status"] = self._derive_status(entry)
        self._save_state()
        self._append_audit(
            event_type="ADJUDICATED",
            record_id=record_id,
            slot="ADJUDICATOR",
            reviewer_id_hash=session.reviewer_id_hash,
            status_after=entry["status"],
            note=f"category={pcat}",
        )
        return entry["status"]

    def compute_quality_metrics(self) -> dict[str, Any]:
        status_counts: Counter[str] = Counter()
        per_cat_approved: Counter[str] = Counter()
        per_slot_workload: Counter[str] = Counter()
        paired_a: list[str] = []
        paired_b: list[str] = []
        agreed_count = 0
        disagreed_count = 0

        for rid in self._order_a:
            entry = self._state.get(rid)
            if not entry:
                status_counts[STATUS_PENDING] += 1
                continue
            st = entry.get("status", STATUS_PENDING)
            status_counts[st] += 1
            revs = entry.get("reviews", {})
            for sl, rv in revs.items():
                if rv.get("action") == "submit":
                    per_slot_workload[sl] += 1
            if entry.get("adjudication"):
                per_slot_workload["ADJUDICATOR"] += 1

            ra = revs.get("REVIEWER_A")
            rb = revs.get("REVIEWER_B")
            if ra and rb and ra.get("action") == "submit" and rb.get("action") == "submit":
                if ra["reviewer_id_hash"] != rb["reviewer_id_hash"]:
                    paired_a.append(ra["primary_category"])
                    paired_b.append(rb["primary_category"])
                    if ra["primary_category"] == rb["primary_category"]:
                        agreed_count += 1
                    else:
                        disagreed_count += 1

            if st == STATUS_APPROVED:
                adj = entry.get("adjudication")
                chosen = adj["primary_category"] if adj else ra["primary_category"]
                per_cat_approved[chosen] += 1

        overlap_n = len(paired_a)
        kappa_val: float | None = None
        kappa_status = "INSUFFICIENT_OVERLAP"
        if overlap_n >= PILOT_OVERLAP_TARGET:
            kappa_val = compute_cohens_kappa(paired_a, paired_b)
            kappa_status = "COMPUTED" if kappa_val is not None else "UNDEFINED_DEGENERATE"

        return {
            "taxonomy_version": self.taxonomy.schema_version,
            "total_queue_records": len(self._order_a),
            "status_counts": {st: int(status_counts.get(st, 0)) for st in VALID_STATUSES},
            "per_category_approved_counts": {
                c: int(per_cat_approved.get(c, 0)) for c in self.taxonomy.training_classes
            },
            "reviewer_slot_workload": {
                "REVIEWER_A": int(per_slot_workload.get("REVIEWER_A", 0)),
                "REVIEWER_B": int(per_slot_workload.get("REVIEWER_B", 0)),
                "ADJUDICATOR": int(per_slot_workload.get("ADJUDICATOR", 0)),
            },
            "dual_reviewed_overlap_count": overlap_n,
            "agreement_count": agreed_count,
            "disagreement_count": disagreed_count,
            "pilot_target_met": overlap_n >= PILOT_OVERLAP_TARGET,
            "release_target_met": overlap_n >= RELEASE_OVERLAP_TARGET,
            "cohens_kappa": round(kappa_val, 6) if kappa_val is not None else None,
            "cohens_kappa_status": kappa_status,
            "target_kappa": TARGET_KAPPA,
            "meets_target_kappa": (kappa_val is not None and kappa_val >= TARGET_KAPPA),
        }

    def export_training_dataset(
        self,
        output_path: Path = DEFAULT_EXPORT_PATH,
        *,
        min_examples_per_class: int = 150,
        min_groups_per_class: int = 120,
        min_release_overlap: int = RELEASE_OVERLAP_TARGET,
        min_kappa: float = TARGET_KAPPA,
        require_all_training_classes: bool = True,
        sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
    ) -> dict[str, Any]:
        """Export APPROVED dual-reviewed/adjudicated records ONLY if all gates pass."""
        metrics = self.compute_quality_metrics()
        reasons: list[str] = []

        if metrics["dual_reviewed_overlap_count"] < min_release_overlap:
            reasons.append(
                f"Insufficient dual-reviewed overlap ({metrics['dual_reviewed_overlap_count']} < {min_release_overlap})."
            )
        if metrics["cohens_kappa"] is None or metrics["cohens_kappa"] < min_kappa:
            reasons.append(
                f"Cohen's kappa gate not satisfied (actual={metrics['cohens_kappa']}, required >= {min_kappa})."
            )

        approved_rows: list[dict[str, str]] = []
        for rid in self._order_a:
            entry = self._state.get(rid)
            if not entry or entry.get("status") != STATUS_APPROVED:
                continue
            row = self._queue_rows[rid]
            adj = entry.get("adjudication")
            revs = entry.get("reviews", {})
            if adj:
                chosen = adj["primary_category"]
                sec = adj["secondary_category"]
                conf = adj["confidence"]
                rev_id = adj["reviewer_id_hash"]
                reason = adj["evidence_reason"]
            else:
                ra = revs["REVIEWER_A"]
                chosen = ra["primary_category"]
                sec = ra["secondary_category"]
                conf = ra["confidence"]
                rev_id = f"{ra['reviewer_id_hash']}+{revs['REVIEWER_B']['reviewer_id_hash']}"
                reason = ra["evidence_reason"]
            if chosen == "UNCERTAIN":
                continue
            approved_rows.append({
                "record_id": rid,
                "sanitized_message": row["sanitized_message"],
                "primary_category": chosen,
                "secondary_category": sec,
                "confidence": conf,
                "group_key": row["group_key"],
                "source_dataset": row["source_dataset"],
                "is_synthetic": "false",
                "review_status": "reviewed",
                "reviewer_id": rev_id,
                "evidence_reason": reason,
            })

        if not approved_rows:
            reasons.append("Zero APPROVED valid records available for export.")

        if reasons:
            raise ExportRefusedError(" | ".join(reasons))

        # Write to temporary CSV first and run Task 12.4 validate_approved_dataset BEFORE publishing!
        with tempfile.TemporaryDirectory() as td:
            tmp_csv = Path(td) / "candidate_export.csv"
            fieldnames = list(approved_rows[0].keys())
            with tmp_csv.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fieldnames)
                w.writeheader()
                w.writerows(approved_rows)
            try:
                _, val_report = validate_approved_dataset(
                    tmp_csv,
                    self.taxonomy,
                    min_examples_per_class=min_examples_per_class,
                    min_groups_per_class=min_groups_per_class,
                    require_all_training_classes=require_all_training_classes,
                    reject_duplicates=True,
                    sealed_benchmarks=sealed_benchmarks,
                )
            except (DatasetNotReadyError, LeakageDetectedError) as exc:
                raise ExportRefusedError(f"Task 12.4 validation gate refused export: {exc}") from None

            out = Path(output_path)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(tmp_csv.read_bytes())

        return {
            "status": "EXPORTED",
            "output_path": str(output_path),
            "exported_rows": len(approved_rows),
            "validation_report": val_report.to_dict(),
            "quality_metrics": metrics,
        }
