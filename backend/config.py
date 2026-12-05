"""Application configuration.

All paths and tunables are environment-overridable using the ``ISL_`` prefix.
See ``.env.example`` for the supported variables.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ISL_",
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------ app
    app_name: str = "ISL Bridge"
    app_version: str = "0.1.0"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000

    # ----------------------------------------------------------------- paths
    data_dir: Path = BASE_DIR / "data"
    models_dir: Path = BASE_DIR / "models" / "checkpoints"
    enrollment_dir: Path = BASE_DIR / "datasets" / "processed" / "enrollment"
    library_dir: Path = BASE_DIR / "isl_library"
    experiments_dir: Path = BASE_DIR / "experiments" / "results"
    frontend_dist: Path = BASE_DIR / "frontend" / "dist"

    @property
    def mediapipe_model(self) -> Path:
        return self.models_dir / "mediapipe" / "holistic_landmarker.task"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def library_metadata(self) -> Path:
        return self.library_dir / "metadata" / "phrases.json"

    @property
    def library_videos(self) -> Path:
        return self.library_dir / "videos"

    # ------------------------------------------------------------- vision
    max_frame_bytes: int = 3_000_000
    jpeg_quality: int = 72
    landmark_min_detection_confidence: float = 0.5
    landmark_min_hand_confidence: float = 0.5
    landmark_min_pose_confidence: float = 0.5

    # ------------------------------------------------------- low light
    low_light_threshold: float = 85.0          # mean luma below this is "dim"
    very_dark_threshold: float = 40.0
    enhance_target_mean: float = 135.0
    clahe_clip_limit: float = 2.0
    clahe_tile_grid: int = 8
    auto_denoise: bool = True

    # ----------------------------------------------------- recognition
    motion_threshold: float = 0.012
    motion_stop_threshold: float = 0.005
    segment_min_frames: int = 6
    segment_max_frames: int = 120
    segment_pause_frames: int = 6
    sliding_window_frames: int = 45
    sliding_window_stride: int = 15
    template_max_distance: float = 0.62
    template_min_margin: float = 0.035
    template_temperature: float = 0.18
    template_max_frames: int = 72
    recognition_cooldown_s: float = 1.2
    sentence_finalize_s: float = 2.5

    # ------------------------------------------------------------- speech
    tts_max_chars: int = 500
    tts_rate: int = 165
    tts_voice: str | None = None

    # ------------------------------------------------------------ library
    library_match_threshold: float = 0.55

    def ensure_directories(self) -> None:
        for path in (
            self.data_dir,
            self.audio_dir,
            self.upload_dir,
            self.enrollment_dir,
            self.library_videos,
            self.experiments_dir,
            self.mediapipe_model.parent,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
