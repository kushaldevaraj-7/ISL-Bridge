"""Enrolment validation, motion splitting and SQLite persistence."""

from __future__ import annotations

import numpy as np
import pytest

from backend.core.errors import ValidationError
from backend.services.enrollment import (
    feature_energy,
    normalise_label,
    split_motion_regions,
)
from tests.helpers import feature_sequence, motion_sequence


def test_label_normalisation_and_validation():
    assert normalise_label("hello") == "HELLO"
    assert normalise_label("  thank   you ") == "THANK_YOU"
    assert normalise_label("word-2 ok") == "WORD-2_OK"
    assert normalise_label("a" * 32) == "A" * 32
    for bad in ("", " ", "hello!", "a" * 33):
        with pytest.raises(ValidationError):
            normalise_label(bad)


def test_split_motion_regions_finds_two_bursts():
    features = motion_sequence(bursts=2, move_frames=10, still_frames=8)
    energy = feature_energy(features)
    assert energy.max() > 0.01
    regions = split_motion_regions(features)
    assert len(regions) == 2
    for start, end in regions:
        assert end > start
        assert end - start >= 6


def test_split_motion_regions_returns_nothing_for_static_input():
    static = np.ones((30, 165), dtype=np.float32)
    assert split_motion_regions(static) == []


def test_enrol_saves_a_sample_and_enables_recogniser(services):
    result = services.enrollment.enrol(
        "hello", motion_sequence(bursts=1), signer="signer-a"
    )
    assert result.label == "HELLO"
    assert len(result.saved) >= 1

    stats = services.repository.stats()
    assert stats["samples"] >= 1
    assert stats["labels"] == 1
    assert stats["signers"] == 1

    info = services.vocabulary.info()
    assert info["recognizer"]["enabled"] is True
    assert "HELLO" in info["recognizer"]["labels"]


def test_multiple_movements_are_saved_with_a_warning(services):
    result = services.enrollment.enrol("two signs", motion_sequence(bursts=2))
    assert result.label == "TWO_SIGNS"
    assert len(result.saved) == 2
    assert any("separate movements" in w for w in result.warnings)


def test_static_recording_falls_back_to_full_sequence(services):
    static = np.ones((20, 165), dtype=np.float32)
    result = services.enrollment.enrol("static", static)
    assert len(result.saved) == 1
    assert any("No clear movement burst" in w for w in result.warnings)


def test_enrolment_rejects_bad_sequences(services):
    with pytest.raises(ValidationError):
        services.enrollment.enrol("bad", np.zeros((20, 100), dtype=np.float32))
    with pytest.raises(ValidationError):
        services.enrollment.enrol("bad", np.zeros((3, 165), dtype=np.float32))
    with pytest.raises(ValidationError):
        services.enrollment.enrol("bad", np.zeros((20, 165), dtype=np.float32))
    nan_seq = motion_sequence(bursts=1)
    nan_seq[0, 0] = np.nan
    with pytest.raises(ValidationError):
        services.enrollment.enrol("bad", nan_seq)


def test_repository_roundtrips_samples_and_deletes_label(services):
    repo = services.repository
    features = feature_sequence(14, seed=5)
    saved = repo.add_sample("ROUNDTRIP", features, signer="s1")
    assert saved["frames"] == 14
    assert saved["feature_dim"] == 165

    loaded = repo.load_samples()
    assert len(loaded) == 1
    np.testing.assert_allclose(loaded[0]["features"], features)

    services.vocabulary.invalidate()
    assert "ROUNDTRIP" in services.vocabulary.get_recognizer().labels

    removed = repo.delete_label("ROUNDTRIP")
    assert removed == 1
    assert repo.list_samples() == []
    services.vocabulary.invalidate()
    assert services.vocabulary.get_recognizer().enabled is False


def test_repository_rejects_unknown_sample_deletion(services):
    assert services.repository.delete_sample("does-not-exist") is False
