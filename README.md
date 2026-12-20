# Notes Microservices — DevOps Lab Project (CSC336)

I split my Notes app into three microservices plus a database, and automated
build, test, containerization, deployment and monitoring with Jenkins,
Docker, Kubernetes (Minikube), Prometheus and Grafana.

## Architecture

```
browser --> frontend-service (5000) --> api-service (5001) --> db (PostgreSQL 5432)
                                              |
                                              +--> stats-service (5002)
Prometheus scrapes /metrics from all three services + kube-state-metrics
+ kubelet cAdvisor; Grafana visualizes it.
```

| Service | Port | Job |
|---|---|---|
| frontend-service | 5000 | Web UI: list / add / delete notes. Calls the api-service. |
| api-service | 5001 | REST API (`/notes`). Stores notes in PostgreSQL, asks stats-service for the word count on create. If stats is down, the note is still saved with word_count 0. |
| stats-service | 5002 | `POST /stats` returns word count, char count, reading time. |
| db | 5432 | PostgreSQL 16, data on a PersistentVolume. |

Every service exposes `/health` (probes) and `/metrics`
(`http_requests_total`, `http_request_duration_seconds`).

## Run locally with Docker Compose

```bash
docker compose up -d --build
# frontend http://localhost:5000   api http://localhost:5001
# stats    http://localhost:5002   prometheus http://localhost:9090
# grafana  http://localhost:3000   (admin / admin123 unless GRAFANA_PASSWORD is set)
docker compose down
```

Functional tests (Selenium, headless Chrome container):

```bash
docker compose --profile testing up -d --build
FRONTEND_URL=http://frontend-service:5000 SELENIUM_URL=http://localhost:4444/wd/hub \
  pytest tests/functional -q
docker compose --profile testing down
```

(The browser runs inside the selenium container, so it reaches the frontend
by its compose service name.)

## Deploy to Kubernetes (Minikube)

```bash
minikube start
minikube addons enable metrics-server   # required for the HPA

# Replace the image placeholders with my DockerHub user and a tag:
sed -i "s|DOCKERHUB_USERNAME|<dockerhub-user>|g; s|IMAGE_TAG|latest|g" k8s/*.yml

kubectl create namespace notes-app
kubectl create secret generic db-secret -n notes-app \
  --from-literal=username=notesuser --from-literal=password=<db-password>
kubectl create secret generic grafana-admin -n notes-app \
  --from-literal=username=admin --from-literal=password=<grafana-password>

# secret-template.yml is only a template, skip it:
for f in k8s/*.yml; do case "$f" in *secret-template*) ;; *) kubectl apply -f "$f" ;; esac; done
# prometheus.yml / prometheus-compose.yml are configs, not manifests, skip them:
for f in monitoring/*.yml; do case "$f" in *prometheus.yml|*prometheus-compose.yml) ;; *) kubectl apply -f "$f" ;; esac; done

kubectl get pods,svc,hpa -n notes-app
```

Access (NodePorts on the Minikube IP):

- App: `http://$(minikube ip):30080`
- Prometheus: `http://$(minikube ip):30090`
- Grafana: `http://$(minikube ip):30300` (dashboard "Notes Microservices" is
  provisioned automatically, Prometheus is the default data source)

## Jenkins pipeline

The `Jenkinsfile` has 8 stages: Code Fetch, Code Build, Code Unit Testing,
Docker Image Creation (+ DockerHub push), Functional Testing (Selenium),
Kubernetes Deployment, Prometheus and Grafana, Cleanup (after a delay,
parameter `CLEANUP_DELAY_MINUTES`, default 30).

Setup on the EC2 instance (Jenkins and Minikube run on the same host, so
kubectl uses the Jenkins user's kubeconfig):

1. Plugins: Git, Pipeline, Docker Pipeline, JUnit, GitHub Integration.
2. Set `DOCKERHUB_USER` in the Jenkinsfile to my DockerHub username.
3. Credentials (Manage Jenkins -> Credentials):
   - `dockerhub-creds` — DockerHub username + access token
   - `db-credentials` — database username + password
   - `grafana-credentials` — Grafana admin username + password
4. Pipeline job from SCM (this repo, branch `main`, script path `Jenkinsfile`),
   enable "GitHub hook trigger for GITScm polling".
5. GitHub repo -> Settings -> Webhooks -> payload URL
   `http://<ec2-public-ip>:8080/github-webhook/`, content type
   `application/json`, push event only. Every push now runs the pipeline.

## Load testing and scaling demo

```bash
# Normal load
locust -f loadtest/locustfile.py --headless -u 10 -r 2 -t 2m \
  --host http://$(minikube ip):30080
# High load (watch the HPA add api replicas)
locust -f loadtest/locustfile.py --headless -u 100 -r 10 -t 5m \
  --host http://$(minikube ip):30080
kubectl get hpa -n notes-app -w
kubectl get pods -n notes-app -w

# Or the simple curl load script:
./scripts/generate_load.sh http://$(minikube ip):30080 180 20
```

The HPA scales `api-deployment` between 2 and 6 replicas at 50% CPU
utilization of the 100m CPU request.

## Fault tolerance demo

```bash
kubectl get pods -n notes-app
kubectl delete pod <one-api-pod> -n notes-app
kubectl get pods -n notes-app -w   # replacement pod is created automatically
curl http://$(minikube ip):30080/  # app stays available through the Service
```

## Rolling update demo

```bash
kubectl set image deployment/api-deployment \
  api-service=<dockerhub-user>/notes-api:<new-tag> -n notes-app
kubectl rollout status deployment/api-deployment -n notes-app
kubectl rollout history deployment/api-deployment -n notes-app
# maxSurge 1 / maxUnavailable 0: new pod is ready before an old one stops.
```

## Cleanup

The pipeline's Cleanup stage does this automatically after the delay.
Manually:

```bash
docker compose --profile testing down
kubectl delete -f k8s/ --ignore-not-found
for f in monitoring/*.yml; do case "$f" in *prometheus.yml|*prometheus-compose.yml) ;; *) kubectl delete -f "$f" --ignore-not-found ;; esac; done
```
