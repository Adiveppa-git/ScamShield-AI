"""Unit and optional live integration tests for Task 6.2 MongoDB integration.

Run unit tests (no live MongoDB required):
    cd backend
    .\\venv\\Scripts\\python.exe -m unittest tests/test_database.py -v

Run live integration tests against configured MONGODB_URL:
    $env:MONGODB_URL="mongodb://localhost:27017/"
    $env:MONGODB_DATABASE="scamshield_ai"
    $env:RUN_LIVE_MONGO_TESTS="1"
    .\\venv\\Scripts\\python.exe -m unittest tests/test_database.py -v
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import (
    ANALYSIS_HISTORY_COLLECTION,
    ANNOTATION_AUDIT_COLLECTION,
    ANNOTATION_REVIEWERS_COLLECTION,
    ANNOTATION_SUBMISSIONS_COLLECTION,
    ANNOTATION_TASKS_COLLECTION,
    USERS_COLLECTION,
    DatabaseConnectionError,
    check_database_health,
    close_mongo_client,
    connect_to_mongodb,
    ensure_collections_and_indexes,
    validate_mongo_config,
)
from app.main import create_app


async def asgi_get(app, path: str) -> tuple[int, str]:
    """Execute a minimal HTTP GET request directly against an ASGI app."""
    messages = []
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [(b"host", b"testserver")],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 80),
    }
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    status_code = 0
    body = b""
    for msg in messages:
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
        elif msg["type"] == "http.response.body":
            body += msg.get("body", b"")
    return status_code, body.decode("utf-8", errors="replace")


def build_fake_client(
    *,
    ping_side_effect=None,
    existing_collections: list[str] | None = None,
):
    """Build a lightweight mock mimicking PyMongo's AsyncMongoClient."""
    collections: dict[str, MagicMock] = {}

    def get_collection(name: str) -> MagicMock:
        if name not in collections:
            col = MagicMock()
            col.create_indexes = AsyncMock(
                side_effect=lambda indexes: [idx.document["name"] for idx in indexes]
            )
            collections[name] = col
        return collections[name]

    fake_db = MagicMock()
    fake_db.list_collection_names = AsyncMock(return_value=list(existing_collections or []))
    fake_db.create_collection = AsyncMock()
    fake_db.__getitem__.side_effect = get_collection

    fake_admin = MagicMock()
    if ping_side_effect is not None:
        fake_admin.command = AsyncMock(side_effect=ping_side_effect)
    else:
        fake_admin.command = AsyncMock(return_value={"ok": 1.0})

    fake_client = MagicMock()
    fake_client.admin = fake_admin
    fake_client.aconnect = AsyncMock()
    fake_client.close = AsyncMock()
    fake_client.__getitem__.side_effect = lambda db_name: fake_db
    return fake_client, fake_db, collections


