"""API service: REST API for notes, backed by PostgreSQL.

On note creation it asks the stats-service for the word count. If the
stats-service is unreachable the note is still saved with word_count = 0,
so a stats outage never blocks note creation.
"""
import os
import time
from datetime import datetime, timezone
from urllib.parse import quote_plus

import requests
from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine, text
from sqlalchemy.orm import declarative_base, scoped_session, sessionmaker

STATS_URL = os.environ.get("STATS_URL", "http://stats-service:5002")

Base = declarative_base()


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    word_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "content": self.content,
            "word_count": self.word_count,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def database_url():
    """DATABASE_URL wins; otherwise build from DB_* parts (Kubernetes);
    otherwise fall back to a local SQLite file for plain local runs."""
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if os.environ.get("DB_HOST"):
        user = quote_plus(os.environ.get("DB_USER", "notesuser"))
        password = quote_plus(os.environ.get("DB_PASSWORD", ""))
        host = os.environ["DB_HOST"]
        port = os.environ.get("DB_PORT", "5432")
        name = os.environ.get("DB_NAME", "notesdb")
        return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{name}"
    return "sqlite:///" + os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes.db")


REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests handled by the api service",
    ["method", "endpoint", "status"],
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
)


def create_app(db_url=None):
    app = Flask(__name__)
    engine = create_engine(db_url or database_url(), pool_pre_ping=True)
    Base.metadata.create_all(engine)
    session_factory = scoped_session(sessionmaker(bind=engine))
    app.extensions["db_session"] = session_factory
    app.extensions["db_engine"] = engine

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

    @app.teardown_appcontext
    def remove_session(exception=None):
        session_factory.remove()

    @app.route("/notes", methods=["GET"])
    def list_notes():
        session = session_factory()
        notes = session.query(Note).order_by(Note.id.desc()).all()
        return jsonify([note.to_dict() for note in notes])

    @app.route("/notes", methods=["POST"])
    def create_note():
        data = request.get_json(silent=True) or {}
        title = (data.get("title") or "").strip()
        content = (data.get("content") or "").strip()
        if not title or not content:
            return jsonify({"error": "title and content are required"}), 400

        word_count = 0
        try:
            resp = requests.post(f"{STATS_URL}/stats", json={"text": content}, timeout=3)
            if resp.ok:
                word_count = resp.json().get("words", 0)
        except requests.RequestException:
            # Resilience: stats-service down must not block note creation.
            word_count = 0

        session = session_factory()
        note = Note(title=title, content=content, word_count=word_count)
        session.add(note)
        session.commit()
        return jsonify(note.to_dict()), 201

    @app.route("/notes/<int:note_id>", methods=["DELETE"])
    def delete_note(note_id):
        session = session_factory()
        note = session.get(Note, note_id)
        if note is None:
            return jsonify({"error": "note not found"}), 404
        session.delete(note)
        session.commit()
        return jsonify({"deleted": note_id})

    @app.route("/health")
    def health():
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "service": "api-service", "db": "connected"})
        except Exception:
            return jsonify({"status": "degraded", "service": "api-service", "db": "unreachable"}), 503

    @app.route("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001)
