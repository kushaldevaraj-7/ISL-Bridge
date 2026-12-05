"""Motion-based segmentation of a continuous landmark stream.

The segmenter looks for bursts of hand/arm movement separated by short still
periods. It uses hysteresis (separate start/stop thresholds), a confirmation
count for starts, and a pause count for ends. This lets a signer flow from one
sign into the next without pressing a button, while still producing ordered
segments for the recogniser.

A static sign held without movement produces no segment by itself; the live
session also runs a sliding-window fallback so a held sign can be decoded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from collections import deque

import numpy as np

from backend.recognition.features import motion_energy
from backend.vision.landmarks import LandmarkFrame


@dataclass
class Segment:
    features: np.ndarray
    start_ms: int
    end_ms: int
    frames: int
    peak_energy: float
    mean_energy: float

    @property
    def duration_ms(self) -> int:
        return max(0, self.end_ms - self.start_ms)


@dataclass
class SegmenterState:
    active: bool = False
    frames_buffered: int = 0
    energy: float = 0.0
    start_ms: int | None = None


class MotionSegmenter:
    def __init__(
        self,
        *,
        start_threshold: float = 0.012,
        stop_threshold: float = 0.005,
        min_frames: int = 6,
        max_frames: int = 120,
        pause_frames: int = 6,
        preroll: int = 2,
    ) -> None:
        self.start_threshold = float(start_threshold)
        self.stop_threshold = float(stop_threshold)
        self.min_frames = int(min_frames)
        self.max_frames = int(max_frames)
        self.pause_frames = int(pause_frames)
        self.preroll = int(preroll)

        self._prev_landmarks: LandmarkFrame | None = None
        self._buffer: deque[tuple[np.ndarray, int, float]] = deque(maxlen=max_frames + 10)
        self._active = False
        self._still = 0
        self._start_confirm = 0
        self._pending: deque[tuple[np.ndarray, int, float]] = deque(maxlen=preroll + 1)
        self._start_ms: int | None = None
        self._energies: list[float] = []
        self._current_energy = 0.0

    @property
    def active(self) -> bool:
        return self._active

    @property
    def energy(self) -> float:
        return self._current_energy

    @property
    def buffered_frames(self) -> int:
        return len(self._buffer)

    def reset(self) -> None:
        self._buffer.clear()
        self._pending.clear()
        self._active = False
        self._still = 0
        self._start_confirm = 0
        self._start_ms = None
        self._energies.clear()
        self._prev_landmarks = None
        self._current_energy = 0.0

    def _make_segment(self) -> Segment | None:
        if len(self._buffer) < self.min_frames:
            return None
        items = list(self._buffer)
        # Trim leading/trailing still frames so the DTW template focuses on the
        # actual movement.
        energies = np.array([e for _, _, e in items], dtype=np.float32)
        moving = np.where(energies > self.stop_threshold)[0]
        if len(moving) == 0:
            return None
        lo = max(0, int(moving[0]) - self.preroll)
        hi = min(len(items) - 1, int(moving[-1]) + self.preroll)
        items = items[lo : hi + 1]
        if len(items) < self.min_frames:
            return None
        features = np.stack([f for f, _, _ in items]).astype(np.float32)
        times = [t for _, t, _ in items]
        seg_energies = np.array([e for _, _, e in items], dtype=np.float32)
        return Segment(
            features=features,
            start_ms=int(times[0]),
            end_ms=int(times[-1]),
            frames=len(items),
            peak_energy=float(seg_energies.max()),
            mean_energy=float(seg_energies.mean()),
        )

    def _close(self) -> Segment | None:
        segment = self._make_segment()
        self._buffer.clear()
        self._energies.clear()
        self._active = False
        self._still = 0
        self._start_confirm = 0
        self._start_ms = None
        return segment

    def update(
        self,
        landmarks: LandmarkFrame,
        feature: np.ndarray,
        timestamp_ms: int,
    ) -> Segment | None:
        energy = motion_energy(self._prev_landmarks, landmarks)
        self._current_energy = energy
        self._prev_landmarks = landmarks
        item = (feature.astype(np.float32, copy=False), int(timestamp_ms), energy)

        completed: Segment | None = None

        if not self._active:
            self._pending.append(item)
            if energy >= self.start_threshold:
                self._start_confirm += 1
            else:
                self._start_confirm = 0
                if len(self._pending) > 1:
                    self._pending.popleft()
            if self._start_confirm >= 2:
                self._active = True
                self._still = 0
                self._start_ms = int(timestamp_ms)
                self._buffer.clear()
                for p in self._pending:
                    self._buffer.append(p)
                    self._energies.append(p[2])
                self._pending.clear()
            return None

        if len(self._buffer) >= self.max_frames:
            completed = self._close()
            # Start a fresh buffer with the current frame so a long continuous
            # stream is not lost entirely.
            self._pending.append(item)
            return completed

        self._buffer.append(item)
        self._energies.append(energy)
        if energy < self.stop_threshold:
            self._still += 1
            if self._still >= self.pause_frames:
                completed = self._close()
        else:
            self._still = 0
        return completed

    def flush(self) -> Segment | None:
        if not self._active:
            return None
        return self._close()
