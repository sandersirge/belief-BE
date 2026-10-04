# BELIEF Backend Development Guide

## Table of contents

- [Prerequisites](#prerequisites)
- [Clone and set up](#clone-and-set-up)
- [Set up the local database (PostgreSQL)](#set-up-the-local-database-postgresql)
  - [1. Install PostgreSQL](#1-install-postgresql)
  - [2. Create the local role and database (one-time)](#2-create-the-local-role-and-database-one-time)
  - [3. Configure the connection string](#3-configure-the-connection-string)
  - [4. Verify the connection](#4-verify-the-connection)
  - [5. Confirm the app-side wiring](#5-confirm-the-app-side-wiring)
  - [6. (Optional) Connect with the JetBrains Database plugin](#6-optional-connect-with-the-jetbrains-database-plugin)
- [Run the application](#run-the-application)
  - [Running alongside the frontend](#running-alongside-the-frontend)
- [Tooling status](#tooling-status)
- [Run tests](#run-tests)
- [Run smoke tests](#run-smoke-tests)
- [Run code coverage](#run-code-coverage)
- [Run linting](#run-linting)
- [Run formatting](#run-formatting)
- [Run type checks](#run-type-checks)
- [Run pre-commit checks](#run-pre-commit-checks)
- [GitLab CI/CD (Docker, deploy, and smoke stages)](#gitlab-cicd-docker-deploy-and-smoke-stages)
  - [Docker, deploy, and smoke stages (placeholders, main-only)](#docker-deploy-and-smoke-stages-placeholders-main-only)
- [Development workflow](#development-workflow)
- [Troubleshooting](#troubleshooting)
  - [Module not found or command fails](#module-not-found-or-command-fails)
  - [Uvicorn starts but the page does not load](#uvicorn-starts-but-the-page-does-not-load)
  - [PowerShell activation script blocked](#powershell-activation-script-blocked)
  - [`psql` not recognized after installing PostgreSQL (Windows)](#psql-not-recognized-after-installing-postgresql-windows)
  - [Frontend requests are blocked by the browser (CORS error)](#frontend-requests-are-blocked-by-the-browser-cors-error)
- [Optional code documentation server](#optional-code-documentation-server)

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

## Set up the local database (PostgreSQL)

The backend expects a local PostgreSQL server. This is a native install for
now — no Docker/container setup yet, that comes in a later phase alongside
containerizing the rest of the app.

### 1. Install PostgreSQL

- **Windows:** `winget install PostgreSQL.PostgreSQL.18` (or the official installer
  from [postgresql.org/download](https://www.postgresql.org/download/)). The
  unversioned `PostgreSQL.PostgreSQL` winget id does not exist — you must pick a
  major version, e.g. `.18` or `.17`.
- **macOS:** `brew install postgresql@18 && brew services start postgresql@18`
- **Linux (Debian/Ubuntu):** `sudo apt install postgresql`

Confirm the server is running and `psql` is on your PATH:

```powershell
psql --version
```

### 2. Create the local role and database (one-time)

Open a session against your local server as the superuser (the exact command
depends on your install — e.g. `psql -U postgres` on Windows, or plain `psql
postgres` on macOS/Linux if your OS user is already a superuser):

```powershell
psql -U postgres -h localhost
```

> **Windows / winget note:** a silent `winget install` sets the `postgres`
> superuser password to the default **`postgres`** (you are not prompted for
> one). If `psql -U postgres` asks for a password, try `postgres` first, then
> change it to something private afterwards with
> `ALTER ROLE postgres WITH PASSWORD '<new password>';` — this instance is
> reachable on `localhost:5432` for any local process.

Then run the following once, to create the app's dedicated role and database:

```sql
CREATE ROLE belief WITH LOGIN PASSWORD 'belief' CREATEDB;
CREATE DATABASE belief OWNER belief;
```

Also create a **separate** database for the real-database integration test
tier (see step 5): those tests `TRUNCATE` the `posts`/`votes` tables before
every test, so they must never point at your everyday dev database or you'll
lose your local data.

```sql
CREATE DATABASE belief_test OWNER belief;
```

### 3. Configure the connection string

Copy the example env file and adjust it if your local setup differs from the
defaults above:

```powershell
Copy-Item .env.example .env
```

`.env.example` documents the single setting the app reads:

```text
DATABASE_URL=postgresql://belief:belief@localhost:5432/belief
```

If `DATABASE_URL` isn't set at all, `application/config.py` falls back to this same
default, so a fresh clone using the exact commands above works without
creating `.env`.

### 4. Verify the connection

```powershell
psql "postgresql://belief:belief@localhost:5432/belief" -c "SELECT 1;"
```

You should see a single row back. This step only proves connectivity is wired
up (`adapter/db/beliefdb/connection.py` provides a `get_connection()` helper used
by the posts persistence code); the `posts` table itself is created
automatically the first time the app starts (see "Run the application"
below), not by this step.

### 5. Confirm the app-side wiring

Run the configuration unit tests (no live database needed for these):

```powershell
python -m pytest application/tests/test_config.py -v
```

Then exercise the real `get_connection()` adapter against your local
database:

```powershell
python -c "from adapter.db.beliefdb.connection import get_connection
with get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute('SELECT 1;')
        print(cur.fetchone())"
```

Expected output: `(1,)`.

Optionally, run the real-database integration tests for the posts
repository (these automatically skip themselves if no database is
reachable, so it's safe to run this even without a local Postgres set up).
**They must run against `belief_test`, not `belief`** — the fixture that
resets state between tests refuses to run (and skips instead) against any
database whose name doesn't end in `_test`, precisely to stop this suite
from silently wiping your dev data if `DATABASE_URL` happens to still point
at `belief`:

```powershell
$env:DATABASE_URL = "******localhost:5432/belief_test"
python -m pytest application/tests/beliefdb/posts/test_postgres_posts_repository.py -v
```

### 6. (Optional) Connect with the JetBrains Database plugin

If you use PyCharm or another JetBrains IDE with the Database plugin, add a
data source pointing at the same local instance:

1. Open the **Database** tool window (View → Tool Windows → Database).
2. Click **`+` → Data Source → PostgreSQL**.
3. Fill in: Host `localhost`, Port `5432`, Database `belief`, User `belief`,
   Password `belief`.
4. Click **Test Connection** — it should succeed against PostgreSQL running
   locally.
5. Click **OK** to save. You can now browse the `belief` database's schema
   and run ad-hoc queries from the IDE. The `public` schema gains a `posts`
   table the first time the app runs (see "Run the application" below), since
   that's when the schema bootstrap runs.

## Run the application

The app needs the local PostgreSQL database from the previous section to be
running — posts are persisted there, and the `posts` table is created
automatically on startup if it doesn't already exist.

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

The posts API (create, list, upvote, downvote) is also available — see [design.md](design.md#api-endpoints) for the full endpoint list, or browse `http://127.0.0.1:8000/docs` for interactive, always-accurate docs generated from the route definitions.

### Running alongside the frontend

To test against a locally running frontend (`belief-FE`, served at `http://localhost:4200` via `ng serve` / `npm start`), run both applications at the same time in separate terminals. The backend's CORS configuration already allows requests from that origin, so no extra setup is needed on the backend side. For the full cross-repo setup walkthrough, see [belief-docs/docs/full-stack-setup.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md).

## Tooling status

The following tooling is currently present and usable in local development:

| Tool             | Status                                                                        | Local usage                                                                                             |
|------------------|-------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| Python           | Available                                                                     | Use `python` or `py -3` to run the app and tooling                                                      |
| pytest           | Installed in `../requirements.txt`                                            | `python -m pytest`                                                                                      |
| Ruff             | Installed in `../requirements.txt`                                            | `python -m ruff check .`                                                                                |
| Ruff formatter   | Included in Ruff; configured in `../pyproject.toml`                           | `python -m ruff format .`                                                                               |
| pytest-cov       | Pinned in `../requirements-dev.txt`                                           | `python -m pytest --cov`                                                                                |
| pytest (smoke)   | Uses `httpx`, already in `../requirements.txt`; marker in `../pyproject.toml` | `python -m pytest tests/smoke -m smoke` (app must be running)                                           |
| pre-commit       | Pinned in `../requirements-dev.txt`; hooks in `../.pre-commit-config.yaml`    | `python -m pre_commit run --all-files`                                                                  |
| mypy             | Installed in `../requirements.txt`                                            | `python -m mypy core adapter application main.py`                                                       |
| python-multipart | Installed in `../requirements.txt`                                            | No direct CLI usage — enables FastAPI's `Form`/`File` parsing for `POST /posts`'s optional image upload |
| GitLab CI/CD     | Configured in `../.gitlab-ci.yml`                                             | CI runs lint/format, type-check, and unit/integration test jobs with combined coverage enforcement      |

## Run tests

Run the full suite (unit + integration):

```powershell
python -m pytest
```

Run only unit tests (fast, framework-free usecase logic and db-adapter/config/composition unit tests):

```powershell
python -m pytest core/tests application/tests/beliefdb/posts/test_in_memory_posts_repository.py application/tests/test_config.py application/tests/test_composition.py
```

Run only integration tests (FastAPI endpoints via `TestClient`, and the real-database posts repository tier — point `DATABASE_URL` at `belief_test` first, see step 5 above, or these will just skip themselves):

```powershell
python -m pytest application/tests/belief application/tests/beliefdb/posts/test_postgres_posts_repository.py
```

## Run smoke tests

Smoke tests hit a real, already-running instance over HTTP — they are not run by the commands above (excluded via the `smoke` pytest marker and `addopts = "-m 'not smoke'"` in `../pyproject.toml`). Start the app first (see "Run the application" above), then in a separate terminal:

```powershell
python -m pytest tests/smoke -m smoke
```

By default this targets `http://127.0.0.1:8000`. Point it at another running instance with the `BASE_URL` environment variable:

```powershell
$env:BASE_URL = "https://staging.example.com"
python -m pytest tests/smoke -m smoke
```

## Run code coverage

```powershell
python -m pytest --cov --cov-report=term-missing --cov-report=html --cov-report=xml
```

Open `htmlcov\index.html` in your browser for the HTML report. `../coverage.xml` is the Cobertura report used by GitLab. Reports and coverage data are ignored by Git.

Coverage measures application code (`core/`, `adapter/`, `application/`, and `main.py`) including branches, not tests or installed dependencies, as configured in `../pyproject.toml`. Extend `tool.coverage.run.source` when adding application modules. `tests/smoke` is excluded from coverage (`omit`), since it never runs in-process. The project enforces a **90% minimum coverage** threshold (`fail_under = 90`); `pytest --cov` fails if coverage drops below that.

In CI, unit and integration tests run in separate jobs (see below), so their coverage data is combined (`coverage combine`) before the 90% gate is checked — running `pytest --cov` locally on the whole suite in one process, as above, is equivalent and simpler for local use.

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
python -m mypy core adapter application main.py
```

## Run pre-commit checks

```powershell
python -m pre_commit install
python -m pre_commit run --all-files
```

Once installed, Git runs trailing-whitespace/end-of-file hygiene checks on all staged files, plus Ruff linting and formatting on staged Python files, before each commit. The hygiene hooks come from the `pre-commit/pre-commit-hooks` repo (downloaded on first run); Ruff hooks use the current Python environment and the Ruff version in `../requirements.txt`; keep the project virtual environment active when committing. Tests, coverage, and mypy run separately and in CI.

If the formatter changes files, review and stage those changes, then retry the commit. Lint errors must be resolved before committing. After changing dependencies, rerun `python -m pip install -r requirements-dev.txt`.

## GitLab CI/CD (Docker, deploy, and smoke stages)

`../.gitlab-ci.yml` runs a `build` job in the `build` stage, Ruff linting and a non-mutating formatting check in the `lint` stage, mypy in `type-check`, and five jobs in the `test` stage: `unit-tests` and `integration-tests` each run their suite under `coverage run` (writing to `.coverage.unit` / `.coverage.integration` and uploading them as artifacts, with no gate applied per-job), `coverage-report` downloads both, runs `coverage combine` + `coverage report` (enforcing the 90% gate across the whole application, not just one suite) and `coverage xml` for the Cobertura artifact GitLab uses for coverage annotations, and `sast` / `secret_detection` run GitLab's built-in SAST and secret-scanning analyzers (from the included `Security/SAST.gitlab-ci.yml` and `Security/Secret-Detection.gitlab-ci.yml` templates). `integration-tests` doesn't run a real database yet, so it explicitly excludes `test_postgres_posts_repository.py`, and `coverage-report` omits the Postgres-only source files (`postgres_posts_repository.py`, `connection.py`) from the CI gate to match — both are still exercised, and enforced at 90%+, when run locally against a real database per the steps above. This is a placeholder until CI runs against a dockerized database, at which point the exclusion/omit should be removed and a real `postgres` service added instead. These commands can all be run locally as documented above; the pipeline itself runs on a GitLab runner.

The `build` job installs dependencies and byte-compiles the application (`python -m compileall core adapter application main.py`) on every push, to catch syntax/import errors early. On `main` only (i.e. once a change is merged), it additionally packages `core/`, `adapter/`, `application/` (excluding `tests/` and `__pycache__`), `main.py`, and `requirements.txt` into a `dist/belief-be-<short-sha>.tar.gz` pipeline artifact, for a future `deploy` stage to pick up.

The README's coverage badge is generated by GitLab from the `coverage-report` job's parsed result on `main`: `https://gitlab.cs.ut.ee/devops/teams/belief/BE/badges/main/coverage.svg?job=coverage-report&min_good=50&min_acceptable=50&min_medium=50`. GitLab's coverage badge normally uses four color bands (good/acceptable/medium/low); passing `min_good=min_acceptable=min_medium=50` collapses that to effectively two colors split at the 50% mark (GitLab auto-corrects the lower two to 49% and 48% since each threshold must sit below the previous one) — green at 50%+, red below it. The same image URL can also be registered as a GitLab **project badge** (Settings → General → Badges → Add badge, using that URL as the "Badge image URL" and `https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/commits/main` as the "Link") to additionally show it on the project's Overview page, not just in the README.

### Docker, deploy, and smoke stages (placeholders, main-only)

The pipeline also defines `docker`, `deploy`, and `smoke` stages with jobs (`build-app-image`, `build-db-image`, `deploy`, `smoke-tests`). They're restricted via `rules` to the `main` branch, so they only run when a merge request is merged into `main`, not on every feature-branch push — but each one currently only executes an `echo "TODO: ..."` line, not a real build, deploy, or smoke run. They exist to reserve the pipeline shape for future container builds, a Kubernetes deployment, and post-deploy verification, not as a working implementation yet.

Before any of these can do real work, they still need real design work, including:
- an `app` Dockerfile, plus a decision on whether a custom database image is actually needed or whether an official Postgres/MySQL image is enough
- a working Docker build mechanism in CI (e.g. a `docker:27-dind` service, or switching to Kaniko/Buildah)
- a `kubectl`/`helm`-capable image and cluster credentials for the `deploy` job (ideally via GitLab's Kubernetes agent integration rather than a raw kubeconfig secret)
- a GitLab `environment:` block for deployment tracking, and revisiting the current `main`-only `rules:` restriction once real scripts replace the echo placeholders (e.g. `deploy` likely becoming `when: manual`) — the `deploy` job already declares a placeholder `environment:` block (`url: https://TBD.example.com`) so `smoke-tests` has something to read `$CI_ENVIRONMENT_URL` from once a real target exists
- replacing `smoke-tests`' echo with `BASE_URL="$CI_ENVIRONMENT_URL" python -m pytest tests/smoke -m smoke` once `deploy` actually deploys somewhere
- splitting the app deployment from database lifecycle management, since redeploying/rebuilding the database on every pipeline run risks disrupting or wiping data

Treat the current jobs as reserved, running placeholders, not a template to fill in as-is — the job bodies **and** their `rules` must both be revisited once there's a real Dockerfile and cluster to target.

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

### `psql` not recognized after installing PostgreSQL (Windows)

The `winget` PostgreSQL package does not always add `psql` to your PATH,
especially if another PostgreSQL version was previously installed on the same
machine. If `psql --version` fails after installing and restarting your
terminal, add the `bin` folder manually in an elevated PowerShell (adjust the
version number to match what you installed):

```powershell
$pgBin = "C:\Program Files\PostgreSQL\18\bin"
$machinePath = [Environment]::GetEnvironmentVariable("Path","Machine")
[Environment]::SetEnvironmentVariable("Path", "$machinePath;$pgBin", "Machine")
```

Then open a new (non-elevated) terminal and try `psql --version` again. If
you have multiple PostgreSQL versions installed, keep only one Windows
service running (`Get-Service -Name "*postgres*"`) to avoid a port conflict
on `5432`.

### Frontend requests are blocked by the browser (CORS error)

If the browser console shows an error mentioning "CORS" or "Cross-Origin Request Blocked" when the frontend calls this backend, check:

1. The frontend is actually running on `http://localhost:4200` — if it's running on a different port, that origin needs to be added to the `allow_origins` list in the `CORSMiddleware` configuration in `application/belief_application.py`.
2. The backend was restarted after any change to `application/belief_application.py`'s CORS configuration (uvicorn's `--reload` should pick this up automatically, but confirm in the terminal log).

## Optional code documentation server

If you want to view the Python API docs locally:

```powershell
python -m pip install pdoc
python -m pdoc core adapter application main --http 127.0.0.1:8001
```

Then open `http://127.0.0.1:8001` in the browser.
