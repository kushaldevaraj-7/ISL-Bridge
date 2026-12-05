"""Shared helpers for the experiment scripts.

The helpers keep every experiment reproducible: the same frame selection,
statistics and JSON shape are used for runtime, low-light and integration
runs. Real ISL-CSLTR frames are read directly from the downloaded archive so
no extra extraction step is required.
"""

from __future__ import annotations

import json
import platform
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS_DIR = ROOT / "experiments" / "results"
DEFAULT_ZIP = ROOT / "datasets" / "raw" / "isl_csltr.zip"

DATASET_NAME = "ISL-CSLTR (Indian Sign Language Corpus)"
DATASET_REFERENCE = "https://data.mendeley.com/datasets/4xrzbz8kbk/1"


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def percentile(values: Iterable[float], q: float) -> float:
    data = np.asarray(list(values), dtype=np.float64)
    if data.size == 0:
        return 0.0
    return float(np.percentile(data, q))


def timing_summary(values: list[float]) -> dict[str, Any]:
    data = np.asarray(values, dtype=np.float64)
    if data.size == 0:
        return {"samples": 0}
    mean = float(data.mean())
    return {
        "samples": int(data.size),
        "mean_ms": round(mean, 3),
        "p50_ms": round(float(np.percentile(data, 50)), 3),
        "p95_ms": round(float(np.percentile(data, 95)), 3),
        "min_ms": round(float(data.min()), 3),
        "max_ms": round(float(data.max()), 3),
        "fps_from_mean": round(1000.0 / mean, 2) if mean > 0 else None,
    }


def hardware_info() -> dict[str, Any]:
    return {
        "platform": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "note": (
            "Target laptop: Intel Core i5-13450HX, 16 GB RAM, RTX 3050 6 GB. "
            "The pipeline runs on CPU and does not use the GPU."
        ),
    }


def _read_jpeg(zf: zipfile.ZipFile, name: str, size: tuple[int, int]) -> np.ndarray | None:
    data = np.frombuffer(zf.read(name), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        return None
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA)


def load_word_frames(
    zip_path: Path = DEFAULT_ZIP,
    *,
    limit: int = 8,
    size: tuple[int, int] = (640, 480),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return one middle frame from several different word-level signs."""

    if not zip_path.exists():
        frames, meta = synthetic_frames(limit=limit, size=size)
        meta["fallback_reason"] = f"{zip_path} not found"
        return frames, meta

    with zipfile.ZipFile(zip_path) as zf:
        names = [
            name
            for name in zf.namelist()
            if name.lower().endswith((".jpg", ".jpeg"))
            and "/Frames_Word_Level/" in name
        ]
        groups: dict[str, list[str]] = {}
        for name in names:
            groups.setdefault(name.rsplit("/", 1)[0], []).append(name)
        words = sorted(groups)
        if len(words) > limit:
            indices = np.linspace(0, len(words) - 1, limit).round().astype(int)
            words = [words[int(i)] for i in indices]
        frames: list[dict[str, Any]] = []
        for word in words:
            files = sorted(groups[word])
            if not files:
                continue
            entry = files[len(files) // 2]
            image = _read_jpeg(zf, entry, size)
            if image is None:
                continue
            frames.append(
                {
                    "label": word.rsplit("/", 1)[-1],
                    "entry": entry,
                    "image": image,
                }
            )

    meta = {
        "kind": "real",
        "dataset": DATASET_NAME,
        "reference": DATASET_REFERENCE,
        "archive": str(zip_path.relative_to(ROOT)) if zip_path.is_relative_to(ROOT) else str(zip_path),
        "split": "Frames_Word_Level",
        "selection": "one middle frame from evenly spaced word folders",
        "labels": [f["label"] for f in frames],
        "frames": len(frames),
        "resolution": f"{size[0]}x{size[1]}",
    }
    return frames, meta


def load_sentence_sequence(
    zip_path: Path = DEFAULT_ZIP,
    *,
    frames: int = 45,
    size: tuple[int, int] = (640, 480),
) -> tuple[list[np.ndarray], dict[str, Any]]:
    """Load consecutive frames from one sentence recording for DTW timing."""

    if not zip_path.exists():
        images, meta = synthetic_frames(limit=frames, size=size)
        return [item["image"] for item in images], {
            **meta,
            "fallback_reason": f"{zip_path} not found",
        }

    with zipfile.ZipFile(zip_path) as zf:
        names = [
            name
            for name in zf.namelist()
            if name.lower().endswith(".jpg") and "/Frames_Sentence_Level/" in name
        ]
        groups: dict[str, list[str]] = {}
        for name in names:
            groups.setdefault(name.rsplit("/", 1)[0], []).append(name)
        candidate = None
        for group in sorted(groups):
            files = sorted(groups[group])
            if len(files) >= frames:
                candidate = (group, files)
                break
        if candidate is None:
            images, meta = synthetic_frames(limit=frames, size=size)
            return [item["image"] for item in images], {
                **meta,
                "fallback_reason": "no sentence folder with enough consecutive frames",
            }
        group, files = candidate
        selected = files[:frames]
        images = [_read_jpeg(zf, name, size) for name in selected]
        images = [image for image in images if image is not None]
        meta = {
            "kind": "real",
            "dataset": DATASET_NAME,
            "reference": DATASET_REFERENCE,
            "split": "Frames_Sentence_Level",
            "folder": group,
            "frames": len(images),
            "resolution": f"{size[0]}x{size[1]}",
        }
        return images, meta


def synthetic_frames(
    *, limit: int = 8, size: tuple[int, int] = (640, 480)
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Deterministic fallback used only when the dataset archive is absent."""

    rng = np.random.default_rng(42)
    frames: list[dict[str, Any]] = []
    for index in range(limit):
        image = np.zeros((size[1], size[0], 3), dtype=np.uint8)
        image[:, :] = (30 + index * 8, 35, 45)
        cv2.circle(
            image,
            (int(size[0] * (0.3 + 0.05 * index)), int(size[1] * 0.45)),
            int(size[0] * 0.12),
            (170, 150, 135),
            -1,
        )
        noise = rng.normal(0, 6, image.shape)
        image = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        frames.append({"label": f"SYNTHETIC_{index}", "entry": None, "image": image})
    return frames, {
        "kind": "synthetic",
        "dataset": "deterministic synthetic fallback",
        "frames": len(frames),
        "resolution": f"{size[0]}x{size[1]}",
        "note": "Only used when the ISL-CSLTR archive is unavailable.",
    }


def write_json(name: str, data: dict[str, Any]) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / name
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {path}")
    return path


def append_experiment_log(
    name: str,
    *,
    status: str,
    outputs: list[str] | None = None,
    notes: str = "",
    metrics: dict[str, Any] | None = None,
) -> None:
    path = RESULTS_DIR / "experiment_log.json"
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {"experiments": []}
    else:
        payload = {"experiments": []}
    payload.setdefault("experiments", []).append(
        {
            "name": name,
            "status": status,
            "run_at": iso_now(),
            "outputs": outputs or [],
            "notes": notes,
            "metrics": metrics or {},
        }
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated {path}")
