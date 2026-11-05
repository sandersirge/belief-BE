# BELIEF Backend Development Guide

## Table of contents

- [Prerequisites](#prerequisites)
- [Clone and set up](#clone-and-set-up)
- [Set up the local database (PostgreSQL)](#set-up-the-local-database-postgresql)
  - [1. Install PostgreSQL and start its service](#1-install-postgresql-and-start-its-service)
  - [2. Create the local role and database (one-time)](#2-create-the-local-role-and-database-one-time)
  - [3. Configure the connection string](#3-configure-the-connection-string)
  - [4. Verify the connection](#4-verify-the-connection)
  - [5. Confirm the app-side wiring](#5-confirm-the-app-side-wiring)
  - [6. (Optional) Connect with the JetBrains Database plugin](#6-optional-connect-with-the-jetbrains-database-plugin)
- [Run the application](#run-the-application)
  - [Running alongside the frontend](#running-alongside-the-frontend)
- [Tooling status](#tooling-status)
- [Run tests](#run-tests)
- [View metrics](#view-metrics)
- [Update dependencies](#update-dependencies)
- [Run smoke tests](#run-smoke-tests)
- [Run code coverage](#run-code-coverage)
- [Run linting](#run-linting)
- [Run formatting](#run-formatting)
- [Run type checks](#run-type-checks)
- [Run pre-commit checks](#run-pre-commit-checks)
- [GitLab CI/CD (build, test, deploy, and smoke stages)](#gitlab-cicd-build-test-deploy-and-smoke-stages)
  - [Secrets detection](#secrets-detection)
- [VM deployment](#vm-deployment)
  - [Frontend release contract](#frontend-release-contract)
  - [Required GitLab CI/CD variables](#required-gitlab-cicd-variables)
  - [Running the playbook manually](#running-the-playbook-manually)
  - [First-time HTTPS setup](#first-time-https-setup)
  - [Metrics push with Grafana Alloy](#metrics-push-with-grafana-alloy)
  - [Troubleshooting a VM deploy](#troubleshooting-a-vm-deploy)
- [Containers and Kubernetes](#containers-and-kubernetes)
- [Development workflow](#development-workflow)
- [Troubleshooting](#troubleshooting)
  - [Module not found or command fails](#module-not-found-or-command-fails)
  - [Uvicorn starts but the page does not load](#uvicorn-starts-but-the-page-does-not-load)
  - [PowerShell activation script blocked](#powershell-activation-script-blocked)
  - [`psql` not recognized after installing PostgreSQL (Windows)](#psql-not-recognized-after-installing-postgresql-windows)
  - [Connection refused on port 5432](#connection-refused-on-port-5432)
  - [Metrics port 9464 already in use](#metrics-port-9464-already-in-use)
  - [Frontend requests are blocked by the browser (CORS error)](#frontend-requests-are-blocked-by-the-browser-cors-error)
- [Optional code documentation server](#optional-code-documentation-server)

Code, project-structure, and testing standards are in
[conventions.md](conventions.md); this guide keeps setup, commands, CI, and
deployment instructions.

## Prerequisites

The bare minimum for a fresh machine; each item is installed once:

| Tool       | Version                                                                  | Windows                                                                                                                       | macOS / Linux                                                            |
|------------|--------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| Python     | 3.14 recommended (matches CI); 3.12 is the oldest supported (production) | `winget install Python.Python.3.14`, or the [python.org](https://www.python.org/downloads/) installer with **Add python.exe to PATH** ticked | `brew install python@3.14` / your distribution's Python 3.14 + `venv` packages |
| PostgreSQL | 18 (another supported major also works locally)                          | see [step 1 below](#1-install-postgresql-and-start-its-service)                                                               | same section                                                             |
| Git        | any recent                                                               | `winget install Git.Git`                                                                                                      | `brew install git` / `sudo apt install git`                              |

You also need a terminal such as PowerShell, cmd, or bash. Open a **new**
terminal after installing so the updated `PATH` is picked up, then confirm:

```powershell
python --version
git --version
```

On Windows, if `python` opens the Microsoft Store or prints nothing, use the
`py` launcher instead (`py -3.14 -m venv .venv` below), or turn off the
`python.exe` App execution alias in Windows Settings.

## Clone and set up

Create the project's own virtual environment (`.venv`) so dependencies never
go into the global Python installation:

```powershell
cd C:\path\to\workspace
git clone https://gitlab.cs.ut.ee/devops/teams/belief/BE.git
cd BE

python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pre_commit install
```

On macOS/Linux, activate with `source .venv/bin/activate` instead. Activation
only lasts for the current terminal: re-run it in every new terminal before
running the app, tests or Git commits (the prompt shows `(.venv)` while it is
active). In PyCharm, select the same interpreter under **Settings → Project →
Python Interpreter → Add Interpreter → Select existing →
`.venv\Scripts\python.exe`**.

Run these commands from the repository root. `../requirements-dev.txt` contains every runtime dependency from `../requirements.txt` plus coverage, hook and `uv` tooling; both are generated lock files (see [Update dependencies](#update-dependencies)). Hook installation is required once per clone; installing the package alone does not enable Git hooks.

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

The backend expects a local PostgreSQL server, installed natively (no
Docker/container setup) — this matches production, which also runs
PostgreSQL as a native systemd service on the target VM rather than in a
container (see [VM deployment](#vm-deployment)).

### 1. Install PostgreSQL and start its service

PostgreSQL runs as a background service that starts with the machine, so the
backend can connect without you starting the database by hand.

- **Windows:** `winget install PostgreSQL.PostgreSQL.18` (or the official installer
  from [postgresql.org/download](https://www.postgresql.org/download/)). The
  unversioned `PostgreSQL.PostgreSQL` winget id does not exist — you must pick a
  major version, e.g. `.18` or `.17`. Both installers register a Windows
  service named `postgresql-x64-<major>` (e.g. `postgresql-x64-18`) set to
  start automatically.
- **macOS:** `brew install postgresql@18 && brew services start postgresql@18`
- **Linux (Debian/Ubuntu):** `sudo apt install postgresql`, then
  `sudo systemctl enable --now postgresql`

Open a new terminal, then confirm `psql` is on your PATH and the service is
running:

```powershell
psql --version
Get-Service -Name "postgresql*"
```

The service should be `Running`. If it is `Stopped`, start it from an elevated
PowerShell with `Start-Service postgresql-x64-18` (or from **Services**,
`services.msc`). On macOS check `brew services list`; on Linux
`systemctl status postgresql`. If `psql` is not found, see
[`psql` not recognized](#psql-not-recognized-after-installing-postgresql-windows).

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

Then run the following once, to create the app's dedicated `belief` role
(password `belief`) and the `belief` database it owns:

```sql
CREATE ROLE belief WITH LOGIN PASSWORD 'belief';
CREATE DATABASE belief OWNER belief;
```

Leave `psql` with `\q`. Alternatively, run the same two statements without an
interactive session:

```powershell
psql -U postgres -h localhost -c "CREATE ROLE belief WITH LOGIN PASSWORD 'belief';"
psql -U postgres -h localhost -c "CREATE DATABASE belief OWNER belief;"
```

These credentials are for local development only; production uses its own
secret `DATABASE_URL` (see [Required GitLab CI/CD variables](#required-gitlab-cicd-variables)).
No separate test database is needed: the test suite never connects to
PostgreSQL (see [Run tests](#run-tests)).

### 3. Configure the connection string

Nothing to configure if you used the role, password and database above:
when `DATABASE_URL` isn't set, `application/config.py` falls back to

```text
DATABASE_URL=postgresql://belief:belief@localhost:5432/belief
```

`.env.example` lists the settings the app reads (`DATABASE_URL`,
`SESSION_COOKIE_SECURE`, `METRICS_HOST`, `METRICS_PORT`). The app reads them from process environment
variables only; it does not load a `.env` file itself. To override one, set it
in the terminal before starting the app (`$env:DATABASE_URL = "..."`), or copy
`.env.example` to `.env` and point your IDE run configuration at it (PyCharm:
**Run → Edit Configurations → Paths to ".env" files**).

### 4. Verify the connection

```powershell
psql "postgresql://belief:belief@localhost:5432/belief" -c "SELECT 1;"
```

You should see a single row back. This step only proves connectivity is wired
up (`adapter/db/beliefdb/connection.py` provides the `get_connection()` helper
the repositories use); the `users`, `user_sessions`, `posts` and `votes`
tables are created automatically the first time the app starts (see "Run the
application" below), not by this step.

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

For authentication, private-media and WebSocket behavior, use the
[shared API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md).
Local HTTP uses non-secure session cookies; Ansible enables secure cookies in
production, where authentication requires HTTPS (see [First-time HTTPS setup](#first-time-https-setup)).

### Running alongside the frontend

Use the shared [full-stack setup](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md)
for two-service startup, exact browser Origin, credentialed CORS and integration
verification. This guide owns the backend environment and database setup.

## Tooling status

The following tooling is currently present and usable in local development:

| Tool             | Status                                                                        | Local usage                                                                                             |
|------------------|-------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| Python           | Available                                                                     | Use `python` or `py -3` to run the app and tooling                                                      |
| pytest           | Installed in `../requirements.txt`                                            | `python -m pytest`                                                                                      |
| Ruff             | Installed in `../requirements.txt`                                            | `python -m ruff check .`                                                                                |
| Ruff formatter   | Included in Ruff; configured in `../pyproject.toml`                           | `python -m ruff format .`                                                                               |
| pytest-cov       | Pinned in `../requirements-dev.in`                                            | `python -m pytest --cov`                                                                                |
| pytest (smoke)   | Uses `httpx`, already in `../requirements.txt`; marker in `../pyproject.toml` | `python -m pytest tests/smoke -m smoke` (app must be running)                                           |
| pre-commit       | Pinned in `../requirements-dev.in`; hooks in `../.pre-commit-config.yaml`     | `python -m pre_commit run --all-files`                                                                  |
| mypy             | Installed in `../requirements.txt`                                            | `python -m mypy core adapter application main.py`                                                       |
| python-multipart | Installed in `../requirements.txt`                                            | No direct CLI usage — enables FastAPI's `Form`/`File` parsing for `POST /posts`'s optional image upload |
| OpenTelemetry    | API/SDK and Prometheus exporter in `../requirements.txt`                       | Running app serves `http://127.0.0.1:9464/metrics` — see [View metrics](#view-metrics)                 |
| GitLab CI/CD     | Configured in `../.gitlab-ci.yml`                                             | CI runs lint/format, type-check, and unit/integration test jobs with combined coverage enforcement      |

## Run tests

Run the full suite (unit + integration):

```powershell
python -m pytest
```

For auth/session or post-visibility architecture changes, first run the focused
core and transport suites (no database required):

```powershell
.\.venv\Scripts\python.exe -m pytest core\tests\belief\auth core\tests\belief\posts application\tests\belief\auth application\tests\belief\posts
```

No test needs PostgreSQL. Usecase and HTTP/WebSocket tests replace the
repositories with `create_autospec` mocks from the shared fixtures in
`testsupport/` (registered by the root `conftest.py`); the repository tests in
`application\tests\beliefdb` check the issued SQL against a mocked psycopg
connection. Auth unit tests inject a deterministic `AuthSecurity`
collaborator; HTTP tests use the production Argon2id helpers through
`AuthSecurityAdapter`. When you change a query, also check its behavior
manually against your local `belief` database, since mocks can't execute SQL.
Fixture details are in [conventions.md](conventions.md#testing-conventions).

After focused tests, run the full suite, Ruff checks/format check, mypy and
byte compilation using the configured interpreter. For the controller/usecase
boundaries, typed auth entities, per-usecase adapters, and realtime safety
rules, see
[conventions.md](conventions.md#transport-and-data-boundaries) and
[conventions.md](conventions.md#async-and-realtime-behavior).

Run only unit tests (usecases, repository SQL against a mocked connection, config and composition):

```powershell
python -m pytest core/tests application/tests/beliefdb application/tests/test_config.py application/tests/test_composition.py
```

Run only integration tests (FastAPI HTTP and WebSocket endpoints via `TestClient`, with mocked repositories):

```powershell
python -m pytest application/tests/belief
```

## View metrics

Starting the app (see [Run the application](#run-the-application)) also starts
the OpenTelemetry Prometheus exporter on a separate, loopback-only port:

```powershell
curl.exe -s http://127.0.0.1:9464/metrics
```

Each metric has `# HELP` and `# TYPE` lines. Use the app (load the feed, log in,
vote, open the page in a second browser), run the command again and check that
the values change, e.g. only our own metrics:

```powershell
curl.exe -s http://127.0.0.1:9464/metrics | Select-String "^belief_|^http_server_request_duration_seconds_count"
```

On the VM run `curl -s localhost:9464/metrics`; from your own computer the port
must not answer. The metric catalogue, label values and the reasoning behind
each type are in [design.md](design.md#metrics). Override the address with
`METRICS_HOST`/`METRICS_PORT` only for local experiments; keep the host on
loopback everywhere else.

`app_build_info{version="<short SHA>"}` names the running build, and
`app_deploy_timestamp_seconds` / `app_commit_timestamp_seconds` give the
deploy and commit times. Locally they report `unknown` and 0; on the VM the
deploy job writes `APP_VERSION`, `APP_DEPLOYED_AT` and `APP_COMMIT_TIMESTAMP`
into `/etc/belief/backend.env`:

```bash
curl -s localhost:9464/metrics | grep -E "^app_"
```

Tests never open the port: `testsupport/metrics.py` provides a
`recorded_metrics` fixture that records into an in-memory reader, e.g.
`recorded_metrics.value("belief.votes", direction="up")`.

## Update dependencies

Direct dependencies are pinned by hand in two small source files; the
`requirements*.txt` files that pip installs are **generated** lock files and
must not be edited directly:

| Source file             | Generated lock file      | Contents                                              |
|-------------------------|--------------------------|-------------------------------------------------------|
| `requirements.in`       | `requirements.txt`       | Runtime dependencies (installed on the VM and in CI)  |
| `requirements-dev.in`   | `requirements-dev.txt`   | Runtime + dev tools (`pytest-cov`, `pre-commit`, `uv`) |

The locks pin every indirect dependency too and are resolved for **Python
3.12** (the production runtime) with platform markers (`--universal`), so the
same files install on the VM, in CI (3.14) and on Windows/macOS.

To add or change a dependency, edit the `.in` file, then regenerate both locks
(the exact commands are also in each lock file's header):

```powershell
python -m uv pip compile --universal --python-version=3.12 --output-file=requirements.txt requirements.in
python -m uv pip compile --universal --python-version=3.12 --output-file=requirements-dev.txt requirements.in requirements-dev.in
python -m pip install -r requirements-dev.txt
```

Keep the `--option=value` form: the Renovate bot reads these headers and only
accepts options written with `=`. Commit the `.in` and `.txt` changes together.

Routine version bumps come from the self-hosted **Renovate** bot: a weekly
`Belief (BE): Update all non-major dependencies` MR (plus a monthly lock
refresh), with major updates waiting for approval on the Dependency Dashboard
issue. Its rules are in `../renovate.json`; the runner, token and review
checklist are documented in the shared
[dependency updates guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/dependency-updates.md).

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

Once installed, Git runs trailing-whitespace/end-of-file hygiene checks and a [gitleaks](https://github.com/gitleaks/gitleaks) secret scan on all staged files, plus Ruff linting and formatting on staged Python files, before each commit. The hygiene hooks come from the `pre-commit/pre-commit-hooks` repo (downloaded on first run); the gitleaks hook scans the staged changes with the `gitleaks` binary on your `PATH` (install it once with `winget install Gitleaks.Gitleaks`, or `brew install gitleaks` on macOS); Ruff hooks use the current Python environment and the Ruff version in `../requirements.txt`; keep the project virtual environment active when committing. Tests, coverage, and mypy run separately and in CI.

If the formatter changes files, review and stage those changes, then retry the commit. Lint errors must be resolved before committing. After changing dependencies (see [Update dependencies](#update-dependencies)), rerun `python -m pip install -r requirements-dev.txt`.

## GitLab CI/CD (build, test, deploy, and smoke stages)

Each box is a stage and runs after the one before it succeeds; jobs inside a stage run side by side.

```mermaid
flowchart TB
    subgraph s1["build"]
        direction TB
        build["build"]
        py312["python-3.12-compatibility"]
    end
    subgraph s2["static-analysis"]
        direction TB
        lint["lint"]
        typecheck["type-check"]
    end
    subgraph s3["test"]
        direction TB
        unit["unit-tests"] --> coverage["coverage-report"]
        integration["integration-tests"] --> coverage
        sast["sast"]
        secretdetection["secret_detection"]
        secretsscan["secrets-scan"]
    end
    subgraph s4["docker"]
        image["build-image<br/>manual on other branches"]
    end
    subgraph s5["log-check"]
        logscan["log-scan"]
    end
    subgraph s6["deploy"]
        deploy["deploy-kubernetes"]:::mainOnly
    end
    subgraph s7["smoke"]
        smoke["smoke-kubernetes"]:::mainOnly
    end
    subgraph s8[".post"]
        logscanfinal["log-scan-final<br/>runs even after a failure"]:::mainOnly
    end
    s1 --> s2 --> s3 --> s4 --> s5 --> s6 --> s7 --> s8
    classDef mainOnly stroke-width:3px,stroke-dasharray:6 3
```

Dashed boxes run only on protected `main`. `coverage-report` waits for both test suites, and
`secrets-scan` has `needs: []`, so it starts as soon as the pipeline does instead of waiting for the
earlier stages.

`../.gitlab-ci.yml` runs a `build` job in the `build` stage, a separate Python 3.12 compatibility check, Ruff linting with a non-mutating formatting check (`lint`) and mypy (`type-check`) in the `static-analysis` stage, and five jobs in the `test` stage: `unit-tests` and `integration-tests` each run their suite under `coverage run` (writing to `.coverage.unit` / `.coverage.integration` and uploading them as artifacts, with no gate applied per-job), `coverage-report` downloads both, runs `coverage combine` + `coverage report` (enforcing the 90% gate across the whole application, not just one suite) and `coverage xml` for the Cobertura artifact GitLab uses for coverage annotations, `sast` / `secret_detection` run GitLab's built-in SAST and secret-scanning analyzers (from the included `Security/SAST.gitlab-ci.yml` and `Security/Secret-Detection.gitlab-ci.yml` templates), and `secrets-scan` runs gitleaks as a blocking check (see [Secrets detection](#secrets-detection)). No job needs a database: the repositories and `connection.py` are covered by mocked-connection tests, so CI runs the same suite as local development and nothing is omitted from the coverage gate. These commands can all be run locally as documented above; the pipeline itself runs on a GitLab runner.

The `build` job installs dependencies and byte-compiles the application (`python -m compileall -q core adapter application main.py`) on every push, to catch syntax errors early. `python-3.12-compatibility` separately installs production dependencies under Python 3.12, byte-compiles the sources, and imports the application entry point to catch syntax and import incompatibilities with the VM's runtime; it does not change the deployment interpreter, and it goes when the VM deployment does.

Python jobs share the `.python` template, which installs dependencies and caches pip's downloads in `.cache/pip/` until the requirements files change. Jobs that run only on protected `main` use the `.on-main` template.

The README's coverage badge is generated by GitLab from the `coverage-report` job's parsed result on `main`: `https://gitlab.cs.ut.ee/devops/teams/belief/BE/badges/main/coverage.svg?job=coverage-report&min_good=50&min_acceptable=50&min_medium=50`. GitLab's coverage badge normally uses four color bands (good/acceptable/medium/low); passing `min_good=min_acceptable=min_medium=50` collapses that to effectively two colors split at the 50% mark (GitLab auto-corrects the lower two to 49% and 48% since each threshold must sit below the previous one) — green at 50%+, red below it. The same image URL can also be registered as a GitLab **project badge** (Settings → General → Badges → Add badge, using that URL as the "Badge image URL" and `https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/commits/main` as the "Link") to additionally show it on the project's Overview page, not just in the README.

The `docker` stage's `build-image` job (image `quay.io/buildah/stable`, with
`BUILDAH_ISOLATION=chroot` and `STORAGE_DRIVER=vfs`) builds the `Dockerfile` and pushes it to
this project's container registry, tagged with `CI_COMMIT_SHORT_SHA`. It runs automatically on a
protected `main` push and is a manual button on other branches; see
[Containers and Kubernetes](#containers-and-kubernetes).

The `deploy` stage's `deploy-kubernetes` job runs automatically on a protected
`main` push pipeline after all preceding stages (including lint, typing, tests,
coverage, and security jobs) succeed; see
[Containers and Kubernetes](#containers-and-kubernetes). `resource_group: kubernetes`
serializes deployments, and `smoke-kubernetes` then checks public `/api/health`.
No deployment runs on feature branches or merge-request pipelines.

The VM jobs are **phasing out**. They are disabled and kept in
`../ci/vm-deploy.gitlab-ci.yml`, which the pipeline does not include, so the VM
details in this guide apply only if they are used again. That file also describes
the release packaging the `build` job would need again.

### Secrets detection

Secrets never live in the repository or in job output:

- **Storage.** Production secrets are GitLab CI/CD variables (Settings →
  CI/CD → Variables): `SSH_PRIVATE_KEY_B64` and `PROD_DATABASE_URL` are
  protected, masked and hidden, so only protected `main` pipelines receive
  them and GitLab replaces their values with `[MASKED]` if they are ever
  printed. `SSH_KNOWN_HOSTS` is a file variable holding public host keys only.
  The full list is in [Required GitLab CI/CD variables](#required-gitlab-cicd-variables).
- **Use.** The `deploy` job decodes the SSH key into a `umask 077` temporary
  file, loads it into `ssh-agent` and deletes the file immediately; the
  database URL reaches Ansible through the controller environment, never a
  command-line argument, and the task that writes it uses `no_log: true`. No
  job runs `set -x`, `env` or `printenv`, or echoes a secret.
- **Before a commit.** The gitleaks pre-commit hook (see
  [Run pre-commit checks](#run-pre-commit-checks)) rejects a commit whose
  staged changes contain a key, token or password pattern.
- **In the pipeline.** `secrets-scan` (test stage, image
  `zricethezav/gitleaks:v8.30.1`, `needs: []` so it starts immediately) runs
  `gitleaks dir --redact --exit-code 1 .` over the checked-out tree and fails
  the pipeline on any finding, so `deploy` never runs; `--redact` prints the
  file and rule but not the secret.
  `secret_detection` additionally feeds GitLab's security report but never
  fails a pipeline on its own.
- **In the job logs.** `log-scan` (own `log-check` stage, after the tests and
  before `deploy`) runs `scripts/scan-job-logs.sh`: it downloads the log of
  every finished job in the pipeline through the GitLab API and runs gitleaks
  over them, so a secret printed in any log fails the pipeline and blocks the
  deploy. `log-scan-final` repeats this in `.post` on `main` to cover the
  `deploy` and `smoke-tests` logs. Logs are read as GitLab displays them, so a
  masked variable shows as `[MASKED]` and does not trigger it; only a value
  printed unmasked does. It needs `LOG_SCAN_TOKEN` (see the variables table).

A false positive (for example a deliberately fake password in a test) is
allowed with an inline `gitleaks:allow` comment on that line, which both the
pre-commit hook and `secrets-scan` respect. Use a `.gitleaksignore`
fingerprint only for content that cannot carry a comment. A real leak is never
ignored: rotate the secret first, then remove it.

## VM deployment

The backend owns native VM provisioning under `../ansible/`. Shared topology,
proxy/cookie integration, persistence and release responsibilities are canonical
in the [deployment guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md).
The BE-specific roles and operator procedures follow:

- `inventory.ini` — the one production host, SSH user `centos` (confirmed
  with passwordless sudo on the VM).
- `group_vars/all.yml` — every non-secret setting (paths, ports, the
  PostgreSQL data directory, CORS/public-base-URL defaults, etc.) in one
  place. No secrets are ever stored here.
- `site.yml` — the playbook: creates the dedicated `belief` system
  user/group, then runs seven roles in order — `python_runtime` (installs
  Python 3.12 + venv), `app` (deploys the CI build artifact, installs
  dependencies into the venv, writes `/etc/belief/backend.env`), `postgresql`
  (verifies the existing database/role and configures local access before
  the service starts), `systemd`
  (templates and enables the `belief-be.service` unit running
  `uvicorn main:app` on `127.0.0.1:8000`), `alloy` (installs Grafana Alloy
  from Grafana's dnf repository and templates `/etc/alloy/config.alloy`, see
  [Metrics push with Grafana Alloy](#metrics-push-with-grafana-alloy)), `nginx` (serves
  `/var/www/belief`, proxies `/api/` with the prefix stripped and
  `/uploads/` preserved, supports Angular client-side routing),
  and `certbot` (a complete no-op unless `enable_tls=true`; otherwise
  obtains/renews a Let's Encrypt certificate via the webroot method and
  re-renders the Nginx vhosts to add the HTTPS listener and HTTP→HTTPS
  redirect).
- Every role is idempotent: rerunning the playbook with nothing changed
  makes no changes. Nginx config is always validated with `nginx -t`
  before any reload.

The playbook enforces the shared
[network and upload limits](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#proxy-and-session-integration).
Keep HTTP and HTTPS templates consistent when changing them.

### Browser security headers and CSP

The Nginx vhost templates managed by this repository are
`ansible/roles/nginx/templates/belief-http.conf.j2` and
`ansible/roles/nginx/templates/belief-https.conf.j2`. They enforce
`Content-Security-Policy` and add `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
The HTTPS policy value is:

```text
default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' wss://{{ domain_name }}
```

The HTTP-serving template differs only in the WebSocket scheme, using
`ws://{{ domain_name }}` in place of `wss://{{ domain_name }}`. Same-origin
`/api` requests and `/uploads` images are covered by `'self'`; the explicit
WebSocket source allows the live feed. Angular inserts component styles into
runtime `<style>` elements, so `style-src` permits `'unsafe-inline'`; inline
CSS cannot execute code. `script-src` remains strict (`'self'` only), with no
`'unsafe-inline'` or `'unsafe-eval'`. The FE production build disables
critical-CSS inlining, preventing Beasties from adding inline `<script>` and
`<style>` elements to `index.html`.

Check after deployment in a clean browser: in DevTools Network, inspect the
document response and confirm `Content-Security-Policy` is present with no
alternate CSP header. Then test sign-in and
registration, password change, post creation with and without an image, voting,
the privacy toggle, live updates in a second tab, and reloading a deep link.
Confirm the application is styled and functional and the Console has no CSP
messages.

### Changing the CSP

Get infrastructure approval before changing the policy. To assess a proposed
policy safely, temporarily rename the `Content-Security-Policy` header to
`Content-Security-Policy-Report-Only`, deploy it, and complete the browser
walkthrough above with DevTools Console open. Resolve all CSP messages, then
restore `Content-Security-Policy` before merging and deploying the policy
change. Keep the FE `styles.inlineCritical` setting disabled; deploy that
frontend change before or together with any policy that disallows inline
scripts. The policy has no report collector, so violations are visible only in
the browser console.

### Frontend release contract

The shared [deployment ownership contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#deployment-ownership)
defines FE/BE interoperability; the provisioning behavior owned here is:
Ansible provisions `/var/www/belief-releases/` as `centos:centos`,
mode `0755`, and `/var/www/belief` as the active release symlink. A pre-existing
real document-root directory is moved intact to the reserved `preserved`
release; a conflicting preserved release fails provisioning rather than
overwriting data. Reruns leave an already-active symlink untouched.

The shared `/var/www` directory remains root-owned and is not made writable
by the deploy user. FE's deployment script now activates releases with:

```bash
sudo -n /usr/local/sbin/belief-activate-frontend "$release"
```

The root-owned helper accepts only complete releases named
`<pipeline-id>-<job-id>-<commit-sha>` directly beneath the releases directory,
restores their SELinux web-content labels, and atomically replaces only
`/var/www/belief`. Its sudoers entry is validated with `visudo`. FE must retain
its directory/file modes (`0755`/`0644`) for Nginx read access.

Set FE's `SSH_DEPLOY_USER=centos` and complete provisioning/HTTPS before FE
activation. FE trigger and variable rules belong to the
[FE release runbook](https://gitlab.cs.ut.ee/devops/teams/belief/FE/-/blob/main/docs/dev.md#static-vm-deployment),
not a duplicated enable-flag instruction here. BE SSH credentials are listed below.
The BE inventory enables SSH pipelining to avoid remote temporary-module ACL
chmod incompatibilities when Ansible becomes the unprivileged `belief` user.
This avoids making temporary files world-readable and preserves privilege
separation.

### Required GitLab CI/CD variables

Set these under **Settings → CI/CD → Variables** (mark the secrets
**masked/hidden** and **protected**; protection restricts them to protected
refs, not an environment scope named `main`). Use environment scope `All`,
Type `Variable` except for `SSH_KNOWN_HOSTS` (Type `File`), and leave variable
reference expansion unchecked. Protect `main` against direct pushes and
enable GitLab's **Prevent outdated deployment jobs** setting:

| Variable            | Required                    | Purpose                                                                                                                                                                                                                                                                  |
|---------------------|-----------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `SSH_PRIVATE_KEY_B64` | always                    | Base64-encoded private key for `centos`. CI decodes it into a restricted temporary file, loads it into ssh-agent, and removes the file even if decoding or loading fails. Mark this variable protected and masked/hidden. |
| `SSH_KNOWN_HOSTS`   | always                      | Protected GitLab **File** variable containing the VM's verified host keys. Verify fingerprints through a trusted VM console before saving scan results. CI copies the file and requires strict SSH host verification; it never trusts fresh scan results automatically. |
| `PROD_DATABASE_URL` | always                      | The real `postgresql://belief:<password>@localhost:5432/belief` DSN; URL-encode special password characters. Ansible reads it from the controller environment, not a command-line argument, and writes `/etc/belief/backend.env` (mode `0640`, root:belief) with `no_log: true`. Never commit or share it. |
| `ENABLE_TLS`        | only once ready for HTTPS   | Set to `true` to have the `deploy` job pass `enable_tls=true` to Ansible. Leave unset until plain HTTP has been confirmed working end-to-end (see below).                                                                                                                |
| `CERTBOT_EMAIL`     | only once `ENABLE_TLS=true` | Contact address Let's Encrypt uses for certificate-expiry notices.                                                                                                                                                                                                       |
| `LOG_SCAN_TOKEN`    | always                      | Project access token (Settings → Access tokens, role **Reporter**, scope **`read_api`**) used by `log-scan` to read job logs. Mark it **masked and hidden but not protected**, so feature-branch pipelines can scan their logs too. |

### Running the playbook manually

Ansible's controller must run on Linux/macOS/WSL (not native Windows —
`ansible-core` depends on POSIX-only APIs). From a Linux shell or WSL, with
your own SSH key authorized as `centos` on the VM:

```bash
pip install "ansible-core>=2.16,<2.18"
cd BE
read -r -s -p "Production database URL: " PROD_DATABASE_URL
printf '\n'
export PROD_DATABASE_URL
ansible-playbook -i ansible/inventory.ini ansible/site.yml \
  --extra-vars "artifact_path=/path/to/belief-be-<sha>.tar.gz" \
  --extra-vars "app_version=manual-$(date +%s)"   --extra-vars "app_deployed_at=$(date -u +%s)"
unset PROD_DATABASE_URL
```

CI also passes `app_commit_timestamp` (from `CI_COMMIT_TIMESTAMP`). Leaving it
out of a manual run exports 0, which the delivery-metrics panels treat as
unknown rather than as a commit.

Add `--syntax-check` (or `--check` for a dry run, though several tasks —
e.g. the `psql` existence checks — don't support check mode meaningfully)
before a real run if you want to validate changes first.

### First-time HTTPS setup

Login and session cookies are suitable for public use only after HTTPS is active;
the production cookie already has its `Secure` attribute; `ENABLE_TLS=true`
enables browsers to send it by making the site HTTPS.

1. Merge the MR with `ENABLE_TLS` unset or `false`; `deploy` runs
   automatically once the preceding stages succeed. The HTTP smoke job can pass
   without a certificate; separate manual HTTP provisioning is not required.
   Confirm `http://belief-reddit-vm.cloud.ut.ee/` serves the placeholder or app.
2. Set `ENABLE_TLS=true` and `CERTBOT_EMAIL`, then start a new protected `main`
   pipeline (**Build → Pipelines → Run pipeline**); its deploy runs
   automatically after the earlier stages succeed. The
   `certbot` role will confirm HTTP is already serving, request a
   certificate via the webroot method, then re-render the Nginx vhosts to
   add the HTTPS listener and the HTTP→HTTPS redirect.
3. Subsequent deploys with `enable_tls=true` are safe to repeat — certbot
   only renews when the existing certificate is close to expiry
   (`--keep-until-expiring`), and a `certbot-renew.timer` is enabled for
   automatic renewal between deploys. Initial certificate issuance includes a
   renewal dry run. A deployment hook validates and reloads Nginx after
   automatic renewal so the renewed certificate is served.
   Set `certbot_renewal_dry_run: true`
   (via `--extra-vars`) on an occasional deploy to verify renewal still
   works without touching Let's Encrypt's real rate limits.

### Metrics push with Grafana Alloy

The course Prometheus cannot reach the VM, so Grafana Alloy runs on the VM as
the `alloy` systemd service and pushes metrics out; no inbound port is opened
and 9464 stays loopback-only. The `alloy` role adds Grafana's dnf repository
(`/etc/yum.repos.d/grafana.repo`), installs the `alloy` package, renders
`roles/alloy/templates/config.alloy.j2` to `/etc/alloy/config.alloy`
(validated with `alloy fmt` before it is installed) and reloads the service
when the file changes. Settings live in `group_vars/all.yml`:

| Setting                  | Value                                                                       |
|--------------------------|-----------------------------------------------------------------------------|
| Scrape target            | `metrics_bind_host:metrics_bind_port` (`127.0.0.1:9464`), path `/metrics` |
| `alloy_scrape_interval`  | `60s`                                                                       |
| Labels                   | `job="backend"`, `instance` = the VM hostname (`constants.hostname`)        |
| `alloy_team`             | `belife` (the ETAIS project slug), added as the `team` external label       |
| `alloy_remote_write_url` | `https://metrics.kubernetes.devops.cs.ut.ee/belife/prometheus/api/v1/write` |

To check it: `systemctl status alloy` on the VM should be active, and
`sudo journalctl -u alloy --since today | grep -iE "error|fail"` should be
empty. In Grafana (`monitoring.kubernetes.devops.cs.ut.ee`, **Sign in with
OIDC-Keycloak** → University of Tartu) open **Drilldown → Metrics**, filter
`team = belife`, and look for `belief_votes_total` and
`app_build_info`. Samples arrive about one scrape interval after a change.
After editing the template by hand on a branch, run `alloy fmt` on the
rendered file before deploying; the role refuses to install an invalid one.

### Troubleshooting a VM deploy

- **Frontend activation:** FE production `/api` and `index.html` are resolved.
  Permission failures when switching releases mean the FE script still uses
  direct `/var/www` writes instead of the scoped activation helper above.
- **EPEL availability is unconfirmed for CentOS 10/el10.** The `certbot`
  role installs `epel-release` via `dnf`; if that package isn't available
  for el10 yet, the `certbot` role will fail at that step (everything else
  is unaffected, since `certbot` is the last role and gated behind
  `enable_tls`). If it fails, install EPEL (or `certbot` itself) manually
  once and re-run, or adjust the role to use pip-installed certbot instead.
- **SELinux is Enforcing on the VM.** Ansible persistently enables
  `httpd_can_network_connect`, restores frontend web-content labels, and
  assigns a persistent `httpd_sys_content_t` context to the complete
  `/var/www/letsencrypt` webroot. It creates the `.well-known/acme-challenge`
  directories before Certbot runs. If HTTP-01 still returns 403, inspect
  `sudo tail -n 50 /var/log/nginx/error.log`, run
  `sudo ls -ldZ /var/www/letsencrypt /var/www/letsencrypt/.well-known /var/www/letsencrypt/.well-known/acme-challenge`,
  and check `sudo ausearch -m AVC -ts recent`; the challenge files must be
  readable by Nginx and have the `httpd_sys_content_t` label.
  If Nginx returns `502 Bad Gateway`
  when proxying to the backend, check `sudo ausearch -m avc -ts recent`
  for denials and enable the `httpd_can_network_connect` boolean
  (`sudo setsebool -P httpd_can_network_connect 1`) if needed.
- **First-ever deploy:** PostgreSQL access is configured before the service
  starts. Both direct backend and public Nginx health checks must pass;
  public connectivity failures are not ignored.

## Containers and Kubernetes

The application runs on Kubernetes at <https://belief.kubernetes.devops.cs.ut.ee>, in the namespace
`ns-belief-staging`, and the pipeline deploys it. The frontend image and manifest live in the FE repo.
The VM deployment above is **phasing out**: its CI jobs are in `ci/vm-deploy.gitlab-ci.yml`, which the
pipeline does not include, and `ansible/` stays for reference until it is removed. Every workload runs one replica, and the application containers run as
non-root users.

**Architecture and traffic flow.** All Services are `ClusterIP`, so only the Ingress is reachable from
outside the cluster:

```text
Browser -- HTTPS --> Traefik (shared Ingress controller, ends TLS)
  --> Ingress belief-fe --> Service belief-fe:8080 --> frontend Nginx (static files)
        |  /api/, /api/ws/, /uploads/
        +--> Service belief-be:8000 --> backend --> Service belief-db:5432 --> PostgreSQL
```

The Ingress is in the FE repo. Its `cert-manager.io/cluster-issuer: letsencrypt-prod` annotation makes
cert-manager create and renew the Let's Encrypt certificate in the `belief-fe-tls` Secret.

**Configuration.** Nothing environment-specific is built into the images:

| Resource                       | Values                                                       | Source                      |
| ------------------------------ | ------------------------------------------------------------ | --------------------------- |
| ConfigMap `belief-be-config`   | `CORS_ORIGINS`, `SESSION_COOKIE_SECURE`, `PUBLIC_BASE_URL`   | `k8s/belief-be-deployment.yaml` |
| ConfigMap `belief-db-config`   | `POSTGRES_USER`, `POSTGRES_DB`                               | `k8s/belief-db-deployment.yaml` |
| Secret `belief-secrets`        | `POSTGRES_PASSWORD`, `DATABASE_URL`                          | GitLab CI/CD variables      |
| Secret `belief-gitlab-be`      | Registry deploy token                                        | Created by hand, see below  |
| Secret `belief-fe-tls`         | TLS certificate and key                                      | cert-manager                |

**Building and pushing images.** The `build-image` CI job builds the `Dockerfile` with Buildah and
pushes to this project's GitLab registry, `registry.gitlab.cs.ut.ee/devops/teams/belief/be`. Buildah
needs no Docker daemon or privileged container, which keeps the shared runners safe. The job runs
automatically on `main` and is a manual button on other branches. It logs in with the per-job
`CI_REGISTRY_USER` and `CI_REGISTRY_PASSWORD`, so no stored credential is needed.

**Tagging.** Each image is tagged with the commit's short SHA and never `latest`, so a manifest always
names one exact build, and a new tag is what makes Kubernetes replace a pod. The tag is also reported
as `app_build_info{version}`. The deploy job writes the tag into `k8s/belief-be-deployment.yaml`; the tag
committed there is only the starting point for applying by hand.

**Deploying from CI.** On `main`, after the image is built, `deploy-kubernetes` creates or updates
`belief-secrets` from CI/CD variables, applies `k8s/` and waits for the rollouts, and `smoke-kubernetes`
then checks `/api/health` on the public address. Because every deploy uses a new tag, it replaces the
backend pod, and uploads stored in its `emptyDir` are lost; the database pod is replaced only when its
manifest changes.

The pipelines of both repos use the `cicd-serviceaccount` identity, never a personal account. Its Role
is limited to this namespace and follows the course's example, plus Services and Ingresses, because
the applied manifests hold those too. To set it up, once and with a personal account:

```bash
kubectl apply -f k8s/rbac/belief-cicd-rbac.yaml
```

Then generate a kubeconfig outside the repo with the
[course's script](https://devops.cs.ut.ee/phase3/week10/#kubernetes-deployment-inside-the-cicd), using
`NAMESPACE=ns-belief-staging`, and add these CI/CD variables (Settings → CI/CD → Variables), all protected. Copy the two database
values from the running Secret, because a different password would no longer match the database:

| Variable                | Type and setting | Projects | Value                                              |
| ----------------------- | ---------------- | -------- | -------------------------------------------------- |
| `KUBECONFIG`            | File             | BE, FE   | Contents of the generated kubeconfig               |
| `K8S_POSTGRES_PASSWORD` | Variable, masked | BE       | `POSTGRES_PASSWORD` from the `belief-secrets` Secret |
| `K8S_DATABASE_URL`      | Variable, masked | BE       | `DATABASE_URL` from the `belief-secrets` Secret    |

Delete the local kubeconfig afterwards. Never commit any of these values.

**Pulling from the private registry.** Pods authenticate with a read-only deploy token: Settings →
Repository → Deploy tokens, with the `read_registry` scope. Store it in a Kubernetes secret, referenced
by `imagePullSecrets` in the manifest. Never commit the token.

```bash
kubectl create secret docker-registry belief-gitlab-be -n ns-belief-staging \
  --docker-server=registry.gitlab.cs.ut.ee \
  --docker-username='<deploy token username>' --docker-password='<deploy token>'
```

**Manifests.** `k8s/belief-db-deployment.yaml` holds the PostgreSQL ConfigMap, Deployment and Service, and
`k8s/belief-be-deployment.yaml` the backend's ConfigMap, Deployment and Service. To apply them by hand, the
`belief-secrets` Secret must already exist. A new password must need no URL encoding, such as the output
of `openssl rand -hex 24`.

```bash
kubectl apply -f k8s/ -n ns-belief-staging
kubectl get pods -n ns-belief-staging
```

The backend restarts a few times if it starts before PostgreSQL is ready, then settles. Things that
differ from the VM:

- **`SESSION_COOKIE_SECURE` is `true`**, so `/auth/*` answers 403 through a plain HTTP port-forward. Test
  sign-in on the public HTTPS address.
- **Storage is `emptyDir`:** database content is lost when the `belief-db` pod is replaced and uploads
  when the `belief-be` pod is, until persistent volumes are added. The database's volume is limited to
  400Mi, and the pod is evicted if it grows past that. The backend creates its tables at startup, so
  restart it after the database pod has been replaced:
  `kubectl rollout restart deployment/belief-be -n ns-belief-staging`.
- **PostgreSQL runs in the cluster** (`k8s/belief-db-deployment.yaml`), because the VM's database only listens on
  its own localhost. It is a standalone Deployment with one replica and takes its user and database name
  from the `belief-db-config` ConfigMap, and its password from the `belief-secrets` Secret.
- **Metrics** are served on the pod's loopback `:9464`, but nothing scrapes them yet: Alloy runs only
  on the VM.

## Development workflow

Follow the shared [BELIEF branching and merge policy](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md)
for workflow requirements. The current BE branch examples are in the
[README](../README.md#branching--merge-strategy); code and testing standards are
in [conventions.md](conventions.md). The generic branch/commit/review sequence
is maintained in the shared [day-to-day workflow](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md#day-to-day-workflow).
Before BE review, run the affected tests, Ruff lint/format check, mypy and
coverage; run pre-commit on the intended files. Documentation-only work needs
content, link and whitespace review rather than a Python test run.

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

### Image uploads fail with HTTP 413

Check `sudo tail -n 50 /var/log/nginx/error.log`. A `client intended to send too
large body` entry means Nginx rejected the request before it reached FastAPI.
The Ansible-managed `/api/` locations allow an 11 MiB multipart request, while
the API returns 413 for image files larger than 10 MiB. If changing these
limits, update both HTTP and HTTPS Nginx templates and the posts API validation,
then redeploy through the BE pipeline.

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

### Connection refused on port 5432

`connection refused` / `Is the server running on that host and accepting
TCP/IP connections?` from the app or `psql` means the PostgreSQL service is
not running. Check it with `Get-Service -Name "postgresql*"` and start it from
an elevated PowerShell with `Start-Service postgresql-x64-18` (adjust the
version). `password authentication failed for user "belief"` instead means
the role from [step 2](#2-create-the-local-role-and-database-one-time) is
missing or has a different password.

### Metrics port 9464 already in use

`OSError: [Errno 98]` / `[WinError 10048]` at startup means another process,
usually a second backend instance, already serves metrics on 9464. Stop it, or
give this instance another loopback port for the session:
`$env:METRICS_PORT = "9465"`.

### Frontend requests are blocked by the browser (CORS error)

If the browser console shows an error mentioning "CORS" or "Cross-Origin Request Blocked" when the frontend calls this backend, check:

1. Set `CORS_ORIGINS` to include the exact frontend browser origin; configuration
   comes from `get_cors_origins()` in `application/config.py`, not a hardcoded
   middleware list.
2. Restart the backend after changing environment configuration, then verify
   credentialed requests and hostname consistency using the shared
   [CORS guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md#ports-urls-and-cors).

## Optional code documentation server

If you want to view the Python API docs locally:

```powershell
python -m pip install pdoc
python -m pdoc core adapter application main --http 127.0.0.1:8001
```

Then open `http://127.0.0.1:8001` in the browser.
