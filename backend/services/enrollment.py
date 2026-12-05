"""Enrolment of new signs from a recorded landmark stream.

The browser records a short buffer while the signer performs one sign (or a
short phrase of signs). This service trims still frames, splits at pauses when
multiple movements are present, and stores one landmark sequence per segment.
No image or video is stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from backend.config import Settings
from backend.core.errors import ValidationError
from backend.recognition.features import FEATURE_DIM
from backend.services.vocabulary import VocabularyService
from backend.storage.repository import Repository

POSE_COUNT = 9
LEFT_HAND_OFFSET = POSE_COUNT * 4            # 36
RIGHT_HAND_OFFSET = LEFT_HAND_OFFSET + 63    # 99
# In the 9-point pose block, point 5 is the left wrist (global landmark 15)
# and point 6 is the right wrist (global landmark 16).
LEFT_WRIST_XY = slice(5 * 4, 5 * 4 + 2)
RIGHT_WRIST_XY = slice(6 * 4, 6 * 4 + 2)

LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$")


def normalise_label(label: str) -> str:
    label = (label or "").strip()
    if not LABEL_RE.match(label):
        raise ValidationError(
            "Sign label must be 1-32 characters using letters, digits, spaces, _ or -."
        )
    label = re.sub(r"\s+", "_", label.upper())
    return label


def feature_energy(features: np.ndarray) -> np.ndarray:
    """Per-frame motion energy derived from the stored feature vector."""

    t = len(features)
    energy = np.zeros(t, dtype=np.float32)
    if t < 2:
        return energy
    for i in range(1, t):
        prev, curr = features[i - 1], features[i]
        wrist = max(
            float(np.linalg.norm(curr[LEFT_WRIST_XY] - prev[LEFT_WRIST_XY])),
            float(np.linalg.norm(curr[RIGHT_WRIST_XY] - prev[RIGHT_WRIST_XY])),
        )
        left_prev = prev[LEFT_HAND_OFFSET:RIGHT_HAND_OFFSET].reshape(21, 3)
        left_curr = curr[LEFT_HAND_OFFSET:RIGHT_HAND_OFFSET].reshape(21, 3)
        right_prev = prev[RIGHT_HAND_OFFSET:RIGHT_HAND_OFFSET + 63].reshape(21, 3)
        right_curr = curr[RIGHT_HAND_OFFSET:RIGHT_HAND_OFFSET + 63].reshape(21, 3)
        hand = max(
            float(np.mean(np.linalg.norm(left_prev - left_curr, axis=1))),
            float(np.mean(np.linalg.norm(right_prev - right_curr, axis=1))),
        )
        energy[i] = max(wrist, hand * 0.6)
    return energy


def split_motion_regions(
    features: np.ndarray,
    *,
    start_threshold: float = 0.012,
    stop_threshold: float = 0.005,
    pause_frames: int = 6,
    min_frames: int = 6,
) -> list[tuple[int, int]]:
    """Return [start, end) index ranges of movement bursts."""

    energy = feature_energy(features)
    moving = energy >= start_threshold
    regions: list[tuple[int, int]] = []
    start: int | None = None
    last_move = -pause_frames
    for i, is_moving in enumerate(moving):
        if is_moving:
            if start is None:
                start = max(0, i - 2)
            last_move = i
        elif start is not None and i - last_move >= pause_frames:
            end = min(len(features), last_move + 3)
            if end - start >= min_frames:
                regions.append((start, end))
            start = None
    if start is not None:
        end = len(features)
        if end - start >= min_frames:
            regions.append((start, end))
    return regions


@dataclass
class EnrollmentResult:
    label: str
    saved: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "saved": self.saved,
            "warnings": self.warnings,
            "saved_count": len(self.saved),
        }


class EnrollmentService:
    def __init__(
        self,
        settings: Settings,
        repository: Repository,
        vocabulary: VocabularyService,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.vocabulary = vocabulary

    def enrol(
        self,
        label: str,
        features: np.ndarray,
        *,
        signer: str | None = None,
        source: str = "enrolled",
    ) -> EnrollmentResult:
        label = normalise_label(label)
        features = np.asarray(features, dtype=np.float32)
        if features.ndim != 2 or features.shape[1] != FEATURE_DIM:
            raise ValidationError(
                f"Expected a (T, {FEATURE_DIM}) landmark sequence, got {features.shape}."
            )
        if len(features) < self.settings.segment_min_frames:
            raise ValidationError(
                f"Sequence is too short ({len(features)} frames). "
                f"Record at least {self.settings.segment_min_frames} frames."
            )
        if not np.isfinite(features).all():
            raise ValidationError("Sequence contains NaN or infinite values.")
        if float(np.abs(features).max()) < 1e-6:
            raise ValidationError("No pose landmarks were captured in this sequence.")

        # Cap very long buffers to the maximum segment length before splitting.
        features = features[-self.settings.segment_max_frames * 3 :]
        regions = split_motion_regions(
            features,
            start_threshold=self.settings.motion_threshold,
            stop_threshold=self.settings.motion_stop_threshold,
            pause_frames=self.settings.segment_pause_frames,
            min_frames=self.settings.segment_min_frames,
        )
        warnings: list[str] = []
        if not regions:
            # Static sign or very small movement: keep the whole recording.
            regions = [(0, len(features))]
            warnings.append(
                "No clear movement burst was detected; the full recording was saved. "
                "For dynamic signs, perform the movement clearly and pause at the end."
            )

        saved: list[dict] = []
        for start, end in regions[:6]:
            segment = features[start:end]
            if len(segment) < self.settings.segment_min_frames:
                continue
            saved.append(
                self.repository.add_sample(
                    label,
                    segment,
                    signer=(signer or "").strip() or None,
                    source=source,
                )
            )
        if not saved:
            raise ValidationError("No usable segment could be saved from this recording.")
        self.vocabulary.invalidate()
        if len(regions) > 1:
            warnings.append(
                f"Detected {len(saved)} separate movements and saved them all as '{label}'."
            )
        return EnrollmentResult(label=label, saved=saved, warnings=warnings)
