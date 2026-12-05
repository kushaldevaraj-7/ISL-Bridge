"""Evaluation-results endpoints.

The API returns exactly what the evaluation scripts measured. Missing
experiments are reported as not run instead of being filled with placeholder
numbers.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends

from backend.api.deps import Services, get_services

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])

RESULTS = {
    "runtime_benchmark": "Frame enhancement and landmark latency",
    "lowlight_benchmark": "Lighting-condition comparison",
    "recognition_eval": "Recognition accuracy and signer generalisation",
    "integration_eval": "End-to-end communication flows",
}


@router.get("")
def evaluation(services: Services = Depends(get_services)) -> dict:
    folder: Path = services.settings.experiments_dir
    files: dict[str, dict] = {}
    missing: list[str] = []
    for key, description in RESULTS.items():
        path = folder / f"{key}.json"
        if path.exists():
            try:
                with path.open("r", encoding="utf-8") as fh:
                    files[key] = {"description": description, "data": json.load(fh)}
            except (json.JSONDecodeError, OSError) as exc:
                files[key] = {
                    "description": description,
                    "error": f"Could not read result file: {exc}",
                }
        else:
            missing.append(key)
    return {
        "results": files,
        "not_run": missing,
        "note": (
            "Only measured values are shown. 'Not run' means the experiment has not "
            "been executed on the current dataset/hardware."
        ),
        "results_dir": str(folder),
    }


@router.get("/experiment-log")
def experiment_log(services: Services = Depends(get_services)) -> dict:
    path = services.settings.experiments_dir / "experiment_log.json"
    if not path.exists():
        return {"experiments": [], "note": "No experiment log yet."}
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)
