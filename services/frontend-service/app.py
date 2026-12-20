"""Frontend service: web UI for the Notes app.

All data comes from the api-service (API_URL). If the api-service is down
the page still loads and shows an error message instead of crashing.
"""
import os
import time

import requests
from flask import Flask, Response, g, redirect, render_template_string, request, url_for
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = Flask(__name__)
API_URL = os.environ.get("API_URL", "http://api-service:5001")

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the frontend service",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Notes App</title>
  <style>
    body { font-family: sans-serif; margin: 2em auto; max-width: 700px; }
    .error { background: #f8d7da; border: 1px solid #f5c2c7; padding: 0.6em; }
    .note { border: 1px solid #ccc; border-radius: 6px; padding: 0.8em; margin: 0.8em 0; }
    .meta { color: #666; font-size: 0.85em; }
    input[type=text], textarea { width: 100%; margin: 0.3em 0; }
  </style>
</head>
<body>
  <h1>Notes</h1>
  {% if error %}<p class="error">{{ error }}</p>{% endif %}
  <form method="post" action="{{ url_for('add_note') }}">
    <input type="text" name="title" placeholder="Title" required>
    <textarea name="content" placeholder="Write your note..." rows="4" required></textarea>
    <button type="submit">Add Note</button>
  </form>
  {% for note in notes %}
  <div class="note">
    <h3>{{ note.title }}</h3>
    <p>{{ note.content }}</p>
    <p class="meta">{{ note.word_count }} words &middot; {{ note.created_at }}</p>
    <form method="post" action="{{ url_for('delete_note', note_id=note.id) }}">
      <button type="submit">Delete</button>
    </form>
  </div>
  {% else %}
  <p>No notes yet.</p>
  {% endfor %}
</body>
</html>
"""


@app.before_request
def start_timer():
    g.start_time = time.time()


@app.after_request
def record_metrics(response):
    if request.path != "/metrics":
        endpoint = request.url_rule.rule if request.url_rule else request.path
        REQUEST_COUNT.labels(request.method, endpoint, response.status_code).inc()
        REQUEST_LATENCY.labels(request.method, endpoint).observe(time.time() - g.start_time)
    return response


@app.route("/")
def index():
    notes = []
    error = None
    try:
        resp = requests.get(f"{API_URL}/notes", timeout=5)
        resp.raise_for_status()
        notes = resp.json()
    except requests.RequestException:
        error = "Could not load notes: the api-service is unreachable. Please try again shortly."
    return render_template_string(PAGE, notes=notes, error=error)


@app.route("/add", methods=["POST"])
def add_note():
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if title and content:
        try:
            requests.post(f"{API_URL}/notes", json={"title": title, "content": content}, timeout=5)
        except requests.RequestException:
            pass  # The list page will show the error banner if the api is down.
    return redirect(url_for("index"))


@app.route("/delete/<int:note_id>", methods=["POST"])
def delete_note(note_id):
    try:
        requests.delete(f"{API_URL}/notes/{note_id}", timeout=5)
    except requests.RequestException:
        pass
    return redirect(url_for("index"))


@app.route("/health")
def health():
    return {"status": "ok", "service": "frontend-service"}


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
