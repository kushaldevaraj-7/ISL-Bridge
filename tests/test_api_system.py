"""System, configuration, SPA and CORS endpoints."""

from __future__ import annotations


def test_health_reports_components(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "ISL Bridge"
    components = data["components"]
    assert components["api"]["ok"] is True
    assert components["mediapipe_model"]["ok"] is True
    assert components["recognizer"]["kind"] == "dtw-template"
    assert components["recognizer"]["samples"] == 0
    assert "database" in components
    assert "library" in components


def test_config_is_honest_about_confidence(client):
    data = client.get("/api/config").json()
    assert data["feature_dim"] == 165
    assert data["recognition"]["confidence_is_calibrated"] is False
    assert "DTW template" in data["recognition"]["kind"]
    assert data["privacy"]["video_recorded_by_backend"] is False
    assert data["privacy"]["frames_processed_locally"] is True


def test_system_status_platform(client):
    data = client.get("/api/system/status").json()
    platform = data["platform"]
    for key in ("system", "python", "numpy", "opencv", "mediapipe"):
        assert platform[key]
    assert platform["python"].startswith("3.14")


def test_vocabulary_starts_empty(client):
    data = client.get("/api/enrollment/vocabulary").json()
    assert data["samples"] == 0
    assert data["labels"] == []
    assert data["recognizer"]["enabled"] is False
    assert data["recognizer"]["calibrated"] is False


def test_api_root_and_spa_fallback(client):
    root = client.get("/api")
    assert root.status_code == 200
    assert root.json()["health"] == "/api/health"

    spa = client.get("/dashboard")
    assert spa.status_code == 200
    assert "text/html" in spa.headers["content-type"]


def test_cors_preflight_allows_dev_origin(client):
    response = client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_unknown_api_route_is_not_swallowed_by_spa(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
