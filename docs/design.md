# BELIEF Backend Design

## Project scope

This repository contains the backend service for the BELIEF project. The frontend lives in a separate repository (`belief-FE`), and this backend is intentionally scoped to the API needed by that frontend. At this stage the only endpoint is a health check; the architecture below is the standard to follow as real features (users, posts, comments) are added.

## Service topology: monolith

The backend is a **single deployable monolith**, not a set of microservices. Internal modularity comes from the hexagonal architecture (below) rather than from splitting into separately deployed services. This is the right fit while there is one team and one small domain; if a bounded context later needs independent scaling, deployment, or a different tech stack, it can be extracted from the `app/` package into its own service without redesigning the domain logic, because that logic is already decoupled from delivery mechanisms.

## Architecture pattern: hexagonal (ports & adapters)

The backend follows **hexagonal architecture**. The domain layer holds business logic with no framework dependencies. Adapters sit around it: *inbound* adapters (HTTP routes) drive the domain from the outside; *outbound* adapters (not needed yet) would let the domain reach infrastructure such as a database. This was chosen over a simple layered approach for stronger decoupling and testability, and over full Clean Architecture (separate use-case/entity layers) to avoid unnecessary ceremony at this scale.

Rules for this pattern in this repo:
- `app/domain/` must never import FastAPI, Starlette, or any other framework/infrastructure package. It should be importable and testable on its own.
- `app/adapters/inbound/` translates a delivery mechanism (currently HTTP) into calls against the domain layer. It may import both FastAPI and the domain layer.
- `app/adapters/outbound/` will hold adapters that implement domain-defined interfaces (ports) to talk to a database or external service. It stays empty until real infrastructure is needed — do not add speculative code here.
- `main.py` at the repo root is the **composition root**: it builds the FastAPI app and wires adapters together. It must not contain business logic.

## Folder structure

```
app/
  domain/
    health/
      service.py          # HealthService — pure logic, no FastAPI import
  adapters/
    inbound/
      http/
        health_router.py  # FastAPI router (driving adapter)
    outbound/              # placeholder for future DB/external adapters
main.py                    # composition root: builds the FastAPI app, includes routers
tests/
  unit/
    domain/
      test_health_service.py
  integration/
    http/
      test_health_endpoint.py
```

When adding a new feature (e.g. posts), mirror this shape: `app/domain/posts/service.py` for logic, `app/adapters/inbound/http/posts_router.py` for the FastAPI route, and matching test folders under `tests/unit/domain/` and `tests/integration/http/`.

## Testing strategy

Tests follow the **test pyramid**:
- **Unit tests** (`tests/unit/`) exercise domain logic directly, with no HTTP layer and no FastAPI `TestClient`. These should make up the majority of the suite, since domain logic is where most decision-making lives.
- **Integration tests** (`tests/integration/`) exercise the wired application through FastAPI's `TestClient`, covering routing, request/response shape, and adapter wiring.
- **Smoke tests** (`tests/smoke/`) make real HTTP calls (via `httpx`) against an already-running instance (local or deployed, selected via `BASE_URL`), proving the process actually starts and serves traffic — something unit/integration tests can't verify since they run in-process. They are excluded from the default `pytest` run (see `docs/dev.md`) and only prove the app is *up*, not that its logic is correct; the initial suite covers `GET /health` and is expected to grow alongside the deploy pipeline as more endpoints go live.

**Coverage target: 90% minimum**, enforced via `fail_under = 90` in `pyproject.toml`'s `[tool.coverage.report]`, measured across the combined unit + integration suites (see `docs/dev.md` for how CI combines them). This applies to application code (`app/` and `main.py`), not to the tests themselves; smoke tests are excluded from coverage measurement since they don't run in-process. See `docs/dev.md` for the commands to run each suite and generate coverage reports.

## Code and test writing standards

- **Type hints are required** on all function signatures; `mypy` enforces this in CI.
- **Docstrings** use Google style (`Args:` / `Returns:` sections) and are required on public classes and functions, describing intent, not restating the signature.
- **Naming**: modules are singular and descriptive (`service.py`, `*_router.py`); test files mirror the module they test (`test_health_service.py` tests `service.py`) and test functions start with `test_` and describe the behavior under test (`test_get_status_returns_ok`), not the method name alone.
- **No framework imports in `app/domain/`** — this is enforced by convention and code review, not tooling, until the codebase is large enough to warrant an import-linter rule.
- Formatting and linting are enforced by Ruff (`pyproject.toml`); see `docs/dev.md` for local commands.

## API endpoints

> 📖 **Live interactive docs:** the markdown below is hand-written and kept in sync manually. For an always-accurate, click-through view of every endpoint (generated automatically by FastAPI from the route definitions and docstrings), run the app (see `docs/dev.md`) and open:
> - Swagger UI: http://127.0.0.1:8000/docs
> - ReDoc: http://127.0.0.1:8000/redoc
>
> These pages only exist while the app is running — there is no static/clickable equivalent inside a markdown file.

### GET /health

Purpose: confirm that the service is up and responding.

Handled by `app/adapters/inbound/http/health_router.py`, backed by `app/domain/health/service.py`.

Return shape:

```json
{"status": "ok"}
```

## Important functions and signatures

```python
# app/domain/health/service.py
class HealthService:
    def get_status(self) -> dict[str, str]:
        """Return the current health status."""
```

```python
# app/adapters/inbound/http/health_router.py
@router.get("/health")
def health() -> dict[str, str]:
    """Return the service health state."""
```

`HealthService.get_status` is the domain-level entry point tested in isolation by unit tests; the `health` route handler is the HTTP-facing entry point tested by integration tests.

## Tech stack and versions

The repo pins the following versions in `../requirements.txt`:

- Python: 3.11+ (repo tested against the developer environment's Python 3.14)
- FastAPI: 0.141.1
- Uvicorn: 0.52.4
- pytest: 9.1.1
- httpx: 0.28.1
- mypy: 2.3.1
- Ruff: 0.16.6

Development-only tooling (`../requirements-dev.txt`): pytest-cov 7.1.0, pre-commit 4.6.2.

## Future extension points

Once the project grows, this repo will likely add:

- additional domain modules under `app/domain/` (users, posts, comments, auth)
- outbound adapters under `app/adapters/outbound/` for a database and any external services
- ports (interfaces) defined in the domain layer for those outbound adapters to implement
- environment-based configuration for the composition root

## AI-assisted work

AI tooling was used to help generate the initial scaffold, dependency list, architecture layout, and this documentation. Human review is still required before code or documentation is treated as project truth.
