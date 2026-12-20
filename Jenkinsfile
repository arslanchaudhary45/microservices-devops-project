// Notes Microservices CI/CD pipeline (CSC336 Lab Project).
// Jenkins runs on the same EC2 instance as Minikube, so kubectl uses the
// kubeconfig of the user running Jenkins (~/.kube/config, minikube context).
// The GitHub webhook (push event) triggers this pipeline automatically.
pipeline {
    agent any

    parameters {
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '30',
               description: 'Minutes to keep the deployment up for verification before cleanup')
    }

    environment {
        // Replace with my DockerHub username before the first run.
        DOCKERHUB_USER = 'DOCKERHUB_USERNAME'
        IMAGE_TAG = "${BUILD_NUMBER}"
        K8S_NAMESPACE = 'notes-app'
    }

    triggers {
        githubPush()
    }

    stages {

        // Stage 1: fetch the code from GitHub and show what was checked out.
        stage('Code Fetch') {
            steps {
                script {
                    def scmVars = checkout scm
                    echo "Repository: ${scmVars.GIT_URL ?: env.GIT_URL}"
                    echo "Branch: ${scmVars.GIT_BRANCH}"
                    echo "Commit: ${scmVars.GIT_COMMIT}"
                    echo "Checkout status: SUCCESS"
                }
            }
        }

        // Stage 2: install each service's dependencies inside a Docker
        // build agent. If pip fails, sh exits non-zero and the pipeline
        // stops, so later stages never run on a broken build.
        stage('Code Build') {
            steps {
                script {
                    ['frontend-service', 'api-service', 'stats-service'].each { svc ->
                        echo "Building ${svc}"
                        docker.image('python:3.12-slim').inside {
                            sh "pip install --no-cache-dir -r services/${svc}/requirements.txt"
                        }
                    }
                }
            }
        }

        // Stage 3: run the pytest unit tests of every service and publish
        // the JUnit reports. A failing test fails this stage, so the
        // image/deploy stages only run when all tests pass.
        stage('Code Unit Testing') {
            steps {
                sh 'mkdir -p test-reports'
                script {
                    ['frontend-service', 'api-service', 'stats-service'].each { svc ->
                        echo "Unit testing ${svc}"
                        docker.image('python:3.12-slim').inside {
                            sh """
                                pip install --no-cache-dir pytest -r services/${svc}/requirements.txt
                                pytest services/${svc}/tests -q --junitxml=test-reports/${svc}.xml
                            """
                        }
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'test-reports/*.xml'
                }
            }
        }

        // Stage 4: build the three service images, tag them with the build
        // number and latest, and push them to DockerHub. The Kubernetes
        // manifests use the same image names and the build-number tag.
        stage('Docker Image Creation') {
            steps {
                sh '''
                    docker build -t $DOCKERHUB_USER/notes-frontend:$IMAGE_TAG \
                                 -t $DOCKERHUB_USER/notes-frontend:latest services/frontend-service
                    docker build -t $DOCKERHUB_USER/notes-api:$IMAGE_TAG \
                                 -t $DOCKERHUB_USER/notes-api:latest services/api-service
                    docker build -t $DOCKERHUB_USER/notes-stats:$IMAGE_TAG \
                                 -t $DOCKERHUB_USER/notes-stats:latest services/stats-service
                '''
                withCredentials([usernamePassword(credentialsId: 'dockerhub-creds',
                                                  usernameVariable: 'DH_USER',
                                                  passwordVariable: 'DH_PASS')]) {
                    sh '''
                        echo $DH_PASS | docker login -u $DH_USER --password-stdin
                        docker push $DOCKERHUB_USER/notes-frontend:$IMAGE_TAG
                        docker push $DOCKERHUB_USER/notes-frontend:latest
                        docker push $DOCKERHUB_USER/notes-api:$IMAGE_TAG
                        docker push $DOCKERHUB_USER/notes-api:latest
                        docker push $DOCKERHUB_USER/notes-stats:$IMAGE_TAG
                        docker push $DOCKERHUB_USER/notes-stats:latest
                    '''
                }
            }
            post {
                always {
                    sh 'docker logout || true'
                }
            }
        }

        // Stage 5: start the whole stack plus headless Chrome with Docker
        // Compose and run the Selenium functional tests against the real
        // frontend. The browser runs inside the selenium container, so it
        // reaches the frontend by its compose service name. Failed tests
        // save screenshots under screenshots/functional/.
        stage('Functional Testing') {
            steps {
                sh 'mkdir -p test-reports screenshots/functional'
                sh 'docker compose --profile testing up -d --build'
                sh '''
                    for i in $(seq 1 30); do
                        if curl -sf http://localhost:5000/health > /dev/null; then
                            echo "frontend is up"
                            break
                        fi
                        sleep 2
                    done
                '''
                script {
                    docker.image('python:3.12-slim').inside('--network host') {
                        sh '''
                            pip install --no-cache-dir -r tests/functional/requirements.txt
                            FRONTEND_URL=http://frontend-service:5000 \
                            SELENIUM_URL=http://localhost:4444/wd/hub \
                            pytest tests/functional -q --junitxml=test-reports/functional.xml
                        '''
                    }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'test-reports/functional.xml'
                    archiveArtifacts artifacts: 'screenshots/functional/**', allowEmptyArchive: true
                    sh 'docker compose --profile testing down || true'
                }
            }
        }

        // Stage 6: deploy everything to Minikube. The image placeholders in
        // k8s/*.yml are replaced with the DockerHub user and this build's
        // tag, and the database secret is created from Jenkins credentials
        // (never committed to Git). secret-template.yml is skipped because
        // it only holds placeholders.
        stage('Kubernetes Deployment') {
            steps {
                sh 'sed -i "s|DOCKERHUB_USERNAME|$DOCKERHUB_USER|g; s|IMAGE_TAG|$IMAGE_TAG|g" k8s/*.yml'
                withCredentials([usernamePassword(credentialsId: 'db-credentials',
                                                  usernameVariable: 'DB_USER',
                                                  passwordVariable: 'DB_PASS')]) {
                    sh '''
                        kubectl create namespace $K8S_NAMESPACE --dry-run=client -o yaml | kubectl apply -f -
                        kubectl create secret generic db-secret -n $K8S_NAMESPACE \
                            --from-literal=username="$DB_USER" \
                            --from-literal=password="$DB_PASS" \
                            --dry-run=client -o yaml | kubectl apply -f -
                    '''
                }
                sh '''
                    for f in k8s/*.yml; do
                        case "$f" in
                            *secret-template*) echo "skipping template $f" ;;
                            *) kubectl apply -f "$f" ;;
                        esac
                    done
                    kubectl rollout status deployment/db -n $K8S_NAMESPACE --timeout=180s
                    kubectl rollout status deployment/stats-deployment -n $K8S_NAMESPACE --timeout=180s
                    kubectl rollout status deployment/api-deployment -n $K8S_NAMESPACE --timeout=180s
                    kubectl rollout status deployment/frontend-deployment -n $K8S_NAMESPACE --timeout=180s
                    kubectl get pods,svc,hpa -n $K8S_NAMESPACE
                '''
            }
        }

        // Stage 7: deploy Prometheus + Grafana (+ kube-state-metrics) and
        // verify both answer their health endpoints. The standalone
        // prometheus.yml / prometheus-compose.yml files are configs, not
        // Kubernetes manifests, so they are skipped.
        stage('Prometheus and Grafana') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'grafana-credentials',
                                                  usernameVariable: 'GF_USER',
                                                  passwordVariable: 'GF_PASS')]) {
                    sh '''
                        kubectl create secret generic grafana-admin -n $K8S_NAMESPACE \
                            --from-literal=username="$GF_USER" \
                            --from-literal=password="$GF_PASS" \
                            --dry-run=client -o yaml | kubectl apply -f -
                    '''
                }
                sh '''
                    for f in monitoring/*.yml; do
                        case "$f" in
                            *prometheus.yml|*prometheus-compose.yml) echo "skipping config $f" ;;
                            *) kubectl apply -f "$f" ;;
                        esac
                    done
                    kubectl rollout status deployment/prometheus -n $K8S_NAMESPACE --timeout=180s
                    kubectl rollout status deployment/grafana -n $K8S_NAMESPACE --timeout=180s
                    kubectl exec -n $K8S_NAMESPACE deploy/prometheus -- wget -qO- http://localhost:9090/-/healthy
                    kubectl exec -n $K8S_NAMESPACE deploy/grafana -- wget -qO- http://localhost:3000/api/health
                    kubectl get pods,svc -n $K8S_NAMESPACE
                '''
            }
        }

        // Stage 8: wait so the deployment and dashboards can be verified,
        // then remove the compose stack, the local images and every
        // Kubernetes resource (Deployments, Services, HPA, PV/PVC,
        // Prometheus, Grafana).
        stage('Cleanup') {
            steps {
                echo "Keeping the deployment up for ${params.CLEANUP_DELAY_MINUTES} minutes before cleanup"
                sleep(time: params.CLEANUP_DELAY_MINUTES.toInteger(), unit: 'MINUTES')
                sh 'docker compose --profile testing down || true'
                sh '''
                    docker rmi $DOCKERHUB_USER/notes-frontend:$IMAGE_TAG $DOCKERHUB_USER/notes-frontend:latest || true
                    docker rmi $DOCKERHUB_USER/notes-api:$IMAGE_TAG $DOCKERHUB_USER/notes-api:latest || true
                    docker rmi $DOCKERHUB_USER/notes-stats:$IMAGE_TAG $DOCKERHUB_USER/notes-stats:latest || true
                '''
                sh '''
                    kubectl delete -f k8s/ --ignore-not-found || true
                    for f in monitoring/*.yml; do
                        case "$f" in
                            *prometheus.yml|*prometheus-compose.yml) ;;
                            *) kubectl delete -f "$f" --ignore-not-found || true ;;
                        esac
                    done
                '''
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'test-reports/*.xml'
            archiveArtifacts artifacts: 'test-reports/*.xml, screenshots/functional/**',
                             allowEmptyArchive: true
        }
    }
}
