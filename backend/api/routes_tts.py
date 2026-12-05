"""Text-to-speech endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.api.deps import Services, get_services
from backend.core.errors import ValidationError

router = APIRouter(prefix="/api/tts", tags=["text-to-speech"])


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    voice_id: str | None = None
    rate: int | None = Field(default=None, ge=80, le=320)


@router.get("/voices")
def voices(services: Services = Depends(get_services)) -> dict:
    items = services.tts.voices()
    return {
        "voices": items,
        "count": len(items),
        "note": (
            "Voices come from the operating system speech engine. The browser may "
            "offer additional local voices; the frontend can use either."
        ),
    }


@router.post("")
async def synthesize(payload: TTSRequest, services: Services = Depends(get_services)) -> dict:
    result = await run_in_threadpool(
        services.tts.synthesize,
        payload.text,
        voice_id=payload.voice_id,
        rate=payload.rate,
    )
    return result


@router.get("/audio/{filename}")
def audio(filename: str, services: Services = Depends(get_services)) -> FileResponse:
    path = services.tts.audio_path(filename)
    return FileResponse(
        path,
        media_type="audio/wav",
        filename=path.name,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.delete("/cache")
def clear_cache(services: Services = Depends(get_services)) -> dict:
    return {"removed": services.tts.clear_cache()}
