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
- [View traces](#view-traces)
- [Update dependencies](#update-dependencies)
- [Run smoke tests](#run-smoke-tests)
- [Run code coverage](#run-code-coverage)
- [Run linting](#run-linting)
- [Run formatting](#run-formatting)
- [Run type checks](#run-type-checks)
- [Run pre-commit checks](#run-pre-commit-checks)
- [GitLab CI/CD (build, test, deploy, and smoke stages)](#gitlab-cicd-build-test-staging-and-production-stages)
  - [Secrets detection](#secrets-detection)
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

| Tool       | Version                                         | Windows                                                                                                                                      | macOS / Linux                                                                  |
| ---------- | ----------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ |
| Python     | 3.14 (matches CI and the container image)       | `winget install Python.Python.3.14`, or the [python.org](https://www.python.org/downloads/) installer with **Add python.exe to PATH** ticked | `brew install python@3.14` / your distribution's Python 3.14 + `venv` packages |
| PostgreSQL | 18 (another supported major also works locally) | see [step 1 below](#1-install-postgresql-and-start-its-service)                                                                              | same section                                                                   |
| Git        | any recent                                      | `winget install Git.Git`                                                                                                                     | `brew install git` / `sudo apt install git`                                    |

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
Docker/container setup).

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
secret `DATABASE_URL` (see [Containers and Kubernetes](#containers-and-kubernetes)).
No separate test database is needed: the test suite never connects to
PostgreSQL (see [Run tests](#run-tests)).

### 3. Configure the connection string

Nothing to configure if you used the role, password and database above:
when `DATABASE_URL` isn't set, `application/config.py` falls back to

```text
DATABASE_URL=postgresql://belief:belief@localhost:5432/belief
```

`.env.example` lists the settings the app reads (`DATABASE_URL`,
`SESSION_COOKIE_SECURE`, `METRICS_HOST`, `METRICS_PORT`, `DB_POOL_MAX_SIZE`). The app reads them from process environment
variables only; it does not load a `.env` file itself. To override one, set it
in the terminal before starting the app (`$env:DATABASE_URL = "..."`), or copy
`.env.example` to `.env` and point your IDE run configuration at it (PyCharm:
**Run → Edit Configurations → Paths to ".env" files**).

### 4. Verify the connection

```powershell
psql "postgresql://belief:belief@localhost:5432/belief" -c "SELECT 1;"
```

You should see a single row back. This step only proves connectivity is wired
up (`adapter/db/beliefdb/connection.py` provides the connection pool and the
`get_connection()` helper the repositories borrow from); the `users`, `user_sessions`, `posts` and `votes`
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
{ "status": "ok" }
```

The posts API (create, list, upvote, downvote) is also available — see [design.md](design.md#api-endpoints) for the full endpoint list, or browse `http://127.0.0.1:8000/docs` for interactive, always-accurate docs generated from the route definitions.

For authentication, private-media and WebSocket behavior, use the
[shared API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md).
Local HTTP uses non-secure session cookies; the `belief-be-config` ConfigMap enables
secure cookies in production, where authentication requires HTTPS.

### Running alongside the frontend

Use the shared [full-stack setup](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/full-stack-setup.md)
for two-service startup, exact browser Origin, credentialed CORS and integration
verification. This guide owns the backend environment and database setup.

## Tooling status

The following tooling is currently present and usable in local development:

| Tool             | Status                                                                        | Local usage                                                                                             |
| ---------------- | ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| Python           | Available                                                                     | Use `python` or `py -3` to run the app and tooling                                                      |
| pytest           | Installed in `../requirements.txt`                                            | `python -m pytest`                                                                                      |
| Ruff             | Installed in `../requirements.txt`                                            | `python -m ruff check .`                                                                                |
| Ruff formatter   | Included in Ruff; configured in `../pyproject.toml`                           | `python -m ruff format .`                                                                               |
| pytest-cov       | Pinned in `../requirements-dev.in`                                            | `python -m pytest --cov`                                                                                |
| pytest (smoke)   | Uses `httpx`, already in `../requirements.txt`; marker in `../pyproject.toml` | `python -m pytest tests/smoke -m smoke` (app must be running)                                           |
| pre-commit       | Pinned in `../requirements-dev.in`; hooks in `../.pre-commit-config.yaml`     | `python -m pre_commit run --all-files`                                                                  |
| mypy             | Installed in `../requirements.txt`                                            | `python -m mypy core adapter application main.py`                                                       |
| python-multipart | Installed in `../requirements.txt`                                            | No direct CLI usage — enables FastAPI's `Form`/`File` parsing for `POST /posts`'s optional image upload |
| OpenTelemetry    | API/SDK and Prometheus exporter in `../requirements.txt`                      | Running app serves `http://127.0.0.1:9464/metrics` — see [View metrics](#view-metrics)                  |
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
the OpenTelemetry Prometheus exporter on a separate port, bound to loopback by
default:

```powershell
curl.exe -s http://127.0.0.1:9464/metrics
```

Each metric has `# HELP` and `# TYPE` lines. Use the app (load the feed, log in,
vote, open the page in a second browser), run the command again and check that
the values change, e.g. only our own metrics (request latency, traffic and errors, the
post count and the business counters):

```powershell
curl.exe -s http://127.0.0.1:9464/metrics | Select-String "^belief_|^http_request"
```

`belief_posts` appears after the first background refresh, a few seconds after
startup, and is then updated every 60 s, not on every request.

The metric catalogue, label values and the reasoning behind
each type are in [design.md](design.md#metrics). For local development keep the
default loopback host, so the port is never reachable from other machines. On
Kubernetes the `belief-be-config` ConfigMap sets `METRICS_HOST: 0.0.0.0`, because
the VictoriaMetrics agent scrapes the pod's IP; see
[Containers and Kubernetes](#containers-and-kubernetes).

`app_build_info{version="<short SHA>"}` names the running build, and
`app_deploy_timestamp_seconds` / `app_commit_timestamp_seconds` give the
deploy and commit times. Locally they report `unknown` and 0.

Tests never open the port: `testsupport/metrics.py` provides a
`recorded_metrics` fixture that records into an in-memory reader, e.g.
`recorded_metrics.value("belief.votes", direction="up")`.

## View traces

Staging and production send one trace per HTTP request to the team's VictoriaTraces tenant (week 14).
In Grafana (team organisation), open **Drilldown → Traces** or **Explore** with the **VictoriaTraces
(Tempo)** datasource and filter on the service name: `backend-staging` or `backend-prod`. Traces are kept
for **3 days**, so save screenshots and trace IDs that an analysis needs right away.

**Approach: the SDK set up in code** (week 14 page, approach A), in `application/telemetry.py`, next to the
metrics pipeline that already used the OpenTelemetry SDK. Reasons: the backend already serves its own
`/metrics` on port 9464, the port auto-instrumentation would take by default; FastAPI has OpenTelemetry
support built in, so the request spans need no extra package; and every choice (what is traced, what is
dropped) is visible in the code instead of in an agent.

What a trace contains:

| Span                                                     | From                                                                                    | Notes                                                                                                                                                                      |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /posts`, `POST /posts/{post_id}/upvote`, … (SERVER) | FastAPI's built-in telemetry (`telemetry={"tracing": True}` in `belief_application.py`) | One per request; the probes `/healthz`, `/readyz` and `/health` and the `/ws/posts` WebSocket (its span would last as long as the connection) are excluded (`is_untraced`) |
| `SELECT`, `INSERT`, `UPDATE` … (CLIENT)                  | `opentelemetry-instrumentation-psycopg`                                                 | Every query as a child of its request, with the SQL text (placeholders, never the values)                                                                                  |
| `cast-vote` (INTERNAL)                                   | `adapter/observability/belief_tracing.py`, used by the upvote and downvote endpoints    | Custom span around the vote: `post.id`, `vote.direction`, `vote.result` (`recorded`, `removed` or `not_found`); an exception is recorded on it and marks it as an error    |

`cast-vote` is there because voting is the backend's busiest write: one request locks the post row, reads
the voter's previous vote and then inserts, deletes or switches it. The span groups those queries and says
what the vote did, which the request span alone does not.

**Only requests start traces.** A query outside a request (the readiness probe's `SELECT 1` every 5 s,
the post-count refresh every minute, the `LISTEN` listener) would otherwise become a trace of its own and
hide the real requests. `RequestRootSampler` keeps a trace only when its first span is a request (SERVER)
span, and `ParentBased` makes every span inside a request follow it.

**Exporter configuration.** Nothing about the destination is in the code: the Helm chart's
`belief-be-config` ConfigMap sets the standard variables, and the SDK reads them.

| Variable                                      | Value                                                                       | Why                                                                                                                 |
| --------------------------------------------- | --------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `OTEL_TRACES_EXPORTER`                        | `otlp`                                                                      | Without it (local runs, tests) `start_tracing` is never called and nothing is exported                              |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`          | `https://metrics.kubernetes.devops.cs.ut.ee/belife/opentelemetry/v1/traces` | `belife` is the team slug, as in the `agent.victoriametrics.io/team` annotation; the endpoint has no authentication |
| `OTEL_EXPORTER_OTLP_TRACES_PROTOCOL`          | `http/protobuf`                                                             | The only protocol accepted (no gRPC)                                                                                |
| `OTEL_SERVICE_NAME`                           | `backend-staging` / `backend-prod`                                          | Both environments share one tenant; `tracing.serviceName` in `values-staging.yaml` / `values-prod.yaml`             |
| `OTEL_METRICS_EXPORTER`, `OTEL_LOGS_EXPORTER` | `none`                                                                      | Metrics are scraped from `/metrics`; logs are not accepted                                                          |

Spans leave the pod in batches (`BatchSpanProcessor`); the provider is shut down at the end of the FastAPI
lifespan, so the last spans are sent before the pod stops. Set `tracing.enabled: false` in a values file to
turn tracing off.

**Checking it.** Open one trace of `GET /posts`: its `SELECT` spans must be children of the request span,
each with its own duration. Vote on a post and find its `cast-vote` span with the three attributes.

Tests never export: `testsupport/traces.py` provides a `recorded_spans` fixture that records the custom
spans in memory, e.g. `recorded_spans.named("cast-vote")`.

## Update dependencies

Direct dependencies are pinned by hand in two small source files; the
`requirements*.txt` files that pip installs are **generated** lock files and
must not be edited directly:

| Source file           | Generated lock file    | Contents                                               |
| --------------------- | ---------------------- | ------------------------------------------------------ |
| `requirements.in`     | `requirements.txt`     | Runtime dependencies (installed in CI and the image)   |
| `requirements-dev.in` | `requirements-dev.txt` | Runtime + dev tools (`pytest-cov`, `pre-commit`, `uv`) |

The locks pin every indirect dependency too and are resolved from Python 3.12
upwards with platform markers (`--universal`), so the same files install in CI,
in the image and on Windows/macOS.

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

## GitLab CI/CD (build, test, staging and production stages)

Each box is a stage and runs after the one before it succeeds; jobs inside a stage run side by side.

```mermaid
flowchart TB
    subgraph s1["build"]
        build["build"]
    end
    subgraph s2["static-analysis"]
        direction TB
        lint["lint"]
        typecheck["type-check"]
        validatehelm["validate-helm<br/>lint, kubeconform, pluto"]
        docslint["docs-lint<br/>Prettier, markdownlint"]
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
    subgraph s6["staging"]
        direction TB
        deploy["deploy-staging<br/>Helm"]:::mainOnly --> smoke["smoke-staging"]:::mainOnly
    end
    subgraph s7["production"]
        direction TB
        production["deploy-production<br/>manual, same image"]:::mainOnly --> smokeprod["smoke-production"]:::mainOnly
    end
    subgraph s8["release"]
        direction TB
        restore["restore-staging<br/>after smoke-staging fails"]:::mainOnly
        rollback["rollback-staging<br/>rollback-production<br/>manual"]:::mainOnly
    end
    subgraph s9["post-log-check"]
        logscanfinal["log-scan-final<br/>runs even after a failure"]:::mainOnly
    end
    s1 --> s2 --> s3 --> s4 --> s5 --> s6 --> s7 --> s8 --> s9
    classDef mainOnly stroke-width:3px,stroke-dasharray:6 3
```

Dashed boxes run only on protected `main` (a push or a manual "Run pipeline"), and only when the push
changed something that ends up in the image or the cluster (`.on-main-release`); the rollback buttons are
in every `main` pipeline that is not docs-only. `validate-helm` runs on every push, branches included.
`coverage-report` waits for both test suites, `secrets-scan` and `docs-lint` have `needs: []`, so they
start as soon as the pipeline does instead of waiting for the earlier stages, and each smoke test waits
for its own environment's deploy (`needs:`). The FE pipeline has the same stages and job names.

**Docs-only pipelines.** A push that changes nothing but documentation (Markdown files anywhere, and
`docs/`) runs only `docs-lint`: Prettier and markdownlint over every `*.md`, with the same settings as
belief-docs (`.prettierrc.json`, `.markdownlint-cli2.jsonc`). The `workflow:` rules in `.gitlab-ci.yml`
decide it: they list every path that is not documentation, and when none changed they set `DOCS_ONLY`,
which every other job's first rule (`.skip-docs-only`) turns into "never", plus `SAST_DISABLED` and
`SECRET_DETECTION_DISABLED` for GitLab's own templates. On `main` a push is compared with the previous
push; on other branches with `main`, so a branch counts as docs-only only if nothing else differs from
`main`. A manual "Run pipeline" always runs in full. Add a new top-level file type or folder to that list,
or a push that changes only it is treated as documentation. Locally:

```bash
npx --yes prettier@3.10.1 --check "**/*.md"   # --write to fix
npx --yes markdownlint-cli2@0.24.2
```

`../.gitlab-ci.yml` runs a `build` job in the `build` stage, Ruff linting with a non-mutating formatting check (`lint`) and mypy (`type-check`) in the `static-analysis` stage, and five jobs in the `test` stage: `unit-tests` and `integration-tests` each run their suite under `coverage run` (writing to `.coverage.unit` / `.coverage.integration` and uploading them as artifacts, with no gate applied per-job), `coverage-report` downloads both, runs `coverage combine` + `coverage report` (enforcing the 90% gate across the whole application, not just one suite) and `coverage xml` for the Cobertura artifact GitLab uses for coverage annotations, `sast` / `secret_detection` run GitLab's built-in SAST and secret-scanning analyzers (from the included `Security/SAST.gitlab-ci.yml` and `Security/Secret-Detection.gitlab-ci.yml` templates), and `secrets-scan` runs gitleaks as a blocking check (see [Secrets detection](#secrets-detection)). No job needs a database: the repositories and `connection.py` are covered by mocked-connection tests, so CI runs the same suite as local development and nothing is omitted from the coverage gate. These commands can all be run locally as documented above; the pipeline itself runs on a GitLab runner.

The `build` job installs dependencies and byte-compiles the application (`python -m compileall -q core adapter application main.py`) on every push, to catch syntax errors early.

Python jobs share the `.python` template, which installs dependencies. Jobs that run only on protected `main` use the `.on-main` template.

The README's coverage badge comes from the `coverage-report` job's result on `main`. Its `min_good`, `min_acceptable` and `min_medium` parameters are all 50, so it is green at 50% or more and red below.

The `docker` stage's `build-image` job (image `quay.io/buildah/stable`, with
`BUILDAH_ISOLATION=chroot` and `STORAGE_DRIVER=vfs`) builds the `Dockerfile` and pushes it to
this project's container registry, tagged with `CI_COMMIT_SHORT_SHA`. It runs automatically on a
protected `main` push and is a manual button on other branches; see
[Containers and Kubernetes](#containers-and-kubernetes).

The `static-analysis` stage's `validate-helm` job renders the Helm chart for staging and production
and fails on any problem: `helm lint --strict`, `kubeconform` (the rendered objects against the
Kubernetes JSON schemas) and `pluto` (deprecated or removed apiVersions for the cluster's Kubernetes
version). The rendered manifests are kept as job artifacts for a week. The deploy jobs come in later
stages, so a chart that fails validation is never deployed.

The `staging` stage's `deploy-staging` job runs automatically on a protected
`main` pipeline after all preceding stages (including lint, typing, tests,
coverage, security jobs, `validate-helm` and `log-scan`) succeed, and deploys the
chart to staging with Helm; see [Containers and Kubernetes](#containers-and-kubernetes).
`resource_group: kubernetes` serializes deployments, and `smoke-staging` then
checks public `/api/health`. After that, the `production` stage's `deploy-production` is a manual
button that deploys the same image to production, and `smoke-production`
then checks production's public `/api/health`. No deployment runs on feature
branches or merge-request pipelines.

### Secrets detection

Secrets never live in the repository or in job output:

- **Storage.** Deployment secrets are GitLab CI/CD variables (Settings → CI/CD
  → Variables), listed under [Containers and Kubernetes](#containers-and-kubernetes).
  Protected variables reach only protected `main` pipelines, and GitLab replaces
  masked values with `[MASKED]` if they are ever printed.
- **Use.** `deploy-staging` and `deploy-production` pass the database values straight into a
  Kubernetes Secret through a pipe. No job runs `set -x`, `env` or `printenv`, or
  echoes a secret.
- **Before a commit.** The gitleaks pre-commit hook (see
  [Run pre-commit checks](#run-pre-commit-checks)) rejects a commit whose
  staged changes contain a key, token or password pattern.
- **In the pipeline.** `secrets-scan` (test stage, image
  `zricethezav/gitleaks:v8.30.1`, `needs: []` so it starts immediately) runs
  `gitleaks dir --redact --exit-code 1 .` over the checked-out tree and fails
  the pipeline on any finding, so the deploy never runs; `--redact` prints the
  file and rule but not the secret.
  `secret_detection` additionally feeds GitLab's security report but never
  fails a pipeline on its own.
- **In the job logs.** `log-scan` (own `log-check` stage, after the tests and
  before `staging`) runs `scripts/scan-job-logs.sh`: it downloads the log of
  every finished job in the pipeline through the GitLab API and runs gitleaks
  over them, so a secret printed in any log fails the pipeline and blocks the
  deploy. `log-scan-final` repeats this in the last stage, `post-log-check`, on `main` to cover the
  deploy and smoke logs. Logs are read as GitLab displays them, so a
  masked variable shows as `[MASKED]` and does not trigger it; only a value
  printed unmasked does. It needs `LOG_SCAN_TOKEN`, a project access token (role **Reporter**, scope
  `read_api`) marked masked but not protected, so feature-branch pipelines can
  scan their logs too.

A false positive (for example a deliberately fake password in a test) is
allowed with an inline `gitleaks:allow` comment on that line, which both the
pre-commit hook and `secrets-scan` respect. Use a `.gitleaksignore`
fingerprint only for content that cannot carry a comment. A real leak is never
ignored: rotate the secret first, then remove it.

## Containers and Kubernetes

The application runs on Kubernetes at <https://belief.kubernetes.devops.cs.ut.ee>, in the namespace
`ns-belief-staging`, and the pipeline deploys it. The frontend image and manifest live in the FE repo.
The former VM deployment is [archived in belief-docs](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/archive/vm-deployment/README.md). Every workload runs one replica, and the application containers run as
non-root users.

**Architecture and traffic flow.** All Services are `ClusterIP`, so only the Ingress is reachable from
outside the cluster:

```text
Browser -- HTTPS --> Traefik (shared Ingress controller, ends TLS)
  --> Ingress belief-fe --> Service belief-fe:8080 --> frontend Nginx (static files)
        |  /api/, /api/ws/, /uploads/
        +--> Service belief-be:8000 --> backend --> Service cluster-postgresql-rw:5432
                                           |                  |
                                           |                  v
                                           |      CloudNativePG cluster-postgresql:
                                           |      primary <-- streaming replication --> replica
                                           |      (each on its own node and longhorn-single volume)
                                 Longhorn ReadWriteMany volume belief-be-uploads-shared
```

The Ingress is in the FE repo. Its `cert-manager.io/cluster-issuer: letsencrypt-prod` annotation makes
cert-manager create and renew the Let's Encrypt certificate in the `belief-fe-tls` Secret.

**Configuration.** Nothing environment-specific is built into the images:

| Resource                     | Values                                                                                                | Source                                    |
| ---------------------------- | ----------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| ConfigMap `belief-be-config` | `CORS_ORIGINS`, `SESSION_COOKIE_SECURE`, `PUBLIC_BASE_URL`                                            | Helm chart: `helm/belief-be/values*.yaml` |
| Secret `belief-db-app`       | `username`, `password` of the CloudNativePG database owner; the backend builds `DATABASE_URL` from it | GitLab CI/CD variables                    |
| Secret `belief-secrets`      | `POSTGRES_PASSWORD`, which the staging import used to reach the old database                          | GitLab CI/CD variables                    |
| Secret `belief-gitlab-be`    | Registry deploy token                                                                                 | Created by hand, see below                |
| Secret `belief-fe-tls`       | TLS certificate and key                                                                               | cert-manager                              |

**Building and pushing images.** The `build-image` CI job builds the `Dockerfile` with Buildah and
pushes to this project's GitLab registry, `registry.gitlab.cs.ut.ee/devops/teams/belief/be`. Buildah
needs no Docker daemon or privileged container, which keeps the shared runners safe. The job runs
automatically on `main` and is a manual button on other branches. It logs in with the per-job
`CI_REGISTRY_USER` and `CI_REGISTRY_PASSWORD`, so no stored credential is needed.

**Tagging.** Each image is tagged with the commit's short SHA and never `latest`, so a manifest always
names one exact build, and a new tag is what makes Kubernetes replace a pod. The tag is also reported
as `app_build_info{version}`. The deploy jobs pass it to Helm (`--set image.tag=$CI_COMMIT_SHORT_SHA`),
so the chart's `values*.yaml` hold no tag.

**Deploying from CI.** The backend and its database are one Helm chart, `helm/belief-be/`:
`values.yaml` holds what both environments share, and `values-staging.yaml` / `values-prod.yaml` only
what differs (the public origin, replicas). `scripts/helm-deploy.sh <staging|prod>` does one deploy:

1. It creates or updates `belief-secrets` from the environment's CI/CD variables with `kubectl`, so the
   password never enters Helm's release history, and passes Helm only a hash of the values
   (`secretChecksum`): a changed password changes the pod template, so the backend restarts.
2. It runs `helm upgrade --install belief-be` with this pipeline's image tag, `--wait --timeout 5m`
   (a normal rollout takes 1–2 minutes; creating a new database cluster needs more, see the script) and
   `--rollback-on-failure`: if the new pods do not become ready in time (crash, failing readiness probe,
   missing image), Helm returns to the previous revision and the job fails.
3. The first deploy into a namespace adopts the objects kubectl created before (`--take-ownership`) and
   runs without `--rollback-on-failure`, because rolling back a failed first install would uninstall the
   release and delete the adopted objects. Later deploys use `--rollback-on-failure` instead. Every
   deploy uses `--force-conflicts`, so Helm takes over fields that kubectl set by hand.
   On a namespace's very first install (production, 3 Dec 2026) the backend pods start before
   CloudNativePG has created the database: each exits with `Connection refused` in `ensure_schema()`
   and Kubernetes restarts it (4 times each, about 90 s) until the primary is up. `--wait` covers that,
   and later deploys find the database running. The restarts stay in the restart counter, so the
   production dashboard shows them.

On `main`, `deploy-staging` deploys to `ns-belief-staging` and `smoke-staging` then checks
`/api/health` on the public address. `deploy-production` is a manual button that is offered
only after both passed; it deploys the same image tag to `ns-belief-prod`, without rebuilding it.
`smoke-production` waits for that button (`needs:`) and then checks production's public
`/api/health`, retrying for about a minute. It goes through the FE's Ingress, so on the very first
production deploy, before the FE is deployed there, it fails; retry it after the FE deploy.
Every deploy uses a new tag, so it replaces the backend pod; uploaded images stay on their volume. The
pipeline never applies `k8s/storage/` or `k8s/rbac/`.

**Evidence of successful and failed pipeline runs (week 13).** Staging was checked from outside with a
request to `/api/posts` every 5 seconds during the failed deploy.

| Run                                                                                                     | What it shows                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [Pipeline #96337](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96337) (`main`, 3 Dec)     | A successful deploy: `deploy-staging` installed Helm revision 19 (image `ca92f710`), `smoke-staging` passed                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| [Pipeline #96348](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96348) (!79, demo)         | Validation fails and nothing deploys: a deliberate typo (`minReadySecond`) passes `helm lint`, but [`validate-helm`](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/jobs/330496) fails on kubeconform's `additional properties 'minReadySecond' not allowed`. The later stages are skipped, and the MR cannot be merged (a green pipeline is required), so it never reaches `main` and `deploy-staging`                                                                                                                                                                             |
| [Pipeline #96354](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96354) (`main`, !80, demo) | A failed deploy that rolls back automatically: the readiness probe points at a path that returns 404. [`deploy-staging`](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/jobs/330552) waited 5 minutes (`Updated: 1/2`, `context deadline exceeded`), Helm rolled back (`has been rolled back due to rollback-on-failure`) and the job failed; smoke and production jobs were skipped. `helm history`: revision 20 `failed`, 21 `Rollback to 19`; the Deployment runs `ca92f710` with `/readyz` again, 2/2 ready. The two old pods served throughout: 63 of 63 requests answered 200 |
| [!81](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/merge_requests/81)'s `main` pipeline             | The next successful deploy, with the probe restored                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |

When the chart changes the database's ConfigMap or pod template, the database pod restarts in the same
deploy as the backend (both are `Recreate`), so the backend may restart once or twice until PostgreSQL
is ready; its startup probe allows 2 minutes. The very first Helm deploy does this, because it adds the
`checksum/config` annotation to both pods.

The pipelines of both repos use a `cicd-serviceaccount` identity, never a personal account. Staging
and production each have their own ServiceAccount, Role and token (`k8s/rbac/belief-cicd-rbac.yaml` in
`ns-belief-staging`, `k8s/rbac/belief-cicd-rbac-prod.yaml` in `ns-belief-prod`), so a staging token
cannot reach production. Both Roles hold the same rules, sized for Helm (week 13):

| Resources                                            | Verbs                                                         | Why                                                                                                                                               |
| ---------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `secrets`                                            | `get`, `list`, `create`, `update`, `patch`, `delete`          | Helm stores each release's history in `sh.helm.release.v1.*` Secrets, lists them, updates and prunes them; the deploy job writes `belief-secrets` |
| `configmaps`, `services`, `deployments`, `ingresses` | `get`, `list`, `watch`, `create`, `update`, `patch`, `delete` | Objects the charts own; Helm deletes what a chart drops and, with `--rollback-on-failure`, what a failed release created                          |
| `replicasets`, `pods`                                | `get`, `list`, `watch`                                        | `--wait` follows the rollout; rollback reads the ReplicaSet history. The pipeline never creates pods                                              |
| `clusters.postgresql.cnpg.io`                        | as for Deployments                                            | The CloudNativePG database (week 13 plan, H8)                                                                                                     |
| `poddisruptionbudgets`                               | as for Deployments                                            | The backend's PodDisruptionBudget, rendered only with more than one replica                                                                       |
| `scaledobjects.keda.sh`                              | as for Deployments                                            | KEDA autoscaling of the backend (week 14); KEDA creates the HPA itself                                                                            |

Compared with the week 11 trim, `list` on Secrets and the `delete` verbs are back, because Helm's
release storage and rollback need them; see the CI access analysis in belief-docs. There is still no
access to RBAC objects, other namespaces, `exec` or `pods/log`.

The Roles are not applied by the CI pipeline, which deploys only the Helm chart. Apply them once with a
personal account:

```bash
kubectl apply -f k8s/rbac/belief-cicd-rbac.yaml
kubectl apply -f k8s/rbac/belief-cicd-rbac-prod.yaml
```

Then generate a kubeconfig per namespace outside the repo with the
[course's script](https://devops.cs.ut.ee/phase3/week10/#kubernetes-deployment-inside-the-cicd)
(`NAMESPACE=ns-belief-staging`, then `NAMESPACE=ns-belief-prod`), and add these CI/CD variables
(Settings → CI/CD → Variables), all **protected**, each with the **environment scope** shown, so a job
only receives the values of the environment it deploys to. GitLab gives a job the variable whose scope
matches its environment most specifically, so the `production` values win over `*` in production jobs.
The staging values stay on `*`, so jobs without an environment, such as `restore-staging`, still
get them; only `deploy-production` and `rollback-production` declare
`environment: production`. For staging, keep the database password the cluster was created with,
because a different one would no longer match the database; production gets a new one of its own. The
backend builds `DATABASE_URL` from it, so there is no separate URL variable.

| Variable                | Type and setting | Scope        | Projects | Value                                                         |
| ----------------------- | ---------------- | ------------ | -------- | ------------------------------------------------------------- |
| `KUBECONFIG`            | File             | `*`          | BE, FE   | The staging kubeconfig                                        |
| `KUBECONFIG`            | File             | `production` | BE, FE   | The production kubeconfig                                     |
| `K8S_POSTGRES_PASSWORD` | Variable, masked | `*`          | BE       | The staging database owner's password                         |
| `K8S_POSTGRES_PASSWORD` | Variable, masked | `production` | BE       | A new password for production, such as `openssl rand -hex 24` |

Each namespace also needs its registry pull Secrets (`belief-gitlab-be`, `belief-gitlab-fe`), created by
hand from a separate read-only deploy token per environment, as described under _Pulling from the
private registry_ below, and its volumes from `k8s/storage/` (see _Persistent storage_). Delete the local
kubeconfigs afterwards. Never commit any of these values.

**Health checks and probes.** The backend serves `/healthz` (always 200, no I/O) and `/readyz` (200 when
PostgreSQL answers `SELECT 1`, otherwise 503); see [design.md](design.md#get-health-healthz-readyz).
The Deployments use them like this:

| Workload                 | Startup                                                                                       | Liveness                         | Readiness                                   |
| ------------------------ | --------------------------------------------------------------------------------------------- | -------------------------------- | ------------------------------------------- |
| `belief-be`              | `/healthz`, every 5 s, up to 2 min                                                            | `/healthz`, every 10 s, 3 misses | `/readyz`, every 5 s, 2 misses, 3 s timeout |
| `cluster-postgresql-<n>` | Set by CloudNativePG: its instance manager answers the startup, liveness and readiness probes |                                  |                                             |
| `belief-fe`              | none (Nginx starts at once)                                                                   | `/healthz` from Nginx            | `/healthz` from Nginx                       |

Liveness never checks the database, so a database outage takes the backend out of the Service instead of
restarting it. In week 11 this was tested by scaling the old single `belief-db` Deployment to 0. With
CloudNativePG, the same outage is a hibernation, which stops every instance and keeps the volumes:

```bash
kubectl port-forward -n ns-belief-staging svc/belief-be 8000:http
curl -i http://localhost:8000/readyz
kubectl annotate clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging cnpg.io/hibernation=on
kubectl get pods -n ns-belief-staging -w
kubectl annotate clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging cnpg.io/hibernation=off --overwrite
```

While the database is down, `/readyz` answers 503 and the backend shows `0/1` Ready, while `/healthz`
stays 200 and the restart count stays the same. It becomes Ready again on its own. Losing only the
primary is a different case, a failover, described under _Database cluster_ below.

**Persistent storage.** Nothing that must survive a pod being replaced lives in a container or an
`emptyDir`. All volumes are Longhorn PersistentVolumeClaims:

| Data                             | Volume                                     | Size     | Copies                                                                                 |
| -------------------------------- | ------------------------------------------ | -------- | -------------------------------------------------------------------------------------- |
| Users, sessions, posts and votes | `cluster-postgresql-<n>`, one per instance | 1Gi each | `longhorn-single`: 1 per volume; PostgreSQL streams to the other instance              |
| Uploaded images                  | `belief-be-uploads-shared` (ReadWriteMany) | 2Gi      | `longhorn`: 3 replicas on different nodes, served over NFS by Longhorn's share-manager |

- **ReadWriteMany for images (week 13 plan, H6):** every backend pod mounts the same uploads volume,
  on any node, so a rolling update (H5) and a second replica no longer wait for the volume. Longhorn
  serves it over NFS from a share-manager pod in `longhorn-system`; if that pod restarts, image reads
  and uploads pause until it is back, while the rest of the API keeps working. Staging and production
  both run two replicas with `RollingUpdate`.
- **ReadWriteOnce for the database:** the database instances never share a volume: CloudNativePG
  creates one per instance and replaces instances one at a time.
- **Images:** the backend stores each image through `adapter/storage/image_store.py` under the key the
  database keeps as `image_path`, such as `posts/<uuid>.png`, and serves it only after the usual
  visibility check.
- **Why not an object store:** S3-style storage would be the usual choice for several replicas, but the
  MinIO operator in the cluster can't run, because MinIO no longer publishes free public images. A
  ReadWriteMany volume needs no code change: `image_store.py` keeps writing files.
- **Applied by hand:** the uploads claim in `k8s/storage/` is applied once with a personal account, like
  `k8s/rbac/`, so the pipeline can never delete stored data. CloudNativePG creates the database volumes,
  and the `Cluster` that owns them is never deleted by Helm (see _Database cluster_ below). Deleting a
  pod or Deployment keeps the data; deleting a claim or the namespace deletes it. There are no backups yet.

The files name no namespace, so the same ones serve staging and production:

```bash
kubectl apply -f k8s/storage/ -n ns-belief-staging
kubectl apply -f k8s/storage/ -n ns-belief-prod
kubectl get pvc -n ns-belief-staging
```

**Moving staging's images to the shared volume (done once, H6).** Staging first stored images on the
ReadWriteOnce claim `belief-be-uploads`. `k8s/oneoff/copy-uploads-to-shared.yaml` copies them to
`belief-be-uploads-shared` while the backend keeps running (the Job runs on the backend's node and mounts
the old volume read-only); the commands are in the file. The Job fails unless `diff -r` finds the copy
identical. Nobody uploads between the copy and the deploy that switches the chart to the new claim. After
that deploy, open an old post's image to check it, then delete by hand, the Job first: its finished pod
still mounts the old claim, and Kubernetes keeps a claim in `Terminating` while any pod uses it.
`kubectl delete job copy-uploads-to-shared -n ns-belief-staging`, then
`kubectl delete pvc belief-be-uploads -n ns-belief-staging` (done on 2 December). Production never had
the old claim.

To check that uploads survive, create a post with an image, then delete the backend pod and wait until
it is Ready again. The post and its image must still be there, and the claim keeps its age. Losing a
database pod is the failover test below.

```bash
kubectl delete pod -n ns-belief-staging -l app=belief-be
kubectl get pods -n ns-belief-staging -w
kubectl get pvc -n ns-belief-staging
```

**H5 rolling-update check.** Staging chart values select two backend and two frontend replicas with
`RollingUpdate` and `maxUnavailable: 0`. The following tests were run on 2026-12-02 in
`ns-belief-staging`, with no pod restarts at the start:

| Test                                     | Started (UTC) | Finished (UTC) | Requests | Failed requests | Restarts after |
| ---------------------------------------- | ------------- | -------------- | -------: | --------------: | -------------- |
| Backend `/api/health` (image `e1cfa544`) | 21:53:18      | 21:53:42       |       49 |               0 | BE: 0          |
| Backend `/api/posts` (image `e1cfa544`)  | 21:53:52      | 21:54:23       |       62 |               0 | BE: 0          |
| Frontend `/` (image `d6f0284c`)          | 21:55:37      | 21:55:52       |       43 |               0 | FE: 0          |

**Earlier BE run (2 December 2026, UTC).** Image `bc7ad2d0` (including !68), two replicas, and
`RollingUpdate` with `maxSurge: 1` and `maxUnavailable: 0`. Each run used
`kubectl rollout restart deployment/belief-be`:

| Endpoint      | Started    | Finished   | Requests | Failed requests |
| ------------- | ---------- | ---------- | -------: | --------------: |
| `/api/health` | `21:14:26` | `21:14:55` |       57 |               0 |
| `/api/posts`  | `21:15:11` | `21:15:51` |       80 |               0 |

The earlier run ended with 0 pod restarts and no lock-error log lines. The script requires at least two
Ready backend replicas, polls every 250 ms, and fails if any health response is not HTTP 200.

Both backend runs used `scripts/test-rolling-update.sh` with the public staging URL. The frontend run
used the same 250 ms polling loop while running `kubectl rollout restart deployment/belief-fe -n
ns-belief-staging`. The FE run overlapped with the BE deploy of Helm revision 16 (image `6367bb5a`),
which started at 21:55:34 UTC, three seconds before FE polling began; the BE pods were being replaced
during that interval. The FE `/` result remains valid because Nginx serves that static path without
depending on the backend. After the BE and FE runs, their pods were `1/1 Running` with 0 restarts. No
`lock timeout` or `canceling statement` lines appeared in the backend logs.

A feed tab was kept open during separate backend and frontend `rollout restart` operations. After the BE
restart, a test post created in a second tab appeared in the open feed without a reload. The two tabs
shared the same browser context; delivery across independent browser sessions was not tested. The test
post was made private after verification. No post was created after the FE-only restart, so live event
delivery after that restart is not claimed.

**Schema startup locks.** Both `AuthRepository.ensure_schema()` and `PostsRepository.ensure_schema()` use
the shared advisory lock and `SET LOCAL lock_timeout = '5s'` for DDL. They check existing indexes in
`pg_indexes`; `PostsRepository` also checks columns in `information_schema`. This avoids normal-startup
DDL locks and bounds waits for missing legacy objects. The 62-request `/api/posts` rollout had 0 failures
and no lock-error logs. The timeout/failure path itself remains untested because all columns and indexes
already existed, so no migration needed to wait for a schema lock.

**Database cluster (week 13, H8).** PostgreSQL runs as a CloudNativePG `Cluster`, `cluster-postgresql`,
created by the chart: a primary and a streaming replica on different nodes (`podAntiAffinityType:
required`), each on a 1Gi `longhorn-single` volume, because PostgreSQL already keeps a second copy. The
name matches the course's `cluster-postgresql-cnpg-policy` NetworkPolicy. The owner password comes from
`K8S_POSTGRES_PASSWORD` through the `belief-db-app` Secret, which the deploy job writes, and the backend
builds `DATABASE_URL` from it. The backend connects to `cluster-postgresql-rw`, a Service that
CloudNativePG keeps pointed at the current primary, so after a failover new connections reach the
promoted replica without any change to the backend.

The change came in two steps. The first created the cluster next to the old single `belief-db`
Deployment and, in staging, copied its database once (`initdb.import`, type `microservice`), so users
and posts carried over. The second pointed the backend at the cluster and removed `belief-db` from the
chart. Production starts with an empty database.

_Switching staging without losing data._ The import is a one-time copy: whatever the backend writes to
`belief-db` after it (a post, a vote, a login) is not in the cluster and is gone once the backend moves.
So writes stop before the switch, and the two databases are compared:

1. Once the first step is deployed and the cluster is Ready, stop the backend, which is the only writer:

   ```bash
   kubectl scale deployment/belief-be -n ns-belief-staging --replicas=0
   ```

2. Compare every row of the four tables in both databases (needs `psql`; prints counts and hashes, never
   the password):

   ```bash
   bash scripts/compare-databases.sh ns-belief-staging belief-db cluster-postgresql-rw
   ```

3. If it reports the same rows, merge the second step. Its deploy starts the backend again, on the cluster.
4. If the tables differ, copy again: delete the cluster (`kubectl delete clusters.postgresql.cnpg.io
cluster-postgresql -n ns-belief-staging`, which also deletes its volumes) and retry `deploy-staging`
   in the latest `main` pipeline. That creates the cluster and imports again, and also starts the backend,
   so go back to step 1.

Staging is down from step 1 until the second step's deploy finishes. Delete the old `belief-db-data`
claim only after the backend works on the cluster: until then, a failed deploy rolls back to `belief-db`
with its data intact. (Done on 3 Dec 2026, after two failover tests without data loss; production never
used it, and its unused `belief-db-data` and `belief-be-uploads` claims were deleted the same day.)

Check the cluster with:

```bash
kubectl get clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging
kubectl get pods -n ns-belief-staging -l cnpg.io/cluster=cluster-postgresql -o wide -L cnpg.io/instanceRole
```

_Failover test._ It shows that losing the primary loses no data and that the backend recovers on its
own. Run it in staging, with a logged-in browser tab open on the feed:

1. Note the row counts and the current primary, and check that the two instances run on different nodes
   (the `-o wide` command above):

   ```bash
   kubectl get clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging \
     -o jsonpath='{.status.currentPrimary}{"\n"}'
   ```

2. In a second terminal, poll readiness once a second and keep the output:

   ```bash
   kubectl port-forward -n ns-belief-staging svc/belief-be 8000:http
   while true; do printf '%s %s\n' "$(date +%T)" \
     "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/readyz)"; sleep 1; done
   ```

3. Delete the primary pod and watch the replica take over:

   ```bash
   kubectl delete pod -n ns-belief-staging <current primary>
   kubectl get clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging -w
   ```

4. Compare with what is expected:
   - `status.currentPrimary` names the other instance, and the deleted one comes back as a replica.
   - The row counts match step 1, and the browser tab is still logged in.
   - `/readyz` gave 503 for about 10–20 seconds (`cnpg.smartShutdownTimeout` plus the promotion), then
     200 again, with no backend restart (`kubectl get pods`, the `RESTARTS` column).
   - The backend log shows `Post event listener disconnected; reconnecting` (once per reconnect attempt
     until the new primary accepts connections), and a post created afterwards in another browser
     appears in the open tab without reloading:

     ```bash
     kubectl logs -n ns-belief-staging deployment/belief-be --since=10m | grep -i listener
     ```

Write down the times from step 2, the number of 503 answers and how long the switch took. The
results go into the HA analysis (week 13 plan, H11).

The first run (2 Dec 2026) lost no data and the backend recovered without a restart, but `/readyz`
answered 503 for about 3 minutes: deleting the primary's pod starts a _smart_ shutdown, which waits for
every client to disconnect, and the backend's `LISTEN` connection never does. CloudNativePG waits up to
`smartShutdownTimeout` (default 180 s) before a fast shutdown, so the chart sets it to 10 s.

Results (polling once a second in run 1, every 0.5 s afterwards, through the public Ingress,
`/api/readyz` and `/api/posts`; times UTC+2 for staging and UTC for production):

| Run                                                | Primary deleted | New primary    | Requests failing                                           | Data                                 | Backend restarts |
| -------------------------------------------------- | --------------- | -------------- | ---------------------------------------------------------- | ------------------------------------ | ---------------- |
| 1, staging, default `smartShutdownTimeout` (180 s) | 21:34:31        | about 21:37:35 | about 3 min (21:34:33–21:37:40)                            | unchanged                            | 0                |
| 2, staging, `smartShutdownTimeout: 10`             | 22:49:00        | 22:49:13       | 16 s (22:49:01–22:49:16), 15 of 80 polls                   | unchanged                            | 0                |
| 3, staging, with the 503 handler                   | 23:25:03        | 23:25:18       | 16 s (23:25:04–23:25:20), 16 of 96 polls: 7 × 503, 9 × 502 | unchanged                            | 0                |
| 4, **production** (3 Dec)                          | 10:27:49 UTC    | 10:28:02 UTC   | 14 s (10:27:50–10:28:03), 13 of 93 polls: 9 × 503, 4 × 502 | unchanged (2 users, 1 post, 2 votes) | 0                |

In runs 2–4 the old primary came back as a replica on its own node and the cluster was healthy again
after 60–70 s; the post event listener reconnected on both backend pods. The outage hits both pods at
once, because `/readyz` checks the database: for part of the window the Ingress had no ready pod and
answered 502. Two backend replicas protect against losing a pod or a node, not against a database
failover, so the API's availability is bounded by the failover time (week 13 plan, H11). During a
failover, database errors answer 503 with `Retry-After: 5` instead of 500 (`belief_application.py`);
run 2 still showed 500 from `/api/posts`, before that handler.

The `Cluster` carries `helm.sh/resource-policy: keep`: Helm never deletes it, not on a rollback, not on
uninstall and not if the chart stops rendering it, because CloudNativePG would delete the instances'
volumes with it. Removing the database is a deliberate `kubectl delete`.

The cluster has no VolumeSnapshot API and the course's MinIO cannot run, so CloudNativePG has nowhere
to send backups yet: losing both instances' volumes or the namespace still loses the data.

**Node failure and node drain (week 14).** Both environments run two backend pods, two frontend pods and
two database instances:

| Component | Spread over nodes                                                    | Disruption budget                                      |
| --------- | -------------------------------------------------------------------- | ------------------------------------------------------ |
| Backend   | `topologySpreadConstraints`, `maxSkew: 1` per node, `ScheduleAnyway` | `belief-be`, `minAvailable: 1`                         |
| Frontend  | The same constraint, in the frontend's chart                         | `belief-fe`, `minAvailable: 1`                         |
| Database  | Required pod anti-affinity: the two instances never share a node     | `cluster-postgresql-primary`, created by CloudNativePG |

The spread is `ScheduleAnyway` rather than `DoNotSchedule`, so a rolling update's extra pod, or a further
replica added by autoscaling, still starts when no node fits the rule exactly. It is therefore a strong
preference, not a guarantee. `matchLabelKeys: pod-template-hash` makes each rollout spread its own pods.

Budgets and placement on 5 December 2026, 21:01 UTC, the same in `ns-belief-staging` and `ns-belief-prod`
(`kubectl get pdb`):

| Budget                       | Healthy pods | Must stay healthy | Allowed disruptions |
| ---------------------------- | ------------ | ----------------- | ------------------- |
| `belief-be`                  | 2            | 1                 | 1                   |
| `belief-fe`                  | 2            | 1                 | 1                   |
| `cluster-postgresql-primary` | 1            | 1                 | 0                   |

In both namespaces the two backend pods, the two frontend pods and the two database instances were each
on two different nodes.

- **The 0 is intended.** The budget selects only the primary. When its node is drained, CloudNativePG
  first switches the primary over to the replica; the pod being evicted is then no longer the primary, and
  the drain continues. There is no separate budget for the single replica, so it can be evicted. Both
  clusters have two instances, so neither needs `enablePDB: false`, which the course asks for only for a
  single-instance cluster.
- **Our own budgets never block a drain:** each allows one eviction with two replicas. A backend or
  frontend with one replica gets no budget at all, because `minAvailable: 1` would then block every drain.
- **A budget covers evictions only.** `kubectl delete pod`, Chaos Mesh and a node crashing bypass it;
  the second replica on another node is what covers those.

```bash
kubectl get pdb -n ns-belief-staging
kubectl get pods -n ns-belief-staging -o wide
```

What we expect when a node goes away. Team accounts may not list nodes, drain them or evict pods, so
these rows are predictions until the course's chaos stage 2 (week 15):

| Event                     | Backend and frontend                                                                                                                       | Database                                                                                                  | Status    |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- | --------- |
| Node drained              | One pod is evicted while the other serves; `preStop` and graceful shutdown finish its requests, and the replacement starts on another node | Replica node: it is evicted. Primary node: switchover first, with a short interruption of writes          | Predicted |
| Node fails                | The other pod serves once the node is marked not ready; requests routed there before that fail. The lost pod is replaced after about 5 min | Primary node: the replica is promoted. The lost instance's `longhorn-single` volume may wait for its node | Predicted |
| Primary database pod lost | No restarts; requests that need the database fail for the length of the failover                                                           | The replica is promoted; 14–16 s of failed requests in the week 13 tests                                  | Tested    |

Uploads are a `ReadWriteMany` Longhorn volume, served over NFS by one Longhorn pod. Losing or draining
the node it runs on would interrupt reading and writing images until Longhorn has restarted it elsewhere
(predicted). Posts without images do not depend on it.

_One thing seen while deploying (5 December 2026)._ During a staging rollout the scheduler placed new
backend pods on `do-master1`, which was short of disk space: the first was evicted (`low on resource:
ephemeral-storage`) and four more were refused with `DiskPressure`. The rollout finished once the pods
landed on two workers, and the old pods kept serving throughout (`maxUnavailable: 0`). A staging deploy on
3 December had timed out and rolled back after 5 minutes with one new pod not ready; its pod events were
gone by the time we looked, so that it had the same cause is likely but not shown. Evicted pod records
stay until someone deletes them:

```bash
kubectl delete pods -n ns-belief-staging --field-selector=status.phase=Failed
```

**Sessions.** Sessions use the database as a shared store, the second of the three approaches in the
week 11 lecture. Logging in or registering creates a random 256-bit token. The browser keeps it in an
`HttpOnly`, `SameSite=Lax`, `Secure` cookie for 14 days, and `user_sessions` in PostgreSQL keeps only its
SHA-256 digest with an expiry ([design.md](design.md#database)). Every request looks the digest up in the
database, so no backend process holds sessions in memory.

| Event                                      | What happens to logins                                | Status                               |
| ------------------------------------------ | ----------------------------------------------------- | ------------------------------------ |
| Backend pod replaced (deploy, crash)       | Kept: they are in the database                        | Tested                               |
| Database pod replaced                      | Kept: the table is on the instances' volumes          | Tested (week 11, single `belief-db`) |
| Database primary lost                      | Kept: the replica has the table and takes over        | Predicted until the failover test    |
| Database down                              | Nobody can log in or stay logged in; `/readyz` is 503 | Tested                               |
| Two or more backend replicas               | Kept: every replica reads the same table              | Predicted                            |
| Both database volumes or namespace deleted | Everyone is logged out, with all other data           | Predicted                            |

The "Tested" rows come from deleting both pods with a logged-in session, which stayed valid, and from
scaling the single `belief-db` to 0 in week 11. Sessions are therefore ready for more replicas.

Live updates no longer depend on one pod either (week 13 plan, H7): a change to a post is sent through
PostgreSQL `NOTIFY`, and every backend replica `LISTEN`s and forwards it to its own WebSocket clients
(`adapter/db/beliefdb/posts/post_event_bus.py`, `adapter/web/belief/posts/posts_realtime.py`). After a
lost connection the listener reconnects and tells its clients to reload. Both environments now run two
backend replicas on the shared uploads volume (H6). In the production check on 3 Dec 2026 a post created
in one browser appeared live in a second one, but which backend pod each browser's WebSocket used was not
recorded, so delivery _across_ pods is likely but not proven. Proving it means pinning a browser to one
pod and posting through the other; the failover tests above cover the reconnect.

**Autoscaling (week 14, on in staging, off in production).** The chart can scale the backend between 2 and 5
replicas with [KEDA](https://keda.sh), installed centrally in the cluster. With `autoscaling.enabled` it
renders a `ScaledObject`; KEDA then creates and owns the HorizontalPodAutoscaler, so there is no HPA in the
chart.

- **Metric:** the backend's own request rate, one number per namespace, without the probes:
  `sum(rate(http_requests_total{namespace="<namespace>", route!~"/healthz|/readyz|/health"}[1m]))`. The
  course's example uses Traefik's metric, but Traefik only sees the frontend here: API requests reach the
  backend through the frontend's Nginx. Request rate rises before CPU does.
- **Target:** KEDA wants `ceil(rate / requestsPerSecondPerReplica)` replicas. The value is 10: in the
  stepped test (7 December 2026) one 500m replica kept the SLO up to about 17 req/s and served at most 22.
  With the connection pool a request costs about 4 ms of CPU instead of about 6, so one replica at the
  300m limit should carry roughly 18-20 req/s within the SLO (estimate, to be checked); scaling out at
  half of that leaves time for the metric and a new pod.
- **Which Deployment:** only the backend. The frontend serves static files and proxies, and the database
  has a fixed primary and replica.
- **Replica count in the chart:** while autoscaling is on, the Deployment keeps `replicas` in the manifest
  with the live count (Helm's `lookup`), never below the minimum. Leaving the field out would make
  server-side apply drop it and the Deployment would fall to 1 replica until KEDA reacted. A rollback
  restores the count stored in the older revision; KEDA corrects it within seconds.
- **Budget:** the PodDisruptionBudget stays `minAvailable: 1`.

To switch it on, in this order:

1. Done: both CI Roles (`k8s/rbac/`), which now allow `scaledobjects`, were applied by hand on 6 December 2026.
2. Done: `autoscaling.serverAddress` is the query URL from the _Team endpoints (metrics, traces, KEDA)_
   dashboard in Grafana, reachable only by KEDA. The query was tried on 5 December 2026 against the same
   VictoriaMetrics data: 60 requests to staging showed up as one series, peaking at 2.7 requests per
   second about half a minute later. Without any user request it returns nothing, which KEDA's Prometheus
   trigger counts as 0 by default.
3. Done in the chart (W4): the limits fit the quota. Each namespace allows 4 CPUs of limits; the database
   uses 1.0 and the frontend 0.4, plus 0.2 while it rolls out. At the old 500m, five backend pods used 2.5
   and a rolling update's sixth pod did not fit; with `maxUnavailable: 0` a deploy at full scale would have
   stalled. The backend's CPU limit is now 300m: five pods plus one rollout pod use 1.8, 3.4 in all.
   `maxReplicas` stays 5, the course's range; five pods at roughly 18 req/s each are already above the
   50 req/s a load test may send. Check at 300m: one pod at 15 req/s should show about 4 ms of CPU per
   request and no throttling.
4. Done for staging (W5): `autoscaling.enabled: true` in `values-staging.yaml`, load-tested on 9 December
   (below). Next is the same in `values-prod.yaml` (W6).

```bash
kubectl get scaledobject,hpa -n ns-belief-staging -w
```

**Tested on staging (W5).** The spike (`spike.js`, run in the cluster, 9 December 17:11–17:15 UTC) went from
5 to 45 req/s. KEDA created the 3rd pod 71 s after the spike started (Ready at 83 s), the 4th was Ready at
about 100 s and the 5th at about 129 s (times from a 5–6 s watch loop). The lag is the one-minute rate in
KEDA's query, the 30-second scrape and the HPA's 15-second cycle; KEDA's `pollingInterval` matters only
for activation from 0 to 1, which this chart never uses. The spike ended at about 17:15, and the HPA
removed the extra pods from 17:20:38 to 17:21:04, about 5.5–6 minutes later: about a minute for the rate
to fall, then its 300 s stabilization window. Users saw nothing of it: p95 for the list was 9 ms and for
votes 13 ms, with 0 errors and no dropped iterations, and every pod stayed Ready. Since paging, two pods
already carry 45 req/s (the busiest used 0.1 of its 0.3 cores), so the scale-out is the target of 10
req/s per replica at work, not rescue from overload. Database connections: each pod keeps a pool of 2 to 10
(`DB_POOL_MAX_SIZE`) plus one LISTEN connection, so six pods (five and one during a rollout) hold at most 66 of
PostgreSQL's 100.

**Going back to an earlier version.** Helm keeps every deploy as a numbered revision of the
`belief-be` release (`helm history belief-be -n ns-belief-staging`), and going back restores a whole
revision: image, ConfigMaps and Deployments together.

| Situation                             | What happens                                                                        |
| ------------------------------------- | ----------------------------------------------------------------------------------- |
| The new pods never become ready       | `--rollback-on-failure` returns to the previous revision and `deploy-staging` fails |
| The smoke tests fail                  | `restore-staging` returns staging to the previous revision                          |
| A problem appears later in staging    | Press `rollback-staging` in a `main` pipeline                                       |
| A problem appears later in production | Press `rollback-production` in a `main` pipeline                                    |

The pipeline stays red after an automatic return, and the next merge to `main` deploys again, so fix or
revert the code too. Each rollback goes back one revision, and pressing it again goes back to the
revision you started from. Right after the first deploy into a namespace there is no earlier revision,
so a rollback fails there. A rollback changes no data and does not touch the database's tables: an
older backend may not fit a schema that a newer one changed.

**Pulling from the private registry.** Pods authenticate with a read-only deploy token: Settings →
Repository → Deploy tokens, with the `read_registry` scope. Store it in a Kubernetes secret, referenced
by `imagePullSecrets` in the manifest. Never commit the token.

```bash
kubectl create secret docker-registry belief-gitlab-be -n ns-belief-staging \
  --docker-server=registry.gitlab.cs.ut.ee \
  --docker-username='<deploy token username>' --docker-password='<deploy token>'
```

**The Helm chart.** `helm/belief-be/` holds the backend's ConfigMap, Deployment and Service and the
CloudNativePG `Cluster`; see its [README](../helm/belief-be/README.md). Deploys go through the pipeline.
To inspect what it would deploy, render it locally (Helm 4); the `belief-db-app` and `belief-secrets`
Secrets are not part of it. A new password must need no URL encoding, such as the output of
`openssl rand -hex 24`.

```bash
helm template belief-be helm/belief-be -f helm/belief-be/values-staging.yaml --set image.tag=test
helm history belief-be -n ns-belief-staging
kubectl get pods -n ns-belief-staging
```

The backend restarts a few times if it starts before PostgreSQL is ready, then settles. Things to know:

- **`SESSION_COOKIE_SECURE` is `true`**, so `/auth/*` answers 403 through a plain HTTP port-forward. Test
  sign-in on the public HTTPS address.
- **Storage** is described under Persistent storage above. The backend creates its tables at startup,
  behind an advisory lock so pods starting together take turns ([design.md](design.md#database)).
- **PostgreSQL runs in the cluster** as the CloudNativePG `Cluster` `cluster-postgresql` (the chart's
  `cnpg-cluster.yaml`), with two instances. The user and database name come from `database` in the
  values, and the password from the `belief-db-app` Secret; see _Database cluster_ above.
- **Metrics** are served on `:9464` on all pod interfaces (`METRICS_HOST: 0.0.0.0` in `belief-be-config`)
  and scraped by the course's VictoriaMetrics agent, which finds the pod by the Pod template's
  `agent.victoriametrics.io/*` annotations (team `belife`). The port is also on the ClusterIP Service for
  checking by hand; the Ingress never routes to it:

  ```bash
  kubectl port-forward -n ns-belief-staging svc/belief-be 9464:9464
  curl -s localhost:9464/metrics | grep -E '^(belief_|http_request)'
  ```

  In Grafana Explore (`monitoring.kubernetes.devops.cs.ut.ee`), `up{namespace="ns-belief-staging"}` is 1
  once the target is scraped. Key queries: p95 latency
  `histogram_quantile(0.95, sum by (le) (rate(belief_http_request_duration_seconds_bucket{namespace="ns-belief-staging"}[5m])))`,
  request rate `sum(rate(http_requests_total{namespace="ns-belief-staging"}[5m]))`, errors `http_request_errors_total`, error ratio as in
  [design.md](design.md#metrics), and the post count
  `belief_posts{namespace="ns-belief-staging"}`.

  The team's dashboard is the
  [BELIEF Grafana board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-phase3/belief-application-health-ns-belief-staging?orgId=62)
  in the `belife` folder. The monitoring workflow, every panel with its query, and how to re-import the
  board are in the shared
  [deployment guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#metrics-and-monitoring).

  Production (and staging, through the `namespace` variable) has the
  [BELIEF production board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-prod/belief-slos-golden-signals-ha-ns-belief-prod?orgId=62),
  made for the week 14 chaos tests: the three SLIs of
  [phase4-slo.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/analysis/phase4-slo.md)
  over seven days with their targets as thresholds, the four golden signals, ready replicas per
  component, pod restarts, and CloudNativePG health (current primary, instances up, streaming replicas,
  replication lag, connections, volume usage). Its JSON is versioned in belief-docs
  (`docs/analysis/grafana/phase4-prod-dashboard.json`). The CloudNativePG metrics are scraped twice
  (`job="pods"` and through the `cluster-postgresql-r` Service), so its database panels filter on
  `job="pods"`.

## Load tests (week 14)

The k6 scripts in `loadtest/` send realistic traffic to a deployed environment. They run in Docker, so
nothing needs installing besides the image:

```bash
# Check the script and the target first: 15 seconds at 2 requests per second, on staging.
docker run --rm -i -v "$PWD/loadtest:/loadtest" -e SMOKE=1 grafana/k6 run /loadtest/stepped.js

# The stepped test: 5, 10, 20, 30 and 40 requests per second, 45 seconds each, staging only.
docker run --rm -i -v "$PWD/loadtest:/loadtest" grafana/k6 run /loadtest/stepped.js

# Deploy under load: 15 requests per second for 4 minutes; start a rollout about a minute in.
# Add -e SMOKE=1 for a 15-second check at 2 requests per second, which needs no rollout.
docker run --rm -i -v "$PWD/loadtest:/loadtest" -e BASE_URL=https://belief-prod.kubernetes.devops.cs.ut.ee   grafana/k6 run /loadtest/deploy-under-load.js

# Spike: 5 requests per second for a minute, then 45 for two and a half minutes, then 5 again; 4 minutes.
# Staging for the autoscaler (W5), production for the analysis (W6). Run it in the cluster (below).
docker run --rm -i -v "$PWD/loadtest:/loadtest" grafana/k6 run /loadtest/spike.js
```

On Windows, use PowerShell with `${PWD}` in place of `$PWD`; Git Bash needs `MSYS_NO_PATHCONV=1` in front.

- **Traffic:** one request per iteration, so the arrival rate is the request rate. 80 % list the posts, 18 %
  vote, 2 % create a text post. The list returns every post, so it gets heavier as the test adds posts.
- **Production is read-only:** against the production hostname (or with `-e READ_ONLY=1` anywhere) the
  scripts only list the posts, which is public: no accounts, posts or votes are created.
- **Accounts:** outside read-only mode each run registers its own `k6_<run>_<n>` accounts with a random
  password that is never stored. The accounts and the posts titled `k6 load test …` stay in the database;
  the API cannot delete them, and on staging that does no harm.
- **Objective:** both scripts check the service level objective: the 95th percentile of listing and
  voting under 250 ms, and under 1 % failed requests. The latency is measured on those named requests, so
  the one-off account registrations in setup (password hashing) do not count; in the first smoke run they
  pushed the overall 95th percentile to 303 ms, while listing was at 58 ms and voting at 79 ms.
- **Course rules, checked by the scripts before any request:** only our own two hostnames, at most 50
  requests per second and 50 virtual users, at most 5 minutes. `stepped.js` refuses the production
  hostname because stress tests run on staging only; `deploy-under-load.js` and `spike.js` accept both.
  The rule is one run at a time per team, not one run per test
  ([week 14, rules for load testing](https://devops.cs.ut.ee/phase4/week14/#load-testing)), so a run that
  measured the wrong thing can be repeated; still use `SMOKE=1` (every script) for checks.
- **Reading the result:** k6 prints the start and end time of the run, which is what to enter into
  Grafana's time range. `stepped.js` tags each step (`step=20rps`), and its thresholds only mark where the
  objective stops holding without stopping the run. `deploy-under-load.js` fails if even one request
  fails. `spike.js` prints when the spike starts; read the time until each new replica was Ready from
  the ready backend pods panel, and the cost to users from p95 and errors in the minutes in between.
- **The spike can outrun its own virtual users:** when the answers slow down, all 50 virtual users are
  waiting and k6 skips the requests it has no user for. So read `dropped_iterations` in k6's summary and
  the served rate on the board, not the 45 the script asks for. KEDA scales on the rate it sees, which is
  the served rate. In the first staging spike (7 December, from a laptop) the slow part was the laptop's
  own connection: Traefik and the backend answered in under 0.1 s while k6 saw a p95 of 6 s, 3,436
  iterations were dropped, and KEDA saw only about 24 req/s. That is why the spike and the production
  runs go in the cluster.
- **Scale-in comes later:** the HPA waits 300 seconds (its scale-down stabilization window) after the
  rate falls before it removes pods, so the replicas go back to 2 a few minutes after the test ends.
  `kubectl get -w` watches one resource type only; to see the autoscaler and the pods together with a
  time stamp, in PowerShell:

  ```powershell
  & { while ($true) { "--- $(Get-Date -Format 'HH:mm:ss')"; kubectl get hpa,pods -n ns-belief-staging --no-headers; Start-Sleep 5 } } | Tee-Object spike-watch.txt
  ```

- **Spike on production:** the course allows production only to show autoscaling, which includes the
  spike in Analysis B, and the deploy under load. Stress tests and the stepped test stay on staging.
- **Not covered:** WebSocket connections and image uploads.

### Running k6 in the cluster

A laptop on a home or mobile network can be slower than the service it tests, so the spike and the
production runs go in the cluster instead: `loadtest/run-in-cluster.sh` copies the scripts into the
`k6-scripts` ConfigMap, creates a Job from `loadtest/k8s/k6-job.yaml` and follows its log.

```bash
bash loadtest/run-in-cluster.sh spike.js --smoke   # 15-second check
bash loadtest/run-in-cluster.sh spike.js           # against staging
bash loadtest/run-in-cluster.sh spike.js --prod    # against production
```

On Windows, call Git Bash by its path: in PowerShell 7 a plain `bash` starts WSL, which finds only
`kubectl.exe` and does not pass `K6_OUT` through.

```powershell
$env:K6_OUT = 'C:/Users/<you>/belief-loadtest'; & 'C:\Program Files\Git\bin\bash.exe' loadtest/run-in-cluster.sh spike.js
```

`.gitattributes` keeps the script and the Job template on LF line endings, since with `core.autocrlf` a
CRLF checkout makes bash fail on `set -o pipefail`. It applies only to files Git writes afterwards, so a
checkout made before it needs the two files written again once:

```bash
rm loadtest/run-in-cluster.sh loadtest/k8s/k6-job.yaml && git checkout -- loadtest/
```

- **Always in `ns-belief-staging`,** production targets too: the request still goes through the
  production hostname, Traefik and the frontend's proxy, but chaos testing in production cannot kill the
  client mid-run.
- **One attempt:** `backoffLimit: 0` and `restartPolicy: Never`, so a failed pod is never started again
  by itself; `activeDeadlineSeconds: 330` stops it within the course's 5 minutes. The script refuses to
  start while another k6 Job is active.
- **Resources:** the k6 pod requests 250m and is limited to 500m of CPU. With 5 backend replicas,
  frontend and database, staging is then at about 3.4 of its 4 CPU of limits, so no rollout should run
  in staging at the same time.
- **Log:** saved to `~/belief-loadtest/<job>.log` (or `$K6_OUT`) as it runs; the Job and its pod are
  deleted an hour after they finish. A run that crosses a threshold ends as a failed Job (k6 exits with
  99), which is still a finished run. If `kubectl logs -f` drops mid-run (network, sleep), the Job keeps
  going but the file has only part of the log: fetch the whole one within the hour with
  `kubectl logs -n ns-belief-staging job/<name> > <file>`.
- **ConfigMap:** only `loadtest/*.js` goes into `k6-scripts`, so a stray file in `loadtest/` (an `.env`,
  a saved log) never reaches the cluster.
- **Was the client the limit?** In Grafana's Explore with the run's time range, the k6 pod should stay
  well under 0.5 cores with little throttling:

  ```promql
  sum(rate(container_cpu_usage_seconds_total{namespace="ns-belief-staging",container="k6"}[1m]))
  sum(rate(container_cpu_cfs_throttled_periods_total{namespace="ns-belief-staging",container="k6"}[1m]))
    / sum(rate(container_cpu_cfs_periods_total{namespace="ns-belief-staging",container="k6"}[1m]))
  ```

### Reading a run in Grafana

The [BELIEF load test board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-loadtest/belief-load-test-k6-runs?orgId=62)
in Grafana shows all of the queries below on one screen, with a switch between staging and production
(JSON in belief-docs `docs/analysis/grafana/phase4-loadtest-dashboard.json`). To try a single query, use
Explore instead.

In Grafana's Explore view with the `victoriametrics` data source, set the time range to the start and end
that k6 printed. Replace the namespace for production. The probes are left out everywhere, as in KEDA's
query. The latency comes from the backend's own histogram (buckets 50, 75, 100, 250 ms and up), so it is
coarser than k6's figure and leaves out the network and the frontend's proxy.

- Request rate, as KEDA sees it:

  ```promql
  sum(rate(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[1m]))
  ```

- Request rate per pod (is the load spread?):

  ```promql
  sum by (pod) (rate(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[1m]))
  ```

- p95 latency per route, in milliseconds:

  ```promql
  1000 * histogram_quantile(0.95, sum by (le, route) (
    rate(belief_http_request_duration_seconds_bucket{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[1m])))
  ```

- Share of 5xx answers:

  ```promql
  (sum(rate(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health", status_class="5xx"}[1m])) or vector(0))
    / sum(rate(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[1m]))
  ```

- CPU as a share of the limit, backend and database:

  ```promql
  sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="ns-belief-staging", container=~"backend|postgres"}[1m]))
    / on (pod) max by (pod) (kube_pod_container_resource_limits{namespace="ns-belief-staging", container=~"backend|postgres", resource="cpu"})
  ```

- CPU throttling of the backend, as a share of periods:

  ```promql
  sum by (pod) (rate(container_cpu_cfs_throttled_periods_total{namespace="ns-belief-staging", container="backend"}[1m]))
    / sum by (pod) (rate(container_cpu_cfs_periods_total{namespace="ns-belief-staging", container="backend"}[1m]))
  ```

- Memory as a share of the limit:

  ```promql
  max by (pod) (container_memory_working_set_bytes{namespace="ns-belief-staging", container=~"backend|postgres"})
    / on (pod) max by (pod) (kube_pod_container_resource_limits{namespace="ns-belief-staging", container=~"backend|postgres", resource="memory"})
  ```

- The application's database connections (limit 100):

  ```promql
  sum by (cnpg_io_instanceName) (cnpg_backends_total{namespace="ns-belief-staging", cnpg_io_instanceName!="", usename="belief"})
  ```

- Ready backend pods:

  ```promql
  sum(kube_pod_container_status_ready{namespace="ns-belief-staging", container="backend"})
  ```

The database metrics are scraped once from each pod and again through each of its Services, so the
connection query keeps only the series with `cnpg_io_instanceName`, which come from the pods.

Over a whole run the per-pod rate is the one to trust: in the staging smoke runs the two pods got 16/17,
26/15 and 22/10 requests, while a single one-minute window could show all of it on one pod. If the split
stays uneven in the stepped test, one pod reaches its limit first and the average hides it.

### Idle baseline (staging, 6 December 2026, about 21:35 UTC)

With no user requests, two backend replicas of image `50e29c45`:

| Container                                 | CPU (cores) | CPU of limit      | Memory    | Memory of limit       |
| ----------------------------------------- | ----------- | ----------------- | --------- | --------------------- |
| backend (each of 2)                       | 0.004-0.005 | about 1 % of 500m | 69-75 MiB | 27-29 % of 256 MiB    |
| frontend (each of 2)                      | under 0.001 | under 1 % of 200m | 14-15 MiB | about 11 % of 128 MiB |
| postgres primary (`cluster-postgresql-2`) | 0.041       | 8 % of 500m       | 104 MiB   | 20 % of 512 MiB       |
| postgres replica (`cluster-postgresql-1`) | 0.029       | 6 % of 500m       | 67 MiB    | 13 % of 512 MiB       |

No CPU throttling; the application held 2 database connections on the primary, out of 100. In the
15-second smoke runs at 2 requests per second, the backend's own p95 was about 90 ms for the post list and
49 ms for upvotes (21:22 UTC run); k6 measured 58 ms for listing and 79 ms for voting end to end (20:50 UTC
run). Both are far below the 250 ms objective, and at that rate say nothing about load.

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

Check the frontend pod's log with `kubectl logs deployment/belief-fe -n ns-belief-staging`. A
`client intended to send too large body` entry means Nginx rejected the request before it reached
FastAPI. Nginx allows an 11 MiB multipart request on `/api/`, while the API returns 413 for image files
larger than 10 MiB. If changing these limits, update `nginx/belief.conf` in the FE repo and the posts API
validation.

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
