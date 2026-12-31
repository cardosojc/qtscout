# QTScout API (FastAPI)

Backend for QTScout — meeting minutes + document management for **Agrupamento 61
– Santa Maria dos Olivais** (CNE). All endpoints mount under `/api`. User-facing
strings are pt-PT.

In production it runs as a container (`Dockerfile`) reached only through the web
server, which forwards `/api/*` to it.

## Stack

- **FastAPI** + Pydantic v2 (the OpenAPI schema is the FE/BE contract)
- **SQLAlchemy 2.0** (sync) on a **SQLite** file
- Email + password login, sessions in the database (`src/app/auth.py`)
- **Playwright's Chromium** + **Jinja2** for PDFs
- **OpenRouter** for the editor's AI rewrite (optional)
- **openpyxl** for SIIE xlsx imports
- Tooling: **uv**, ruff, mypy, pytest

## Local development

```bash
cd apps/api
uv sync
uv run playwright install chromium          # PDFs (optional)
uv run python scripts/local_db.py local.db --seed you@example.pt --password a-password
uv run uvicorn app.main:app --app-dir src --reload --port 3001
curl localhost:3001/api/health
```

OpenAPI docs: <http://localhost:3001/docs>.

Checks: `uv run pytest`, `uv run ruff check src tests scripts`, `uv run mypy src/app`.

## Database

One SQLite file (`DATABASE_URL`), used by one API process. The schema is
`migrations/`: `0001_init.sql` was generated from the models (`uv run python
scripts/gen_schema.py`), and a change is a new numbered file. `python -m
app.migrate` applies the missing ones; the container does it when it starts.

## Deployment and backups

See [`DEPLOY.md`](../../DEPLOY.md).

## Layout

```
src/
  app/
    main.py      FastAPI app, error handlers, router includes
    config.py    settings (pydantic-settings)
    db.py        engine/session, atomic_batch
    migrate.py   applies migrations/; backup.py: daily backups, restore
    auth.py      passwords, one-time links, sessions; deps.py: current_user / require_admin
    routers/     one module per domain
    models/      SQLAlchemy models
    schemas/     Pydantic request/response models
    core/        ordem assembler/resolver/permissions, SIIE import, search, numbering
    pdf/         Jinja2 templates + Chromium renderer + fonts/assets
migrations/      database schema
scripts/         gen_schema, local_db, password_link, export_openapi, import_d1 (one-off)
tests/           pytest
```
