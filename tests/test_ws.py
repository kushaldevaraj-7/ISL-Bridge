"""Live WebSocket protocol: ready handshake, commands and frame round-trip."""

from __future__ import annotations

import json

from tests.helpers import encode_jpeg


def test_live_socket_handshake_commands_and_frame(client):
    with client.websocket_connect(
        "/ws/recognize?mode=recognize&enhance=off&denoise=off"
    ) as socket:
        ready = socket.receive_json()
        assert ready["type"] == "ready"
        assert ready["mode"] == "recognize"
        assert ready["vocabulary"]["samples"] == 0
        assert "not stored" in ready["privacy"]

        socket.send_text(json.dumps({"type": "config", "enhance": "on"}))
        config = socket.receive_json()
        assert config == {"type": "config", "enhance": "on", "denoise": "off"}

        socket.send_text(json.dumps({"type": "clear"}))
        cleared = socket.receive_json()
        assert cleared["type"] == "cleared"
        assert cleared["recognition"]["glosses"] == []

        socket.send_text("this is not json")
        error = socket.receive_json()
        assert error["type"] == "error"
        assert "Invalid JSON" in error["message"]

        socket.send_bytes(encode_jpeg())
        frame = socket.receive_json()
        assert frame["type"] == "frame"
        assert frame["mode"] == "recognize"
        assert len(frame["frame"]) > 100
        assert set(frame["landmarks"]) == {
            "pose",
            "left_hand",
            "right_hand",
            "face",
            "hands_visible",
        }
        assert frame["lighting"]["mode"] == "on"
        assert frame["recognition"] is not None
        assert frame["timing"]["total_ms"] >= 0


def test_live_socket_rejects_unknown_command_and_bad_frame(client):
    with client.websocket_connect("/ws/recognize?enhance=auto") as socket:
        assert socket.receive_json()["type"] == "ready"

        socket.send_text(json.dumps({"type": "nonsense"}))
        error = socket.receive_json()
        assert error["type"] == "error"
        assert "Unknown command" in error["message"]

        socket.send_bytes(b"definitely-not-a-jpeg")
        error = socket.receive_json()
        assert error["type"] == "error"
        assert "Could not decode" in error["message"]


def test_enrolment_socket_reports_insufficient_frames_honestly(client):
    with client.websocket_connect("/ws/recognize?mode=enroll") as socket:
        ready = socket.receive_json()
        assert ready["mode"] == "enroll"

        socket.send_text(json.dumps({"type": "enroll_commit", "label": "HELLO"}))
        response = socket.receive_json()
        assert response["type"] == "error"
        assert response["enrollment"]["frames"] == 0
        assert "Record a longer demonstration" in response["message"]

        socket.send_text(json.dumps({"type": "enroll_clear"}))
        cleared = socket.receive_json()
        assert cleared["type"] == "enroll_cleared"
        assert cleared["enrollment"]["frames"] == 0


def test_finalize_command_returns_snapshot(client):
    with client.websocket_connect("/ws/recognize") as socket:
        assert socket.receive_json()["type"] == "ready"
        socket.send_text(json.dumps({"type": "finalize"}))
        response = socket.receive_json()
        assert response["type"] == "finalized"
        assert response["recognition"]["glosses"] == []
