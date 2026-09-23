# Analysis 1: Stack and Architecture

This covers both repos: `belief-BE` (this repo) and `belief-FE`.

## What we chose

- **Backend**: Python 3.14, FastAPI, Uvicorn as the ASGI server. Hexagonal
  (ports & adapters) architecture — `core/adapter/application` — as a single
  monolith, not microservices. No ORM; raw parameterized SQL via `psycopg`.
- **Frontend**: Angular 22 + TypeScript 6, standalone components with
  signal-based state (no NgModules, no NgRx/Redux). Vitest for unit tests,
  Playwright for end-to-end tests.
- **Data storage**: PostgreSQL for structured data (posts, votes). Uploaded
  images are saved to the backend's local disk (`uploads/posts/`),
  referenced by a path column in Postgres.
- **Repository layout**: Multi-repo — `belief-BE` and `belief-FE` as
  separate repositories, communicating only over HTTP, with an infra repo
  planned later.

## What we rejected

| Decision              | Alternative considered                                        | Why rejected                                                                                                                                                                                                                                                                                                                                                                                                     | Cost / trade-off accepted                                                                                                                                                                                                                                                                                  |
|-----------------------|---------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| FastAPI / Python      | Node.js/Express, Java/Spring                                  | Team's strongest shared background is Python (recent ML/data coursework), and FastAPI's Pydantic validation + auto-generated OpenAPI schema cut boilerplate for a small team on a 16-week clock. Spring was rejected as too much ceremony (XML/annotation config, project setup time) for our timeline; Express was rejected because we'd lose Pydantic-style request validation and would need to hand-roll it. | Python's threadpool-based request handling (via Uvicorn/Starlette) has a lower raw-concurrency ceiling than Node's event loop or a JVM thread-per-request model under heavy I/O load. We accept this and plan to scale via multiple Uvicorn workers/replicas rather than a more concurrent single process. |
| No ORM (raw psycopg)  | SQLAlchemy                                                    | The vote-toggle logic needs an explicit `SELECT ... FOR UPDATE` row lock inside a transaction; we didn't want an ORM's session/unit-of-work and lazy-loading semantics to obscure exactly which query runs when. Raw SQL also keeps the adapter layer trivial to fake with an in-memory repository implementing the same interface.                                                                              | Hand-writing `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` migrations manually instead of using an auto-migration tool; this doesn't scale past a handful of schema changes without discipline (see `docs/design.md`, which already flags Alembic as a likely future need).                                   |
| Angular signals       | NgRx / Redux-style store                                      | Current app state is one feed of posts plus per-post vote state — a single flat, ownable slice with no cross-cutting derived state that needs normalization or time-travel debugging. NgRx's actions/reducers/effects/selectors boilerplate is disproportionate to that complexity today.                                                                                                                        | May need to introduce a store later if state interactions grow (e.g. multiple independent feeds, optimistic-update conflict resolution across components), forcing a refactor of every component currently reading/writing signals directly.                                                               |
| Local disk for images | Base64 in Postgres, or object storage (S3/MinIO) from day one | Base64-in-Postgres was rejected because it bloats row/backup size ~33% per image and can't be streamed to the browser directly. Object storage (S3/MinIO) was rejected for week 1 specifically because standing up a service, credentials, and a local dev equivalent was infrastructure work we hadn't yet justified while still validating the core post/vote feature slice.                                   | Won't survive a Kubernetes pod restart or reschedule, and breaks the moment more than one backend replica runs (see below).                                                                                                                                                                                |
| Multi-repo            | Monorepo                                                      | A monorepo would mix two different toolchains (pip/pytest vs. npm/Angular CLI) in one CI pipeline and one release cadence, when FE and BE actually need to ship independently and CI should stay fast and isolated per side.                                                                                                                                                                                     | Keeping the API contract in sync across repos requires manual discipline (matching request/response shapes, CORS config, error formats) instead of atomic single-commit changes across both sides.                                                                                                         |

## What we expect to be difficult in phase 3

1. **Uploaded images live on local disk.** Kubernetes pods are ephemeral —
   anything written to a pod's local filesystem disappears on restart or
   reschedule. This breaks the moment more than one backend replica runs, or
   a pod gets rescheduled. The real fix is object storage before deployment.
2. **Hardcoded localhost addresses.** The frontend hardcodes
   `http://localhost:8000` for local dev (`environment.development.ts`), and
   the backend defaults to a hardcoded local Postgres connection string
   (`postgresql://.../localhost:5432/belief`) if `DATABASE_URL` isn't set.
   Kubernetes uses dynamic service DNS names, not `localhost` — this needs
   full externalization via environment variables/ConfigMaps on both sides.
3. **Two backend instances would break image serving.** If two backend
   replicas ran simultaneously, each would have its own separate `uploads/`
   folder — an image uploaded to instance A would 404 on instance B.
   Postgres itself is fine (shared, external), but images aren't
   multi-instance-safe yet.
4. **No startup ordering guarantee.** `ensure_schema()` runs on every app
   startup and assumes Postgres is already reachable. Kubernetes doesn't
   guarantee pod startup order — if the backend starts before Postgres is
   ready, it will crash-loop until Postgres becomes available. Likely needs
   a readiness probe or retry/backoff around `ensure_schema()`.

**Answers to the "find your answers" questions**, briefly:

- **State**: Postgres holds posts/votes; uploaded images sit on the
  backend's local filesystem (`uploads/posts/`); there are no server-side
  sessions (voter identity is currently a cookie-based ID, not a session
  store) — so the only real "on local disk, not reproducible elsewhere"
  state is the uploaded images.
- **Hardcoded**: FE's `http://localhost:8000` API base URL;
  BE's default `DATABASE_URL` pointing at `localhost:5432`; the local
  `uploads/` directory path.
- **Configuration**: BE reads `DATABASE_URL` from the environment
  (`application/config.py`), so the DB host *can* be changed without
  editing code. FE's API base URL is baked in at build time via Angular's
  `fileReplacements`/environment files, not read at runtime — that would
  need to become a genuinely runtime-configurable value (e.g. injected via
  a config endpoint or window-scoped variable) to change without a rebuild.
- **Processes**: one — `uvicorn main:app` for the backend serves the API
  and, once built, the static frontend isn't served by it at all today (FE
  runs its own dev server locally); in production this would be at least
  two processes/containers (backend + whatever serves the built FE) plus
  Postgres.
- **Disk writes at runtime**: uploaded images under `uploads/posts/`;
  pytest/coverage/mypy/ruff caches during dev (not runtime); logs currently
  go to stdout only (uvicorn's default access/error logs), nothing written
  to a log file.
- **Logs**: stdout, plain text (uvicorn's default formatter), not
  structured JSON — this will need to change for log aggregation in a
  cluster.
- **Cold start**: sub-second in practice — `ensure_schema()` runs a handful
  of `CREATE TABLE IF NOT EXISTS`/`ALTER TABLE` statements and Uvicorn boots
  immediately after; the dependency being reachable (Postgres) dominates
  actual wall-clock startup time, not the app itself.
- **Two copies running now**: both would connect to the same Postgres fine,
  but each would have a different, empty-of-each-other's-files `uploads/`
  directory, so requests randomly load-balanced between the two would
  intermittently 404 on images the *other* instance saved.
