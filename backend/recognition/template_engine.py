"""Template-based continuous sign recogniser (Phase-1 baseline).

Each enrolled sample is a landmark sequence for one gloss. At inference the
candidate segment is compared with every sample using DTW; the nearest sample
decides the label. Two rejection rules prevent low-quality or ambiguous
matches from becoming text:

* absolute distance must be below ``max_distance``;
* the best label must beat the runner-up by ``min_margin``.

``score`` is a monotone match score derived from the distance. It is **not** a
calibrated probability and the UI labels it as a match score.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.recognition.dtw import dtw_distance
from backend.recognition.features import resample_sequence


@dataclass
class TemplateSample:
    sample_id: str
    label: str
    features: np.ndarray
    signer: str | None = None
    source: str = "enrolled"
    created_at: str | None = None


@dataclass
class Prediction:
    label: str | None
    accepted: bool
    score: float
    distance: float | None
    runner_up: str | None = None
    runner_up_distance: float | None = None
    margin: float | None = None
    reason: str = ""
    candidates: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "accepted": self.accepted,
            "score": round(float(self.score), 4),
            "distance": None if self.distance is None else round(float(self.distance), 4),
            "runner_up": self.runner_up,
            "runner_up_distance": (
                None if self.runner_up_distance is None else round(float(self.runner_up_distance), 4)
            ),
            "margin": None if self.margin is None else round(float(self.margin), 4),
            "reason": self.reason,
            "candidates": [
                {
                    "label": c["label"],
                    "distance": round(float(c["distance"]), 4),
                    "score": round(float(c["score"]), 4),
                }
                for c in self.candidates[:4]
            ],
        }


class TemplateRecognizer:
    def __init__(
        self,
        samples: list[TemplateSample],
        *,
        max_distance: float = 0.62,
        min_margin: float = 0.035,
        temperature: float = 0.18,
        max_frames: int = 72,
    ) -> None:
        self.samples = samples
        self.max_distance = float(max_distance)
        self.min_margin = float(min_margin)
        self.temperature = max(float(temperature), 1e-3)
        self.max_frames = int(max_frames)
        self._templates = [
            (s, resample_sequence(s.features, self.max_frames))
            for s in samples
            if s.features is not None and len(s.features) > 0
        ]

    @property
    def enabled(self) -> bool:
        return bool(self._templates)

    @property
    def labels(self) -> list[str]:
        return sorted({s.label for s, _ in self._templates})

    @property
    def sample_count(self) -> int:
        return len(self._templates)

    def info(self) -> dict:
        return {
            "kind": "dtw-template",
            "enabled": self.enabled,
            "labels": self.labels,
            "samples": self.sample_count,
            "max_distance": self.max_distance,
            "min_margin": self.min_margin,
            "calibrated": False,
            "note": (
                "Match scores are distance-derived, not calibrated probabilities."
            ),
        }

    def predict(self, features: np.ndarray) -> Prediction:
        if not self.enabled:
            return Prediction(
                label=None,
                accepted=False,
                score=0.0,
                distance=None,
                reason="No enrolled signs yet. Enrol at least two samples per sign.",
            )
        if features is None or len(features) == 0:
            return Prediction(
                label=None, accepted=False, score=0.0, distance=None,
                reason="Empty landmark sequence.",
            )
        if features.ndim != 2:
            raise ValueError("features must be 2-D")

        query = resample_sequence(features.astype(np.float32), self.max_frames)
        per_label: dict[str, float] = {}
        best_sample: dict[str, TemplateSample] = {}
        for sample, template in self._templates:
            try:
                distance = dtw_distance(query, template)
            except ValueError:
                continue
            if sample.label not in per_label or distance < per_label[sample.label]:
                per_label[sample.label] = distance
                best_sample[sample.label] = sample

        if not per_label:
            return Prediction(
                label=None, accepted=False, score=0.0, distance=None,
                reason="No comparable templates.",
            )

        ranked = sorted(per_label.items(), key=lambda kv: kv[1])
        best_label, best_distance = ranked[0]
        second_label, second_distance = (ranked[1] if len(ranked) > 1 else (None, None))
        margin = None if second_distance is None else float(second_distance - best_distance)
        score = float(np.exp(-best_distance / self.temperature))
        candidates = [
            {
                "label": label,
                "distance": dist,
                "score": float(np.exp(-dist / self.temperature)),
            }
            for label, dist in ranked
        ]

        if best_distance > self.max_distance:
            return Prediction(
                label=None,
                accepted=False,
                score=score * 0.5,
                distance=best_distance,
                runner_up=second_label,
                runner_up_distance=second_distance,
                margin=margin,
                reason="Closest template is beyond the distance threshold (unknown sign).",
                candidates=candidates,
            )
        if margin is not None and margin < self.min_margin:
            return Prediction(
                label=None,
                accepted=False,
                score=score * 0.7,
                distance=best_distance,
                runner_up=second_label,
                runner_up_distance=second_distance,
                margin=margin,
                reason="Two signs are too similar to choose safely (ambiguous).",
                candidates=candidates,
            )
        return Prediction(
            label=best_label,
            accepted=True,
            score=score,
            distance=best_distance,
            runner_up=second_label,
            runner_up_distance=second_distance,
            margin=margin,
            reason=f"Matched {best_sample[best_label].source} template.",
            candidates=candidates,
        )
