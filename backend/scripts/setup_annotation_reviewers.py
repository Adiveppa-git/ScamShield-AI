"""Non-destructive operator helper for assigning annotation roles & importing queue.

Usage (NEVER runs automatically, NEVER hardcodes passwords, NEVER modifies CSV queue):
    python scripts/setup_annotation_reviewers.py --import-queue
    python scripts/setup_annotation_reviewers.py --assign-email reviewerA@example.com --role reviewer_a
    python scripts/setup_annotation_reviewers.py --assign-email reviewerB@example.com --role reviewer_b
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from typing import Any
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.database.mongodb import (
    ANNOTATION_REVIEWERS_COLLECTION,
    USERS_COLLECTION,
    create_mongo_client,
    ensure_collections_and_indexes,
    verify_connection,
)
from app.services.annotation_service import VALID_ROLES, import_queue_readonly


class ReviewerAssignmentError(ValueError):
    """Safe, credential-free error raised when role assignment violates safeguards."""


async def assign_reviewer_role(
    db: Any,
    *,
    email: str,
    role: str,
) -> dict[str, str]:
    """Safely assign an active existing application user to a unique reviewer slot.

    Safeguards enforced:
      1. Role must be one of VALID_ROLES (`reviewer_a`, `reviewer_b`, `adjudicator`).
      2. Target user account must exist in `users` AND be active (`is_active == True`).
      3. Prevents accidental reassignment of a user who already holds a different role.
      4. Prevents assigning multiple distinct user IDs to the same reviewer role slot.
      5. Never logs or returns emails, passwords, or secrets.
    """
    clean_role = (role or "").strip().lower()
    if clean_role not in VALID_ROLES:
        raise ReviewerAssignmentError(f"Invalid role '{clean_role}'. Allowed: {sorted(VALID_ROLES)}.")

    clean_email = (email or "").strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ReviewerAssignmentError("A valid registered email address is required.")

    user = await db[USERS_COLLECTION].find_one(
        {"email": clean_email},
        {"_id": 1, "is_active": 1},
    )
    if not user:
        raise ReviewerAssignmentError("Registered user account was not found for the provided email.")

    if not bool(user.get("is_active", True)):
        raise ReviewerAssignmentError("Target user account is inactive and cannot be assigned an annotation role.")

    target_uid = str(user["_id"])

    # Safeguard: prevent accidental role reassignment of an existing reviewer
    existing_for_user = await db[ANNOTATION_REVIEWERS_COLLECTION].find_one(
        {"user_id": target_uid},
        {"role": 1, "active": 1},
    )
    if existing_for_user:
        existing_role = existing_for_user.get("role")
        if existing_role == clean_role and bool(existing_for_user.get("active", True)):
            return {"action": "unchanged", "user_id": target_uid, "role": clean_role}
        raise ReviewerAssignmentError(
            f"Account already holds annotation role '{existing_role}'. "
            "Automatic role reassignment is blocked to preserve independent review integrity."
        )

    # Safeguard: prevent assigning multiple distinct user IDs to the same role slot
    existing_for_role = await db[ANNOTATION_REVIEWERS_COLLECTION].find_one(
        {"role": clean_role, "active": True},
        {"user_id": 1},
    )
    if existing_for_role and str(existing_for_role.get("user_id")) != target_uid:
        raise ReviewerAssignmentError(
            f"Annotation role slot '{clean_role}' is already assigned to another active account. "
            "Each role slot must map to exactly one unique reviewer."
        )

    await db[ANNOTATION_REVIEWERS_COLLECTION].update_one(
        {"user_id": target_uid},
        {
            "$set": {
                "user_id": target_uid,
                "role": clean_role,
                "active": True,
                "assigned_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )
    return {"action": "assign_role", "user_id": target_uid, "role": clean_role}


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    client = create_mongo_client(settings.MONGODB_URL)
    try:
        await verify_connection(client)
        db = client[settings.MONGODB_DATABASE]
        await ensure_collections_and_indexes(db)

        if args.import_queue:
            res = await import_queue_readonly(db)
            print(json.dumps({"action": "import_queue", **res}, indent=2))

        if args.assign_email and args.role:
            try:
                result = await assign_reviewer_role(
                    db,
                    email=args.assign_email,
                    role=args.role,
                )
            except ReviewerAssignmentError as exc:
                print(json.dumps({"error": str(exc)}), file=sys.stderr)
                return 1
            print(json.dumps(result, indent=2))
        return 0
    finally:
        await client.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Setup annotation reviewers & read-only queue import.")
    parser.add_argument("--import-queue", action="store_true")
    parser.add_argument("--assign-email", type=str, default=None)
    parser.add_argument("--role", type=str, choices=sorted(VALID_ROLES), default=None)
    args = parser.parse_args()
    if not args.import_queue and not (args.assign_email and args.role):
        parser.print_help()
        return 2
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
