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

AI (Claude) was used throughout this repository. AI (Claude) generated the posts feature (`core/belief/posts/create_post_usecase.py`, `posts_controller.py`), its tests, CORS middleware, the title/image extension to posts (schema, controller, repository, and adapter changes plus corresponding tests), the non-Docker VM deployment (`ansible/` roles and playbook, the production-config additions in `application/config.py`, and the `.gitlab-ci.yml` deploy/smoke stages), and helped debug environment/CI issues along the way. All code was reviewed, run, and verified locally by the developer.

Its general use was as follows:

**Written primarily by AI (then reviewed, run, and verified by the developer):**
- The initial FastAPI scaffold and the `requirements.txt` / `requirements-dev.txt` dependency pins.
- The hexagonal (ports & adapters) restructure: the root-level `core/`, `adapter/`, `application/` layout (with the repeated `belief`/`beliefdb` subdomain namespace) and the `application/belief_application.py` composition root, with `main.py` as a thin re-export.
- The posts feature — `core/belief/posts/*_usecase.py`, `adapter/web/belief/posts/posts_controller.py` — and its usecase/controller tests.
- The health feature, smoke tests (`tests/smoke/`), and CORS middleware configuration.
- Tooling configuration: `pyproject.toml` (Ruff, pytest, coverage), `.pre-commit-config.yaml`, and `.gitlab-ci.yml`.
- The non-Docker VM deployment: all of `ansible/` (inventory, group vars, playbook, and the six roles), the `deploy`/`smoke` stages in `.gitlab-ci.yml`, and the production-config additions in `application/config.py` (`get_cors_origins`, `get_public_base_url`, `get_upload_dir`).
- This documentation set (`README.md`, [design.md](docs/design.md), [dev.md](docs/dev.md)) and the Google-style docstrings in the source files.

**Where AI assisted rather than authored:**
- Architecture decisions (hexagonal vs layered, monolith vs microservices) — AI presented trade-offs; the developer chose.
- Debugging environment, dependency-pinning, and CI pipeline failures.
- Reviewing the docs for gaps and inconsistencies against project requirements.

**Human responsibility:** every command in these documents was executed locally by the developer, and all tests, linting, type checks, and the running application were verified before anything was committed. AI output is not treated as project truth until reviewed.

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
  stages succeed, Ansible deployment runs automatically, is serialized, and is
  followed by a public health smoke check. See the
  [BE runbook](docs/dev.md#vm-deployment) for deployment details and
  `.gitlab-ci.yml` for exact job conditions.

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
- [ ] SonarQube / SonarCloud — optional, not configured.
