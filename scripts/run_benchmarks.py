"""Measure real runtime latency on this laptop.

Experiments
-----------
1. Adaptive enhancement at 320x240, 640x480 and 1280x720, on bright frames and
   on attenuated (low-light) frames.
2. MediaPipe Holistic Landmarker latency at 640x480 and 1280x720.
3. 165-D feature extraction and banded DTW latency on a real landmark sequence.

Frames come from the ISL-CSLTR archive when it is present. All timings are
wall-clock measurements with warm-up excluded; nothing is estimated.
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
    load_sentence_sequence,
    load_word_frames,
    timing_summary,
    write_json,
)

from backend.config import get_settings  # noqa: E402
from backend.preprocessing.enhancement import enhance_frame  # noqa: E402
from backend.recognition.dtw import dtw_distance  # noqa: E402
from backend.recognition.features import features_from_landmarks, resample_sequence  # noqa: E402
from backend.vision.landmarks import LandmarkExtractor  # noqa: E402

RESOLUTIONS = [(320, 240), (640, 480), (1280, 720)]


def benchmark_enhancement(settings, frames, repeats: int) -> list[dict]:
    rows: list[dict] = []
    for width, height in RESOLUTIONS:
        base = [
            cv2.resize(item["image"], (width, height), interpolation=cv2.INTER_AREA)
            for item in frames
        ]
        for condition in ("bright", "low_light"):
            images = (
                base
                if condition == "bright"
                else [cv2.convertScaleAbs(image, alpha=0.18, beta=0) for image in base]
            )
            for image in images[:2]:
                enhance_frame(image, mode="auto", denoise_mode="auto")
            times: list[float] = []
            applied = 0
            gains: list[float] = []
            gammas: list[float] = []
            for _ in range(repeats):
                for image in images:
                    started = time.perf_counter()
                    result = enhance_frame(
                        image,
                        mode="auto",
                        denoise_mode="auto",
                        dim_threshold=settings.low_light_threshold,
                        very_dark_threshold=settings.very_dark_threshold,
                        target_mean=settings.enhance_target_mean,
                        clip_limit=settings.clahe_clip_limit,
                        tile_grid=settings.clahe_tile_grid,
                    )
                    times.append((time.perf_counter() - started) * 1000.0)
                    applied += int(result.applied)
                    gains.append(result.after.mean_luma - result.before.mean_luma)
                    gammas.append(result.gamma)
            summary = timing_summary(times)
            summary.update(
                {
                    "resolution": f"{width}x{height}",
                    "condition": condition,
                    "frames": len(images),
                    "repeats": repeats,
                    "applied_rate": round(applied / max(len(times), 1), 3),
                    "mean_brightness_gain": round(float(np.mean(gains)), 2),
                    "mean_gamma": round(float(np.mean(gammas)), 3),
                }
            )
            rows.append(summary)
            print(
                f"enhancement {width}x{height} {condition}: "
                f"{summary['mean_ms']:.2f} ms mean, {summary['p95_ms']:.2f} ms p95"
            )
    return rows


def benchmark_landmarks(settings, frames, repeats: int) -> tuple[list[dict], list]:
    counter = 0
    rows: list[dict] = []
    collected_landmarks: list = []
    for width, height in ((640, 480), (1280, 720)):
        extractor = LandmarkExtractor(
            settings.mediapipe_model,
            min_pose_confidence=settings.landmark_min_pose_confidence,
            min_hand_confidence=settings.landmark_min_hand_confidence,
            running_mode="VIDEO",
        )
        try:
            images = [
                cv2.resize(item["image"], (width, height), interpolation=cv2.INTER_AREA)
                for item in frames
            ]
            # Warm-up in VIDEO mode with strictly increasing timestamps.
            for image in images[:2]:
                counter += 1
                extractor.process(image, counter * 33)
            times: list[float] = []
            pose_hits = 0
            hand_hits = 0
            for _ in range(repeats):
                for image in images:
                    counter += 1
                    started = time.perf_counter()
                    landmarks = extractor.process(image, counter * 33)
                    times.append((time.perf_counter() - started) * 1000.0)
                    pose_hits += int(landmarks.has_pose)
                    hand_hits += int(landmarks.hands_visible > 0)
                    if width == 640:
                        collected_landmarks.append(landmarks)
            summary = timing_summary(times)
            summary.update(
                {
                    "resolution": f"{width}x{height}",
                    "frames": len(images),
                    "repeats": repeats,
                    "pose_rate": round(pose_hits / max(len(times), 1), 3),
                    "hand_rate": round(hand_hits / max(len(times), 1), 3),
                }
            )
            rows.append(summary)
            print(
                f"landmarks {width}x{height}: {summary['mean_ms']:.2f} ms mean, "
                f"{summary['fps_from_mean']:.1f} fps"
            )
        finally:
            extractor.close()
    return rows, collected_landmarks


def benchmark_features(landmarks: list, *, repeats: int = 300) -> dict:
    if not landmarks:
        return {"samples": 0}
    sample = landmarks[0]
    features_from_landmarks(sample)  # warm-up
    times: list[float] = []
    vector = features_from_landmarks(sample)
    for _ in range(repeats):
        started = time.perf_counter()
        vector = features_from_landmarks(sample)
        times.append((time.perf_counter() - started) * 1000.0)
    summary = timing_summary(times)
    started = time.perf_counter()
    for _ in range(repeats):
        resample_sequence(np.stack([vector] * 45), 72)
    resample_ms = (time.perf_counter() - started) * 1000.0 / repeats
    summary.update(
        {
            "feature_dim": int(vector.shape[0]),
            "resample_45_to_72_ms": round(resample_ms, 4),
        }
    )
    print(
        f"feature extraction: {summary['mean_ms'] * 1000:.1f} us mean "
        f"({summary['feature_dim']}-D)"
    )
    return summary


def benchmark_dtw(settings, frames: int = 45, repeats: int = 25) -> tuple[dict, dict]:
    images, source = load_sentence_sequence(DEFAULT_ZIP, frames=frames, size=(640, 480))
    extractor = LandmarkExtractor(
        settings.mediapipe_model,
        min_pose_confidence=settings.landmark_min_pose_confidence,
        min_hand_confidence=settings.landmark_min_hand_confidence,
        running_mode="VIDEO",
    )
    sequence: list[np.ndarray] = []
    try:
        for index, image in enumerate(images):
            landmarks = extractor.process(image, (index + 1) * 33)
            sequence.append(features_from_landmarks(landmarks))
    finally:
        extractor.close()
    template = resample_sequence(np.stack(sequence).astype(np.float32), 45)
    query = template + np.random.default_rng(3).normal(0, 0.002, template.shape).astype(np.float32)
    dtw_distance(query, template)  # warm-up
    times = []
    for _ in range(repeats):
        started = time.perf_counter()
        dtw_distance(query, template)
        times.append((time.perf_counter() - started) * 1000.0)
    summary = timing_summary(times)
    summary.update(
        {
            "sequence_frames": int(template.shape[0]),
            "feature_dim": int(template.shape[1]),
            "band_ratio": 0.2,
            "source": source,
        }
    )
    print(f"dtw {template.shape[0]}x{template.shape[1]}: {summary['mean_ms']:.2f} ms mean")
    return summary, source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frames", type=int, default=8, help="Distinct word frames to use.")
    parser.add_argument("--repeats", type=int, default=12, help="Passes over the frame set.")
    args = parser.parse_args()

    settings = get_settings()
    frames, source = load_word_frames(DEFAULT_ZIP, limit=args.frames, size=(640, 480))
    if len(frames) < 2:
        print("Not enough frames to benchmark.", file=sys.stderr)
        return 1
    print(f"Using {len(frames)} frames from {source.get('dataset')} ({source.get('kind')})")

    enhancement = benchmark_enhancement(settings, frames, repeats=max(3, args.repeats))
    landmarks, landmark_frames = benchmark_landmarks(
        settings, frames, repeats=max(2, args.repeats // 4)
    )
    features = benchmark_features(landmark_frames)
    dtw, dtw_source = benchmark_dtw(settings)

    payload = {
        "generated_at": iso_now(),
        "experiment": "runtime_benchmark",
        "status": "measured",
        "frame_source": source,
        "hardware": hardware_info(),
        "protocol": {
            "clock": "time.perf_counter wall clock",
            "warmup": "excluded (2 warm-up passes per configuration)",
            "enhancement": "adaptive auto mode: gamma + CLAHE + optional bilateral denoise",
            "landmarks": "MediaPipe Holistic Landmarker, VIDEO mode, CPU",
            "low_light_frames": "bright ISL-CSLTR frames attenuated with alpha=0.18",
            "note": "Values are machine-specific and must be re-run on the target laptop.",
        },
        "enhancement": enhancement,
        "landmarks": landmarks,
        "feature_preprocessing": features,
        "dtw": dtw,
    }
    path = write_json("runtime_benchmark.json", payload)
    append_experiment_log(
        "runtime_benchmark",
        status="measured",
        outputs=[path.name],
        notes=(
            f"{len(frames)} real ISL-CSLTR frames; "
            f"enhancement and MediaPipe latencies measured on {hardware_info()['processor']}."
        ),
        metrics={
            "enhancement_mean_ms_640_bright": next(
                row["mean_ms"]
                for row in enhancement
                if row["resolution"] == "640x480" and row["condition"] == "bright"
            ),
            "landmarks_mean_ms_640": next(
                row["mean_ms"] for row in landmarks if row["resolution"] == "640x480"
            ),
        },
    )
    print(f"DTW sequence source: {dtw_source.get('dataset')} ({dtw_source.get('folder', 'n/a')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
