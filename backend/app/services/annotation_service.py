"""Two-reviewer web annotation service (Milestone 13 Task 13.1).

Strict backend guarantees:
  - Uses existing authenticated user IDs + dedicated `annotation_reviewers` RBAC table.
  - Strict reviewer separation enforced in MongoDB queries & projections (never CSS-only).
  - Never stores or returns legacy binary spam/ham labels or pre-existing guesses.
  - Never exposes partner decisions, confidence, evidence, notes, or identities to reviewers.
  - Blocks duplicate submissions (same role or same user_id) and self-adjudication.
  - Preserves exact original `record_id`, `group_key`, and taxonomy v2 version.
  - Appends privacy-safe audit trail entries (hashed actor IDs, zero raw message text).
  - Never modifies the original CSV queue, taxonomy files, ML models, or `.env`.
  - Fail-closed training export reusing Task 12.4 `validate_approved_dataset()`.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import random
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.database.mongodb import (
    ANNOTATION_AUDIT_COLLECTION,
    ANNOTATION_REVIEWERS_COLLECTION,
    ANNOTATION_SUBMISSIONS_COLLECTION,
    ANNOTATION_TASKS_COLLECTION,
)
from app.ml.message_categorization.contracts import (
    BACKEND_DIR,
    DEFAULT_TAXONOMY_PATH,
    DatasetNotReadyError,
    LeakageDetectedError,
    TaxonomySpec,
    load_taxonomy_spec,
)
from app.ml.message_categorization.validation import validate_approved_dataset
from app.schemas.annotation import (
    AdjudicationSubmitRequest,
    AnonymousSlotDecision,
    AnnotationOverviewResponse,
    AnnotationQualityResponse,
    AnnotationSubmitRequest,
    AnnotationTaskDetailResponse,
    AnnotationTaskListItem,
    AnnotationTaskListResponse,
    OwnSubmissionView,
)

logger = logging.getLogger("scamshield_ai.annotations")

DEFAULT_QUEUE_CSV = (
    BACKEND_DIR
    / "datasets"
    / "processed"
    / "message_v3"
    / "category_dataset"
    / "review"
    / "category_annotation_queue.csv"
)
DEFAULT_EXPORT_CSV = (
    BACKEND_DIR
    / "datasets"
    / "processed"
    / "message_v3"
    / "category_dataset"
    / "final"
    / "category_training_dataset.csv"
)

PILOT_BATCH_ID = "pilot_50"
MAIN_BATCH_ID = "main_queue"
VALID_BATCH_IDS = frozenset({PILOT_BATCH_ID, MAIN_BATCH_ID})
PILOT_BATCH_SIZE = 50
PILOT_SELECTION_SEED = 20270102
PILOT_OVERLAP_TARGET = 50
RELEASE_OVERLAP_TARGET = 200
TARGET_KAPPA = 0.85
_RECORD_ID_QUERY_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

STATUS_PENDING = "PENDING"
STATUS_REVIEWED_ONCE = "REVIEWED_ONCE"
STATUS_DUAL_REVIEWED = "DUAL_REVIEWED"
STATUS_AGREED = "AGREED"
STATUS_DISAGREED = "DISAGREED"
STATUS_ADJUDICATION_REQUIRED = "ADJUDICATION_REQUIRED"
STATUS_UNCERTAIN = "UNCERTAIN"
STATUS_APPROVED = "APPROVED"

VALID_ROLES = frozenset({"reviewer_a", "reviewer_b", "adjudicator"})

# Defense-in-depth scrubbing of raw emails / Indian phone numbers before serving to UI
_PLACEHOLDER_RE = re.compile(r"<(?:URL_[A-Z]+|EMAIL|UPI_ID|GOV_ID|CARD|OTP|PHONE|ACCT|HANDLE|NAME|NUM)>")
_EXTRA_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
_EXTRA_PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s.-]?[6-9]\d{9}|[6-9]\d{9})(?!\d)")


class AnnotationAccessError(PermissionError):
    """Raised on unauthorized role or self-adjudication attempts."""


class AnnotationConflictError(RuntimeError):
    """Raised on duplicate submission or unmet export/transition gate."""


class AnnotationNotFoundError(LookupError):
    """Raised when an annotation task record_id does not exist."""


class AnnotationValidationError(ValueError):
    """Raised on invalid taxonomy category or payload violations."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_actor(user_id: str) -> str:
    return hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:16]


