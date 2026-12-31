"""Reusable Qdrant persistent local vector database service (Milestone 10, Task 10.8).

Architecture notes:
    - Selected engine: Qdrant (`qdrant-client==1.20.1`, Apache-2.0) in **embedded local
      persistent mode** (`QdrantClient(path=...)`) — zero background server process,
      zero C++ build dependencies, low RAM overhead, native JSON payload metadata
      (supports strings, ints, floats, booleans, lists, and nested dicts natively).
    - Future server migration: swap client init to `QdrantClient(url=...)` with
      identical collection and query APIs.
    - Deterministic point IDs: `chunk_id_to_point_id(chunk_id)` maps Task 10.5 string
      `chunk_id` values to stable UUIDv5 strings while preserving the original
      `chunk_id` inside the point payload.

Scope invariants:
    - Task 10.8 establishes database foundation ONLY (init, collection management,
      validation, stats, health, safe close).
    - Does NOT ingest the 1,388 KB vectors (Task 10.9) or integrate dense search
      into `assistant_service.py` (Task 10.10).
    - Does NOT modify `backend/artifacts/rag_embeddings/` or MongoDB.
"""

from __future__ import annotations

import logging
import re
import threading
import uuid
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from app.core.config import Settings, get_settings

logger = logging.getLogger("scamshield_ai.vector_store")

SupportedDistance = Literal["cosine", "dot", "euclid"]
SCAMSHIELD_POINT_NAMESPACE = uuid.UUID("a4f5e2c1-7b3d-4a8e-9c12-3f6d0b5a1e90")

_DISTANCE_MAP: dict[str, Distance] = {
    "cosine": Distance.COSINE,
    "dot": Distance.DOT,
    "euclid": Distance.EUCLID,
}
_REVERSE_DISTANCE_MAP: dict[Distance, str] = {v: k for k, v in _DISTANCE_MAP.items()}
_COLLECTION_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,127}$")


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class VectorStoreError(Exception):
    """Base error raised by the vector database service."""


class VectorStoreConfigError(VectorStoreError):
    """Raised when vector store or collection configuration is invalid."""


class VectorDimensionMismatchError(VectorStoreError):
    """Raised when a vector or existing collection dimension does not match config."""


class VectorStoreConnectionError(VectorStoreError):
    """Raised when persistent local storage cannot be initialized or accessed."""


# ---------------------------------------------------------------------------
# Centralized Configuration & ID Mapping Helpers
# ---------------------------------------------------------------------------

class VectorStoreConfig(BaseModel):
    """Single validated configuration object driving `VectorStoreService`."""

    model_config = ConfigDict(extra="forbid")

    provider: str = "qdrant_local"
    storage_path: str = Field(..., min_length=1)
    collection_name: str = Field(..., min_length=2, max_length=128)
    dimension: int = Field(..., ge=1, le=8192)
    distance: SupportedDistance = "cosine"

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        clean = value.strip().lower()
        if clean != "qdrant_local":
            raise ValueError(f"Unsupported vector store provider '{clean}'. Expected 'qdrant_local'.")
        return clean

    @field_validator("collection_name")
    @classmethod
    def validate_collection_name(cls, value: str) -> str:
        clean = value.strip()
        if not _COLLECTION_NAME_RE.match(clean):
            raise ValueError(
                "collection_name must be 2–128 chars using letters, digits, '_' or '-', starting with alphanumeric."
            )
        return clean

    @field_validator("distance", mode="before")
    @classmethod
    def normalize_distance(cls, value: object) -> str:
        clean = str(value or "").strip().lower()
        if clean not in _DISTANCE_MAP:
            raise ValueError(f"Unsupported distance metric '{clean}'. Expected one of: {sorted(_DISTANCE_MAP)}.")
        return clean

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> VectorStoreConfig:
        cfg = settings or get_settings()
        return cls(
            provider=cfg.VECTOR_STORE_PROVIDER,
            storage_path=cfg.VECTOR_STORE_PATH,
            collection_name=cfg.VECTOR_STORE_COLLECTION,
            dimension=int(cfg.VECTOR_STORE_DIMENSION),
            distance=cfg.VECTOR_STORE_DISTANCE,  # type: ignore[arg-type]
        )


