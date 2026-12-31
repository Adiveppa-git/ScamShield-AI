"""Idempotent batch storage pipeline importing Task 10.7 artifacts into Qdrant (Task 10.9).

Reuses completed Task 10.7–10.8 services without duplicating logic:
    - Task 10.7: `GenerationManifest`, `verify_embedding_artifacts()`
    - Task 10.8: `VectorStoreService`, `chunk_id_to_point_id()`, `validate_vector()`

Safety guarantees:
    - Verifies SHA-256 checksums, counts, dims, dtype, finiteness, and uniqueness
      BEFORE writing any point to Qdrant.
    - Uses `np.load(..., mmap_mode="r")` to avoid unnecessary full-matrix copies.
    - Preserves full native JSON metadata (lists, nested dicts, `None` fields).
    - Deterministic UUIDv5 point IDs guarantee idempotent, duplicate-free upserts.
    - Detects incompatible collection config or conflicting `model_revision` /
      `generation_id` and aborts instead of silently mixing embeddings.
    - Never modifies Task 10.7's `vectors.npy`, `chunks_metadata.jsonl`, or `manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from qdrant_client.models import FieldCondition, Filter, MatchValue, PointStruct

from app.core.config import Settings, get_settings
from app.services.embedding_pipeline import (
    DEFAULT_OUTPUT_DIR as DEFAULT_EMBEDDINGS_DIR,
    ArtifactVerificationError,
    GenerationManifest,
    verify_embedding_artifacts,
)
from app.services.vector_store_service import (
    VectorDimensionMismatchError,
    VectorStoreConfig,
    VectorStoreConfigError,
    VectorStoreError,
    VectorStoreService,
    chunk_id_to_point_id,
    validate_vector,
)

logger = logging.getLogger("scamshield_ai.vector_storage")

DEFAULT_IMPORT_BATCH_SIZE = 64
IMPORT_MANIFEST_FILENAME = "import_manifest.json"


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class VectorStorageError(VectorStoreError):
    """Base error raised by the Task 10.9 vector storage import pipeline."""


class RevisionConflictError(VectorStorageError):
    """Raised when existing stored points come from a different generation/model revision."""


class StorageVerificationError(VectorStorageError):
    """Raised when post-import Qdrant collection verification fails."""


# ---------------------------------------------------------------------------
# Manifest & Error Schemas
# ---------------------------------------------------------------------------

class ImportErrorRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_index: int
    record_ref: str
    error_type: str
    message: str


class VectorImportManifest(BaseModel):
    """Independent manifest recording a Task 10.9 Qdrant storage import run."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "1.0.0"
    import_id: str
    import_timestamp: str
    source_embeddings_dir: str
    source_generation_id: str
    model_name: str
    model_revision: str
    embedding_dimension: int
    distance_metric: str
    collection_name: str
    storage_path: str
    total_source_vectors: int
    total_successful_upserts: int
    failed_records: int
    successful_batches: int
    failed_batches: int
    batch_size: int
    source_vectors_sha256: str
    source_metadata_sha256: str
    collection_points_after: int
    idempotent_reimport: bool = False
    elapsed_seconds: float
    peak_memory_kb: float
    errors: list[ImportErrorRecord] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Core Import & Verification Pipeline
# ---------------------------------------------------------------------------

