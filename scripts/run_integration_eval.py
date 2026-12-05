"""End-to-end integration check of the running application.

The script starts the real FastAPI app in-process with an isolated temporary
data directory, then exercises the actual HTTP and WebSocket endpoints:

* health and configuration;
* speech-to-sign phrase matching (including honest unsupported clips);
* text-to-speech synthesis and audio retrieval;
* live recognition WebSocket with real ISL-CSLTR frames;
* prerecorded-video analysis with real ISL frames;
* recognition-history persistence.

Browser-only parts (microphone speech recognition, webcam capture) cannot be
automated without devices and are listed as not measured rather than guessed.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Isolate every mutable store before importing the app.
TMP = Path(tempfile.mkdtemp(prefix="isl-integration-"))
DATA = TMP / "data"
LIBRARY = TMP / "library"
EXPERIMENTS = TMP / "experiments"
ENROLLMENT = TMP / "enrollment"
UPLOADS = TMP / "uploads"
for folder in (DATA, EXPERIMENTS, ENROLLMENT, UPLOADS):
    folder.mkdir(parents=True, exist_ok=True)
shutil.copytree(ROOT / "isl_library", LIBRARY, dirs_exist_ok=True)
import os  # noqa: E402

os.environ["ISL_DATA_DIR"] = str(DATA)
os.environ["ISL_MODELS_DIR"] = str(ROOT / "models" / "checkpoints")
os.environ["ISL_ENROLLMENT_DIR"] = str(ENROLLMENT)
os.environ["ISL_LIBRARY_DIR"] = str(LIBRARY)
os.environ["ISL_EXPERIMENTS_DIR"] = str(EXPERIMENTS)
os.environ["ISL_FRONTEND_DIST"] = str(ROOT / "frontend" / "dist")

from scripts._common import (  # noqa: E402
    DEFAULT_ZIP,
    append_experiment_log,
    hardware_info,
    iso_now,
    load_sentence_sequence,
    load_word_frames,
    write_json,
)

from fastapi.testclient import TestClient  # noqa: E402

from backend.main import app  # noqa: E402


def add_step(
    steps: list[dict],
    name: str,
    passed: bool,
    *,
    latency_ms: float | None = None,
    details: dict | None = None,
    error: str | None = None,
) -> None:
    steps.append(
        {
            "step": name,
            "passed": bool(passed),
            "latency_ms": None if latency_ms is None else round(latency_ms, 2),
            "details": details or {},
            "error": error,
        }
    )


def jpeg_bytes(image: np.ndarray, quality: int = 80) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("JPEG encoding failed")
    return encoded.tobytes()


def main() -> int:
    frames, frame_source = load_word_frames(DEFAULT_ZIP, limit=3, size=(640, 480))
    sentence, sentence_source = load_sentence_sequence(
        DEFAULT_ZIP, frames=12, size=(640, 480)
    )
    if not frames or not sentence:
        print("No frames available for integration testing.", file=sys.stderr)
        shutil.rmtree(TMP, ignore_errors=True)
        return 1

    steps: list[dict] = []
    try:
        with TestClient(app) as client:
            # ---------------------------------------------------- health
            started = time.perf_counter()
            try:
                response = client.get("/api/health")
                latency = (time.perf_counter() - started) * 1000
                body = response.json()
                add_step(
                    steps,
                    "REST health and component status",
                    response.status_code == 200
                    and body.get("status") == "ok"
                    and body["components"]["mediapipe_model"]["ok"],
                    latency_ms=latency,
                    details={
                        "status": body.get("status"),
                        "recognizer": body["components"]["recognizer"]["kind"],
                        "tts_voices": body["components"]["speech_synthesis"]["voices"],
                        "library_phrases": body["components"]["library"]["phrases"],
                    },
                )
            except Exception as exc:
                add_step(steps, "REST health and component status", False, error=str(exc))

            # ---------------------------------------------- speech -> sign
            started = time.perf_counter()
            try:
                response = client.post("/api/library/match", json={"text": "Thank you"})
                latency = (time.perf_counter() - started) * 1000
                body = response.json()
                add_step(
                    steps,
                    "Speech text -> ISL phrase match (backend)",
                    response.status_code == 200
                    and body.get("matched") is True
                    and body.get("score") == 1.0,
                    latency_ms=latency,
                    details={
                        "phrase": body.get("phrase", {}).get("text"),
                        "score": body.get("score"),
                        "supported": body.get("supported"),
                        "honest_reason": body.get("reason"),
                    },
                )
            except Exception as exc:
                add_step(steps, "Speech text -> ISL phrase match (backend)", False, error=str(exc))

            # ------------------------------------------------ text -> speech
            started = time.perf_counter()
            try:
                response = client.post(
                    "/api/tts",
                    json={"text": "Hello, welcome to ISL Bridge.", "rate": 170},
                )
                latency = (time.perf_counter() - started) * 1000
                body = response.json()
                audio = client.get(body["audio_url"]) if "audio_url" in body else None
                add_step(
                    steps,
                    "Text -> speech synthesis and audio playback",
                    response.status_code == 200
                    and audio is not None
                    and audio.status_code == 200
                    and audio.content[:4] == b"RIFF",
                    latency_ms=latency,
                    details={
                        "duration_s": body.get("duration_s"),
                        "sample_rate": body.get("sample_rate"),
                        "audio_bytes": len(audio.content) if audio is not None else 0,
                        "backend": "pyttsx3/SAPI5",
                    },
                )
            except Exception as exc:
                add_step(steps, "Text -> speech synthesis and audio playback", False, error=str(exc))
            finally:
                try:
                    client.delete("/api/tts/cache")
                except Exception:
                    pass

            # ------------------------------------------- live recognition WS
            wall_times: list[float] = []
            server_times: list[float] = []
            pose_frames = 0
            hand_frames = 0
            ws_started = time.perf_counter()
            try:
                with client.websocket_connect(
                    "/ws/recognize?mode=recognize&enhance=auto&denoise=auto"
                ) as socket:
                    ready = socket.receive_json()
                    if ready.get("type") != "ready":
                        raise RuntimeError(f"unexpected handshake: {ready}")
                    for frame in frames:
                        started = time.perf_counter()
                        socket.send_bytes(jpeg_bytes(frame["image"]))
                        message = socket.receive_json()
                        wall_times.append((time.perf_counter() - started) * 1000)
                        if message.get("type") != "frame":
                            raise RuntimeError(f"unexpected frame message: {message}")
                        server_times.append(float(message["timing"]["total_ms"]))
                        pose_frames += int(bool(message["landmarks"]["pose"]))
                        hand_frames += int(message["landmarks"]["hands_visible"] > 0)
                add_step(
                    steps,
                    "Live WebSocket frame round-trip (real ISL frames)",
                    len(wall_times) == len(frames),
                    latency_ms=sum(wall_times) / len(wall_times),
                    details={
                        "frames": len(wall_times),
                        "server_total_ms_mean": round(
                            float(np.mean(server_times)), 2
                        ),
                        "server_total_ms_max": round(float(np.max(server_times)), 2),
                        "pose_frames": pose_frames,
                        "frames_with_hands": hand_frames,
                        "note": "Recognition output is empty until signs are enrolled; the pipeline itself is exercised.",
                    },
                )
            except Exception as exc:
                add_step(
                    steps,
                    "Live WebSocket frame round-trip (real ISL frames)",
                    False,
                    latency_ms=(time.perf_counter() - ws_started) * 1000,
                    error=str(exc),
                )

            # ------------------------------------------ prerecorded video
            video_path = TMP / "integration_clip.mp4"
            writer = cv2.VideoWriter(
                str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (640, 480)
            )
            for image in sentence:
                writer.write(image)
            writer.release()
            started = time.perf_counter()
            try:
                with video_path.open("rb") as handle:
                    response = client.post(
                        "/api/recognition/analyze-video",
                        files={"file": ("integration_clip.mp4", handle.read(), "video/mp4")},
                        data={"frame_stride": "2"},
                    )
                latency = (time.perf_counter() - started) * 1000
                body = response.json()
                add_step(
                    steps,
                    "Prerecorded ISL video analysis",
                    response.status_code == 200
                    and body.get("mode") == "prerecorded-video"
                    and body["video"]["frames_processed"] >= 1,
                    latency_ms=latency,
                    details={
                        "frames_processed": body.get("video", {}).get("frames_processed"),
                        "pose_frame_ratio": body.get("detection", {}).get("pose_frame_ratio"),
                        "hand_frame_ratio": body.get("detection", {}).get("hand_frame_ratio"),
                        "glosses": body.get("result", {}).get("glosses"),
                        "warnings": body.get("warnings", [])[:2],
                    },
                )
            except Exception as exc:
                add_step(steps, "Prerecorded ISL video analysis", False, error=str(exc))

            # --------------------------------------------------- history
            started = time.perf_counter()
            try:
                created = client.post(
                    "/api/history",
                    json={
                        "text": "Hello thank you",
                        "glosses": ["HELLO", "THANK_YOU"],
                        "status": "manual",
                        "source": "manual",
                    },
                )
                listed = client.get("/api/history")
                cleared = client.delete("/api/history")
                latency = (time.perf_counter() - started) * 1000
                add_step(
                    steps,
                    "Recognition history create/list/clear",
                    created.status_code == 201
                    and listed.json()["total"] >= 1
                    and cleared.status_code == 200,
                    latency_ms=latency,
                    details={
                        "created_id": created.json().get("id"),
                        "listed": listed.json().get("total"),
                        "cleared": cleared.json().get("deleted"),
                    },
                )
            except Exception as exc:
                add_step(steps, "Recognition history create/list/clear", False, error=str(exc))

            # ------------------------------------------------ evaluation API
            started = time.perf_counter()
            try:
                response = client.get("/api/evaluation")
                latency = (time.perf_counter() - started) * 1000
                body = response.json()
                add_step(
                    steps,
                    "Evaluation endpoint reports measured/not-run honestly",
                    response.status_code == 200
                    and "recognition_eval" in body.get("not_run", []),
                    latency_ms=latency,
                    details={"not_run": body.get("not_run"), "results_dir": body.get("results_dir")},
                )
            except Exception as exc:
                add_step(steps, "Evaluation endpoint reports measured/not-run honestly", False, error=str(exc))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)

    passed = sum(1 for step in steps if step["passed"])
    payload = {
        "generated_at": iso_now(),
        "experiment": "integration_eval",
        "status": "measured",
        "frame_source": {
            "word_frames": frame_source,
            "sentence_sequence": sentence_source,
        },
        "hardware": hardware_info(),
        "protocol": (
            "The real FastAPI app was started in-process with an isolated data "
            "directory and exercised through its HTTP/WebSocket interfaces."
        ),
        "steps": steps,
        "summary": {
            "steps": len(steps),
            "passed": passed,
            "failed": len(steps) - passed,
        },
        "not_automated": [
            "Browser microphone speech-recognition accuracy: Web Speech API is browser-side and no audio device is available to the script.",
            "Real webcam capture: no camera is available to the automation environment.",
            "Signed-word accuracy: requires enrolled signs; measured separately by scripts/evaluate_recognition.py.",
            "Real low-light footage: the low-light experiment uses controlled attenuation of real ISL frames.",
        ],
    }
    path = write_json("integration_eval.json", payload)
    append_experiment_log(
        "integration_eval",
        status="measured" if passed == len(steps) else "partial",
        outputs=[path.name],
        notes=f"{passed}/{len(steps)} end-to-end steps passed.",
        metrics={"passed": passed, "failed": len(steps) - passed},
    )
    print(f"Integration: {passed}/{len(steps)} steps passed")
    for step in steps:
        marker = "PASS" if step["passed"] else "FAIL"
        print(f"  [{marker}] {step['step']}" + (f" - {step['error']}" if step["error"] else ""))
    return 0 if passed == len(steps) else 2


if __name__ == "__main__":
    raise SystemExit(main())
