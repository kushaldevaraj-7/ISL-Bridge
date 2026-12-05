"""Server-side text-to-speech using the operating system's speech engine.

On Windows this is SAPI5 through ``pyttsx3``. The browser also exposes
``SpeechSynthesis``; the frontend prefers the browser voice for instant
feedback and falls back to this endpoint when the browser has no suitable
voice. Both paths are existing speech-synthesis engines; no model is trained.

SAPI5 COM objects are thread-affine. FastAPI executes synchronous endpoints on
a thread pool, so the engine must not be created on one worker thread and used
from another. All engine access therefore goes through a single dedicated
worker thread owned by this service.
"""

from __future__ import annotations

import hashlib
import queue
import re
import threading
import wave
from pathlib import Path
from typing import Any, Callable

import pyttsx3

from backend.config import Settings
from backend.core.errors import ISLException, ValidationError
from backend.core.logging import get_logger

logger = get_logger(__name__)


class TTSError(ISLException):
    status_code = 503
    code = "tts_unavailable"


def _decode_languages(languages) -> list[str]:
    out: list[str] = []
    for lang in languages or []:
        try:
            if isinstance(lang, bytes):
                text = lang.decode("utf-8", errors="ignore")
            else:
                text = str(lang)
        except Exception:
            continue
        text = "".join(ch for ch in text if ch.isprintable()).strip()
        if text:
            out.append(text)
    return out


def _wave_info(path: Path) -> tuple[float, int]:
    try:
        with wave.open(str(path), "rb") as fh:
            frames = fh.getnframes()
            rate = fh.getframerate() or 1
            return round(frames / rate, 2), rate
    except Exception:
        return 0.0, 0


class _Job:
    __slots__ = ("task", "done", "result", "error")

    def __init__(self, task: Callable[[Any], Any]) -> None:
        self.task = task
        self.done = threading.Event()
        self.result: Any = None
        self.error: BaseException | None = None


class TextToSpeechService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.cache_dir = settings.audio_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._voices: list[dict] | None = None
        self._worker: threading.Thread | None = None
        self._worker_lock = threading.Lock()
        self._jobs: queue.Queue[_Job | None] = queue.Queue()
        self._closed = False

    # ------------------------------------------------------------- worker
    def _ensure_worker(self) -> None:
        with self._worker_lock:
            if self._closed:
                raise TTSError("The speech engine has been shut down.")
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(
                target=self._worker_loop, name="isl-tts", daemon=True
            )
            self._worker.start()

    def _worker_loop(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                break
            engine: pyttsx3.Engine | None = None
            try:
                # SAPI5 hangs when the same pyttsx3 engine is asked to
                # synthesise twice, so every job gets a fresh engine. The
                # engine is still confined to this one thread.
                engine = pyttsx3.init()
                if self.settings.tts_rate:
                    engine.setProperty("rate", int(self.settings.tts_rate))
                job.result = job.task(engine)
            except BaseException as exc:  # noqa: BLE001 - forwarded to caller
                if isinstance(exc, TTSError):
                    job.error = exc
                else:
                    logger.exception("Speech engine operation failed")
                    job.error = TTSError(
                        "Speech synthesis failed on this machine.",
                        detail=str(exc),
                    )
            finally:
                if engine is not None:
                    try:
                        engine.stop()
                    except Exception:  # pragma: no cover - platform dependent
                        pass
                job.done.set()

    def _run(self, task: Callable[[pyttsx3.Engine], Any], *, timeout: float = 90.0):
        self._ensure_worker()
        job = _Job(task)
        self._jobs.put(job)
        if not job.done.wait(timeout):
            raise TTSError(
                "The speech engine did not respond in time.",
                detail=f"Timed out after {timeout:.0f}s.",
            )
        if job.error is not None:
            raise job.error
        return job.result

    def close(self) -> None:
        with self._worker_lock:
            if self._closed:
                return
            self._closed = True
            worker = self._worker
        self._jobs.put(None)
        if worker is not None and worker.is_alive():
            worker.join(timeout=5.0)

    # ------------------------------------------------------------- voices
    def voices(self) -> list[dict]:
        if self._voices is not None:
            return self._voices

        def task(engine: pyttsx3.Engine) -> list[dict]:
            raw = engine.getProperty("voices") or []
            voices: list[dict] = []
            for idx, voice in enumerate(raw):
                voices.append(
                    {
                        "id": str(getattr(voice, "id", idx)),
                        "name": str(getattr(voice, "name", f"Voice {idx}")),
                        "languages": _decode_languages(getattr(voice, "languages", [])),
                        "gender": getattr(voice, "gender", None),
                        "backend": "pyttsx3",
                        "selected": idx == 0,
                    }
                )
            return voices

        try:
            self._voices = self._run(task, timeout=30.0)
        except Exception as exc:  # pragma: no cover - platform dependent
            logger.warning("Could not enumerate TTS voices: %s", exc)
            self._voices = []
        return self._voices

    # --------------------------------------------------------- synthesis
    def synthesize(
        self,
        text: str,
        *,
        voice_id: str | None = None,
        rate: int | None = None,
    ) -> dict:
        text = (text or "").strip()
        if not text:
            raise ValidationError("Text is empty.")
        if len(text) > self.settings.tts_max_chars:
            raise ValidationError(
                f"Text exceeds {self.settings.tts_max_chars} characters."
            )
        # Strip control characters but keep normal punctuation.
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        if not text:
            raise ValidationError("Text contains no speakable characters.")

        rate = int(rate) if rate is not None else int(self.settings.tts_rate)
        rate = max(80, min(320, rate))
        voice = voice_id or self.settings.tts_voice or ""
        key = hashlib.sha256(f"{text}|{voice}|{rate}".encode("utf-8")).hexdigest()[:20]
        path = self.cache_dir / f"{key}.wav"
        cached = path.exists() and path.stat().st_size > 44
        if cached:
            duration, sample_rate = _wave_info(path)
            return {
                "text": text,
                "filename": path.name,
                "audio_url": f"/api/tts/audio/{path.name}",
                "duration_s": duration,
                "sample_rate": sample_rate,
                "voice": voice or None,
                "rate": rate,
                "cached": True,
            }

        def task(engine: pyttsx3.Engine) -> None:
            engine.setProperty("rate", rate)
            if voice_id:
                engine.setProperty("voice", voice_id)
            engine.save_to_file(text, str(path))
            engine.runAndWait()

        try:
            self._run(task)
        except TTSError:
            raise
        except Exception as exc:  # pragma: no cover - platform dependent
            logger.exception("TTS synthesis failed")
            raise TTSError(
                "Speech synthesis failed on this machine.",
                detail=str(exc),
            ) from exc

        if not path.exists() or path.stat().st_size <= 44:
            raise TTSError("The speech engine produced no audio.")
        duration, sample_rate = _wave_info(path)
        return {
            "text": text,
            "filename": path.name,
            "audio_url": f"/api/tts/audio/{path.name}",
            "duration_s": duration,
            "sample_rate": sample_rate,
            "voice": voice or None,
            "rate": rate,
            "cached": False,
        }

    def audio_path(self, filename: str) -> Path:
        # Prevent path traversal: only allow the generated hash-based names.
        if not re.fullmatch(r"[a-f0-9]{20}\.wav", filename):
            raise ValidationError("Invalid audio filename.")
        path = self.cache_dir / filename
        if not path.exists():
            raise ValidationError("Audio file has expired or does not exist.")
        return path

    def clear_cache(self) -> int:
        count = 0
        for path in self.cache_dir.glob("*.wav"):
            try:
                path.unlink()
                count += 1
            except OSError:
                pass
        return count
