import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
import requests  # noqa: E402

from app import create_app  # noqa: E402


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path}/test.db")
    app.config["TESTING"] = True
    return app.test_client()


def mock_stats(words):
    resp = MagicMock()
    resp.ok = True
    resp.json.return_value = {"words": words, "chars": 10, "reading_time_sec": 1.0}
    return resp


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_create_note_stores_word_count_from_stats(client):
    with patch("app.requests.post", return_value=mock_stats(5)):
        resp = client.post("/notes", json={"title": "DevOps", "content": "one two three four five"})
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["title"] == "DevOps"
    assert data["word_count"] == 5


def test_create_note_survives_stats_outage(client):
    with patch("app.requests.post", side_effect=requests.ConnectionError("down")):
        resp = client.post("/notes", json={"title": "Resilience", "content": "still saved"})
    assert resp.status_code == 201
    assert resp.get_json()["word_count"] == 0


def test_list_notes(client):
    with patch("app.requests.post", return_value=mock_stats(2)):
        client.post("/notes", json={"title": "First", "content": "hello world"})
        client.post("/notes", json={"title": "Second", "content": "hello again"})
    resp = client.get("/notes")
    assert resp.status_code == 200
    titles = [note["title"] for note in resp.get_json()]
    assert titles == ["Second", "First"]  # newest first


def test_delete_note(client):
    with patch("app.requests.post", return_value=mock_stats(1)):
        created = client.post("/notes", json={"title": "Temp", "content": "bye"}).get_json()
    resp = client.delete(f"/notes/{created['id']}")
    assert resp.status_code == 200
    assert client.get("/notes").get_json() == []


def test_delete_missing_note(client):
    resp = client.delete("/notes/999")
    assert resp.status_code == 404


def test_create_note_validation(client):
    assert client.post("/notes", json={"title": "", "content": "x"}).status_code == 400
    assert client.post("/notes", json={"title": "x"}).status_code == 400


def test_metrics_exposed(client):
    client.get("/health")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"http_requests_total" in resp.data
