"""System status and configuration endpoints."""

from __future__ import annotations

import platform
import sys
from datetime import datetime, timezone

import cv2
import mediapipe as mp
import numpy as np
from fastapi import APIRouter, Depends

from backend import __version__
from backend.api.deps import Services, get_services
from backend.recognition.features import FEATURE_DIM

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(services: Services = Depends(get_services)) -> dict:
    settings = services.settings
    recognizer = services.vocabulary.get_recognizer()
    uptime = (datetime.now(timezone.utc) - services.started_at).total_seconds()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "uptime_s": round(uptime, 1),
        "components": {
            "api": {"ok": True},
            "mediapipe_model": {
                "ok": settings.mediapipe_model.exists(),
                "path": str(settings.mediapipe_model),
                "version": mp.__version__,
            },
            "recognizer": {
                "ok": recognizer.enabled,
                "labels": len(recognizer.labels),
                "samples": recognizer.sample_count,
                "kind": "dtw-template",
            },
            "speech_synthesis": {
                "ok": len(services.tts.voices()) > 0,
                "voices": len(services.tts.voices()),
                "backend": "pyttsx3/SAPI5",
            },
            "database": services.repository.stats(),
            "library": {
                "phrases": len(services.library.list_phrases()),
                "available": sum(1 for p in services.library.list_phrases() if p["available"]),
            },
        },
    }


@router.get("/config")
def config(services: Services = Depends(get_services)) -> dict:
    s = services.settings
    return {
        "app": s.app_name,
        "version": __version__,
        "feature_dim": FEATURE_DIM,
        "recognition": {
            "kind": "limited-vocabulary continuous recognition (DTW template baseline)",
            "motion_threshold": s.motion_threshold,
            "template_max_distance": s.template_max_distance,
            "template_min_margin": s.template_min_margin,
            "sentence_finalize_s": s.sentence_finalize_s,
            "confidence_is_calibrated": False,
        },
        "enhancement": {
            "dim_threshold": s.low_light_threshold,
            "very_dark_threshold": s.very_dark_threshold,
            "methods": ["gamma correction", "CLAHE on LAB L channel", "bilateral denoise"],
        },
        "limits": {
            "max_frame_bytes": s.max_frame_bytes,
            "tts_max_chars": s.tts_max_chars,
            "video_upload_mb": 200,
        },
        "privacy": {
            "video_recorded_by_backend": False,
            "frames_processed_locally": True,
            "history_is_editable": True,
        },
        "library_reference": "https://islrtc.nic.in/",
    }


@router.get("/system/status")
def system_status(services: Services = Depends(get_services)) -> dict:
    return {
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "opencv": cv2.__version__,
            "mediapipe": mp.__version__,
        },
        "environment": "development",
        "notes": [
            "Camera and microphone availability is detected by the browser, not the server.",
            "All frame processing and speech synthesis happen on this machine.",
        ],
    }