def chunk_id_to_point_id(chunk_id: str) -> str:
    """Deterministically convert a Task 10.5 `chunk_id` string to a Qdrant UUIDv5 point ID."""
    if not isinstance(chunk_id, str) or not chunk_id.strip():
        raise VectorStoreConfigError("chunk_id must be a non-empty string.")
    return str(uuid.uuid5(SCAMSHIELD_POINT_NAMESPACE, chunk_id.strip()))


def validate_vector(vector: Any, *, expected_dimension: int) -> list[float]:
    """Validate a single dense vector's dimension, finiteness, and float32 compatibility."""
    arr = np.asarray(vector, dtype=np.float32).reshape(-1)
    if arr.shape != (expected_dimension,):
        raise VectorDimensionMismatchError(
            f"Vector dimension mismatch: got {arr.shape[0]}, expected {expected_dimension}."
        )
    if not np.all(np.isfinite(arr)):
        raise VectorDimensionMismatchError("Vector contains NaN or Inf values.")
    return arr.tolist()


# ---------------------------------------------------------------------------
# Reusable Persistent Vector Database Service
# ---------------------------------------------------------------------------

class VectorStoreService:
    """Manages lifecycle, collection configuration, validation, and health for local Qdrant."""

    def __init__(self, config: VectorStoreConfig | None = None) -> None:
        self.config = config or VectorStoreConfig.from_settings()
        self._client: QdrantClient | None = None
        self._lock = threading.Lock()

    @property
    def is_open(self) -> bool:
        return self._client is not None

    @property
    def storage_dir(self) -> Path:
        return Path(self.config.storage_path).resolve()

    def initialize(self) -> QdrantClient:
        """Open (and create if missing) the persistent local Qdrant storage once."""
        if self._client is not None:
            return self._client

        with self._lock:
            if self._client is not None:
                return self._client

            try:
                target_dir = self.storage_dir
                target_dir.mkdir(parents=True, exist_ok=True)
                client = QdrantClient(path=str(target_dir))
                self._client = client
                logger.info(
                    "Initialized Qdrant local vector store path=%s collection=%s dim=%d distance=%s",
                    target_dir,
                    self.config.collection_name,
                    self.config.dimension,
                    self.config.distance,
                )
                return client
            except Exception as exc:
                raise VectorStoreConnectionError(
                    f"Failed to initialize local Qdrant storage ({type(exc).__name__})."
                ) from None

    def _require_client(self) -> QdrantClient:
        return self.initialize()

    def collection_exists(self, collection_name: str | None = None) -> bool:
        name = collection_name or self.config.collection_name
        client = self._require_client()
        return bool(client.collection_exists(name))

    def ensure_collection(
        self,
        collection_name: str | None = None,
        *,
        dimension: int | None = None,
        distance: SupportedDistance | None = None,
    ) -> dict[str, Any]:
        """Create a collection if missing, or retrieve and validate an existing one."""
        name = (collection_name or self.config.collection_name).strip()
        if not _COLLECTION_NAME_RE.match(name):
            raise VectorStoreConfigError(f"Invalid collection name '{name}'.")

        expected_dim = int(dimension if dimension is not None else self.config.dimension)
        expected_dist_key = (distance or self.config.distance).strip().lower()
        if expected_dist_key not in _DISTANCE_MAP:
            raise VectorStoreConfigError(f"Unsupported distance metric '{expected_dist_key}'.")
        expected_dist = _DISTANCE_MAP[expected_dist_key]

        client = self._require_client()
        if not client.collection_exists(name):
            client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=expected_dim, distance=expected_dist),
            )
            logger.info(
                "Created Qdrant collection name=%s dim=%d distance=%s",
                name,
                expected_dim,
                expected_dist_key,
            )
        else:
            info = self.get_collection_info(name)
            if info["dimension"] != expected_dim:
                raise VectorDimensionMismatchError(
                    f"Existing collection '{name}' dimension {info['dimension']} != expected {expected_dim}."
                )
            if info["distance"] != expected_dist_key:
                raise VectorStoreConfigError(
                    f"Existing collection '{name}' distance '{info['distance']}' != expected '{expected_dist_key}'."
                )

        return self.get_collection_info(name)

    def get_collection_info(self, collection_name: str | None = None) -> dict[str, Any]:
        """Inspect actual vector dimension, distance metric, and point counts."""
        name = collection_name or self.config.collection_name
        client = self._require_client()
        if not client.collection_exists(name):
            raise VectorStoreConfigError(f"Collection '{name}' does not exist.")

        info = client.get_collection(name)
        vectors_cfg = info.config.params.vectors
        dim = int(getattr(vectors_cfg, "size", 0))
        raw_dist = getattr(vectors_cfg, "distance", None)
        dist_str = _REVERSE_DISTANCE_MAP.get(raw_dist, str(raw_dist).lower())
        points_count = int(info.points_count or 0)
        return {
            "collection_name": name,
            "dimension": dim,
            "distance": dist_str,
            "points_count": points_count,
            "status": str(info.status),
        }

    def get_collection_stats(self, collection_name: str | None = None) -> dict[str, Any]:
        """Return lightweight statistics safe for diagnostics and health reporting."""
        info = self.get_collection_info(collection_name)
        return {
            "provider": self.config.provider,
            "storage_path": str(self.storage_dir),
            **info,
        }

    def check_health(self) -> dict[str, Any]:
        """Verify local Qdrant client responsiveness without mutating stored data."""
        try:
            client = self._require_client()
            collections = client.get_collections().collections
            return {
                "healthy": True,
                "provider": self.config.provider,
                "mode": "embedded_local",
                "storage_path": str(self.storage_dir),
                "collections": sorted(c.name for c in collections),
                "configured_collection": self.config.collection_name,
                "configured_dimension": self.config.dimension,
                "configured_distance": self.config.distance,
            }
        except Exception as exc:
            return {
                "healthy": False,
                "provider": self.config.provider,
                "mode": "embedded_local",
                "storage_path": str(self.storage_dir),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }

    def close(self) -> None:
        """Close the local Qdrant client cleanly and release file locks."""
        with self._lock:
            if self._client is not None:
                try:
                    self._client.close()
                except Exception as exc:
                    logger.warning("Error closing Qdrant client (%s).", type(exc).__name__)
                finally:
                    self._client = None
                    logger.info("Closed Qdrant local vector store.")

    def __enter__(self) -> VectorStoreService:
        self.initialize()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


# ---------------------------------------------------------------------------
# Cached Service Registry
# ---------------------------------------------------------------------------

_SERVICE_CACHE: dict[tuple[Any, ...], VectorStoreService] = {}
_CACHE_LOCK = threading.Lock()


def get_vector_store_service(
    config: VectorStoreConfig | None = None,
    *,
    settings: Settings | None = None,
) -> VectorStoreService:
    """Return a cached `VectorStoreService` instance for the given configuration."""
    resolved = config or VectorStoreConfig.from_settings(settings)
    key = (
        resolved.provider,
        str(Path(resolved.storage_path).resolve()),
        resolved.collection_name,
        resolved.dimension,
        resolved.distance,
    )
    with _CACHE_LOCK:
        svc = _SERVICE_CACHE.get(key)
        if svc is None:
            svc = VectorStoreService(resolved)
            _SERVICE_CACHE[key] = svc
        return svc