class MongoDBUnitTests(unittest.IsolatedAsyncioTestCase):
    """Unit tests using controlled mocks (no live MongoDB server required)."""

    def test_mongodb_config_parsing(self):
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="  mongodb://localhost:27017/  ",
            MONGODB_DATABASE="  scamshield_ai  ",
            MONGODB_SERVER_SELECTION_TIMEOUT_MS=3000,
        )
        self.assertEqual(cfg.MONGODB_URL, "mongodb://localhost:27017/")
        self.assertEqual(cfg.MONGODB_DATABASE, "scamshield_ai")
        self.assertEqual(cfg.MONGODB_SERVER_SELECTION_TIMEOUT_MS, 3000)

    def test_missing_and_invalid_configuration_handling(self):
        # Missing URL
        with self.assertRaises(DatabaseConnectionError) as ctx:
            validate_mongo_config("", "scamshield_ai")
        self.assertIn("MONGODB_URL", str(ctx.exception))

        # Bad scheme — secret must NEVER appear in exception text
        secret_uri = "http://user:SuperSecretPass123@cluster.example.net/"
        with self.assertRaises(DatabaseConnectionError) as ctx:
            validate_mongo_config(secret_uri, "scamshield_ai")
        self.assertNotIn("SuperSecretPass123", str(ctx.exception))
        self.assertNotIn("cluster.example.net", str(ctx.exception))

        # Empty or invalid database name
        with self.assertRaises(DatabaseConnectionError):
            validate_mongo_config("mongodb://localhost:27017/", "")
        with self.assertRaises(DatabaseConnectionError):
            validate_mongo_config("mongodb://localhost:27017/", "bad.db/name")

        # Out-of-range timeout
        with self.assertRaises(ValueError):
            Settings(_env_file=None, MONGODB_SERVER_SELECTION_TIMEOUT_MS=10)

    async def test_successful_connection_and_database_selection(self):
        fake_client, fake_db, _ = build_fake_client()
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://user:HiddenPwd@localhost:27017/",
            MONGODB_DATABASE="scamshield_ai",
        )
        with patch("app.database.mongodb.create_mongo_client", return_value=fake_client):
            client, db = await connect_to_mongodb(cfg)

        self.assertIs(client, fake_client)
        self.assertIs(db, fake_db)
        fake_client.aconnect.assert_awaited_once()
        fake_client.admin.command.assert_awaited_once_with("ping")
        fake_client.__getitem__.assert_called_once_with("scamshield_ai")

    async def test_failed_connection_closes_client_without_leaking_credentials(self):
        fake_client, _, _ = build_fake_client(
            ping_side_effect=ServerSelectionTimeoutError("mongodb://admin:TopSecret@host:27017")
        )
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://admin:TopSecret@host:27017/",
            MONGODB_DATABASE="scamshield_ai",
        )
        with patch("app.database.mongodb.create_mongo_client", return_value=fake_client):
            with self.assertRaises(DatabaseConnectionError) as ctx:
                await connect_to_mongodb(cfg)

        self.assertNotIn("TopSecret", str(ctx.exception))
        self.assertNotIn("admin", str(ctx.exception))
        fake_client.close.assert_awaited_once()

    async def test_collection_and_index_initialization_fresh_and_idempotent(self):
        expected_collections = {
            USERS_COLLECTION,
            ANALYSIS_HISTORY_COLLECTION,
            ANNOTATION_REVIEWERS_COLLECTION,
            ANNOTATION_TASKS_COLLECTION,
            ANNOTATION_SUBMISSIONS_COLLECTION,
            ANNOTATION_AUDIT_COLLECTION,
        }
        # Fresh database (no collections exist yet)
        _, fresh_db, fresh_cols = build_fake_client(existing_collections=[])
        created = await ensure_collections_and_indexes(fresh_db)
        self.assertEqual(
            {call.args[0] for call in fresh_db.create_collection.await_args_list},
            expected_collections,
        )
        self.assertEqual(
            set(created[USERS_COLLECTION]),
            {"uq_users_email", "idx_users_created_at", "uq_users_account_reference_id"},
        )
        self.assertEqual(
            set(created[ANALYSIS_HISTORY_COLLECTION]),
            {
                "idx_history_user_id",
                "idx_history_created_at_desc",
                "idx_history_user_created_desc",
            },
        )
        self.assertEqual(
            set(created[ANNOTATION_REVIEWERS_COLLECTION]),
            {"uq_ann_reviewers_user_id", "idx_ann_reviewers_role"},
        )
        self.assertEqual(
            set(created[ANNOTATION_TASKS_COLLECTION]),
            {
                "uq_ann_tasks_record_id",
                "idx_ann_tasks_batch_id",
                "idx_ann_tasks_status",
                "idx_ann_tasks_source_order",
                "idx_ann_tasks_shuffled_order",
            },
        )
        self.assertEqual(
            set(created[ANNOTATION_SUBMISSIONS_COLLECTION]),
            {"uq_ann_sub_record_role", "uq_ann_sub_record_user", "idx_ann_sub_user_id"},
        )
        self.assertEqual(
            set(created[ANNOTATION_AUDIT_COLLECTION]),
            {"idx_ann_audit_rec_ts"},
        )

        # Verify users.email index is unique & ascending
        user_indexes = fresh_cols[USERS_COLLECTION].create_indexes.await_args.args[0]
        email_idx = next(i for i in user_indexes if i.document["name"] == "uq_users_email")
        self.assertTrue(email_idx.document.get("unique"))
        self.assertEqual(list(email_idx.document["key"].items()), [("email", ASCENDING)])

        # Verify users.account_reference_id index is unique & sparse
        ref_idx = next(
            i for i in user_indexes if i.document["name"] == "uq_users_account_reference_id"
        )
        self.assertTrue(ref_idx.document.get("unique"))
        self.assertTrue(ref_idx.document.get("sparse"))
        self.assertEqual(
            list(ref_idx.document["key"].items()), [("account_reference_id", ASCENDING)]
        )

        # Verify analysis_history compound index direction
        hist_indexes = fresh_cols[ANALYSIS_HISTORY_COLLECTION].create_indexes.await_args.args[0]
        compound = next(
            i for i in hist_indexes if i.document["name"] == "idx_history_user_created_desc"
        )
        self.assertEqual(
            list(compound.document["key"].items()),
            [("user_id", ASCENDING), ("created_at", DESCENDING)],
        )

        # Verify annotation_submissions enforces unique (record_id, reviewer_role)
        # and unique (record_id, reviewer_user_id) for independence & duplicate protection
        sub_indexes = fresh_cols[ANNOTATION_SUBMISSIONS_COLLECTION].create_indexes.await_args.args[0]
        sub_role_idx = next(i for i in sub_indexes if i.document["name"] == "uq_ann_sub_record_role")
        sub_user_idx = next(i for i in sub_indexes if i.document["name"] == "uq_ann_sub_record_user")
        self.assertTrue(sub_role_idx.document.get("unique"))
        self.assertEqual(
            list(sub_role_idx.document["key"].items()),
            [("record_id", ASCENDING), ("reviewer_role", ASCENDING)],
        )
        self.assertTrue(sub_user_idx.document.get("unique"))
        self.assertEqual(
            list(sub_user_idx.document["key"].items()),
            [("record_id", ASCENDING), ("reviewer_user_id", ASCENDING)],
        )

        # Existing collections — create_collection must NOT be called again
        _, existing_db, _ = build_fake_client(
            existing_collections=sorted(expected_collections)
        )
        await ensure_collections_and_indexes(existing_db)
        existing_db.create_collection.assert_not_awaited()

    async def test_graceful_client_shutdown(self):
        fake_client, _, _ = build_fake_client()
        await close_mongo_client(fake_client)
        fake_client.close.assert_awaited_once()
        # Safe no-op on None
        await close_mongo_client(None)

    async def test_health_endpoint_independent_of_mongodb(self):
        app = create_app(Settings(_env_file=None, MONGODB_URL=""))
        code, body = await asgi_get(app, "/health")
        self.assertEqual(code, 200)
        self.assertEqual(
            json.loads(body),
            {"status": "healthy", "application": "ScamShield AI", "version": "0.1.0"},
        )

    async def test_database_health_endpoint_statuses_and_no_leak(self):
        app = create_app(
            Settings(
                _env_file=None,
                MONGODB_URL="mongodb://user:LeakCheck999@secret-host:27017/",
                MONGODB_DATABASE="scamshield_ai",
            )
        )

        # Uninitialized client -> 503
        code_none, body_none = await asgi_get(app, "/health/database")
        self.assertEqual(code_none, 503)
        self.assertEqual(json.loads(body_none)["status"], "unavailable")
        self.assertNotIn("LeakCheck999", body_none)
        self.assertNotIn("secret-host", body_none)

        # Healthy ping -> 200
        ok_client, _, _ = build_fake_client()
        app.state.mongo_client = ok_client
        code_ok, body_ok = await asgi_get(app, "/health/database")
        self.assertEqual(code_ok, 200)
        self.assertEqual(json.loads(body_ok), {"status": "healthy", "database": "connected"})

        # Failing ping -> 503 without leaking error details
        bad_client, _, _ = build_fake_client(
            ping_side_effect=ConnectionFailure("mongodb://user:LeakCheck999@secret-host:27017")
        )
        app.state.mongo_client = bad_client
        code_bad, body_bad = await asgi_get(app, "/health/database")
        self.assertEqual(code_bad, 503)
        self.assertEqual(json.loads(body_bad)["status"], "unavailable")
        self.assertNotIn("LeakCheck999", body_bad)
        self.assertNotIn("secret-host", body_bad)

    async def test_lifespan_attaches_and_cleans_up_state(self):
        fake_client, fake_db, _ = build_fake_client()
        cfg = Settings(
            _env_file=None,
            MONGODB_URL="mongodb://localhost:27017/",
            MONGODB_DATABASE="scamshield_ai",
        )
        app = create_app(cfg)
        with (
            patch("app.main.connect_to_mongodb", AsyncMock(return_value=(fake_client, fake_db))),
            patch("app.main.ensure_collections_and_indexes", AsyncMock()) as mock_ensure,
            patch(
                "app.main.backfill_missing_account_reference_ids",
                AsyncMock(return_value=0),
            ) as mock_backfill,
        ):
            async with app.router.lifespan_context(app):
                self.assertIs(app.state.mongo_client, fake_client)
                self.assertIs(app.state.mongo_db, fake_db)
                mock_ensure.assert_awaited_once_with(fake_db)
                mock_backfill.assert_awaited_once_with(fake_db)

        fake_client.close.assert_awaited_once()
        self.assertIsNone(app.state.mongo_client)
        self.assertIsNone(app.state.mongo_db)

    async def test_lifespan_fails_clearly_when_mongodb_missing(self):
        app = create_app(Settings(_env_file=None, MONGODB_URL=""))
        with self.assertRaises(DatabaseConnectionError):
            async with app.router.lifespan_context(app):
                pass
        self.assertIsNone(app.state.mongo_client)
        self.assertIsNone(app.state.mongo_db)

    def test_openapi_does_not_expose_credentials_or_connection_urls(self):
        secret = "mongodb://unit_user:NeverInOpenAPI@cluster.local:27017/"
        app = create_app(Settings(_env_file=None, MONGODB_URL=secret))
        spec_text = json.dumps(app.openapi())
        self.assertIn("/health", spec_text)
        self.assertIn("/health/database", spec_text)
        self.assertNotIn("NeverInOpenAPI", spec_text)
        self.assertNotIn("unit_user", spec_text)
        self.assertNotIn("cluster.local", spec_text)


