"""Recognition-history CRUD endpoints."""

from __future__ import annotations


def test_history_starts_empty(client):
    data = client.get("/api/history").json()
    assert data["items"] == []
    assert data["total"] == 0


def test_history_create_list_delete_and_clear(client):
    created = client.post(
        "/api/history",
        json={
            "text": "Hello thank you",
            "glosses": ["HELLO", "THANK_YOU"],
            "status": "recognized",
            "confidence": 0.81,
            "source": "live",
        },
    )
    assert created.status_code == 201
    item = created.json()
    assert item["text"] == "Hello thank you"
    assert item["glosses"] == ["HELLO", "THANK_YOU"]
    assert item["confidence"] == 0.81

    listed = client.get("/api/history?limit=10").json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == item["id"]

    deleted = client.delete(f"/api/history/{item['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get("/api/history").json()["total"] == 0

    client.post("/api/history", json={"text": "One"})
    client.post("/api/history", json={"text": "Two"})
    cleared = client.delete("/api/history")
    assert cleared.status_code == 200
    assert cleared.json()["deleted"] >= 2
    assert client.get("/api/history").json()["total"] == 0


def test_history_validates_status_and_confidence(client):
    bad_status = client.post(
        "/api/history", json={"text": "x", "status": "invented"}
    )
    assert bad_status.status_code == 422
    bad_confidence = client.post(
        "/api/history", json={"text": "x", "confidence": 1.4}
    )
    assert bad_confidence.status_code == 422
    empty_text = client.post("/api/history", json={"text": ""})
    assert empty_text.status_code == 422
