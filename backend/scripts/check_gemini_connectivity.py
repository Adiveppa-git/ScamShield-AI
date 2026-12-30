"""Isolated CLI connectivity check for Google Gemini (M1).

Does NOT touch FastAPI routes, MongoDB, ML detection models, or frontend code.
Never prints GEMINI_API_KEY or environment secrets.

Usage (from backend/):
    .\\venv\\Scripts\\python.exe scripts\\check_gemini_connectivity.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.services.llm import build_gemini_service


def main() -> int:
    settings = get_settings()
    service = build_gemini_service(settings)
    result = service.check_connectivity()
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