def _load_source_artifacts(
    embeddings_dir: Path,
    *,
    expected_model_name: str | None = None,
    expected_model_revision: str | None = None,
    expected_dimension: int = 384,
) -> tuple[GenerationManifest, np.ndarray, list[dict[str, Any]]]:
    """Verify checksums and safely load Task 10.7 manifest, mmap vectors, and JSONL rows."""
    if not embeddings_dir.is_dir():
        raise VectorStorageError(f"Source embeddings directory does not exist: '{embeddings_dir}'.")

    try:
        verify_embedding_artifacts(embeddings_dir)
    except ArtifactVerificationError as exc:
        raise VectorStorageError(f"Source artifact verification failed: {exc}") from None

    manifest = GenerationManifest.model_validate_json(
        (embeddings_dir / "manifest.json").read_text(encoding="utf-8")
    )
    if manifest.embedding_dimension != expected_dimension:
        raise VectorDimensionMismatchError(
            f"Source embedding dimension {manifest.embedding_dimension} != expected {expected_dimension}."
        )
    if expected_model_name and manifest.model_name != expected_model_name:
        raise RevisionConflictError(
            f"Source model '{manifest.model_name}' != configured '{expected_model_name}'."
        )
    if expected_model_revision and manifest.model_revision != expected_model_revision:
        raise RevisionConflictError(
            f"Source model revision '{manifest.model_revision}' != configured '{expected_model_revision}'."
        )

    vectors = np.load(embeddings_dir / manifest.vectors_file, mmap_mode="r")
    if vectors.dtype != np.float32:
        raise VectorStorageError(f"Expected float32 vectors, got {vectors.dtype}.")

    rows: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()
    with (embeddings_dir / manifest.metadata_file).open("r", encoding="utf-8") as fh:
        for line_no, raw_line in enumerate(fh):
            if not raw_line.strip():
                continue
            row = json.loads(raw_line)
            cid = row.get("chunk_id")
            if not isinstance(cid, str) or not cid.strip():
                raise VectorStorageError(f"Missing chunk_id at metadata row {line_no}.")
            if cid in seen_chunk_ids:
                raise VectorStorageError(f"Duplicate chunk_id '{cid}' detected in source metadata.")
            if row.get("vector_index") != len(rows):
                raise VectorStorageError(f"vector_index mismatch at row {len(rows)}.")
            seen_chunk_ids.add(cid)
            rows.append(row)

    if len(rows) != int(vectors.shape[0]):
        raise VectorStorageError(
            f"Count mismatch: {len(rows)} metadata rows vs {vectors.shape[0]} vectors."
        )
    return manifest, vectors, rows


def _check_existing_revision_compatibility(
    vector_store: VectorStoreService,
    *,
    collection_name: str,
    source_manifest: GenerationManifest,
) -> bool:
    """Abort if stored points belong to a different model revision or generation ID.

    Returns True when the target collection already holds matching points (idempotent reimport).
    """
    info = vector_store.get_collection_info(collection_name)
    if info["points_count"] == 0:
        return False

    client = vector_store.initialize()
    sample_points, _ = client.scroll(
        collection_name=collection_name,
        limit=5,
        with_payload=True,
        with_vectors=False,
    )
    for pt in sample_points:
        payload = pt.payload or {}
        existing_rev = payload.get("embedding_model_revision")
        existing_gen = payload.get("source_generation_id")
        if existing_rev and existing_rev != source_manifest.model_revision:
            raise RevisionConflictError(
                f"Collection '{collection_name}' already contains revision '{existing_rev}' "
                f"(source is '{source_manifest.model_revision}'). Aborting to prevent mixing embeddings."
            )
        if existing_gen and existing_gen != source_manifest.generation_id:
            raise RevisionConflictError(
                f"Collection '{collection_name}' already contains generation '{existing_gen}' "
                f"(source is '{source_manifest.generation_id}'). Aborting to prevent mixing generations."
            )

    # Also inspect import_manifest.json if present alongside the store
    imp_path = vector_store.storage_dir / IMPORT_MANIFEST_FILENAME
    if imp_path.is_file():
        existing_imp = VectorImportManifest.model_validate_json(imp_path.read_text(encoding="utf-8"))
        if existing_imp.model_revision != source_manifest.model_revision:
            raise RevisionConflictError(
                f"Existing import manifest revision '{existing_imp.model_revision}' "
                f"!= source '{source_manifest.model_revision}'."
            )
        if existing_imp.source_generation_id != source_manifest.generation_id:
            raise RevisionConflictError(
                f"Existing import manifest generation '{existing_imp.source_generation_id}' "
                f"!= source '{source_manifest.generation_id}'."
            )
    return True


