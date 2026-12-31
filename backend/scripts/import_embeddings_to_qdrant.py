"""CLI runner to import Task 10.7 dense embeddings into Qdrant (Task 10.9).

Usage:
    cd backend
    .\\venv\\Scripts\\python.exe scripts/import_embeddings_to_qdrant.py [--batch-size 64] [--verify-only]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.services.embedding_pipeline import DEFAULT_OUTPUT_DIR as DEFAULT_EMBEDDINGS_DIR
from app.services.vector_storage_pipeline import (
    DEFAULT_IMPORT_BATCH_SIZE,
    import_embeddings_to_qdrant,
    run_metadata_filter_checks,
    verify_stored_collection,
)
from app.services.vector_store_service import VectorStoreConfig, VectorStoreService


def main() -> int:
    parser = argparse.ArgumentParser(description="Import Task 10.7 embeddings into Qdrant (Task 10.9).")
    parser.add_argument("--embeddings-dir", default=str(DEFAULT_EMBEDDINGS_DIR))
    parser.add_argument("--batch-size", type=int, default=DEFAULT_IMPORT_BATCH_SIZE)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    cfg = VectorStoreConfig.from_settings(get_settings())
    emb_dir = Path(args.embeddings_dir)
    first_row = json.loads((emb_dir / "chunks_metadata.jsonl").read_text(encoding="utf-8").splitlines()[0])

    with VectorStoreService(cfg) as store:
        if args.verify_only:
            verification = verify_stored_collection(store, embeddings_dir=emb_dir)
            filters = run_metadata_filter_checks(store, sample_row=first_row)
            print(json.dumps({"verification": verification, "filter_checks": filters}, indent=2))
            return 0

        manifest = import_embeddings_to_qdrant(
            embeddings_dir=emb_dir,
            vector_store=store,
            batch_size=args.batch_size,
        )
        verification = verify_stored_collection(store, embeddings_dir=emb_dir)
        filters = run_metadata_filter_checks(store, sample_row=first_row)
        print(
            json.dumps(
                {
                    "import_manifest": manifest.model_dump(),
                    "verification": verification,
                    "filter_checks": filters,
                },
                indent=2,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
