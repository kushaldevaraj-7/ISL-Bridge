"""Evaluation endpoints must only show measured files, never placeholders."""

from __future__ import annotations

import json


def test_evaluation_reports_experiments_as_not_run(client, services):
    data = client.get("/api/evaluation").json()
    assert data["results"] == {}
    assert "recognition_eval" in data["not_run"]
    assert "runtime_benchmark" in data["not_run"]
    assert "Only measured values" in data["note"]


def test_evaluation_reads_an_existing_result_file(client, services):
    path = services.settings.experiments_dir / "runtime_benchmark.json"
    path.write_text(
        json.dumps({"measured": True, "enhancement_ms_mean": 12.5}),
        encoding="utf-8",
    )
    data = client.get("/api/evaluation").json()
    assert "runtime_benchmark" not in data["not_run"]
    assert data["results"]["runtime_benchmark"]["data"]["enhancement_ms_mean"] == 12.5


def test_evaluation_corrupt_file_is_reported(client, services):
    path = services.settings.experiments_dir / "integration_eval.json"
    path.write_text("{not json", encoding="utf-8")
    data = client.get("/api/evaluation").json()
    assert "error" in data["results"]["integration_eval"]


def test_experiment_log_defaults_to_empty(client):
    data = client.get("/api/evaluation/experiment-log").json()
    assert data["experiments"] == []
    assert "No experiment log" in data["note"]
