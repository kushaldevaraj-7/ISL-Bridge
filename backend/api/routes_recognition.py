"""Recognition endpoints (prerecorded video mode)."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from backend.api.deps import Services, get_services
from backend.core.errors import MediaError, NotFoundError, ValidationError
from backend.services.video_recognition import analyze_video

router = APIRouter(prefix="/api/recognition", tags=["recognition"])

MAX_VIDEO_BYTES = 200 * 1024 * 1024


@router.post("/analyze-video")
async def analyze_uploaded_video(
    file: UploadFile = File(...),
    frame_stride: int = Form(2),
    write_annotated: bool = Form(False),
    services: Services = Depends(get_services),
) -> dict:
    data = await file.read()
    if len(data) > MAX_VIDEO_BYTES:
        raise ValidationError("Video exceeds the 200 MB upload limit.")
    if not data:
        raise MediaError("Uploaded file is empty.")
    if frame_stride < 1 or frame_stride > 5:
        raise ValidationError("frame_stride must be between 1 and 5.")
    recognizer = services.vocabulary.get_recognizer()
    result = await run_in_threadpool(
        analyze_video,
        data,
        file.filename or "upload.mp4",
        settings=services.settings,
        recognizer=recognizer,
        frame_stride=frame_stride,
        write_annotated=write_annotated,
    )
    return result


@router.get("/annotated/{filename}")
def annotated_video(filename: str, services: Services = Depends(get_services)) -> FileResponse:
    if not re.fullmatch(r"[A-Za-z0-9_-]+_annotated\.mp4", filename):
        raise ValidationError("Invalid annotated video name.")
    path: Path = services.settings.upload_dir / filename
    if not path.exists():
        raise NotFoundError("Annotated video not found.")
    return FileResponse(path, media_type="video/mp4", filename=filename)
