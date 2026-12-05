"""Motion segmentation, continuous-engine state machine and gloss rendering."""

from __future__ import annotations

import numpy as np

from backend.recognition.engine import (
    ContinuousRecognitionEngine,
    glosses_to_text,
)
from backend.recognition.segmenter import MotionSegmenter
from backend.recognition.template_engine import Prediction
from tests.helpers import make_landmarks


def make_segmenter(**kwargs) -> MotionSegmenter:
    defaults = dict(
        start_threshold=0.012,
        stop_threshold=0.005,
        min_frames=6,
        max_frames=120,
        pause_frames=6,
        preroll=2,
    )
    defaults.update(kwargs)
    return MotionSegmenter(**defaults)


def feed_motion(segmenter, feature_value: float = 1.0):
    """Two frames to arm, movement, then enough stillness to close."""

    completed = []
    for i in range(1, 7):
        landmarks = make_landmarks(wrist_dx=0.03 * i, timestamp_ms=i * 33)
        feature = np.full(165, float(i), dtype=np.float32)
        segment = segmenter.update(landmarks, feature, i * 33)
        if segment is not None:
            completed.append(segment)
    for i in range(7, 16):
        landmarks = make_landmarks(wrist_dx=0.18, timestamp_ms=i * 33)
        feature = np.full(165, feature_value, dtype=np.float32)
        segment = segmenter.update(landmarks, feature, i * 33)
        if segment is not None:
            completed.append(segment)
    return completed


def test_segmenter_closes_a_motion_burst_after_a_pause():
    segmenter = make_segmenter()
    completed = feed_motion(segmenter)
    assert len(completed) == 1
    segment = completed[0]
    assert segment.frames >= 6
    assert segment.features.ndim == 2
    assert segment.features.shape[1] == 165
    assert segment.duration_ms > 0
    assert segment.peak_energy >= segment.mean_energy > 0
    assert segmenter.active is False


def test_segmenter_ignores_a_still_signer():
    segmenter = make_segmenter()
    still = make_landmarks()
    for i in range(30):
        assert segmenter.update(still, np.ones(165, np.float32), i * 33) is None
    assert segmenter.active is False
    assert segmenter.flush() is None


def test_segmenter_does_not_emit_shorter_than_min_frames():
    segmenter = make_segmenter(min_frames=12)
    completed = feed_motion(segmenter)
    assert completed == []


def test_segmenter_forces_a_close_at_max_frames():
    segmenter = make_segmenter(max_frames=8, pause_frames=100)
    completed = []
    for i in range(1, 30):
        landmarks = make_landmarks(wrist_dx=0.03 * i, timestamp_ms=i * 33)
        segment = segmenter.update(landmarks, np.full(165, i, np.float32), i * 33)
        if segment is not None:
            completed.append(segment)
            break
    assert len(completed) == 1
    assert completed[0].frames <= 8 + 3


def test_glosses_to_text_uses_surface_forms_and_sentence_case():
    assert glosses_to_text([]) == ""
    assert glosses_to_text(["HELLO", "THANK_YOU"]) == "Hello thank you"
    assert glosses_to_text(["HELLO", "THANK_YOU"], final=True) == "Hello thank you."
    assert glosses_to_text(["UNKNOWN_GLOSS"]) == "Unknown gloss"
    assert glosses_to_text(["YES"], final=True) == "Yes."


class StubRecognizer:
    enabled = True
    labels = ["HELLO"]
    sample_count = 1

    def __init__(self, accepted: bool = True) -> None:
        self.accepted = accepted

    def predict(self, features) -> Prediction:
        return Prediction(
            label="HELLO" if self.accepted else None,
            accepted=self.accepted,
            score=0.9,
            distance=0.12,
            reason="stub",
        )


def make_engine(settings, accepted: bool = True) -> ContinuousRecognitionEngine:
    return ContinuousRecognitionEngine(settings, StubRecognizer(accepted))


def drive_engine(engine, start: int = 1, stop: int = 19, events: list | None = None) -> dict:
    """Move for six frames, then hold still so the segment closes."""

    snapshot = {}
    for i in range(start, stop):
        wrist_dx = 0.03 * i if i <= 7 else 0.18
        landmarks = make_landmarks(wrist_dx=wrist_dx, timestamp_ms=i * 33)
        snapshot = engine.add_frame(landmarks, np.full(165, i, np.float32), i * 33)
        if events is not None:
            events.extend(snapshot["events"])
    return snapshot


def test_engine_appends_gloss_and_finalizes_after_quiet_period(services):
    engine = make_engine(services.settings)
    snapshot = drive_engine(engine)
    assert snapshot["glosses"] == ["HELLO"]
    assert snapshot["text"] == "Hello"
    assert snapshot["signs_accepted"] >= 1
    assert snapshot["confidence"] is not None

    for i in range(200, 204):
        landmarks = make_landmarks(wrist_dx=0.18, timestamp_ms=i * 100)
        snapshot = engine.add_frame(landmarks, np.full(165, 1, np.float32), i * 100)
    assert snapshot["finalized"] is True
    assert snapshot["text"] == "Hello."


def test_engine_records_rejections_without_text(services):
    engine = make_engine(services.settings, accepted=False)
    events: list[dict] = []
    snapshot = drive_engine(engine, events=events)
    assert snapshot["glosses"] == []
    assert snapshot["text"] == ""
    assert snapshot["signs_rejected"] >= 1
    assert any(e["kind"] == "rejected" for e in events)


def test_engine_deduplicates_same_label_inside_cooldown(services):
    engine = make_engine(services.settings)
    prediction = Prediction(label="HELLO", accepted=True, score=0.9, distance=0.1)
    engine._handle_prediction(prediction, 1_000, source="test")
    engine._handle_prediction(prediction, 1_100, source="test")
    assert engine.snapshot().glosses == ["HELLO"]

    engine._handle_prediction(prediction, 4_000, source="test")
    assert engine.snapshot().glosses == ["HELLO", "HELLO"]


def test_engine_clear_resets_everything(services):
    engine = make_engine(services.settings)
    drive_engine(engine)
    snapshot = engine.clear()
    assert snapshot["glosses"] == []
    assert snapshot["text"] == ""
    assert snapshot["signs_accepted"] == 0
    assert snapshot["segments_completed"] == 0
    assert snapshot["confidence"] is None


def test_engine_without_templates_does_not_crash(services):
    from backend.recognition.template_engine import TemplateRecognizer

    engine = ContinuousRecognitionEngine(services.settings, TemplateRecognizer([]))
    snapshot = drive_engine(engine)
    assert snapshot["glosses"] == []
    assert snapshot["candidate"] is not None
    assert snapshot["candidate"]["accepted"] is False
