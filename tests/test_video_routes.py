"""Prerecorded-video analysis and enrolment-upload endpoints."""

from __future__ import annotations

from pathlib import Path

from tests.helpers import write_tiny_video


def test_empty_video_upload_is_rejected(client):
    response = client.post(
        "/api/recognition/analyze-video",
        files={"file": ("empty.mp4", b"", "video/mp4")},
    )
    assert response.status_code == 415


def test_undecodable_video_is_reported(client):
    response = client.post(
        "/api/recognition/analyze-video",
        files={"file": ("broken.mp4", b"not a real video", "video/mp4")},
    )
    assert response.status_code == 415
    assert "Could not open" in response.json()["message"]


def test_frame_stride_is_validated(client, tmp_path: Path):
    video = write_tiny_video(tmp_path / "clip.mp4", frames=4)
    data = Path(video).read_bytes()
    response = client.post(
        "/api/recognition/analyze-video",
        files={"file": ("clip.mp4", data, "video/mp4")},
        data={"frame_stride": "9"},
    )
    assert response.status_code == 422


def test_video_analysis_returns_measurements(client, tmp_path: Path):
    video = write_tiny_video(tmp_path / "clip.mp4", frames=8, size=(128, 128))
    data = Path(video).read_bytes()
    response = client.post(
        "/api/recognition/analyze-video",
        files={"file": ("clip.mp4", data, "video/mp4")},
        data={"frame_stride": "2"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "prerecorded-video"
    assert result["video"]["frames_processed"] >= 1
    assert result["execution"]["frame_stride"] == 2
    assert 0.0 <= result["detection"]["pose_frame_ratio"] <= 1.0
    assert result["result"]["glosses"] == []
    assert any("No signs were recognised" in w for w in result["warnings"])


def test_annotated_video_can_be_downloaded(client, tmp_path: Path):
    video = write_tiny_video(tmp_path / "annotated_source.mp4", frames=6, size=(128, 128))
    data = Path(video).read_bytes()
    response = client.post(
        "/api/recognition/analyze-video",
        files={"file": ("clip.mp4", data, "video/mp4")},
        data={"frame_stride": "2", "write_annotated": "true"},
    )
    assert response.status_code == 200
    url = response.json()["annotated_video_url"]
    assert url
    media = client.get(url)
    assert media.status_code == 200
    assert media.headers["content-type"].startswith("video/mp4")


def test_annotated_filename_is_validated(client):
    assert client.get("/api/recognition/annotated/evil.exe").status_code == 422
    assert (
        client.get("/api/recognition/annotated/missing_annotated.mp4").status_code
        == 404
    )


def test_enrollment_upload_validates_label_before_processing(client):
    response = client.post(
        "/api/enrollment/video",
        files={"file": ("clip.mp4", b"x", "video/mp4")},
        data={"label": "bad!"},
    )
    assert response.status_code == 422
    assert "Sign label" in response.json()["message"]


def test_enrollment_upload_rejects_empty_file(client):
    response = client.post(
        "/api/enrollment/video",
        files={"file": ("clip.mp4", b"", "video/mp4")},
        data={"label": "HELLO"},
    )
    assert response.status_code == 415
