# BELIEF — Backend (BE)

[![pipeline status](https://gitlab.cs.ut.ee/devops/teams/belief/BE/badges/main/pipeline.svg)](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines?ref=main)
[![coverage report](https://gitlab.cs.ut.ee/devops/teams/belief/BE/badges/main/coverage.svg?job=coverage-report&min_good=50&min_acceptable=50&min_medium=50&key_text=coverage)](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/commits/main)

Backend service for the BELIEF project (a Reddit-like platform), built with Python.

## Table of contents

- [Tech Stack](#tech-stack)
- [Local Environment](#local-environment)
  - [Getting Started](#getting-started)
- [Documentation](#documentation)
- [AI Usage](#ai-usage)
- [Branching & Merge Strategy](#branching--merge-strategy)
- [Code Quality & Tooling](#code-quality--tooling)
- [CI/CD](#cicd)
- [Development Workflow](docs/dev.md#development-workflow)
- [Current Status](#current-status)

## Tech Stack

- **Language/Framework:** Python
- **Architecture:** Hexagonal (ports & adapters) — `core`/`adapter`/`application` layout, single monolithic service — see [design.md](docs/design.md) for details and [conventions.md](docs/conventions.md) for contributor rules.
  - Auth and post privacy/image authorization use dedicated core usecases,
    narrow storage adapters, and typed database entities. Auth credentials remain
    internal; controllers handle validation and HTTP/cookie transport only.
- **Database:** PostgreSQL (users, sessions, posts, votes) — schema and rationale in [design.md](docs/design.md#database).
- **Metrics:** OpenTelemetry SDK with the Prometheus exporter, served at `http://127.0.0.1:9464/metrics` (loopback only, separate from the app port) — catalogue in [design.md](docs/design.md#metrics).
- **Repo structure:** Multi-repo — this repository contains the backend only.
  - Frontend: `belief-FE`
  - Shared/cross-repo docs: `belief-docs`
  - Infra: a single VM (`belief-reddit-vm.cloud.ut.ee`), provisioned with Ansible — no containers; see [dev.md](docs/dev.md#vm-deployment)

## Local Environment

- **IDE:** PyCharm

### Getting Started

Prerequisites: Python 3.14 (3.12 minimum), Git, and a running PostgreSQL
service — see [dev.md](docs/dev.md#prerequisites) for installing each from
scratch.

```powershell
# Create and activate the project virtual environment (once per clone)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install application and development dependencies
python -m pip install -r requirements-dev.txt

# Enable local Git hooks (once per clone)
python -m pre_commit install

# Create the local database role and database (once per machine)
psql -U postgres -h localhost -c "CREATE ROLE belief WITH LOGIN PASSWORD 'belief';"
psql -U postgres -h localhost -c "CREATE DATABASE belief OWNER belief;"

# Run the app locally
python -m uvicorn main:app --reload
```

The full walkthrough, including installing PostgreSQL as a service and
troubleshooting, is in [dev.md](docs/dev.md#clone-and-set-up).

The app will be running at `http://127.0.0.1:8000`. Check it's working by visiting:

```
http://127.0.0.1:8000/health
```

should see `{"status":"ok"}`.

The backend exposes health, account, posts, and realtime endpoints. The shared
[API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#api-endpoints)
is the cross-repository contract; see [design.md](docs/design.md#api-endpoints)
for BE implementation ownership or browse the live docs at
`http://127.0.0.1:8000/docs`.

For local FE/BE integration, CORS/origin settings, and the two-service startup
sequence, use the shared
[full-stack setup](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md#ports-urls-and-cors).

## Documentation

Documentation is split by purpose:

| File                                  | Purpose |
|---------------------------------------|---------|
| [README.md](README.md)                | Project overview, quick start, BE branch-name examples, and status. |
| [design.md](docs/design.md)           | BE architecture and implementation ownership, API pointers, stack versions, and extension points. |
| [dev.md](docs/dev.md)                 | Local setup and commands, tests, CI, VM operations, and troubleshooting. |
| [conventions.md](docs/conventions.md) | Normative BE code, architecture-boundary, data-safety, and test conventions. |

Use `docs/dev.md` for BE setup and operations, `docs/design.md` for
implementation structure, and `docs/conventions.md` for contributor rules.
Cross-repository workflow, local integration, API contracts, and deployment
topology are maintained in the shared
[belief-docs](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/tree/main/docs)
repository.

Optional local docs site for the Python code:

```powershell
python -m pip install pdoc
python -m pdoc core adapter application main --http 127.0.0.1:8001
```

## AI Usage

AI was used throughout this repository, by every team member, always with a
person reviewing, running and testing the result before it was committed.

**Tools**

| Who                 | Tool                                                        |
| ------------------- | ----------------------------------------------------------- |
| Sander Sirge        | Claude (Anthropic); from October 2026 Claude Code (Claude Opus 5.5) |
| Ralf Andreas Vendel | GitHub Copilot in auto mode (GPT-6)                         |
| Georg Lumila        | GitHub Copilot in auto mode (GPT-6)                         |
| Renovate bot        | No AI: automated dependency-update merge requests           |

**Per area.** "Generated" means the AI wrote the first version from the
developer's specification; "assisted" means the developer wrote the change
with AI suggestions and help.

| Area                                   | Main files                                                                                               | People (from Git history)     | AI use                                                                                                                         |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Scaffold, dependencies, tooling        | `pyproject.toml`, `requirements*.in/.txt`, `.pre-commit-config.yaml`                                     | Sander                        | Generated with Claude; gitleaks hook written with Claude Code                                                                  |
| CI/CD pipeline                         | `.gitlab-ci.yml`                                                                                         | Sander, Ralf                  | Generated with Claude; Ralf's first pipeline and test setup assisted by Copilot; `secrets-scan` and deploy timestamps written with Claude Code |
| Hexagonal structure, composition root  | `main.py`, `application/belief_application.py`, `application/composition.py`                            | Sander, later Ralf and Georg  | Generated with Claude; later teammate changes assisted by Copilot                                                              |
| Health check and smoke test            | `core/belief/health/`, `adapter/web/belief/health/`, `tests/smoke/`                                      | Sander                        | Generated with Claude                                                                                                          |
| Posts: create, list, title and image   | `core/belief/posts/`, `adapter/db/belief/posts/`, `posts_controller.py`, `posts_repository.py`           | Ralf, Sander                  | Ralf's endpoints and title/image work assisted by Copilot; Sander's restructure and validation generated with Claude           |
| Voting (toggle, switch, one per user)  | `upvote/downvote_post_usecase.py`, `posts_repository.py`                                                 | Georg, Sander, Ralf           | Georg's and Ralf's changes assisted by Copilot; Sander's with Claude                                                           |
| Accounts, sessions, password change    | `core/belief/auth/`, `adapter/db/belief/auth/`, `adapter/web/belief/auth/`, `application/security.py`    | Ralf                          | Assisted by Copilot                                                                                                            |
| Private posts and image access         | `update_post_privacy_usecase.py`, `view_post_image_usecase.py` and adapters                              | Ralf, Georg                   | Assisted by Copilot                                                                                                            |
| Live updates (WebSocket)               | `posts_realtime.py`, `posts_websocket_controller.py`                                                     | Ralf                          | Assisted by Copilot                                                                                                            |
| XSS hardening and CSP                  | `posts_controller.py` (image checks), `belief_application.py` (`nosniff`), Nginx templates               | Ralf, Georg                   | Assisted by Copilot                                                                                                            |
| Repository refactor, test fixtures, metrics | `adapter/db/beliefdb/*/repository/`, `testsupport/`, `adapter/observability/`, `application/telemetry.py` | Sander                   | Generated with Claude; `app_build_info` and deploy/commit timestamps written with Claude Code                                  |
| VM deployment                          | `ansible/` (playbook, inventory, variables, roles)                                                       | Sander, Ralf                  | Generated with Claude; `alloy` role written with Claude Code; Ralf's changes assisted by Copilot                               |
| Containers and Kubernetes              | `Dockerfile`, `.dockerignore`, `k8s/`                                                                    | Sander                        | Written with Claude Code                                                                                                       |
| Failure drill (MRs !32/!33)            | `ansible/group_vars/all.yml`                                                                             | Sander                        | Prepared with Claude Code                                                                                                      |
| Documentation and docstrings           | `README.md`, `docs/`, Google-style docstrings                                                            | Sander, Ralf, Georg           | Mostly generated with Claude/Claude Code; teammates' edits (e.g. the CSP section) assisted by Copilot                          |

**In the code.** Every source file with AI involvement starts with an
`AI assistance:` note (in the module docstring, or a header comment for YAML,
TOML and INI files) naming the tool and who used it, so the attribution stays
next to the code it describes. JSON files cannot hold comments and are covered
by the table above.

**How AI output was checked.** Architecture choices (hexagonal vs. layered,
monolith vs. microservices, raw SQL vs. ORM) were made by the team after the AI
laid out the trade-offs. Every command in these documents was run by the
developer, and tests, linting, type checks and the running application were
verified before committing; CI then repeats the checks on every push. AI output
is not treated as project truth until a person has reviewed it.

## Branching & Merge Strategy

The shared [BELIEF branching and merge policy](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md)
is authoritative. BE branch-name examples are
`feature-Belief-BE-{description}` and `fix-Belief-BE-{description}`.

## Code Quality & Tooling

Local checks use pytest/pytest-cov, Ruff, mypy, and pre-commit; SonarQube /
SonarCloud remains optional and unconfigured. Run commands are maintained in
[dev.md](docs/dev.md), and language/tooling rules are in
[conventions.md](docs/conventions.md#tooling-and-python-compatibility).

## CI/CD

- `.gitlab-ci.yml` runs build, lint, type-check, and test on pushes; the combined
  unit/integration coverage gate is 90%. GitLab SAST and Secret Detection are
  enabled, and a gitleaks `secrets-scan` job fails the pipeline on any secret; Dependency Scanning is not configured. The badge reports the
  `coverage-report` job on `main` (green at 50%+).
- Only protected-`main` push pipelines can deploy: after all earlier pipeline
  stages succeed, deployment to Kubernetes runs automatically, is serialized, and
  is followed by a public health smoke check. See
  [Containers and Kubernetes](docs/dev.md#containers-and-kubernetes) for deployment
  details and `.gitlab-ci.yml` for exact job conditions. The VM jobs are phasing out
  and kept in `ci/vm-deploy.gitlab-ci.yml`, which the pipeline does not include.

## Current Status

- [x] Health, account/session, posts, voting, privacy, authorized images, and
  viewer-filtered WebSocket updates are implemented; see the
  [shared API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md).
- [x] PostgreSQL-backed persistence, CI quality gates, and Ansible VM deployment
  are in place; see [dev.md](docs/dev.md#vm-deployment) for current operator
  procedures and caveats.
- [x] FE release directories and scoped activation helper are provisioned by
  Ansible; shared prerequisites are in the
  [deployment checklist](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#deployment-checklist).
- [x] OpenTelemetry metrics (counters, gauges, histograms) served in Prometheus
  format on loopback-only port 9464 and verified on the VM; see
  [design.md](docs/design.md#metrics).
- [x] Build/deploy metrics (`app_build_info`, deploy and commit timestamps)
  pushed to the course Grafana by Alloy, provisioned by Ansible; see
  [dev.md](docs/dev.md#metrics-push-with-grafana-alloy).
- [x] XSS hardening, enforced Content-Security-Policy and blocking gitleaks
  secret scanning (pre-commit and CI); see
  [dev.md](docs/dev.md#secrets-detection).
- [ ] SonarQube / SonarCloud — optional, not configured.
