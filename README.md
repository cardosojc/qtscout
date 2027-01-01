# QTScout

Meeting minutes + document management for **Agrupamento 61 – Santa Maria dos
Olivais** (CNE). All user-facing strings are pt-PT.

Developed on [Forgejo](https://git.cardosojcs.org/cardosojc/qtscout); the
repository on GitHub is a read-only mirror.

## Architecture

Containers on one server ([`compose.yaml`](compose.yaml)), deployed by Coolify:

- **`apps/web`** — Next.js 16 (App Router) UI. No DB / business logic; it
  forwards same-origin `/api/*` to the API.
- **`apps/api`** — **FastAPI** (Python, `uv`) on a **SQLite** file, with headless
  Chromium for PDFs and OpenRouter for the editor's optional AI rewrite. Not
  reachable from outside. See [`apps/api/README.md`](apps/api/README.md).
- **backup** — a daily copy of the database.
- **`packages/*`** — shared TypeScript (`@qtscout/types`): domain types + FE
  runtime helpers. Consumed by the web via `transpilePackages`.

npm workspaces + Turborepo cover the TS side (`apps/web`, `packages/*`); the
Python API is standalone.

## Prerequisites

- [Node.js](https://nodejs.org/) 24
- [uv](https://docs.astral.sh/uv/) (for the Python API)

## Local development

```bash
# 1. API — from apps/api
cd apps/api
uv sync
uv run playwright install chromium   # PDFs (optional)
uv run python scripts/local_db.py local.db --seed you@example.pt --password a-password
uv run uvicorn app.main:app --app-dir src --reload --port 3001

# 2. Web — from the repo root, in another shell
npm install
npm run dev                          # web on http://localhost:3000
```

API health check: <http://localhost:3001/api/health>. OpenAPI docs:
<http://localhost:3001/docs>. `API_ORIGIN` points the web at another API.

## Scripts (repo root)

| Command | Description |
|---|---|
| `npm run dev` | Start the web dev server (Turbopack, :3000) |
| `npm run build` | Production build (web + packages) |
| `npm run lint` | Lint |
| `npm run typecheck` | Type-check (fastest signal) |
| `npm run test:e2e` | Playwright e2e (web UI → local API on a throwaway SQLite DB) |
| `npm run sync:categories` | Regenerate the FE ordem-categories from the API catalog |

Backend commands (from `apps/api`): `uv run pytest`, `uv run ruff check src tests scripts`,
`uv run mypy src/app`. See [`apps/api/README.md`](apps/api/README.md).

## Configuration and deployment

No settings are needed for local development. The server's are in
[`.env.example`](.env.example); see [`DEPLOY.md`](DEPLOY.md).

## Tech stack

- **Web:** Next.js 16 (App Router), React 19, TypeScript 5, Tailwind CSS 4,
  TipTap, SWR.
- **API:** FastAPI + Pydantic v2, SQLAlchemy 2.0, `uv`. Jinja2 + Playwright's
  Chromium for PDFs, openpyxl for SIIE imports.
- **Database:** SQLite.
- **Auth:** email + password, with sessions in the database.

## Further reading

- [`CLAUDE.md`](CLAUDE.md) — operating notes / architecture overview.
- [`apps/api/README.md`](apps/api/README.md) — API setup. [`DEPLOY.md`](DEPLOY.md) — deploy, backups.
- [`docs/`](docs/) — deeper dives (ordem categories, performance follow-ups, etc.).
