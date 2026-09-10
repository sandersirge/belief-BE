# BELIEF — Backend (BE)

Backend service for the BELIEF project (a Reddit-like platform), built with Python.

## Tech Stack

- **Language/Framework:** Python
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

## Documentation

Documentation is split by purpose:

| File                   | Purpose                                                                                                                                                                          |
|------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [README.md](README.md) | Project overview, quick start, branching workflow, tooling summary, and current status.                                                                                          |
| [design.md](design.md) | Backend scope and architecture, frontend/backend separation, stack versions, API endpoints, important function signatures, and future extension points.                          |
| [dev.md](dev.md)       | Step-by-step clone and environment setup, running with hot reload, browser access, tests, coverage, linting, formatting, type checks, pre-commit hooks, CI, and troubleshooting. |

Start with `dev.md` when setting up a local environment, and `design.md` when learning how the backend is structured.

Optional local docs site for the Python code:

```powershell
python -m pip install pdoc
python -m pdoc main --http 127.0.0.1:8001
```

## AI Usage

AI tools were used to help scaffold the initial backend and generate starter documentation. Final code and documentation are reviewed and kept under human control before being merged.

## Branching & Merge Strategy

We use a **feature-branch workflow** to keep development organized and reduce the risk of unstable code reaching `main`.

- `main` always contains the latest stable, working version of the application.
- Each ticket/feature is developed on its own branch, created from `main`.
- Branch naming follows the ticket/feature it implements:
  - `feature/user-registration`
  - `feature/create-post`
  - `fix/comment-validation`
- A developer works on their ticket exclusively within its branch and commits there.
- Once a ticket is fully implemented and tested, the developer opens a **Pull Request (PR)** targeting `main`.
- Another team member reviews the PR. Requested changes are addressed before merging.
- Once the PR is approved and passes CI, it is merged into `main`.
- The feature branch is deleted after merging.
- Branches are regularly rebased/updated from `main` on longer-running tickets to minimize conflicts.

**Basic workflow:**
`main → create ticket branch → develop & test → Pull Request → code review → merge into main → delete branch`

## Code Quality & Tooling

> Tools currently in use for the backend, unless marked optional. Local commands are in [dev.md](dev.md).

| Area                           | Tool                      |
|--------------------------------|---------------------------|
| Unit testing                   | `pytest`                  |
| Linting                        | `Ruff`                    |
| Formatting                     | `Ruff formatter`          |
| Type checking                  | `mypy`                    |
| Code coverage                  | `pytest-cov`              |
| Dependency/security scanning   | GitLab (built-in)         |
| Pre-commit checks              | `pre-commit`              |
| CI/CD                          | GitLab CI/CD              |
| Code quality (optional)        | SonarQube / SonarCloud    |

## CI/CD

- Pipeline is defined in `.gitlab-ci.yml`.
- Runs automatically on every push to `main`.
- Current stage(s): `lint`, `type-check`, `test`
- CI enforces Ruff linting and formatting, runs mypy, and publishes pytest-cov coverage reports.

## Development Workflow

1. Pull the latest `main`.
2. Create a new branch for your ticket.
3. Develop and test locally.
4. Push your branch — this triggers the CI pipeline.
5. Open a Merge Request into `main`.
6. Address review feedback.
7. Merge once approved and CI passes; delete the branch.

## Current Status

- [x] Scaffold running locally (`/health` endpoint via FastAPI + uvicorn)
- [x] `requirements.txt` set up
- [x] Linting (Ruff) set up
- [x] Type checking (mypy) set up
- [x] Formatting (Ruff formatter) — local hooks and CI check
- [x] Code coverage (pytest-cov) — local reports and CI coverage artifact
- [x] Dependency/security scanning (GitLab SAST) — enabled
- [x] Pre-commit checks — Ruff lint and format hooks (enable with `python -m pre_commit install`)
- [x] CI/CD pipeline (`lint`, `type-check`, `test` stages) — set up
- [ ] SonarQube / SonarCloud — optional, not set up
