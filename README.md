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
# Install dependencies
python -m pip install -r requirements.txt

# Run the app locally
python -m uvicorn main:app --reload
```

The app will be running at `http://127.0.0.1:8000`. Check it's working by visiting:

```
http://127.0.0.1:8000/health
```

should see `{"status":"ok"}`.

I did use AI to help me set up all the rquirements and inital program.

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

> Tools we are planning to use in the BE of the project

| Area                         | Tool                   |
|-------------------------------|-------------------------|
| Unit testing                 | `pytest`                |
| Linting                       | `Ruff`                  |
| Formatting                   | `Ruff formatter`        |
| Type checking                 | `mypy` or `Pyright`     |
| Code coverage                 | `pytest-cov`            |
| Dependency/security scanning | GitLab (built-in)       |
| Pre-commit checks             | `pre-commit`            |
| CI/CD                         | GitLab CI/CD            |
| Code quality (optional)       | SonarQube / SonarCloud  |

## CI/CD

- Pipeline is defined in `.gitlab-ci.yml`.
- Runs automatically on every push to `main`.
- Current stage(s): `lint`, `type-check`, `test`

## Development Workflow

1. Pull the latest `main`.
2. Create a new branch for your ticket.
3. Develop and test locally.
4. Push your branch — this triggers the CI pipeline.
5. Open a Merge Request into `main`.
6. Address review feedback.
7. Merge once approved and CI passes; delete the branch.

## Documentation

- `README.md` — this file (setup & workflow overview)
- *Technical design document — TBD*
- *Development document (local run/test instructions) — TBD*

## Current Status

- [x] Scaffold running locally (`/health` endpoint via FastAPI + uvicorn)
- [x] `requirements.txt` set up
- [x] Linting (Ruff) set up
- [x] Type checking (mypy) set up
- [ ] Formatting check (Ruff formatter) — not yet enforced
- [ ] Code coverage (pytest-cov) — not yet added
- [x] Dependency/security scanning (GitLab SAST) — enabled
- [ ] Pre-commit checks — not yet set up
- [x] CI/CD pipeline (`lint`, `type-check`, `test` stages) — set up
- [ ] SonarQube / SonarCloud — optional, not set up
