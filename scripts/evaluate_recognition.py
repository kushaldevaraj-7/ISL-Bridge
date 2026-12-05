"""Evaluate the enrolled template recogniser.

The script never invents results. If the enrolment store is empty it writes no
result file (the Performance page then shows "Not run") and explains how to
produce a real evaluation.

Protocol
--------
* signer-held-out (preferred): every sample is queried against templates from
  other signers only. This is the honest generalisation test.
* leave-one-sample-out: used when only one signer has enrolled. It measures
  template sensitivity, not signer generalisation, and is labelled as such.

A rejected prediction counts as wrong for top-1 accuracy. ``coverage`` is the
fraction of queries the distance/margin rules accepted.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts._common import append_experiment_log, iso_now, write_json  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.recognition.template_engine import TemplateRecognizer, TemplateSample  # noqa: E402
from backend.storage.repository import Repository  # noqa: E402


def to_templates(rows: list[dict]) -> list[TemplateSample]:
    return [
        TemplateSample(
            sample_id=row["id"],
            label=row["label"],
            features=row["features"],
            signer=row.get("signer") or None,
            source=row.get("source", "enrolled"),
            created_at=row.get("created_at"),
        )
        for row in rows
    ]


def evaluate(rows: list[dict], *, protocol: str, settings) -> dict:
    queries = 0
    accepted = 0
    correct = 0
    confusion: dict[str, Counter] = defaultdict(Counter)
    per_label_support: Counter = Counter()

    for query in rows:
        label = query["label"]
        signer = query.get("signer") or None
        if protocol == "signer-held-out":
            templates = [
                row
                for row in rows
                if (row.get("signer") or None) != signer or signer is None
            ]
        else:
            templates = [row for row in rows if row["id"] != query["id"]]

        if not any(row["label"] == label for row in templates) or not templates:
            continue

        recognizer = TemplateRecognizer(
            to_templates(templates),
            max_distance=settings.template_max_distance,
            min_margin=settings.template_min_margin,
            temperature=settings.template_temperature,
            max_frames=settings.template_max_frames,
        )
        prediction = recognizer.predict(query["features"])
        queries += 1
        per_label_support[label] += 1
        predicted = prediction.label if prediction.accepted else "__rejected__"
        confusion[label][predicted] += 1
        if prediction.accepted:
            accepted += 1
            if prediction.label == label:
                correct += 1

    labels = sorted(per_label_support)
    per_label = []
    for label in labels:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in labels if other != label)
        fn = sum(
            count
            for predicted, count in confusion[label].items()
            if predicted != label
        )
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label.append(
            {
                "label": label,
                "support": per_label_support[label],
                "correct": tp,
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
            }
        )

    macro_f1 = (
        sum(item["f1"] for item in per_label) / len(per_label) if per_label else 0.0
    )
    top1 = correct / queries if queries else 0.0
    return {
        "queries": queries,
        "accepted": accepted,
        "correct": correct,
        "coverage": round(accepted / queries, 4) if queries else 0.0,
        "top1_accuracy": round(top1, 4),
        "accepted_accuracy": round(correct / accepted, 4) if accepted else 0.0,
        "macro_f1": round(macro_f1, 4),
        "per_label": per_label,
        "confusion": {
            label: dict(sorted(counter.items())) for label, counter in sorted(confusion.items())
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--protocol",
        choices=["auto", "signer-held-out", "leave-one-sample-out"],
        default="auto",
    )
    args = parser.parse_args()

    settings = get_settings()
    repository = Repository(settings)
    rows = repository.load_samples()
    if not rows:
        print("Recognition evaluation NOT RUN.")
        print("Reason: the enrolment store contains no samples.")
        print(
            "Enrol at least two signs (two samples each) on the Live Recognition page, "
            "or import licensed ISL clips through the enrolment endpoint, then re-run:"
        )
        print("  python scripts/evaluate_recognition.py")
        print("No result file was written, so the UI will keep showing 'Not run'.")
        return 0

    signers = {row.get("signer") or "" for row in rows}
    signers.discard("")
    labels = {row["label"] for row in rows}
    protocol = args.protocol
    if protocol == "auto":
        protocol = "signer-held-out" if len(signers) >= 2 else "leave-one-sample-out"

    if protocol == "signer-held-out":
        description = (
            "Each query is matched only against templates from other signers. "
            "This is the signer-generalisation test."
        )
    else:
        description = (
            "Leave-one-sample-out on a single signer. This measures template "
            "sensitivity, not signer generalisation."
        )

    metrics = evaluate(rows, protocol=protocol, settings=settings)
    if metrics["queries"] == 0:
        print("Recognition evaluation NOT RUN.")
        print("Reason: no query could be formed with a matching template for its label.")
        print("No result file was written.")
        return 0

    payload = {
        "generated_at": iso_now(),
        "experiment": "recognition_eval",
        "status": "measured",
        "protocol": {
            "name": protocol,
            "description": description,
            "samples": len(rows),
            "labels": len(labels),
            "signers": len(signers),
            "max_distance": settings.template_max_distance,
            "min_margin": settings.template_min_margin,
            "score_semantics": "DTW match score, not a calibrated probability",
        },
        "metrics": {key: value for key, value in metrics.items() if key not in {"per_label", "confusion"}},
        "per_label": metrics["per_label"],
        "confusion": metrics["confusion"],
        "notes": [
            "A rejected prediction is counted as wrong for top-1 accuracy.",
            "Macro F1 gives every evaluated label equal weight regardless of support.",
            "False-accept rate on genuinely unknown signs is not reported unless "
            "unknown-sign recordings exist; time-reversed or synthetic negatives "
            "would not be valid substitutes.",
        ],
    }
    path = write_json("recognition_eval.json", payload)
    append_experiment_log(
        "recognition_eval",
        status="measured",
        outputs=[path.name],
        notes=description,
        metrics={
            "top1_accuracy": metrics["top1_accuracy"],
            "macro_f1": metrics["macro_f1"],
            "coverage": metrics["coverage"],
        },
    )
    print(
        f"top-1 {metrics['top1_accuracy']:.3f}, macro-F1 {metrics['macro_f1']:.3f}, "
        f"coverage {metrics['coverage']:.3f} over {metrics['queries']} queries"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
