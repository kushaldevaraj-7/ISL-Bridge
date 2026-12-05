"""Banded DTW, template decision rules and CTC decoding."""

from __future__ import annotations

import numpy as np
import pytest

from backend.recognition.ctc import decode_with_scores, greedy_decode
from backend.recognition.dtw import dtw_distance
from backend.recognition.template_engine import TemplateRecognizer, TemplateSample
from tests.helpers import feature_sequence


def test_identical_sequences_have_zero_distance():
    seq = feature_sequence(20)
    assert dtw_distance(seq, seq) < 1e-6


def test_distance_is_symmetric_and_grows_for_different_sequences():
    a = feature_sequence(20, seed=1)
    b = feature_sequence(20, seed=2)
    forward = dtw_distance(a, b)
    backward = dtw_distance(b, a)
    assert forward > 0.0
    assert abs(forward - backward) < 1e-4


def test_return_path_starts_and_ends_correctly():
    a = feature_sequence(12, seed=3)
    b = feature_sequence(18, seed=4)
    distance, path = dtw_distance(a, b, return_path=True)
    assert distance > 0
    assert path[0] == (0, 0)
    assert path[-1] == (len(a) - 1, len(b) - 1)
    for (i0, j0), (i1, j1) in zip(path, path[1:]):
        assert (i1 - i0, j1 - j0) in {(1, 0), (0, 1), (1, 1)}


def test_dtw_rejects_invalid_input():
    with pytest.raises(ValueError):
        dtw_distance(np.zeros((5, 3)), np.zeros((5, 4)))
    with pytest.raises(ValueError):
        dtw_distance(np.zeros(5), np.zeros((5, 3)))
    with pytest.raises(ValueError):
        dtw_distance(np.zeros((0, 3)), np.zeros((5, 3)))


def make_recognizer(**kwargs) -> TemplateRecognizer:
    return TemplateRecognizer(
        [
            TemplateSample("a1", "ALPHA", feature_sequence(20, value=0.2)),
            TemplateSample("b1", "BETA", feature_sequence(20, value=1.2)),
        ],
        **kwargs,
    )


def test_template_accepts_the_nearest_label():
    recognizer = make_recognizer()
    prediction = recognizer.predict(feature_sequence(24, value=0.2))
    assert prediction.accepted is True
    assert prediction.label == "ALPHA"
    assert prediction.distance < 1e-5
    assert prediction.runner_up == "BETA"
    assert 0.0 < prediction.score <= 1.0
    assert "not calibrated" in recognizer.info()["note"]
    assert recognizer.info()["calibrated"] is False


def test_template_rejects_a_far_unknown_sign():
    recognizer = make_recognizer()
    prediction = recognizer.predict(feature_sequence(20, value=8.0))
    assert prediction.accepted is False
    assert prediction.label is None
    assert "beyond the distance threshold" in prediction.reason


def test_template_rejects_ambiguous_templates():
    recognizer = TemplateRecognizer(
        [
            TemplateSample("a", "ALPHA", feature_sequence(20, value=0.2)),
            TemplateSample("b", "BETA", feature_sequence(20, value=0.2)),
        ]
    )
    prediction = recognizer.predict(feature_sequence(20, value=0.2))
    assert prediction.accepted is False
    assert "too similar" in prediction.reason


def test_template_without_samples_and_empty_query():
    empty = TemplateRecognizer([])
    assert empty.enabled is False
    prediction = empty.predict(feature_sequence(10))
    assert prediction.accepted is False
    assert "No enrolled signs" in prediction.reason

    recognizer = make_recognizer()
    assert recognizer.labels == ["ALPHA", "BETA"]
    assert recognizer.sample_count == 2
    empty_query = recognizer.predict(np.zeros((0, 165), dtype=np.float32))
    assert empty_query.accepted is False
    assert "Empty landmark sequence" in empty_query.reason


def test_greedy_ctc_collapses_repeats_and_blanks():
    assert greedy_decode(np.array([0, 1, 1, 0, 2, 2, 1])) == [1, 2, 1]
    assert greedy_decode(np.array([0, 0, 0])) == []

    logits = np.zeros((5, 3), dtype=np.float32)
    logits[:, 0] = 5.0          # blank by default
    logits[2, 0] = 0.0
    logits[2, 1] = 5.0          # one non-blank token in the middle
    assert greedy_decode(logits) == [1]


def test_ctc_scores_are_probabilities():
    logits = np.array(
        [[-5.0, 5.0, -5.0], [0.0, 0.0, 0.0], [-5.0, -5.0, 5.0]], dtype=np.float64
    )
    ids, scores = decode_with_scores(logits)
    assert ids == [1, 2]
    assert len(scores) == 2
    assert all(0.0 < s <= 1.0 for s in scores)

    with pytest.raises(ValueError):
        greedy_decode(np.zeros((2, 2, 2)))
