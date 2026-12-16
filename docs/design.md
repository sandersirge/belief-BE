# BELIEF Backend Design

## Table of contents

- [Project scope](#project-scope)
- [Service topology: monolith](#service-topology-monolith)
- [Architecture pattern: hexagonal (ports & adapters), organized as core / adapter / application](#architecture-pattern-hexagonal-ports--adapters-organized-as-core--adapter--application)
- [Folder structure](#folder-structure)
- [Contributor conventions](#contributor-conventions)
- [API endpoints](#api-endpoints)
  - [Authentication](#authentication)
  - [GET /health, /healthz, /readyz](#get-health-healthz-readyz)
  - [POST /posts](#post-posts)
  - [GET /posts](#get-posts)
  - [POST /posts/{post_id}/upvote](#post-postspost_idupvote)
  - [POST /posts/{post_id}/downvote](#post-postspost_iddownvote)
  - [PATCH /posts/{post_id}/privacy](#patch-postspost_idprivacy)
  - [WebSocket /ws/posts](#websocket-wsposts)
- [Database](#database)
- [XSS mitigation](#xss-mitigation)
- [Metrics](#metrics)
- [Important functions and signatures](#important-functions-and-signatures)
- [Tech stack and versions](#tech-stack-and-versions)
- [Future extension points](#future-extension-points)
- [AI-assisted work](#ai-assisted-work)

## Project scope

This repository contains the backend service for the BELIEF project. The frontend lives in a separate repository (`belief-FE`), and this backend is intentionally scoped to the API needed by that frontend. The health, authentication, and posts endpoints are implemented; the architecture below is the standard to follow as features grow.

## Service topology: monolith

The backend is a **single deployable monolith**, not a set of microservices. Internal modularity comes from the hexagonal (ports & adapters) layering (below) rather than from splitting into separately deployed services. This is the right fit while there is one team and one small domain; if a bounded context later needs independent scaling, deployment, or a different tech stack, it can be extracted into its own service without redesigning the core logic, because that logic is already decoupled from delivery mechanisms.

## Architecture pattern: hexagonal (ports & adapters), organized as core / adapter / application

The backend is a **hexagonal (ports & adapters)** monolith: business logic
(`core`) depends on narrow, usecase-specific adapters rather than concrete
infrastructure; inbound and outbound adapters live under `adapter`; and
`application` composes the service. These are root-level packages with mirrored
`belief` feature and `beliefdb` storage namespaces (currently `auth`, `posts`,
and `health`). The tree below records the current implementation; normative
contributor boundaries live in [conventions.md](conventions.md).

- **`core/`** contains framework-free usecases and their operation-specific request
  DTOs. A usecase depends on a narrow adapter, not a concrete repository.
- **`adapter/`** contains the transport and persistence edges. `adapter/web/`
  holds FastAPI controllers and response DTOs; `adapter/db/belief/` holds the
  usecase-specific storage adapters; and `adapter/db/beliefdb/` holds typed
  entities, one PostgreSQL repository class per feature, and the shared
  connection helper.
- **`application/`** composes repositories, adapters, and usecases. The app
  module creates FastAPI, configures middleware/lifespan, and registers routers;
  root `main.py` re-exports `app` for `uvicorn main:app`.

Authentication follows the same pattern as posts: `RegisterUsecase`,
`LoginUsecase`, `ChangePasswordUsecase`, `LogoutUsecase`, and
`ResolveSessionUsecase` own account/session orchestration and nested request DTOs.
The framework-free `AuthSecurity` protocol is injected separately;
`adapter/security/auth_security_adapter.py` delegates to the existing Argon2id
and opaque-token helpers in `application/security.py`. Controllers validate
request shape/password policy and map domain failures to the existing HTTP
statuses; cookie flags, JSON response shaping and file transport stay in the
web adapter. `auth_dependencies.py` bridges FastAPI's repository dependency to
the framework-free composition factories, so repository overrides work for
HTTP and WebSocket requests alike.

Auth storage uses immutable dataclasses under `beliefdb/auth/entity/`:
`UserEntity` holds the internal credential hash, `AccountEntity` is an explicitly
non-secret projection, and `SessionEntity` holds a token digest and expiry.
PostgreSQL maps selected columns directly with psycopg's typed `class_row`. Only
`AccountEntity` crosses the current-user dependency into posts and response
mapping; API responses never carry `UserEntity` or the raw token in
`SessionResult`.

`UpdatePostPrivacyUsecase` owns the ownership-guarded privacy change and
missing-versus-forbidden decision; `ViewPostImageUsecase` owns associated-post
visibility authorization. `CreatePostUsecase` resolves anonymous display names
while retaining the authenticated owner internally. Post HTTP handlers still
publish transport events after successful mutations. Realtime delivery retains
its per-connection ordered queue, thread-offloaded storage reads and session
revalidation before each event; it shapes payloads through `PostResponse` rather
than exposing internal owner identifiers.

For the contributor rules that govern these layer boundaries, see
[conventions.md](conventions.md#project-structure-and-architecture).

## Folder structure

```text
main.py                          # thin: imports and re-exports the app from application/belief_application.py

application/
  belief_application.py          # composition root: builds the FastAPI app, lifespan (starts the schema task), registers routers
  composition.py                 # per-usecase DI provider functions + the cached repository provider
  config.py                      # get_database_url() — reads DATABASE_URL, with a local dev default
  security.py                    # existing password and opaque-session cryptographic helpers
  telemetry.py                   # OpenTelemetry SDK + Prometheus exporter, /metrics on port 9464
  tests/
    belief/
      conftest.py                # autouse fixture wiring endpoints to repository mocks; `client`, `sign_in`
      auth/
        test_auth_controller.py
      posts/                     # integration tests through the posts controller (HTTP), via FastAPI TestClient
        test_posts_controller.py
        test_post_cursor.py        # opaque GET /posts page cursor round trip and rejection
        test_posts_realtime.py     # ordered transport delivery and non-blocking session lookup
      health/
        test_health_controller.py
    beliefdb/                    # repository SQL against a mocked psycopg connection (no database)
      auth/
        test_auth_repository.py
      posts/
        test_posts_repository.py
      test_connection.py
    observability/
      test_belief_metrics.py     # instruments, bounded labels, histogram buckets
    test_composition.py            # tests the DI provider functions in composition.py
    test_security.py               # Argon2id hashing/verification and session-token helpers
    test_telemetry.py              # /metrics served in Prometheus text format on its own port
    test_config.py

core/                             # usecases — framework-free business logic
  belief/
    auth/
      register_usecase.py          # RegisterUsecase, nested RequestDto
      login_usecase.py             # LoginUsecase, nested RequestDto
      change_password_usecase.py   # ChangePasswordUsecase, nested RequestDto
      logout_usecase.py            # LogoutUsecase, nested RequestDto
      resolve_session_usecase.py   # ResolveSessionUsecase, nested RequestDto/ResultDto
      security.py                  # AuthSecurity collaborator Protocol
      session_result.py            # SessionResult: safe identity + transport-only raw token
      errors.py                    # framework-free authentication failures
    posts/
      create_post_usecase.py      # CreatePostUsecase, with a nested RequestDto
      list_posts_usecase.py       # ListPostsUsecase
      upvote_post_usecase.py      # UpvotePostUsecase, with a nested RequestDto
      downvote_post_usecase.py    # DownvotePostUsecase, with a nested RequestDto
      update_post_privacy_usecase.py # UpdatePostPrivacyUsecase, nested RequestDto + domain failures
      view_post_image_usecase.py  # ViewPostImageUsecase, nested RequestDto
    health/
      health_check_usecase.py     # HealthCheckUsecase
  tests/
    belief/
      auth/
        test_auth_usecases.py
      posts/
        test_create_post_usecase.py
        test_list_posts_usecase.py
        test_vote_post_usecases.py
        test_post_visibility_usecases.py
      health/
        test_health_check_usecase.py

adapter/
  observability/
    belief_metrics.py              # OpenTelemetry instruments (API only), recorded by web adapters
  security/
    auth_security_adapter.py       # AuthSecurity implementation using existing helpers
  web/
    belief/
      auth/
        auth_controller.py
        auth_dependencies.py
        account_response.py        # explicit non-secret AccountResponse.from_entity()
      posts/
        posts_controller.py       # FastAPI router; maps HTTP <-> usecase calls
        post_response.py          # PostResponse DTO, with a from_entity() classmethod
        post_cursor.py            # opaque X-Next-Cursor encoding for GET /posts paging
        posts_websocket_controller.py
        posts_realtime.py
      health/
        health_controller.py      # FastAPI router; self-contained dependency provider (no repository needed)
        health_response.py        # HealthResponse DTO
  db/
    belief/                       # one thin, usecase-specific adapter class per operation
      auth/
        register_adapter.py
        login_adapter.py
        change_password_adapter.py
        logout_adapter.py
        resolve_session_adapter.py
      posts/
        create_post_adapter.py    # CreatePostAdapter — wraps PostsRepository.create_post
        list_posts_adapter.py     # ListPostsAdapter — wraps PostsRepository.list_posts
        upvote_post_adapter.py    # UpvotePostAdapter — wraps PostsRepository.upvote
        downvote_post_adapter.py  # DownvotePostAdapter — wraps PostsRepository.downvote
        update_post_privacy_adapter.py # ownership-guarded update + missing-post lookup
        view_post_image_adapter.py # ViewPostImageAdapter — wraps can_view_image
    beliefdb/                      # db table entities and their PostgreSQL repositories
      auth/
        entity/
          account_entity.py        # non-secret AccountEntity projection
          user_entity.py           # immutable internal UserEntity with password hash
          session_entity.py        # immutable SessionEntity digest/user/expiry
        repository/
          auth_repository.py       # AuthRepository — accounts and sessions in PostgreSQL
      posts/
        entity/
          post_entity.py           # PostEntity dataclass, mirrors the posts table row
        repository/
          posts_repository.py      # PostsRepository — posts and votes in PostgreSQL
      connection.py                # get_connection() — borrows from the psycopg connection pool (not subdomain-specific)

tests/
  smoke/                           # external HTTP checks; see conventions.md

conftest.py                        # registers the shared testsupport fixtures
testsupport/                       # repository mocks, PostEntity factory, mocked DB connection, in-memory metrics
```

For the feature-addition checklist and test-folder conventions, see
[conventions.md](conventions.md#project-structure-and-architecture) and
[conventions.md](conventions.md#testing-conventions).

## Contributor conventions

Project structure, test strategy, code standards, and tool configuration are
maintained in the repository's
[conventions guide](conventions.md). See [dev.md](dev.md) for operational
commands, CI, and deployment.

## API endpoints

The canonical browser/backend behavior, request and response shapes, authorization,
session, and event contract is in the shared
[API contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#api-endpoints).
This section preserves BE route ownership and implementation notes; it is not a
second copy of the wire contract.

**Live interactive docs:** run the app (see [dev.md](dev.md#run-the-application)) and open:

> - Swagger UI: <http://127.0.0.1:8000/docs>
> - ReDoc: <http://127.0.0.1:8000/redoc>
>
> FastAPI generates both pages from the routes and docstrings.

### GET /health, /healthz, /readyz

All three live in `adapter/web/belief/health/health_controller.py`:

| Endpoint   | Used by                                | Checks                                                       | Response                                                |
| ---------- | -------------------------------------- | ------------------------------------------------------------ | ------------------------------------------------------- |
| `/health`  | Smoke tests, frontend, CI public check | Nothing (process answers)                                    | `200 {"status":"ok"}`                                   |
| `/healthz` | Kubernetes liveness and startup probes | Nothing; no I/O, so it never waits on the database           | `200 {"status":"ok"}`                                   |
| `/readyz`  | Kubernetes readiness probe             | Schema and live feed ready, then `SELECT 1` through the pool | `200 {"status":"ok"}` or `503 {"status":"unavailable"}` |

`/readyz` goes through `ReadinessCheckUsecase` → `ReadinessCheckAdapter` →
`HealthRepository.ping()`, which waits at most 0.5 s for a pooled connection and
sets `statement_timeout = '1s'`. If the pool has none free because requests hold
them all, it opens its own with `connect_timeout=1` (libpq raises values below
2 s to 2 s). So a dead or stuck database fails the check instead of hanging the
probe. The worst case is 3.5 s, when the probe's own 3 s limit ends it first. Before that it checks that this process has created the schema
(`SchemaState`, below) and that the live feed's `LISTEN` connection has come up
at least once; until then the pod is not ready and the ping is skipped. Without
the second check a pod that started without a database could become Ready and
take WebSocket clients a moment before it listens, and they would miss other
pods' post events. A `LISTEN` connection lost later does not make the pod
NotReady: on reconnecting the listener tells its clients to reload.
Liveness deliberately does not check the database: a database outage takes the
pods out of the Service (not ready) but does not restart them. The probe needs
6 misses, about 30 s, so a failover does not take both pods out
([dev.md](dev.md), _Health checks and probes_).

Test through a port-forward:

```bash
kubectl port-forward -n ns-belief-staging svc/belief-be 8000:8000
curl -i localhost:8000/healthz   # 200
curl -i localhost:8000/readyz    # 200, or 503 while the database cluster is hibernated
```

See the shared [endpoint list](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#api-endpoints).

### Authentication

Routes in `adapter/web/belief/auth/auth_controller.py` delegate account/session
operations to the auth usecases; `auth_dependencies.py` resolves the current
account for HTTP and WebSocket handlers. Credential, cookie, validation, and
status semantics are defined by the shared
[session and authentication contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#session-and-authentication).

Passwords are hashed with **Argon2id** (`argon2-cffi`'s `PasswordHasher`
defaults, a random salt per hash) in `application/security.py`. Argon2id is
memory-hard, so offline guessing on GPUs/ASICs is far more expensive than with
fast hashes such as SHA-256 or MD5; it won the Password Hashing Competition and
is OWASP's first recommendation. The per-hash salt makes identical passwords
hash differently and defeats rainbow tables. Sessions are server-side: the
browser holds a random 256-bit token in an `HttpOnly` cookie, and the database
stores only its SHA-256 digest with a 14-day expiry, so a leaked `user_sessions`
table cannot be replayed. Ownership is the post's `owner_id`, set from the
session for every post; `is_anonymous` only hides the display name, so
anonymous posts stay manageable (and can be made private) by their owner.

### POST /posts

`posts_controller.py` handles multipart upload validation and local file
transport, then delegates post creation to
`core/belief/posts/create_post_usecase.py`. The owner is derived from the resolved
session; anonymous display does not discard internal ownership. The shared
[posts and permissions contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions)
defines the wire behavior. The BE upload implementation accepts up to 10 MiB and
checks image signatures against the declared PNG, JPEG, WebP, or GIF type. Stored
extensions are selected by the server, and `/uploads/...` is served with an
explicit image media type, `nosniff`, and restrictive content security policy
through an authorization-aware route, not a public static mount. Deployment
proxy details are in [dev.md](dev.md#containers-and-kubernetes).

### GET /posts

`ListPostsUsecase` returns posts visible to the caller. Authorization filtering
is performed by the backend; the shared
[posts contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions)
defines visibility and response behavior.

The list is paged with a keyset (cursor), newest first, which means highest `id`
first. The body stays a plain
JSON array of posts, so a client that ignores paging still gets the newest page.

| Query parameter | Default | Meaning                                                                   |
| --------------- | ------- | ------------------------------------------------------------------------- |
| `limit`         | `20`    | Page size, 1 to 100. Outside that range the request is rejected with 422. |
| `cursor`        | none    | The `X-Next-Cursor` of the previous page. Omit it for the newest posts.   |

When more posts follow, the response carries an `X-Next-Cursor` header (exposed
to the browser through CORS). The last page has no such header. A cursor that
this API did not issue is rejected with `400 Invalid cursor`.

The cursor is opaque to clients. Inside, it is the id of the page's last post,
as URL-safe base64 (`adapter/web/belief/posts/post_cursor.py`). The next page
holds the posts with lower ids, so posts created while a client is paging do not
shift the pages it has not read yet. The live feed (`/ws/posts`) delivers those
new posts. `ListPostsUsecase` asks the repository for one row more than the page
holds: if that row comes back, there is a next page.

The order is by `id` and not by `created_at`, because the two can disagree.
`created_at` defaults to `now()`, the start time of the inserting transaction,
while `id` comes from the sequence at insert time. Under concurrent inserts, or
for rows imported from an older database, a higher id can carry an earlier
`created_at`. The frontend places live posts by id, so the backend pages by the
same key. Paging by id also uses the primary key index, so PostgreSQL reads a
page straight off it and does not sort every post. Paging was added after the week 14 load tests:
the unpaged list grew with the data (from 118 to 191 posts, the k6 p95 receiving
time went from 53 to 110 ms), and more pods do not fix that
([phase 4 capacity analysis](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/analysis/phase4-capacity.md)).

### POST /posts/{post_id}/upvote

`UpvotePostUsecase` delegates account-based toggle/switch behavior to the posts
repository; route behavior is in the shared
[posts contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions).

### POST /posts/{post_id}/downvote

`DownvotePostUsecase` uses the same repository vote operation and account
semantics; see the shared [posts contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions).

### PATCH /posts/{post_id}/privacy

`UpdatePostPrivacyUsecase` performs the owner-guarded update and distinguishes a
missing post from an existing post owned by someone else. Shared authorization
and response behavior is in the [posts contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions).

### WebSocket /ws/posts

The WebSocket controller and `posts_realtime.py` publish post changes to connected
viewers; per-viewer filtering and delivery safeguards are described in [Async and
realtime behavior](conventions.md#async-and-realtime-behavior). Event and handshake
semantics are in the shared [live update contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#bidirectional-live-updates).
Local CORS and production proxy topology are documented in the shared
[cross-origin requirements](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#cross-origin-and-deployment-requirements)
and [BE guide](dev.md#containers-and-kubernetes).

## Database

**PostgreSQL** (18, natively for local development and as a CloudNativePG cluster on Kubernetes). Users, posts
and votes are relational: a vote references both a user and a post, and the
"one vote per user per post" rule, owner-only privacy changes and the vote
toggle all need constraints and row locks inside one transaction
(`SELECT ... FOR UPDATE` in `PostsRepository._register_vote`). A relational
database enforces those with primary/foreign keys and unique indexes instead of
application code; PostgreSQL is the team's most familiar one and needs no
extra service to run. Access is plain parameterized SQL through psycopg (no
ORM, see the shared [stack analysis](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/analysis/01-stack-and-architecture.md)).

The schema is created at startup by `ensure_schema()` in the repositories, in a
background task (`application/schema_setup.py`), not before serving: with the
database unreachable the task tries again after 1, 2, 4, 8 s and then every 15 s,
while the pod answers `/healthz` and stays NotReady. Before 10 December 2026 the
lifespan created the schema itself, so a missing database made the process exit
and the pod restart over and over (171 restarts in production on 9–10 December).
Only database availability errors are tried again; any other error in the schema
statements is logged and the pod stays NotReady, so the log says why. The live
feed's `LISTEN` connection starts the same way: if it cannot connect within 5 s,
the lifespan logs a warning and goes on, and the listener keeps reconnecting in
its own thread, with a pause that doubles from 1 s to 5 s and is shortened by up
to half at random. Each of
its two transactions (accounts and sessions, then posts and votes) first takes a
transaction-scoped PostgreSQL advisory lock (`lock_schema()` in
`adapter/db/beliefdb/connection.py`), because several backend pods can start at
once: the others wait and then find the tables already there, instead of racing
on the same `CREATE` statements. The lock is released by the commit, also when a
pod dies mid-startup.

Every repository call borrows a connection from one `psycopg_pool` pool per
backend process (`get_connection()` in `adapter/db/beliefdb/connection.py`) and
gives it back at the end; whatever it did not commit is rolled back first, and no
query pays for a TCP handshake and password authentication. The pool keeps 2 connections open and grows to `DB_POOL_MAX_SIZE`
(default 10) under load. That times the number of pods has to stay under
PostgreSQL's `max_connections` (100), with room for each pod's LISTEN connection
for the live feed, which stays outside the pool. Each borrowed connection is first
checked with an empty query, so after a database failover the dead connections
are dropped instead of failing a request each. Settings a request makes on its
connection use `SET LOCAL`, so they end with its transaction and do not carry over
to the next borrower.

The pool gives a lost connection up after 5 s (`POOL_RECONNECT_TIMEOUT_S`), and the
next borrower starts a new try. psycopg_pool's default keeps retrying for 5 minutes
with a pause that doubles each time, so after a long outage the API stayed down while
the database was already back. The price is in the logs: while the database is down, the
pool warns about every connection it gives up, about every 5 s.

The readiness check (`/readyz`) borrows from the pool like a request, so it sees what
requests get. It needs one exception: an overloaded pod whose connections are all busy
would fail its probe while it still works, go NotReady, and push its load onto the
other pods, which would then fail the same way. So when no connection is free and
requests hold some (`connections_in_use()`), it opens a connection of its own
(`open_connection()`); when nothing is borrowed, the pool is broken and the pod is not
ready. For the same reason `/readyz` is an `async` endpoint with an `async`
dependency, and its ping runs on two threads of its own: not on FastAPI's 40
request threads, and not on asyncio's default executor, which the live feed uses
for two database calls per open browser on every post event. The probe still
shares the pod's CPU, so throttling slows it too; in the stepped test a pod
throttled 44-53 % of the time stayed Ready with the 3 s probe timeout.

Waits on the database have limits, and each HTTP request has one deadline for starting
database work, so a missing database or a slow query ends in a 503 within about 8 s, below
nginx's 10 s, instead of a request that hangs until the proxy gives up. A slow network to a
database that still answers is the exception, described below the table:

| Wait                                   | Limit                       | Set by                                                                         |
| -------------------------------------- | --------------------------- | ------------------------------------------------------------------------------ |
| Starting database work in one request  | 5 s from the request start  | `request_deadline()`, set by the `limit_database_time` middleware              |
| A free pooled connection               | 2 s, or up to the deadline  | `POOL_TIMEOUT_S`; raises `PoolTimeout`                                         |
| Opening a new connection               | 3 s                         | `CONNECT_TIMEOUT_S` (libpq `connect_timeout`)                                  |
| One statement                          | 2 s                         | `statement_timeout`, sent as a connection option                               |
| A row or table lock                    | 1 s                         | `lock_timeout`, sent as a connection option                                    |
| Sent data unacknowledged (dead server) | 3 s                         | `tcp_user_timeout` (libpq; Linux only)                                         |
| An idle connection to a dead server    | about 25 s                  | TCP keepalives: after 10 s idle, 3 probes 5 s apart                            |
| Retries of one read                    | 3 tries, until the deadline | `retry_read`, jittered 0.1 s / 0.2 s; outside a request 5 s (`RETRY_BUDGET_S`) |

The worst case for one request is the deadline plus one last database call that started just
before it: 5 s + at most 3 s (statement 2 s, or the TCP timeout on a dead server), about 8 s
(**P**).
With all packets to the database dropped, every failed request got its answer within 3.4 s
(**T**, [dev.md](dev.md), _Slow or blocked network to the database_).

That does not hold when the network to a living database is slow. `statement_timeout` runs on the
server and does not count time on the network, `tcp_user_timeout` does not fire while the data is
acknowledged, and the pool's 2 s does not cover its own check of the connection. One read
takes four round trips (the check, `BEGIN`, the query, the rollback), and no new limit applies between
them. With 3 s of delay per round trip that is about 12 s, so nginx gave up first and answered 504 (**T**,
same section). The cost is more than the 2 s: the client gets no `Retry-After`, and the backend's access
log has no line for these requests. SLI 1 did count all of them as errors (**T**), but a request with a
single read could still finish as a success after nginx gave up (**P**). We accept this, because both pods
leave the Service after about 30 s anyway.

Every limit in the table ends in a `psycopg.OperationalError`, which the app answers with 503 and
`Retry-After`. Above nginx, the shared Traefik sets the last limit. Our Ingress (`belief-fe`) sets no
timeout of its own (no annotation and no Middleware), and the cluster's Traefik configuration
cannot be read with our role, so its values are unknown. With Traefik's defaults it does not
limit how long it waits for our answer, so nginx's 10 s stays the outermost limit we control,
and, apart from the slow network above, every layer gives up before the one above it. Traefik's
own read timeout for the client's request (60 s by default in Traefik v3) limits slow uploads, such as an 11 MB image on a slow
connection, not our answers. Both are **P**: the course staff could confirm the cluster's
settings. The server-side timeouts cannot help when the primary's node disappears without
closing the connection; the TCP timeout and keepalives cover that case, as the live feed's
`LISTEN` connection already did. Schema creation and the live feed run outside any request, so
they have no deadline, and schema creation raises its own statement timeout to 30 s for the
advisory-lock wait (`lock_schema()`), because another pod may hold the lock for longer than 2 s.

Read-only repository methods (`@retry_read`: listing and counting posts, one post, image access,
user and session lookups) are tried again when the connection was lost or refused, as in a
failover: at most 3 times, and no new try after the request's deadline. A request that reads the
session and then the posts shares that deadline between both reads. A pool timeout, a cancelled
statement or a lock timeout is not retried: those mean overload or a slow query, which a retry
only makes worse. Writes are never retried, since a write whose answer was lost may have been
applied. In the staging switchover of 10 December 2026, with the earlier 10 s pool wait and no
statement timeout, requests hung for about 8 s instead of failing or recovering. `lock_timeout`
1 s should never fire for a vote's row lock (milliseconds); a `LockNotAvailable` 503 in a load
test would point at contention there.

![BELIEF database schema: users, user_sessions, posts and votes with their primary keys, foreign keys and ON DELETE rules](images/database-schema.png)

The diagram was generated from the `ensure_schema()` statements in
`adapter/db/beliefdb/auth/repository/auth_repository.py` and
`adapter/db/beliefdb/posts/repository/posts_repository.py`; regenerate it
whenever those change. The table below is the text version of the same schema:

| Table           | Columns                                                                                                                                                                                                             | Keys and indexes                                                                                    |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `users`         | `id SERIAL`, `username TEXT`, `password_hash TEXT` (Argon2id), `created_at TIMESTAMPTZ`                                                                                                                             | PK `id`; unique index on `lower(username)` (case-insensitive usernames)                             |
| `user_sessions` | `token_hash TEXT` (SHA-256 of the cookie token), `user_id INTEGER`, `expires_at TIMESTAMPTZ`, `created_at TIMESTAMPTZ`                                                                                              | PK `token_hash`; FK `user_id → users` `ON DELETE CASCADE`; index on `expires_at`                    |
| `posts`         | `id SERIAL`, `title`, `content`, `author TEXT` (display name or `anonymous`), `upvotes`, `downvotes INTEGER`, `image_path TEXT`, `owner_id INTEGER`, `is_private`, `is_anonymous BOOLEAN`, `created_at TIMESTAMPTZ` | PK `id`; FK `owner_id → users` `ON DELETE SET NULL`                                                 |
| `votes`         | `post_id INTEGER`, `voter_id TEXT`, `user_id INTEGER`, `direction TEXT` (`up`/`down`)                                                                                                                               | PK `(post_id, voter_id)`; unique `(post_id, user_id)` where `user_id` is set; FKs cascade on delete |

`upvotes`/`downvotes` are denormalized counters kept in step with `votes` in the
same transaction, so listing posts needs no aggregation. `voter_id` remains for
legacy anonymous-era vote rows; account votes are unique per `(post_id, user_id)`.
Private posts are filtered in SQL (`is_private = false OR owner_id = <viewer>`)
for listing, voting, single-post reads and image access, and privacy updates
only match `WHERE id = <post> AND owner_id = <caller>`, so another user's
request changes nothing and is reported as 404/403 by
`UpdatePostPrivacyUsecase`.

## XSS mitigation

User-controlled text (usernames, post titles and content) and uploaded images
are the only untrusted content. They are stored as given and made harmless where
they are displayed, with several independent layers so one mistake is not
enough for a script to run:

| Layer                        | What it does                                                                                                                                                                                                                                                                                                                                                                                        | Where                                                                                                                                        |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Output escaping (FE)         | Angular interpolation (`{{ }}`) and property bindings escape all text, so `<script>` or `onerror=` in a title is shown as text. The FE never uses `innerHTML`, `bypassSecurityTrust*` or other raw-HTML APIs. Component tests render `<script>alert(1)</script>` and `<img src=x onerror=alert(1)>` as username, title, content and author and assert that no element or `on*` attribute is created | FE `post-item.component.spec.ts`, `auth-panel.component.spec.ts`                                                                             |
| No HTML in responses (BE)    | The API returns JSON only (`application/json`), and the backend adds `X-Content-Type-Options: nosniff` to every response, so a browser never interprets a response as HTML or script                                                                                                                                                                                                                | `application/belief_application.py` (`validate_mutation_origin` middleware)                                                                  |
| Input validation (FE and BE) | Usernames are limited to `^[A-Za-z0-9_]{3,32}$`; titles are required and at most 75 characters after trimming; a post needs content or an image; passwords follow the length/character policy. The FE checks the same rules for feedback, the BE enforces them                                                                                                                                      | `auth_controller.py`, `posts_controller.py`; FE `auth-panel.component.ts`, `post-form.component.ts`                                          |
| Image uploads                | Only PNG, JPEG, WebP and GIF are accepted, and the file's leading bytes must match the declared type, so an HTML or SVG file renamed to `.png` is rejected (400). The server picks the stored extension; the client's filename is ignored                                                                                                                                                           | `posts_controller.py` (`_save_image`, `_image_signature_matches`)                                                                            |
| Image responses              | `/uploads/...` is served with an explicit image media type, `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'; sandbox`, so an image opened directly cannot run script even if its content were crafted                                                                                                                                                            | `posts_controller.py` (`get_post_image`)                                                                                                     |
| Site-wide headers            | Nginx enforces `Content-Security-Policy` with `script-src 'self'` (no inline or `eval` script), `object-src 'none'`, `frame-ancestors 'none'`, plus `X-Frame-Options: DENY` and `Referrer-Policy`. Even if markup were injected, the browser would refuse to run inline script                                                                                                                      | FE `nginx/belief.conf`; see [the FE guide](https://gitlab.cs.ut.ee/devops/teams/belief/FE/-/blob/main/docs/dev.md#containers-and-kubernetes) |
| Session cookie               | The session token is in an `HttpOnly`, `SameSite=Lax` cookie (also `Secure` in production), so script on the page could not read it even if one ran                                                                                                                                                                                                                                                 | `auth_controller.py` (`_set_session_cookie`)                                                                                                 |

Live updates go through the same path: WebSocket events carry the same JSON
post shape as `GET /posts` (`PostResponse`), and the FE renders them with the
same escaped templates.

To check it by hand, create a post whose title and content are
`<img src=x onerror=alert(1)>` and `<script>alert(1)</script>`: both appear as
literal text, no alert opens, and the browser console shows no CSP violation.

## Metrics

The backend is instrumented with the **OpenTelemetry SDK** and exposes the
results in the Prometheus text format at **`/metrics` on port 9464**, separate
from the application port (8000). This section is the canonical metrics
catalogue; shared monitoring rules are in the
shared [deployment guide](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/deployment.md#metrics-and-monitoring).

| Prometheus name                          | OTel instrument (type)                                 | Measures                                                                | Labels                                                                      |
| ---------------------------------------- | ------------------------------------------------------ | ----------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `belief_votes_total`                     | `belief.votes` (Counter)                               | Accepted upvote/downvote actions (including toggles and switches)       | `direction` = `up` \| `down`                                                |
| `belief_logins_total`                    | `belief.logins` (Counter)                              | Login attempts                                                          | `result` = `success` \| `failure`                                           |
| `belief_websocket_connections`           | `belief.websocket.connections` (UpDownCounter → gauge) | Currently open `/ws/posts` connections                                  | none                                                                        |
| `belief_post_image_size_bytes`           | `belief.post.image.size` (Histogram, bytes)            | Size of each image accepted with a new post                             | `content_type` = `image/png` \| `image/jpeg` \| `image/webp` \| `image/gif` |
| `belief_http_request_duration_seconds`   | `belief.http.request.duration` (Histogram, seconds)    | **Latency**: time to handle each HTTP request (our middleware)          | `route` (template, or `unmatched`), `method`                                |
| `http_requests_total`                    | `http.requests` (Counter)                              | **Traffic**: handled HTTP requests                                      | `route`, `method`, `status_class` = `2xx` \| `3xx` \| `4xx` \| `5xx`        |
| `http_request_errors_total`              | `http.request.errors` (Counter)                        | **Errors**: requests answered with a 5xx status, health checks excluded | none (exported at 0 from startup)                                           |
| `belief_schema_ready`                    | `belief.schema.ready` (ObservableGauge)                | 1 once this process has created the schema, else 0                      | none                                                                        |
| `belief_posts`                           | `belief.posts` (ObservableGauge)                       | Posts stored in PostgreSQL, refreshed in the background every 60 s      | none                                                                        |
| `belief_db_pool_connections`             | `belief.db.pool.connections` (ObservableGauge)         | Pooled database connections, `in_use` or `idle`                         | `state`                                                                     |
| `belief_db_pool_max`                     | `belief.db.pool.max` (ObservableGauge)                 | Most connections the pool may open                                      | none                                                                        |
| `belief_db_pool_waiting`                 | `belief.db.pool.waiting` (ObservableGauge)             | Requests waiting for a free pooled connection                           | none                                                                        |
| `belief_db_pool_request_errors_total`    | `belief.db.pool.request.errors` (ObservableCounter)    | Requests that got no connection in time (503)                           | none                                                                        |
| `belief_db_pool_connection_errors_total` | `belief.db.pool.connection.errors` (ObservableCounter) | Failed attempts to open a database connection                           | none                                                                        |
| `belief_db_pool_connections_lost_total`  | `belief.db.pool.connections.lost` (ObservableCounter)  | Pooled connections found broken and replaced                            | none                                                                        |
| `app_build_info`                         | `app.build.info` (Gauge)                               | Always 1; names the running build                                       | `version` = the deployed commit's short SHA (one value per deploy)          |
| `app_deploy_timestamp_seconds`           | `app.deploy.timestamp` (Gauge, seconds)                | Unix time the running version was deployed                              | none                                                                        |
| `app_commit_timestamp_seconds`           | `app.commit.timestamp` (Gauge, seconds)                | Unix time of the deployed commit                                        | none                                                                        |

Every series also carries `otel_scope_name` (`belief`), and `target_info{service_name="belief-backend"}`
names the service. The registry also includes the standard `process_*` and
`python_*` collectors.

**Why these types.** Votes and logins only ever increase, so they are counters:
after a restart Prometheus' `rate()`/`increase()` treat the drop to 0 as a reset
instead of a negative rate. Open WebSocket connections go up and down, so they
are a gauge (an OTel UpDownCounter incremented on connect and decremented once
on disconnect). Request duration and image size are distributions where
averages hide outliers, so they are histograms: `histogram_quantile()` gives p95
latency or upload size. Durations are recorded in seconds and sizes in bytes;
both histograms use explicit boundaries (requests: 0.005 … 10 s; images: 10 kB …
10 MiB, the upload limit) because the SDK's millisecond-style defaults
(0, 5, 10, 25 … 10000) would put every observation in one bucket.

**Build and delivery metrics.** `app_build_info` is the course's mandatory
build metric; its `version` comes from `APP_VERSION`, a build argument of the
image (the short commit SHA). `app_deploy_timestamp_seconds` and
`app_commit_timestamp_seconds` read `APP_DEPLOYED_AT` and `APP_COMMIT_TIMESTAMP`,
which the Helm chart sets from the deploy job (`scripts/helm-deploy.sh` passes
`deployedAt` and `commitTimestamp`); unset, they report 0. A deployment also
shows as a change of the `version` label. `app_build_info` carries no time label,
because a timestamp label would create a new series on every deploy.

**Golden signals.** Latency, traffic and errors come from one middleware in
`application/belief_application.py`, registered last so it is the outermost one
and also sees requests the origin check rejects; an unhandled exception counts
as a 500. Saturation is read from the pod's CPU and memory in Grafana. The
latency histogram is exported as `belief_http_request_duration_seconds`; its
name, labels and buckets are ours and do not change with FastAPI. FastAPI's
built-in HTTP metrics would measure the same requests a second time, so they are
switched off (`telemetry={"metrics": False}`). FastAPI still creates the request spans for tracing; see
[dev.md](dev.md#view-traces). Errors are
counted by `http_request_errors_total`, which goes up by one for every 5xx
response. 4xx responses are expected client behaviour (a visitor's `/auth/me`
returns 401), so they are not counted as errors, and neither are the health checks
(`/health`, `/healthz`, `/readyz`): a 503 from `/readyz` while the database is
down is the probe doing its job, shown by the readiness panels. The counter has no labels, so it
is exported at 0 from startup and `rate()` always has a starting point; which
route failed is in `http_requests_total{status_class="5xx"}`. The error ratio,
with probe requests left out of the total:

```promql
sum(rate(http_request_errors_total{namespace="ns-belief-staging"}[5m]))
  / sum(rate(http_requests_total{namespace="ns-belief-staging", route!~"/healthz|/readyz|/health"}[5m]))
```

**Post count.** `belief_posts` is an observable gauge that reports a cached
value. `application.telemetry.refresh_post_count` runs `SELECT count(*)` in a
worker thread every 60 s, started and cancelled by FastAPI's lifespan, so a
scrape never waits for the database. If a refresh fails, the last value is kept
and a warning is logged; until the first refresh succeeds the gauge has no
sample. The count is per database, not per pod, so it stays correct after a
restart.

**Connection pool.** The `belief_db_pool_*` series come from psycopg_pool's
`get_stats()`, read on each scrape (in memory, no database call; nothing is
exported before the pool opens). They tell the two causes of a 503 apart:

- **Pool full:** `belief_db_pool_waiting` above 0, `in_use` at
  `belief_db_pool_max`, and `belief_db_pool_request_errors_total` rising. Too
  many slow requests for the connections; more replicas or a bigger pool help.
- **Database gone:** `belief_db_pool_connection_errors_total` rising and the
  pool shrinking. `belief_db_pool_connections_lost_total` steps up once after a
  failover, when the check finds the old connections dead.

Counters run from when the pool opened, so they restart at 0 with the pod (or
after `close_pool()`): panels use `rate()` or `increase()`, never the raw value.
A request whose deadline passed before it
asked the pool (`request_deadline()`) also gets 503 but is not counted here.

```promql
sum by (pod) (belief_db_pool_connections{namespace="ns-belief-prod", state="in_use"})
  / max by (pod) (belief_db_pool_max{namespace="ns-belief-prod"})
sum(rate(belief_db_pool_request_errors_total{namespace="ns-belief-prod"}[5m]))
```

**Bounded labels only.** Each label takes values from a small fixed set; route
labels are templates, never raw paths. Usernames, user/post ids, session ids
and URLs are never labels. Our metric names never reuse FastAPI's
`http_server_*` families, since two families with one name make the scrape
invalid.

**Where it is recorded.** Instruments are defined once in
`adapter/observability/belief_metrics.py` using only the OpenTelemetry API and
recorded by the web adapters (`posts_controller.py`, `auth_controller.py`,
`posts_realtime.py`) and the request middleware; the post-count refresher calls
`PostsRepository.count_posts()`. Core usecases stay metric-free. `application/telemetry.py`
installs the SDK `MeterProvider` with the Prometheus exporter on a dedicated
registry and serves it from FastAPI's lifespan. Counter and gauge series are
initialized at 0 on startup so they appear before the first event.

**Port and protection.** The listener binds `METRICS_HOST:METRICS_PORT`, default
`127.0.0.1:9464` for local runs. On Kubernetes the `belief-be-config` ConfigMap
sets `METRICS_HOST=0.0.0.0`, the container names the port `metrics`, and the
`belief-be` ClusterIP Service exposes it next to `http` (8000) for
`kubectl port-forward`. The Ingress and
the frontend's Nginx forward only `/api/` (including `/api/ws/`) and `/uploads/`
to port 8000, so `/metrics` is reachable inside the cluster but not publicly.

**Scraping.** The course's VictoriaMetrics agent discovers pods by annotations on
the Deployment's Pod template (not on the Service):

```yaml
spec:
  template:
    metadata:
      annotations:
        agent.victoriametrics.io/scrape: "true"
        agent.victoriametrics.io/port: "9464"
        agent.victoriametrics.io/path: /metrics
        agent.victoriametrics.io/team: belife
```

`belife` is the team slug that Grafana filters on. The namespace's existing
`allow-from-vmagent` NetworkPolicy lets the `victoria-metrics` namespace reach
every port, so no extra policy is needed. That policy is not in this repository:
the course's Kyverno policy `generate-allow-from-vmagent` creates it in each team
namespace (label `app.kubernetes.io/managed-by: kyverno`).

`belief_post_image_size_bytes` appears after the first image upload (histograms
cannot be pre-initialized). How to view the metrics locally and in the cluster is
in [dev.md](dev.md#view-metrics).

## Important functions and signatures

### Error mapping

`UsernameTakenError` maps to 409; invalid credentials and authentication-required
errors map to 401. Missing or invalid optional sessions resolve to anonymous
rather than raising. Privacy maps missing posts to 404 and non-owners to 403;
`ViewPostImageUsecase` denials answer the same 404 as a missing image. The layer
boundaries are in [conventions.md](conventions.md#transport-and-data-boundaries).

### Existing post and health signatures

```python
# core/belief/health/health_check_usecase.py
class HealthCheckUsecase:
    def execute(self) -> dict[str, str]:
        """Return the current health status."""
```

```python
# adapter/web/belief/health/health_controller.py
@router.get("/health")
def health(usecase: HealthCheckUsecaseDep) -> HealthResponse:
    """Return the service health state."""
```

`PostEntity` mirrors the persisted post row. `PostsRepository` is the single
PostgreSQL-backed storage class; each operation-specific adapter exposes only
the methods its usecase needs, and tests replace it with an autospec mock
rather than an in-memory copy. Composition providers wire each adapter to the
process-wide repository. `PostsRepository.ensure_schema()` is started from FastAPI's lifespan as a background task and
creates account/session/posts/votes tables while adding ownership/privacy
columns to existing schemas. Repository SQL is parameterized through
`adapter/db/beliefdb/connection.py`. Votes are one row per account/post and
toggle, switch, or remove; legacy anonymous voter rows remain countable. The
repository argument name `voter_id` remains for compatibility, though routes
pass authenticated account IDs; visitors can list but cannot vote.

Test tiers, repository mocks and dependency overrides are maintained
in [testing conventions](conventions.md#testing-conventions); runnable commands
are in [dev.md](dev.md#run-tests).

## Tech stack and versions

Direct dependencies are pinned in `../requirements.in` (runtime) and
`../requirements-dev.in` (tooling); `../requirements.txt` and
`../requirements-dev.txt` are generated lock files (see
[dev.md](dev.md#update-dependencies)). Those files are the only record of exact
versions, because weekly Renovate merge requests (`../renovate.json`) keep changing them.

The main parts are Python 3.14 (`../Dockerfile`), FastAPI with Uvicorn and websockets,
psycopg, Argon2id password hashing through `argon2-cffi`, `python-multipart` for
`POST /posts` image uploads, and OpenTelemetry with its Prometheus exporter (see
[Metrics](#metrics)). Tooling is pytest, httpx, mypy, Ruff, pre-commit and uv.

## Future extension points

Once the project grows, this repo will likely add:

- additional subdomain modules mirroring `posts` (e.g. comments) under `core/belief/`, `adapter/db/belief/` (per-usecase adapters) + `adapter/db/beliefdb/` (entities/ports/implementations), and `adapter/web/belief/`
- a real migration tool (e.g. Alembic) if the `CREATE TABLE IF NOT EXISTS` bootstrap in `PostsRepository.ensure_schema()` stops being enough
- a Postgres service in CI for a small real-database tier, if mocked-connection tests stop being enough to trust query changes
- object storage (S3-style) for uploaded images in place of the shared `ReadWriteMany` volume, once the cluster offers one

## AI-assisted work

AI tooling was used to generate much of this repository's code, configuration, and documentation, including this file: Claude and Claude Code by Sander Sirge, GitHub Copilot (auto mode, GPT-6) by Ralf Andreas Vendel and Georg Lumila. The per-area breakdown is in the [AI Usage section of README.md](../README.md#ai-usage), and each affected source file carries an `AI assistance:` note in its module docstring or header comment. Human review is still required before code or documentation is treated as project truth.
