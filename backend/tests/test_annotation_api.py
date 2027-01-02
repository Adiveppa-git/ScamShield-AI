"""Backend API & isolation tests for Milestone 13 Task 13.1 (all 16 scenarios).

Uses isolated in-memory fake MongoDB collections exclusively — never touches live
MongoDB, original CSV queue, taxonomy files, ML models, or `.env`.
"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import (
    ANNOTATION_AUDIT_COLLECTION,
    ANNOTATION_REVIEWERS_COLLECTION,
    ANNOTATION_SUBMISSIONS_COLLECTION,
    ANNOTATION_TASKS_COLLECTION,
    USERS_COLLECTION,
)
from app.main import create_app
from app.services.annotation_service import (
    STATUS_ADJUDICATION_REQUIRED,
    STATUS_AGREED,
    STATUS_APPROVED,
    STATUS_UNCERTAIN,
    compute_cohens_kappa,
    export_training_dataset,
    AnnotationConflictError,
)
from app.services.model_loader import load_all_models
from tests.test_detection import FakeUsersCollection


async def asgi_request(
    app,
    method: str,
    url_path: str,
    *,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, str]:
    """Query-string-aware ASGI test helper isolated to test_annotation_api.py."""
    if "?" in url_path:
        path, qs = url_path.split("?", 1)
    else:
        path, qs = url_path, ""
    body_bytes = json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    raw_headers = [(b"host", b"testserver")]
    if json_body is not None:
        raw_headers.append((b"content-type", b"application/json"))
        raw_headers.append((b"content-length", str(len(body_bytes)).encode("ascii")))
    if headers:
        for k, v in headers.items():
            raw_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": qs.encode("ascii"),
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 80),
    }
    sent = False
    messages = []

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    code = 0
    resp_body = b""
    for msg in messages:
        if msg["type"] == "http.response.start":
            code = msg["status"]
        elif msg["type"] == "http.response.body":
            resp_body += msg.get("body", b"")
    return code, resp_body.decode("utf-8", errors="replace")


class FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        return self._docs[:length] if length is not None else list(self._docs)


class FakeCollection:
    def __init__(self, unique_keys: list[tuple[str, ...]] | None = None) -> None:
        self.docs: list[dict[str, Any]] = []
        self._unique_keys = unique_keys or []
        self._unique_sets: list[set[tuple[Any, ...]]] = [set() for _ in self._unique_keys]

    def clear_all(self) -> None:
        self.docs.clear()
        self._unique_sets = [set() for _ in self._unique_keys]

    def _matches(self, doc: dict[str, Any], query: dict[str, Any]) -> bool:
        for k, v in query.items():
            if isinstance(v, dict) and "$in" in v:
                if doc.get(k) not in v["$in"]:
                    return False
            elif doc.get(k) != v:
                return False
        return True

    def _project(self, doc: dict[str, Any], proj: dict[str, int] | None) -> dict[str, Any]:
        if not proj:
            return dict(doc)
        return {k: v for k, v in doc.items() if k == "_id" or proj.get(k) == 1}

    async def find_one(self, query: dict[str, Any], projection: dict[str, int] | None = None):
        if len(query) == 1 and self._unique_keys:
            only_k, only_v = next(iter(query.items()))
            for idx, kt in enumerate(self._unique_keys):
                if kt == (only_k,) and (only_v,) not in self._unique_sets[idx]:
                    return None
        for d in self.docs:
            if self._matches(d, query):
                return self._project(d, projection)
        return None

    def find(self, query: dict[str, Any], projection: dict[str, int] | None = None) -> FakeCursor:
        return FakeCursor([self._project(d, projection) for d in self.docs if self._matches(d, query)])

    async def insert_one(self, doc: dict[str, Any]):
        for idx, key_tuple in enumerate(self._unique_keys):
            key_val = tuple(doc.get(k) for k in key_tuple)
            if key_val in self._unique_sets[idx]:
                raise DuplicateKeyError(f"dup {key_tuple}")
        for idx, key_tuple in enumerate(self._unique_keys):
            self._unique_sets[idx].add(tuple(doc.get(k) for k in key_tuple))
        stored = dict(doc)
        stored["_id"] = stored.get("_id", ObjectId())
        self.docs.append(stored)
        return MagicMock(inserted_id=stored["_id"])

    async def update_one(self, query: dict[str, Any], update: dict[str, Any], upsert: bool = False):
        for d in self.docs:
            if self._matches(d, query):
                for k, v in update.get("$set", {}).items():
                    d[k] = v
                for k, v in update.get("$push", {}).items():
                    d.setdefault(k, []).append(v)
                return MagicMock(matched_count=1)
        if upsert:
            new_doc = dict(query)
            for k, v in update.get("$set", {}).items():
                new_doc[k] = v
            await self.insert_one(new_doc)
        return MagicMock(matched_count=0)


class AnnotationWebSystemTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.models = load_all_models(BACKEND_DIR)

    async def _setup_env(self):
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://localhost:27017/",
            MONGODB_DATABASE="scamshield_ai_test_annotations",
            JWT_SECRET_KEY=secrets.token_urlsafe(48),
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_EXPIRE_MINUTES=60,
        )
        app = create_app(cfg)
        self.users = FakeUsersCollection()
        self.reviewers = FakeCollection([("user_id",)])
        self.tasks = FakeCollection([("record_id",)])
        self.subs = FakeCollection([("record_id", "reviewer_role"), ("record_id", "reviewer_user_id")])
        self.audit = FakeCollection()
        col_map = {
            USERS_COLLECTION: self.users,
            ANNOTATION_REVIEWERS_COLLECTION: self.reviewers,
            ANNOTATION_TASKS_COLLECTION: self.tasks,
            ANNOTATION_SUBMISSIONS_COLLECTION: self.subs,
            ANNOTATION_AUDIT_COLLECTION: self.audit,
        }
        fake_db = MagicMock()
        fake_db.__getitem__.side_effect = lambda name: col_map.get(name, FakeCollection())
        fake_client = MagicMock()
        fake_client.admin.command = AsyncMock(return_value={"ok": 1.0})
        app.state.mongo_db = fake_db
        app.state.mongo_client = fake_client
        app.state.ml_models = self.models

        # Seed 4 clean sanitized tasks (zero legacy labels stored!)
        for i in range(1, 5):
            await self.tasks.insert_one({
                "record_id": f"catmsg_00000{i}",
                "sanitized_message": f"Test message {i} <script>alert(1)</script> alice{i}@example.com 987654321{i}",
                "group_key": f"grp_000{i}",
                "language_tag": "en",
                "source_dataset": "test_fixture",
                "taxonomy_version": "scam_category_taxonomy_v2",
                "is_synthetic": False,
                "source_order": i,
                "shuffled_order": 5 - i,
                "status": "PENDING",
                "status_history": [],
                "adjudication": None,
            })

        async def _reg_login(name: str, email: str, role: str | None = None) -> tuple[str, dict[str, str]]:
            cr, br = await asgi_request(
                app, "POST", "/api/v1/auth/register",
                json_body={"name": name, "email": email, "password": "StrongPassword!123"},
            )
            self.assertEqual(cr, 201)
            uid = json.loads(br)["id"]
            if role:
                await self.reviewers.insert_one({"user_id": uid, "role": role, "active": True})
            cl, bl = await asgi_request(
                app, "POST", "/api/v1/auth/login",
                json_body={"email": email, "password": "StrongPassword!123"},
            )
            self.assertEqual(cl, 200)
            return uid, {"Authorization": f"Bearer {json.loads(bl)['access_token']}"}

        _, h_a = await _reg_login("Reviewer A", "reva@example.com", "reviewer_a")
        _, h_b = await _reg_login("Reviewer B", "revb@example.com", "reviewer_b")
        _, h_adj = await _reg_login("Adjudicator", "adj@example.com", "adjudicator")
        _, h_plain = await _reg_login("Regular User", "user@example.com", None)
        return app, fake_db, h_a, h_b, h_adj, h_plain

    async def test_full_RBAC_blindness_agreement_disagreement_adjudication_and_export(self) -> None:
        app, fake_db, h_a, h_b, h_adj, h_plain = await self._setup_env()

        # 1. Auth & role enforcement
        c_unauth, _ = await asgi_request(app, "GET", "/api/v1/annotations/me")
        self.assertEqual(c_unauth, 401)
        c_plain, _ = await asgi_request(app, "GET", "/api/v1/annotations/me", headers=h_plain)
        self.assertEqual(c_plain, 403)

        # 2. Legacy label isolation & PII masking in API response
        ct, bt = await asgi_request(app, "GET", "/api/v1/annotations/tasks/catmsg_000001", headers=h_a)
        self.assertEqual(ct, 200)
        raw_t = json.loads(bt)
        for forbidden in ("legacy_binary_label_ref", "legacy_phase5c_label", "adjudication_context"):
            self.assertTrue(raw_t.get(forbidden) is None)
        self.assertNotIn("alice1@example.com", raw_t["sanitized_message"])
        self.assertNotIn("9876543211", raw_t["sanitized_message"])
        self.assertIn("<EMAIL>", raw_t["sanitized_message"])
        self.assertIn("<PHONE>", raw_t["sanitized_message"])

        # 3. Spoofed extra fields rejected (reviewer_id spoofing blocked)
        cs, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={
                "primary_category": "OTP_VERIFICATION",
                "confidence": 5,
                "evidence_reason": "Asks OTP.",
                "reviewer_role": "reviewer_b",
            },
            headers=h_a,
        )
        self.assertEqual(cs, 422)

        # 4. Invalid taxonomy category rejected
        ci, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={"primary_category": "INVALID_CAT", "confidence": 4, "evidence_reason": "Bad."},
            headers=h_a,
        )
        self.assertEqual(ci, 422)

        # 5. Reviewer A submits -> Reviewer B CANNOT see A's decision, confidence, or evidence!
        c1, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={
                "primary_category": "OTP_VERIFICATION",
                "confidence": 5,
                "evidence_reason": "SECRET_A_EVIDENCE",
                "notes": "SECRET_A_NOTE",
            },
            headers=h_a,
        )
        self.assertEqual(c1, 200)

        # Duplicate submission blocked
        cd, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={"primary_category": "OTP_VERIFICATION", "confidence": 5, "evidence_reason": "Dup."},
            headers=h_a,
        )
        self.assertEqual(cd, 409)

        cb_view, bb_view = await asgi_request(app, "GET", "/api/v1/annotations/tasks/catmsg_000001", headers=h_b)
        self.assertEqual(cb_view, 200)
        self.assertNotIn("SECRET_A_EVIDENCE", bb_view)
        self.assertNotIn("SECRET_A_NOTE", bb_view)
        self.assertNotIn("OTP_VERIFICATION", bb_view)
        self.assertNotIn("reva@example.com", bb_view)

        # 6. Matching submission -> AGREED (NOT auto-promoted to APPROVED!)
        c2, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={"primary_category": "OTP_VERIFICATION", "confidence": 4, "evidence_reason": "Matches."},
            headers=h_b,
        )
        self.assertEqual(c2, 200)
        t1 = await self.tasks.find_one({"record_id": "catmsg_000001"})
        self.assertEqual(t1["status"], STATUS_AGREED)

        # 7. Disagreement -> ADJUDICATION_REQUIRED; Reviewer A cannot self-adjudicate!
        await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000002/submit",
            json_body={"primary_category": "IMPERSONATION", "confidence": 3, "evidence_reason": "Spoof cue."},
            headers=h_a,
        )
        await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000002/submit",
            json_body={"primary_category": "ACCOUNT_SUSPENSION", "confidence": 4, "evidence_reason": "Block threat."},
            headers=h_b,
        )
        t2 = await self.tasks.find_one({"record_id": "catmsg_000002"})
        self.assertEqual(t2["status"], STATUS_ADJUDICATION_REQUIRED)

        c_self, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000002/adjudicate",
            json_body={"final_category": "IMPERSONATION", "confidence": 5, "explanation": "Try self."},
            headers=h_a,
        )
        self.assertEqual(c_self, 403)

        # Adjudicator sees anonymized slots only (no emails) and resolves -> APPROVED
        ca_det, ba_det = await asgi_request(app, "GET", "/api/v1/annotations/tasks/catmsg_000002", headers=h_adj)
        self.assertEqual(ca_det, 200)
        self.assertNotIn("reva@example.com", ba_det)
        self.assertNotIn("revb@example.com", ba_det)
        self.assertIsNotNone(json.loads(ba_det)["adjudication_context"]["slot_a"])

        c_res, b_res = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000002/adjudicate",
            json_body={"final_category": "ACCOUNT_SUSPENSION", "confidence": 5, "explanation": "Precedence rank 3."},
            headers=h_adj,
        )
        self.assertEqual(c_res, 200)
        self.assertEqual(json.loads(b_res)["status"], STATUS_APPROVED)

        # 8. Both UNCERTAIN -> UNCERTAIN (review-only)
        await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000003/submit",
            json_body={"is_uncertain": True, "confidence": 1, "evidence_reason": "Ambiguous."},
            headers=h_a,
        )
        await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000003/submit",
            json_body={"primary_category": "UNCERTAIN", "confidence": 2, "evidence_reason": "Unclear."},
            headers=h_b,
        )
        t3 = await self.tasks.find_one({"record_id": "catmsg_000003"})
        self.assertEqual(t3["status"], STATUS_UNCERTAIN)

        # 9. Audit history contains zero raw message text & zero plaintext emails
        audit_blob = json.dumps(self.audit.docs, default=str)
        self.assertNotIn("Test message", audit_blob)
        self.assertNotIn("reva@example.com", audit_blob)
        self.assertGreaterEqual(len(self.audit.docs), 6)

        # 10. Fix 6: Agreement privacy — Reviewers CANNOT see agreed/disagreed/kappa/per-class counts!
        co_rev, bo_rev = await asgi_request(app, "GET", "/api/v1/annotations/overview", headers=h_a)
        self.assertEqual(co_rev, 200)
        ov_rev = json.loads(bo_rev)
        self.assertTrue(ov_rev["agreement_metrics_hidden"])
        for hidden_field in ("agreed_count", "disagreed_count", "adjudication_required_count", "uncertain_count"):
            self.assertIsNone(ov_rev[hidden_field])

        cq_rev, bq_rev = await asgi_request(app, "GET", "/api/v1/annotations/quality", headers=h_b)
        self.assertEqual(cq_rev, 200)
        q_rev = json.loads(bq_rev)
        self.assertTrue(q_rev["agreement_metrics_hidden"])
        self.assertEqual(q_rev["cohens_kappa_status"], "RESTRICTED_TO_ADJUDICATOR")
        self.assertIsNone(q_rev["matching_labels_count"])
        self.assertIsNone(q_rev["disagreements_count"])
        self.assertIsNone(q_rev["agreement_percentage"])
        self.assertIsNone(q_rev["cohens_kappa"])
        self.assertIsNone(q_rev["meets_release_agreement"])
        self.assertEqual(q_rev["per_class_counts"], {})

        # Adjudicator retains full quality monitor (kappa STILL suppressed below 50 overlap!)
        co_adj, bo_adj = await asgi_request(app, "GET", "/api/v1/annotations/overview", headers=h_adj)
        self.assertEqual(co_adj, 200)
        ov_adj = json.loads(bo_adj)
        self.assertFalse(ov_adj["agreement_metrics_hidden"])
        self.assertEqual(ov_adj["agreed_count"], 1)
        self.assertEqual(ov_adj["uncertain_count"], 1)

        cq, bq = await asgi_request(app, "GET", "/api/v1/annotations/quality", headers=h_adj)
        self.assertEqual(cq, 200)
        q = json.loads(bq)
        self.assertFalse(q["agreement_metrics_hidden"])
        self.assertEqual(q["independently_reviewed_count"], 3)
        self.assertEqual(q["matching_labels_count"], 2)
        self.assertEqual(q["disagreements_count"], 1)
        self.assertIsNone(q["cohens_kappa"])
        self.assertEqual(q["cohens_kappa_status"], "INSUFFICIENT_OVERLAP")

        # 11. Export refused for reviewer (403) and adjudicator when gates unmet (409)
        ce_rev, _ = await asgi_request(app, "POST", "/api/v1/annotations/export", headers=h_a)
        self.assertEqual(ce_rev, 403)
        ce_adj, _ = await asgi_request(app, "POST", "/api/v1/annotations/export", headers=h_adj)
        self.assertEqual(ce_adj, 409)

        with tempfile.TemporaryDirectory() as td:
            out_csv = Path(td) / "category_training_dataset.csv"
            with self.assertRaises(AnnotationConflictError):
                await export_training_dataset(fake_db, output_path=out_csv)
            self.assertFalse(out_csv.exists())

        # Exact kappa helper check
        self.assertAlmostEqual(
            compute_cohens_kappa(["X"] * 5 + ["Y"] * 5, ["X"] * 4 + ["Y"] + ["X"] + ["Y"] * 4),
            0.6,
        )

    async def test_export_succeeds_only_with_valid_temp_fixture_when_gates_pass(self) -> None:
        _, fake_db, _, _, _, _ = await self._setup_env()
        # Seed 50 minimal agreed records across 2 classes in isolated fake DB
        # (>= PILOT_OVERLAP_TARGET so Cohen's kappa is computed rather than suppressed;
        # uses relaxed class-count thresholds and writes ONLY into TemporaryDirectory).
        self.tasks.clear_all()
        self.subs.clear_all()
        cats = ["OTP_VERIFICATION", "ACCOUNT_SUSPENSION"]
        for i in range(1, 51):
            rec_id = f"fix_{i:04d}"
            cat = cats[0] if i <= 25 else cats[1]
            await self.tasks.insert_one({
                "record_id": rec_id,
                "sanitized_message": f"Unique fixture message {i} about {cat.lower()} verification step {i * 7}.",
                "group_key": f"grp_{i:04d}",
                "language_tag": "en",
                "source_dataset": "test_fixture",
                "taxonomy_version": "scam_category_taxonomy_v2",
                "is_synthetic": False,
                "source_order": i,
                "shuffled_order": 51 - i,
                "status": STATUS_AGREED,
                "status_history": [],
                "adjudication": None,
            })
            for role, uid in (("reviewer_a", "uid_a"), ("reviewer_b", "uid_b")):
                await self.subs.insert_one({
                    "record_id": rec_id,
                    "reviewer_user_id": uid,
                    "reviewer_role": role,
                    "action": "submit",
                    "primary_category": cat,
                    "confidence": 5,
                    "evidence_reason": "Clear fixture indicator.",
                    "notes": None,
                    "is_uncertain": False,
                    "taxonomy_version": "scam_category_taxonomy_v2",
                })

        with tempfile.TemporaryDirectory() as td:
            out_csv = Path(td) / "category_training_dataset.csv"
            res = await export_training_dataset(
                fake_db,
                output_path=out_csv,
                min_examples_per_class=25,
                min_groups_per_class=25,
                min_release_overlap=50,
                min_kappa=0.85,
                require_all_training_classes=False,
                sealed_benchmarks={},
            )
            self.assertEqual(res["status"], "EXPORTED")
            self.assertEqual(res["exported_rows"], 50)
            self.assertTrue(out_csv.exists())
            content = out_csv.read_text(encoding="utf-8")
            self.assertNotIn("UNCERTAIN", content)
            self.assertNotIn("uid_a", content)
            self.assertNotIn("uid_b", content)

    async def test_shared_pilot_50_batch_overlap_and_legacy_isolation(self) -> None:
        from app.services.annotation_service import PILOT_BATCH_ID, import_queue_readonly

        app, fake_db, h_a, h_b, _, _ = await self._setup_env()
        self.tasks.clear_all()
        self.subs.clear_all()

        # Import real 7,147-row queue ONLY into in-memory fake DB (zero live DB / CSV edits!)
        summary = await import_queue_readonly(fake_db)
        self.assertEqual(summary["pilot_batch_size"], 50)
        self.assertEqual(summary["total_source_non_synthetic"], 7147)
        self.assertEqual(summary["inserted"], 7147)

        # Ensure ZERO legacy labels exist in imported task documents
        for doc in self.tasks.docs:
            for k in doc:
                self.assertNotIn("legacy", k.lower())

        # Fetch first 50 tasks for Reviewer A and Reviewer B (both default AND explicit batch_id)
        ca, ba = await asgi_request(
            app, "GET", f"/api/v1/annotations/tasks?page=1&page_size=50&batch_id={PILOT_BATCH_ID}", headers=h_a
        )
        cb, bb = await asgi_request(
            app, "GET", f"/api/v1/annotations/tasks?page=1&page_size=50&batch_id={PILOT_BATCH_ID}", headers=h_b
        )
        self.assertEqual(ca, 200)
        self.assertEqual(cb, 200)
        data_a = json.loads(ba)
        data_b = json.loads(bb)
        self.assertEqual(data_a["total"], 50)
        self.assertEqual(data_b["total"], 50)

        ids_a = [x["record_id"] for x in data_a["items"]]
        ids_b = [x["record_id"] for x in data_b["items"]]
        self.assertEqual(len(set(ids_a)), 50)
        # EXACT 50/50 shared overlap, independently ordered!
        self.assertEqual(set(ids_a), set(ids_b))
        self.assertNotEqual(ids_a, ids_b)

        # Even default unfiltered first 50 match identically for both reviewers!
        cu_a, bu_a = await asgi_request(app, "GET", "/api/v1/annotations/tasks?page=1&page_size=50", headers=h_a)
        cu_b, bu_b = await asgi_request(app, "GET", "/api/v1/annotations/tasks?page=1&page_size=50", headers=h_b)
        self.assertEqual(cu_a, 200)
        self.assertEqual(cu_b, 200)
        self.assertEqual(
            {x["record_id"] for x in json.loads(bu_a)["items"]},
            {x["record_id"] for x in json.loads(bu_b)["items"]},
        )
        self.assertEqual(
            {x["record_id"] for x in json.loads(bu_a)["items"]},
            set(ids_a),
        )

    async def test_record_id_search_batch_validation_and_guidelines_api(self) -> None:
        app, _, h_a, h_b, h_adj, h_plain = await self._setup_env()

        # Reviewer A submits task 1
        cs, _ = await asgi_request(
            app, "POST", "/api/v1/annotations/tasks/catmsg_000001/submit",
            json_body={"primary_category": "OTP_VERIFICATION", "confidence": 5, "evidence_reason": "Otp ask."},
            headers=h_a,
        )
        self.assertEqual(cs, 200)

        # Valid search for Reviewer A shows SUBMITTED
        ca, ba = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=catmsg_000001", headers=h_a)
        self.assertEqual(ca, 200)
        items_a = json.loads(ba)["items"]
        self.assertEqual(len(items_a), 1)
        self.assertEqual(items_a[0]["personal_status"], "SUBMITTED")

        # Reviewer B searching same record sees PENDING — zero leakage of A's decision!
        cb, bb = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=catmsg_000001", headers=h_b)
        self.assertEqual(cb, 200)
        self.assertNotIn("OTP_VERIFICATION", bb)
        self.assertEqual(json.loads(bb)["items"][0]["personal_status"], "PENDING")

        # Adjudicator cannot search non-conflicted tasks
        cadj, badj = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=catmsg_000001", headers=h_adj)
        self.assertEqual(cadj, 200)
        self.assertEqual(json.loads(badj)["total"], 0)

        # Unauthorized regular user blocked (403)
        c_unauth, _ = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=catmsg_000001", headers=h_plain)
        self.assertEqual(c_unauth, 403)

        # Non-existent record returns empty list
        c_none, b_none = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=NO_SUCH_999", headers=h_a)
        self.assertEqual(c_none, 200)
        self.assertEqual(json.loads(b_none)["total"], 0)

        # Invalid / injection-like query and invalid batch_id rejected (422)
        c_bad_q, _ = await asgi_request(app, "GET", "/api/v1/annotations/tasks?record_id=.*%24ne", headers=h_a)
        self.assertEqual(c_bad_q, 422)
        c_bad_b, _ = await asgi_request(app, "GET", "/api/v1/annotations/tasks?batch_id=unknown_batch", headers=h_a)
        self.assertEqual(c_bad_b, 422)

        # Fix 4: /taxonomy returns ALL 6 required Taxonomy v2 guidance components
        ctax, btax = await asgi_request(app, "GET", "/api/v1/annotations/taxonomy", headers=h_a)
        self.assertEqual(ctax, 200)
        tax = json.loads(btax)
        self.assertGreaterEqual(len(tax["category_boundary_rules"]), 7)
        self.assertIn("primary_precedence_order", tax["multi_intent_policy"])
        self.assertIn("canonical_worked_examples", tax["multi_intent_policy"])
        for cat in tax["categories"]:
            self.assertTrue(cat["definition"])
            self.assertIn("inclusion_criteria", cat)
            self.assertIn("exclusion_criteria", cat)
            self.assertIn("distinction_from_similar_categories", cat)

    async def test_reviewer_assignment_safeguards(self) -> None:
        from scripts.setup_annotation_reviewers import ReviewerAssignmentError, assign_reviewer_role

        users = FakeUsersCollection()
        reviewers = FakeCollection([("user_id",)])
        col_map = {USERS_COLLECTION: users, ANNOTATION_REVIEWERS_COLLECTION: reviewers}
        fake_db = MagicMock()
        fake_db.__getitem__.side_effect = lambda name: col_map[name]

        u1 = await users.insert_one({"email": "rev1@example.com", "is_active": True})
        u2 = await users.insert_one({"email": "rev2@example.com", "is_active": True})
        await users.insert_one({"email": "inactive@example.com", "is_active": False})

        # Valid assignment works
        r1 = await assign_reviewer_role(fake_db, email="rev1@example.com", role="reviewer_a")
        self.assertEqual(r1["action"], "assign_role")
        self.assertEqual(r1["role"], "reviewer_a")

        # Idempotent same user + same role returns unchanged
        r1_again = await assign_reviewer_role(fake_db, email="REV1@example.com", role="reviewer_a")
        self.assertEqual(r1_again["action"], "unchanged")

        # Duplicate role slot blocked (rev2 cannot take reviewer_a)
        with self.assertRaises(ReviewerAssignmentError) as ctx_dup:
            await assign_reviewer_role(fake_db, email="rev2@example.com", role="reviewer_a")
        self.assertNotIn("rev1@example.com", str(ctx_dup.exception))
        self.assertNotIn("rev2@example.com", str(ctx_dup.exception))

        # Accidental role reassignment blocked (rev1 cannot switch to reviewer_b)
        with self.assertRaises(ReviewerAssignmentError):
            await assign_reviewer_role(fake_db, email="rev1@example.com", role="reviewer_b")

        # Inactive user blocked
        with self.assertRaises(ReviewerAssignmentError):
            await assign_reviewer_role(fake_db, email="inactive@example.com", role="reviewer_b")

        # Missing user blocked
        with self.assertRaises(ReviewerAssignmentError):
            await assign_reviewer_role(fake_db, email="missing@example.com", role="reviewer_b")

        # rev2 can legitimately take reviewer_b
        r2 = await assign_reviewer_role(fake_db, email="rev2@example.com", role="reviewer_b")
        self.assertEqual(r2["action"], "assign_role")
        self.assertEqual(str(u1.inserted_id) != str(u2.inserted_id), True)
