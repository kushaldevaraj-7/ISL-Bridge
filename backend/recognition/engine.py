"""Per-session continuous recognition state machine.

The engine combines:
* motion segmentation for signs performed with natural pauses;
* a sliding-window fallback for long, pause-free signing or held signs;
* de-duplication so the same sign is not appended every frame;
* a sentence buffer that finalises after a quiet period.

Gloss recognition and natural-language translation are kept separate. The
output exposes both ``glosses`` (ordered labels) and ``text`` (a readable
surface form). No claim of grammatical ISL-to-English translation is made.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from backend.config import Settings
from backend.recognition.features import resample_sequence
from backend.recognition.segmenter import MotionSegmenter, Segment
from backend.recognition.template_engine import Prediction, TemplateRecognizer
from backend.vision.landmarks import LandmarkFrame

# A small, explicit gloss-to-English surface map for the default review
# vocabulary. Unknown labels fall back to a humanised form of the gloss.
GLOSS_SURFACE = {
    "HELLO": "hello",
    "HI": "hello",
    "THANK_YOU": "thank you",
    "THANKYOU": "thank you",
    "PLEASE": "please",
    "HELP": "help",
    "I": "I",
    "ME": "me",
    "YOU": "you",
    "MY": "my",
    "YOUR": "your",
    "NAME": "name",
    "GOOD": "good",
    "MORNING": "morning",
    "AFTERNOON": "afternoon",
    "NIGHT": "night",
    "YES": "yes",
    "NO": "no",
    "SORRY": "sorry",
    "WHERE": "where",
    "WHAT": "what",
    "NEED": "need",
    "WANT": "want",
    "WATER": "water",
    "FOOD": "food",
    "GO": "go",
    "COME": "come",
    "GOODBYE": "goodbye",
    "BYE": "goodbye",
}


def glosses_to_text(glosses: list[str], *, final: bool = False) -> str:
    if not glosses:
        return ""
    words: list[str] = []
    for gloss in glosses:
        surface = GLOSS_SURFACE.get(gloss.upper())
        if surface is None:
            surface = gloss.replace("_", " ").strip().lower()
        words.append(surface)
    text = " ".join(w for w in words if w)
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if final and text[-1] not in ".!?":
        text += "."
    return text


@dataclass
class RecognitionEvent:
    kind: str  # "sign" | "rejected" | "window" | "finalized"
    timestamp_ms: int
    label: str | None = None
    score: float | None = None
    distance: float | None = None
    reason: str = ""
    source: str = ""

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "timestamp_ms": self.timestamp_ms,
            "label": self.label,
            "score": None if self.score is None else round(self.score, 4),
            "distance": None if self.distance is None else round(self.distance, 4),
            "reason": self.reason,
            "source": self.source,
        }


@dataclass
class EngineSnapshot:
    glosses: list[str]
    text: str
    confidence: float | None
    active: bool
    energy: float
    buffered_frames: int
    finalized: bool
    candidate: dict | None
    events: list[dict] = field(default_factory=list)
    segments_completed: int = 0
    signs_accepted: int = 0
    signs_rejected: int = 0

    def to_dict(self) -> dict:
        return {
            "glosses": self.glosses,
            "text": self.text,
            "confidence": None if self.confidence is None else round(self.confidence, 4),
            "confidence_meaning": "mean DTW match score; not a calibrated probability",
            "active": self.active,
            "energy": round(self.energy, 5),
            "buffered_frames": self.buffered_frames,
            "finalized": self.finalized,
            "candidate": self.candidate,
            "events": self.events,
            "segments_completed": self.segments_completed,
            "signs_accepted": self.signs_accepted,
            "signs_rejected": self.signs_rejected,
        }


class ContinuousRecognitionEngine:
    def __init__(self, settings: Settings, recognizer: TemplateRecognizer) -> None:
        self.settings = settings
        self.recognizer = recognizer
        self.segmenter = MotionSegmenter(
            start_threshold=settings.motion_threshold,
            stop_threshold=settings.motion_stop_threshold,
            min_frames=settings.segment_min_frames,
            max_frames=settings.segment_max_frames,
            pause_frames=settings.segment_pause_frames,
        )
        self._recent: deque[np.ndarray] = deque(maxlen=max(settings.sliding_window_frames, 8))
        self._frames_since_window = 0
        self._labels: list[str] = []
        self._scores: list[float] = []
        self._last_emit_ms: int | None = None
        self._last_label: str | None = None
        self._last_frame_ms = 0
        self._finalized = False
        self._candidate: Prediction | None = None
        self._segments_completed = 0
        self._accepted = 0
        self._rejected = 0
        self._events: list[RecognitionEvent] = []

    # ------------------------------------------------------------------ API
    def add_frame(
        self, landmarks: LandmarkFrame, feature: np.ndarray, timestamp_ms: int
    ) -> dict:
        self._events = []
        self._last_frame_ms = int(timestamp_ms)
        self._recent.append(feature.astype(np.float32, copy=False))
        self._frames_since_window += 1

        segment = self.segmenter.update(landmarks, feature, timestamp_ms)
        if segment is not None:
            self._segments_completed += 1
            prediction = self.recognizer.predict(segment.features)
            self._handle_prediction(prediction, timestamp_ms, source="segment")
            self._candidate = prediction
            self._frames_since_window = 0
            self._recent.clear()

        # Sliding-window fallback: required for pause-free continuous signing
        # and for static signs that produce little endpoint motion.
        if (
            segment is None
            and self.segmenter.active
            and len(self._recent) >= self.settings.sliding_window_frames
            and self._frames_since_window >= self.settings.sliding_window_stride
        ):
            window = np.stack(list(self._recent)[-self.settings.sliding_window_frames :])
            prediction = self.recognizer.predict(window)
            self._candidate = prediction
            if prediction.accepted and prediction.label:
                self._handle_prediction(prediction, timestamp_ms, source="window")
            self._frames_since_window = 0

        self._maybe_finalize(timestamp_ms)
        return self.snapshot().to_dict()

    def finalize(self) -> dict:
        if self._labels and not self._finalized:
            self._finalized = True
            self._events = [
                RecognitionEvent(
                    kind="finalized",
                    timestamp_ms=self._last_frame_ms,
                    reason="Sentence committed.",
                )
            ]
        return self.snapshot().to_dict()

    def clear(self) -> dict:
        self._labels.clear()
        self._scores.clear()
        self._last_emit_ms = None
        self._last_label = None
        self._finalized = False
        self._candidate = None
        self._segments_completed = 0
        self._accepted = 0
        self._rejected = 0
        self._events = []
        self.segmenter.reset()
        self._recent.clear()
        self._frames_since_window = 0
        return self.snapshot().to_dict()

    def snapshot(self) -> EngineSnapshot:
        confidence = float(np.mean(self._scores)) if self._scores else None
        return EngineSnapshot(
            glosses=list(self._labels),
            text=glosses_to_text(self._labels, final=self._finalized),
            confidence=confidence,
            active=self.segmenter.active,
            energy=self.segmenter.energy,
            buffered_frames=self.segmenter.buffered_frames,
            finalized=self._finalized,
            candidate=None if self._candidate is None else self._candidate.to_dict(),
            events=[e.to_dict() for e in self._events],
            segments_completed=self._segments_completed,
            signs_accepted=self._accepted,
            signs_rejected=self._rejected,
        )

    # -------------------------------------------------------------- internal
    def _handle_prediction(
        self, prediction: Prediction, timestamp_ms: int, *, source: str
    ) -> None:
        if prediction.accepted and prediction.label:
            if (
                self._last_label == prediction.label
                and self._last_emit_ms is not None
                and timestamp_ms - self._last_emit_ms < self.settings.recognition_cooldown_s * 1000
            ):
                return
            self._labels.append(prediction.label)
            self._scores.append(float(prediction.score))
            self._last_emit_ms = timestamp_ms
            self._last_label = prediction.label
            self._accepted += 1
            self._finalized = False
            self._events.append(
                RecognitionEvent(
                    kind="sign",
                    timestamp_ms=timestamp_ms,
                    label=prediction.label,
                    score=prediction.score,
                    distance=prediction.distance,
                    reason=prediction.reason,
                    source=source,
                )
            )
        else:
            self._rejected += 1
            self._events.append(
                RecognitionEvent(
                    kind="rejected",
                    timestamp_ms=timestamp_ms,
                    score=prediction.score,
                    distance=prediction.distance,
                    reason=prediction.reason,
                    source=source,
                )
            )

    def _maybe_finalize(self, timestamp_ms: int) -> None:
        if (
            self._labels
            and not self._finalized
            and not self.segmenter.active
            and self._last_emit_ms is not None
            and timestamp_ms - self._last_emit_ms >= self.settings.sentence_finalize_s * 1000
        ):
            self._finalized = True
            self._events.append(
                RecognitionEvent(
                    kind="finalized",
                    timestamp_ms=timestamp_ms,
                    reason="Quiet period reached; sentence ready.",
                )
            )
