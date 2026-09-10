# BELIEF Backend Design

## Project scope

This repository contains the backend service for the BELIEF project. The frontend lives in a separate repository, and this backend is intentionally scoped to the API and service health checks needed during early development.

## High-level architecture

The current backend is intentionally minimal:

- Python runtime
- FastAPI for the HTTP API
- Uvicorn as the ASGI server
- pytest for automated checks
- Ruff and mypy for linting and type checking

At this stage, the application is a single FastAPI app defined in `main.py` with a small number of endpoints and no database or authentication layer yet.

## Tech stack and versions

The repo pins the following versions in `requirements.txt`:

- Python: current environment should use Python 3.11+; the repo is compatible with the developer environment used in this setup
- FastAPI: 0.141.1
- Uvicorn: 0.52.4
- pytest: 9.1.1
- httpx: 0.28.1
- mypy: 2.3.1
- Ruff: 0.16.6

## Application entry point

The application starts from `main.py`:

```python
from fastapi import FastAPI

app = FastAPI(...)
```

This object is the ASGI application used by Uvicorn and the tests.

## API endpoints

### GET /health

Purpose: confirm that the service is up and responding.

Return shape:

```json
{"status": "ok"}
```

## Important functions and signatures

```python
def health() -> dict[str, str]:
    """Return the service health state."""
```

This is the main entry point for health checks in local development, CI, and simple smoke tests.

## Design goals for the current stage

- keep the backend minimal and easy to run locally
- ensure the app starts without errors
- serve a simple health endpoint for verification
- support CI checks with pytest, Ruff, and mypy

## Future extension points

Once the project grows, this repo will likely add:

- route modules for user, post, comment, and auth flows
- a database layer
- schema validation models
- service and repository layers
- environment-based configuration

## AI-assisted work

AI tooling was used to help generate the initial scaffold, dependency list, and early documentation. Human review is still required before code or documentation is treated as project truth.
