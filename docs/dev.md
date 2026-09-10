# BELIEF Backend Development Guide

## Prerequisites

- Python 3.11 or newer
- Git
- A terminal such as PowerShell, cmd, or bash

## Clone and set up

```powershell
$ cd C:\path\to\workspace

$ git clone <repo-url>

$ cd BE

python -m venv .venv

$ .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pre_commit install
```

Run these PowerShell commands from the repository root with the virtual environment active. `../requirements-dev.txt` includes `../requirements.txt` plus coverage and hook tooling. Hook installation is required once per clone; installing the package alone does not enable Git hooks.

If your shell blocks activation, call the virtual environment's Python directly instead of installing into a different environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pre_commit install
```

Use `.\.venv\Scripts\python.exe` instead of `python` for the remaining commands too, and put `.\.venv\Scripts` on the terminal's PATH before committing, since the local hooks use `python`:

```powershell
$env:Path = "$(Get-Location)\.venv\Scripts;$env:Path"
```

## Run the application

Start the development server with hot reload:

```powershell
python -m uvicorn main:app --reload
```

Then open:

```text
http://127.0.0.1:8000
```

The health check endpoint is:

```text
http://127.0.0.1:8000/health
```

Expected response:

```json
{"status": "ok"}
```

## Tooling status

The following tooling is currently present and usable in local development:

| Tool           | Status                                                                     | Local usage                                              |
|----------------|----------------------------------------------------------------------------|----------------------------------------------------------|
| Python         | Available                                                                  | Use `python` or `py -3` to run the app and tooling       |
| pytest         | Installed in `../requirements.txt`                                         | `python -m pytest`                                       |
| Ruff           | Installed in `../requirements.txt`                                         | `python -m ruff check .`                                 |
| Ruff formatter | Included in Ruff; configured in `../pyproject.toml`                        | `python -m ruff format .`                                |
| pytest-cov     | Pinned in `../requirements-dev.txt`                                        | `python -m pytest --cov`                                 |
| pre-commit     | Pinned in `../requirements-dev.txt`; hooks in `../.pre-commit-config.yaml` | `python -m pre_commit run --all-files`                   |
| mypy           | Installed in `../requirements.txt`                                         | `python -m mypy app main.py`                             |
| GitLab CI/CD   | Configured in `../.gitlab-ci.yml`                                          | CI runs lint/format, type-check, and separate unit/integration test jobs (coverage enforced on integration) |

## Run tests

Run the full suite (unit + integration):

```powershell
python -m pytest
```

Run only unit tests (fast, framework-free domain logic):

```powershell
python -m pytest tests/unit
```

Run only integration tests (FastAPI endpoints via `TestClient`):

```powershell
python -m pytest tests/integration
```

## Run code coverage

```powershell
python -m pytest --cov --cov-report=term-missing --cov-report=html --cov-report=xml
```

Open `htmlcov\index.html` in your browser for the HTML report. `../coverage.xml` is the Cobertura report used by GitLab. Reports and coverage data are ignored by Git.

Coverage measures application code (`app/` and `main.py`) including branches, not tests or installed dependencies, as configured in `../pyproject.toml`. Extend `tool.coverage.run.source` when adding application modules. The project enforces a **90% minimum coverage** threshold (`fail_under = 90`); `pytest --cov` fails if coverage drops below that.

## Run linting

```powershell
python -m ruff check .
```

## Run formatting

The formatter is part of the existing Ruff package, not a separate installation. Apply formatting:

```powershell
python -m ruff format .
```

Check formatting without changing files (the command used in CI):

```powershell
python -m ruff format --check .
```

Formatting preferences are configured in `../pyproject.toml`.

## Run type checks

```powershell
python -m mypy app main.py
```

## Run pre-commit checks

```powershell
python -m pre_commit install
python -m pre_commit run --all-files
```

Once installed, Git runs Ruff linting and formatting on staged Python files before each commit. Hooks use the current Python environment and the Ruff version in `../requirements.txt`; keep the project virtual environment active when committing. Tests, coverage, and mypy run separately and in CI.

If the formatter changes files, review and stage those changes, then retry the commit. Lint errors must be resolved before committing. After changing dependencies, rerun `python -m pip install -r requirements-dev.txt`.

## GitLab CI/CD

`../.gitlab-ci.yml` runs Ruff linting and a non-mutating formatting check in the `lint` stage, mypy in `type-check`, and two separate jobs in the `test` stage: `unit-tests` (runs `tests/unit`, fast, no coverage gate) and `integration-tests` (runs `tests/integration` with coverage measured and enforced). The 90% coverage gate lives on `integration-tests` because, in this small codebase, only the integration suite currently exercises the HTTP layer end to end; as more domain-only unit tests are added, coverage may need to be measured jointly instead. GitLab displays total coverage and consumes the Cobertura artifact from `integration-tests` for coverage annotations. These commands can all be run locally as documented above; the pipeline itself runs on a GitLab runner.

### Docker and deploy stages (placeholders, run automatically for now)

The pipeline also defines `docker` and `deploy` stages with jobs (`build-app-image`, `build-db-image`, `deploy`). They currently have no `rules` restriction, so they run automatically on every pipeline — but each one only executes an `echo "TODO: ..."` line, not a real build or deploy. They exist to reserve the pipeline shape for future container builds and a Kubernetes deployment, not as a working implementation yet.

Before any of these can do real work, they still need real design work, including:
- an `app` Dockerfile, plus a decision on whether a custom database image is actually needed or whether an official Postgres/MySQL image is enough
- a working Docker build mechanism in CI (e.g. a `docker:27-dind` service, or switching to Kaniko/Buildah)
- a `kubectl`/`helm`-capable image and cluster credentials for the `deploy` job (ideally via GitLab's Kubernetes agent integration rather than a raw kubeconfig secret)
- a GitLab `environment:` block for deployment tracking, and `rules:` restricting these jobs appropriately (e.g. to `main`, with `deploy` likely becoming manual) once real scripts replace the echo placeholders
- splitting the app deployment from database lifecycle management, since redeploying/rebuilding the database on every pipeline run risks disrupting or wiping data

Treat the current jobs as reserved, running placeholders, not a template to fill in as-is — the job bodies **and** their (currently absent) `rules` must both be revisited once there's a real Dockerfile and cluster to target.

## Development workflow

This repo follows a **trunk-based workflow** (see [../README.md](../README.md#branching--merge-strategy) for the policy, including branch naming, commit message, and merge request title conventions). Steps to follow day-to-day:

1. Pull the latest changes from `main`.
2. Create a single short-lived feature branch from `main`, named `feature-Belief-BE-...` or `fix-Belief-BE-...`.
3. Make code changes locally, committing with messages starting `Belief: ...`.
4. Run formatting, pre-commit checks, pytest with coverage, and mypy before committing.
5. Push the branch and open a merge request titled `Belief (BE): ...` the same day, aiming to merge within one day of creating the branch.

## Troubleshooting

### Module not found or command fails

Make sure you are running the same Python environment used to install the dependencies.

```powershell
python --version
python -m pip list
```

### Uvicorn starts but the page does not load

Check that the app is listening on the expected port:

```powershell
python -m uvicorn main:app --reload
```

Then verify the health endpoint directly:

```powershell
curl http://127.0.0.1:8000/health
```

### PowerShell activation script blocked

Use this instead:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Optional code documentation server

If you want to view the Python API docs locally:

```powershell
python -m pip install pdoc
python -m pdoc app main --http 127.0.0.1:8001
```

Then open `http://127.0.0.1:8001` in the browser.
