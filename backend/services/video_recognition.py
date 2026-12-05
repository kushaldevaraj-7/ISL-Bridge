"""Prerecorded-video inference (demo mode without a live camera)."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from backend.config import Settings
from backend.core.errors import MediaError
from backend.recognition.engine import ContinuousRecognitionEngine
from backend.recognition.features import features_from_landmarks
from backend.recognition.template_engine import TemplateRecognizer
from backend.vision.landmarks import LandmarkExtractor


def analyze_video(
    data: bytes,
    filename: str,
    *,
    settings: Settings,
    recognizer: TemplateRecognizer,
    max_seconds: float = 90.0,
    frame_stride: int = 1,
    write_annotated: bool = False,
) -> dict:
    if not data:
        raise MediaError("Uploaded video is empty.")
    suffix = Path(filename or "video.mp4").suffix or ".mp4"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        tmp.write(data)
        tmp.close()
        cap = cv2.VideoCapture(str(tmp_path))
        if not cap.isOpened():
            raise MediaError("Could not open the uploaded video.")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        fps = max(5.0, min(float(fps), 120.0))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        max_frames = int(max_seconds * fps)

        engine = ContinuousRecognitionEngine(settings, recognizer)
        extractor = LandmarkExtractor(
            settings.mediapipe_model,
            min_pose_confidence=settings.landmark_min_pose_confidence,
            min_hand_confidence=settings.landmark_min_hand_confidence,
            running_mode="VIDEO",
        )
        writer = None
        out_path = None
        if write_annotated and width and height:
            out_path = settings.upload_dir / (tmp_path.stem + "_annotated.mp4")
            writer = cv2.VideoWriter(
                str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
            )

        frames = 0
        hands_frames = 0
        pose_frames = 0
        events: list[dict] = []
        start = time.perf_counter()
        try:
            for frame_idx in range(min(total, max_frames) if total else max_frames):
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % max(1, frame_stride) != 0:
                    continue
                frames += 1
                ts = int(frame_idx * 1000.0 / fps)
                landmarks = extractor.process(frame, ts)
                if landmarks.has_pose:
                    pose_frames += 1
                if landmarks.hands_visible:
                    hands_frames += 1
                feature = features_from_landmarks(landmarks)
                snapshot = engine.add_frame(landmarks, feature, ts)
                events.extend(snapshot.get("events", []))
                if writer is not None:
                    from backend.vision.drawing import draw_landmarks

                    writer.write(draw_landmarks(frame, landmarks))
        finally:
            extractor.close()
            cap.release()
            if writer is not None:
                writer.release()
        elapsed = time.perf_counter() - start
        final = engine.finalize()
        return {
            "mode": "prerecorded-video",
            "filename": Path(filename).name,
            "video": {
                "fps": round(fps, 2),
                "width": width,
                "height": height,
                "frames_available": total,
                "frames_processed": frames,
                "duration_s": round(total / fps, 2) if total else None,
            },
            "execution": {
                "processing_s": round(elapsed, 3),
                "processing_fps": round(frames / elapsed, 2) if elapsed else 0.0,
                "frame_stride": frame_stride,
            },
            "detection": {
                "pose_frame_ratio": round(pose_frames / frames, 3) if frames else 0.0,
                "hand_frame_ratio": round(hands_frames / frames, 3) if frames else 0.0,
            },
            "result": final,
            "events": events,
            "annotated_video_url": (
                f"/api/recognition/annotated/{out_path.name}" if out_path and out_path.exists() else None
            ),
            "warnings": _warnings(frames, hands_frames, final),
        }
    finally:
        tmp_path.unlink(missing_ok=True)


def extract_features_from_video(
    data: bytes,
    filename: str,
    *,
    settings: Settings,
    max_seconds: float = 30.0,
    frame_stride: int = 1,
) -> dict:
    """Extract a landmark feature sequence from a video for enrolment."""

    if not data:
        raise MediaError("Uploaded video is empty.")
    suffix = Path(filename or "video.mp4").suffix or ".mp4"
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp_path = Path(tmp.name)
    try:
        tmp.write(data)
        tmp.close()
        cap = cv2.VideoCapture(str(tmp_path))
        if not cap.isOpened():
            raise MediaError("Could not open the uploaded video.")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        fps = max(5.0, min(float(fps), 120.0))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        max_frames = int(max_seconds * fps)
        extractor = LandmarkExtractor(
            settings.mediapipe_model,
            min_pose_confidence=settings.landmark_min_pose_confidence,
            min_hand_confidence=settings.landmark_min_hand_confidence,
            running_mode="VIDEO",
        )
        features: list[np.ndarray] = []
        timestamps: list[int] = []
        pose_frames = 0
        hand_frames = 0
        try:
            limit = min(total, max_frames) if total else max_frames
            for frame_idx in range(limit):
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % max(1, frame_stride) != 0:
                    continue
                ts = int(frame_idx * 1000.0 / fps)
                landmarks = extractor.process(frame, ts)
                if landmarks.has_pose:
                    pose_frames += 1
                if landmarks.hands_visible:
                    hand_frames += 1
                features.append(features_from_landmarks(landmarks))
                timestamps.append(ts)
        finally:
            extractor.close()
            cap.release()
        if not features:
            raise MediaError("No frames could be decoded from the video.")
        return {
            "features": np.stack(features).astype(np.float32),
            "timestamps": timestamps,
            "fps": fps,
            "frames": len(features),
            "pose_frame_ratio": pose_frames / len(features),
            "hand_frame_ratio": hand_frames / len(features),
        }
    finally:
        tmp_path.unlink(missing_ok=True)


def _warnings(frames: int, hands_frames: int, final: dict) -> list[str]:
    warnings: list[str] = []
    if frames == 0:
        warnings.append("No video frames were decoded.")
    if frames and hands_frames / frames < 0.25:
        warnings.append(
            "Hands were detected in fewer than 25% of frames. Check framing, lighting "
            "and whether the full upper body is visible."
        )
    if not final.get("glosses"):
        warnings.append(
            "No signs were recognised. The recogniser needs enrolled signs, clear "
            "movement and a signed vocabulary that matches the enrolment labels."
        )
    return warnings
