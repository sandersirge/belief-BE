# BELIEF — Backend (BE)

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
- [Current Status](#current-status)

## Tech Stack

- **Language/Framework:** Python
- **Architecture:** Hexagonal (ports & adapters) — `core`/`adapter`/`application` layout, single monolithic service — see [design.md](docs/design.md) for details.
- **Repo structure:** Multi-repo — this repository contains the backend only.
  - Frontend: `belief-FE`
  - Infra (Kubernetes): TBA

## Local Environment

- **IDE:** PyCharm

### Getting Started

This is a scaffold — the goal at this stage is to have a minimal app that runs locally without errors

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

CORS is configured to allow requests from the frontend's local dev server (`http://localhost:4200`), so the two can be run and tested together locally.

## Documentation

Documentation is split by purpose:

| File                        | Purpose                                                                                                                                                                            |
|-----------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [README.md](README.md)      | Project overview, quick start, branching workflow, tooling summary, and current status.                                                                                            |
| [design.md](docs/design.md) | Backend scope and architecture, frontend/backend separation, stack versions, API endpoints, important function signatures, and future extension points.                            |
| [dev.md](docs/dev.md)       | Step-by-step clone and environment setup, running with hot reload, browser access, tests, coverage, linting, formatting, type checks, pre-commit hooks, CI, and troubleshooting.   |

Start with `docs/dev.md` when setting up a local environment, and `docs/design.md` when learning how the backend is structured.

Optional local docs site for the Python code:

```powershell
python -m pip install pdoc
python -m pdoc core adapter application main --http 127.0.0.1:8001
```

## AI Usage

AI (Claude) was used throughout this repository. AI (Claude) generated the posts feature (`core/belief/posts/create_post_usecase.py`, `posts_controller.py`), its tests, CORS middleware, the title/image extension to posts (schema, controller, repository, and adapter changes plus corresponding tests), and helped debug environment/CI issues along the way. All code was reviewed, run, and verified locally by the developer.

Its general use was as follows:

**Written primarily by AI (then reviewed, run, and verified by the developer):**
- The initial FastAPI scaffold and the `requirements.txt` / `requirements-dev.txt` dependency pins.
- The hexagonal (ports & adapters) restructure: the root-level `core/`, `adapter/`, `application/` layout (with the repeated `belief`/`beliefdb` subdomain namespace) and the `application/belief_application.py` composition root, with `main.py` as a thin re-export.
- The posts feature — `core/belief/posts/*_usecase.py`, `adapter/web/belief/posts/posts_controller.py` — and its usecase/controller tests.
- The health feature, smoke tests (`tests/smoke/`), and CORS middleware configuration.
- Tooling configuration: `pyproject.toml` (Ruff, pytest, coverage), `.pre-commit-config.yaml`, and `.gitlab-ci.yml`.
- This documentation set (`README.md`, [design.md](docs/design.md), [dev.md](docs/dev.md)) and the Google-style docstrings in the source files.

**Where AI assisted rather than authored:**
- Architecture decisions (hexagonal vs layered, monolith vs microservices) — AI presented trade-offs; the developer chose.
- Debugging environment, dependency-pinning, and CI pipeline failures.
- Reviewing the docs for gaps and inconsistencies against project requirements.

**Human responsibility:** every command in these documents was executed locally by the developer, and all tests, linting, type checks, and the running application were verified before anything was committed. AI output is not treated as project truth until reviewed.

## Branching & Merge Strategy

We use a **trunk-based workflow**: only **one feature branch is active at a time**, and it must **live for at most one day** before merging back into `main`. This keeps `main` always deployable and avoids long-lived branches drifting out of sync.

- `main` always contains the latest stable, working version of the application.
- One short-lived branch is created from `main` per ticket/feature at a time.
- Branch naming follows `feature-Belief-BE-{description}` or `fix-Belief-BE-{description}`:
  - `feature-Belief-BE-user-registration`
  - `feature-Belief-BE-create-post`
  - `fix-Belief-BE-comment-validation`
- Commit messages start with `Belief: {description of changes made}`, e.g. `Belief: add health check endpoint`.
- Merge request titles start with the repo the change belongs to, followed by the task description: `Belief (BE): {task description}` for this backend repo (`Belief (FE): {task description}` for the frontend repo, etc.).
- A developer works on their ticket exclusively within its branch and commits there.
- The branch is merged into `main` the same day it's created, via a **Pull Request (PR)** reviewed by another team member.
- Once the PR is approved and passes CI, it is merged into `main` and the branch is deleted.
- If a change can't fit in a day, it is split into smaller merge-ready increments rather than extending the branch's lifetime.
- `main` is protected in GitLab (no direct pushes; all changes go through a merge request).
- At least one team member's review is required before merging, as a team convention — the GitLab tier in use doesn't support enforcing mandatory approvals technically.
- Merge requests must have a passing pipeline before merging (enforced via GitLab's "Pipelines must succeed" merge request setting).

**Basic workflow:**
`main → create one short-lived branch (feature-Belief-BE-... / fix-Belief-BE-...) → develop & commit (Belief: ...) → Pull Request (Belief (BE): ...) same day → code review → merge into main → delete branch`

Day-to-day execution steps (pull, branch, commit, push, merge) are documented in [dev.md](docs/dev.md).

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
- Runs automatically on every push, to any branch (no `rules`/`only`/`except` restricting it to `main` yet — GitLab's default pipeline trigger behavior).
- Active stage(s): `lint`, `type-check`, `test` (these do real work)
- CI enforces Ruff linting and formatting, runs mypy, and publishes combined unit+integration pytest-cov coverage reports (90% minimum, see [design.md](docs/design.md)).
- `docker`, `deploy`, and `smoke` stages are defined as **placeholders** that run automatically on every pipeline but currently only `echo` a TODO message (no real build/deploy/smoke run yet). See [dev.md](docs/dev.md#gitlab-cicd-docker-deploy-and-smoke-stages) for what's still needed before they do real work.

## Current Status

- [x] Scaffold running locally (`/health` endpoint via FastAPI + uvicorn)
- [x] Posts feature (create, list, upvote, downvote, optional title + image) implemented, 98%+ test coverage
- [x] Persistent storage for posts — PostgreSQL-backed (`PostgresPostsRepository`), survives restarts
- [x] CORS configured for local frontend integration (`http://localhost:4200`)
- [x] `requirements.txt` set up
- [x] Linting (Ruff) set up
- [x] Type checking (mypy) set up
- [x] Formatting (Ruff formatter) — local hooks and CI check
- [x] Code coverage (pytest-cov) — local reports and CI coverage artifact, combined across unit + integration suites
- [x] Smoke tests (`tests/smoke`) — initial `/health` check in place, excluded from default runs, CI placeholder job pending a real deploy target
- [x] Dependency/security scanning (GitLab SAST) — enabled
- [x] Pre-commit checks — Ruff lint and format hooks (enable with `python -m pre_commit install`)
- [x] CI/CD pipeline (`lint`, `type-check`, `test` stages) — set up
- [ ] SonarQube / SonarCloud — optional, not set up
