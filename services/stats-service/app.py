"""Stats service: small text statistics for notes.

The api-service calls POST /stats when a note is created so it can store
the word count with the note.
"""
import time

from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = Flask(__name__)

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the stats service",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)

WORDS_PER_MINUTE = 200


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


@app.route("/stats", methods=["POST"])
def stats():
    data = request.get_json(silent=True) or {}
    if "text" not in data:
        return jsonify({"error": "text is required"}), 400
    text = data["text"] or ""
    words = len(text.split())
    return jsonify({
        "words": words,
        "chars": len(text),
        "reading_time_sec": round(words / WORDS_PER_MINUTE * 60, 1),
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok", "service": "stats-service"})


@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002)
