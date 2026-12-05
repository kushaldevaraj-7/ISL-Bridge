"""Speech-to-sign phrase-library endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.api.deps import Services, get_services
from backend.core.errors import ValidationError

router = APIRouter(prefix="/api/library", tags=["library"])


class MatchRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class MetadataUpdate(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    source: str | None = Field(default=None, max_length=500)
    isl_gloss: str | None = Field(default=None, max_length=120)
    verified: bool | None = None


class YoutubeClipRequest(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    source: str | None = Field(default=None, max_length=500)


@router.get("")
def list_phrases(services: Services = Depends(get_services)) -> dict:
    phrases = services.library.list_phrases()
    return {
        "phrases": phrases,
        "count": len(phrases),
        "available": sum(1 for p in phrases if p["available"]),
        "note": (
            "A phrase is only available when a verified ISL clip exists. "
            "Unavailable phrases are reported honestly rather than replaced with ASL."
        ),
    }


@router.post("/match")
def match(payload: MatchRequest, services: Services = Depends(get_services)) -> dict:
    return services.library.match(payload.text)


@router.get("/{phrase_id}/video")
def video(phrase_id: str, services: Services = Depends(get_services)) -> FileResponse:
    path, name = services.library.video_path(phrase_id)
    media = "video/webm" if path.suffix.lower() == ".webm" else "video/mp4"
    return FileResponse(path, media_type=media, filename=name)


@router.post("/{phrase_id}/video")
async def upload_video(
    phrase_id: str,
    file: UploadFile = File(...),
    verified: bool = Form(False),
    source: str = Form(""),
    services: Services = Depends(get_services),
) -> dict:
    data = await file.read()
    result = services.library.save_video(
        phrase_id,
        data,
        file.filename or "clip.mp4",
        verified=verified,
        source=source or None,
    )
    return {"phrase": result}


@router.post("/{phrase_id}/youtube")
def save_youtube(
    phrase_id: str, payload: YoutubeClipRequest, services: Services = Depends(get_services)
) -> dict:
    # Saving a YouTube URL never sets verified=True; the flag stays untouched so
    # the clip remains unavailable until the team verifies it.
    return {
        "phrase": services.library.save_youtube(
            phrase_id,
            payload.url,
            source=payload.source,
        )
    }


@router.delete("/{phrase_id}/video")
def delete_video(phrase_id: str, services: Services = Depends(get_services)) -> dict:
    return {"phrase": services.library.delete_video(phrase_id)}


@router.patch("/{phrase_id}")
def update_metadata(
    phrase_id: str, payload: MetadataUpdate, services: Services = Depends(get_services)
) -> dict:
    if not any(
        v is not None
        for v in (payload.description, payload.source, payload.isl_gloss, payload.verified)
    ):
        raise ValidationError("No metadata fields supplied.")
    return {
        "phrase": services.library.update_metadata(
            phrase_id,
            description=payload.description,
            source=payload.source,
            verified=payload.verified,
            isl_gloss=payload.isl_gloss,
        )
    }
