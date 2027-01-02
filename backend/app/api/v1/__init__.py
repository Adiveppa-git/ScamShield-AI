"""API v1 router package for ScamShield AI.

Registers implemented feature routers:
    - auth      (Task 6.3): /api/v1/auth/*
    - detection (Task 6.4): /api/v1/detect/*
    - history   (Task 6.5): /api/v1/history/*
    - dashboard (Task 8.1): /api/v1/dashboard/*
    - assistant (Project-Aware Cybersecurity Assistant): /api/v1/assistant/*
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.annotations import router as annotations_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.detection import router as detection_router
from app.api.v1.history import router as history_router

api_v1_router = APIRouter()
api_v1_router.include_router(auth_router)
api_v1_router.include_router(detection_router)
api_v1_router.include_router(history_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(assistant_router)
api_v1_router.include_router(annotations_router)
