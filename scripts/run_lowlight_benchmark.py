"""Low-light experiment on real ISL-CSLTR frames.

No low-light ISL corpus is available in this project, so brightness is reduced
deterministically on real ISL frames (alpha 0.35, 0.18 and 0.08) with mild
sensor-like noise. The script reports brightness/contrast recovery, processing
cost and whether MediaPipe finds the pose/hands before and after enhancement.
The simulation is labelled as a simulation; it is not presented as real
low-light footage.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts._common import (  # noqa: E402
    DEFAULT_ZIP,
    append_experiment_log,
    hardware_info,
    iso_now,
    load_word_frames,
    percentile,
    timing_summary,
    write_json,
)

from backend.config import get_settings  # noqa: E402
from backend.preprocessing.enhancement import analyze_lighting, enhance_frame  # noqa: E402
from backend.vision.landmarks import LandmarkExtractor  # noqa: E402

LEVELS = [
    ("moderate_dim", 0.35),
    ("dim", 0.18),
    ("very_dark", 0.08),
]


def structural_correlation(original: np.ndarray, enhanced: np.ndarray) -> float:
    a = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.float32).ravel()
    b = cv2.cvtColor(enhanced, cv2.COLOR_BGR2GRAY).astype(np.float32).ravel()
    a -= a.mean()
    b -= b.mean()
    denominator = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denominator < 1e-6:
        return 0.0
    return float(np.dot(a, b) / denominator)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=6)
    args = parser.parse_args()

    settings = get_settings()
    frames, source = load_word_frames(DEFAULT_ZIP, limit=args.frames, size=(640, 480))
    if not frames:
        print("No frames available.", file=sys.stderr)
        return 1
    print(f"Using {len(frames)} frames from {source.get('dataset')}")

    extractor = LandmarkExtractor(
        settings.mediapipe_model,
        min_pose_confidence=settings.landmark_min_pose_confidence,
        min_hand_confidence=settings.landmark_min_hand_confidence,
        running_mode="VIDEO",
    )
    counter = 0
    rows: list[dict] = []
    try:
        for level, scale in LEVELS:
            rng = np.random.default_rng(7)
            times: list[float] = []
            gains: list[float] = []
            contrast_gains: list[float] = []
            noise_before: list[float] = []
            noise_after: list[float] = []
            correlations: list[float] = []
            gammas: list[float] = []
            clahe_count = 0
            denoise_count = 0
            pose_before = pose_after = 0
            hands_before = hands_after = 0
            for item in frames:
                original = item["image"]
                dark = cv2.convertScaleAbs(original, alpha=scale, beta=0)
                noise = rng.normal(0, 3.5, dark.shape)
                dark = np.clip(dark.astype(np.float32) + noise, 0, 255).astype(np.uint8)

                started = time.perf_counter()
                result = enhance_frame(
                    dark,
                    mode="auto",
                    denoise_mode="auto",
                    dim_threshold=settings.low_light_threshold,
                    very_dark_threshold=settings.very_dark_threshold,
                    target_mean=settings.enhance_target_mean,
                    clip_limit=settings.clahe_clip_limit,
                    tile_grid=settings.clahe_tile_grid,
                )
                times.append((time.perf_counter() - started) * 1000.0)
                gains.append(result.after.mean_luma - result.before.mean_luma)
                contrast_gains.append(result.after.std_luma - result.before.std_luma)
                noise_before.append(result.before.noise_sigma)
                noise_after.append(result.after.noise_sigma)
                correlations.append(structural_correlation(original, result.image))
                gammas.append(result.gamma)
                clahe_count += int(result.clahe)
                denoise_count += int(result.denoise != "off")

                counter += 1
                before_landmarks = extractor.process(dark, counter * 33)
                counter += 1
                after_landmarks = extractor.process(result.image, counter * 33)
                pose_before += int(before_landmarks.has_pose)
                pose_after += int(after_landmarks.has_pose)
                hands_before += int(before_landmarks.hands_visible > 0)
                hands_after += int(after_landmarks.hands_visible > 0)

            n = len(frames)
            timing = timing_summary(times)
            row = {
                "level": level,
                "attenuation_alpha": scale,
                "frames": n,
                "mean_before_luma": round(
                    float(np.mean([analyze_lighting(
                        cv2.convertScaleAbs(item["image"], alpha=scale, beta=0)
                    ).mean_luma for item in frames])), 2
                ),
                "mean_brightness_gain": round(float(np.mean(gains)), 2),
                "mean_contrast_gain": round(float(np.mean(contrast_gains)), 2),
                "mean_noise_before": round(float(np.mean(noise_before)), 2),
                "mean_noise_after": round(float(np.mean(noise_after)), 2),
                "mean_correlation_with_original": round(float(np.mean(correlations)), 3),
                "mean_gamma": round(float(np.mean(gammas)), 3),
                "clahe_rate": round(clahe_count / n, 3),
                "denoise_rate": round(denoise_count / n, 3),
                "mean_processing_ms": timing["mean_ms"],
                "p95_processing_ms": timing["p95_ms"],
                "pose_rate_before": round(pose_before / n, 3),
                "pose_rate_after": round(pose_after / n, 3),
                "hand_rate_before": round(hands_before / n, 3),
                "hand_rate_after": round(hands_after / n, 3),
            }
            rows.append(row)
            print(
                f"{level}: luma {row['mean_before_luma']:.1f} -> "
                f"+{row['mean_brightness_gain']:.1f}, "
                f"pose {row['pose_rate_before']:.2f} -> {row['pose_rate_after']:.2f}, "
                f"{row['mean_processing_ms']:.2f} ms"
            )
    finally:
        extractor.close()

    payload = {
        "generated_at": iso_now(),
        "experiment": "lowlight_benchmark",
        "status": "measured",
        "frame_source": source,
        "hardware": hardware_info(),
        "protocol": {
            "simulation": (
                "Real bright ISL-CSLTR frames were multiplied by alpha (0.35/0.18/0.08) "
                "and given Gaussian sensor noise (sigma=3.5) because no low-light ISL "
                "corpus is available. This is a controlled degradation, not real "
                "low-light footage."
            ),
            "enhancement": "auto mode: gamma towards target luma, CLAHE on LAB L, bilateral denoise when noisy",
            "downstream_check": "MediaPipe Holistic on the attenuated frame and the enhanced frame",
            "correlation": "normalised cross-correlation of grayscale structure with the original bright frame",
        },
        "levels": rows,
        "notes": [
            "Brightness gain alone is not evidence of better recognition; the pose/hand rates are the downstream signal.",
            "The correlation column shows how much structure is preserved relative to the original frame.",
        ],
    }
    path = write_json("lowlight_benchmark.json", payload)
    append_experiment_log(
        "lowlight_benchmark",
        status="measured",
        outputs=[path.name],
        notes=f"{len(frames)} real ISL-CSLTR frames with controlled attenuation; downstream MediaPipe rates included.",
        metrics={
            f"{row['level']}_brightness_gain": row["mean_brightness_gain"] for row in rows
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
