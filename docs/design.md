# BELIEF Backend Design

## Table of contents

- [Project scope](#project-scope)
- [Service topology: monolith](#service-topology-monolith)
- [Architecture pattern: hexagonal (ports & adapters), organized as core / adapter / application](#architecture-pattern-hexagonal-ports--adapters-organized-as-core--adapter--application)
- [Folder structure](#folder-structure)
- [Testing strategy](#testing-strategy)
- [Code and test writing standards](#code-and-test-writing-standards)
- [API endpoints](#api-endpoints)
  - [GET /health](#get-health)
  - [POST /posts](#post-posts)
  - [GET /posts](#get-posts)
  - [POST /posts/{post_id}/upvote](#post-postspost_idupvote)
  - [POST /posts/{post_id}/downvote](#post-postspost_iddownvote)
- [Important functions and signatures](#important-functions-and-signatures)
- [Tech stack and versions](#tech-stack-and-versions)
- [Future extension points](#future-extension-points)
- [AI-assisted work](#ai-assisted-work)

## Project scope

This repository contains the backend service for the BELIEF project. The frontend lives in a separate repository (`belief-FE`), and this backend is intentionally scoped to the API needed by that frontend.The health check and posts endpoints (create, list, upvote, downvote) are implemented; the architecture below is the standard to follow as further features (users, comments) are added.

## Service topology: monolith

The backend is a **single deployable monolith**, not a set of microservices. Internal modularity comes from the hexagonal (ports & adapters) layering (below) rather than from splitting into separately deployed services. This is the right fit while there is one team and one small domain; if a bounded context later needs independent scaling, deployment, or a different tech stack, it can be extracted into its own service without redesigning the core logic, because that logic is already decoupled from delivery mechanisms.

## Architecture pattern: hexagonal (ports & adapters), organized as core / adapter / application

The backend follows a **hexagonal (ports & adapters)** architecture: business logic (`core`) depends only on ports (`Protocol` interfaces and narrow, usecase-specific adapter classes), never on concrete infrastructure, and concrete infrastructure (`adapter`) implements/calls those ports from the outside. This is organized into three root-level packages — `core`, `adapter`, `application` — plus a repeated `belief`/`beliefdb` subdomain namespace inside them (today there's a single subdomain, `posts`, alongside a trivial `health` one; more subdomains are added the same way as the product grows).

- **`core/`** holds usecases — framework-free business logic, one class per operation (e.g. `CreatePostUsecase`, `UpvotePostUsecase`). Usecases must never import FastAPI, Starlette, psycopg, or any other framework/infrastructure package. Each usecase depends on a narrow, usecase-specific **adapter** class (e.g. `CreatePostAdapter`) rather than the full repository port, so its dependency surface is exactly the one operation it needs. Where a usecase takes structured input, its request shape is a `RequestDto` nested inside the usecase class itself — there is no separate request-DTO module.
- **`adapter/`** holds everything that connects the core to the outside world, split by direction:
  - **`adapter/web/`** — inbound HTTP adapters ("controllers", one per subdomain) that translate HTTP requests into usecase calls and map results back onto HTTP responses/status codes. A response DTO (e.g. `PostResponse`) lives in a file next to its controller and knows how to build itself `from_entity()`.
  - **`adapter/db/`** — outbound database adapters, split further into:
    - **`adapter/db/belief/`** — one thin, **usecase-specific adapter class** per operation (e.g. `CreatePostAdapter`, `ListPostsAdapter`, `UpvotePostAdapter`, `DownvotePostAdapter`). Each is constructed with a `PostsRepository` and exposes exactly the single method its usecase needs, delegating straight through to the repository. This is the layer usecases actually depend on.
    - **`adapter/db/beliefdb/`** — the real data-access layer: an `entity/` folder holding the DB table entity (e.g. `PostEntity`, a plain dataclass mirroring the `posts` row), and a `repository/` folder holding both the repository `Protocol` port (e.g. `PostsRepository`) *and* its concrete implementations (`PostgresPostsRepository`, `InMemoryPostsRepository`). The shared, non-subdomain-specific `connection.py` also lives here, since it's needed by the repository implementations.
- **`application/`** is the composition root: `application/belief_application.py` builds the FastAPI app (CORS, lifespan schema bootstrap, router registration); `application/composition.py` holds the dependency-injection provider functions (`get_create_post_usecase()`, etc.) that build the repository, wrap it in the matching usecase-specific adapter, and wire the result into the usecase; `application/config.py` holds environment-based configuration (`get_database_url()`). Root `main.py` is a thin re-export of the FastAPI `app` object, kept only so `uvicorn main:app` continues to work from the repo root.

This is still hexagonal architecture end-to-end — it was chosen over a flatter `app/{domain,adapters}` layout (used in an earlier iteration of this repo) to make the db-entity/port/implementation triad independently discoverable in one place (`beliefdb`), while giving each usecase its own narrow, purpose-built adapter (`belief`) instead of depending on the full repository interface — and to give each subdomain a predictable, mirrored shape across `core`, `adapter/web`, and `adapter/db/belief`/`adapter/db/beliefdb` as more subdomains are added.

Rules for this pattern in this repo:
- `core/` must never import FastAPI, Starlette, psycopg, or any other framework/infrastructure package.
- `adapter/web/` may import FastAPI and `core` usecases; it may not talk to a database directly.
- `adapter/db/belief/` holds one usecase-specific adapter class per operation, each depending on the `PostsRepository` port declared in `adapter/db/beliefdb/<subdomain>/repository/` and delegating to it. It contains no SQL and no storage logic of its own.
- `adapter/db/beliefdb/` holds the entity, the port, and the concrete repository implementations (Postgres, in-memory) — this is the only layer allowed to contain SQL/psycopg code or in-memory storage logic.
- `application/belief_application.py` and `application/composition.py` contain no business logic — only app assembly and dependency wiring.

## Folder structure

```
main.py                          # thin: imports and re-exports the app from application/belief_application.py

application/
  belief_application.py          # composition root: builds the FastAPI app, lifespan (schema bootstrap), registers routers
  composition.py                 # per-usecase DI provider functions + the cached repository provider
  config.py                      # get_database_url() — reads DATABASE_URL, with a local dev default
  tests/
    belief/
      posts/                     # integration tests through the posts controller (HTTP), via FastAPI TestClient
        test_posts_controller.py
        conftest.py               # autouse fixture overriding usecase dependencies with an in-memory repository
      health/
        test_health_controller.py
    beliefdb/
      posts/
        test_in_memory_posts_repository.py   # unit test of in-memory storage behavior
        test_postgres_posts_repository.py    # real-DB tier, self-skips if no DB reachable
    test_composition.py            # tests the DI provider functions in composition.py
    test_config.py

core/                             # usecases — framework-free business logic
  belief/
    posts/
      create_post_usecase.py      # CreatePostUsecase, with a nested RequestDto
      list_posts_usecase.py       # ListPostsUsecase
      upvote_post_usecase.py      # UpvotePostUsecase, with a nested RequestDto
      downvote_post_usecase.py    # DownvotePostUsecase, with a nested RequestDto
    health/
      health_check_usecase.py     # HealthCheckUsecase
  tests/
    belief/
      posts/
        test_create_post_usecase.py
        test_list_posts_usecase.py
        test_upvote_post_usecase.py
        test_downvote_post_usecase.py
      health/
        test_health_check_usecase.py

adapter/
  web/
    belief/
      posts/
        posts_controller.py       # FastAPI router; maps HTTP <-> usecase calls
        post_response.py          # PostResponse DTO, with a from_entity() classmethod
      health/
        health_controller.py      # FastAPI router; self-contained dependency provider (no repository needed)
        health_response.py        # HealthResponse DTO
  db/
    belief/                       # one thin, usecase-specific adapter class per operation
      posts/
        create_post_adapter.py    # CreatePostAdapter — wraps PostsRepository.create_post
        list_posts_adapter.py     # ListPostsAdapter — wraps PostsRepository.list_posts
        upvote_post_adapter.py    # UpvotePostAdapter — wraps PostsRepository.upvote
        downvote_post_adapter.py  # DownvotePostAdapter — wraps PostsRepository.downvote
    beliefdb/                      # db table entities, repository ports, AND their implementations
      posts/
        entity/
          post_entity.py           # PostEntity dataclass, mirrors the posts table row
        repository/
          posts_repository.py      # PostsRepository Protocol port
          postgres_posts_repository.py   # PostgresPostsRepository — real PostgreSQL implementation
          in_memory_posts_repository.py  # InMemoryPostsRepository — in-memory test double
      connection.py                # get_connection() — psycopg connection helper (not subdomain-specific)

tests/
  smoke/                           # unaffected by this layering — see Testing strategy below
```

When adding a new feature, mirror this shape, as done for posts: an entity + port + implementations under `adapter/db/beliefdb/<feature>/`, one usecase-specific adapter per operation under `adapter/db/belief/<feature>/`, one usecase class per operation under `core/belief/<feature>/` (with request DTOs nested inside, depending on the matching adapter), a controller + response DTO under `adapter/web/belief/<feature>/`, DI providers added to `application/composition.py`, and matching test folders under `core/tests/belief/<feature>/` and `application/tests/belief/<feature>/` (plus `application/tests/beliefdb/<feature>/` for repository tests).

## Testing strategy

Tests follow the **test pyramid**:
- **Usecase unit tests** (`core/tests/belief/`) exercise usecases directly, with no HTTP layer and no FastAPI `TestClient`, and no real database — each usecase is tested against its own usecase-specific adapter (e.g. `CreatePostAdapter`) wrapping `InMemoryPostsRepository`. These should make up the majority of the suite, since usecase logic is where most decision-making lives (e.g. the anonymous-author default in `CreatePostUsecase`).
- **Controller integration tests** (`application/tests/belief/`) exercise the wired application through FastAPI's `TestClient`, covering routing, request/response shape, and dependency wiring. These also use `InMemoryPostsRepository`, wrapped in the matching usecase-specific adapters (via a `dependency_overrides` fixture in `application/tests/belief/posts/conftest.py`) rather than a real database, so this tier stays fast and doesn't require Postgres to be running.
- **DB-adapter tests** (`application/tests/beliefdb/posts/`) come in two tiers: a fast unit-test tier (`test_in_memory_posts_repository.py`) exercising `InMemoryPostsRepository`'s storage behavior directly, and a real-database tier (`test_postgres_posts_repository.py`) exercising `PostgresPostsRepository` against a real local PostgreSQL database (see `docs/dev.md` for setup). The latter automatically skips itself (`pytest.mark.skipif`) when no database is reachable, so CI — which doesn't run a Postgres service yet — stays green without needing one; developers with a local database get real coverage of the SQL.
- **Smoke tests** (`tests/smoke/`) make real HTTP calls (via `httpx`) against an already-running instance (local or deployed, selected via `BASE_URL`), proving the process actually starts and serves traffic — something unit/integration tests can't verify since they run in-process. They are excluded from the default `pytest` run (see `docs/dev.md`) and only prove the app is *up*, not that its logic is correct; the initial suite covers `GET /health` and is expected to grow alongside the deploy pipeline as more endpoints go live. This tier makes HTTP calls only and has no internal import paths, so it is unaffected by the `core`/`adapter`/`application` layering.

**Coverage target: 90% minimum**, enforced via `fail_under = 90` in `pyproject.toml`'s `[tool.coverage.report]`, measured across the combined unit + integration suites (see `docs/dev.md` for how CI combines them). This applies to application code (`core/`, `adapter/`, `application/`, and `main.py`), not to the tests themselves; smoke tests are excluded from coverage measurement since they don't run in-process. See `docs/dev.md` for the commands to run each suite and generate coverage reports.

## Code and test writing standards

- **Type hints are required** on all function signatures; `mypy` enforces this in CI.
- **Docstrings** use Google style (`Args:` / `Returns:` sections) and are required on public classes and functions, describing intent, not restating the signature.
- **Naming**: modules are singular and descriptive (`*_usecase.py`, `*_controller.py`, `*_repository.py`); test files mirror the module they test (`test_health_check_usecase.py` tests `health_check_usecase.py`) and test functions start with `test_` and describe the behavior under test (`test_get_status_returns_ok`), not the method name alone.
- **No framework imports in `core/`** — this is enforced by convention and code review, not tooling, until the codebase is large enough to warrant an import-linter rule.
- Formatting and linting are enforced by Ruff (`pyproject.toml`); see `docs/dev.md` for local commands.

## API endpoints

> 📖 **Live interactive docs:** the markdown below is hand-written and kept in sync manually. For an always-accurate, click-through view of every endpoint (generated automatically by FastAPI from the route definitions and docstrings), run the app (see `docs/dev.md`) and open:
> - Swagger UI: http://127.0.0.1:8000/docs
> - ReDoc: http://127.0.0.1:8000/redoc
>
> These pages only exist while the app is running — there is no static/clickable equivalent inside a markdown file.

### GET /health

Purpose: confirm that the service is up and responding.

Handled by `adapter/web/belief/health/health_controller.py`, backed by `core/belief/health/health_check_usecase.py`.

Return shape:

```json
{"status": "ok"}
```
### POST /posts

Purpose: create a new post, optionally with an attached image.

Handled by `adapter/web/belief/posts/posts_controller.py`, backed by `core/belief/posts/create_post_usecase.py`.

Request: `multipart/form-data` (not JSON — required to support the optional file), with fields:

```
title: string (required; whitespace-trimmed, non-empty, at most 75 characters — a 400 is returned otherwise)
content: string (optional; required only if `image` is not provided — a 400 "Either content or an image is required" is returned if both are missing)
author: string (optional, defaults to "anonymous")
image: file (optional; must be image/png, image/jpeg, image/webp, or image/gif; maximum 10 MiB — a 400 is returned for unsupported types and 413 if too large)
```

Return shape (status 201):

```json
{"id": 1, "title": "string", "content": "string", "author": "string", "upvotes": 0, "downvotes": 0, "image_url": "string or null", "user_vote": "string or null"}
```

`user_vote` is `"up"`, `"down"`, or `null` depending on whether the requesting client (identified by the `voter_id` cookie below) has already voted on this post — for a freshly created post it is always `null`.

Uploaded images are saved to disk under `{{ upload_dir }}/posts/` (created automatically if missing; a configurable path — see `application/config.py:get_upload_dir()` — defaulting to `uploads/` locally and a persistent `/var/lib/belief/uploads` directory in production) and served back via a static file mount at `/uploads/...`. `image_url` in responses is built by `PostResponse.from_entity()` as `{{ public_base_url }}/uploads/...`, where `PUBLIC_BASE_URL` defaults to `http://127.0.0.1:8000` locally and is set to an empty string in production so the URL is same-origin-relative (`/uploads/...`), correctly resolved through Nginx — see [VM deployment](dev.md#vm-deployment) and [Future extension points](#future-extension-points).

> **Voter identity cookie:** every response from `GET /posts`, `POST /posts/{post_id}/upvote`, and `POST /posts/{post_id}/downvote` sets (or reads back) an HTTP-only `voter_id` cookie (1 year max-age, `samesite=lax`), generated the first time a client hits any posts endpoint (`_get_or_create_voter_id` in `posts_controller.py`). This id is the only thing used to attribute votes to a "user" — there is no authentication.

### GET /posts

Purpose: list all posts, newest first.

Return shape (status 200): a JSON array of post objects, same shape as above — each annotated with `user_vote` for the requesting client's `voter_id`.

### POST /posts/{post_id}/upvote

Purpose: register (or toggle) the requesting client's upvote on a post.

Returns the updated post (status 200), or a 404 with `{"detail": "Post not found"}` if the id doesn't exist. Voting is per-`voter_id`, not a simple shared counter: voting the same direction again removes the vote (toggle-off); voting the opposite direction switches it (the previous count is decremented and the new one incremented).

### POST /posts/{post_id}/downvote

Purpose: register (or toggle) the requesting client's downvote on a post.

Returns the updated post (status 200), or a 404 with `{"detail": "Post not found"}` if the id doesn't exist. Same per-voter toggle/switch semantics as upvote, above.

> **Note:** posts and votes are persisted in PostgreSQL (tables `posts` and `votes`, bootstrapped at app startup — see `docs/dev.md`), so they survive restarts. Votes are tracked per `voter_id` (one row per post/voter pair in `votes`), which is how the toggle/switch behavior above is implemented — there is no user authentication, so `voter_id` is only as durable as the cookie.

> **CORS:** the backend allows requests from `http://localhost:4200` (the frontend's local dev server) via `CORSMiddleware` in `application/belief_application.py`. Add additional origins there as deployed environments are added.

## Important functions and signatures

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

```python
# adapter/db/beliefdb/posts/entity/post_entity.py
@dataclass
class PostEntity:
    """A single post row from the `posts` table."""

    id: int
    title: str
    content: str
    author: str
    upvotes: int
    downvotes: int
    image_path: str | None = None
    user_vote: str | None = None
```

```python
# adapter/db/beliefdb/posts/repository/posts_repository.py
class PostsRepository(Protocol):
    """Storage port implemented by the concrete repositories below; usecase-specific
    adapters in adapter/db/belief/posts/ depend on this port, not the usecases directly."""

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity: ...
    def list_posts(self, voter_id: str) -> list[PostEntity]: ...
    def get(self, post_id: int) -> PostEntity | None: ...
    def upvote(self, post_id: int, voter_id: str) -> PostEntity | None: ...
    def downvote(self, post_id: int, voter_id: str) -> PostEntity | None: ...
```

`voter_id` is used to look up (and, for upvote/downvote, record/toggle) the caller's own vote per post — see the [API endpoints](#api-endpoints) section above for the toggle/switch semantics.

```python
# adapter/db/belief/posts/create_post_adapter.py
class CreatePostAdapter:
    """Usecase-specific adapter; the only thing CreatePostUsecase depends on."""

    def __init__(self, repository: PostsRepository) -> None:
        """Delegate to the given repository (in-memory or PostgreSQL)."""

    def create_post(
        self, title: str, content: str, author: str, image_path: str | None = None
    ) -> PostEntity:
        """Call PostsRepository.create_post and return its result."""


# ListPostsAdapter.list_posts, UpvotePostAdapter.upvote, DownvotePostAdapter.downvote
# follow the same one-method-per-adapter shape.
```

```python
# core/belief/posts/create_post_usecase.py
class CreatePostUsecase:
    @dataclass
    class RequestDto:
        title: str
        content: str
        author: str | None = None
        image_path: str | None = None

    def __init__(self, adapter: CreatePostAdapter) -> None:
        """Create posts through the given usecase-specific adapter."""

    def execute(self, request: "CreatePostUsecase.RequestDto") -> PostEntity:
        """Create a new post. Empty or missing author defaults to "anonymous"."""
```

```python
# core/belief/posts/list_posts_usecase.py
class ListPostsUsecase:
    @dataclass
    class RequestDto:
        voter_id: str

    def execute(self, request: "ListPostsUsecase.RequestDto") -> list[PostEntity]:
        """Return all posts, newest first, annotated with the caller's own vote."""
```

```python
# core/belief/posts/upvote_post_usecase.py / downvote_post_usecase.py
class UpvotePostUsecase:  # DownvotePostUsecase is the mirror image
    @dataclass
    class RequestDto:
        post_id: int
        voter_id: str

    def execute(self, request: "UpvotePostUsecase.RequestDto") -> PostEntity | None:
        """Register/toggle the caller's upvote on a post. Returns None if the id doesn't exist."""
```

```python
# adapter/db/beliefdb/posts/repository/postgres_posts_repository.py
class PostgresPostsRepository(PostsRepository):
    def ensure_schema(self) -> None:
        """Create the `posts` table if missing, add the `title`/`image_path` columns
        if an older table pre-dates them, and create the `votes` table (one row per
        post/voter pair) used for per-voter upvote/downvote tracking. Called on app
        startup via the FastAPI lifespan."""

    # create_post, list_posts, get, upvote, downvote implement the PostsRepository port
    # using parameterized SQL via adapter/db/beliefdb/connection.py's get_connection().
    # upvote/downvote additionally read/write the votes table to toggle/switch a given
    # voter_id's vote on a post rather than blindly incrementing a shared counter.
```

```python
# application/composition.py
def get_create_post_usecase() -> CreatePostUsecase:
    """Build a CreatePostUsecase wired to a CreatePostAdapter, which delegates to the
    real, process-wide PostgresPostsRepository (a FastAPI dependency)."""


# get_list_posts_usecase / get_upvote_post_usecase / get_downvote_post_usecase follow
# the same shape, each with its own adapter (ListPostsAdapter, UpvotePostAdapter, DownvotePostAdapter).
```

```python
# adapter/web/belief/posts/posts_controller.py
@router.post("/posts", status_code=201)
def create_post(
    usecase: CreatePostUsecaseDep,
    title: Annotated[str, Form()],
    content: Annotated[str, Form()] = "",
    author: Annotated[str | None, Form()] = None,
    image: Annotated[UploadFile | None, File()] = None,
) -> PostResponse:
    """Validate title/content-or-image, save any attached image to local disk,
    then create a new post."""


@router.get("/posts")
def list_posts(
    usecase: ListPostsUsecaseDep, voter_id: VoterIdDep
) -> list[PostResponse]:
    """List all posts, newest first, annotated with the caller's own vote."""


@router.post("/posts/{post_id}/upvote")
def upvote_post(
    post_id: int, usecase: UpvotePostUsecaseDep, voter_id: VoterIdDep
) -> PostResponse:
    """Upvote a post (toggle off, or switch, if the caller already voted)."""


@router.post("/posts/{post_id}/downvote")
def downvote_post(
    post_id: int, usecase: DownvotePostUsecaseDep, voter_id: VoterIdDep
) -> PostResponse:
    """Downvote a post (toggle off, or switch, if the caller already voted)."""
```
`voter_id` (`VoterIdDep`) is resolved by `_get_or_create_voter_id`, which reads the `voter_id` cookie or creates and sets a new one — see the [API endpoints](#api-endpoints) section above.
`HealthCheckUsecase.execute` and the posts usecases (`CreatePostUsecase`, `ListPostsUsecase`, `UpvotePostUsecase`, `DownvotePostUsecase`) are the core-level entry points tested in isolation by unit tests (against their usecase-specific adapters wrapping `InMemoryPostsRepository`, in `core/tests/belief/`); the controller handlers above are the HTTP-facing entry points tested by integration tests (`application/tests/belief/`), and `PostgresPostsRepository` is tested directly against a real database in `application/tests/beliefdb/posts/test_postgres_posts_repository.py`.

## Tech stack and versions

The repo pins the following versions in `../requirements.txt`:

- Python: 3.11+ (repo tested against the developer environment's Python 3.14)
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

- additional subdomain modules mirroring `posts` (users, comments, auth) under `core/belief/`, `adapter/db/belief/` (per-usecase adapters) + `adapter/db/beliefdb/` (entities/ports/implementations), and `adapter/web/belief/`
- a real migration tool (e.g. Alembic) if the `CREATE TABLE IF NOT EXISTS` bootstrap in `PostgresPostsRepository.ensure_schema()` stops being enough
- a Postgres service in CI so `application/tests/beliefdb/posts/test_postgres_posts_repository.py` runs there too, instead of only locally
- real user authentication: today's `voter_id` cookie-based vote tracking (toggle/switch upvote/downvote, implemented in `PostgresPostsRepository`/`InMemoryPostsRepository`) is a placeholder for identity — it survives per-browser but isn't tied to an account, doesn't work across devices, and can be reset by clearing cookies
- moving uploaded post images from local/VM disk (`{{ upload_dir }}`) to object storage (e.g. MinIO/S3) if the app ever needs to scale beyond the single production VM (the current deployment — see [VM deployment](dev.md#vm-deployment) — uses a persistent directory on that VM, which is sufficient for a single-instance deployment but wouldn't be shared across multiple app instances)

## AI-assisted work

AI tooling was used to generate much of this repository's code, configuration, and documentation, including this file. See the [AI Usage section in README.md](../README.md#ai-usage) for the full breakdown of what was AI-written versus AI-assisted. Human review is still required before code or documentation is treated as project truth.
