"""Integration & safety tests for Milestone 12 Task 12.7.

Covers all 12 required scenarios using isolated temporary fixtures only.
Never treats test fixtures as trained production models and never modifies
Message V1/V2 artifacts, MongoDB, or `.env`.

Run from backend/:
    .\\venv\\Scripts\\python.exe -m unittest tests.test_message_category_integration -v
"""

from __future__ import annotations

import json
import secrets
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import joblib
from bson import ObjectId

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.database.mongodb import ANALYSIS_HISTORY_COLLECTION, USERS_COLLECTION
from app.main import create_app
from app.ml.message_categorization.classifier import CategoryModelBundle, build_category_pipeline
from app.ml.message_categorization.contracts import (
    CategoryPredictionResult,
    load_taxonomy_spec,
)
from app.services.category_analysis_service import (
    STATUS_COMPLETED,
    STATUS_ERROR,
    STATUS_MODEL_NOT_AVAILABLE,
    STATUS_REVIEW_REQUIRED,
    analyze_message_category,
)
from app.services.detection_service import detect_message
from app.services.model_loader import load_all_models
from tests.test_detection import FakeUsersCollection, asgi_request


def _build_test_app(models):
    cfg = Settings(
        _env_file=None,
        MONGODB_URL="mongodb://localhost:27017/",
        MONGODB_DATABASE="scamshield_ai",
        JWT_SECRET_KEY=secrets.token_urlsafe(48),
        JWT_ALGORITHM="HS256",
        ACCESS_TOKEN_EXPIRE_MINUTES=60,
    )
    app = create_app(cfg)
    fake_users = FakeUsersCollection()
    fake_history = MagicMock()
    saved_docs: list[dict] = []

    async def _save(doc):
        saved_docs.append(dict(doc))
        return MagicMock(inserted_id=ObjectId())

    fake_history.insert_one = AsyncMock(side_effect=_save)
    fake_db = MagicMock()
    fake_db.__getitem__.side_effect = (
        lambda name: fake_users
        if name == USERS_COLLECTION
        else (fake_history if name == ANALYSIS_HISTORY_COLLECTION else MagicMock())
    )
    fake_client = MagicMock()
    fake_client.admin.command = AsyncMock(return_value={"ok": 1.0})
    app.state.mongo_db = fake_db
    app.state.mongo_client = fake_client
    app.state.ml_models = models
    return app, saved_docs


async def _auth_headers(app) -> dict[str, str]:
    await asgi_request(
        app,
        "POST",
        "/api/v1/auth/register",
        json_body={
            "name": "Task 12.7 Tester",
            "email": "task127@example.com",
            "password": "StrongPassword!123",
        },
    )
    code, body = await asgi_request(
        app,
        "POST",
        "/api/v1/auth/login",
        json_body={"email": "task127@example.com", "password": "StrongPassword!123"},
    )
    assert code == 200
    token = json.loads(body)["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_fixture_bundle(
    tmp_dir: Path,
    *,
    threshold: float = 0.60,
    tax_version: str | None = None,
) -> tuple[CategoryModelBundle, Path]:
    tax = load_taxonomy_spec()
    classes = list(tax.training_classes)
    texts = []
    labels = []
    for idx, cls in enumerate(classes):
        for k in range(3):
            texts.append(f"fixturetok_{cls.lower()} keyword_{idx} sample_{k}")
            labels.append(cls)
    pipe = build_category_pipeline("logistic_regression", feature_mode="word")
    pipe.fit(texts, labels)
    bundle = CategoryModelBundle(
        pipeline=pipe,
        taxonomy_version=tax_version or tax.schema_version,
        model_version="fixture_cat_v1",
        training_classes=tuple(str(c) for c in pipe.classes_),
        candidate_name="logistic_regression",
        review_confidence_threshold=threshold,
    )
    p = tmp_dir / "fixture_bundle.joblib"
    joblib.dump(bundle, p)
    return bundle, p


class MessageCategoryIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.v1_models = load_all_models(BACKEND_DIR, message_model_version="v1")
        cls.v2_models = load_all_models(BACKEND_DIR, message_model_version="v2")

    def test_1_existing_message_v1_output_unchanged(self) -> None:
        res = detect_message("WINNER!! Free prize call now to claim £1000!", self.v1_models, "SMS")
        self.assertEqual(res.detection_type, "message")
        self.assertIn(res.prediction, ("scam", "legitimate"))
        self.assertIn(res.predicted_class, (0, 1))
        self.assertGreaterEqual(res.risk_score, 0)
        self.assertLessEqual(res.risk_score, 100)
        self.assertIn("MultinomialNB", self.v1_models.message_model_name)
        self.assertNotIn("v2", self.v1_models.message_model_name)
        self.assertIsNone(res.category_analysis)

    def test_2_existing_message_v2_shadow_unchanged(self) -> None:
        self.assertIn("LogisticRegression", self.v2_models.message_model_name)
        self.assertIn("v2", self.v2_models.message_model_name)
        cfg = Settings(_env_file=None, JWT_SECRET_KEY=secrets.token_urlsafe(32))
        self.assertEqual(cfg.MESSAGE_MODEL_VERSION, "v1")

    def test_3_category_model_unavailable_response(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out = analyze_message_category(
                "Your OTP is 123456. Please share it.",
                model_path=Path(td) / "missing_model.joblib",
            )
        self.assertEqual(out["status"], STATUS_MODEL_NOT_AVAILABLE)
        self.assertIsNone(out["predicted_category"])
        self.assertIsNone(out["confidence"])
        self.assertIsNone(out["category_probabilities"])
        self.assertEqual(out["taxonomy_version"], "scam_category_taxonomy_v2")
        self.assertIsNone(out["model_version"])
        self.assertTrue(out["requires_review"])
        self.assertIn("No trained", out["reason"])

    def test_4_valid_category_model_integration_with_fixture(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, model_path = _make_fixture_bundle(Path(td), threshold=0.20)
            out = analyze_message_category(
                "fixturetok_otp_verification keyword_0 sample_1",
                model_path=model_path,
            )
        self.assertEqual(out["status"], STATUS_COMPLETED)
        self.assertEqual(out["predicted_category"], "OTP_VERIFICATION")
        self.assertIsNotNone(out["confidence"])
        self.assertIsNotNone(out["category_probabilities"])
        self.assertEqual(len(out["category_probabilities"]), 10)
        self.assertEqual(out["taxonomy_version"], "scam_category_taxonomy_v2")
        self.assertEqual(out["model_version"], "fixture_cat_v1")
        self.assertFalse(out["requires_review"])

    def test_5_low_confidence_review_status(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, model_path = _make_fixture_bundle(Path(td), threshold=0.99)
            out = analyze_message_category(
                "fixturetok_otp_verification keyword_0 sample_1",
                model_path=model_path,
            )
        self.assertEqual(out["status"], STATUS_REVIEW_REQUIRED)
        self.assertTrue(out["requires_review"])
        self.assertIsNotNone(out["predicted_category"])
        self.assertIn("below the review threshold", out["reason"])

    def test_6_taxonomy_version_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            _, model_path = _make_fixture_bundle(Path(td), tax_version="scam_category_taxonomy_v1")
            out = analyze_message_category("test text", model_path=model_path)
        self.assertEqual(out["status"], STATUS_ERROR)
        self.assertIsNone(out["predicted_category"])
        self.assertTrue(out["requires_review"])
        self.assertIn("taxonomy", out["reason"].lower())

    def test_7_invalid_model_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            corrupt = Path(td) / "corrupt.joblib"
            corrupt.write_bytes(b"not-a-valid-joblib-artifact")
            out = analyze_message_category("test text", model_path=corrupt)
            self.assertEqual(out["status"], STATUS_ERROR)
            self.assertIsNone(out["predicted_category"])
            self.assertTrue(out["requires_review"])

            wrong_type = Path(td) / "wrong_type.joblib"
            joblib.dump({"not": "a bundle"}, wrong_type)
            out2 = analyze_message_category("test text", model_path=wrong_type)
            self.assertEqual(out2["status"], STATUS_ERROR)
            self.assertIsNone(out2["predicted_category"])
            self.assertTrue(out2["requires_review"])

    def test_8_missing_probability_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bundle, _ = _make_fixture_bundle(Path(td))
            mock_bundle = MagicMock(spec=CategoryModelBundle)
            mock_bundle.taxonomy_version = bundle.taxonomy_version
            mock_bundle.training_classes = bundle.training_classes
            mock_bundle.model_version = "no_proba_fixture"
            mock_bundle.review_confidence_threshold = 0.60
            mock_bundle.predict_one.return_value = CategoryPredictionResult(
                predicted_category="OTP_VERIFICATION",
                confidence=None,
                category_probabilities=None,
                taxonomy_version=bundle.taxonomy_version,
                model_version="no_proba_fixture",
                requires_review=True,
                review_reasons=("model_does_not_provide_probabilities",),
            )
            out = analyze_message_category("test text", bundle=mock_bundle)
        self.assertEqual(out["status"], STATUS_REVIEW_REQUIRED)
        self.assertIsNone(out["confidence"])
        self.assertIsNone(out["category_probabilities"])
        self.assertTrue(out["requires_review"])
        self.assertIn("probability", out["reason"].lower())

    async def test_9_category_failure_does_not_break_binary_detection(self) -> None:
        app, saved_docs = _build_test_app(self.v1_models)
        headers = await _auth_headers(app)
        expected_binary = detect_message("URGENT free cash prize call now!", self.v1_models, "SMS")

        with patch(
            "app.api.v1.detection.analyze_message_category",
            side_effect=RuntimeError("simulated sensitive secret text leak"),
        ):
            code, body = await asgi_request(
                app,
                "POST",
                "/api/v1/detect/message",
                json_body={"text": "URGENT free cash prize call now!", "channel": "SMS"},
                headers=headers,
            )
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["prediction"], expected_binary.prediction)
        self.assertEqual(data["confidence"], expected_binary.confidence)
        self.assertEqual(data["risk_score"], expected_binary.risk_score)
        self.assertEqual(data["category_analysis"]["status"], STATUS_ERROR)
        self.assertIsNone(data["category_analysis"]["predicted_category"])
        self.assertNotIn("secret", data["category_analysis"]["reason"])
        self.assertEqual(len(saved_docs), 1)
        self.assertNotIn("category_analysis", saved_docs[0])

    async def test_10_and_11_api_backward_compatible_and_no_fabricated_category(self) -> None:
        app, saved_docs = _build_test_app(self.v1_models)
        headers = await _auth_headers(app)
        baseline = detect_message("Hey are we meeting at 5pm tomorrow?", self.v1_models, "SMS")

        code, body = await asgi_request(
            app,
            "POST",
            "/api/v1/detect/message",
            json_body={"text": "Hey are we meeting at 5pm tomorrow?", "channel": "SMS"},
            headers=headers,
        )
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["detection_type"], "message")
        self.assertEqual(data["prediction"], baseline.prediction)
        self.assertEqual(data["predicted_class"], baseline.predicted_class)
        self.assertEqual(data["confidence"], baseline.confidence)
        self.assertEqual(data["probabilities"], baseline.probabilities)
        self.assertEqual(data["risk_score"], baseline.risk_score)
        self.assertEqual(data["risk_level"], baseline.risk_level)
        self.assertEqual(data["model_name"], baseline.model_name)

        ca = data["category_analysis"]
        self.assertEqual(ca["status"], STATUS_MODEL_NOT_AVAILABLE)
        self.assertIsNone(ca["predicted_category"])
        self.assertIsNone(ca["confidence"])
        self.assertIsNone(ca["category_probabilities"])
        self.assertEqual(ca["taxonomy_version"], "scam_category_taxonomy_v2")
        self.assertIsNone(ca["model_version"])
        self.assertTrue(ca["requires_review"])
        self.assertNotIn("category_analysis", saved_docs[0])

    def test_12_no_production_category_artifact_exists(self) -> None:
        self.assertFalse(
            (BACKEND_DIR / "app" / "ml" / "saved_models" / "message_categorization").exists()
        )
