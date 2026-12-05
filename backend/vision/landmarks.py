"""MediaPipe Holistic landmark extraction.

MediaPipe 0.10.35 on Python 3.14 exposes the Tasks API only (the legacy
``mp.solutions`` namespace is not shipped in this wheel). We therefore use the
Holistic Landmarker task, which returns pose, both hands and face landmarks in
a single pass. Face landmarks are retained for future non-manual feature work
but are not yet part of the recognition vector.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

from backend.core.errors import ModelUnavailableError
from backend.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class LandmarkFrame:
    pose: np.ndarray | None = None          # (33, 4) x, y, z, visibility
    left_hand: np.ndarray | None = None     # (21, 3) x, y, z
    right_hand: np.ndarray | None = None    # (21, 3)
    face: np.ndarray | None = None          # (478, 3) when available
    timestamp_ms: int = 0

    @property
    def has_pose(self) -> bool:
        return self.pose is not None and len(self.pose) > 0

    @property
    def has_left_hand(self) -> bool:
        return self.left_hand is not None and len(self.left_hand) > 0

    @property
    def has_right_hand(self) -> bool:
        return self.right_hand is not None and len(self.right_hand) > 0

    @property
    def hands_visible(self) -> int:
        return int(self.has_left_hand) + int(self.has_right_hand)

    def status(self) -> dict:
        return {
            "pose": self.has_pose,
            "left_hand": self.has_left_hand,
            "right_hand": self.has_right_hand,
            "face": self.face is not None and len(self.face) > 0,
            "hands_visible": self.hands_visible,
        }


def _to_array(landmarks, width: int = 0) -> np.ndarray | None:
    if not landmarks:
        return None
    rows = []
    for lm in landmarks:
        rows.append(
            [
                float(getattr(lm, "x", 0.0)),
                float(getattr(lm, "y", 0.0)),
                float(getattr(lm, "z", 0.0)),
                float(getattr(lm, "visibility", 0.0) or 0.0),
            ]
        )
    arr = np.asarray(rows, dtype=np.float32)
    return arr


class LandmarkExtractor:
    """One MediaPipe Holistic Landmarker instance.

    MediaPipe task objects are not thread-safe, so each live session gets its
    own extractor. Construction is cheap (~100 ms) relative to the model load
    of a neural recogniser.
    """

    def __init__(
        self,
        model_path: str | Path,
        *,
        min_pose_confidence: float = 0.5,
        min_hand_confidence: float = 0.5,
        running_mode: str = "VIDEO",
    ) -> None:
        model_path = Path(model_path)
        if not model_path.exists():
            raise ModelUnavailableError(
                "MediaPipe Holistic model is missing.",
                detail=(
                    f"Expected {model_path}. Run `python scripts/download_models.py` "
                    "to fetch the official MediaPipe task file."
                ),
            )
        self._lock = threading.Lock()
        self._closed = False
        self._model_path = model_path
        self._pose_confidence = min_pose_confidence
        self._hand_confidence = min_hand_confidence
        mode = (
            mp.tasks.vision.RunningMode.VIDEO
            if running_mode.upper() == "VIDEO"
            else mp.tasks.vision.RunningMode.IMAGE
        )
        self._mode = mode
        self._landmarker = self._create_landmarker()
        self._last_timestamp = -1
        self._last_shape: tuple[int, int] | None = None

    def _create_landmarker(self):
        options = mp.tasks.vision.HolisticLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(self._model_path)),
            running_mode=self._mode,
            min_pose_detection_confidence=self._pose_confidence,
            min_pose_landmarks_confidence=self._pose_confidence,
            min_hand_landmarks_confidence=self._hand_confidence,
            output_face_blendshapes=False,
            output_segmentation_mask=False,
        )
        return mp.tasks.vision.HolisticLandmarker.create_from_options(options)

    def _reset_graph(self) -> None:
        """Recreate the task graph after a frame-size change.

        MediaPipe's VIDEO graph keeps segmentation state sized to the previous
        frame; feeding a different resolution aborts the graph. Rebuilding it
        keeps a live session alive if the browser changes camera resolution.
        """

        try:
            self._landmarker.close()
        except Exception:  # pragma: no cover - best-effort cleanup
            pass
        self._landmarker = self._create_landmarker()
        self._last_timestamp = -1

    def process(self, frame_bgr: np.ndarray, timestamp_ms: int | None = None) -> LandmarkFrame:
        if self._closed:
            raise RuntimeError("LandmarkExtractor is closed")
        if frame_bgr is None or frame_bgr.size == 0:
            raise ValueError("empty frame")
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb = np.ascontiguousarray(rgb)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        with self._lock:
            shape = (int(frame_bgr.shape[0]), int(frame_bgr.shape[1]))
            if self._last_shape is not None and shape != self._last_shape:
                self._reset_graph()
            self._last_shape = shape
            if self._mode == mp.tasks.vision.RunningMode.VIDEO:
                ts = int(timestamp_ms if timestamp_ms is not None else self._last_timestamp + 33)
                if ts <= self._last_timestamp:
                    ts = self._last_timestamp + 1
                self._last_timestamp = ts
                result = self._landmarker.detect_for_video(image, ts)
            else:
                ts = int(timestamp_ms or 0)
                result = self._landmarker.detect(image)
        return LandmarkFrame(
            pose=_to_array(result.pose_landmarks),
            left_hand=_to_array(result.left_hand_landmarks),
            right_hand=_to_array(result.right_hand_landmarks),
            face=_to_array(result.face_landmarks),
            timestamp_ms=int(ts),
        )

    def close(self) -> None:
        if not self._closed:
            try:
                self._landmarker.close()
            finally:
                self._closed = True

    def __enter__(self) -> "LandmarkExtractor":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
