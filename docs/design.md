# BELIEF Backend Design

## Table of contents

- [Project scope](#project-scope)
- [Service topology: monolith](#service-topology-monolith)
- [Architecture pattern: hexagonal (ports & adapters), organized as core / adapter / application](#architecture-pattern-hexagonal-ports--adapters-organized-as-core--adapter--application)
- [Folder structure](#folder-structure)
- [Contributor conventions](#contributor-conventions)
- [API endpoints](#api-endpoints)
  - [Authentication](#authentication)
  - [GET /health](#get-health)
  - [POST /posts](#post-posts)
  - [GET /posts](#get-posts)
  - [POST /posts/{post_id}/upvote](#post-postspost_idupvote)
  - [POST /posts/{post_id}/downvote](#post-postspost_iddownvote)
  - [PATCH /posts/{post_id}/privacy](#patch-postspost_idprivacy)
  - [WebSocket /ws/posts](#websocket-wsposts)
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
  entities, repository `Protocol`s, PostgreSQL/in-memory implementations, and
  the shared connection helper.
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
`created_at` remains database-managed and is not needed in these projections.
PostgreSQL maps selected columns directly with psycopg's typed `class_row`;
the in-memory implementation uses the same entities. Only `AccountEntity`
crosses the current-user dependency into posts/response mapping. API responses
use safe account/post projections rather than `UserEntity` or the raw token in
`SessionResult`. Database tables,
indexes, existing rows, 14-day expiry, and atomic password-change revocation
are unchanged; no migration is required.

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

```
main.py                          # thin: imports and re-exports the app from application/belief_application.py

application/
  belief_application.py          # composition root: builds the FastAPI app, lifespan (schema bootstrap), registers routers
  composition.py                 # per-usecase DI provider functions + the cached repository provider
  config.py                      # get_database_url() — reads DATABASE_URL, with a local dev default
  security.py                    # existing password and opaque-session cryptographic helpers
  tests/
    belief/
      auth/
        test_auth_controller.py
      posts/                     # integration tests through the posts controller (HTTP), via FastAPI TestClient
        test_posts_controller.py
        test_posts_realtime.py     # ordered transport delivery and non-blocking session lookup
        conftest.py               # autouse fixture overriding usecase dependencies with an in-memory repository
      health/
        test_health_controller.py
    beliefdb/
      auth/
        test_postgres_auth_repository.py # typed row mapping, expiry/revocation; isolated *_test DB only
      posts/
        test_in_memory_posts_repository.py   # unit test of in-memory storage behavior
        test_postgres_posts_repository.py    # real-DB tier, self-skips if no DB reachable
    test_composition.py            # tests the DI provider functions in composition.py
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
        test_upvote_post_usecase.py
        test_downvote_post_usecase.py
        test_post_visibility_usecases.py
      health/
        test_health_check_usecase.py

adapter/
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
    beliefdb/                      # db table entities, repository ports, AND their implementations
      auth/
        entity/
          account_entity.py        # non-secret AccountEntity projection
          user_entity.py           # immutable internal UserEntity with password hash
          session_entity.py        # immutable SessionEntity digest/user/expiry
        repository/
          auth_repository.py       # AuthRepository Protocol port
          postgres_auth_repository.py
          in_memory_auth_repository.py
      posts/
        entity/
          post_entity.py           # PostEntity dataclass, mirrors the posts table row
        repository/
          posts_repository.py      # PostsRepository Protocol port
          postgres_posts_repository.py   # PostgresPostsRepository — real PostgreSQL implementation
          in_memory_posts_repository.py  # InMemoryPostsRepository — in-memory test double
      connection.py                # get_connection() — psycopg connection helper (not subdomain-specific)

tests/
  smoke/                           # external HTTP checks; see conventions.md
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
> - Swagger UI: http://127.0.0.1:8000/docs
> - ReDoc: http://127.0.0.1:8000/redoc
>
> FastAPI generates both pages from the routes and docstrings.

### GET /health

Service liveness is handled by `adapter/web/belief/health/health_controller.py`
and `core/belief/health/health_check_usecase.py`; it returns
`{"status":"ok"}`. See the shared [endpoint list](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#api-endpoints).

### Authentication

Routes in `adapter/web/belief/auth/auth_controller.py` delegate account/session
operations to the auth usecases; `auth_dependencies.py` resolves the current
account for HTTP and WebSocket handlers. Credential, cookie, validation, and
status semantics are defined by the shared
[session and authentication contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#session-and-authentication).

### POST /posts

`posts_controller.py` handles multipart upload validation and local file
transport, then delegates post creation to
`core/belief/posts/create_post_usecase.py`. The owner is derived from the resolved
session; anonymous display does not discard internal ownership. The shared
[posts and permissions contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions)
defines the wire behavior. The BE upload implementation accepts up to 10 MiB and
serves `/uploads/...` through an authorization-aware route, not a public static
mount; deployment proxy details are in [dev.md](dev.md#vm-deployment).

### GET /posts

`ListPostsUsecase` returns posts visible to the caller. Authorization filtering
is performed by the backend; the shared
[posts contract](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/api-contract.md#posts-and-permissions)
defines visibility and response behavior.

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
and [BE runbook](dev.md#vm-deployment).

## Important functions and signatures

### Authentication and visibility entry points

`RegisterUsecase`, `LoginUsecase`, `ChangePasswordUsecase`, `LogoutUsecase`, and
`ResolveSessionUsecase` each receive their matching narrow adapter and the
framework-free `AuthSecurity` protocol. Request DTOs are nested in each usecase;
composition factories in `application/composition.py` wire the usecases to the
repository. `SessionResult` carries the safe `AccountEntity` plus a raw token
only for cookie transport. Persistence stores only the token digest in
`SessionEntity`; `UserEntity` carries the password hash, while
`AccountEntity` is the non-secret projection. PostgreSQL maps selected columns
with psycopg `class_row`, matching the in-memory implementation. Password
replacement retains the current session digest and atomically revokes the
account's other sessions. The schema, indexes, existing rows and 14-day expiry
remain unchanged; no migration is required.

`UpdatePostPrivacyUsecase` owns the ownership-guarded privacy change and
missing-versus-forbidden decision. `ViewPostImageUsecase` authorizes access to
an associated post's image; the web adapter maps denial to the same 404 as a
missing image. See [conventions.md](conventions.md#transport-and-data-boundaries)
for required boundaries and safe projection rules.

`UsernameTakenError` maps to 409; invalid credentials and authentication-required
errors map to 401. Missing/invalid optional sessions resolve to anonymous rather
than raising. Privacy maps missing posts to 404 and non-owners to 403.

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

`PostEntity` mirrors the persisted post row. `PostsRepository` is the storage
port implemented by `PostgresPostsRepository` and `InMemoryPostsRepository`;
each operation-specific adapter exposes only the methods its usecase needs.
Composition providers wire each adapter to the process-wide repository.
`PostgresPostsRepository.ensure_schema()` is called in FastAPI's lifespan and
creates account/session/posts/votes tables while adding ownership/privacy
columns to existing schemas. Repository SQL is parameterized through
`adapter/db/beliefdb/connection.py`. Votes are one row per account/post and
toggle, switch, or remove; legacy anonymous voter rows remain countable. The
repository argument name `voter_id` remains for compatibility, though routes
pass authenticated account IDs; visitors can list but cannot vote.

Test tiers, dependency overrides and isolated-database safeguards are maintained
in [testing conventions](conventions.md#testing-conventions); runnable commands
are in [dev.md](dev.md#run-tests).

## Tech stack and versions

The repo pins the following versions in `../requirements.txt`:

- Python: development prerequisite 3.11+; CI/Ruff target 3.14; production
  runtime 3.12, checked by the CI compatibility job (see
  [conventions.md](conventions.md#tooling-and-python-compatibility))
- Password hashing: Argon2id (`argon2-cffi`)
- FastAPI: 0.141.1
- Uvicorn: 0.52.4
- psycopg (with the `binary` extra): 3.3.5
- pytest: 9.1.1
- httpx: 0.28.1
- mypy: 2.3.1
- Ruff: 0.16.6
- python-multipart: (pinned in `../requirements.txt`) — required by FastAPI for parsing `multipart/form-data`, used by `POST /posts`'s optional image upload

Development-only tooling (`../requirements-dev.txt`): pytest-cov 7.1.0, pre-commit 4.6.2.

## Future extension points

Once the project grows, this repo will likely add:

- additional subdomain modules mirroring `posts` (e.g. comments) under `core/belief/`, `adapter/db/belief/` (per-usecase adapters) + `adapter/db/beliefdb/` (entities/ports/implementations), and `adapter/web/belief/`
- a real migration tool (e.g. Alembic) if the `CREATE TABLE IF NOT EXISTS` bootstrap in `PostgresPostsRepository.ensure_schema()` stops being enough
- a Postgres service in CI so `application/tests/beliefdb/posts/test_postgres_posts_repository.py` runs there too, instead of only locally
- shared publish/subscribe infrastructure for WebSocket events if the backend ever scales beyond the current single-process deployment
- moving uploaded post images from local/VM disk (`{{ upload_dir }}`) to object storage (e.g. MinIO/S3) if the app ever needs to scale beyond the single production VM (the current deployment — see [VM deployment](dev.md#vm-deployment) — uses a persistent directory on that VM, which is sufficient for a single-instance deployment but wouldn't be shared across multiple app instances)

## AI-assisted work

AI tooling was used to generate much of this repository's code, configuration, and documentation, including this file. See the [AI Usage section in README.md](../README.md#ai-usage) for the full breakdown of what was AI-written versus AI-assisted. Human review is still required before code or documentation is treated as project truth.
