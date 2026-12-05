"""Metric definitions used by scripts/evaluate_recognition.py.

These tests use deterministic synthetic feature sequences only to validate the
counting (accuracy, coverage, macro-F1, confusion matrix), not to claim any
recognition result.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from scripts.evaluate_recognition import evaluate
from tests.helpers import feature_sequence

SETTINGS = SimpleNamespace(
    template_max_distance=0.62,
    template_min_margin=0.035,
    template_temperature=0.18,
    template_max_frames=72,
)


def rows_for(values: dict[str, float]) -> list[dict]:
    rows = []
    for label, value in values.items():
        for signer in ("s1", "s2"):
            rows.append(
                {
                    "id": f"{label}-{signer}",
                    "label": label,
                    "signer": signer,
                    "features": feature_sequence(18, value=value),
                    "source": "test",
                }
            )
    return rows


def test_signer_held_out_metrics_count_correct_predictions():
    metrics = evaluate(rows_for({"ALPHA": 0.2, "BETA": 1.2}), protocol="signer-held-out", settings=SETTINGS)
    assert metrics["queries"] == 4
    assert metrics["accepted"] == 4
    assert metrics["correct"] == 4
    assert metrics["top1_accuracy"] == 1.0
    assert metrics["coverage"] == 1.0
    assert metrics["accepted_accuracy"] == 1.0
    assert metrics["macro_f1"] == 1.0
    assert {item["label"] for item in metrics["per_label"]} == {"ALPHA", "BETA"}


def test_rejections_count_as_wrong_and_lower_coverage():
    # Each label has an easy template for its own signer but a far-away
    # template for the other signer, so every held-out query must be rejected.
    rows = [
        {"id": "ALPHA-s1", "label": "ALPHA", "signer": "s1", "features": feature_sequence(18, value=0.2)},
        {"id": "ALPHA-s2", "label": "ALPHA", "signer": "s2", "features": feature_sequence(18, value=5.0)},
        {"id": "BETA-s1", "label": "BETA", "signer": "s1", "features": feature_sequence(18, value=1.2)},
        {"id": "BETA-s2", "label": "BETA", "signer": "s2", "features": feature_sequence(18, value=6.0)},
    ]
    metrics = evaluate(rows, protocol="signer-held-out", settings=SETTINGS)
    assert metrics["queries"] == 4
    assert metrics["accepted"] == 0
    assert metrics["correct"] == 0
    assert metrics["coverage"] == 0.0
    assert metrics["top1_accuracy"] == 0.0
    assert metrics["macro_f1"] == 0.0
    assert all(
        set(counter) == {"__rejected__"} for counter in metrics["confusion"].values()
    )


def test_leave_one_sample_out_never_uses_the_query_itself():
    rows = rows_for({"ALPHA": 0.2, "BETA": 1.2})
    metrics = evaluate(rows, protocol="leave-one-sample-out", settings=SETTINGS)
    assert metrics["queries"] == 4
    assert metrics["top1_accuracy"] == 1.0
    assert np.isfinite(metrics["macro_f1"])
