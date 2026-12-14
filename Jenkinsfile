// =============================================================================
// Smart College Timetable Generator - Jenkins CI/CD pipeline
//
//   Checkout -> Unit Tests (Docker, JUnit) -> Build Image -> Push Versioned Image
//            -> Deploy to Kubernetes (kind) -> Smoke Test        (auto-rollback on failure)
//
// Every build produces an immutable image  localhost:5001/timetable-generator:1.0.<BUILD_NUMBER>
// in the local registry, so any earlier version can be redeployed or rolled back.
//
// Source:   "Pipeline script from SCM" (Git/GitHub)  -> `checkout scm`
//           no SCM configured yet (local folder job) -> copies env.TIMETABLE_SOURCE_DIR
// Requires: Docker + kubectl on the agent; Jenkins credential "kubeconfig-timetable"
//           (Secret file); plugins: workflow-aggregator, junit, credentials-binding, timestamper.
// Works on Windows (bat) and Linux (sh) agents.
// =============================================================================

def run(String cmd) { if (isUnix()) { sh cmd } else { bat cmd } }
def runStatus(String cmd) { isUnix() ? sh(script: cmd, returnStatus: true) : bat(script: cmd, returnStatus: true) }

pipeline {
    agent any

    options {
        timestamps()
        skipDefaultCheckout(true)
        disableConcurrentBuilds()
        buildDiscarder(logRotator(numToKeepStr: '25'))
        timeout(time: 30, unit: 'MINUTES')
    }

    parameters {
        booleanParam(name: 'DEPLOY', defaultValue: true,
                     description: 'Deploy the new image to the Kubernetes cluster after tests pass')
    }

    environment {
        APP_NAME  = 'timetable-generator'
        REGISTRY  = 'localhost:5001'
        IMAGE     = "${REGISTRY}/${APP_NAME}"
        VERSION   = "1.0.${BUILD_NUMBER}"
        K8S_NS    = 'timetable'
        APP_URL   = 'http://localhost:30501'
        TEST_NAME = "tt-test-${BUILD_NUMBER}"
    }

    stages {
        stage('Checkout') {
            steps {
                script {
                    boolean hasScm = true
                    // Inline-script jobs have no SCM: touching `scm` throws an AbortException there.
                    try { scm } catch (err) { hasScm = false }
                    if (hasScm) {
                        def scmVars = checkout scm
                        String commit = scmVars?.GIT_COMMIT ?: ''
                        env.BUILD_REF = commit ? commit.substring(0, 7) : "build-${BUILD_NUMBER}"
                    } else if (env.TIMETABLE_SOURCE_DIR) {
                        echo "No SCM configured - building local folder ${env.TIMETABLE_SOURCE_DIR}"
                        deleteDir()
                        if (isUnix()) {
                            sh "cp -a '${env.TIMETABLE_SOURCE_DIR}/.' ."
                        } else {
                            // robocopy exit codes 0-7 mean success
                            bat "robocopy \"${env.TIMETABLE_SOURCE_DIR}\" . /E /NFL /NDL /NJH /NP /XD .git .secrets .venv venv __pycache__ .pytest_cache reports & if %ERRORLEVEL% LSS 8 exit /b 0"
                        }
                        env.BUILD_REF = "local-${BUILD_NUMBER}"
                    } else {
                        error 'No SCM and no TIMETABLE_SOURCE_DIR configured - nothing to build.'
                    }
                    currentBuild.displayName = "#${BUILD_NUMBER} v${VERSION}"
                }
            }
        }

        stage('Unit Tests') {
            steps {
                script {
                    run "docker build --target test -t ${APP_NAME}:test-${BUILD_NUMBER} ."
                    runStatus "docker rm -f ${TEST_NAME}"
                    run "docker create --name ${TEST_NAME} ${APP_NAME}:test-${BUILD_NUMBER}"
                    int rc = runStatus "docker start -a ${TEST_NAME}"
                    dir('reports') { writeFile file: '.keep', text: '' }
                    run "docker cp ${TEST_NAME}:/app/reports/junit.xml reports/junit.xml"
                    if (rc != 0) { error "Unit tests failed (exit code ${rc})" }
                }
            }
            post {
                always {
                    junit allowEmptyResults: true, testResults: 'reports/junit.xml'
                    script {
                        runStatus "docker rm -f ${TEST_NAME}"
                        runStatus "docker rmi ${APP_NAME}:test-${BUILD_NUMBER}"
                    }
                }
            }
        }

        stage('Build Image') {
            steps {
                script {
                    String created = isUnix()
                        ? sh(script: 'date -u +%Y-%m-%dT%H:%M:%SZ', returnStdout: true).trim()
                        : powershell(script: "(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')", returnStdout: true).trim()
                    run "docker build --target runtime --build-arg APP_VERSION=${VERSION} --build-arg BUILD_REF=${env.BUILD_REF} --build-arg BUILD_DATE=${created} -t ${IMAGE}:${VERSION} -t ${IMAGE}:latest ."
                }
            }
        }

        stage('Push Versioned Image') {
            steps {
                script {
                    run "docker push ${IMAGE}:${VERSION}"
                    run "docker push ${IMAGE}:latest"
                }
            }
        }

        stage('Deploy to Kubernetes') {
            when { expression { params.DEPLOY } }
            steps {
                withCredentials([file(credentialsId: 'kubeconfig-timetable', variable: 'KUBECONFIG')]) {
                    script {
                        writeFile file: 'reports/k8s-rendered.yaml',
                                  text: readFile('k8s/app.yaml').replace('__IMAGE__', "${IMAGE}:${VERSION}")
                        run 'kubectl apply -f reports/k8s-rendered.yaml'
                        run "kubectl -n ${K8S_NS} annotate deployment/${APP_NAME} kubernetes.io/change-cause=\"Jenkins build #${BUILD_NUMBER} - image ${VERSION}\" --overwrite"
                        run "kubectl -n ${K8S_NS} rollout status deployment/${APP_NAME} --timeout=180s"
                        run "kubectl -n ${K8S_NS} get deployment,pods,service -o wide"
                    }
                }
            }
            post {
                failure {
                    withCredentials([file(credentialsId: 'kubeconfig-timetable', variable: 'KUBECONFIG')]) {
                        script {
                            echo 'Rollout failed - rolling back to the previous revision'
                            runStatus "kubectl -n ${K8S_NS} rollout undo deployment/${APP_NAME}"
                        }
                    }
                }
            }
        }

        stage('Smoke Test') {
            when { expression { params.DEPLOY } }
            steps {
                script {
                    if (isUnix()) {
                        sh "curl -fsS --retry 10 --retry-delay 3 --retry-all-errors ${APP_URL}/_stcore/health"
                    } else {
                        powershell """
                            \$ok = \$false
                            for (\$i = 1; \$i -le 10 -and -not \$ok; \$i++) {
                                try {
                                    \$r = Invoke-WebRequest -Uri '${APP_URL}/_stcore/health' -UseBasicParsing -TimeoutSec 5
                                    \$ok = (\$r.StatusCode -eq 200)
                                } catch { Start-Sleep -Seconds 3 }
                            }
                            if (-not \$ok) { throw 'Health check failed: ${APP_URL}/_stcore/health' }
                            Write-Host 'Health check OK: ${APP_URL}/_stcore/health'
                        """
                    }
                    withCredentials([file(credentialsId: 'kubeconfig-timetable', variable: 'KUBECONFIG')]) {
                        run "kubectl -n ${K8S_NS} rollout history deployment/${APP_NAME}"
                    }
                }
            }
        }
    }

    post {
        always {
            archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true, fingerprint: true
        }
        success {
            echo "Released ${IMAGE}:${VERSION} -> ${APP_URL}"
        }
    }
}
