"""Text-to-speech (OS engine) endpoint tests."""

from __future__ import annotations


def test_voices_are_reported(client):
    data = client.get("/api/tts/voices").json()
    assert data["count"] >= 1
    voice = data["voices"][0]
    assert voice["backend"] == "pyttsx3"
    assert voice["id"]
    assert isinstance(voice["languages"], list)


def test_synthesis_returns_playable_wav_and_caches(client):
    payload = {"text": "Hello from the automated test", "rate": 175}
    response = client.post("/api/tts", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["filename"].endswith(".wav")
    assert data["duration_s"] > 0
    assert data["cached"] is False

    audio = client.get(data["audio_url"])
    assert audio.status_code == 200
    assert audio.content[:4] == b"RIFF"
    assert audio.headers["content-type"] == "audio/wav"

    again = client.post("/api/tts", json=payload).json()
    assert again["filename"] == data["filename"]
    assert again["cached"] is True


def test_synthesis_validation(client):
    assert client.post("/api/tts", json={"text": ""}).status_code == 422
    assert client.post("/api/tts", json={"text": "x" * 501}).status_code == 422
    assert (
        client.post("/api/tts", json={"text": "hello", "rate": 999}).status_code == 422
    )


def test_audio_filename_validation(client):
    assert client.get("/api/tts/audio/not-a-wav.txt").status_code == 422
    assert client.get("/api/tts/audio/0123456789abcdef0123.wav").status_code == 422


def test_clear_cache_removes_generated_audio(client):
    data = client.post("/api/tts", json={"text": "Cache test"}).json()
    removed = client.delete("/api/tts/cache").json()
    assert removed["removed"] >= 1
    assert client.get(data["audio_url"]).status_code == 422
