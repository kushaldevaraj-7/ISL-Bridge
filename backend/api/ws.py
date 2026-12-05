"""Live webcam WebSocket: frame in, annotated frame + recognition state out."""

from __future__ import annotations

import base64
import time

import cv2
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.core.errors import ISLException
from backend.core.logging import get_logger
from backend.preprocessing.enhancement import enhance_frame
from backend.recognition.engine import ContinuousRecognitionEngine
from backend.recognition.features import features_from_landmarks
from backend.vision.drawing import draw_landmarks
from backend.vision.landmarks import LandmarkExtractor

router = APIRouter(tags=["live"])
logger = get_logger(__name__)

MAX_ENROLL_FRAMES = 300


def _truthy(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.lower() not in {"0", "false", "off", "no"}


@router.websocket("/ws/recognize")
async def recognize_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    services = websocket.app.state.services
    settings = services.settings
    query = websocket.query_params
    mode = (query.get("mode") or "recognize").lower()
    enhance_mode = (query.get("enhance") or "auto").lower()
    denoise_mode = (query.get("denoise") or "auto").lower()
    signer = (query.get("signer") or "").strip()
    if enhance_mode not in {"off", "auto", "on"}:
        enhance_mode = "auto"
    if denoise_mode not in {"off", "auto", "on"}:
        denoise_mode = "auto"

    try:
        extractor = LandmarkExtractor(
            settings.mediapipe_model,
            min_pose_confidence=settings.landmark_min_pose_confidence,
            min_hand_confidence=settings.landmark_min_hand_confidence,
            running_mode="VIDEO",
        )
    except Exception as exc:
        logger.exception("Could not start MediaPipe")
        await websocket.send_json(
            {"type": "error", "message": f"Landmark model unavailable: {exc}"}
        )
        await websocket.close(code=1011)
        return

    recognizer = services.vocabulary.get_recognizer()
    engine = (
        ContinuousRecognitionEngine(settings, recognizer)
        if mode != "enroll"
        else None
    )
    enroll_features: list[np.ndarray] = []
    enroll_timestamps: list[int] = []
    started = time.monotonic()
    last_frame_time: float | None = None
    fps_ema = 0.0

    # --- Temporary log-only freeze diagnosis (added Nov 9 2026) -------------
    # Three throttled checkpoints bracket the frame pipeline:
    #   frame-received -> processing-complete -> reply-sent
    # Each checkpoint has its OWN 2-second suppression window (keyed by
    # label), so one checkpoint can never suppress another: processing-
    # completing immediately before send_json no longer hides reply-sent.
    # The first occurrence of each label logs immediately (gap 0.00).
    last_diag_log: dict[str, float] = {}

    def log_diag(checkpoint: str, *, size: int = 0, total_ms: float = 0.0) -> None:
        now = time.monotonic()
        prev = last_diag_log.get(checkpoint)
        if prev is not None and now - prev < 2.0:
            return
        gap = 0.0 if prev is None else now - prev
        last_diag_log[checkpoint] = now
        logger.info(
            "LIVE-DIAG %s  size=%s total_ms=%.2f  gap_since_prev_%s=%.2fs",
            checkpoint, size, total_ms, checkpoint.replace("-", "_"), gap,
        )
    # ------------------------------------------------------------------------

    last_enrollment: dict | None = None

    await websocket.send_json(
        {
            "type": "ready",
            "mode": mode,
            "vocabulary": {
                "labels": recognizer.labels,
                "samples": recognizer.sample_count,
                "enabled": recognizer.enabled,
            },
            "enhancement": enhance_mode,
            "denoise": denoise_mode,
            "privacy": "Frames are processed in memory and are not stored.",
        }
    )

    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break

            if message.get("text") is not None:
                payload = message["text"]
                try:
                    import json

                    command = json.loads(payload)
                except Exception:
                    await websocket.send_json(
                        {"type": "error", "message": "Invalid JSON command."}
                    )
                    continue
                cmd_type = command.get("type")
                if cmd_type == "config":
                    if command.get("enhance") in {"off", "auto", "on"}:
                        enhance_mode = command["enhance"]
                    if command.get("denoise") in {"off", "auto", "on"}:
                        denoise_mode = command["denoise"]
                    await websocket.send_json(
                        {
                            "type": "config",
                            "enhance": enhance_mode,
                            "denoise": denoise_mode,
                        }
                    )
                elif cmd_type == "clear" and engine is not None:
                    snapshot = engine.clear()
                    await websocket.send_json({"type": "cleared", "recognition": snapshot})
                elif cmd_type == "finalize" and engine is not None:
                    snapshot = engine.finalize()
                    await websocket.send_json({"type": "finalized", "recognition": snapshot})
                elif cmd_type == "enroll_commit":
                    label = str(command.get("label") or "").strip()
                    if mode != "enroll":
                        await websocket.send_json(
                            {"type": "error", "message": "Session is not in enrolment mode."}
                        )
                        continue
                    if len(enroll_features) < settings.segment_min_frames:
                        await websocket.send_json(
                            {
                                "type": "error",
                                "message": (
                                    f"Only {len(enroll_features)} frames captured. "
                                    "Record a longer demonstration."
                                ),
                                "enrollment": {"frames": len(enroll_features)},
                            }
                        )
                        continue
                    try:
                        features = np.stack(enroll_features).astype(np.float32)
                        result = services.enrollment.enrol(
                            label,
                            features,
                            signer=signer,
                            source="live-enrollment",
                        )
                        last_enrollment = result.to_dict()
                        await websocket.send_json(
                            {
                                "type": "enrollment_result",
                                "result": last_enrollment,
                                "vocabulary": services.vocabulary.info(),
                            }
                        )
                    except ISLException as exc:
                        await websocket.send_json(
                            {"type": "error", "message": exc.message, "detail": exc.detail}
                        )
                    finally:
                        enroll_features.clear()
                        enroll_timestamps.clear()
                elif cmd_type == "enroll_clear":
                    enroll_features.clear()
                    enroll_timestamps.clear()
                    await websocket.send_json(
                        {"type": "enroll_cleared", "enrollment": {"frames": 0}}
                    )
                else:
                    await websocket.send_json(
                        {"type": "error", "message": f"Unknown command '{cmd_type}'."}
                    )
                continue

            raw = message.get("bytes")
            if raw is None:
                continue
            log_diag("frame-received", size=len(raw))
            if len(raw) > settings.max_frame_bytes:
                await websocket.send_json(
                    {"type": "error", "message": "Frame exceeds the size limit."}
                )
                continue

            t_start = time.perf_counter()
            now = time.monotonic()
            if last_frame_time is not None:
                dt = max(now - last_frame_time, 1e-3)
                fps_ema = 0.85 * fps_ema + 0.15 * (1.0 / dt) if fps_ema else 1.0 / dt
            last_frame_time = now

            arr = np.frombuffer(raw, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                await websocket.send_json(
                    {"type": "error", "message": "Could not decode JPEG frame."}
                )
                continue

            # Bound the long side to keep CPU inference predictable on the
            # target laptop; 720 px preserves finger detail for MediaPipe.
            h, w = frame.shape[:2]
            if max(h, w) > 720:
                scale = 720.0 / max(h, w)
                frame = cv2.resize(
                    frame, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA
                )

            try:
                enhanced = enhance_frame(
                    frame,
                    mode=enhance_mode,
                    denoise_mode=denoise_mode,
                    dim_threshold=settings.low_light_threshold,
                    very_dark_threshold=settings.very_dark_threshold,
                    target_mean=settings.enhance_target_mean,
                    clip_limit=settings.clahe_clip_limit,
                    tile_grid=settings.clahe_tile_grid,
                )
            except Exception as exc:
                logger.warning("Enhancement failed: %s", exc)
                await websocket.send_json(
                    {"type": "error", "message": f"Enhancement failed: {exc}"}
                )
                continue

            t_landmark = time.perf_counter()
            ts = int((time.monotonic() - started) * 1000)
            try:
                landmarks = extractor.process(enhanced.image, ts)
            except Exception as exc:
                logger.exception("Landmark extraction failed")
                await websocket.send_json(
                    {"type": "error", "message": f"Landmark extraction failed: {exc}"}
                )
                continue
            landmark_ms = (time.perf_counter() - t_landmark) * 1000
            feature = features_from_landmarks(landmarks)

            recognition = None
            enrollment = None
            if engine is not None:
                recognition = engine.add_frame(landmarks, feature, ts)
            else:
                enroll_features.append(feature)
                enroll_timestamps.append(ts)
                if len(enroll_features) > MAX_ENROLL_FRAMES:
                    enroll_features.pop(0)
                    enroll_timestamps.pop(0)
                enrollment = {
                    "frames": len(enroll_features),
                    "max_frames": MAX_ENROLL_FRAMES,
                    "last_result": last_enrollment,
                }

            annotated = draw_landmarks(enhanced.image, landmarks)
            t_encode = time.perf_counter()
            ok, encoded = cv2.imencode(
                ".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), settings.jpeg_quality]
            )
            if not ok:
                await websocket.send_json(
                    {"type": "error", "message": "Could not encode output frame."}
                )
                continue
            encode_ms = (time.perf_counter() - t_encode) * 1000
            payload = base64.b64encode(encoded.tobytes()).decode("ascii")
            total_ms = (time.perf_counter() - t_start) * 1000
            log_diag("processing-complete", size=len(raw), total_ms=total_ms)

            await websocket.send_json(
                {
                    "type": "frame",
                    "mode": mode,
                    "frame": payload,
                    "lighting": enhanced.summary(),
                    "landmarks": landmarks.status(),
                    "recognition": recognition,
                    "enrollment": enrollment,
                    "timing": {
                        "total_ms": round(total_ms, 2),
                        "enhance_ms": round(enhanced.processing_ms, 2),
                        "landmark_ms": round(landmark_ms, 2),
                        "encode_ms": round(encode_ms, 2),
                        "fps_ema": round(fps_ema, 2),
                    },
                }
            )
            log_diag("reply-sent")
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("Live recognition session crashed")
    finally:
        extractor.close()
        try:
            await websocket.close()
        except Exception:
            pass
