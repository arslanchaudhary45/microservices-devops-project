import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest  # noqa: E402
import requests  # noqa: E402

from app import app  # noqa: E402

SAMPLE_NOTES = [
    {"id": 1, "title": "First note", "content": "hello world",
     "word_count": 2, "created_at": "2026-12-20T10:00:00"},
]


@pytest.fixture
def client():
    app.config["TESTING"] = True
    return app.test_client()


def mock_api_response(payload):
    resp = MagicMock()
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "ok"


def test_home_page_lists_notes(client):
    with patch("app.requests.get", return_value=mock_api_response(SAMPLE_NOTES)):
        resp = client.get("/")
    assert resp.status_code == 200
    assert b"First note" in resp.data
    assert b"hello world" in resp.data


def test_home_page_survives_api_outage(client):
    with patch("app.requests.get", side_effect=requests.ConnectionError("down")):
        resp = client.get("/")
    # Page still loads with a graceful error instead of crashing.
    assert resp.status_code == 200
    assert b"api-service is unreachable" in resp.data


def test_add_note_calls_api(client):
    with patch("app.requests.post") as mock_post:
        resp = client.post("/add", data={"title": "New", "content": "some text"})
    assert resp.status_code == 302
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["json"] == {"title": "New", "content": "some text"}


def test_delete_note_calls_api(client):
    with patch("app.requests.delete") as mock_delete:
        resp = client.post("/delete/1")
    assert resp.status_code == 302
    mock_delete.assert_called_once()
    assert mock_delete.call_args.args[0].endswith("/notes/1")


def test_metrics_exposed(client):
    client.get("/health")
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"http_requests_total" in resp.data