def _build_point_payload(row: dict[str, Any], manifest: GenerationManifest) -> dict[str, Any]:
    """Preserve every original metadata field natively (lists, nested dicts, None)."""
    payload = dict(row)
    payload["source_generation_id"] = manifest.generation_id
    payload.setdefault("embedding_model_name", manifest.model_name)
    payload.setdefault("embedding_model_revision", manifest.model_revision)
    payload.setdefault("embedding_dimension", manifest.embedding_dimension)
    payload.setdefault("normalized", manifest.normalized)
    return payload


def import_embeddings_to_qdrant(
    *,
    embeddings_dir: Path | str = DEFAULT_EMBEDDINGS_DIR,
    vector_store: VectorStoreService | None = None,
    settings: Settings | None = None,
    batch_size: int = DEFAULT_IMPORT_BATCH_SIZE,
    collection_name: str | None = None,
    write_manifest: bool = True,
) -> VectorImportManifest:
    """Safely and idempotently batch-upsert Task 10.7 artifacts into Qdrant."""
    if batch_size < 1 or batch_size > 1024:
        raise VectorStoreConfigError("batch_size must be between 1 and 1024.")

    cfg = settings or get_settings()
    emb_path = Path(embeddings_dir)
    store = vector_store or VectorStoreService(VectorStoreConfig.from_settings(cfg))
    target_collection = (collection_name or store.config.collection_name).strip()

    tracemalloc.start()
    t0 = time.perf_counter()

    manifest, vectors, rows = _load_source_artifacts(
        emb_path,
        expected_model_name=cfg.EMBEDDING_MODEL_NAME,
        expected_model_revision=cfg.EMBEDDING_MODEL_REVISION,
        expected_dimension=store.config.dimension,
    )

    store.ensure_collection(
        collection_name=target_collection,
        dimension=store.config.dimension,
        distance=store.config.distance,
    )
    is_reimport = _check_existing_revision_compatibility(
        store,
        collection_name=target_collection,
        source_manifest=manifest,
    )

    client = store.initialize()
    total = len(rows)
    successful_upserts = 0
    failed_records = 0
    successful_batches = 0
    failed_batches = 0
    errors: list[ImportErrorRecord] = []

    for batch_idx, start in enumerate(range(0, total, batch_size)):
        end = min(total, start + batch_size)
        points: list[PointStruct] = []
        for idx in range(start, end):
            row = rows[idx]
            try:
                vec_list = validate_vector(vectors[idx], expected_dimension=store.config.dimension)
                point_id = chunk_id_to_point_id(row["chunk_id"])
                payload = _build_point_payload(row, manifest)
                points.append(PointStruct(id=point_id, vector=vec_list, payload=payload))
            except Exception as exc:
                failed_records += 1
                errors.append(
                    ImportErrorRecord(
                        batch_index=batch_idx,
                        record_ref=str(row.get("chunk_id") or f"row_{idx}"),
                        error_type=type(exc).__name__,
                        message=str(exc),
                    )
                )

        if not points:
            failed_batches += 1
            continue

        try:
            client.upsert(collection_name=target_collection, points=points, wait=True)
            successful_upserts += len(points)
            successful_batches += 1
        except Exception as exc:
            failed_batches += 1
            failed_records += len(points)
            errors.append(
                ImportErrorRecord(
                    batch_index=batch_idx,
                    record_ref=f"batch_{batch_idx}[{start}:{end}]",
                    error_type=type(exc).__name__,
                    message=str(exc),
                )
            )
            logger.warning(
                "Qdrant batch upsert failed batch=%d count=%d err=%s",
                batch_idx,
                len(points),
                type(exc).__name__,
            )

    post_info = store.get_collection_info(target_collection)
    elapsed_s = round(time.perf_counter() - t0, 3)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    imp_seed = f"{manifest.generation_id}|{target_collection}|{manifest.vectors_sha256}|{datetime.now(timezone.utc).isoformat()}"
    import_id = f"vecimp_{hashlib.sha256(imp_seed.encode('utf-8')).hexdigest()[:16]}"

    import_manifest = VectorImportManifest(
        import_id=import_id,
        import_timestamp=datetime.now(timezone.utc).isoformat(),
        source_embeddings_dir=str(emb_path.resolve()),
        source_generation_id=manifest.generation_id,
        model_name=manifest.model_name,
        model_revision=str(manifest.model_revision),
        embedding_dimension=manifest.embedding_dimension,
        distance_metric=post_info["distance"],
        collection_name=target_collection,
        storage_path=str(store.storage_dir),
        total_source_vectors=total,
        total_successful_upserts=successful_upserts,
        failed_records=failed_records,
        successful_batches=successful_batches,
        failed_batches=failed_batches,
        batch_size=batch_size,
        source_vectors_sha256=manifest.vectors_sha256,
        source_metadata_sha256=manifest.metadata_sha256,
        collection_points_after=post_info["points_count"],
        idempotent_reimport=is_reimport,
        elapsed_seconds=elapsed_s,
        peak_memory_kb=round(peak_bytes / 1024.0, 1),
        errors=errors,
    )

    if write_manifest:
        imp_path = store.storage_dir / IMPORT_MANIFEST_FILENAME
        imp_path.write_text(import_manifest.model_dump_json(indent=2), encoding="utf-8")

    logger.info(
        "vector_import_complete import_id=%s collection=%s upserted=%d failed=%d total_points=%d reimport=%s elapsed_s=%.2f",
        import_id,
        target_collection,
        successful_upserts,
        failed_records,
        post_info["points_count"],
        is_reimport,
        elapsed_s,
    )
    return import_manifest


