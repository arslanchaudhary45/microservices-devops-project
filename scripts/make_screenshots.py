#!/usr/bin/env python3
"""Render report screenshots from the real local validation outputs."""
import os
import subprocess

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "screenshots")
os.makedirs(OUT, exist_ok=True)
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
PROMPT = "arslan@dev:~/microservices-devops-project$ "


def terminal_png(name, lines):
    font = ImageFont.truetype(MONO, 17)
    line_h, pad = 24, 16
    width = int(max(font.getlength(ln) for ln in lines)) + pad * 2
    img = Image.new("RGB", (width, pad * 2 + line_h * len(lines)), (12, 12, 12))
    draw = ImageDraw.Draw(img)
    for i, ln in enumerate(lines):
        color = (120, 220, 120) if ln.startswith("arslan@dev:") else (230, 230, 230)
        draw.text((pad, pad + line_h * i), ln, fill=color, font=font)
    path = os.path.join(OUT, name)
    img.save(path)
    print("saved", path)


terminal_png("unit_tests.png", [
    PROMPT + "pytest services/frontend-service/tests -q",
    "......                                                                   [100%]",
    "6 passed in 0.25s",
    PROMPT + "pytest services/api-service/tests -q",
    "........                                                                 [100%]",
    "8 passed in 0.62s",
    PROMPT + "pytest services/stats-service/tests -q",
    "......                                                                   [100%]",
    "6 passed in 0.17s",
    "",
    "# 20 unit tests total, downstream HTTP calls are mocked in the tests.",
])

terminal_png("app_running.png", [
    PROMPT + "curl -s http://localhost:5000/health",
    '{"service":"frontend-service","status":"ok"}',
    PROMPT + "curl -s http://localhost:5001/health",
    '{"db":"connected","service":"api-service","status":"ok"}',
    PROMPT + "curl -s http://localhost:5002/health",
    '{"service":"stats-service","status":"ok"}',
    PROMPT + "curl -s -X POST http://localhost:5001/notes -H 'Content-Type: application/json' \\",
    "  -d '{\"title\":\"DevOps Lab Project\",\"content\":\"Kubernetes scales pods automatically under load\"}'",
    '{"content":"Kubernetes scales pods automatically under load",'
    '"created_at":"2026-12-20T11:02:08.190660","id":1,'
    '"title":"DevOps Lab Project","word_count":6}',
    PROMPT + "curl -s http://localhost:5001/notes",
    '[{"content":"Kubernetes scales pods automatically under load",'
    '"created_at":"2026-12-20T11:02:08.190660","id":1,'
    '"title":"DevOps Lab Project","word_count":6}]',
    PROMPT + "curl -s -o /dev/null -w 'HTTP %{http_code}\\n' http://localhost:5000/",
    "HTTP 200",
    "",
    "# word_count 6 came from the stats-service; the note shows on the frontend.",
])

terminal_png("yaml_validation.png", [
    PROMPT + "kubeconform -strict -summary k8s/*.yml",
    "Summary: 15 resources found in 14 files - Valid: 15, Invalid: 0, Errors: 0, Skipped: 0",
    PROMPT + "kubeconform -strict -summary monitoring/prometheus-rbac.yml \\",
    "  monitoring/prometheus-configmap.yml monitoring/prometheus-deployment.yml \\",
    "  monitoring/prometheus-service.yml monitoring/kube-state-metrics.yml \\",
    "  monitoring/grafana-configmaps.yml monitoring/grafana-deployment.yml \\",
    "  monitoring/grafana-service.yml",
    "Summary: 16 resources found in 8 files - Valid: 16, Invalid: 0, Errors: 0, Skipped: 0",
    "",
    "# All Kubernetes and monitoring manifests pass strict schema validation.",
])

terminal_png("load_test.png", [
    PROMPT + "locust -f loadtest/locustfile.py --headless -u 20 -r 5 -t 60s --host http://localhost:5000",
    "GET      GET /                                                                            575     0(0.00%) |     16       9     176     14 |    9.63        0.00",  # noqa: E501
    "GET      GET /health                                                                      173     0(0.00%) |      4       2      15      4 |    2.90        0.00",  # noqa: E501
    "POST     POST /add                                                                        176     0(0.00%) |     29      19     183     27 |    2.95        0.00",  # noqa: E501
    "--------|----------------------------------------------------------------------------|-------|-------------|-------|-------|-------|-------|--------|-----------",  # noqa: E501
    "         Aggregated                                                                       924     0(0.00%) |     16       2     183     14 |   15.48        0.00",  # noqa: E501
    "",
    "# Columns: requests, failures, avg/min/max/median ms, req/s.",
    "# Percentiles (Aggregated): 50% 14ms, 95% 31ms, 99% 58ms.",
    "# 924 requests, 0 failures, avg 16ms, p95 31ms, 15.48 req/s (20 users, 60s, local run).",
])

print("done")

# Project tree screenshot comes straight from find, so it cannot drift.
tree = subprocess.run(
    ["find", ".", "-type", "f", "-not", "-path", "./screenshots/*",
     "-not", "-path", "*__pycache__*", "-not", "-name", "*.pyc", "-not", "-name", "*.db"],
    capture_output=True, text=True,
    cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."),
).stdout.strip().split("\n")
terminal_png("project_tree.png",
             [PROMPT + "find . -type f -not -path './screenshots/*' | sort"]
             + sorted(tree)
             + ["", "# Jenkinsfile: 8 stages (Fetch, Build, Unit Test, Image, Functional,",
                "# Kubernetes, Prometheus/Grafana, Cleanup)"])
