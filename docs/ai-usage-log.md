# AI Tool Usage Log (Responsible AI)

The ABL guidelines require using an approved AI tool for ideation, coding, debugging, testing or documentation,
and **validating every AI-generated output**. Record each significant use below: what was asked, what was produced,
how the team validated it, and what was changed or rejected.

Validation methods used: automated tests (44-test suite), Jenkins pipeline run, manual review against the SRS,
running the app, cross-checking with official documentation (Docker, Kubernetes, Jenkins, Jira).

| # | Date | Member | Tool | Purpose | AI output | Validation performed | Accepted / modified / rejected |
|---|---|---|---|---|---|---|---|
| 1 | 14-12-2026 | *(member who ran the session)* | Claude Code (Claude Opus 5.5) | DevOps setup | Multi-stage `Dockerfile` (base/test/runtime), pinned `requirements.txt` | Built the test image; all 44 tests passed inside the container. Runtime image started and `/_stcore/health` returned 200 | Accepted |
| 2 | 14-12-2026 | | Claude Code | Kubernetes | kind cluster config, local registry setup script, Deployment/Service manifests | First rollout failed with `ImagePullBackOff`. The diagnosis found a UTF-8 BOM/CRLF in the generated containerd `hosts.toml`; the script was fixed, and both pods were then Ready with health 200 | Modified (bug found and fixed during validation) |
| 3 | 14-12-2026 | | Claude Code | Jenkins CI/CD | `Jenkinsfile` (test → build → push → deploy → smoke test, rollback), `jenkins/configure_jenkins.py` | Build #1 failed (`scm` unavailable in a non-SCM job) and was fixed. Build #2 passed every stage: 44/44 tests in the JUnit report, image 1.0.2 in the registry, pods running 1.0.2 | Modified, then accepted |
| 4 | 14-12-2026 | | Claude Code | Project management | Jira backlog (9 epics, 36 issues, story points, sprints) and loader script | **Story points are suggestions only.** The team re-estimates in Planning Poker. Stories are reviewed against the SRS | Pending team review |
| 5 | 14-12-2026 | | Claude Code | Documentation | SRS, SDS + UML (Mermaid), WBS, story map, runbook drafts | Team review for accuracy against the code; diagrams rendered and checked | Pending team review |
| 6 | | | | | | | |
| 7 | | | | | | | |

### Earlier development (fill in)
List the AI tools used while writing `scheduler.py`, `constraints.py`, `data.py`, `bbn.py`, `app.py`, together with the prompts' purpose and
how each output was checked. The module test suites (`tests/test_*.py`) are the main evidence of validation.

### Lessons / risks observed
* AI output can look correct and still fail in the real environment. Two of the three DevOps artefacts above needed a fix that
  only surfaced when they were run. **Always run it; never trust it unread.**
* AI-suggested estimates (story points) reflect no knowledge of the team's skills. The team's Planning Poker result overrides them.
* Never paste secrets (API tokens, kubeconfig) into source files or prompts. This project keeps them in the git-ignored `.secrets/` folder.
