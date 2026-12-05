"""Enrolment endpoints (vocabulary, video-based sample import, deletion)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.concurrency import run_in_threadpool

from backend.api.deps import Services, get_services
from backend.core.errors import MediaError, ValidationError
from backend.services.enrollment import normalise_label
from backend.services.video_recognition import extract_features_from_video

router = APIRouter(prefix="/api/enrollment", tags=["enrollment"])

MAX_ENROLL_VIDEO_BYTES = 100 * 1024 * 1024


@router.get("/vocabulary")
def vocabulary(services: Services = Depends(get_services)) -> dict:
    return services.vocabulary.info()


@router.post("/video")
async def enrol_from_video(
    label: str = Form(...),
    signer: str = Form(""),
    file: UploadFile = File(...),
    services: Services = Depends(get_services),
) -> dict:
    data = await file.read()
    if len(data) > MAX_ENROLL_VIDEO_BYTES:
        raise ValidationError("Enrolment video exceeds the 100 MB limit.")
    if not data:
        raise MediaError("Uploaded video is empty.")
    normalise_label(label)  # validate early
    extracted = await run_in_threadpool(
        extract_features_from_video,
        data,
        file.filename or "enroll.mp4",
        settings=services.settings,
        max_seconds=30.0,
        frame_stride=1,
    )
    result = await run_in_threadpool(
        services.enrollment.enrol,
        label,
        extracted["features"],
        signer=signer,
        source="video-import",
    )
    return {
        "result": result.to_dict(),
        "extraction": {
            "frames": extracted["frames"],
            "pose_frame_ratio": round(extracted["pose_frame_ratio"], 3),
            "hand_frame_ratio": round(extracted["hand_frame_ratio"], 3),
            "fps": round(extracted["fps"], 2),
        },
    }


@router.delete("/label/{label}")
def delete_label(label: str, services: Services = Depends(get_services)) -> dict:
    label = normalise_label(label)
    removed = services.repository.delete_label(label)
    services.vocabulary.invalidate()
    return {"label": label, "samples_removed": removed}


@router.delete("/sample/{sample_id}")
def delete_sample(sample_id: str, services: Services = Depends(get_services)) -> dict:
    removed = services.repository.delete_sample(sample_id)
    if not removed:
        raise ValidationError("Sample not found.")
    services.vocabulary.invalidate()
    return {"sample_id": sample_id, "removed": True}
