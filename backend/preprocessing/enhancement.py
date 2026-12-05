"""Adaptive low-light enhancement built on classical OpenCV operations.

The module deliberately avoids a trained enhancement network: it must stay
fast, explainable and CPU-friendly. The three operations are applied
conditionally and their parameters are derived from measured image statistics.

Pipeline
--------
1. Measure luminance (mean, percentiles, spread) and high-frequency noise.
2. If the frame is dim, compute a gamma that lifts the mid-tones towards a
   target luminance while keeping highlights bounded.
3. Apply CLAHE on the L channel of LAB so colour is preserved and local
   contrast (fingers, hand outlines) is recovered.
4. Optionally apply a mild edge-preserving denoiser when noise is high.

The result includes before/after statistics so the UI can show exactly what
was changed and the evaluation scripts can quantify it.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Literal

import cv2
import numpy as np

DenoiseMode = Literal["off", "auto", "on"]
EnhanceMode = Literal["off", "auto", "on"]


@dataclass
class LightingStats:
    mean_luma: float
    median_luma: float
    p10_luma: float
    p90_luma: float
    std_luma: float
    noise_sigma: float
    condition: str  # "normal" | "dim" | "very_dark"
    needs_enhancement: bool

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class EnhancementResult:
    image: np.ndarray = field(repr=False)
    applied: bool
    gamma: float
    clahe: bool
    denoise: str
    mode: str
    before: LightingStats
    after: LightingStats
    processing_ms: float
    stages_ms: dict[str, float] = field(default_factory=dict)

    def summary(self) -> dict:
        return {
            "applied": self.applied,
            "mode": self.mode,
            "gamma": round(self.gamma, 3),
            "clahe": self.clahe,
            "denoise": self.denoise,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "processing_ms": round(self.processing_ms, 2),
            "stages_ms": {k: round(v, 2) for k, v in self.stages_ms.items()},
        }


def _gray(frame: np.ndarray) -> np.ndarray:
    if frame.ndim == 2:
        return frame
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def measure_noise(frame: np.ndarray) -> float:
    """Robust estimate of high-frequency noise using the Laplacian MAD.

    The median absolute deviation is less sensitive than the variance to
    genuine edges (fingers, clothing boundaries), so a textured scene is not
    mistaken for a noisy sensor.
    """

    gray = _gray(frame).astype(np.float32)
    lap = cv2.Laplacian(gray, cv2.CV_32F, ksize=3)
    mad = float(np.median(np.abs(lap - np.median(lap))))
    # 1.4826 scales MAD to a Gaussian sigma; the factor is empirical for the
    # Laplacian operator and is only used for a relative decision.
    return float(round(1.4826 * mad, 2))


def analyze_lighting(
    frame: np.ndarray,
    *,
    dim_threshold: float = 85.0,
    very_dark_threshold: float = 40.0,
) -> LightingStats:
    gray = _gray(frame)
    mean = float(gray.mean())
    median = float(np.median(gray))
    p10, p90 = (float(x) for x in np.percentile(gray, [10, 90]))
    std = float(gray.std())
    noise = measure_noise(frame)

    if mean < very_dark_threshold:
        condition = "very_dark"
    elif mean < dim_threshold:
        condition = "dim"
    else:
        condition = "normal"

    return LightingStats(
        mean_luma=round(mean, 2),
        median_luma=round(median, 2),
        p10_luma=round(p10, 2),
        p90_luma=round(p90, 2),
        std_luma=round(std, 2),
        noise_sigma=noise,
        condition=condition,
        needs_enhancement=condition != "normal",
    )


def compute_gamma(mean_luma: float, target_mean: float = 135.0) -> float:
    """Return a gamma < 1 that lifts a dark frame towards ``target_mean``."""

    mean = max(float(mean_luma), 1.0)
    target = min(max(float(target_mean), 1.0), 254.0)
    if mean >= target:
        return 1.0
    gamma = float(np.log(target / 255.0) / np.log(mean / 255.0))
    return float(np.clip(gamma, 0.35, 1.0))


def apply_gamma(frame: np.ndarray, gamma: float) -> np.ndarray:
    if abs(gamma - 1.0) < 1e-3:
        return frame
    table = np.array(
        [((i / 255.0) ** gamma) * 255.0 for i in range(256)], dtype=np.uint8
    )
    return cv2.LUT(frame, table)


def apply_clahe(
    frame: np.ndarray, clip_limit: float = 2.0, tile_grid: int = 8
) -> np.ndarray:
    if frame.ndim == 2:
        clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
        return clahe.apply(frame)
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(tile_grid, tile_grid))
    l_channel = clahe.apply(l_channel)
    return cv2.cvtColor(cv2.merge((l_channel, a_channel, b_channel)), cv2.COLOR_LAB2BGR)


def apply_denoise(frame: np.ndarray, strength: int = 5) -> np.ndarray:
    """Edge-preserving bilateral denoise (fast enough for interactive use).

    ``fastNlMeansDenoisingColored`` is available as an option in the evaluation
    script, but the bilateral filter is the default because it costs only a few
    milliseconds per 640x480 frame on the target laptop.
    """

    d = max(3, int(strength) | 1)
    return cv2.bilateralFilter(frame, d=d, sigmaColor=28, sigmaSpace=28)


def enhance_frame(
    frame: np.ndarray,
    *,
    mode: EnhanceMode = "auto",
    denoise_mode: DenoiseMode = "auto",
    dim_threshold: float = 85.0,
    very_dark_threshold: float = 40.0,
    target_mean: float = 135.0,
    clip_limit: float = 2.0,
    tile_grid: int = 8,
    force_denoise: bool = False,
) -> EnhancementResult:
    """Analyse and (conditionally) enhance one BGR frame."""

    if frame is None or frame.size == 0:
        raise ValueError("empty frame")
    if frame.dtype != np.uint8:
        frame = np.clip(frame, 0, 255).astype(np.uint8)

    t0 = time.perf_counter()
    before = analyze_lighting(
        frame, dim_threshold=dim_threshold, very_dark_threshold=very_dark_threshold
    )
    stages: dict[str, float] = {"analyze": (time.perf_counter() - t0) * 1000}

    should_enhance = mode == "on" or (mode == "auto" and before.needs_enhancement)
    if not should_enhance:
        elapsed = (time.perf_counter() - t0) * 1000
        return EnhancementResult(
            image=frame,
            applied=False,
            gamma=1.0,
            clahe=False,
            denoise="off",
            mode=mode,
            before=before,
            after=before,
            processing_ms=elapsed,
            stages_ms=stages,
        )

    work = frame
    gamma = compute_gamma(before.mean_luma, target_mean=target_mean)

    t = time.perf_counter()
    if gamma < 0.999:
        work = apply_gamma(work, gamma)
    stages["gamma"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    # Low-light frames gain most from local contrast recovery. For a moderately
    # lit frame we still apply a gentler CLAHE so the toggle has a visible,
    # measurable effect in the comparison view.
    work = apply_clahe(work, clip_limit=clip_limit, tile_grid=tile_grid)
    stages["clahe"] = (time.perf_counter() - t) * 1000

    denoise_used = "off"
    if denoise_mode == "on" or force_denoise or (
        denoise_mode == "auto" and before.noise_sigma > 14.0
    ):
        t = time.perf_counter()
        work = apply_denoise(work, strength=5)
        stages["denoise"] = (time.perf_counter() - t) * 1000
        denoise_used = "bilateral"

    after = analyze_lighting(
        work, dim_threshold=dim_threshold, very_dark_threshold=very_dark_threshold
    )
    elapsed = (time.perf_counter() - t0) * 1000
    return EnhancementResult(
        image=work,
        applied=True,
        gamma=gamma,
        clahe=True,
        denoise=denoise_used,
        mode=mode,
        before=before,
        after=after,
        processing_ms=elapsed,
        stages_ms=stages,
    )
