"""Reusable CPU-friendly dense-text embedding service for ScamShield AI (Task 10.6).

Runtime & model (centralized in `app.core.config.Settings`):
    - Runtime: `fastembed` (ONNX Runtime CPU — zero PyTorch overhead).
    - Default model: `BAAI/bge-small-en-v1.5` (`Qdrant/bge-small-en-v1.5-onnx-Q`).
    - Pinned revision: `aa8f8b060edb00e03bfdd08813a2949946c8ba55`.
    - Dimension: 384 (float32), max input tokens: 512, license: MIT.

Scope invariants:
    - Does NOT modify Task 10.4 ingestion or Task 10.5 chunking logic.
    - Does NOT persist KB embeddings (Task 10.7), configure a vector DB
      (Tasks 10.8–10.9), or replace existing TF-IDF / BM25 / RRF retrieval (Task 10.10).
    - Loads the model lazily once per unique configuration (thread-safe cache).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Sequence
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import Settings, get_settings
from app.services.document_chunking import ChunkRecord

logger = logging.getLogger("scamshield_ai.embeddings")

SupportedDevice = Literal["cpu"]


# ---------------------------------------------------------------------------
# Typed Exceptions
# ---------------------------------------------------------------------------

class EmbeddingError(Exception):
    """Base error raised by the dense embedding service."""


class EmbeddingValidationError(EmbeddingError):
    """Raised when input text, chunk, or configuration values are invalid."""


class EmbeddingModelLoadError(EmbeddingError):
    """Raised when the configured embedding model cannot be loaded or verified."""


class EmbeddingInferenceError(EmbeddingError):
    """Raised when embedding inference fails or produces invalid vectors."""


# ---------------------------------------------------------------------------
# Centralized Configuration Model
# ---------------------------------------------------------------------------

class EmbeddingConfig(BaseModel):
    """Single validated configuration object driving `EmbeddingService`."""

    model_config = ConfigDict(extra="forbid")

    model_name: str = Field(..., min_length=2)
    model_repo: str | None = None
    model_revision: str | None = None
    device: str = Field(default="cpu")
    dimension: int = Field(..., ge=1, le=8192)
    batch_size: int = Field(default=16, ge=1, le=512)
    normalize: bool = True
    cache_dir: str | None = None

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> EmbeddingConfig:
        cfg = settings or get_settings()
        return cls(
            model_name=cfg.EMBEDDING_MODEL_NAME.strip(),
            model_repo=cfg.EMBEDDING_MODEL_REPO.strip() or None,
            model_revision=cfg.EMBEDDING_MODEL_REVISION.strip() or None,
            device=(cfg.EMBEDDING_DEVICE or "cpu").strip().lower(),
            dimension=int(cfg.EMBEDDING_DIMENSION),
            batch_size=int(cfg.EMBEDDING_BATCH_SIZE),
            normalize=bool(cfg.EMBEDDING_NORMALIZE),
            cache_dir=cfg.EMBEDDING_CACHE_DIR.strip() or None,
        )


# ---------------------------------------------------------------------------
# Validation & Vector Helpers
# ---------------------------------------------------------------------------

def _validate_text(text: object, *, label: str = "text") -> str:
    if not isinstance(text, str):
        raise EmbeddingValidationError(f"{label} must be a string.")
    if "\x00" in text:
        raise EmbeddingValidationError(f"{label} contains invalid null characters.")
    cleaned = text.strip()
    if not cleaned:
        raise EmbeddingValidationError(f"{label} must not be empty or whitespace-only.")
    return cleaned


def _validate_and_normalize_vector(
    raw_vec: Any,
    *,
    expected_dim: int,
    normalize: bool,
) -> np.ndarray:
    vec = np.asarray(raw_vec, dtype=np.float32).reshape(-1)
    if vec.shape != (expected_dim,):
        raise EmbeddingInferenceError(
            f"Unexpected embedding dimension {vec.shape[0]} (expected {expected_dim})."
        )
    if not np.all(np.isfinite(vec)):
        raise EmbeddingInferenceError("Embedding vector contains non-finite values (NaN/Inf).")
    if normalize:
        norm = float(np.linalg.norm(vec))
        if norm <= 0.0 or not np.isfinite(norm):
            raise EmbeddingInferenceError("Cannot normalize zero-norm or invalid embedding vector.")
        vec = vec / norm
    return vec.astype(np.float32, copy=False)


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """Compute cosine similarity between two equal-length finite dense vectors."""
    a = np.asarray(vec_a, dtype=np.float32).reshape(-1)
    b = np.asarray(vec_b, dtype=np.float32).reshape(-1)
    if a.shape != b.shape or a.size == 0:
        raise EmbeddingValidationError("Vectors must be non-empty and share the same shape.")
    if not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
        raise EmbeddingValidationError("Vectors must contain only finite numerical values.")
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 0.0:
        raise EmbeddingValidationError("Cannot compute cosine similarity with a zero-norm vector.")
    return float(np.dot(a, b) / denom)


# ---------------------------------------------------------------------------
# Reusable Embedding Service
# ---------------------------------------------------------------------------

class EmbeddingService:
    """Thread-safe, lazy-loaded dense embedding service backed by FastEmbed (ONNX CPU)."""

    def __init__(self, config: EmbeddingConfig | None = None) -> None:
        self.config = config or EmbeddingConfig.from_settings()
        if self.config.device != "cpu":
            raise EmbeddingValidationError(
                f"Unsupported device '{self.config.device}'. This deployment is configured for 'cpu' only."
            )
        self._model: Any | None = None
        self._lock = threading.Lock()
        self._load_time_ms: float | None = None
        self._resolved_model_path: str | None = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def load_time_ms(self) -> float | None:
        return self._load_time_ms

    def _resolve_pinned_snapshot(self) -> str | None:
        """Download/resolve the exact pinned HuggingFace revision when configured."""
        if not (self.config.model_repo and self.config.model_revision):
            return None
        try:
            from huggingface_hub import snapshot_download
        except ImportError as exc:  # pragma: no cover
            raise EmbeddingModelLoadError("huggingface_hub is required to resolve pinned revisions.") from exc

        try:
            path = snapshot_download(
                repo_id=self.config.model_repo,
                revision=self.config.model_revision,
                cache_dir=self.config.cache_dir,
            )
            return str(path)
        except Exception as exc:
            logger.warning(
                "Pinned snapshot download failed repo=%s rev=%s err=%s",
                self.config.model_repo,
                self.config.model_revision,
                type(exc).__name__,
            )
            raise EmbeddingModelLoadError(
                f"Failed to download/resolve embedding model '{self.config.model_repo}' "
                f"at revision '{self.config.model_revision}' ({type(exc).__name__})."
            ) from None

    def load_model(self) -> Any:
        """Lazily load and cache the ONNX embedding model exactly once (thread-safe)."""
        if self._model is not None:
            return self._model

        with self._lock:
            if self._model is not None:
                return self._model

            t0 = time.perf_counter()
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:
                raise EmbeddingModelLoadError(
                    "The 'fastembed' package is not installed. Install fastembed to enable dense embeddings."
                ) from exc

            try:
                snapshot_path = self._resolve_pinned_snapshot()
                kwargs: dict[str, Any] = {
                    "model_name": self.config.model_name,
                    "providers": ["CPUExecutionProvider"],
                    "cuda": False,
                }
                if self.config.cache_dir:
                    kwargs["cache_dir"] = self.config.cache_dir
                if snapshot_path:
                    kwargs["specific_model_path"] = snapshot_path

                model = TextEmbedding(**kwargs)
                self._resolved_model_path = snapshot_path
                self._model = model
                self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                logger.info(
                    "Loaded dense embedding model=%s rev=%s dim=%d device=%s load_ms=%.2f",
                    self.config.model_name,
                    self.config.model_revision or "default",
                    self.config.dimension,
                    self.config.device,
                    self._load_time_ms,
                )
                return self._model
            except EmbeddingModelLoadError:
                raise
            except Exception as exc:
                raise EmbeddingModelLoadError(
                    f"Failed to initialize embedding model '{self.config.model_name}' ({type(exc).__name__})."
                ) from None

    def embed_query(self, query: str) -> np.ndarray:
        """Embed a single search query into a 1D float32 dense vector."""
        cleaned = _validate_text(query, label="query")
        model = self.load_model()
        try:
            vectors = list(model.query_embed(cleaned))
        except Exception as exc:
            raise EmbeddingInferenceError(
                f"Query embedding inference failed ({type(exc).__name__})."
            ) from None
        if len(vectors) != 1:
            raise EmbeddingInferenceError(
                f"Expected 1 query embedding vector, received {len(vectors)}."
            )
        return _validate_and_normalize_vector(
            vectors[0],
            expected_dim=self.config.dimension,
            normalize=self.config.normalize,
        )

    def embed_document(self, text: str) -> np.ndarray:
        """Embed a single document/passage text into a 1D float32 dense vector."""
        return self.embed_documents([text])[0]

    def embed_documents(
        self,
        texts: Sequence[str],
        *,
        batch_size: int | None = None,
    ) -> np.ndarray:
        """Embed a batch of document texts into a 2D float32 array of shape `(N, dim)`."""
        if not isinstance(texts, Sequence) or isinstance(texts, (str, bytes)):
            raise EmbeddingValidationError("texts must be a non-empty sequence of strings.")
        if len(texts) == 0:
            raise EmbeddingValidationError("texts sequence must not be empty.")

        cleaned_texts = [_validate_text(t, label=f"texts[{idx}]") for idx, t in enumerate(texts)]
        effective_batch = int(batch_size or self.config.batch_size)
        if effective_batch < 1:
            raise EmbeddingValidationError("batch_size must be a positive integer.")

        model = self.load_model()
        try:
            raw_vectors = list(model.embed(cleaned_texts, batch_size=effective_batch))
        except Exception as exc:
            raise EmbeddingInferenceError(
                f"Batch document embedding inference failed ({type(exc).__name__})."
            ) from None

        if len(raw_vectors) != len(cleaned_texts):
            raise EmbeddingInferenceError(
                f"Embedding count mismatch: sent {len(cleaned_texts)}, received {len(raw_vectors)}."
            )

        normalized = [
            _validate_and_normalize_vector(
                vec,
                expected_dim=self.config.dimension,
                normalize=self.config.normalize,
            )
            for vec in raw_vectors
        ]
        return np.vstack(normalized).astype(np.float32, copy=False)

    def embed_chunk(self, chunk: ChunkRecord) -> np.ndarray:
        """Embed a single Task 10.5 `ChunkRecord`."""
        if not isinstance(chunk, ChunkRecord):
            raise EmbeddingValidationError("Expected a ChunkRecord instance.")
        return self.embed_document(chunk.chunk_text)

    def embed_chunks(
        self,
        chunks: Sequence[ChunkRecord],
        *,
        batch_size: int | None = None,
    ) -> np.ndarray:
        """Batch-embed Task 10.5 `ChunkRecord`s (ready for Task 10.7)."""
        if not chunks:
            raise EmbeddingValidationError("chunks sequence must not be empty.")
        for idx, chk in enumerate(chunks):
            if not isinstance(chk, ChunkRecord):
                raise EmbeddingValidationError(f"chunks[{idx}] must be a ChunkRecord instance.")
        return self.embed_documents([c.chunk_text for c in chunks], batch_size=batch_size)

    def get_model_info(self) -> dict[str, Any]:
        """Return safe runtime configuration and load status metadata."""
        return {
            "model_name": self.config.model_name,
            "model_repo": self.config.model_repo,
            "model_revision": self.config.model_revision,
            "device": self.config.device,
            "dimension": self.config.dimension,
            "batch_size": self.config.batch_size,
            "normalize": self.config.normalize,
            "loaded": self.is_loaded,
            "load_time_ms": self._load_time_ms,
        }


# ---------------------------------------------------------------------------
# Cached Service Registry (Avoids Repeated Model Loads)
# ---------------------------------------------------------------------------

_SERVICE_CACHE: dict[tuple[Any, ...], EmbeddingService] = {}
_CACHE_LOCK = threading.Lock()


def get_embedding_service(
    config: EmbeddingConfig | None = None,
    *,
    settings: Settings | None = None,
) -> EmbeddingService:
    """Return a cached `EmbeddingService` instance for the given configuration."""
    resolved = config or EmbeddingConfig.from_settings(settings)
    key = (
        resolved.model_name,
        resolved.model_repo,
        resolved.model_revision,
        resolved.device,
        resolved.dimension,
        resolved.batch_size,
        resolved.normalize,
        resolved.cache_dir,
    )
    with _CACHE_LOCK:
        svc = _SERVICE_CACHE.get(key)
        if svc is None:
            svc = EmbeddingService(resolved)
            _SERVICE_CACHE[key] = svc
        return svc