@unittest.skipUnless(
    os.environ.get("RUN_LIVE_MONGO_TESTS") == "1",
    "Live MongoDB integration tests skipped (set RUN_LIVE_MONGO_TESTS=1 to run).",
)
class LiveMongoDBIntegrationTests(unittest.IsolatedAsyncioTestCase):
    """Live integration tests executed against the configured MongoDB deployment."""

    async def test_live_connect_indexes_health_and_shutdown(self):
        cfg = Settings()
        app = create_app(cfg)
        async with app.router.lifespan_context(app):
            self.assertIsNotNone(app.state.mongo_client)
            self.assertIsNotNone(app.state.mongo_db)
            self.assertEqual(app.state.mongo_db.name, cfg.MONGODB_DATABASE)

            # Live ping & /health/database
            self.assertTrue(await check_database_health(app.state.mongo_client))
            code_db, body_db = await asgi_get(app, "/health/database")
            self.assertEqual(code_db, 200)
            self.assertEqual(json.loads(body_db), {"status": "healthy", "database": "connected"})

            # Live /health remains operational
            code_h, body_h = await asgi_get(app, "/health")
            self.assertEqual(code_h, 200)
            self.assertEqual(json.loads(body_h)["status"], "healthy")

            # Verify collections exist
            collections = set(await app.state.mongo_db.list_collection_names())
            self.assertIn(USERS_COLLECTION, collections)
            self.assertIn(ANALYSIS_HISTORY_COLLECTION, collections)

            # Verify users indexes
            user_idx_info = await app.state.mongo_db[USERS_COLLECTION].index_information()
            self.assertIn("uq_users_email", user_idx_info)
            self.assertTrue(user_idx_info["uq_users_email"].get("unique"))
            self.assertIn("idx_users_created_at", user_idx_info)
            self.assertIn("uq_users_account_reference_id", user_idx_info)
            self.assertTrue(user_idx_info["uq_users_account_reference_id"].get("unique"))
            self.assertTrue(user_idx_info["uq_users_account_reference_id"].get("sparse"))

            # Verify analysis_history indexes
            hist_idx_info = await app.state.mongo_db[ANALYSIS_HISTORY_COLLECTION].index_information()
            self.assertIn("idx_history_user_id", hist_idx_info)
            self.assertIn("idx_history_created_at_desc", hist_idx_info)
            self.assertIn("idx_history_user_created_desc", hist_idx_info)

        self.assertIsNone(app.state.mongo_client)
        self.assertIsNone(app.state.mongo_db)


if __name__ == "__main__":
    unittest.main()
