"""Locust load test against the frontend service.

Normal load:
    locust -f loadtest/locustfile.py --headless -u 10 -r 2 -t 2m \
        --host http://localhost:5000
High load:
    locust -f loadtest/locustfile.py --headless -u 100 -r 10 -t 5m \
        --host http://<minikube-ip>:30080

Watch the Grafana dashboard and `kubectl get hpa -n notes-app -w` while
the high-load run executes to see the api-service scale up.
"""
from locust import HttpUser, between, task


class NotesUser(HttpUser):
    wait_time = between(0.5, 2)

    @task(3)
    def view_notes(self):
        self.client.get("/", name="GET /")

    @task(1)
    def add_note(self):
        self.client.post(
            "/add",
            data={"title": "Load test note", "content": "Created by Locust during load testing"},
            name="POST /add",
        )

    @task(1)
    def health(self):
        self.client.get("/health", name="GET /health")
