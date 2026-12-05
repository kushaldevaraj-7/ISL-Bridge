"""Recognition history endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from backend.api.deps import Services, get_services

router = APIRouter(prefix="/api/history", tags=["history"])


class HistoryCreate(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    glosses: list[str] = Field(default_factory=list, max_length=100)
    status: Literal["recognized", "unsupported", "manual", "edited"] = "recognized"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    source: Literal["live", "video", "manual"] = "live"


@router.get("")
def list_history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    services: Services = Depends(get_services),
) -> dict:
    items = services.repository.list_history(limit=limit, offset=offset)
    return {"items": items, "limit": limit, "offset": offset, "total": services.repository.history_count()}


@router.post("", status_code=201)
def add_history(payload: HistoryCreate, services: Services = Depends(get_services)) -> dict:
    return services.repository.add_history(
        payload.text.strip(),
        glosses=payload.glosses,
        status=payload.status,
        confidence=payload.confidence,
        source=payload.source,
    )


@router.delete("/{item_id}")
def delete_history(item_id: int, services: Services = Depends(get_services)) -> dict:
    return {"deleted": services.repository.delete_history(item_id), "id": item_id}


@router.delete("")
def clear_history(services: Services = Depends(get_services)) -> dict:
    return {"deleted": services.repository.clear_history()}
