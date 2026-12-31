"""Regression & integrity tests for Workstream 1: Message Detection Model V2.

Verifies:
  - V2 artifacts exist separately under `saved_models/message/v2/` with valid SHA-256 manifest.
  - V1 model & vectorizer SHA-256 hashes remain completely unchanged.
  - Production default (`MESSAGE_MODEL_VERSION="v1"`) loads V1 verbatim.
  - Explicit opt-in (`message_model_version="v2"`) loads V2 cleanly with 9,502 features and [0, 1] classes.
  - V2 predictions are deterministic, finite, and sum to 1.0 ± 1e-4.
  - Invalid version flag fails safely with ModelLoadError.
  - Independent modern scam canary set has zero exact/near-duplicate leakage.
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

import joblib
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.services.detection_service import detect_message
from app.services.model_loader import ModelLoadError, load_all_models

V1_MODEL_SHA256 = "A0A639C1B61332B37EB5753E81A8E39D16C971623DFBA0E4C301B415CF3D8CF9"
V1_VEC_SHA256 = "622714C479BA70FA9AF37684E90E7DF78E637EF0C915F4B04A26338FD3663EFA"
V2_DIR = BACKEND_DIR / "app/ml/saved_models/message/v2"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


class MessageModelV2Tests(unittest.TestCase):
    def test_01_v1_artifacts_unchanged_and_default_is_v1(self) -> None:
        settings = Settings(_env_file=None, JWT_SECRET_KEY="x" * 40)
        self.assertEqual(settings.MESSAGE_MODEL_VERSION, "v1")
        self.assertEqual(_sha256(BACKEND_DIR / "app/ml/saved_models/message/message_scam_model.joblib"), V1_MODEL_SHA256)
        self.assertEqual(_sha256(BACKEND_DIR / "datasets/processed/final/message/message_vectorizer.joblib"), V1_VEC_SHA256)

        models_v1 = load_all_models(BACKEND_DIR)
        self.assertEqual(models_v1.message_n_features, 9502)
        self.assertIn("MultinomialNB", models_v1.message_model_name)
        self.assertNotIn("_v2", models_v1.message_model_name)

    def test_02_v2_manifest_integrity_and_separate_storage(self) -> None:
        manifest_path = V2_DIR / "message_model_manifest_v2.json"
        self.assertTrue(manifest_path.is_file())
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "v2")
        self.assertTrue(manifest["v1_model_sha256_unchanged"])
        self.assertTrue(manifest["v1_vectorizer_sha256_unchanged"])
        self.assertEqual(_sha256(V2_DIR / manifest["model_file"]), manifest["model_sha256"])
        self.assertEqual(_sha256(V2_DIR / manifest["metadata_file"]), manifest["metadata_sha256"])
        self.assertEqual(_sha256(V2_DIR / manifest["evaluation_file"]), manifest["evaluation_sha256"])
        self.assertEqual(manifest["reused_vectorizer_sha256"], V1_VEC_SHA256)

    def test_03_v2_shadow_load_and_inference_invariants(self) -> None:
        models_v2 = load_all_models(BACKEND_DIR, message_model_version="v2")
        self.assertEqual(models_v2.message_n_features, 9502)
        self.assertIn("message_scam_detection_v2", models_v2.message_model_name)
        self.assertEqual([int(c) for c in models_v2.message_model.classes_], [0, 1])

        scam_txt = "CONGRATS! You won a free £1000 cash prize! Call now to claim your reward."
        benign_txt = "Hey, are we still meeting at the library at 3 PM for study group?"

        r1 = detect_message(scam_txt, models_v2, channel="SMS")
        r2 = detect_message(scam_txt, models_v2, channel="SMS")
        rb = detect_message(benign_txt, models_v2, channel="WhatsApp")

        # Determinism & probability invariants
        self.assertEqual(r1.prediction, r2.prediction)
        self.assertEqual(r1.model_confidence, r2.model_confidence)
        for resp in (r1, rb):
            self.assertIsNotNone(resp.probabilities)
            self.assertAlmostEqual(sum(resp.probabilities.values()), 1.0, places=4)
            self.assertTrue(0.0 <= resp.model_confidence <= 1.0)
            self.assertTrue(0 <= resp.risk_score <= 100)
            self.assertIn(resp.risk_level, {"Low", "Medium", "High"})
            self.assertNotEqual(resp.risk_score, round(resp.model_confidence * 100))

        self.assertEqual(r1.prediction, "scam")
        self.assertEqual(rb.prediction, "legitimate")

    def test_04_invalid_message_model_version_fails_safely(self) -> None:
        with self.assertRaises(ModelLoadError):
            load_all_models(BACKEND_DIR, message_model_version="v99")

    def test_05_canary_leakage_report_clean(self) -> None:
        eval_data = json.loads((V2_DIR / "message_model_evaluation_v2.json").read_text(encoding="utf-8"))
        leak = eval_data["canary_leakage_check"]
        self.assertEqual(leak["canary_rows"], 200)
        self.assertEqual(leak["exact_normalized_overlaps"], 0)
        self.assertEqual(leak["jaccard_ge_085_near_dups"], 0)
        self.assertTrue(leak["leakage_free"])

    def test_06_v2_does_not_affect_email_or_url_v1_models(self) -> None:
        m_v1 = load_all_models(BACKEND_DIR, message_model_version="v1")
        m_v2 = load_all_models(BACKEND_DIR, message_model_version="v2")
        self.assertEqual(m_v1.email_model_name, m_v2.email_model_name)
        self.assertEqual(m_v1.url_model_name, m_v2.url_model_name)
        self.assertEqual(m_v1.url_feature_columns, m_v2.url_feature_columns)


if __name__ == "__main__":
    unittest.main()
