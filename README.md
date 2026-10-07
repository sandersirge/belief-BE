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
- [Development Workflow](#development-workflow)
- [Current Status](#current-status)

## Tech Stack

- **Language/Framework:** Python
- **Architecture:** Hexagonal (ports & adapters) — `core`/`adapter`/`application` layout, single monolithic service — see [design.md](docs/design.md) for details.
- **Repo structure:** Multi-repo — this repository contains the backend only.
  - Frontend: `belief-FE`
  - Shared/cross-repo docs: `belief-docs`
  - Infra: a single VM (`belief-reddit-vm.cloud.ut.ee`), provisioned with Ansible — no containers; see [dev.md](docs/dev.md#vm-deployment)

## Local Environment

- **IDE:** PyCharm

### Getting Started

```powershell
# Install application and development dependencies
python -m pip install -r requirements-dev.txt

# Enable local Git hooks (once per clone)
python -m pre_commit install

# Run the app locally
python -m uvicorn main:app --reload
```

The app will be running at `http://127.0.0.1:8000`. Check it's working by visiting:

```
http://127.0.0.1:8000/health
```

should see `{"status":"ok"}`.

The backend also exposes a posts API (create, list, upvote, downvote) — see [design.md](docs/design.md#api-endpoints) for the full list, or browse the live interactive docs at `http://127.0.0.1:8000/docs` while the app is running.

CORS is configured to allow requests from the frontend's local dev server (`http://localhost:4200`), so the two can be run and tested together locally. To run both applications together, see [belief-docs/docs/full-stack-setup.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md).

## Documentation

Documentation is split by purpose:

| File                        | Purpose                                                                                                                                                                            |
|-----------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [README.md](README.md)      | Project overview, quick start, branching workflow, tooling summary, and current status.                                                                                            |
| [design.md](docs/design.md) | Backend scope and architecture, frontend/backend separation, stack versions, API endpoints, important function signatures, and future extension points.                            |
| [dev.md](docs/dev.md)       | Step-by-step clone and environment setup, running with hot reload, browser access, tests, coverage, linting, formatting, type checks, pre-commit hooks, CI, and troubleshooting.   |

Start with `docs/dev.md` when setting up a local environment, and `docs/design.md` when learning how
the backend is structured. Documentation and analysis that spans more than this one repo (branching
strategy, full-stack local setup, stack/architecture analysis, delivery metrics) lives in the
separate `belief-docs` repo instead of being duplicated here.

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

We use a **trunk-based workflow**: only **one feature branch is active at a time**, and it must
**live for at most one day** before merging back into `main`. Branches are named
`feature-Belief-BE-{description}` / `fix-Belief-BE-{description}`, commits start with
`Belief: {description}`, and merge requests are titled `Belief (BE): {task description}`.

The full workflow (review requirements, protected `main`, pipeline gating, and the day-to-day
pull/branch/commit/push/merge steps) is shared across every BELIEF repo and documented once in
[belief-docs/docs/branching.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md),
rather than being duplicated here.

## Code Quality & Tooling

> Tools currently in use for the backend, unless marked optional. Local commands are in [dev.md](docs/dev.md).

| Area                             | Tool                            |
|----------------------------------|---------------------------------|
| Unit testing                     | `pytest`                        |
| Smoke testing                    | `pytest` (`@pytest.mark.smoke`) |
| Linting                          | `Ruff`                          |
| Formatting                       | `Ruff formatter`                |
| Type checking                    | `mypy`                          |
| Code coverage                    | `pytest-cov`                    |
| Dependency/security scanning     | GitLab (built-in)               |
| Pre-commit checks                | `pre-commit`                    |
| CI/CD                            | GitLab CI/CD                    |
| Code quality (optional)          | SonarQube / SonarCloud          |

## CI/CD

- Pipeline is defined in `.gitlab-ci.yml`.
- `build`, `lint`, `type-check`, and `test` run on every push, to any branch (no `rules`/`only`/`except`
  restricting them — GitLab's default pipeline trigger behavior); `deploy` and `smoke` are
  restricted to the `main` branch only (see below).
- Active stage(s): all of them (`build`, `lint`, `type-check`, `test`, `deploy`, `smoke`) do real work.
- `build` installs dependencies and byte-compiles the application (`python -m compileall`) on every
  push; on `main` it additionally packages a deployable `dist/*.tar.gz` artifact.
- CI enforces Ruff linting and formatting, runs mypy, and publishes combined unit+integration pytest-cov coverage reports (90% minimum, see [design.md](docs/design.md)). The README badge above reflects the `coverage-report` job's result on `main`, colored green at 50%+ and red below it.
- `deploy` (manual approval on protected `main` push pipelines, after all earlier
  stages succeed, serialized via `resource_group: production`) runs `ansible-playbook` over SSH
  to provision/update `belief-reddit-vm.cloud.ut.ee` — systemd, Nginx, PostgreSQL config, and
  (optionally) Let's Encrypt TLS, with no containers involved. `smoke` then verifies the deployed
  app's public `/api/health` endpoint actually responds. See [dev.md](docs/dev.md#vm-deployment) for
  the full mechanics, required GitLab CI/CD variables, and how to run the playbook manually.

## Development Workflow

Day-to-day steps (pull, branch, develop, test, push, open a Merge Request, merge) are documented in
[dev.md](docs/dev.md#development-workflow); the underlying branch naming, commit message, and merge
request title conventions are the shared policy in
[belief-docs/docs/branching.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md).

## Current Status

- [x] App running locally (`/health` endpoint via FastAPI + uvicorn)
- [x] Posts feature (create, list, upvote, downvote, optional title + image) implemented, 90%+ test coverage enforced
- [x] Persistent storage for posts — PostgreSQL-backed (`PostgresPostsRepository`), survives restarts
- [x] CORS configured for local frontend integration (`http://localhost:4200`)
- [x] `requirements.txt` set up
- [x] Linting (Ruff) set up
- [x] Type checking (mypy) set up
- [x] Formatting (Ruff formatter) — local hooks and CI check
- [x] Code coverage (pytest-cov) — local reports and CI coverage artifact, combined across unit + integration suites
- [x] Smoke tests (`tests/smoke`) — initial `/health` check in place locally, excluded from default runs; CI's own `smoke-tests` job checks the deployed app's public health endpoint instead
- [x] Dependency/security scanning (GitLab SAST + Secret Detection) — enabled
- [x] Pre-commit checks — Ruff lint and format hooks (enable with `python -m pre_commit install`)
- [x] CI/CD pipeline (`build`, `lint`, `type-check`, `test`, `deploy`, `smoke` stages) — set up
- [x] VM deployment (Ansible, non-Docker) — `belief-reddit-vm.cloud.ut.ee`: systemd + Nginx + PostgreSQL, HTTP by default, TLS available via `ENABLE_TLS` once ready; see [dev.md](docs/dev.md#vm-deployment)
- [ ] SonarQube / SonarCloud — optional, not set up
- [x] FE directory contract provisioned in Ansible: static releases under `/var/www/belief-releases`, an active `/var/www/belief` symlink, and a scoped activation helper.
- [x] FE activation script uses `sudo -n /usr/local/sbin/belief-activate-frontend "$release"`; keep FE deployment disabled until provisioning and HTTPS are ready.