def sanitize_display_text(text: str) -> str:
    """Strip any stray email/phone tokens while preserving standard placeholders."""
    parts: list[str] = []
    pos = 0
    raw = str(text or "")
    for m in _PLACEHOLDER_RE.finditer(raw):
        seg = raw[pos:m.start()]
        seg = _EXTRA_EMAIL_RE.sub("<EMAIL>", seg)
        seg = _EXTRA_PHONE_RE.sub("<PHONE>", seg)
        parts.append(seg)
        parts.append(m.group(0))
        pos = m.end()
    tail = raw[pos:]
    tail = _EXTRA_EMAIL_RE.sub("<EMAIL>", tail)
    tail = _EXTRA_PHONE_RE.sub("<PHONE>", tail)
    parts.append(tail)
    return "".join(parts)


def compute_cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    """Compute unweighted Cohen's kappa strictly on genuine paired independent labels."""
    if not labels_a or len(labels_a) != len(labels_b):
        return None
    n = len(labels_a)
    cats = sorted(set(labels_a) | set(labels_b))
    if len(cats) < 2:
        return None
    po = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    ca = Counter(labels_a)
    cb = Counter(labels_b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    if pe >= 1.0:
        return None
    return (po - pe) / (1.0 - pe)


def get_taxonomy_metadata(taxonomy_path: Path | None = None) -> dict[str, Any]:
    path = Path(taxonomy_path) if taxonomy_path is not None else DEFAULT_TAXONOMY_PATH
    return json.loads(path.read_text(encoding="utf-8"))


async def get_reviewer_role(database: AsyncDatabase[dict[str, Any]], user_id: str) -> str:
    doc = await database[ANNOTATION_REVIEWERS_COLLECTION].find_one(
        {"user_id": user_id, "active": True},
        {"role": 1},
    )
    role = doc.get("role") if doc else None
    if role not in VALID_ROLES:
        raise AnnotationAccessError("Authenticated user is not assigned an active annotation role.")
    return str(role)


async def _append_audit(
    database: AsyncDatabase[dict[str, Any]],
    *,
    record_id: str,
    event_type: str,
    actor_role: str,
    actor_user_id: str,
    status_before: str,
    status_after: str,
    note: str = "",
) -> None:
    # NEVER logs raw message text or plaintext user emails/IDs
    await database[ANNOTATION_AUDIT_COLLECTION].insert_one({
        "record_id": record_id,
        "event_type": event_type,
        "actor_role": actor_role,
        "actor_user_hash": _hash_actor(actor_user_id),
        "status_before": status_before,
        "status_after": status_after,
        "timestamp_utc": _utc_now(),
        "note": note,
    })


def select_pilot_record_ids(
    rows: list[dict[str, Any]],
    *,
    pilot_size: int = PILOT_BATCH_SIZE,
    seed: int = PILOT_SELECTION_SEED,
) -> set[str]:
    """Select exact `pilot_size` unique non-synthetic records without reading any labels.

    Prefers distinct `group_key` clusters for template diversity.
    Deterministic for a given input set and seed.
    """
    candidates = sorted(
        (r for r in rows if r.get("record_id")),
        key=lambda r: str(r["record_id"]),
    )
    rng = random.Random(seed)
    rng.shuffle(candidates)

    selected: list[str] = []
    seen_groups: set[str] = set()
    overflow: list[str] = []
    for r in candidates:
        rid = str(r["record_id"])
        gk = str(r.get("group_key") or "")
        if gk and gk not in seen_groups:
            seen_groups.add(gk)
            selected.append(rid)
            if len(selected) >= pilot_size:
                return set(selected)
        else:
            overflow.append(rid)

    for rid in overflow:
        if len(selected) >= pilot_size:
            break
        selected.append(rid)
    return set(selected)


async def import_queue_readonly(
    database: AsyncDatabase[dict[str, Any]],
    queue_csv: Path = DEFAULT_QUEUE_CSV,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    *,
    shuffle_seed: int = 20261231,
    pilot_size: int = PILOT_BATCH_SIZE,
    pilot_seed: int = PILOT_SELECTION_SEED,
) -> dict[str, int]:
    """Read-only idempotent import of sanitized queue into `annotation_tasks`.

    Drops ALL legacy binary labels and Phase 5C fields before insertion.
    Skips synthetic records. Assigns a shared `pilot_50` batch identically to
    both reviewers while shuffling each reviewer's ordering independently.
    """
    taxonomy = load_taxonomy_spec(taxonomy_path)
    rows: list[dict[str, Any]] = []
    with Path(queue_csv).open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if (row.get("is_synthetic") or "").strip().lower() != "false":
                continue
            rid = (row.get("record_id") or "").strip()
            if not rid:
                continue
            rows.append({
                "record_id": rid,
                "sanitized_message": sanitize_display_text(row.get("sanitized_message") or ""),
                "group_key": (row.get("group_key") or "").strip(),
                "language_tag": (row.get("language_tag") or "").strip(),
                "source_dataset": (row.get("source_dataset") or "").strip(),
                "taxonomy_version": taxonomy.schema_version,
                "is_synthetic": False,
            })

    pilot_ids = select_pilot_record_ids(rows, pilot_size=pilot_size, seed=pilot_seed)
    pilot_rows = [r for r in rows if r["record_id"] in pilot_ids]
    main_rows = [r for r in rows if r["record_id"] not in pilot_ids]

    # Reviewer A sees pilot_50 first in deterministic source order, then main_queue
    # Reviewer B sees the EXACT same pilot_50 first in an independently shuffled order
    pilot_b_order = list(range(len(pilot_rows)))
    random.Random(shuffle_seed).shuffle(pilot_b_order)
    main_b_order = list(range(len(main_rows)))
    random.Random(shuffle_seed + 1).shuffle(main_b_order)

    ordered_entries: list[tuple[dict[str, Any], str, int, int]] = []
    for i, r in enumerate(pilot_rows):
        ordered_entries.append((r, PILOT_BATCH_ID, i, pilot_b_order[i]))
    offset = len(pilot_rows)
    for j, r in enumerate(main_rows):
        ordered_entries.append((r, MAIN_BATCH_ID, offset + j, offset + main_b_order[j]))

    inserted = 0
    skipped = 0
    now = _utc_now()
    for r, batch_id, src_ord, shuf_ord in ordered_entries:
        existing = await database[ANNOTATION_TASKS_COLLECTION].find_one(
            {"record_id": r["record_id"]}, {"_id": 1}
        )
        if existing:
            skipped += 1
            continue
        doc = {
            **r,
            "batch_id": batch_id,
            "source_order": src_ord,
            "shuffled_order": shuf_ord,
            "status": STATUS_PENDING,
            "status_history": [{"status": STATUS_PENDING, "at": now, "reason": "imported_readonly"}],
            "adjudication": None,
            "created_at": now,
            "updated_at": now,
        }
        await database[ANNOTATION_TASKS_COLLECTION].insert_one(doc)
        inserted += 1

    return {
        "inserted": inserted,
        "skipped_existing": skipped,
        "pilot_batch_size": len(pilot_ids),
        "total_source_non_synthetic": len(rows),
    }


async def _get_all_docs(collection: Any, projection: dict[str, int] | None = None) -> list[dict[str, Any]]:
    cursor = collection.find({}, projection)
    return await cursor.to_list(length=50000)


async def get_overview_metrics(
    database: AsyncDatabase[dict[str, Any]],
    *,
    viewer_role: str = "adjudicator",
) -> AnnotationOverviewResponse:
    tasks = await _get_all_docs(database[ANNOTATION_TASKS_COLLECTION], {"record_id": 1, "status": 1})
    subs = await _get_all_docs(
        database[ANNOTATION_SUBMISSIONS_COLLECTION],
        {"record_id": 1, "reviewer_role": 1, "action": 1},
    )
    status_c = Counter(t.get("status", STATUS_PENDING) for t in tasks)
    a_done = sum(1 for s in subs if s.get("reviewer_role") == "reviewer_a" and s.get("action") == "submit")
    b_done = sum(1 for s in subs if s.get("reviewer_role") == "reviewer_b" and s.get("action") == "submit")

    by_rec: dict[str, set[str]] = {}
    for s in subs:
        if s.get("action") == "submit":
            by_rec.setdefault(s["record_id"], set()).add(s["reviewer_role"])
    dual_cnt = sum(1 for roles in by_rec.values() if {"reviewer_a", "reviewer_b"}.issubset(roles))

    is_adjudicator = viewer_role == "adjudicator"
    return AnnotationOverviewResponse(
        total_records=len(tasks),
        pending_records=int(status_c.get(STATUS_PENDING, 0)),
        reviewer_a_completed=a_done,
        reviewer_b_completed=b_done,
        dual_reviewed_count=dual_cnt,
        agreed_count=int(status_c.get(STATUS_AGREED, 0)) if is_adjudicator else None,
        disagreed_count=int(status_c.get(STATUS_DISAGREED, 0)) if is_adjudicator else None,
        adjudication_required_count=(
            int(status_c.get(STATUS_ADJUDICATION_REQUIRED, 0)) if is_adjudicator else None
        ),
        uncertain_count=int(status_c.get(STATUS_UNCERTAIN, 0)) if is_adjudicator else None,
        approved_count=int(status_c.get(STATUS_APPROVED, 0)),
        agreement_metrics_hidden=not is_adjudicator,
    )


async def list_my_tasks(
    database: AsyncDatabase[dict[str, Any]],
    *,
    role: str,
    user_id: str,
    page: int = 1,
    page_size: int = 20,
    personal_filter: str | None = None,
    batch_id: str | None = None,
    record_id_query: str | None = None,
) -> AnnotationTaskListResponse:
    """Strictly blind paginated list of tasks visible to the authenticated reviewer."""
    page = max(1, page)
    page_size = max(1, min(100, page_size))

    clean_batch: str | None = None
    if batch_id is not None and batch_id.strip():
        clean_batch = batch_id.strip()
        if clean_batch not in VALID_BATCH_IDS:
            raise AnnotationValidationError(
                f"Invalid batch_id {clean_batch!r}. Allowed: {sorted(VALID_BATCH_IDS)}."
            )

    clean_rid_q: str | None = None
    if record_id_query is not None and record_id_query.strip():
        clean_rid_q = record_id_query.strip()
        if not _RECORD_ID_QUERY_RE.match(clean_rid_q):
            raise AnnotationValidationError(
                "Invalid record_id search query. Use alphanumeric, hyphen, or underscore characters only."
            )
    rid_lower = clean_rid_q.lower() if clean_rid_q else None

    if role == "adjudicator":
        query: dict[str, Any] = {"status": {"$in": [STATUS_DISAGREED, STATUS_ADJUDICATION_REQUIRED]}}
        if clean_batch:
            query["batch_id"] = clean_batch
        order_field = "source_order"
        tasks = await database[ANNOTATION_TASKS_COLLECTION].find(
            query,
            {
                "record_id": 1,
                "sanitized_message": 1,
                "group_key": 1,
                "language_tag": 1,
                "taxonomy_version": 1,
                "batch_id": 1,
                "status": 1,
                order_field: 1,
            },
        ).to_list(length=50000)
        tasks.sort(key=lambda t: t.get(order_field, 0))
        items_all = [
            AnnotationTaskListItem(
                record_id=t["record_id"],
                sanitized_message=sanitize_display_text(t["sanitized_message"]),
                group_key=t["group_key"],
                language_tag=t["language_tag"],
                taxonomy_version=t["taxonomy_version"],
                batch_id=t.get("batch_id"),
                personal_status=t["status"],
            )
            for t in tasks
            if (rid_lower is None or rid_lower in str(t["record_id"]).lower())
        ]
    else:
        query = {"is_synthetic": False}
        if clean_batch:
            query["batch_id"] = clean_batch
        order_field = "source_order" if role == "reviewer_a" else "shuffled_order"
        tasks = await database[ANNOTATION_TASKS_COLLECTION].find(
            query,
            {
                "record_id": 1,
                "sanitized_message": 1,
                "group_key": 1,
                "language_tag": 1,
                "taxonomy_version": 1,
                "batch_id": 1,
                order_field: 1,
            },
        ).to_list(length=50000)
        tasks.sort(key=lambda t: t.get(order_field, 0))

        # Fetch ONLY this reviewer's own submissions (never partner's!)
        my_subs = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find(
            {"reviewer_role": role, "reviewer_user_id": user_id},
            {"record_id": 1, "action": 1},
        ).to_list(length=50000)
        my_map = {s["record_id"]: s["action"] for s in my_subs}

        items_all = []
        for t in tasks:
            if rid_lower is not None and rid_lower not in str(t["record_id"]).lower():
                continue
            act = my_map.get(t["record_id"])
            pstat = "SUBMITTED" if act == "submit" else ("SKIPPED" if act == "skip" else "PENDING")
            if personal_filter and pstat != personal_filter.upper():
                continue
            items_all.append(
                AnnotationTaskListItem(
                    record_id=t["record_id"],
                    sanitized_message=sanitize_display_text(t["sanitized_message"]),
                    group_key=t["group_key"],
                    language_tag=t["language_tag"],
                    taxonomy_version=t["taxonomy_version"],
                    batch_id=t.get("batch_id"),
                    personal_status=pstat,  # type: ignore[arg-type]
                )
            )

    total = len(items_all)
    start = (page - 1) * page_size
    return AnnotationTaskListResponse(
        items=items_all[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
    )


async def get_task_detail(
    database: AsyncDatabase[dict[str, Any]],
    *,
    role: str,
    user_id: str,
    record_id: str,
) -> AnnotationTaskDetailResponse:
    task = await database[ANNOTATION_TASKS_COLLECTION].find_one(
        {"record_id": record_id, "is_synthetic": False},
        {
            "record_id": 1,
            "sanitized_message": 1,
            "group_key": 1,
            "language_tag": 1,
            "taxonomy_version": 1,
            "batch_id": 1,
            "status": 1,
        },
    )
    if not task:
        raise AnnotationNotFoundError(f"Annotation task '{record_id}' not found.")

    if role == "adjudicator":
        if task.get("status") not in (STATUS_DISAGREED, STATUS_ADJUDICATION_REQUIRED):
            return AnnotationTaskDetailResponse(
                record_id=task["record_id"],
                sanitized_message=sanitize_display_text(task["sanitized_message"]),
                group_key=task["group_key"],
                language_tag=task["language_tag"],
                taxonomy_version=task["taxonomy_version"],
                batch_id=task.get("batch_id"),
                personal_status=task["status"],
                my_submission=None,
                adjudication_context=None,
            )
        # Fetch anonymized slot decisions ONLY — NEVER reviewer user_ids or emails!
        pair = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find(
            {"record_id": record_id},
            {
                "reviewer_role": 1,
                "primary_category": 1,
                "confidence": 1,
                "evidence_reason": 1,
                "notes": 1,
                "is_uncertain": 1,
            },
        ).to_list(length=10)
        by_role = {s["reviewer_role"]: s for s in pair}
        def _anon(doc: dict[str, Any] | None) -> AnonymousSlotDecision | None:
            if not doc:
                return None
            return AnonymousSlotDecision(
                primary_category=doc.get("primary_category"),
                confidence=doc.get("confidence"),
                evidence_reason=doc.get("evidence_reason", ""),
                notes=doc.get("notes"),
                is_uncertain=bool(doc.get("is_uncertain")),
            )
        return AnnotationTaskDetailResponse(
            record_id=task["record_id"],
            sanitized_message=sanitize_display_text(task["sanitized_message"]),
            group_key=task["group_key"],
            language_tag=task["language_tag"],
            taxonomy_version=task["taxonomy_version"],
            batch_id=task.get("batch_id"),
            personal_status=task["status"],
            my_submission=None,
            adjudication_context={
                "status": task["status"],
                "slot_a": _anon(by_role.get("reviewer_a")),
                "slot_b": _anon(by_role.get("reviewer_b")),
            },
        )

    # STRICT REVIEWER BLINDNESS: Query ONLY authenticated user's own submission!
    mine = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find_one(
        {"record_id": record_id, "reviewer_role": role, "reviewer_user_id": user_id},
        {
            "action": 1,
            "primary_category": 1,
            "confidence": 1,
            "evidence_reason": 1,
            "notes": 1,
            "is_uncertain": 1,
            "submitted_at": 1,
        },
    )
    my_view = (
        OwnSubmissionView(
            action=mine["action"],
            primary_category=mine.get("primary_category"),
            confidence=mine.get("confidence"),
            evidence_reason=mine.get("evidence_reason", ""),
            notes=mine.get("notes"),
            is_uncertain=bool(mine.get("is_uncertain")),
            submitted_at=mine["submitted_at"],
        )
        if mine
        else None
    )
    pstat = (
        "SUBMITTED"
        if (mine and mine["action"] == "submit")
        else ("SKIPPED" if (mine and mine["action"] == "skip") else "PENDING")
    )
    return AnnotationTaskDetailResponse(
        record_id=task["record_id"],
        sanitized_message=sanitize_display_text(task["sanitized_message"]),
        group_key=task["group_key"],
        language_tag=task["language_tag"],
        taxonomy_version=task["taxonomy_version"],
        batch_id=task.get("batch_id"),
        personal_status=pstat,
        my_submission=my_view,
        adjudication_context=None,
    )


async def submit_annotation(
    database: AsyncDatabase[dict[str, Any]],
    *,
    role: str,
    user_id: str,
    record_id: str,
    payload: AnnotationSubmitRequest,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
) -> tuple[str, datetime]:
    if role not in ("reviewer_a", "reviewer_b"):
        raise AnnotationAccessError("Only reviewer_a or reviewer_b may submit independent annotations.")

    taxonomy = load_taxonomy_spec(taxonomy_path)
    task = await database[ANNOTATION_TASKS_COLLECTION].find_one(
        {"record_id": record_id, "is_synthetic": False}
    )
    if not task:
        raise AnnotationNotFoundError(f"Annotation task '{record_id}' not found.")

    # Validate category against exact taxonomy v2
    primary_cat: str | None = None
    is_uncertain = bool(payload.is_uncertain)
    if payload.action == "submit":
        raw_cat = "UNCERTAIN" if is_uncertain else (payload.primary_category or "")
        allowed = set(taxonomy.training_classes) | set(taxonomy.review_only_states)
        if raw_cat not in allowed:
            raise AnnotationValidationError(f"Invalid taxonomy v2 category: {raw_cat!r}")
        primary_cat = raw_cat
        if raw_cat == "UNCERTAIN":
            is_uncertain = True

    # Prevent duplicate submission by role OR same user reviewing both slots
    existing_role = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find_one(
        {"record_id": record_id, "reviewer_role": role}, {"_id": 1}
    )
    if existing_role:
        raise AnnotationConflictError("Duplicate submission is not permitted for this task.")

    existing_user = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find_one(
        {"record_id": record_id, "reviewer_user_id": user_id}, {"_id": 1}
    )
    if existing_user:
        raise AnnotationAccessError("A single reviewer cannot complete both independent reviews.")

    now = _utc_now()
    sub_doc = {
        "record_id": record_id,
        "reviewer_user_id": user_id,
        "reviewer_role": role,
        "action": payload.action,
        "primary_category": primary_cat,
        "confidence": payload.confidence if payload.action == "submit" else None,
        "evidence_reason": payload.evidence_reason,
        "notes": payload.notes,
        "is_uncertain": is_uncertain,
        "taxonomy_version": taxonomy.schema_version,
        "submitted_at": now,
    }
    try:
        await database[ANNOTATION_SUBMISSIONS_COLLECTION].insert_one(sub_doc)
    except DuplicateKeyError:
        raise AnnotationConflictError("Duplicate submission is not permitted for this task.") from None

    # Backend-enforced status transition (NEVER auto-approves AGREED -> APPROVED!)
    status_before = str(task.get("status", STATUS_PENDING))
    status_after = status_before

    if payload.action == "submit":
        other_role = "reviewer_b" if role == "reviewer_a" else "reviewer_a"
        other = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find_one(
            {"record_id": record_id, "reviewer_role": other_role, "action": "submit"},
            {"primary_category": 1, "reviewer_user_id": 1},
        )
        if not other:
            status_after = STATUS_REVIEWED_ONCE
        else:
            other_cat = other.get("primary_category")
            if primary_cat == "UNCERTAIN" and other_cat == "UNCERTAIN":
                status_after = STATUS_UNCERTAIN
            elif primary_cat == other_cat:
                # Explicitly stays AGREED (NOT auto-promoted to APPROVED!)
                status_after = STATUS_AGREED
            else:
                # Disagreements route directly to ADJUDICATION_REQUIRED
                status_after = STATUS_ADJUDICATION_REQUIRED

        if status_after != status_before:
            hist_entry = {"status": status_after, "at": now, "reason": f"after_{role}_submit"}
            await database[ANNOTATION_TASKS_COLLECTION].update_one(
                {"record_id": record_id},
                {
                    "$set": {"status": status_after, "updated_at": now},
                    "$push": {"status_history": hist_entry},
                },
            )

    await _append_audit(
        database,
        record_id=record_id,
        event_type="ANNOTATION_SKIPPED" if payload.action == "skip" else "ANNOTATION_SUBMITTED",
        actor_role=role,
        actor_user_id=user_id,
        status_before=status_before,
        status_after=status_after,
    )
    personal_status = "SKIPPED" if payload.action == "skip" else "SUBMITTED"
    return personal_status, now


async def submit_adjudication(
    database: AsyncDatabase[dict[str, Any]],
    *,
    role: str,
    user_id: str,
    record_id: str,
    payload: AdjudicationSubmitRequest,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
) -> dict[str, Any]:
    if role != "adjudicator":
        raise AnnotationAccessError("Only an authorized adjudicator may resolve disagreements.")

    taxonomy = load_taxonomy_spec(taxonomy_path)
    allowed = set(taxonomy.training_classes) | set(taxonomy.review_only_states)
    if payload.final_category not in allowed:
        raise AnnotationValidationError(f"Invalid final category: {payload.final_category!r}")

    task = await database[ANNOTATION_TASKS_COLLECTION].find_one({"record_id": record_id})
    if not task:
        raise AnnotationNotFoundError(f"Annotation task '{record_id}' not found.")

    if task.get("status") not in (STATUS_DISAGREED, STATUS_ADJUDICATION_REQUIRED):
        raise AnnotationConflictError(
            f"Task '{record_id}' is not awaiting adjudication (status={task.get('status')})."
        )

    # Prevent either reviewer from adjudicating their own disagreement!
    own_sub = await database[ANNOTATION_SUBMISSIONS_COLLECTION].find_one(
        {"record_id": record_id, "reviewer_user_id": user_id}, {"_id": 1}
    )
    if own_sub:
        raise AnnotationAccessError("Reviewers cannot adjudicate their own disagreement.")

    now = _utc_now()
    status_before = str(task.get("status"))
    status_after = STATUS_UNCERTAIN if payload.final_category == "UNCERTAIN" else STATUS_APPROVED

    adj_record = {
        "adjudicator_user_hash": _hash_actor(user_id),
        "final_category": payload.final_category,
        "confidence": payload.confidence,
        "explanation": payload.explanation,
        "resolved_at": now,
    }
    await database[ANNOTATION_TASKS_COLLECTION].update_one(
        {"record_id": record_id},
        {
            "$set": {"adjudication": adj_record, "status": status_after, "updated_at": now},
            "$push": {
                "status_history": {
                    "status": status_after,
                    "at": now,
                    "reason": "adjudicator_resolved",
                }
            },
        },
    )
    await _append_audit(
        database,
        record_id=record_id,
        event_type="ADJUDICATION_RESOLVED",
        actor_role=role,
        actor_user_id=user_id,
        status_before=status_before,
        status_after=status_after,
    )
    return {"record_id": record_id, "status": status_after, "resolved_at": now}


async def compute_quality_metrics(
    database: AsyncDatabase[dict[str, Any]],
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    *,
    viewer_role: str = "adjudicator",
) -> AnnotationQualityResponse:
    taxonomy = load_taxonomy_spec(taxonomy_path)
    subs = await _get_all_docs(
        database[ANNOTATION_SUBMISSIONS_COLLECTION],
        {
            "record_id": 1,
            "reviewer_role": 1,
            "reviewer_user_id": 1,
            "action": 1,
            "primary_category": 1,
        },
    )
    by_rec: dict[str, dict[str, dict[str, Any]]] = {}
    per_class: Counter[str] = Counter()
    for s in subs:
        if s.get("action") != "submit":
            continue
        by_rec.setdefault(s["record_id"], {})[s["reviewer_role"]] = s
        cat = s.get("primary_category")
        if cat:
            per_class[cat] += 1

    labels_a: list[str] = []
    labels_b: list[str] = []
    for rec_subs in by_rec.values():
        ra = rec_subs.get("reviewer_a")
        rb = rec_subs.get("reviewer_b")
        if ra and rb and ra["reviewer_user_id"] != rb["reviewer_user_id"]:
            labels_a.append(str(ra["primary_category"]))
            labels_b.append(str(rb["primary_category"]))

    overlap_n = len(labels_a)

    # Fix 6 (Agreement Privacy): Hide agreed/disagreed counts, agreement %, kappa,
    # and combined per-class totals from Reviewer A and Reviewer B so partner
    # decisions can never be inferred during independent review.
    if viewer_role != "adjudicator":
        return AnnotationQualityResponse(
            taxonomy_version=taxonomy.schema_version,
            independently_reviewed_count=overlap_n,
            matching_labels_count=None,
            disagreements_count=None,
            agreement_percentage=None,
            cohens_kappa=None,
            cohens_kappa_status="RESTRICTED_TO_ADJUDICATOR",
            pilot_target=PILOT_OVERLAP_TARGET,
            pilot_target_met=overlap_n >= PILOT_OVERLAP_TARGET,
            release_target=RELEASE_OVERLAP_TARGET,
            release_target_met=overlap_n >= RELEASE_OVERLAP_TARGET,
            target_kappa=TARGET_KAPPA,
            meets_release_agreement=None,
            per_class_counts={},
            agreement_metrics_hidden=True,
        )

    matches = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    disagreements = overlap_n - matches
    pct = round((matches / overlap_n) * 100.0, 2) if overlap_n > 0 else None

    kappa: float | None = None
    kappa_status = "INSUFFICIENT_OVERLAP"
    if overlap_n >= PILOT_OVERLAP_TARGET:
        kappa = compute_cohens_kappa(labels_a, labels_b)
        kappa_status = "COMPUTED" if kappa is not None else "UNDEFINED_DEGENERATE"

    return AnnotationQualityResponse(
        taxonomy_version=taxonomy.schema_version,
        independently_reviewed_count=overlap_n,
        matching_labels_count=matches,
        disagreements_count=disagreements,
        agreement_percentage=pct,
        cohens_kappa=round(kappa, 6) if kappa is not None else None,
        cohens_kappa_status=kappa_status,
        pilot_target=PILOT_OVERLAP_TARGET,
        pilot_target_met=overlap_n >= PILOT_OVERLAP_TARGET,
        release_target=RELEASE_OVERLAP_TARGET,
        release_target_met=overlap_n >= RELEASE_OVERLAP_TARGET,
        target_kappa=TARGET_KAPPA,
        meets_release_agreement=(
            overlap_n >= RELEASE_OVERLAP_TARGET and kappa is not None and kappa >= TARGET_KAPPA
        ),
        per_class_counts={c: int(per_class.get(c, 0)) for c in taxonomy.training_classes},
        agreement_metrics_hidden=False,
    )


async def export_training_dataset(
    database: AsyncDatabase[dict[str, Any]],
    *,
    output_path: Path = DEFAULT_EXPORT_CSV,
    taxonomy_path: Path = DEFAULT_TAXONOMY_PATH,
    min_examples_per_class: int = 150,
    min_groups_per_class: int = 120,
    min_release_overlap: int = RELEASE_OVERLAP_TARGET,
    min_kappa: float = TARGET_KAPPA,
    require_all_training_classes: bool = True,
    sealed_benchmarks: dict[str, tuple[Path, str]] | None = None,
) -> dict[str, Any]:
    """Fail-closed training dataset export reusing Task 12.4 `validate_approved_dataset()`."""
    taxonomy = load_taxonomy_spec(taxonomy_path)
    quality = await compute_quality_metrics(database, taxonomy_path)

    reasons: list[str] = []
    if quality.independently_reviewed_count < min_release_overlap:
        reasons.append(
            f"Insufficient dual-reviewed overlap ({quality.independently_reviewed_count} < {min_release_overlap})."
        )
    if quality.cohens_kappa is None or quality.cohens_kappa < min_kappa:
        reasons.append(
            f"Cohen's kappa gate not satisfied (actual={quality.cohens_kappa}, required >= {min_kappa})."
        )

    tasks = await _get_all_docs(database[ANNOTATION_TASKS_COLLECTION])
    subs = await _get_all_docs(database[ANNOTATION_SUBMISSIONS_COLLECTION])
    sub_by_rec: dict[str, dict[str, dict[str, Any]]] = {}
    for s in subs:
        if s.get("action") == "submit":
            sub_by_rec.setdefault(s["record_id"], {})[s["reviewer_role"]] = s

    eligible_rows: list[dict[str, str]] = []
    for t in tasks:
        if t.get("is_synthetic") is not False:
            continue
        st = t.get("status")
        if st not in (STATUS_AGREED, STATUS_APPROVED):
            continue
        rec_subs = sub_by_rec.get(t["record_id"], {})
        adj = t.get("adjudication")
        if adj:
            final_cat = str(adj.get("final_category", ""))
            rev_id = str(adj.get("adjudicator_user_hash", ""))
            reason = str(adj.get("explanation", ""))
            conf = str(adj.get("confidence", ""))
        else:
            ra = rec_subs.get("reviewer_a")
            rb = rec_subs.get("reviewer_b")
            if not (ra and rb and ra["reviewer_user_id"] != rb["reviewer_user_id"]):
                continue
            if ra["primary_category"] != rb["primary_category"]:
                continue
            final_cat = str(ra["primary_category"])
            rev_id = f"{_hash_actor(ra['reviewer_user_id'])}+{_hash_actor(rb['reviewer_user_id'])}"
            reason = str(ra.get("evidence_reason", ""))
            conf = str(ra.get("confidence", ""))

        if final_cat == "UNCERTAIN" or final_cat not in taxonomy.training_class_set:
            continue
        eligible_rows.append({
            "record_id": str(t["record_id"]),
            "sanitized_message": str(t["sanitized_message"]),
            "primary_category": final_cat,
            "confidence": conf,
            "group_key": str(t["group_key"]),
            "source_dataset": str(t.get("source_dataset", "")),
            "is_synthetic": "false",
            "review_status": "reviewed",
            "reviewer_id": rev_id,
            "evidence_reason": reason,
        })

    if not eligible_rows:
        reasons.append("Zero eligible agreed/adjudicated records available for export.")

    if reasons:
        raise AnnotationConflictError(" | ".join(reasons))

    with tempfile.TemporaryDirectory() as td:
        tmp_csv = Path(td) / "candidate.csv"
        with tmp_csv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(eligible_rows[0].keys()))
            w.writeheader()
            w.writerows(eligible_rows)
        try:
            _, val_report = validate_approved_dataset(
                tmp_csv,
                taxonomy,
                min_examples_per_class=min_examples_per_class,
                min_groups_per_class=min_groups_per_class,
                require_all_training_classes=require_all_training_classes,
                reject_duplicates=True,
                sealed_benchmarks=sealed_benchmarks,
            )
        except (DatasetNotReadyError, LeakageDetectedError) as exc:
            raise AnnotationConflictError(f"Task 12.4 validation gate failed: {exc}") from None

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(tmp_csv.read_bytes())

    return {
        "status": "EXPORTED",
        "output_path": str(output_path),
        "exported_rows": len(eligible_rows),
        "validation_report": val_report.to_dict(),
    }