def verify_stored_collection(
    vector_store: VectorStoreService,
    *,
    embeddings_dir: Path | str = DEFAULT_EMBEDDINGS_DIR,
    collection_name: str | None = None,
    sample_count: int = 12,
    atol: float = 1e-5,
) -> dict[str, Any]:
    """Deep-verify Qdrant collection count, IDs, model revision, payloads, and vectors."""
    emb_path = Path(embeddings_dir)
    manifest, vectors, rows = _load_source_artifacts(
        emb_path,
        expected_dimension=vector_store.config.dimension,
    )
    target_collection = collection_name or vector_store.config.collection_name
    info = vector_store.get_collection_info(target_collection)

    if info["dimension"] != manifest.embedding_dimension:
        raise StorageVerificationError(f"Collection dim {info['dimension']} != {manifest.embedding_dimension}.")
    if info["distance"] != vector_store.config.distance:
        raise StorageVerificationError(f"Collection distance '{info['distance']}' != '{vector_store.config.distance}'.")
    if info["points_count"] != len(rows):
        raise StorageVerificationError(f"Point count {info['points_count']} != expected {len(rows)}.")

    client = vector_store.initialize()
    seen_point_ids: set[str] = set()
    seen_chunk_ids: set[str] = set()
    revisions_found: set[str] = set()
    offset = None

    while True:
        pts, next_offset = client.scroll(
            collection_name=target_collection,
            limit=256,
            offset=offset,
            with_payload=["chunk_id", "embedding_model_revision"],
            with_vectors=False,
        )
        for pt in pts:
            pid = str(pt.id)
            if pid in seen_point_ids:
                raise StorageVerificationError(f"Duplicate point ID '{pid}' found in Qdrant.")
            seen_point_ids.add(pid)
            payload = pt.payload or {}
            cid = payload.get("chunk_id")
            if not cid:
                raise StorageVerificationError(f"Point '{pid}' missing chunk_id payload.")
            seen_chunk_ids.add(cid)
            rev = payload.get("embedding_model_revision")
            if rev:
                revisions_found.add(str(rev))
        if next_offset is None:
            break
        offset = next_offset

    expected_chunk_ids = {r["chunk_id"] for r in rows}
    if seen_chunk_ids != expected_chunk_ids:
        missing = len(expected_chunk_ids - seen_chunk_ids)
        extra = len(seen_chunk_ids - expected_chunk_ids)
        raise StorageVerificationError(f"chunk_id mismatch: missing={missing}, extra={extra}.")
    if len(revisions_found) != 1 or manifest.model_revision not in revisions_found:
        raise StorageVerificationError(f"Unexpected model revisions in collection: {sorted(revisions_found)}.")

    # Compare representative points (evenly spaced) — full vector + payload fidelity
    step = max(1, len(rows) // max(1, sample_count))
    sample_indices = list(range(0, len(rows), step))[:sample_count]
    sample_pids = [chunk_id_to_point_id(rows[i]["chunk_id"]) for i in sample_indices]
    retrieved = client.retrieve(
        collection_name=target_collection,
        ids=sample_pids,
        with_payload=True,
        with_vectors=True,
    )
    ret_map = {str(pt.id): pt for pt in retrieved}
    max_abs_diff = 0.0
    for idx, pid in zip(sample_indices, sample_pids):
        pt = ret_map.get(pid)
        if pt is None:
            raise StorageVerificationError(f"Representative point '{pid}' missing.")
        vec = np.asarray(pt.vector, dtype=np.float32)
        if vec.shape != (manifest.embedding_dimension,) or not np.all(np.isfinite(vec)):
            raise StorageVerificationError(f"Invalid stored vector on point '{pid}'.")
        diff = float(np.max(np.abs(vec - vectors[idx])))
        max_abs_diff = max(max_abs_diff, diff)
        if diff > atol:
            raise StorageVerificationError(f"Vector drift on '{pid}': max_abs_diff={diff:.6g} > {atol}.")
        orig = rows[idx]
        payload = pt.payload or {}
        for k in ("chunk_id", "document_id", "source_id", "filename", "file_type", "title", "content_hash", "heading_path", "page_start", "page_end", "metadata"):
            if payload.get(k) != orig.get(k):
                raise StorageVerificationError(f"Payload field '{k}' mismatch on point '{pid}'.")

    return {
        "valid": True,
        "collection_name": target_collection,
        "points_count": info["points_count"],
        "unique_point_ids": len(seen_point_ids),
        "unique_chunk_ids": len(seen_chunk_ids),
        "dimension": info["dimension"],
        "distance": info["distance"],
        "model_revisions_found": sorted(revisions_found),
        "sample_points_checked": len(sample_indices),
        "max_vector_abs_diff": round(max_abs_diff, 8),
    }


def run_metadata_filter_checks(
    vector_store: VectorStoreService,
    *,
    collection_name: str | None = None,
    sample_row: dict[str, Any],
) -> dict[str, int]:
    """Verify Qdrant payload filtering across top-level and nested metadata fields."""
    client = vector_store.initialize()
    target = collection_name or vector_store.config.collection_name
    checks: dict[str, tuple[str, Any]] = {
        "file_type": ("file_type", sample_row["file_type"]),
        "source_id": ("source_id", sample_row["source_id"]),
        "document_id": ("document_id", sample_row["document_id"]),
        "title": ("title", sample_row["title"]),
        "embedding_model_revision": ("embedding_model_revision", sample_row["embedding_model_revision"]),
    }
    if sample_row.get("section") is not None:
        checks["section"] = ("section", sample_row["section"])
    nested_domain = (sample_row.get("metadata") or {}).get("kb_domain")
    if nested_domain is not None:
        checks["metadata.kb_domain"] = ("metadata.kb_domain", nested_domain)

    results: dict[str, int] = {}
    for label, (key, value) in checks.items():
        flt = Filter(must=[FieldCondition(key=key, match=MatchValue(value=value))])
        cnt = int(client.count(collection_name=target, count_filter=flt, exact=True).count)
        if cnt < 1:
            raise StorageVerificationError(f"Metadata filter '{label}={value!r}' unexpectedly returned 0 hits.")
        results[label] = cnt
    return results
