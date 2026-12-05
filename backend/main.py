"""FastAPI application entry point for ISL Bridge."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import __version__
from backend.api import (
    routes_enrollment,
    routes_evaluation,
    routes_history,
    routes_library,
    routes_recognition,
    routes_system,
    routes_tts,
    ws,
)
from backend.api.deps import Services
from backend.config import get_settings
from backend.core.errors import ISLException
from backend.core.logging import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging("DEBUG" if settings.debug else "INFO")
    services = Services.create()
    app.state.services = services
    logger.info("Starting %s v%s", settings.app_name, __version__)
    logger.info("MediaPipe model: %s (%s)", settings.mediapipe_model,
                "found" if settings.mediapipe_model.exists() else "MISSING")
    if not settings.mediapipe_model.exists():
        logger.warning(
            "Landmark model is missing. Run `python scripts/download_models.py` "
            "before using live recognition."
        )
    try:
        yield
    finally:
        services.tts.close()
        logger.info("Shutting down")


app = FastAPI(
    title="ISL Bridge API",
    description=(
        "Bidirectional Indian Sign Language communication prototype: continuous "
        "limited-vocabulary recognition, low-light enhancement, speech-to-sign "
        "library matching and text-to-speech."
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ISLException)
async def isl_exception_handler(request: Request, exc: ISLException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.code,
            "message": exc.message,
            "detail": exc.detail,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_error",
            "message": "An unexpected server error occurred.",
            "detail": str(exc),
        },
    )


for router in (
    routes_system.router,
    routes_recognition.router,
    routes_enrollment.router,
    routes_history.router,
    routes_tts.router,
    routes_library.router,
    routes_evaluation.router,
    ws.router,
):
    app.include_router(router)


@app.get("/api", include_in_schema=False)
def api_root() -> dict:
    return {
        "name": "ISL Bridge API",
        "version": __version__,
        "docs": "/docs",
        "health": "/api/health",
    }


# ------------------------------------------------------------------ frontend
settings = get_settings()
dist: Path = settings.frontend_dist
if dist.exists() and (dist / "index.html").exists():
    assets = dist / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        # Unknown API paths must not fall through to the single-page app and
        # return HTML with a 200 status; clients rely on a real 404.
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse(
                status_code=404,
                content={
                    "error": "not_found",
                    "message": f"No API endpoint matches '/{full_path}'.",
                },
            )
        candidate = dist / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(dist / "index.html")
else:

    @app.get("/", include_in_schema=False)
    def root() -> dict:
        return {
            "message": "ISL Bridge backend is running. Build the frontend with "
            "`cd frontend && npm install && npm run build`, or run the Vite dev server.",
            "docs": "/docs",
            "health": "/api/health",
        }


if __name__ == "__main__":
    import uvicorn

    s = get_settings()
    uvicorn.run("backend.main:app", host=s.host, port=s.port, reload=s.debug)
