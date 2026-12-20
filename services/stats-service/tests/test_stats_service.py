import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402

from app import app  # noqa: E402


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_word_count(client):
    resp = client.post("/stats", json={"text": "Kubernetes scales pods automatically"})
    data = resp.get_json()
    assert resp.status_code == 200
    assert data["words"] == 4
    assert data["chars"] == len("Kubernetes scales pods automatically")


def test_empty_text(client):
    resp = client.post("/stats", json={"text": ""})
    data = resp.get_json()
    assert data["words"] == 0
    assert data["chars"] == 0
    assert data["reading_time_sec"] == 0


def test_reading_time(client):
    text = " ".join(["word"] * 200)
    resp = client.post("/stats", json={"text": text})
    # 200 words at 200 words per minute = 60 seconds.
    assert resp.get_json()["reading_time_sec"] == 60.0


def test_missing_text_is_rejected(client):
    resp = client.post("/stats", json={})
    assert resp.status_code == 400


def test_metrics_exposed(client):
    client.get("/health")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"http_requests_total" in resp.data
