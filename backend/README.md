# Avery backend

FastAPI + async SQLAlchemy + SQLite. Single user, no auth.

## Setup

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
```

## Run

```bash
.venv/bin/uvicorn app.main:app --reload --port 8001
```

Interactive API docs: http://localhost:8001/docs

**Use port 8001, not 8000.** On this machine a Docker container listens on `*:8000`
over the IPv6 wildcard and answers on both `localhost` and `127.0.0.1`. A backend
started on 8000 is shadowed by it — requests appear to succeed but are silently
answered by the unrelated container, not by Avery. The frontend's dev proxy already
expects the backend on 8001; see `../frontend/README.md` for the UI, which proxies
`/api` there.

## First run

```bash
curl -X POST 127.0.0.1:8001/api/seed
```

Creates the eight tags, the 6:3:1 rule, and the default weekly template.

## Test

```bash
.venv/bin/pytest -v
```

### If native imports fail with "incompatible architecture"

On Apple Silicon the framework interpreter is a universal binary, so it can start as
either `arm64` or `x86_64`. The installed wheels are `arm64`, so an `x86_64` launch fails
on `pydantic_core` and any other compiled extension. Force the native architecture:

```bash
arch -arm64 .venv/bin/python -m pytest -v
```

## Migrations

```bash
.venv/bin/alembic revision --autogenerate -m "describe change"
.venv/bin/alembic upgrade head
```

## Dependencies

`pyproject.toml` says what Avery needs; `requirements.lock` is the exact, hashed set
the Docker image installs (Python 3.12, linux x86_64), so a rebuild never picks up a
release nobody has tested. The image installs the lock, then Avery with `--no-deps`,
and `pip check` fails the build if the two disagree.

After changing a dependency in `pyproject.toml`, or to take newer releases, refresh
the lock and run the tests against it before merging:

```bash
uv pip compile pyproject.toml --python-version 3.12 --python-platform x86_64-unknown-linux-gnu --generate-hashes -o requirements.lock          # keeps existing pins where it can
uv pip compile pyproject.toml --python-version 3.12 --python-platform x86_64-unknown-linux-gnu --generate-hashes --upgrade -o requirements.lock  # takes the newest releases
```

To run locally on the same versions as production:

```bash
.venv/bin/pip install -r requirements.lock
.venv/bin/pip install -e ".[dev]"
```

## Layout

- `app/services/` — all business logic. Routers and (later) agent tools are thin
  adapters over it, so the REST API and natural-language paths cannot diverge.
- `app/services/analytics.py` — pure: no I/O, no ORM imports. The rule math lives
  here and is covered exhaustively in `tests/test_analytics.py`.
- Rules are append-only versions; reports are append-only and snapshot the rule
  active at generation time.
