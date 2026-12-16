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
- [Run tests](#run-tests)
- [View metrics](#view-metrics)
- [View traces](#view-traces)
- [Production dashboard: diagnose from it](#production-dashboard-diagnose-from-it)
- [Resilience: slow or failing dependencies](#resilience-slow-or-failing-dependencies)
- [Update dependencies](#update-dependencies)
- [Run smoke tests](#run-smoke-tests)
- [Run code coverage](#run-code-coverage)
- [Run linting](#run-linting)
- [Run formatting](#run-formatting)
- [Run type checks](#run-type-checks)
- [Run pre-commit checks](#run-pre-commit-checks)
- [GitLab CI/CD (build, test, staging and production stages)](#gitlab-cicd-build-test-staging-and-production-stages)
  - [Secrets detection](#secrets-detection)
  - [Image scanning and SBOM](#image-scanning-and-sbom)
- [Containers and Kubernetes](#containers-and-kubernetes)
- [Load tests (week 14)](#load-tests-week-14)
  - [Running k6 in the cluster](#running-k6-in-the-cluster)
  - [Reading a run in Grafana](#reading-a-run-in-grafana)
- [Development workflow](#development-workflow)
- [Troubleshooting](#troubleshooting)
  - [Module not found or command fails](#module-not-found-or-command-fails)
  - [Uvicorn starts but the page does not load](#uvicorn-starts-but-the-page-does-not-load)
  - [Image uploads fail with HTTP 413](#image-uploads-fail-with-http-413)
  - [PowerShell activation script blocked](#powershell-activation-script-blocked)
  - [`psql` not recognized after installing PostgreSQL (Windows)](#psql-not-recognized-after-installing-postgresql-windows)
  - [Connection refused on port 5432](#connection-refused-on-port-5432)
  - [Metrics port 9464 already in use](#metrics-port-9464-already-in-use)
  - [Pods evicted or refused for disk pressure](#pods-evicted-or-refused-for-disk-pressure)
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
running — posts are persisted there, and the tables are created
automatically on startup if they don't already exist. Without the database the
app still starts: it logs `Database unavailable, creating the schema again`,
`/readyz` answers 503, and it creates the tables once the database is up.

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
deploy and commit times: `scripts/helm-deploy.sh` passes the deploy time and GitLab's
`CI_COMMIT_TIMESTAMP` (ISO 8601) to Helm (`deployedAt`, `commitTimestamp`), which sets
`APP_DEPLOYED_AT` and `APP_COMMIT_TIMESTAMP` on the pod. Their difference is the lead time on the delivery
dashboard. A `helm rollback` restores the older revision's values, including its `deployedAt`, so after a
rollback the dashboard shows when that older version was first deployed, not the rollback; the rollback
itself shows as a deploy annotation (a new image appears). Locally they report `unknown` and 0. (Between the move to Kubernetes and 10 December 2026 the
chart did not set them, so they read 0 there too.)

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

## Production dashboard: diagnose from it

The
[BELIEF production board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-prod/belief-slos-golden-signals-ha-ns-belief-prod?orgId=62)
(team folder in Grafana; JSON in belief-docs `docs/analysis/grafana/phase4-prod-dashboard.json`) is the
first place to look when something seems wrong in production. Its `ns` variable switches it to
staging. Every query filters on that namespace, so it never shows another team. Annotations mark deploys
(a new image), replaced pods (_Pods replaced_, a new pod `uid`), database primary changes and k6 runs.

**Two limits to keep in mind.** kube-state-metrics is read once a minute and a killed pod is back in 2–14 s,
so most chaos kills never show as a gap in the replica panels; the _Pods replaced_ annotation marks each
one. And during a slow failover the database panels (_Database instances ready_, _Current primary_) keep
the last value of the pod that stopped reporting: on 11 December 20:31–20:46 they showed 1 ready instance
and the old primary while no backend pod was Ready. Trust _Backend ready_ for whether the database
answers.

### What each row shows

| Row                         | Panels                                                                                                                                         | Metrics (source)                                                                                                                                       |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Right now                   | Service status (UP / DEGRADED / DOWN) and its 6 h timeline per component, running version, frontend traffic by status code                     | `kube_deployment_status_replicas_available`, `kube_pod_status_ready`, `kube_pod_container_info` (kube-state-metrics); `traefik_service_requests_total` |
| SLOs: last 7 days           | SLI 1 at the edge and in the backend, SLI 2, SLI 3 with the SLO as threshold; budget left; burn rate (1 h, 6 h); edge errors vs backend errors | `traefik_service_requests_total`, `http_requests_total`, `http_request_errors_total`, `belief_http_request_duration_seconds`                           |
| Golden signals (backend)    | Traffic by route, p95 against 250 ms, 5xx ratio against 1 %, CPU and memory as a share of the limit                                            | the backend's own metrics ([design.md](design.md#metrics)); cAdvisor and kube-state-metrics for CPU and memory                                         |
| Replicas and restarts       | Ready backend, frontend and database pods now and over time; restarts                                                                          | kube-state-metrics                                                                                                                                     |
| Database health             | Current primary, instances up, streaming replicas, size, replication lag, connections, volume usage                                            | CloudNativePG's exporter (`cnpg_*`, `job="pods"`), kubelet volume stats                                                                                |
| Connection pool and startup | Connections in use vs the maximum, requests waiting, "pool full" vs "database gone", schema ready                                              | `belief_db_pool_*`, `belief_schema_ready`                                                                                                              |
| Autoscaling (KEDA)          | Desired vs current replicas between 2 and 5; the per-pod request rate against its target                                                       | `kube_horizontalpodautoscaler_*`                                                                                                                       |

### From a symptom to a cause

Start at the top row and go down; each step names the next panel to read.

| What you see                                                         | Read next                                                                                 | Likely cause and what to do                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| -------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Service status DOWN, backend line red                                | _Backend ready_, _Pool full vs database gone_, the _Database primary changes_ annotations | The database has been gone for more than about 30 s: readiness tolerates 6 failed probes 5 s apart (BE !118), so a normal failover never shows DOWN, only a few seconds of 503. DOWN means the failover is slow or stuck; the backend stays up but NotReady and restarts stay flat. Read `kubectl get cluster cluster-postgresql -n ns-belief-prod` and the events within the hour. A cluster stuck "waiting for the instances to become active" is fixed as in belief-docs `docs/analysis/phase4-incidents.md`, _Causes_, row 7 |
| _Pods replaced_ annotation every 15 minutes, Service status stays UP | _Frontend traffic at the edge_ for 5xx in the same minute                                 | The course's chaos pod kill; nothing to do unless the status turns DEGRADED or DOWN for a minute or more. Log those in belief-docs `phase4-incidents.md`                                                                                                                                                                                                                                                                                                                                                                         |
| Edge errors (502/503/504) but the backend counted none               | _Errors at the edge vs counted by the backend_, _Backend ready_                           | 502/503: no ready backend pod, so the requests never reached it. 504: nginx waited its 10 s for the backend; check p95 and the pool                                                                                                                                                                                                                                                                                                                                                                                              |
| p95 above 250 ms                                                     | _Saturation_, _Pool: requests waiting (busiest pod)_, KEDA's desired replicas             | CPU throttled at the 300m limit, or the pool full (waiting > 0): KEDA adds pods at 10 req/s per pod. If neither, open a slow trace (Drilldown → Traces, `backend-prod`): if every `SELECT` span is slow and the CPU and the pool are fine, the network to the database is slow (chaos stage 2 or our own experiment add exactly that), and each round trip adds its delay                                                                                                                                                        |
| 5xx ratio above 1 %                                                  | _Pool full vs database gone_, traffic by route                                            | Connect failures: the database is gone. Requests without a connection: the pool is full (fails after 2 s by design). Neither: an application error, read the pod's log (`kubectl logs`)                                                                                                                                                                                                                                                                                                                                          |
| Pod restarts above 0                                                 | _Pod restarts per pod (1 h)_, _Saturation_ memory                                         | A chaos kill does not count as a restart (the pod is replaced). A restart is the liveness probe or an OOM kill: `kubectl describe pod` names which                                                                                                                                                                                                                                                                                                                                                                               |
| Two versions under Running version                                   | Deploy annotation, _Ready replicas per component_                                         | A rollout in progress. If it stays for more than a few minutes, the new pods are not getting Ready: the pipeline's deploy job rolls back on its own                                                                                                                                                                                                                                                                                                                                                                              |

### Questions the dashboard answers

Each takes under a minute with the time picker, without `kubectl`:

- **Is the application healthy now?** _Service status_ and its timeline.
- **Was a pod killed in the last 6 hours, and did users notice?** The _Pods replaced_ annotations (the
  timeline shows a pod only if it was missing when the metrics were read), then _Frontend traffic at the
  edge_ for 5xx in the same minutes.
- **Which version runs in production?** _Running version_.
- **How many backend replicas ran yesterday at 14:00?** Set the time range around it and hover _Ready
  replicas per component_ or KEDA's _desired vs current_.
- **Did the last deploy change p95?** Find the deploy annotation and compare _Latency: p95_ before and
  after it.
- **How much error budget is left this week?** The _Budget left_ stats (SLI 3 in minutes of the week's
  50.4).

## Resilience: slow or failing dependencies

The database is the dependency that can be slow or gone. How the backend copes, in short; the reasons and
every value are in [design.md](design.md#database), the limits on database waits:

- **Timeouts.** Every wait has a limit: a request may start database work for 5 s, waits 2 s for a pooled
  connection (`POOL_TIMEOUT_S`), 3 s for a new connection, 2 s for a statement and 1 s for a lock, and a
  connection whose data goes unacknowledged for 3 s is dropped (`tcp_user_timeout`). Each limit ends in a 503
  with `Retry-After`, within about 8 s, below the frontend nginx's 10 s.
- **Bounded retries.** Only reads are tried again (`@retry_read`), when the connection was lost or refused, as
  in a failover: at most 3 tries, with random pauses of up to 0.1 s and then up to 0.2 s (full jitter), and never after the request's deadline.
  A pool timeout, a cancelled statement, a lock timeout and every write are not retried.
- **Connection pool.** At most 10 connections per pod (`DB_POOL_MAX_SIZE`), idle ones kept for 5 minutes; a
  lost connection is given up after 5 s (`POOL_RECONNECT_TIMEOUT_S`). The dashboard shows it in
  _Pool: connections in use (busiest pod) vs maximum_, _Pool: requests waiting (busiest pod)_ and
  _Pool full vs database gone_.
- **Tested:** failovers and a slow or blocked network in staging
  ([Containers and Kubernetes](#containers-and-kubernetes), _Slow or blocked network to the database_) and our
  production experiment below.

**Our chaos experiment, and what we changed because of it.** On 16 December 2026 we delayed the backend's
traffic to the production database by 200 ms for 60 s under 10 req/s (`chaos/db-delay-prod.yaml`, plan and
result in belief-docs `docs/analysis/phase4-chaos.md`). The hypothesis held: no failed request of 2 401, p95
1.24 s in the fault minute and 8.4 ms in the next, both pods Ready, at most 5 of a pod's 10 connections in
use (**T**).

- **In the code: nothing.** The limits above held as designed, so there was nothing to fix.
- **In how we read the dashboard.** The _Latency: p95_ panel takes p95 over 5 minutes, so it still showed
  about 1 s five minutes after the recovery (**T**). To see when a fault ended, query the same p95 over 1
  minute in Explore (the query is in [Reading a run in Grafana](#reading-a-run-in-grafana); replace the
  namespace with `ns-belief-prod` for production) and use the panel for the trend.
- **Changes the course's chaos caused** (two pod kills during a failover took the production database down
  for 23 h 38 min on 9–10 December) are the action items of the postmortem in belief-docs `docs/analysis/phase4-chaos.md`, _Postmortem_: the backend
  starts without a database (!107, !108), the database volumes keep three copies (!104, !115), readiness
  rides out a normal failover (!118) and less WAL is kept (!124).

**The game day, and what changed because of it.** Also on 16 December, a backend pod was killed during a
production deploy under the same load (`chaos/backend-kill-prod.yaml`, the same belief-docs file): no failed
request of 2 401, one pod Ready for about 3 s, the rollout done in 36 s (**T**).

- **In the code: nothing.** Rolling updates, `preStop` and the second replica covered the kill.
- **In the run script:** it now stops when the kill's dry run fails, after the first run's kill failed while
  the script reported it applied.
- **In how we read the dashboard:** the _Traffic_ panel showed about twice the real rate while the rollout ran,
  because old and new pods report for a while at the same time (**P**), so request counts for such a window come
  from k6.

## Update dependencies

Direct dependencies are pinned by hand in two small source files; the
`requirements*.txt` files that pip installs are **generated** lock files and
must not be edited directly:

| Source file           | Generated lock file    | Contents                                                                                              |
| --------------------- | ---------------------- | ----------------------------------------------------------------------------------------------------- |
| `requirements.in`     | `requirements.txt`     | Runtime dependencies (installed in CI and the image)                                                  |
| `requirements-dev.in` | `requirements-dev.txt` | Runtime + dev tools (pytest, httpx, mypy, Ruff, `pytest-cov`, `pre-commit`, `uv`), never in the image |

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
        direction TB
        image["build-image<br/>manual on other branches"] --> scan["scan-image<br/>Trivy, SBOM"]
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

| Stage             | Jobs                                                         | What they do                                                                                                                                                                                        |
| ----------------- | ------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `build`           | `build`                                                      | Installs the dependencies and byte-compiles the application, to catch syntax errors early                                                                                                           |
| `static-analysis` | `lint`, `type-check`, `validate-helm`, `docs-lint`           | Ruff lint and format check; mypy; the chart rendered for both environments and checked with `helm lint --strict`, kubeconform and pluto (rendered manifests kept a week); Prettier and markdownlint |
| `test`            | `unit-tests`, `integration-tests`, `coverage-report`         | Each suite under `coverage run`; `coverage-report` combines both and enforces the 90 % gate on the whole application, and publishes the Cobertura report (the README badge is green from 50 %)      |
| `test`            | `sast`, `secret_detection`, `secrets-scan`                   | GitLab's SAST and secret detection templates, and gitleaks as a blocking check (see [Secrets detection](#secrets-detection))                                                                        |
| `docker`          | `build-image`                                                | Buildah builds the `Dockerfile` and pushes it tagged with the short commit SHA; automatic on `main`, a manual button on other branches                                                              |
| `docker`          | `scan-image`                                                 | Trivy scans the pushed image, keeps a CycloneDX SBOM and a JSON report, and fails on a fixable CRITICAL finding, which blocks the deploy (see [Image scanning and SBOM](#image-scanning-and-sbom))  |
| `log-check`       | `log-scan`                                                   | gitleaks over every job log so far                                                                                                                                                                  |
| `staging`         | `deploy-staging`, `smoke-staging`                            | Helm deploy (`resource_group: kubernetes` keeps deploys one at a time), then `/api/health` on the public address                                                                                    |
| `production`      | `deploy-production`, `smoke-production`                      | A manual button that deploys the same image, then checks production's `/api/health`                                                                                                                 |
| `release`         | `restore-staging`, `rollback-staging`, `rollback-production` | See [Going back to an earlier version](#containers-and-kubernetes)                                                                                                                                  |
| `post-log-check`  | `log-scan-final`                                             | The log scan again, covering the deploy and smoke logs                                                                                                                                              |

No job needs a database: the repositories are tested against mocked connections, so CI runs the same
suite as local development. Python jobs share the `.python` template; jobs that run only on protected
`main` use `.on-main`. Nothing deploys from feature branches or merge-request pipelines.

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

### Image scanning and SBOM

Every image the pipeline builds is scanned before it can be deployed. GitLab's SAST and secret detection
look at our source; the image also holds Debian packages and the Python packages from
`requirements.txt`, and their known vulnerabilities are what `scan-image` finds.

- **Tool: [Trivy](https://trivy.dev).** One open-source binary that scans the OS packages and the
  language packages of an image, writes SBOMs in CycloneDX and SPDX, and needs no server or account.
  GitLab's own container scanning uses Trivy too, but the template pins neither version nor digest and
  hides the commands. The job's image is `aquasec/trivy:0.76.2` pinned by its digest, like the other
  tools in this pipeline; bump the tag and the digest together
  (`https://hub.docker.com/r/aquasec/trivy/tags` lists both).
- **When.** `scan-image` runs right after `build-image` (`needs:`), on the image it just pushed
  (`$CI_REGISTRY_IMAGE:$CI_COMMIT_SHORT_SHA`), so on `main` on every image that can be deployed. The
  deploy stages have no `needs:` and wait for it. On other branches it runs after the `build-image`
  button.
- **What fails the pipeline.** A **CRITICAL** finding that has a fixed version (`--severity CRITICAL
--ignore-unfixed --exit-code 1`). HIGH findings and those without a fix are listed in the job log and
  the report but do not block: there is nothing to upgrade to yet, and blocking on them would stop every
  deploy until Debian ships a fix.
- **The SBOM.** `sbom.cdx.json` (CycloneDX JSON) lists every package in the image with its version and
  licence. It is a job artifact kept 90 days (pipeline → `scan-image` → Job artifacts → Browse) and a
  `cyclonedx` report. Use it to answer "do we ship package X, and which version?" for a running image
  without pulling it: find the image's tag (`kubectl get deploy belief-be -n <namespace>
-o jsonpath='{..image}'`), open that commit's pipeline and search the file, or scan it again later for
  new CVEs with `trivy sbom sbom.cdx.json`.
- **The report.** `trivy-report.json` has every finding of every severity, with the package, the
  installed and the fixed version, for triage.
- **What it found.** On 15 December 2026 (`scan-image` of
  [pipeline #100068](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/100068), image `d7cb766e`,
  Debian 13.8): no CRITICAL finding. 47 HIGH, 61 MEDIUM, 68 LOW and 20 UNKNOWN findings in Debian packages
  (`util-linux` and its libraries, `ncurses`, `libsystemd0`, `libsqlite3-0`, `perl-base`, `login` and others)
  have no fixed version in Debian yet: they are listed, do not block, and go away when a rebuilt base image
  arrives as a Renovate MR. Two LOW ones (`login.defs`, `passwd`) are fixed in Debian already and come with
  the next base image. One HIGH finding has a fix: `setuptools` 70.3.0, CVE-2025-47273, a path traversal in
  `PackageIndex`, fixed in 78.1.1. It is not in `requirements.txt`, so it most likely comes with the base
  image, and the app never downloads packages at run time (**P**). How we would handle it: upgrade it in the
  `Dockerfile` (`pip install --upgrade "setuptools>=78.1.1"`) or remove it from the runtime image, then check
  that `scan-image` no longer lists it. Not done yet.
- **Base image updates.** Renovate pins the `Dockerfile` base image by digest (`pinDigests` in
  `renovate.json`), so a rebuilt base image arrives as its own MR, even when its tag stays the same, and
  `scan-image` checks it there.
- **Triage.** Fix by upgrading: the base image (merge the Renovate MR, or change the tag in the
  `Dockerfile`) for OS packages, or the package in
  `requirements.in` (then `uv pip compile`, see [Update dependencies](#update-dependencies)). A finding
  that does not apply or cannot be fixed yet goes in `.trivyignore`, one ID per line with a comment
  above it: why, who decided and a date to look again. Remove the line once the fix is in.
- **In an incident.** `main` deploys nothing while the scan fails, so a CVE published the same day can
  hold back an urgent fix. Then add the finding to `.trivyignore` with a review date a few days ahead
  and the incident's number, deploy, then fix the dependency or base image and remove the line.
- **Cache.** The job keeps `.trivycache/`, but the shared runners have no shared cache server, so in
  practice each job downloads the vulnerability database again.

## Containers and Kubernetes

The application runs on Kubernetes at <https://belief.kubernetes.devops.cs.ut.ee>, in the namespace
`ns-belief-staging`, and the pipeline deploys it. The frontend image and manifest live in the FE repo.
The former VM deployment is [archived in belief-docs](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/archive/vm-deployment/README.md). The backend and the frontend run two replicas each (the backend
2–5 where autoscaling is on), the database two instances, and the application containers run as non-root
users.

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
                                           |      (each on its own node and Longhorn volume)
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

**Requests and limits (week 14).** Requests are kept low, so every pod, rollout pods included, is scheduled
within the namespace's quota. The CPU limit decides how much a pod carries, because Kubernetes throttles a
container at its limit in every 100 ms period (analysis B, section 2). The memory limit is about 2–3 times
the measured use.

| Container                                        | Requests    | Limits      | Why                                                                                                                                                                            |
| ------------------------------------------------ | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Backend (`backend.resources`)                    | 100m, 128Mi | 300m, 256Mi | About 4.9 ms of CPU per request with the pool, so a 300m pod carries roughly 25–40 req/s before its knee (**P**, analysis B, section 6); 70–95 MiB in use under load (**T**)   |
| PostgreSQL, each instance (`cnpg.resources`)     | 100m, 256Mi | 500m, 512Mi | The primary used at most 0.33 of its 0.5 core in the stepped test without the pool, and 0.049 core at 15 req/s with it (**T**, section 3); its memory was not measured (**P**) |
| Frontend Nginx (FE `helm/belief-fe/values.yaml`) | 50m, 32Mi   | 200m, 128Mi | Not measured on its own (**P**): Nginx serves static files and passes `/api/` on, which costs far less than the backend's work per request                                     |

At five backend pods the limits use 3.4 of the namespace's 4 CPUs (_Autoscaling_ below).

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
what differs (the public origin and the tracing service name). Both override the same defaults: two
replicas, `RollingUpdate`, autoscaling on and the `longhorn` storage class.
`scripts/helm-deploy.sh <staging|prod>` does one deploy:

1. It creates or updates `belief-secrets` and `belief-db-app` from the environment's CI/CD variables with
   `kubectl`, so the password never enters Helm's release history, and passes Helm only a hash of the
   values (`secretChecksum`): a changed password changes the pod template, so the backend restarts.
2. It runs `helm upgrade --install belief-be` with this pipeline's image tag, `--wait --timeout 5m`
   (a normal rollout takes 1–2 minutes; creating a new database cluster needs more, see the script) and
   `--rollback-on-failure`: if the new pods do not become ready in time (crash, failing readiness probe,
   missing image), Helm returns to the previous revision and the job fails.
3. The first deploy into a namespace adopts the objects kubectl created before (`--take-ownership`) and
   runs without `--rollback-on-failure`, because rolling back a failed first install would uninstall the
   release and delete the adopted objects. Later deploys use `--rollback-on-failure` instead. Every
   deploy uses `--force-conflicts`, so Helm takes over fields that kubectl set by hand.
   On a namespace's very first install (production, 3 Dec 2026) the backend pods start before
   CloudNativePG has created the database. They used to exit with `Connection refused` in
   `ensure_schema()` and restart (4 times each, about 90 s) until the primary was up; since 10 December
   2026 they stay up, NotReady, and create the schema once the database answers. `--wait` covers both.
   A later deploy during a database outage always fails and is rolled back: the new pods stay NotReady,
   `--wait` gives up after 5 minutes and `--rollback-on-failure` returns to the previous release. Wait for
   the database before deploying, or run the job again afterwards.

On `main`, `deploy-staging` deploys to `ns-belief-staging` and `smoke-staging` then checks
`/api/health` on the public address. `deploy-production` is a manual button that is offered
only after both passed; it deploys the same image tag to `ns-belief-prod`, without rebuilding it.
`smoke-production` waits for that button (`needs:`) and then checks production's public
`/api/health`, retrying for about a minute. It goes through the FE's Ingress, so on the very first
production deploy, before the FE is deployed there, it fails; retry it after the FE deploy.
Every deploy uses a new tag, so it replaces the backend pod; uploaded images stay on their volume. The
pipeline never applies `k8s/storage/` or `k8s/rbac/`.

**Why Helm (week 13).** We chose Helm over Kustomize because `--wait` with `--rollback-on-failure` gives
the automatic rollback the course asks for without scripts of our own, and every deploy is a numbered
release that `helm rollback` can return to. One chart serves both environments (`values.yaml` with
`values-staging.yaml` or `values-prod.yaml`), and one release holds the backend, the CloudNativePG `Cluster`
and the secrets checksum that restarts the pods after a password change. The cost: Go templates are harder
to read than plain Kustomize overlays.

**Evidence of successful and failed pipeline runs (weeks 13 and 15).** Staging was polled from outside on
`/api/posts` every 5 seconds during the failed deploy.

| Run                                                                                                     | What it shows                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [Pipeline #96337](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96337) (`main`, 3 Dec)     | A successful deploy: Helm revision 19 (image `ca92f710`), `smoke-staging` passed                                                                                                                                                                                   |
| [Pipeline #96348](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96348) (!79, demo)         | A deliberate typo (`minReadySecond`) passes `helm lint`, but [`validate-helm`](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/jobs/330496) fails on kubeconform; the later stages are skipped and the MR cannot be merged                                        |
| [Pipeline #96354](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/96354) (`main`, !80, demo) | A readiness probe on a 404 path: [`deploy-staging`](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/jobs/330552) waited 5 minutes and Helm rolled back to revision 19 (`helm history`: 20 `failed`, 21 `Rollback to 19`); the old pods answered 63 of 63 requests |
| [!81](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/merge_requests/81)'s `main` pipeline             | The next successful deploy, with the probe restored                                                                                                                                                                                                                |
| [Pipeline #99048](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/pipelines/99048) (`main`, 12 Dec)    | The production deploy of `b13b650c`, and the image's scan table and SBOM in [`scan-image`](https://gitlab.cs.ut.ee/devops/teams/belief/BE/-/jobs/346760) (artifact `sbom.cdx.json`)                                                                                |

The pipelines of both repos use a `cicd-serviceaccount` identity, never a personal account. Staging
and production each have their own ServiceAccount, Role and token (`k8s/rbac/belief-cicd-rbac.yaml` in
`ns-belief-staging`, `k8s/rbac/belief-cicd-rbac-prod.yaml` in `ns-belief-prod`), so a staging token
cannot reach production. Both Roles hold the same rules, sized for Helm (week 13):

| Resources                                            | Verbs                                                         | Why                                                                                                                                               |
| ---------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `secrets`                                            | `get`, `list`, `create`, `update`, `patch`, `delete`          | Helm stores each release's history in `sh.helm.release.v1.*` Secrets, lists them, updates and prunes them; the deploy job writes `belief-secrets` |
| `configmaps`, `services`, `deployments`, `ingresses` | `get`, `list`, `watch`, `create`, `update`, `patch`, `delete` | Objects the charts own; Helm deletes what a chart drops and, with `--rollback-on-failure`, what a failed release created                          |
| `replicasets`, `pods`                                | `get`, `list`, `watch`                                        | `--wait` follows the rollout; rollback reads the ReplicaSet history. The pipeline never creates pods                                              |
| `clusters.postgresql.cnpg.io`                        | as for Deployments                                            | The CloudNativePG database                                                                                                                        |
| `poddisruptionbudgets`                               | as for Deployments                                            | The backend's PodDisruptionBudget, rendered only with more than one replica                                                                       |
| `scaledobjects.keda.sh`                              | as for Deployments                                            | KEDA autoscaling of the backend (week 14); KEDA creates the HPA itself                                                                            |

Helm's release storage and rollback need `list` on Secrets and the `delete` verbs; there is no access to
RBAC objects, other namespaces, `exec` or `pods/log` (see the CI access analysis in belief-docs).

The Roles are not applied by the CI pipeline, which deploys only the Helm chart. Apply them once with a
personal account:

```bash
kubectl apply -f k8s/rbac/belief-cicd-rbac.yaml
kubectl apply -f k8s/rbac/belief-cicd-rbac-prod.yaml
```

Then generate a kubeconfig per namespace outside the repo with the
[course's script](https://devops.cs.ut.ee/phase3/week10/#kubernetes-deployment-inside-the-cicd)
(`NAMESPACE=ns-belief-staging`, then `NAMESPACE=ns-belief-prod`), and add these CI/CD variables
(Settings → CI/CD → Variables), all **protected**, with the **environment scope** shown. Only jobs that
declare that environment receive them: `deploy-staging`, `restore-staging` and `rollback-staging` have
`environment: staging`, `deploy-production` and `rollback-production` have `environment: production`,
and the build, test and scan jobs get no cluster credentials at all. Never change a
database password after its cluster exists: the database would no longer accept it.

| Variable                | Type and setting | Scope        | Projects | Value                                                         |
| ----------------------- | ---------------- | ------------ | -------- | ------------------------------------------------------------- |
| `KUBECONFIG`            | File             | `staging`    | BE, FE   | The staging kubeconfig                                        |
| `KUBECONFIG`            | File             | `production` | BE, FE   | The production kubeconfig                                     |
| `K8S_POSTGRES_PASSWORD` | Variable, masked | `staging`    | BE       | The staging database owner's password                         |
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
| `belief-be`              | `/healthz`, every 5 s, up to 2 min                                                            | `/healthz`, every 10 s, 3 misses | `/readyz`, every 5 s, 6 misses, 3 s timeout |
| `cluster-postgresql-<n>` | Set by CloudNativePG: its instance manager answers the startup, liveness and readiness probes |                                  |                                             |
| `belief-fe`              | none (Nginx starts at once)                                                                   | `/healthz` from Nginx            | `/healthz` from Nginx                       |

**How readiness asks the database.** `/readyz` runs `SELECT 1` through the connection pool, as the
requests do, so it reports what they would get. While a primary shuts down it refuses new connections but
keeps answering on the pooled ones, and the pod stays ready. If requests hold every pooled connection,
the check opens one of its own: a busy pod must not leave the Service and push its load onto the other.

**Why 6 misses.** Both backend pods share one database, so a failed check takes both out of the Service
at once, and users get nginx's 502 instead of the backend's own 503 with `Retry-After`. Until
12 December 2026 the limit was 2 misses, about 10 s, and the check opened a connection of its own, so this
happened while the pods still answered 200. Tested in staging that day with `deploy-under-load.js` at
15 req/s (the runs before the change are from 11 and 12 December):

| Event                                           | Before: failed requests         | Now: failed requests                      | Now: missed checks per pod |
| ----------------------------------------------- | ------------------------------- | ----------------------------------------- | -------------------------- |
| Primary restarted in place                      | 147 and 76 of 3 607, all 502    | 0 of 3 606                                | 0 and 0                    |
| Switchover                                      | 60 of 3 592 and 60 of 3 591     | 42 of 3 593, all 503                      | 1 and 1                    |
| Pool exhausted (`posts` locked for 45 s)        | not run                         | 657 of 3 603, all 503                     | 0 and 0                    |
| Database stopped for about 3 min, then returned | API back 28 s after the primary | API back within 9 s of the primary, twice | not counted                |

With 6 misses alone, before the check used the pool, two in-place restarts also failed no request.

- **What 30 s covers:** a switchover, an in-place restart or a normal failover after the primary is killed
  (about 3 s of 503 answers, the failover test in _Containers and Kubernetes_). **Not** a primary whose pod is recreated
  without a switchover (29 s of errors in staging, the last ones 502; 51 s in production), nor a slow
  failover. There the pods still leave the Service and users get 502.
- **A long outage still makes both pods unready**, on purpose: SLI 3 counts minutes with an available
  backend pod, so without the check such an outage would not show there.
- **The price:** a pod that cannot serve but still runs gets requests for about 30 s instead of 10.

The faster return after a long outage comes from the pool: it gives a lost connection up after 5 s
(`POOL_RECONNECT_TIMEOUT_S`) instead of retrying with ever longer pauses for 5 minutes.

Liveness never checks the database, so a database outage takes the backend out of the Service instead of
restarting it. To test it, hibernate the database, which stops every instance and keeps the volumes:

```bash
kubectl port-forward -n ns-belief-staging svc/belief-be 8000:http
curl -i http://localhost:8000/readyz
kubectl annotate clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging cnpg.io/hibernation=on
kubectl get pods -n ns-belief-staging -w
kubectl annotate clusters.postgresql.cnpg.io cluster-postgresql -n ns-belief-staging cnpg.io/hibernation=off --overwrite
```

While the database is down, `/readyz` answers 503 and after about 30 s the backend shows `0/1` Ready, while `/healthz`
stays 200 and the restart count stays the same. It becomes Ready again on its own. A backend pod that
starts while the database is down (a deploy or a node drain during the outage) behaves the same: it
waits NotReady for the database instead of restarting. Tested on staging on 10 December 2026: BE !107
alone still restarted a new pod 5 times during hibernation, because the live feed's listener stopped the
startup when it could not connect; since the follow-up fix both the schema task and the listener retry in
the background. Losing only the
primary is a different case, a failover, described under _Database cluster_ below.

**Persistent storage.** Nothing that must survive a pod being replaced lives in a container or an
`emptyDir`. All volumes are Longhorn PersistentVolumeClaims:

| Data                             | Volume                                     | Size     | Copies                                                                                 |
| -------------------------------- | ------------------------------------------ | -------- | -------------------------------------------------------------------------------------- |
| Users, sessions, posts and votes | `cluster-postgresql-<n>`, one per instance | 1Gi each | `longhorn`, 3 per volume; PostgreSQL also streams to the other instance                |
| Uploaded images                  | `belief-be-uploads-shared` (ReadWriteMany) | 2Gi      | `longhorn`: 3 replicas on different nodes, served over NFS by Longhorn's share-manager |

- **ReadWriteMany for images:** every backend pod mounts the same uploads volume,
  on any node, so a rolling update and a second replica no longer wait for the volume. Longhorn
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

`k8s/oneoff/copy-uploads-to-shared.yaml` is the one-time Job that moved staging's images from the old
`ReadWriteOnce` claim to the shared one on 2 December 2026; production never had the old claim.

To check that uploads survive, create a post with an image, delete the backend pods and wait until they
are Ready again: the image must still load and the claim keeps its age.

```bash
kubectl delete pod -n ns-belief-staging -l app=belief-be
kubectl get pods,pvc -n ns-belief-staging
```

**Graceful shutdown (week 13).** A backend pod that is replaced or evicted finishes its requests instead of
dropping them. Kubernetes removes it from the Service's endpoints and at the same time runs the `preStop`
hook, a 5 s sleep, so new requests go to the other pods; then it sends SIGTERM. The `Dockerfile` starts
Uvicorn in exec form, so Uvicorn itself gets the signal: it stops accepting connections and gives requests
in flight up to 20 s (`--timeout-graceful-shutdown 20`). FastAPI's lifespan then stops the `LISTEN`
listener, closes the WebSockets and closes the connection pool last (`application/belief_application.py`).
5 + 20 s fits the 30 s `terminationGracePeriodSeconds`, so Kubernetes never has to kill the process. Tested
(**T**) by the rolling-update check below (0 failed requests) and by the deploy under load (analysis B,
section 5: no failed request during the backend's rollout). See also the chart's
[README](../helm/belief-be/README.md#graceful-shutdown-and-rollout).

**Rolling-update check.** `scripts/test-rolling-update.sh <public URL>` needs at least two Ready backend
replicas: it runs `kubectl rollout restart`, polls every 250 ms and fails on any answer other than 200.
The frontend run used the same loop with `kubectl rollout restart deployment/belief-fe`. Results in
`ns-belief-staging` on 2 December 2026 (UTC), two replicas each, `RollingUpdate` with `maxSurge: 1` and
`maxUnavailable: 0`:

| Test                                     | Started  | Finished | Requests | Failed requests | Restarts after |
| ---------------------------------------- | -------- | -------- | -------: | --------------: | -------------- |
| Backend `/api/health` (image `bc7ad2d0`) | 21:14:26 | 21:14:55 |       57 |               0 | BE: 0          |
| Backend `/api/posts` (image `bc7ad2d0`)  | 21:15:11 | 21:15:51 |       80 |               0 | BE: 0          |
| Backend `/api/health` (image `e1cfa544`) | 21:53:18 | 21:53:42 |       49 |               0 | BE: 0          |
| Backend `/api/posts` (image `e1cfa544`)  | 21:53:52 | 21:54:23 |       62 |               0 | BE: 0          |
| Frontend `/` (image `d6f0284c`)          | 21:55:37 | 21:55:52 |       43 |               0 | FE: 0          |

No `lock timeout` or `canceling statement` lines appeared in the backend logs. The frontend run overlapped
a backend deploy (Helm revision 16), which does not affect `/`, since Nginx serves it without the
backend. A feed tab stayed open through a backend restart, and a post created in a second tab during it
appeared live; delivery across independent browser sessions was not tested.

**Schema startup locks.** Both repositories' `ensure_schema()` take a shared advisory lock with
`SET LOCAL lock_timeout = '5s'` and first check `pg_indexes` and `information_schema`, so a normal start
runs no DDL. The timeout path is untested: no migration has had to wait for the lock.

**Database cluster.** PostgreSQL runs as a CloudNativePG `Cluster`, `cluster-postgresql`,
created by the chart: a primary and a streaming replica on different nodes (`podAntiAffinityType:
required`), each on its own 1Gi volume. The
name matches the course's `cluster-postgresql-cnpg-policy` NetworkPolicy. The owner password comes from
`K8S_POSTGRES_PASSWORD` through the `belief-db-app` Secret, which the deploy job writes, and the backend
builds `DATABASE_URL` from it. The backend connects to `cluster-postgresql-rw`, a Service that
CloudNativePG keeps pointed at the current primary, so after a failover new connections reach the
promoted replica without any change to the backend.

**Database volumes: `longhorn` instead of `longhorn-single`.** The volumes were first `longhorn-single`
(one Longhorn copy), because PostgreSQL already keeps a second copy on the other instance. That copy
does not help while the other instance is down: a `longhorn-single` volume's only copy lives on one
node's disk. The instance can start on another node and reach that copy over the network (both
production instances did so on 11 December), but not while that node is down, and in the production outage of 9–10 December (belief-docs
incident log, row 7) the course staff advised moving off it. On `longhorn` each volume has three copies
on different nodes and can be attached wherever the instance is scheduled. The storage quota counts
the claim's size, not the copies, so the database still uses 2 of the namespace's 25Gi.

Both environments are on `longhorn` (`values-staging.yaml`, `values-prod.yaml`); production moved on
11 December 2026, after its load tests and before the game day, whose node drains would otherwise meet
the same `longhorn-single` risk. The class only applies to volumes created after the change, so the
existing instances are rebuilt one at a time, the replica first:

1. Deploy the chart with the new class. The Cluster's spec shows it; the existing claims keep theirs.
2. Delete the replica's claim and pod. CloudNativePG creates a new instance with the next number on the
   new class and copies the primary into it (`pg_basebackup`).
3. When it is Ready and streaming, switch the primary over to it by patching `targetPrimary` in the
   Cluster's status, the step `kubectl cnpg promote` takes. This needs `patch` on `clusters/status`; the
   API answers 503 for the length of the switchover. Without that right, deleting the primary's pod
   fails over to the replica instead.
4. Rebuild the old primary, now a replica, as in step 2.

```bash
NS=ns-belief-staging
kubectl auth can-i patch clusters.postgresql.cnpg.io/status -n $NS
kubectl get cluster cluster-postgresql -n $NS -o jsonpath='{.spec.storage}{"\n"}'
kubectl get pods,pvc -n $NS -l cnpg.io/cluster=cluster-postgresql -L cnpg.io/instanceRole

# Step 2 (and 4): <instance> is the replica, for example cluster-postgresql-2
kubectl delete pvc,pod <instance> -n $NS --wait=false

# Step 3: <new instance> is the rebuilt replica
kubectl patch cluster cluster-postgresql -n $NS --subresource=status --type=merge \
  -p '{"status":{"targetPrimary":"<new instance>"}}'
```

_The production move (11 December 2026, UTC)._ The same deploy also added the node rule below, so
CloudNativePG first recreated both pods in a rolling update. It restarts the primary in place, without
a switchover, so the primary was down once for the deploy and once for the switchover:

| Step                                | Time              | Result                                                                                                                                  |
| ----------------------------------- | ----------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| 1. `deploy-production` (`e7231530`) | 18:49:45–18:51:52 | Replica restarted; primary `-2` moved from `do-master1` to `do-worker1`, down 18:50:09–18:51:00 (51 s, 30 s of it attaching its volume) |
| 2. Replica `-1` rebuilt as `-3`     | 18:52:23–18:53:07 | `-3` on `longhorn`, streaming 44 s after the delete                                                                                     |
| 3. Switchover to `-3`               | 18:53:18–18:53:30 | Primary changed at 18:53:21 (`currentPrimaryTimestamp`)                                                                                 |
| 4. Old primary `-2` rebuilt as `-4` | 18:53:37–18:54:21 | `-4` on `longhorn`, streaming                                                                                                           |

All steps ran between the 18:45 and 19:00 chaos kills (every 15 minutes). Rows on both
instances before and after: 3 users, 5 posts, 11 votes, 3 sessions; `smoke-production` passed. Production
had no user traffic in those minutes, so the 51 s outage failed no request. In staging, where the
instances already met the node rule, the same deploy restarted the primary in place for 24 s.

**Updating the primary: switchover.** Since this move the Cluster sets `primaryUpdateMethod:
switchover`: when the Cluster changes, CloudNativePG updates the replica, promotes it, and only then
restarts the old primary as a replica. The default, `restart`, restarts the primary in place, as in the
move above. Both compared in staging (UTC) with `deploy-under-load.js` at 15 req/s and a rolling restart
of the Cluster (`kubectl.kubernetes.io/restartedAt`) about a minute into the run, two runs each:

| Method       | Restart         | Failed requests (k6) | When              | Answer users got                    |
| ------------ | --------------- | -------------------- | ----------------- | ----------------------------------- |
| `switchover` | 11 Dec 21:46:56 | 60 of 3 592 (1.7 %)  | 21:47:18–21:47:23 | 503 with `Retry-After`, the backend |
| `restart`    | 11 Dec 22:01:57 | 147 of 3 607 (4.1 %) | 22:02:36–22:02:46 | 502, nginx                          |
| `restart`    | 12 Dec 12:53:02 | 76 of 3 607 (2.1 %)  | 12:53:41–12:53:46 | 502, nginx                          |
| `switchover` | 12 Dec 12:57:36 | 60 of 3 591 (1.7 %)  | 12:58:00–12:58:04 | 503 with `Retry-After`, the backend |

- **The switchover** failed requests for about 5 s in both runs (**T**). The time before it, about 20 s,
  goes to restarting the replica while the old primary still serves.
- **The restart** failed them for 6 and 10 s (**T**), through `/readyz`. The probe then opened a new
  connection, which PostgreSQL refuses as soon as it starts to shut down, while the pooled ones keep working
  (`smartShutdownTimeout: 10`). After two failed probes both backend pods left the Service although they
  were still answering 200, and nginx had nowhere to send requests. The backend never saw these
  requests, so its metrics do not show them. Since `/readyz` uses the pool and allows 6 misses, an
  in-place restart fails no request (_Health checks and probes_).
- **The difference here is small**, because the annotation restarts PostgreSQL inside its pod. A change to
  the pod itself recreates the pod, which took the primary down for 24 s in staging and 51 s in
  production (the move above).
- **When the pod is recreated, the switchover is clearly better.** Tested in staging on 12 December by
  changing the database's memory limit under the same load, one run each, with the new readiness check:
  `restart` failed 413 of 3 581 requests (11.5 %) over 29 s, 14:10:25–14:10:54; `switchover` failed 38 of
  3 594 (1.1 %) over 3 s, 14:15:41–14:15:44 (**T**).

**Not on the control-plane nodes.** The Cluster also has a required `nodeAffinity` (`cnpg.nodeAffinity`
in `values.yaml`): no node with the `node-role.kubernetes.io/control-plane` label, and none of the
hostnames `do-master1`–`3`, since our role cannot read node labels to check that the label is there. In
the three slow failovers of 11 December (belief-docs incident log, rows 8, 9 and 11) an instance was on a
master. The rule applies when a pod is created: CloudNativePG recreates its pods in a rolling update
when the Cluster changes, and an instance whose volume could not attach elsewhere would stay Pending
until it is rebuilt. Only the database has the rule. The backend and frontend pods may still run on a
master: they have no volume to attach, two replicas each are spread over nodes, and a lost pod is
replaced on any node. A master in trouble costs them one of two pods, as any other node would. If
the masters turn out less reliable in general (we have asked the course staff), the same rule
can go into both charts.

Staging's data was imported once from the old single `belief-db` Deployment (`initdb.import`, compared
row by row with `scripts/compare-databases.sh` before the switch, 3 December 2026); production started
empty.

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
results go into the HA analysis.

Results, polling through the public Ingress (`/api/readyz` and `/api/posts`; staging in UTC+2,
production in UTC). Run 1 is why the chart sets `smartShutdownTimeout: 10`: the default smart shutdown
waits up to 180 s for every client to disconnect, and the backend's `LISTEN` connection never does.

| Run                                                | Primary deleted | New primary    | Requests failing                                           | Data                                 | Backend restarts |
| -------------------------------------------------- | --------------- | -------------- | ---------------------------------------------------------- | ------------------------------------ | ---------------- |
| 1, staging, default `smartShutdownTimeout` (180 s) | 21:34:31        | about 21:37:35 | about 3 min (21:34:33–21:37:40)                            | unchanged                            | 0                |
| 2, staging, `smartShutdownTimeout: 10`             | 22:49:00        | 22:49:13       | 16 s (22:49:01–22:49:16), 15 of 80 polls                   | unchanged                            | 0                |
| 3, staging, with the 503 handler                   | 23:25:03        | 23:25:18       | 16 s (23:25:04–23:25:20), 16 of 96 polls: 7 × 503, 9 × 502 | unchanged                            | 0                |
| 4, **production** (3 Dec)                          | 10:27:49 UTC    | 10:28:02 UTC   | 14 s (10:27:50–10:28:03), 13 of 93 polls: 9 × 503, 4 × 502 | unchanged (2 users, 1 post, 2 votes) | 0                |

The outage hits both backend pods at once, because they share the database, so a second backend
replica does not shorten it. The 502 answers came from `/readyz` taking both pods out of the Service after
2 misses; since 12 December 2026 it takes 6 (_Health checks and probes_). During a failover, database
errors answer 503 with `Retry-After: 5` (`belief_application.py`).

**With the new readiness check** the failover is much shorter for users. Staging, 12 December 2026 (UTC),
the primary deleted while `deploy-under-load.js` sent 15 req/s (**T**). "Abrupt" is
`--grace-period=0 --force`, the way the production chaos schedule kills pods (it sets no grace period):

| Run      | Primary deleted | Requests failing           | Failed requests | Missed checks per pod | Cluster healthy |
| -------- | --------------- | -------------------------- | --------------- | --------------------- | --------------- |
| Abrupt   | 15:12:03        | 15:12:06–15:12:09, all 503 | 33 of 3 593     | 1 and 1               | 15:12:42        |
| Abrupt   | 15:17:07        | 15:17:11–15:17:13, all 503 | 18 of 3 596     | 1 and 0               | 15:18:00        |
| Graceful | 15:22:09        | 15:22:22–15:22:25, all 503 | 35 of 3 596     | 1 and 1               | 15:23:17        |

Both backend pods stayed in the Service in every run, and nginx answered no 502. In the graceful run
requests kept working for about 13 s after the delete, on the pooled connections, while PostgreSQL shut
down. The comparison with the runs above is not exact: those polled `/api/readyz` as well, which fails as
soon as new connections are refused. A failover can still be slow: production had several of 2–16 minutes
on 11 and 12 December (belief-docs incident log, rows 8, 9 and 12–15). The abrupt run of 13 December
below was one too.

**The live feed's reconnect pause, and a slow failover.** Staging, 13 December 2026 (UTC), no load, the
feed open in a browser in the abrupt run (**T**). The pause before a new `LISTEN` doubles from 1 s to 5 s,
shortened at random by up to half (`post_event_bus.py`):

|                                             | Graceful                          | Abrupt                                     |
| ------------------------------------------- | --------------------------------- | ------------------------------------------ |
| Primary deleted                             | 21:06:27.8                        | 21:10:36.4                                 |
| `LISTEN` connections lost                   | 21:06:38.8                        | 21:10:39.3                                 |
| New primary accepts connections             | 21:06:40.0                        | 21:15:40.3, **5 min 4 s after the delete** |
| `LISTEN` back, per pod                      | 21:06:44.3 and 45.0               | 21:15:46.4 and 47.3                        |
| Failed tries per pod, the lost one included | 3 and 3                           | 82 and 84                                  |
| First three pauses, per pod                 | 0.7, 1.2, 3.6 s; 0.8, 1.5, 4.0 s  | 0.7, 1.7, 3.3 s; 0.6, 1.5, 3.1 s           |
| Later pauses                                | none                              | 2.5–5.0 s, 3.8 s on average                |
| Backend pods                                | 1 missed check each, stayed Ready | NotReady after about 30 s, 0 restarts      |

- **The pause works as designed:** it grows, stays under 5 s, and the two pods came back 0.8 and 0.9 s
  apart. The times include the connection attempt itself.
- **What it costs:** the feed was back 4–7 s after the new primary accepted connections. Part of that is
  the Service still pointing at the old primary: a try 1.1 s after the promotion still failed.
- **The browser recovers on its own:** its WebSocket closed at 21:15:47.0, reopened at 21:15:48.2 and
  the page loaded the posts again at once (`GET /api/posts`, 200). No post was written during the outage,
  so a missed event was not tried.
- The row counts (222 users, 1 772 posts) were the same after both runs.

**Why the abrupt failover took 5 minutes.** CloudNativePG promotes the replica only after the replica's
WAL receiver has let go of the old primary; until then `status.targetPrimary` is `pending` and the phase
is `Failing over`. A pod killed without a grace period may never close its connections. Then
`wal_receiver_timeout` (5 s, CloudNativePG's value) should end them, but it did not:

- The replica still showed `streaming` more than 4 minutes after the kill, with unacknowledged data on
  the socket (**T**).
- Meanwhile its configuration was reloaded (`SIGHUP`) about 460 times, half of them within 0.2 s of the
  one before (**T**). Every reload starts the receiver's 5 s again (`WalReceiverMain` in PostgreSQL 18's
  `walreceiver.c`). The likely source of the reloads is the operator, which kept rewriting the Cluster's
  status while it waited (**P**).
- The first gap between reloads longer than 5 s was 21:15:33.5–21:15:39.2. In it, at 21:15:38.5,
  PostgreSQL logged `terminating walreceiver due to timeout`, and the promotion followed 1.3 s later
  (**T**).

So the length of such a failover is a matter of chance: it ends at the first quiet 5 s. The upper limit is
TCP itself, which gives up after 15 retransmissions, about 15 minutes (**P**). That fits the 2–16 minutes
in production, but nobody looked at the replica during those (**P**). The two abrupt runs of 12 December
did not hit it: they failed over in seconds.

If it happens again, look at the replica before anything else. The `kubectl exec` commands here and below
need `pods/exec`: our own accounts have it in staging and production (checked 15 December 2026), the
pipeline's service account does not.

```bash
kubectl get clusters.postgresql.cnpg.io cluster-postgresql -n <namespace> \
  -o jsonpath='{.status.phase} {.status.targetPrimary}{"\n"}'
kubectl exec -n <namespace> <replica> -c postgres -- \
  psql -c "select pid, status, last_msg_receipt_time from pg_stat_wal_receiver"
```

`pending` together with `streaming` and an old `last_msg_receipt_time` is this case. Ending only that
process, `select pg_terminate_backend(<pid>)` on the replica, should let the promotion go on (**P**: here
the timeout came first). Two possible fixes:

- A shorter `wal_receiver_timeout` in our Cluster: this run had a 2 s gap within 5 s of the kill. Tried with
  2 s in staging the same evening, **without an answer**: in five abrupt kills the receiver noticed the lost
  connection at once and the new primary accepted connections after 3.6–9.1 s, so the timeout was never
  needed. The chart does not set it.
- A newer operator, which sets `tcp_user_timeout` to 5 s on this connection (`STANDBY_TCP_USER_TIMEOUT`).
  The course's operator is 1.22.1 and is not ours to change.

The operator's own fixes point the same way (**P**). CloudNativePG 1.22.4 stopped reloading PostgreSQL when
nothing changed ([#4531](https://github.com/cloudnative-pg/cloudnative-pg/pull/4531)), which is the reload
storm above, and 1.29.3 and 1.30.1 fixed a failover that stalls or reverts
([#11336](https://github.com/cloudnative-pg/cloudnative-pg/pull/11336)). Both are newer than the course's
1.22.1, so updating the operator is up to the course staff. belief-docs `docs/analysis/phase4-incidents.md`,
_Causes_, has the production side.

**Failovers in quick succession fill the volume.** The sixth abrupt kill in six minutes took staging's
database down for about 12 minutes, 21:41–21:53 UTC on 13 December (**T**). The replica could not be
promoted: PostgreSQL stopped with `No space left on device` each time it started the new timeline, and the
pod ended in `CrashLoopBackOff`. This does not heal by itself.

- **Why:** almost the whole 1Gi volume was WAL. CloudNativePG's default `wal_keep_size` is 512 MB, and it
  counts segment numbers: each failover starts a new timeline with its own copies of the same segments.
- **Production was close:** the same evening both volumes were 89 % full, 817 MB of it WAL from 15–16
  timelines, with 111 MB free (**T**).
- **Fix:** the chart sets `wal_keep_size` to 128 MB (`cnpg.walKeepSize`). In staging the same value, set by
  hand and followed by a `CHECKPOINT` on each instance, took the volumes from about 86 % to 39–41 % without
  a restart (**T**). In production the old WAL should go at the next regular checkpoints (**P**). The
  replica's replication slot still keeps the WAL it needs.
- **If it happens anyway:** make room on the replica that fails to start. Its old `.partial` files in
  `pgdata/pg_wal` are not read in recovery; copy them out, compare the checksums and only then delete them.
  That freed 128 MB here, the replica was promoted on its next start, and the row counts were unchanged.
  Delete nothing else in `pg_wal`, and neither the Cluster nor a PVC.
- **Not covered:** a replica that stays down for long. Its replication slot keeps every WAL file it has not
  received, without a limit, so a day like 9–10 December (incident log, row 7) can still fill 1Gi (**P**).
  `max_slot_wal_keep_size` would cap that, at the cost of cloning such a replica again. A larger volume
  would help with both cases; it cannot be made smaller again.

Check the volumes before a planned series of kills:

```bash
kubectl exec -n <namespace> <instance> -c postgres -- df -h /var/lib/postgresql/data
```

**Slow or blocked network to the database.** Staging, 12 and 13 December 2026 (UTC), `deploy-under-load.js`
at 15 req/s for 4 minutes, with the backend's traffic to the database delayed or dropped for about 90 s of
it (**T**):

| Network                    | From–to                  | Failed requests                                | Slowest answer | Backend pods                   |
| -------------------------- | ------------------------ | ---------------------------------------------- | -------------- | ------------------------------ |
| 200 ms more per round trip | 12 Dec 17:15:41–17:17:12 | 1 of 3 111 (503)                               | 5.8 s          | both stayed Ready              |
| 3 s more per round trip    | 12 Dec 17:20:07–17:21:38 | 1 108 of 3 348: 171 × 503, 60 × 504, 877 × 502 | 10.0 s         | both NotReady after about 30 s |
| All packets dropped        | 13 Dec 16:51:16–16:52:47 | 1 344 of 3 581: 372 × 503, 972 × 502           | 3.4 s          | both NotReady after about 30 s |

- At 200 ms the site is far over its 250 ms objective (p95 of the post list: 3.4 s over the whole run) but
  works. k6 reached its 30 virtual users and skipped 495 requests, so real traffic at this rate could do
  worse.
- At 3 s no request succeeded. The 504 answers are requests that outlasted nginx's 10 s (why:
  [design.md](design.md), the limits on database waits). `http_requests_total` counted them as 5xx: 231
  errors, the 171 and the 60.
- With packets dropped the limits work as designed: no 504. `tcp_user_timeout` failed a query on an open
  connection after 3.4 s, and new connections failed at their 3 s limit. In a check without load, an open
  connection without that setting hung for 26.8 s, until the network was back.
- The 502 answers came once both pods had left the Service. In both outages requests worked again within
  about 5 s of the network being back, with no restart.

The packets were dropped by a temporary NetworkPolicy that allowed the backend's egress to everything but
the database pods; here it cuts open connections too. The delay came from a temporary TCP proxy between
the backend and the database, since Chaos Mesh acts only on namespaces annotated
`chaos-mesh.org/inject: enabled`, which staging is not, and our role cannot change that.

The `Cluster` carries `helm.sh/resource-policy: keep`: Helm never deletes it, not on a rollback, not on
uninstall and not if the chart stops rendering it, because CloudNativePG would delete the instances'
volumes with it. Removing the database is a deliberate `kubectl delete`.

The cluster has no VolumeSnapshot API and the course's MinIO cannot run, so CloudNativePG has nowhere
to send backups yet: losing both instances' volumes or the namespace still loses the data.

**Node failure and node drain (week 14).** Both environments run two backend pods, two frontend pods and
two database instances:

| Component | Spread over nodes                                                                   | Disruption budget                                      |
| --------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------ |
| Backend   | `topologySpreadConstraints`, `maxSkew: 1` per node, `DoNotSchedule`                 | `belief-be`, `minAvailable: 1`                         |
| Frontend  | The same constraint, in the frontend's chart                                        | `belief-fe`, `minAvailable: 1`                         |
| Database  | Required pod anti-affinity: the two instances never share a node; never on a master | `cluster-postgresql-primary`, created by CloudNativePG |

The spread is `DoNotSchedule`, a rule rather than a preference: no two replicas share a node while
another usable node is free. A pod that cannot be placed stays Pending; in a rollout that means the old
pods keep serving (`maxUnavailable: 0`) and Helm rolls back after 5 minutes. With five replicas at most
and more nodes than that, this does not happen in practice. `nodeTaintsPolicy: Honor` leaves out nodes
our pods cannot run on, and `matchLabelKeys: pod-template-hash` makes each rollout spread its own pods.

Budgets on 16 December 2026, 21:10 UTC, the same in `ns-belief-staging` and `ns-belief-prod`
(`kubectl get pdb`):

| Budget                       | Healthy pods | Must stay healthy | Allowed disruptions |
| ---------------------------- | ------------ | ----------------- | ------------------- |
| `belief-be`                  | 2            | 1                 | 1                   |
| `belief-fe`                  | 2            | 1                 | 1                   |
| `cluster-postgresql-primary` | 1            | 1                 | 0                   |

In both namespaces the two backend pods, the two frontend pods and the two database instances were each
on two different nodes.

- **Unready pods can always be evicted.** The backend's budget sets
  `unhealthyPodEvictionPolicy: AlwaysAllow` (the frontend's the same, in its chart). With the default,
  `IfHealthyBudget`, a running but unready pod may be evicted only while the _Ready_ pods still meet the
  budget. `/readyz` checks the database, so a database outage longer than about 30 s makes both backend pods unready: 0
  Ready pods are fewer than 1, and every eviction, so every node drain, would wait until the database is
  back, although the pods take no traffic. This does not apply to the database's budget, which
  CloudNativePG creates with the default policy: a primary that is running but not Ready can still hold
  up its node's drain.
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
kubectl get pdb -n ns-belief-staging \
  -o custom-columns=NAME:.metadata.name,ALLOWED:.status.disruptionsAllowed,POLICY:.spec.unhealthyPodEvictionPolicy
kubectl get pods -n ns-belief-staging -o wide
```

What we expect when a node goes away. Team accounts may not list or drain nodes, and evicting a pod is
refused too, even as a dry run (`kubectl auth can-i create pods/eviction` answers `yes`, but the
eviction API returns 403; 10 December 2026). So these rows are predictions until the course's chaos
stage 2 (week 15). One has happened since: on 12 December 2026 the control-plane node `do-master3` was
lost with one backend pod on it. The other pod stayed Ready and the replacement was created 5 minutes
later, as the _Node fails_ row says (belief-docs, `phase4-incidents.md`, row 17). The 5 minutes are
Kubernetes' default `tolerationSeconds: 300` for a lost node; the chart does not set it. The row's
database column is still a prediction:

| Event                     | Backend and frontend                                                                                                                       | Database                                                                                                                                                                   | Status    |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- |
| Node drained              | One pod is evicted while the other serves; `preStop` and graceful shutdown finish its requests, and the replacement starts on another node | Replica node: it is evicted. Primary node: switchover first, with a short interruption of writes                                                                           | Predicted |
| Node fails                | The other pod serves once the node is marked not ready; requests routed there before that fail. The lost pod is replaced after about 5 min | Primary node: the replica is promoted. The lost instance's `longhorn` volume attaches on another node, so the instance can be recreated there (**P** until a node is lost) | Partly    |
| Primary database pod lost | No restarts; requests that need the database fail for the length of the failover                                                           | The replica is promoted; 14–16 s of failed requests in the week 13 tests                                                                                                   | Tested    |

Uploads are a `ReadWriteMany` Longhorn volume, served over NFS by one Longhorn pod. Losing or draining
the node it runs on would interrupt reading and writing images until Longhorn has restarted it elsewhere
(predicted). Posts without images do not depend on it.

**Sessions.** Sessions use the database as a shared store, the second of the three approaches in the
week 11 lecture. Logging in or registering creates a random 256-bit token. The browser keeps it in an
`HttpOnly`, `SameSite=Lax`, `Secure` cookie for 14 days, and `user_sessions` in PostgreSQL keeps only its
SHA-256 digest with an expiry ([design.md](design.md#database)). Every request looks the digest up in the
database, so no backend process holds sessions in memory.

| Event                                      | What happens to logins                                | Status                                                        |
| ------------------------------------------ | ----------------------------------------------------- | ------------------------------------------------------------- |
| Backend pod replaced (deploy, crash)       | Kept: they are in the database                        | Tested                                                        |
| Database pod replaced                      | Kept: the table is on the instances' volumes          | Tested                                                        |
| Database primary lost                      | Kept: the replica has the table and takes over        | Tested (failover runs above)                                  |
| Database down                              | Nobody can log in or stay logged in; `/readyz` is 503 | Tested                                                        |
| Two or more backend replicas               | Kept: every replica reads the same table              | Predicted (every request reads the session from the database) |
| Both database volumes or namespace deleted | Everyone is logged out, with all other data           | Predicted                                                     |

Live updates do not depend on one pod either: a change to a post goes through PostgreSQL `NOTIFY`, and
every backend replica `LISTEN`s and forwards it to its own WebSocket clients
(`adapter/db/beliefdb/posts/post_event_bus.py`, `adapter/web/belief/posts/posts_realtime.py`). After a
lost connection the listener reconnects and tells its clients to reload. Delivery across two pods is
likely but not proven: no test pinned each browser to a known pod.

**Autoscaling (on in staging and production).** The chart can scale the backend between 2 and 5 replicas with
[KEDA](https://keda.sh), installed centrally in the cluster. With `autoscaling.enabled: true` in an
environment's values file it renders a `ScaledObject`; KEDA then creates and owns the
HorizontalPodAutoscaler, so there is no HPA in the chart.

- **Metric:** the backend's own request rate per namespace, without the probes, as the requests counted
  in the last minute divided by 60:
  `sum(increase(http_requests_total{namespace="<namespace>", route!~"/healthz|/readyz|/health"}[1m])) / 60`.
  Traefik's metric, the course's example, sees only the frontend here, because API requests reach the
  backend through the frontend's Nginx, and it also counts page loads and images.
- **Why `increase`, not `rate`:** both environments use `increase` since 11 December 2026 (staging
  16:48, production 16:56 UTC); before that the query was `sum(rate(...[1m]))`. VictoriaMetrics computes
  `rate` from the samples left in the window,
  so a pod replaced in a rollout keeps reporting its last rate for up to a minute while the new pods
  report the same traffic. In the production deploy under load on 11 December, `rate` read 21–28 req/s
  for k6's 15 and KEDA added a third pod; `increase / 60` reads at most 17 on the same data. During the
  production spike both queries match until the new pods arrive, so the scale-out is as fast as before
  (analysis B, sections 4 and 5). Checked on staging after the change (11 December, 16:49–16:53 UTC):
  `deploy-under-load.js` at 15 req/s with a `kubectl rollout restart` at 16:50:17. On the same data `rate`
  read up to 28.1 req/s and `increase / 60` at most 15.9; the HPA stayed at 2 pods, and 0 of 3 607
  requests failed (p95 13 ms).
- **Target:** 10 req/s per replica. A 300m replica uses about 4.9 ms of CPU per request and carries
  roughly 25–40 req/s before its knee (analysis B, section 6); scaling at 10 leaves time for the metric
  and a new pod.
- **Query URL:** `autoscaling.serverAddress`, from Grafana's _Team endpoints (metrics, traces, KEDA)_
  dashboard, reachable only by KEDA. With no requests the query returns nothing, which KEDA counts as 0.
- **Quota:** five 300m backend pods plus one rollout pod use 1.8 CPU, 3.4 of the namespace's 4 with the
  database (1.0) and the frontend (0.4, plus 0.2 while it rolls out).
- **Replica count in the chart:** while autoscaling is on, the Deployment keeps `replicas` with the live
  count (Helm's `lookup`), never below the minimum, so a deploy does not drop to 1 replica until KEDA
  reacts. A rollback restores the older revision's count, and KEDA corrects it within seconds.
- **Only the backend** scales; the PodDisruptionBudget stays `minAvailable: 1`. The frontend's Nginx serves
  static files and passes the API on, which is cheap, so its two replicas stay far below their 200m limit
  (**P**, not measured under load). The database is one primary that takes every write, so more instances
  would add replicas, not capacity for writes. The CI Roles allow `scaledobjects`.

```bash
kubectl get scaledobject,hpa -n ns-belief-staging -w
```

**Tested on staging (9 December 2026).** A spike from 5 to 45 req/s scaled 2 → 5 → 2 with 0 errors and a
p95 of 9 ms: the third pod was Ready 83 s after the spike began, and the extra pods went about 6 minutes
after it ended (the one-minute rate, then the HPA's 300 s stabilization window). Details are in
analysis B, section 4. Each pod holds at most 11 database connections (a pool of 2–10 plus `LISTEN`), so
six pods stay under PostgreSQL's 100.

**Tested in production (11 December 2026).** Autoscaling reached production with the deploy of
`c92d60aa`. The same spike scaled 2 → 5 → 2 with 0 failed requests of 7 600 and a p95 of 8 ms: KEDA
added pods at 71, 86 and 101 s after the spike began, as on staging, and removed them about 6 minutes
after it ended. Two pods would have carried the spike: the busiest used about 0.1 of its 0.3 cores, and
the pool never had a request waiting. The deploys under load (15 req/s during the rollout) failed no
request: 0 of 3 601 for the frontend, and 0 during the backend's rollout; the 25 failed requests in the
backend's run came from a chaos kill of the database primary two minutes later. That run also showed
the `rate` overshoot that the `increase` query fixes (above). Details are in analysis B, sections 4 and 5.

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

**The Helm chart.** `helm/belief-be/` holds the backend's ConfigMap, Deployment, Service and
PodDisruptionBudget, the KEDA `ScaledObject` and the CloudNativePG `Cluster`; see its
[README](../helm/belief-be/README.md). Deploys go through the pipeline. To inspect what it would deploy, render it locally (Helm 4); the `belief-db-app` and `belief-secrets`
Secrets are not part of it. A new password must need no URL encoding, such as the output of
`openssl rand -hex 24`.

```bash
helm template belief-be helm/belief-be -f helm/belief-be/values-staging.yaml --set image.tag=test
helm history belief-be -n ns-belief-staging
kubectl get pods -n ns-belief-staging
```

If the backend starts before PostgreSQL is ready, it stays NotReady until the database answers, then
creates its tables and becomes Ready. Things to know:

- **`SESSION_COOKIE_SECURE` is `true`**, so `/auth/*` answers 403 through a plain HTTP port-forward. Test
  sign-in on the public HTTPS address.
- **Storage** is described under Persistent storage above. The backend creates its tables at startup,
  behind an advisory lock so pods starting together take turns ([design.md](design.md#database)).
- **PostgreSQL runs in the cluster** as the CloudNativePG `Cluster` `cluster-postgresql` (the chart's
  `cnpg-cluster.yaml`), with two instances. The user and database name come from `database` in the
  values, and the password from the `belief-db-app` Secret; see _Database cluster_ above.
- **Metrics** are served on `:9464` on all pod interfaces (`METRICS_HOST: 0.0.0.0`) and scraped by the
  course's VictoriaMetrics agent, which finds the pod by its `agent.victoriametrics.io/*` annotations
  (team `belife`). The port is on the ClusterIP Service for checking by hand; the Ingress never routes to
  it:

  ```bash
  kubectl port-forward -n ns-belief-staging svc/belief-be 9464:9464
  curl -s localhost:9464/metrics | grep -E '^(belief_|http_request)'
  ```

  `up{namespace="ns-belief-staging"}` is 1 in Grafana Explore once the target is scraped. The boards are
  the [BELIEF application board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-phase3/belief-application-health-ns-belief-staging?orgId=62)
  (its panels and queries are in the shared
  [deployment guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#metrics-and-monitoring))
  and the [BELIEF production board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-prod/belief-slos-golden-signals-ha-ns-belief-prod?orgId=62):
  the SLIs of [phase4-slo.md](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/analysis/phase4-slo.md),
  the golden signals, ready replicas, restarts and CloudNativePG health, for production or staging
  through its `ns` variable (JSON in belief-docs `docs/analysis/grafana/`). CloudNativePG metrics
  are scraped twice, so its database panels filter on `job="pods"`.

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
# Staging for the autoscaler, production for the analysis. Run it in the cluster (below).
docker run --rm -i -v "$PWD/loadtest:/loadtest" grafana/k6 run /loadtest/spike.js
```

On Windows, use PowerShell with `${PWD}` in place of `$PWD`; Git Bash needs `MSYS_NO_PATHCONV=1` in front.

- **Traffic:** one request per iteration, so the arrival rate is the request rate. 80 % list the posts, 18 %
  vote, 2 % create a text post. The list is paged: without `limit` it returns 20 posts, so it does not grow as the test adds posts.
- **Production is read-only:** against the production hostname (or with `-e READ_ONLY=1` anywhere) the
  scripts only list the posts, which is public: no accounts, posts or votes are created.
- **Accounts:** outside read-only mode each run registers its own `k6_<run>_<n>` accounts with a random
  password that is never stored. The accounts and the posts titled `k6 load test …` stay in the database;
  the API cannot delete them, and on staging that does no harm.
- **Objective:** both scripts check the service level objective: the 95th percentile of listing and
  voting under 250 ms, and under 1 % failed requests. The latency is measured on those named requests, so
  the account registrations in setup (password hashing) do not count.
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
  the served rate on the board, not the 45 the script asks for; KEDA scales on the served rate. From a
  laptop the laptop's own connection was the limit (7 December), which is why the spike and the
  production runs go in the cluster.
- **Scale-in comes later:** the HPA waits 300 seconds (its scale-down stabilization window) after the
  rate falls before it removes pods, so the replicas go back to 2 a few minutes after the test ends.
  `kubectl get -w` watches one resource type only; to see the autoscaler and the pods together with a
  time stamp, in PowerShell:

  ```powershell
  & { while ($true) { "--- $(Get-Date -Format 'HH:mm:ss')"; kubectl get hpa,pods -n ns-belief-staging --no-headers; Start-Sleep 5 } } | Tee-Object spike-watch.txt
  ```

- **Chaos experiment:** `chaos.js` only reads the post list, at 10 requests per second for 4 minutes, and its
  summary shows each minute on its own (before, fault, recovery, after). The fault itself,
  `chaos/db-delay-prod.yaml`, is applied by hand one minute into the run. It slows the **production** database
  connections for 60 seconds, so follow the plan, the roles and the abort condition in belief-docs,
  `docs/analysis/phase4-chaos.md`. No pipeline applies `chaos/`.
- **Game day:** the same script with `chaos/backend-kill-prod.yaml`, which kills one old backend pod while a
  production deploy runs. Fill in the pod hash before the deploy starts, with the commands at the top of the
  manifest; the timeline is in the same belief-docs file.
- **No deploy from these folders:** a merge that changes only `chaos/`, `loadtest/` or Markdown gets a docs-only
  pipeline, without a build or a `deploy-production` button. To deploy, use the newest `main` pipeline that
  has the button, or _Run pipeline_ on `main`, which always runs in full.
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
in Grafana shows the queries below on one screen, with a switch between staging and production (JSON in
belief-docs `docs/analysis/grafana/phase4-loadtest-dashboard.json`). Its request rate uses
`sum(rate(...[1m]))` rather than KEDA's `increase / 60`: the same rate, except for up to a minute after a
pod is replaced (_Autoscaling_ above). To try a single query, use Explore instead.

In Grafana's Explore view with the `victoriametrics` data source, set the time range to the start and end
that k6 printed. Replace the namespace for production. The probes are left out everywhere, as in KEDA's
query. The latency comes from the backend's own histogram (buckets 50, 75, 100, 250 ms and up), so it is
coarser than k6's figure and leaves out the network and the frontend's proxy.

- Request rate, as KEDA sees it:

  ```promql
  sum(increase(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[1m])) / 60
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

Over a whole run the per-pod rate is the one to trust: a single one-minute window can show all requests
on one pod. If the split stays uneven, one pod reaches its limit first and the average hides it.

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

### Pods evicted or refused for disk pressure

A node short of disk evicts pods (`low on resource: ephemeral-storage`) or refuses them (`DiskPressure`);
a rollout continues once the pods land on other nodes, and the old pods keep serving
(`maxUnavailable: 0`). The evicted pod records stay until deleted:

```bash
kubectl delete pods -n ns-belief-staging --field-selector=status.phase=Failed
```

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
