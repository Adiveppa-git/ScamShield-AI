"""CLI script to generate reproducible dense KB embeddings (Milestone 10, Task 10.7).

Usage:
    cd backend
    .\\venv\\Scripts\\python.exe scripts/generate_kb_embeddings.py [--overwrite] [--batch-size 16]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.embedding_pipeline import (
    DEFAULT_OUTPUT_DIR,
    EmbeddingGenerationPipeline,
    GenerationConfig,
    verify_embedding_artifacts,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ScamShield AI KB dense embeddings (Task 10.7).")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Target artifact directory.")
    parser.add_argument("--batch-size", type=int, default=16, help="Chunks per embedding batch.")
    parser.add_argument("--overwrite", action="store_true", help="Explicitly overwrite existing artifacts.")
    parser.add_argument("--verify-only", action="store_true", help="Verify existing artifacts without regenerating.")
    args = parser.parse_args()

    if args.verify_only:
        report = verify_embedding_artifacts(args.output_dir)
        print(json.dumps(report, indent=2))
        return 0

    cfg = GenerationConfig(
        output_dir=args.output_dir,
        batch_size=args.batch_size,
        overwrite=args.overwrite,
    )
    pipeline = EmbeddingGenerationPipeline(config=cfg)
    manifest = pipeline.run_knowledge_base()
    verification = verify_embedding_artifacts(args.output_dir)
    print(json.dumps({"manifest_summary": manifest.model_dump(exclude={"source_files_discovered", "source_files_excluded"}), "verification": verification}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
