"""Lightweight landmark drawing without the removed legacy MediaPipe helpers."""

from __future__ import annotations

import cv2
import numpy as np

from backend.vision.landmarks import LandmarkFrame

POSE_UPPER_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (11, 12),   # shoulders
    (11, 13),   # left shoulder - elbow
    (13, 15),   # left elbow - wrist
    (12, 14),   # right shoulder - elbow
    (14, 16),   # right elbow - wrist
    (11, 23),   # left shoulder - hip
    (12, 24),   # right shoulder - hip
    (23, 24),   # hips
)

HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

POSE_COLOR = (196, 196, 60)      # teal-ish BGR
LEFT_COLOR = (80, 190, 255)      # amber
RIGHT_COLOR = (255, 150, 70)     # blue
NOSE_COLOR = (120, 220, 120)


def _px(point: np.ndarray, w: int, h: int) -> tuple[int, int]:
    x = int(np.clip(point[0], 0.0, 1.0) * (w - 1))
    y = int(np.clip(point[1], 0.0, 1.0) * (h - 1))
    return x, y


def _draw_hand(
    frame: np.ndarray,
    hand: np.ndarray | None,
    color: tuple[int, int, int],
    label: str,
) -> None:
    if hand is None or len(hand) < 21:
        return
    h, w = frame.shape[:2]
    for a, b in HAND_CONNECTIONS:
        cv2.line(frame, _px(hand[a], w, h), _px(hand[b], w, h), color, 2, cv2.LINE_AA)
    for idx in range(21):
        radius = 4 if idx in (0, 4, 8, 12, 16, 20) else 2
        cv2.circle(frame, _px(hand[idx], w, h), radius, color, -1, cv2.LINE_AA)
    x, y = _px(hand[0], w, h)
    cv2.putText(
        frame, label, (x + 6, y - 6), cv2.FONT_HERSHEY_SIMPLEX,
        0.5, color, 1, cv2.LINE_AA,
    )


def draw_landmarks(
    frame: np.ndarray,
    landmarks: LandmarkFrame,
    *,
    show_pose: bool = True,
    show_hands: bool = True,
    dim: bool = False,
) -> np.ndarray:
    """Return an annotated copy of ``frame`` (BGR)."""

    out = frame.copy()
    overlay = out.copy()
    h, w = out.shape[:2]

    if show_pose and landmarks.pose is not None and len(landmarks.pose) >= 25:
        pose = landmarks.pose
        for a, b in POSE_UPPER_CONNECTIONS:
            if pose[a][3] < 0.25 or pose[b][3] < 0.25:
                continue
            cv2.line(overlay, _px(pose[a], w, h), _px(pose[b], w, h), POSE_COLOR, 3, cv2.LINE_AA)
        for idx in (0, 11, 12, 13, 14, 15, 16, 23, 24):
            if pose[idx][3] < 0.25:
                continue
            color = NOSE_COLOR if idx == 0 else POSE_COLOR
            cv2.circle(overlay, _px(pose[idx], w, h), 4, color, -1, cv2.LINE_AA)

    if show_hands:
        _draw_hand(overlay, landmarks.left_hand, LEFT_COLOR, "L")
        _draw_hand(overlay, landmarks.right_hand, RIGHT_COLOR, "R")

    alpha = 0.82 if dim else 0.95
    cv2.addWeighted(overlay, alpha, out, 1 - alpha, 0, out)
    return out
