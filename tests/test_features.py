"""Signer-normalised feature geometry and motion energy."""

from __future__ import annotations

import numpy as np

from backend.recognition.features import (
    FEATURE_DIM,
    empty_feature,
    features_from_landmarks,
    motion_energy,
    normalised_wrists,
    resample_sequence,
)
from tests.helpers import make_landmarks


def test_feature_dimension_and_presence_flags():
    feature = features_from_landmarks(make_landmarks())
    assert feature.shape == (FEATURE_DIM,) == (165,)
    assert np.isfinite(feature).all()
    assert feature[162:165].tolist() == [1.0, 1.0, 1.0]


def test_pose_is_shoulder_normalised():
    feature = features_from_landmarks(make_landmarks())
    # First pose point is the nose: (0.5, 0.22) -> (0, -1) after normalisation.
    assert abs(feature[0]) < 1e-5
    assert abs(feature[1] - (-1.0)) < 1e-5
    # Second pose point is the left shoulder: (0.4, 0.42) -> (-0.5, 0).
    assert abs(feature[4] - (-0.5)) < 1e-5
    assert abs(feature[5]) < 1e-5


def test_features_are_translation_invariant():
    a = features_from_landmarks(make_landmarks())
    b = features_from_landmarks(make_landmarks(offset=(0.12, -0.07)))
    np.testing.assert_allclose(a, b, atol=1e-5)


def test_features_are_scale_invariant():
    a = features_from_landmarks(make_landmarks())
    b = features_from_landmarks(make_landmarks(scale=1.6))
    np.testing.assert_allclose(a, b, atol=1e-5)


def test_hands_are_wrist_relative_and_missing_hands_are_zero():
    feature = features_from_landmarks(make_landmarks())
    left = feature[36:99].reshape(21, 3)
    right = feature[99:162].reshape(21, 3)
    np.testing.assert_allclose(left[0], np.zeros(3), atol=1e-6)
    np.testing.assert_allclose(right[0], np.zeros(3), atol=1e-6)

    one_hand = features_from_landmarks(
        make_landmarks(left_hand=False, right_hand=True)
    )
    assert one_hand[162:165].tolist() == [0.0, 1.0, 1.0]
    assert np.all(one_hand[36:99] == 0.0)


def test_missing_pose_returns_empty_feature():
    feature = features_from_landmarks(make_landmarks(pose=False))
    assert np.array_equal(feature, empty_feature())
    assert not feature.any()


def test_normalised_wrist_positions():
    wrists = normalised_wrists(make_landmarks())
    np.testing.assert_allclose(wrists[0], [-0.8, 1.5], atol=1e-5)
    np.testing.assert_allclose(wrists[1], [0.8, 1.5], atol=1e-5)


def test_motion_energy_detects_wrist_movement_and_absence_of_pose():
    still = make_landmarks()
    assert motion_energy(still, still) == 0.0
    assert motion_energy(None, still) == 0.0
    assert motion_energy(still, make_landmarks(pose=False)) == 0.0

    moved = make_landmarks(wrist_dx=0.03)
    energy = motion_energy(still, moved)
    assert 0.1 < energy < 0.2


def test_resample_sequence_preserves_endpoints_and_length():
    rng = np.random.default_rng(4)
    short = rng.normal(size=(10, 8)).astype(np.float32)
    assert resample_sequence(short, 20).shape == (10, 8)

    long = rng.normal(size=(100, 8)).astype(np.float32)
    out = resample_sequence(long, 24)
    assert out.shape == (24, 8)
    np.testing.assert_array_equal(out[0], long[0])
    np.testing.assert_array_equal(out[-1], long[-1])
