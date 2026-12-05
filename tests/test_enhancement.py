"""Adaptive low-light enhancement: geometry, decisions and measurements."""

from __future__ import annotations

import numpy as np
import pytest

from backend.preprocessing.enhancement import (
    analyze_lighting,
    apply_clahe,
    apply_denoise,
    apply_gamma,
    compute_gamma,
    enhance_frame,
    measure_noise,
)


def solid(value: int, size=(240, 320)) -> np.ndarray:
    return np.full((size[1], size[0], 3), value, dtype=np.uint8)


def test_bright_frame_is_left_alone_in_auto_mode():
    result = enhance_frame(solid(180), mode="auto")
    assert result.applied is False
    assert result.before.condition == "normal"
    assert result.after == result.before
    assert result.gamma == 1.0
    assert result.clahe is False
    assert result.processing_ms >= 0


def test_dark_frame_is_brightened_and_measured():
    frame = solid(20)
    result = enhance_frame(frame, mode="auto")
    assert result.before.condition == "very_dark"
    assert result.applied is True
    assert 0.35 <= result.gamma < 1.0
    assert result.clahe is True
    assert result.after.mean_luma > result.before.mean_luma
    assert result.image.shape == frame.shape
    assert result.image.dtype == np.uint8


def test_dim_frame_gets_gamma_between_very_dark_and_one():
    stats = analyze_lighting(solid(60))
    assert stats.condition == "dim"
    assert stats.needs_enhancement is True
    gamma = compute_gamma(stats.mean_luma, target_mean=135.0)
    assert 0.35 < gamma < 1.0


def test_gamma_is_one_when_already_bright_enough():
    assert compute_gamma(200.0, target_mean=135.0) == 1.0
    assert compute_gamma(135.0, target_mean=135.0) == 1.0


def test_gamma_is_clipped_to_a_safe_range():
    assert compute_gamma(1.0, target_mean=250.0) == 0.35
    assert 0.35 <= compute_gamma(10.0) <= 1.0


def test_mode_off_skips_processing_even_when_dark():
    frame = solid(15)
    result = enhance_frame(frame, mode="off")
    assert result.applied is False
    assert result.image is frame


def test_mode_on_processes_a_bright_frame():
    result = enhance_frame(solid(180), mode="on")
    assert result.applied is True
    assert result.clahe is True


def test_clahe_preserves_colour_layout_and_shape():
    frame = np.dstack(
        [
            np.tile(np.linspace(10, 90, 320, dtype=np.uint8), (240, 1)),
            np.full((240, 320), 60, dtype=np.uint8),
            np.full((240, 320), 120, dtype=np.uint8),
        ]
    )
    out = apply_clahe(frame, clip_limit=2.0, tile_grid=8)
    assert out.shape == frame.shape
    assert out.dtype == np.uint8
    assert not np.array_equal(out, frame)

    gray = np.tile(np.linspace(5, 60, 320, dtype=np.uint8), (240, 1))
    gray_out = apply_clahe(gray)
    assert gray_out.shape == gray.shape


def test_gamma_and_denoise_are_noops_at_neutral_settings():
    frame = solid(100)
    assert apply_gamma(frame, 1.0) is frame
    denoised = apply_denoise(frame, strength=5)
    assert denoised.shape == frame.shape
    assert denoised.dtype == np.uint8


def test_noise_estimate_is_low_for_flat_image_and_higher_for_noisy_one():
    flat_image = solid(120)
    flat = measure_noise(flat_image)
    rng = np.random.default_rng(0)
    noisy = np.clip(
        flat_image.astype(np.float32) + rng.normal(0, 25, flat_image.shape), 0, 255
    ).astype(np.uint8)
    assert flat < 1.0
    assert measure_noise(noisy) > flat + 5.0


def test_empty_frame_is_rejected():
    with pytest.raises(ValueError):
        enhance_frame(np.zeros((0, 0, 3), dtype=np.uint8))


def test_summary_is_json_safe():
    summary = enhance_frame(solid(25), mode="auto").summary()
    assert set(summary) >= {
        "applied",
        "mode",
        "gamma",
        "clahe",
        "denoise",
        "before",
        "after",
        "processing_ms",
        "stages_ms",
    }
    assert summary["before"]["condition"] == "very_dark"
    assert isinstance(summary["stages_ms"], dict)
