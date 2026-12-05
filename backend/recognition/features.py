"""Signer-normalised landmark features.

Feature layout (165 values)
---------------------------
pose (9 points x [x, y, z, visibility]) :
    nose, shoulders, elbows, wrists, hips
left hand (21 points x [x, y, z])        : relative to the left wrist
right hand (21 points x [x, y, z])       : relative to the right wrist
flags                                    : left present, right present, pose present

Translation invariance comes from subtracting the shoulder centre; scale
invariance comes from dividing by shoulder width. Hand landmarks are centred
on their own wrist so handshape is separated from arm position (the pose part
already encodes where the wrist is).
"""

from __future__ import annotations

import numpy as np

from backend.vision.landmarks import LandmarkFrame

POSE_POINTS: tuple[int, ...] = (0, 11, 12, 13, 14, 15, 16, 23, 24)
FEATURE_DIM = len(POSE_POINTS) * 4 + 2 * 21 * 3 + 3


def shoulder_frame(pose: np.ndarray) -> tuple[np.ndarray, float]:
    left = pose[11, :2]
    right = pose[12, :2]
    centre = (left + right) / 2.0
    scale = float(np.linalg.norm(left - right))
    if not np.isfinite(scale) or scale < 1e-3:
        # Fallback to a default torso width so a partially visible signer does
        # not produce enormous normalised coordinates.
        scale = 0.15
    return centre.astype(np.float32), scale


def _normalise_hand(hand: np.ndarray, scale: float) -> np.ndarray:
    wrist = hand[0, :3]
    out = (hand[:, :3] - wrist) / scale
    return out.astype(np.float32).reshape(-1)


def empty_feature() -> np.ndarray:
    return np.zeros(FEATURE_DIM, dtype=np.float32)


def features_from_landmarks(landmarks: LandmarkFrame) -> np.ndarray:
    if not landmarks.has_pose or len(landmarks.pose) < 25:
        return empty_feature()

    pose = landmarks.pose
    centre, scale = shoulder_frame(pose)
    parts: list[np.ndarray] = []

    pose_norm = pose[np.asarray(POSE_POINTS), :4].copy()
    pose_norm[:, 0] = (pose_norm[:, 0] - centre[0]) / scale
    pose_norm[:, 1] = (pose_norm[:, 1] - centre[1]) / scale
    pose_norm[:, 2] = pose_norm[:, 2] / scale
    pose_norm[:, 3] = np.clip(pose_norm[:, 3], 0.0, 1.0)
    parts.append(pose_norm.reshape(-1))

    left_present = float(landmarks.has_left_hand)
    right_present = float(landmarks.has_right_hand)
    if landmarks.has_left_hand:
        parts.append(_normalise_hand(landmarks.left_hand, scale))
    else:
        parts.append(np.zeros(21 * 3, dtype=np.float32))
    if landmarks.has_right_hand:
        parts.append(_normalise_hand(landmarks.right_hand, scale))
    else:
        parts.append(np.zeros(21 * 3, dtype=np.float32))
    parts.append(np.array([left_present, right_present, 1.0], dtype=np.float32))

    feature = np.concatenate(parts).astype(np.float32)
    if feature.shape[0] != FEATURE_DIM:  # defensive guard for model upgrades
        raise ValueError(f"expected feature dim {FEATURE_DIM}, got {feature.shape[0]}")
    return feature


def normalised_wrists(landmarks: LandmarkFrame) -> np.ndarray:
    """Return two (x, y) wrist positions in shoulder-normalised coordinates."""

    if not landmarks.has_pose or len(landmarks.pose) < 17:
        return np.zeros((2, 2), dtype=np.float32)
    centre, scale = shoulder_frame(landmarks.pose)
    wrists = landmarks.pose[[15, 16], :2]
    return ((wrists - centre) / scale).astype(np.float32)


def motion_energy(prev: LandmarkFrame | None, curr: LandmarkFrame) -> float:
    """Hand/arm motion magnitude, robust to a hand entering or leaving view."""

    if prev is None or not prev.has_pose or not curr.has_pose:
        return 0.0
    a = normalised_wrists(prev)
    b = normalised_wrists(curr)
    pose_delta = float(np.max(np.linalg.norm(b - a, axis=1)))

    hand_delta = 0.0
    for old, new, old_vis, new_vis in (
        (prev.left_hand, curr.left_hand, prev.has_left_hand, curr.has_left_hand),
        (prev.right_hand, curr.right_hand, prev.has_right_hand, curr.has_right_hand),
    ):
        if old_vis and new_vis:
            # Wrist-relative handshape movement (fingers) also counts.
            delta = float(np.mean(np.linalg.norm((old - old[0]) - (new - new[0]), axis=1)))
            hand_delta = max(hand_delta, delta)

    return float(max(pose_delta, hand_delta * 0.6))


def resample_sequence(features: np.ndarray, max_frames: int | None = None) -> np.ndarray:
    """Uniformly resample a (T, D) sequence, preserving first and last frames."""

    if features.ndim != 2:
        raise ValueError("features must be 2-D")
    if max_frames is None or len(features) <= max_frames:
        return features.astype(np.float32, copy=False)
    idx = np.linspace(0, len(features) - 1, max_frames).round().astype(int)
    return features[idx].astype(np.float32, copy=False)
