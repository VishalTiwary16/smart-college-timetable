# Individual Contributions

Add USNs, links to your Jira issues, merged pull requests and Jenkins builds. Each member's detailed log is in
`docs/contributions/<name>.md`.

| Member (USN) | Modules / artefacts | Jira issues owned | DevOps role | Evidence |
|---|---|---|---|---|
| Shiven Kumar () | `bbn.py`, `tests/test_bbn.py`, `Jenkinsfile`, `jenkins/configure_jenkins.py`, repository setup, DevOps runbook, demo script | US-14…US-17, TS-04, US-23, US-26, TS-06, TS-09 | **Repository owner** (reviews and merges PRs); Jenkins pipeline, smoke test | PRs: … / Jira: … |
| Suyash Pandey () | `scheduler.py`, `tests/test_scheduler.py`, `Dockerfile`, `.dockerignore`, `k8s/kind-cluster.yaml`, `k8s/setup-local-cluster.ps1`, SDS + UML | US-02, US-07…US-11, TS-02, US-22, US-24 | Docker image, kind cluster, versioned registry | |
| Vishal () | `data.py`, `constraints.py`, `data/sample_data.json`, `tests/test_constraints.py`, `requirements-dev.txt`, `k8s/app.yaml`, AI-usage log | US-03…US-05, US-12, US-13, TS-03, US-25, TS-08 | Kubernetes Deployment/Service | |
| Vikas () | `app.py`, `timetable_utils.py`, `tests/test_frontend_integration.py`, `.streamlit/`, `.devcontainer/`, `jira/`, SRS, project-management doc | US-01, TS-01, US-06, US-18…US-21, TS-05, TS-07, US-27 | Jira administration and integrations | |

## Collaboration practices
* **Fork and pull-request workflow.** Shiven owns the GitHub repository. Suyash, Vishal and Vikas fork it, work on feature branches named
  after Jira keys, and open pull requests. Every PR is reviewed by another member before Shiven merges it.
* Sprint planning, Planning Poker and sprint reviews held together. Record dates and attendees here.
* Integration: `timetable_utils.run_scheduling_pipeline()` joins the scheduler (Suyash), data/constraints (Vishal) and BBN (Shiven)
  with the UI (Vikas). `tests/test_frontend_integration.py` verifies it end to end in every Jenkins build.
