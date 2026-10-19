# BELIEF Backend Conventions

This is the repository's contributor guide for project structure, code, and
development practices. Use [design.md](design.md) for architecture context and
API behavior, [dev.md](dev.md) for setup, commands, CI, and deployment, and the
shared [BELIEF branching policy](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md)
for cross-repository workflow requirements.

## Table of contents

- [Project structure and architecture](#project-structure-and-architecture)
- [Python code conventions](#python-code-conventions)
- [Transport and data boundaries](#transport-and-data-boundaries)
- [Testing conventions](#testing-conventions)
- [Async and realtime behavior](#async-and-realtime-behavior)
- [Metrics and observability](#metrics-and-observability)
- [Tooling and Python compatibility](#tooling-and-python-compatibility)
- [Development and configuration hygiene](#development-and-configuration-hygiene)

## Project structure and architecture

The backend is a single service organized into root-level `core/`, `adapter/`,
and `application/` packages, with the `belief` feature namespace and
`beliefdb` storage namespace:

- `core/belief/<feature>/` contains framework-free usecases, one usecase class
  per operation. A usecase owns orchestration and decision-making, not HTTP or
  database behavior. Put a structured usecase input in a nested `RequestDto`
  class in that usecase module; there is no separate request-DTO module.
- `adapter/db/belief/<feature>/` contains one narrow, usecase-specific adapter
  class per operation. Each wraps the feature's repository and delegates only
  the storage operation(s) that usecase needs.
- `adapter/db/beliefdb/<feature>/` contains typed entities and the feature's
  single PostgreSQL repository (`PostsRepository`, `AuthRepository`). There is
  no separate `Protocol` port or in-memory copy: tests mock the repository
  class itself. SQL and storage implementations belong here, not in usecases
  or web controllers.
- `adapter/web/belief/<feature>/` contains inbound controllers and response
  DTOs. Controllers translate transport input into usecase requests and map
  usecase outcomes back to transport responses.
- `application/composition.py` wires repositories, adapters, and usecases;
  `application/belief_application.py` assembles the FastAPI app. Keep business
  decisions out of both composition modules.

`core/` must not import FastAPI, Starlette, psycopg, or other framework and
infrastructure packages. For the detailed architecture narrative and current
folder tree, see [design.md](design.md#architecture-pattern-hexagonal-ports--adapters-organized-as-core--adapter--application).

Follow the existing singular, descriptive module naming pattern, including
`*_usecase.py`, `*_adapter.py`, `*_controller.py`, `*_repository.py`,
`*_entity.py`, and response modules such as `post_response.py`. Names should
describe the operation or role and match the class they contain, for example
`CreatePostUsecase` in `create_post_usecase.py`,
`CreatePostAdapter` in `create_post_adapter.py`, and
`PostsRepository` in `posts_repository.py`. Don't prefix modules or classes
with a storage technology (`postgres_`, `in_memory_`) while there is only one
implementation.

## Python code conventions

- Provide full parameter and return type annotations on function signatures
  and public interfaces. The project runs mypy over `core`, `adapter`,
  `application`, and `main.py`; its current invocation does not enable strict
  mode or require annotations through explicit flags.
- Every public class and function needs a Google-style docstring. Document
  intent and relevant `Args:`, `Returns:`, and `Raises:` sections rather than
  repeating a signature.
- Use descriptive `snake_case` for modules, functions, and variables, and
  `PascalCase` for classes. Use `UPPER_SNAKE_CASE` for constants.
- Follow Ruff's configured 88-character line length, double-quoted strings,
  space indentation, and import sorting. The formatter and lint rules are
  configured in `pyproject.toml`; do not substitute personal formatter settings
  for the repository configuration.

Test modules mirror the production modules under their test tier and begin
with `test_`, such as `core/tests/belief/posts/test_create_post_usecase.py` for
`core/belief/posts/create_post_usecase.py`. Test functions begin with
`test_` and describe the behavior being verified, for example
`test_register_creates_account_and_httponly_session`.

## Transport and data boundaries

Controllers stay thin: parse and validate transport input, delegate business
operations to usecases, then handle HTTP status/response mapping, cookies,
files, and transport event publication. Account, authorization, and post
visibility decisions belong in usecases, not controllers.

Authentication uses immutable, typed `UserEntity`, `AccountEntity`, and
`SessionEntity` projections. `UserEntity` contains the password hash;
`AccountEntity` is the non-secret identity projection; `SessionEntity` stores
the token digest and expiry, never the raw browser token. Convert to explicit
safe response projections. Never serialize `UserEntity` or a `SessionResult`
containing its raw token into JSON; raw tokens are only for cookie transport.

`UpdatePostPrivacyUsecase` owns the ownership-guarded privacy change and
missing-versus-forbidden decision. `ViewPostImageUsecase` owns authorization
for an associated post's image. The controller may perform file transport,
but must delegate access decisions.

## Testing conventions

Keep the test pyramid centered on framework-free usecase unit tests:

- `core/tests/belief/<feature>/` exercises usecases directly with their
  usecase-specific adapters wrapped around repository mocks. Inject
  deterministic security collaborators where appropriate.
- `application/tests/belief/<feature>/` exercises HTTP and WebSocket routing,
  validation, cookies and dependency wiring through FastAPI's `TestClient`.
  Its `conftest.py` overrides the repository and usecase providers with the
  same repository mocks, and `sign_in` gives a client a session cookie the
  mocked `AuthRepository` resolves.
- `application/tests/beliefdb/<feature>/` tests the repositories' SQL against
  a mocked psycopg connection (the `db` fixture): issued statements,
  parameters, commits and row mapping.
- `tests/smoke/` makes real HTTP requests to an already-running instance. The
  `smoke` marker is excluded from the default pytest run.

No test needs a database. Shared fixtures live in the `testsupport` package
and are registered by the root `conftest.py`:

- `posts_repository` / `auth_repository` are `create_autospec(...)` mocks of
  the real repository classes, so calling a method or argument the repository
  doesn't have fails the test. Configure `return_value`/`side_effect` with the
  rows the database would return and assert the calls made.
- `make_post(**overrides)` builds a `PostEntity` with defaults.
- `db` patches `get_connection()` in both repository modules with a mocked
  connection; `db.statements()` and `db.params()` return what was executed.
- `recorded_metrics` swaps the OpenTelemetry instruments for ones backed by an
  in-memory reader; `value(name, **labels)` and `histogram(name, **labels)`
  read back what the test recorded.

Import fixture *types* (`MakePost`, `FakeDb`, `SignIn`, `RecordedMetrics`) from `testsupport`,
never from a `conftest.py`. Mocks can't prove that the SQL itself behaves as
intended (e.g. vote toggling against real rows); check that manually against
the local dev database when changing queries.

Coverage is measured with branch coverage over `core/`, `adapter/`,
`application/`, and `main.py`, with a 90% minimum. The only exclusion is
`tests/smoke/*`. CI combines unit and integration coverage before checking
the threshold. Local coverage commands and CI behavior are documented in [dev.md](dev.md#run-code-coverage)
and [dev.md](dev.md#gitlab-cicd-build-test-deploy-and-smoke-stages).

## Async and realtime behavior

WebSocket post updates use an ordered queue per connection. Keep each
connection's delivery sequential, and run synchronous database lookups via
`asyncio.to_thread` so they do not block the event loop. Revalidate a
connection's session before delivering each event. Fetch the post for that
viewer and shape it through `PostResponse`; private posts and viewer-specific
fields must not disclose data to unauthorized connections or expose internal
owner identifiers.

## Metrics and observability

- Define instruments once in `adapter/observability/belief_metrics.py` with the
  OpenTelemetry API, and record them from web adapters through
  `get_metrics()`. Core usecases do not record metrics.
- Labels must come from a small, fixed set (`direction`, `result`,
  `content_type`, route *templates*). Never label with usernames, user/post/
  session ids, raw URLs, error messages or timestamps.
- Record durations in seconds (`unit="s"`) and sizes in bytes (`unit="By"`),
  and give every histogram explicit bucket boundaries in that unit.
- Pick the type from the data: only-increasing totals are counters, values
  that go up and down are UpDownCounters (gauges), distributions are
  histograms. Don't add a second HTTP duration histogram: FastAPI already
  exports `http.server.request.duration`.
- Add every new instrument to the catalogue in
  [design.md](design.md#metrics) and cover it with `recorded_metrics`.

## Tooling and Python compatibility

Ruff is configured in `pyproject.toml` with an explicit, curated rule set:
`E`, `W`, `F`, `I`, `UP`, `B`, `C4`, `SIM`, `N`, `RUF`, `PTH`, `PT`, `S`,
`ARG`, and `PERF`. `TRY003` is ignored; Bandit's `S101` is allowed in tests.
The formatter uses double quotes, spaces, an 88-character line length, and
`target-version = "py314"`. Pre-commit runs whitespace/end-of-file checks, a
gitleaks secret scan and Ruff lint/format hooks on staged files.

CI runs build, lint, type-check, and test jobs on Python 3.14, matching Ruff's
configured target. A separate Python 3.12 compatibility job installs runtime
dependencies, byte-compiles the application, and imports the app entry point.
Production uses Python 3.12 on the VM. The compatibility job checks that
runtime; it does not upgrade or change the deployment interpreter. The
development guide lists Python 3.12 or newer (3.14 recommended) as a prerequisite.

CI also includes GitLab's SAST and Secret Detection templates, and a blocking
gitleaks `secrets-scan` job; pre-commit runs gitleaks on staged files. SonarQube or
SonarCloud is optional and not configured. There is no Dependency Scanning
job configured in this repository.

Mypy is invoked as `python -m mypy core adapter application main.py` without
additional CLI flags. There is no mypy-specific section in `pyproject.toml`
or separate mypy configuration file, so do not describe the current setup as
strict or assume extra checks beyond this invocation.

## Development and configuration hygiene

Use the setup, test, format, lint, type-check, pre-commit, and CI commands in
[dev.md](dev.md). Keep `.env` local (it is ignored by Git); use
`.env.example` as the non-secret template. Never commit credentials, session
tokens, private keys, or production connection strings. Production secrets
are supplied through masked/protected GitLab CI/CD variables and runtime
environment configuration; committed Ansible variables may reference secret
variable names, but must not contain their values.

Use the cross-repository [branching policy](https://gitlab.cs.ut.ee/devops/teams/belief/belief-docs/-/blob/main/docs/branching.md)
as the authority for branch lifetime, reviews, commits, and merge requirements.
Repository-specific branch examples and check commands are in the
[README](../README.md#branching--merge-strategy) and
[development workflow](dev.md#development-workflow).
