"""Startup ML model & preprocessing loader for ScamShield AI (Task 6.4).

Loads all three finalized Milestone 5 models, both fitted TF-IDF vectorizers,
and the 16-feature static URL schema ONCE at application startup from paths
resolved relative to `backend/` (independent of current working directory).

Never retrains, refits, or modifies any saved model artifact.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
from fastapi import HTTPException, Request, status

from app.ml.url_detection.feature_extraction import STATIC_FEATURE_COLUMNS

logger = logging.getLogger("scamshield_ai.models")

BACKEND_DIR = Path(__file__).resolve().parents[2]

EMAIL_MODEL_REL = Path("app/ml/saved_models/email/email_phishing_model.joblib")
EMAIL_VECTORIZER_REL = Path("datasets/processed/final/email/email_vectorizer.joblib")
MESSAGE_MODEL_REL = Path("app/ml/saved_models/message/message_scam_model.joblib")
MESSAGE_MODEL_V2_REL = Path("app/ml/saved_models/message/v2/message_scam_model_v2.joblib")
MESSAGE_VECTORIZER_REL = Path("datasets/processed/final/message/message_vectorizer.joblib")
URL_MODEL_REL = Path("app/ml/saved_models/url/url_phishing_model.joblib")
URL_SCHEMA_REL = Path("datasets/processed/final/url/url_feature_columns.json")
VALID_MESSAGE_MODEL_VERSIONS = frozenset({"v1", "v2"})

EXPECTED_EMAIL_FEATURES = 20000
EXPECTED_MESSAGE_FEATURES = 9502
EXPECTED_URL_FEATURES = 16


class ModelLoadError(RuntimeError):
    """Raised when required ML model artifacts are missing or incompatible."""


@dataclass
class LoadedModels:
    """Thread-safe container holding all loaded ML models and preprocessors."""

    email_model: Any
    email_vectorizer: Any
    email_model_name: str
    email_n_features: int

    message_model: Any
    message_vectorizer: Any
    message_model_name: str
    message_n_features: int

    url_model: Any
    url_feature_columns: tuple[str, ...]
    url_model_name: str
    url_n_features: int

    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


def _require_file(path: Path, artifact_key: str) -> Path:
    if not path.is_file():
        logger.error("Required ML artifact missing: %s", artifact_key)
        raise ModelLoadError(f"Required ML artifact '{artifact_key}' is missing.")
    return path


def _validate_binary_model(model: Any, expected_features: int, key: str) -> None:
    actual_features = getattr(model, "n_features_in_", None)
    if actual_features != expected_features:
        logger.error(
            "ML artifact feature mismatch for %s (expected=%d, actual=%s).",
            key,
            expected_features,
            actual_features,
        )
        raise ModelLoadError(f"ML artifact '{key}' has incompatible feature dimensions.")

    classes = getattr(model, "classes_", None)
    if classes is None or [int(c) for c in classes] != [0, 1]:
        logger.error("ML artifact class mismatch for %s.", key)
        raise ModelLoadError(f"ML artifact '{key}' has incompatible class labels.")

    if not hasattr(model, "predict"):
        raise ModelLoadError(f"ML artifact '{key}' does not expose predict().")


def load_all_models(
    backend_dir: Path = BACKEND_DIR,
    *,
    message_model_version: str = "v1",
) -> LoadedModels:
    """Load and validate all three trained models and preprocessing components.

    `message_model_version` defaults strictly to `"v1"` (production baseline).
    Setting `"v2"` loads the isolated shadow candidate from
    `app/ml/saved_models/message/v2/message_scam_model_v2.joblib` without altering V1.
    """
    base = Path(backend_dir).resolve()
    msg_ver = (message_model_version or "v1").strip().lower()
    if msg_ver not in VALID_MESSAGE_MODEL_VERSIONS:
        raise ModelLoadError(
            f"Unsupported message_model_version={message_model_version!r} (expected 'v1' or 'v2')."
        )
    msg_model_rel = MESSAGE_MODEL_V2_REL if msg_ver == "v2" else MESSAGE_MODEL_REL

    email_model_path = _require_file(base / EMAIL_MODEL_REL, "email_model")
    email_vec_path = _require_file(base / EMAIL_VECTORIZER_REL, "email_vectorizer")
    message_model_path = _require_file(base / msg_model_rel, f"message_model_{msg_ver}")
    message_vec_path = _require_file(base / MESSAGE_VECTORIZER_REL, "message_vectorizer")
    url_model_path = _require_file(base / URL_MODEL_REL, "url_model")
    url_schema_path = _require_file(base / URL_SCHEMA_REL, "url_feature_columns")

    try:
        email_model = joblib.load(email_model_path)
        email_vec = joblib.load(email_vec_path)
        message_model = joblib.load(message_model_path)
        message_vec = joblib.load(message_vec_path)
        url_model = joblib.load(url_model_path)
        url_schema_raw = json.loads(url_schema_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        logger.error("Failed to deserialize ML artifact (%s).", type(exc).__name__)
        raise ModelLoadError("Failed to load one or more ML artifacts.") from None

    _validate_binary_model(email_model, EXPECTED_EMAIL_FEATURES, "email_model")
    _validate_binary_model(message_model, EXPECTED_MESSAGE_FEATURES, "message_model")
    _validate_binary_model(url_model, EXPECTED_URL_FEATURES, "url_model")

    email_vocab = getattr(email_vec, "vocabulary_", None)
    if email_vocab is None or len(email_vocab) != EXPECTED_EMAIL_FEATURES:
        raise ModelLoadError("Email vectorizer vocabulary dimension mismatch.")

    message_vocab = getattr(message_vec, "vocabulary_", None)
    if message_vocab is None or len(message_vocab) != EXPECTED_MESSAGE_FEATURES:
        raise ModelLoadError("Message vectorizer vocabulary dimension mismatch.")

    feature_columns = list(url_schema_raw.get("feature_columns", []))
    if len(feature_columns) != EXPECTED_URL_FEATURES or feature_columns != STATIC_FEATURE_COLUMNS:
        raise ModelLoadError("URL feature schema mismatch with static extractor.")

    email_name = f"{type(email_model).__name__} (email_phishing_detection)"
    msg_suffix = "_v2" if msg_ver == "v2" else ""
    message_name = f"{type(message_model).__name__} (message_scam_detection{msg_suffix})"
    url_name = f"{type(url_model).__name__} (url_phishing_detection)"

    logger.info(
        "Loaded 3 ML detection models (email=%d, message=%d, url=%d features).",
        EXPECTED_EMAIL_FEATURES,
        EXPECTED_MESSAGE_FEATURES,
        EXPECTED_URL_FEATURES,
    )

    return LoadedModels(
        email_model=email_model,
        email_vectorizer=email_vec,
        email_model_name=email_name,
        email_n_features=EXPECTED_EMAIL_FEATURES,
        message_model=message_model,
        message_vectorizer=message_vec,
        message_model_name=message_name,
        message_n_features=EXPECTED_MESSAGE_FEATURES,
        url_model=url_model,
        url_feature_columns=tuple(feature_columns),
        url_model_name=url_name,
        url_n_features=EXPECTED_URL_FEATURES,
    )


def get_loaded_models(request: Request) -> LoadedModels:
    """FastAPI dependency returning startup-loaded ML detection models."""
    models = getattr(request.app.state, "ml_models", None)
    if not isinstance(models, LoadedModels):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Detection models are currently unavailable.",
        )
    return models
