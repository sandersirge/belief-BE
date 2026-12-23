# BELIEF — Backend (BE)

[![GitLab CI on main: passed](https://img.shields.io/badge/GitLab%20CI%20on%20main-passed-brightgreen?logo=gitlab)](https://github.com/sandersirge/belief-BE)
[![coverage: 95%](https://img.shields.io/badge/coverage-95%25-brightgreen)](https://github.com/sandersirge/belief-BE)
[![mirrored from GitLab](https://img.shields.io/badge/mirrored%20from-gitlab.cs.ut.ee-FC6D26?logo=gitlab)](https://github.com/sandersirge/belief-BE)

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
- **Database:** PostgreSQL (users, sessions, posts, votes) — schema and rationale in [design.md](docs/design.md#database).
- **Metrics:** OpenTelemetry SDK with the Prometheus exporter, served at `/metrics` on port 9464, separate from the app port (loopback only locally, scraped by VictoriaMetrics on Kubernetes) — catalogue in [design.md](docs/design.md#metrics), dashboard on the [BELIEF Grafana board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-phase3/belief-application-health-ns-belief-staging?orgId=62).
- **Traces:** OpenTelemetry SDK, one trace per request (FastAPI) with every PostgreSQL query as a child span and a custom `cast-vote` span, sent over OTLP/HTTP to VictoriaTraces as `backend-staging` / `backend-prod` — see [dev.md](docs/dev.md#view-traces).
- **Repo structure:** Multi-repo — this repository contains the backend only.
  - Frontend: `belief-FE`
  - Shared/cross-repo docs: `belief-docs`
  - Infra: Kubernetes, at <https://belief.kubernetes.devops.cs.ut.ee>; see [dev.md](docs/dev.md#containers-and-kubernetes)

## Local Environment

- **IDE:** PyCharm

### Getting Started

Prerequisites: Python 3.14, Git, and a running PostgreSQL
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

```text
http://127.0.0.1:8000/health
```

should see `{"status":"ok"}`.

**Debugging the deployed backend through `kubectl port-forward`?** Its session cookie is `Secure`, so
every `/auth/*` request answers **403** over the plain-HTTP port-forward, whatever you are debugging. That
is expected: test sign-in on <https://belief.kubernetes.devops.cs.ut.ee>, and use the port-forward for
`/healthz`, `/readyz`, the public `/posts` and `/metrics`
(see [dev.md](docs/dev.md#containers-and-kubernetes)).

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

| File                                  | Purpose                                                                                           |
| ------------------------------------- | ------------------------------------------------------------------------------------------------- |
| [README.md](README.md)                | Project overview, quick start, BE branch-name examples, and status.                               |
| [design.md](docs/design.md)           | BE architecture and implementation ownership, API pointers, stack versions, and extension points. |
| [dev.md](docs/dev.md)                 | Local setup and commands, tests, CI, Kubernetes, and troubleshooting.                             |
| [conventions.md](docs/conventions.md) | Normative BE code, architecture-boundary, data-safety, and test conventions.                      |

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

AI was used throughout this repository, by every team member, always with a
person reviewing, running and testing the result before it was committed.

**Tools.**

| Who                 | Tool                                                                                                                          |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Sander Sirge        | Claude (Anthropic); from October 2026 Claude Code (Claude Opus 5.5); from December 2026 also GitHub Copilot (Claude Opus 5.5) |
| Ralf Andreas Vendel | GitHub Copilot in auto mode (GPT-6)                                                                                           |
| Georg Lumila        | GitHub Copilot in auto mode (GPT-6)                                                                                           |
| Renovate bot        | No AI: automated dependency-update merge requests                                                                             |

**Per area.** "Generated" means the AI wrote the first version from the
developer's specification; "assisted" means the developer wrote the change
with AI suggestions and help.

| Area                                        | Main files                                                                                                        | People (from Git history)    | AI use                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Scaffold, dependencies, tooling             | `pyproject.toml`, `requirements*.in/.txt`, `.pre-commit-config.yaml`                                              | Sander                       | Generated with Claude; gitleaks hook written with Claude Code                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| CI/CD pipeline                              | `.gitlab-ci.yml`                                                                                                  | Sander, Ralf                 | Generated with Claude; Ralf's first pipeline and test setup assisted by Copilot; `secrets-scan`, deploy timestamps and the week 13 Helm validation and deploy jobs (`scripts/*helm*`, `install-deploy-tools.sh`, `compare-databases.sh`) written with Claude Code; Sander's December deploy fixes (CloudNativePG import timeout, Helm field-ownership cleanup in `helm-deploy.sh`) and `smoke-production`, the stage layout shared with FE, `docs-lint` and the docs-only pipelines written with GitHub Copilot                                                                                                                                                          |
| Hexagonal structure, composition root       | `main.py`, `application/belief_application.py`, `application/composition.py`                                      | Sander, later Ralf and Georg | Generated with Claude; later teammate changes assisted by Copilot; Sander's 503 handler for database outages written with GitHub Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Health check and smoke test                 | `core/belief/health/`, `adapter/web/belief/health/`, `tests/smoke/`                                               | Sander, Ralf                 | Generated with Claude; Ralf's `/healthz` and `/readyz` (week 11) written with Claude                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Posts: create, list, title and image        | `core/belief/posts/`, `adapter/db/belief/posts/`, `posts_controller.py`, `posts_repository.py`                    | Ralf, Sander                 | Ralf's endpoints and title/image work assisted by Copilot; Sander's restructure and validation generated with Claude                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Voting (toggle, switch, one per user)       | `upvote/downvote_post_usecase.py`, `posts_repository.py`                                                          | Georg, Sander, Ralf          | Georg's and Ralf's changes assisted by Copilot; Sander's with Claude                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Accounts, sessions, password change         | `core/belief/auth/`, `adapter/db/belief/auth/`, `adapter/web/belief/auth/`, `application/security.py`             | Ralf                         | Assisted by Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Private posts and image access              | `update_post_privacy_usecase.py`, `view_post_image_usecase.py` and adapters                                       | Ralf, Georg                  | Assisted by Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Live updates (WebSocket)                    | `posts_realtime.py`, `post_event_bus.py`, `posts_websocket_controller.py`                                         | Ralf, Georg                  | Original feed assisted by Copilot; PostgreSQL `LISTEN/NOTIFY` fan-out implemented with Copilot and reviewed/tested by the developer                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| XSS hardening and CSP                       | `posts_controller.py` (image checks), `belief_application.py` (`nosniff`), FE `nginx/`                            | Ralf, Georg                  | Assisted by Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Repository refactor, test fixtures, metrics | `adapter/db/beliefdb/*/repository/`, `testsupport/`, `adapter/observability/`, `application/telemetry.py`         | Sander, Ralf                 | Generated with Claude; `app_build_info` and deploy/commit timestamps written with Claude Code; Ralf's week 11 request metrics, post count and scrape annotations written with Claude; `http_request_errors_total` written with Claude Code; the schema `lock_timeout` and `pg_indexes` check (`connection.py`, `ensure_schema`) written with GitHub Copilot; the database timeouts, request deadline and read retries (`connection.py`, `belief_application.py`) written with Claude Code; starting without a database (`schema_setup.py`, readiness) written with Claude Code; the connection pool metrics (`belief_metrics.py`, `pool_stats`) written with Claude Code |
| Request tracing (week 14)                   | `application/telemetry.py`, `adapter/observability/belief_tracing.py`, `testsupport/traces.py`, `helm/belief-be/` | Ralf                         | Written with Claude (Dec 2026): SDK setup, sampler, `cast-vote` span, tests and chart values                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Post list paging (week 14)                  | `list_posts_usecase.py`, `post_cursor.py`, `posts_controller.py`, `posts_repository.py`                           | Sander                       | Written with Claude Code (Dec 2026): keyset cursor on `id`, `X-Next-Cursor` header and tests                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Image storage on a volume                   | `adapter/storage/image_store.py`, `application/composition.py`, `k8s/storage/`, `k8s/oneoff/`                     | Sander, Ralf                 | Written with Claude Code; Ralf's ReadWriteMany move and copy Job written with Claude                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| VM deployment                               | Archived in `belief-docs` (`docs/archive/vm-deployment/`)                                                         | Sander, Ralf                 | Generated with Claude; `alloy` role written with Claude Code; Ralf's changes assisted by Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Containers and Kubernetes                   | `Dockerfile`, `.dockerignore`, `k8s/rbac/`, `k8s/storage/`                                                        | Sander                       | Written with Claude Code, including the week 11 probes, volumes and scrape settings                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Helm chart                                  | `helm/belief-be/`                                                                                                 | Ralf, Sander                 | Written with Claude (week 13); Sander's CloudNativePG cluster written with Claude Code; its label fix and failover tuning, the replica spread, the PodDisruptionBudget (with its `k8s/rbac/` rule) and two production replicas written with GitHub Copilot                                                                                                                                                                                                                                                                                                                                                                                                               |
| Graceful shutdown and pod draining          | `Dockerfile`, `posts_realtime.py`, `belief_application.py`, `helm/belief-be/`, `docs/dev.md`                      | Georg                        | Assisted by Copilot; rollout results and production deployment note updated with Copilot                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Grafana dashboard                           | `belief-docs` (`docs/analysis/grafana/phase3-dashboard.json`)                                                     | Sander                       | Written with Claude Code, which also ran every query against VictoriaMetrics before the import                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Failure drill (MRs !32/!33)                 | Archived in `belief-docs` (`docs/archive/vm-deployment/`)                                                         | Sander                       | Prepared with Claude Code                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| Documentation and docstrings                | `README.md`, `docs/`, Google-style docstrings                                                                     | Sander, Ralf, Georg          | Mostly generated with Claude/Claude Code; teammates' edits (e.g. the CSP section) assisted by Copilot; Sander's December HA and production notes and the week 13 pipeline evidence (validation and rollback demos) in `docs/dev.md` written with GitHub Copilot                                                                                                                                                                                                                                                                                                                                                                                                          |

**In the code.** Every source file with AI involvement starts with an
`AI assistance:` note (in the module docstring, or a header comment for YAML,
TOML and INI files) naming the tool and who used it, so the attribution stays
next to the code it describes. JSON files cannot hold comments and are covered
by the table above.

**How AI output was checked.** Architecture choices (hexagonal vs. layered,
monolith vs. microservices, raw SQL vs. ORM) were made by the team after the AI
laid out the trade-offs. Every command in these documents was run by the
developer, and tests, linting, type checks and the running application were
verified before committing; CI then repeats the checks on every push. AI output
is not treated as project truth until a person has reviewed it.

**Where AI did well.** These examples are from Sander's phase 3 work with
Claude Code.

- **Well-specified, repetitive work:** Kubernetes manifests with probes and
  volumes, the request-metrics middleware with its unit tests, and the Grafana
  dashboard JSON. It ran every dashboard query against VictoriaMetrics before
  the import and fixed the one that showed an unrelated volume.
- **Testing instead of assuming:** it scripted and ran the persistence test
  (both pods deleted, the post, image and login checked) and the probe test
  (database scaled to 0). The documentation marks each claim as tested or
  predicted from those runs.
- **Finding the cause of failures:** when the Renovate update to Buildah 1.45.1
  broke image builds, it found the upstream issue and ran a diagnostic job. The
  job showed that the CI pods have neither `/dev/fuse` nor `CAP_SYS_ADMIN`, which
  the new Buildah needs, so 1.43 was kept with a Renovate rule.

**Where AI fell short.**

- **Planning before checking:** it planned uploads on the cluster's MinIO
  operator and wrote the S3 adapter before checking that the MinIO image could
  be pulled. The image turned out to be private, so the code was removed and
  uploads went to a Longhorn volume instead.
- **Changes beyond the task:** running Prettier on a whole Markdown file
  reformatted unrelated tables, and one pipeline edit dropped the line that sets
  the image tag. Both were caught in the diff before committing.
- **Secrets:** a command meant to hide Secret values failed and printed part of
  them to the terminal. Those Secrets were deleted.
- **Keeping documents consistent:** each change was documented where it was
  made, but other places that described the old state, such as the status list
  below and the shared deployment guide, stayed out of date until a separate
  review.
- **Trusting a green pipeline:** a Renovate MR looked safe because its pipeline
  was green, but image builds are a manual job on branches. The Buildah failure
  only showed up when the build was run by hand.

The lesson: AI is fast at work whose result can be checked right away (tests,
queries, diffs, pipelines), and needs the most supervision where checking
needs knowledge of the environment, such as which images can be pulled, what
the runners allow, or which other documents mention the same thing.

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

Every push runs build, lint, type checks, tests (90 % coverage gate), secret scanning and Helm chart
validation. Pipelines on protected `main` deploy to staging with Helm automatically (rolled back if the
release does not get ready) and to production with a manual button, each followed by a smoke check. A
push that changes only documentation runs `docs-lint` alone. The stages and jobs are in
[dev.md](docs/dev.md#gitlab-cicd-build-test-staging-and-production-stages).

## Current Status

- [x] Health, account/session, posts, voting, privacy, authorized images, and
      viewer-filtered WebSocket updates are implemented; see the
      [shared API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md).
- [x] PostgreSQL-backed storage, CI quality gates, and automatic Kubernetes deployment
      are in place; see [dev.md](docs/dev.md#containers-and-kubernetes). The database
      and uploaded images are on Longhorn volumes and survive pod replacement.
- [x] Liveness (`/healthz`), readiness (`/readyz`) and startup probes on every
      workload; see [dev.md](docs/dev.md#containers-and-kubernetes).
- [x] OpenTelemetry metrics (latency, traffic, errors, post count and more) served
      in Prometheus format on port 9464, scraped by VictoriaMetrics and shown on the
      [Grafana board](https://monitoring.kubernetes.devops.cs.ut.ee/d/belief-phase3/belief-application-health-ns-belief-staging?orgId=62);
      see [design.md](docs/design.md#metrics).
- [x] Request traces from staging and production in VictoriaTraces, database
      queries as child spans and a custom `cast-vote` span; see
      [dev.md](docs/dev.md#view-traces).
- [x] Sessions are kept in PostgreSQL, so they survive pod replacement; see
      [dev.md](docs/dev.md#containers-and-kubernetes).
- [x] Phase 3 analyses (state, observability, CI access) in
      [belief-docs](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/tree/main/docs/analysis).
- [ ] Phase 4 analyses (SLOs, capacity, incidents) — in progress; the production
      spike, the deploy under load and the incident log wait for production to
      recover.
- [x] KEDA autoscaling of the backend (2–5 replicas) in staging.
- [x] XSS hardening, enforced Content-Security-Policy and blocking gitleaks
      secret scanning (pre-commit and CI); see
      [dev.md](docs/dev.md#secrets-detection).
- [ ] SonarQube / SonarCloud — optional, not configured.
