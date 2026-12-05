"""Shared deterministic fixtures for the test-suite.

The helpers build synthetic landmark frames and landmark sequences. They do
not pretend to be sign-language data; they only exercise the geometric code
paths (normalisation, segmentation, DTW, persistence) deterministically.
"""

from __future__ import annotations

import cv2
import numpy as np

from backend.vision.landmarks import LandmarkFrame

POSE_COUNT = 33
HAND_COUNT = 21


def make_landmarks(
    *,
    wrist_dx: float = 0.0,
    wrist_dy: float = 0.0,
    left_hand: bool = True,
    right_hand: bool = True,
    pose: bool = True,
    timestamp_ms: int = 0,
    scale: float = 1.0,
    offset: tuple[float, float] = (0.0, 0.0),
) -> LandmarkFrame:
    """Return a plausible upper-body landmark frame with controllable wrists."""

    if not pose:
        return LandmarkFrame(timestamp_ms=timestamp_ms)

    points = np.zeros((POSE_COUNT, 4), dtype=np.float32)
    points[:, 3] = 1.0
    points[0] = [0.5, 0.22, 0.0, 1.0]      # nose
    points[11] = [0.40, 0.42, 0.0, 1.0]    # left shoulder
    points[12] = [0.60, 0.42, 0.0, 1.0]    # right shoulder
    points[13] = [0.34, 0.58, 0.0, 1.0]    # left elbow
    points[14] = [0.66, 0.58, 0.0, 1.0]    # right elbow
    points[15] = [0.34 + wrist_dx, 0.72 + wrist_dy, 0.0, 1.0]
    points[16] = [0.66 + wrist_dx, 0.72 + wrist_dy, 0.0, 1.0]
    points[23] = [0.42, 0.80, 0.0, 1.0]    # left hip
    points[24] = [0.58, 0.80, 0.0, 1.0]    # right hip

    points[:, :3] = points[:, :3] * scale
    points[:, 0] += offset[0]
    points[:, 1] += offset[1]

    def hand(seed: int) -> np.ndarray:
        rng = np.random.default_rng(seed)
        base = rng.normal(0.0, 0.004, size=(HAND_COUNT, 3)).astype(np.float32)
        base[:, 2] = 0.0
        return (base * scale).astype(np.float32)

    return LandmarkFrame(
        pose=points,
        left_hand=hand(1) if left_hand else None,
        right_hand=hand(2) if right_hand else None,
        timestamp_ms=timestamp_ms,
    )


def feature_sequence(
    frames: int = 24,
    *,
    dim: int = 165,
    seed: int = 7,
    value: float | None = None,
) -> np.ndarray:
    """Deterministic (T, D) landmark-feature sequence."""

    if value is not None:
        return np.full((frames, dim), value, dtype=np.float32)
    rng = np.random.default_rng(seed)
    base = rng.normal(0.0, 0.05, size=(1, dim)).astype(np.float32)
    drift = np.linspace(0.0, 0.08, frames, dtype=np.float32)[:, None]
    return (base + drift).astype(np.float32)


def motion_sequence(
    bursts: int = 1,
    *,
    move_frames: int = 10,
    still_frames: int = 8,
    step: float = 0.03,
) -> np.ndarray:
    """Feature sequence with separated wrist-motion bursts.

    The layout matches ``backend.recognition.features``: pose point 5 is the
    left wrist (x, y at offsets 20..21) and point 6 the right wrist (24..25).
    """

    rows: list[np.ndarray] = []
    for _ in range(bursts):
        for i in range(move_frames):
            row = np.zeros(165, dtype=np.float32)
            row[20:22] = [0.34 + step * i, 0.72]
            row[24:26] = [0.66 + step * i, 0.72]
            rows.append(row)
        for _ in range(still_frames):
            row = np.zeros(165, dtype=np.float32)
            row[20:22] = [0.34 + step * (move_frames - 1), 0.72]
            row[24:26] = [0.66 + step * (move_frames - 1), 0.72]
            rows.append(row)
    return np.stack(rows).astype(np.float32)


def encode_jpeg(width: int = 320, height: int = 240, seed: int = 3) -> bytes:
    rng = np.random.default_rng(seed)
    image = rng.integers(30, 200, size=(height, width, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    return encoded.tobytes()


def write_tiny_video(path, *, frames: int = 8, size: tuple[int, int] = (96, 96)) -> str:
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, size
    )
    assert writer.isOpened(), "OpenCV could not create a test video"
    rng = np.random.default_rng(11)
    for _ in range(frames):
        frame = rng.integers(40, 180, size=(size[1], size[0], 3), dtype=np.uint8)
        writer.write(frame)
    writer.release()
    return str(path)
