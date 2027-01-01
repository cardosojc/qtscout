# QTScout — Claude operating notes

Meeting minutes + document management for **Agrupamento 61 – Santa Maria dos
Olivais** (CNE). All user-facing strings are **pt-PT**. Never add emojis to UI
or files unless asked.

## Monorepo

npm workspaces + Turborepo for the TS side; the backend is a **FastAPI (Python)**
app on a **SQLite** file. Everything runs as containers on one server, deployed
by **Coolify** from the Forgejo repository (`compose.yaml`, runbook `DEPLOY.md`).
Don't bring in services or packages that only work on one hosting provider.
GitHub only has a read-only mirror: push and open pull requests on Forgejo.
(It ran on Cloudflare, Supabase and Vercel before; see the git history.)

- `apps/web` — Next.js 16 UI (no DB / business logic). Calls the API via
  `apiFetch()` (`apps/web/src/lib/api-client.ts`) on same-origin `/api/*`, which
  `rewrites()` in `next.config.ts` forwards to `API_ORIGIN` (fixed at build time).
- `apps/api/` — **FastAPI app** (Python, `uv`), code in `apps/api/src/app/`. All
  endpoints under `/api/*`. Not reachable from outside.
- `packages/types` (`@qtscout/types`) — the only shared TS package: pure types
  **+ FE runtime helpers** (labels, the OS catalog, `scoutDisplayName`,
  validators, `ano-escutista`). No backend deps.

The web also consumes the generated API types: `apps/web/src/lib/api-types.ts`
(from `openapi/openapi.json` via `npm run gen:api-types`) + `api-schemas.ts`
aliases. Internal TS packages ship raw TS (no build); web consumes them via
`transpilePackages`.

## Stack

- **Web**: Next.js 16 App Router (Turbopack), React 19, TypeScript 5, TipTap,
  Tailwind 4, SWR.
- **API**: FastAPI + Pydantic v2, `uv`; sync SQLAlchemy 2.0 on **SQLite**;
  **Playwright's Chromium** for PDFs; **openpyxl** for SIIE xlsx; **OpenRouter**
  for the AI rewrite (optional). Tooling: ruff, mypy, pytest.
- Auth: email + password, in the app (see below).

### Commands

- **API** (from `apps/api/`): `uv run pytest`, `uv run ruff check src tests scripts`,
  `uv run mypy src/app`. Local server:
  `uv run python scripts/local_db.py local.db --seed <email> --password <password>` then
  `uv run uvicorn app.main:app --app-dir src --reload --port 3001`.
  Export the contract: `uv run python scripts/export_openapi.py`.
- **Web** (root): `npm run dev` (web :3000), `npm run build`,
  `npm run typecheck` (fastest signal), `npm run lint`, `npm run test:e2e`,
  `npm run gen:api-types` (regenerate FE types after the API contract changes).
- **Local full stack**: the API as above, plus the web (it calls :3001 unless
  `API_ORIGIN` says otherwise).

## Auth

Email + password, with sessions in the database (`apps/api/src/app/auth.py`,
tables in `models/login.py`).

- API: routes depend on `CurrentUser` / `AdminUser` (`apps/api/src/app/deps.py`).
  `current_user` finds the `Profile` of the `qtscout_session` cookie (HttpOnly; the
  database only has the token's hash), 401 without one, and returns `SessionUser
  {id, email, name, username, role}`. Errors render as `{"error": ...}` (handler in
  `app/main.py`).
- No self-registration and no email: an ADMIN creates the user (`POST /api/users`)
  and passes on the one-time link it returns (`/palavra-passe#<token>`, 7 days), with
  which the person sets the password. `POST /api/users/{id}/password-link` makes
  another, for a forgotten one. `scripts/password_link.py` does it from the server.
- Failed logins are limited per address and email, in memory: one API process.
- Client: `const { user, loading, signOut } = useAuth()` from
  `apps/web/src/components/providers/auth-provider.tsx`. On a 401 `apiFetch()` goes
  to `/entrar?next=…`.
- **No authZ middleware** beyond the deps — handlers check `user.role` directly.

## Database / SQLite + SQLAlchemy — read carefully

- One SQLite file (`DATABASE_URL`), one API process. The ORM is **synchronous** —
  handlers stay `async def` and call `session.*` without `await`. Don't leave a
  write uncommitted across an `await`: it would lock the others out.
- Raw multi-write operations that must be atomic use `atomic_batch()`
  (`apps/api/src/app/db.py`). Chunk large `IN (...)` lists.
- Models: `apps/api/src/app/models/`. Snake_case Python attrs map to
  the **exact camelCase column names** (e.g. `created_at` →
  `mapped_column("createdAt", …)`). Enums are stored as strings (`str_enum`),
  JSON columns as text, timestamps as **naive UTC** text set app-side
  (`utcnow`). IDs: cuid (`ids.cuid_id`, inline cuid v1) / uuid (`Profile`).
- **Schema / migrations**: `apps/api/migrations/*.sql`. For a change: edit the
  model and add `migrations/000N_….sql` (never edit one that's on `main`).
  `python -m app.migrate` applies the missing ones, when the container starts;
  tests and `scripts/local_db.py` use the same files.
- Raw SQL binds datetimes in the stored text format (`db_timestamp`).
- Response parity: `apps/api/src/app/schemas/base.py` — `ORMModel` emits
  **camelCase** keys; `PrismaDateTime` serialises datetimes as UTC `…000Z`
  (Prisma's `toISOString` format) so the web's `new Date()` parsing is unchanged.

## Feature flags

Settings of the web container, read in `apps/web/src/lib/flags.ts`:
`OFICIO_ENABLED`, `CIRCULAR_ENABLED`, `ORDEM_SERVICO_ENABLED`. On unless "false".
The OS flag also controls visibility of the `/ordem-servico` sidebar nav entry.

## Document model

Single `Document` table for OFICIO / CIRCULAR / ORDEM_SERVICO. Numbering via
`DocumentSequence` (year=0 sentinel for OS, real year for others); starting
numbers configurable in `DocumentSettings`. Identifier format:
`OF-001/2026`, `CI-001/2026`, `OS-001` (no year for OS — global sequence). See
`apps/api/src/app/core/document_utils.py` and `apps/api/src/app/routers/documents.py`.

Signing: `Profile.signature` is a base64 PNG data URL; `Document.signedById`
+ `signedAt`. Sign/unsign: `POST/DELETE /api/documents/{id}/sign`.
Render: "Saudações Escutistas" + image (or handwritten Caveat fallback) +
name + roles in parentheses.

## Ordem de Serviço pipeline (the non-obvious bit)

Two phases: **logging** and **assembly**.

**Logging.** Section + group leaders log individual `OrdemItem` rows. Each item:
- `category` (string key, e.g. `ATIVIDADE`, `NOMEACAO_DIRIGENTE`) — validated
  against the catalog.
- `section` (`OrdemSection?`) — null = Agrupamento-level. Set = section item.
- `data` (JSON) — shape depends on category (`ItemShape` + `validate_item_data`).
- `externalId?` — used by SIIE activity imports to upsert.

The **catalog is single-sourced** from `apps/api/src/app/core/ordem_categories.json`:
the Python backend loads it; the web's typed copy
(`packages/types/src/ordem-categories.generated.ts`) is generated from it by
`npm run sync:categories` (CI guards drift with `:check`). To change categories,
edit the JSON and run `npm run sync:categories`. The Python validator
(`ordem_categories.py`) and permissions (`ordem_permissions.py`) live alongside.

**Assembly.** `POST /api/ordens-servico/generate` with `{ from, to }`
(`apps/api/src/app/routers/ordens_servico.py`):
1. Loads pending items (`includedInOsId IS NULL`) in the range.
2. Resolves scout/profile refs via `apps/api/src/app/core/ordem_resolver.py` (batched).
3. `assemble_ordem_servico()` (`apps/api/src/app/core/ordem_assembler.py`) folds items
   into `OrdemServicoData` JSON (`apps/api/src/app/core/ordem_servico.py`). Snapshot is
   stored on `Document.content` so later item edits don't change the doc.
4. **Auto-includes admissions** (`Scout.joinedAt` in period, has section) and
   **noites de campo milestones** (`ScoutNightsBadge.awardedAt` in period,
   grouped by `(section, count)`). Neither is a manual category.
5. Atomic (one transaction, `create_numbered_document` in `document_utils.py`):
   bumps `DocumentSequence`, creates the `Document`, marks source items
   `includedInOsId`. Ofício/circular numbering uses the same helper.
   Items already in an OS are immutable (item PATCH/DELETE → 409).

PDF for OS reads the snapshotted JSON: `apps/api/src/app/pdf/os_content.py`.

## PDF generation

`apps/api/src/app/pdf/`: `render.py` prints the page HTML with Playwright's
headless Chromium, one PDF at a time, without JavaScript or network (the page
holds what users wrote). The repeating header/footer are Chromium print templates
(inline styles, data-URI logos, page numbers via `pageNumber`/`totalPages`). Page
fonts (Lato, Caveat) are Latin-subset WOFF2 in `pdf/fonts/`, inlined as data URIs.
`html_builders.py` builds the meeting body
(incl. the CA-only signature page) and document body/signature; `os_content.py`
renders the OS snapshot. Page shells + CSS are Jinja2 templates
(`templates/meeting.html.j2`, `document.html.j2`). Endpoints:
`GET /api/{documents,meetings}/{id}/pdf?download=`.

## Scouts (members)

`Scout` is the canonical member record (`firstName + lastName`,
`numeroAssociado`, `dateOfBirth`, optional `section`, plus identification +
address + parent + Encarregado de Educação fields). Section is optional so
leaders/honorários can be tracked alongside section members.

`Scout.profileId` optionally links a `Profile` (leaders with an account). SIIE
import sets it on **create** when email matches an existing Profile — never
overwrites a manual link.

Noites de campo are milestones in `ScoutNightsBadge` (unique `(scoutId, count)`;
`NIGHTS_BADGE_COUNTS = [25, 50, 75, 100, 200]`). The Scout detail page has a
date-per-milestone editor (ADMIN writes via `PUT /api/scouts/{id}/nights-badges`).
`Scout.noitesCampoInicial` is the manual snapshot as of
`NOITES_CAMPO_SNAPSHOT_DATE` (2025-10-01). `computeNoitesCampoAtual`
(`packages/types/src/scout.ts`, FE) echoes the snapshot for now.

Item forms with `MEMBER_REF`/`NOITES_REF`/`SCOUT_OR_PROFILE_REF` pick from
`/api/scouts?section=…`. Leader picker calls `/api/profiles/leaders`.

## SIIE imports (ADMIN-only multipart `file`)

- `POST /api/scouts/import` — `export.xlsx`. `nin → numeroAssociado` (upsert
  key), split `nome`, `section` from `Categoria` last letter (L/E/P/C → section,
  else null). Logic: `apps/api/src/app/core/siie_import.py`.
- `POST /api/ordem-items/import-activities` — `export (1).xlsx`.
  `idatividade → externalId`, one `ATIVIDADE` per row; `section` from a
  single-letter `Sigla Seccao`. Items already in an OS are skipped.
  Logic: `apps/api/src/app/core/siie_atividades_import.py`.

Both: read via openpyxl → `map_row`/`map_activity_row` → pre-fetch existing +
profile emails → **per-row upsert** with per-row commit + try/except.

## Where things live

- `apps/web/src/app/(app)/` — authenticated pages (`meetings/`, `documents/`,
  `ordem-servico/`, `membros/`, `profile/`, `settings/`, `search/`).
  `apps/web/src/app/(login)/` — `entrar/`, `palavra-passe/`.
- `apps/web/src/lib/` — `api-client` (apiFetch), `api-hooks` (SWR),
  `api-types`/`api-schemas` (generated), `flags`.
- `apps/api/src/app/routers/` — one router per domain (13). `apps/api/src/app/{models,schemas}/`,
  `apps/api/src/app/core/` (ordem_*, siie_*, document_utils, meeting_search,
  scout_utils, leader_roles), `apps/api/src/app/pdf/`,
  `apps/api/src/app/{deps,auth,db,config,main}.py`, `migrate.py` (schema),
  `backup.py` (the `backup` container: daily copies, restore).
- `apps/api/migrations/` — database schema. `apps/api/scripts/` — `gen_schema.py`,
  `local_db.py`, `password_link.py`, `export_openapi.py`.
- `compose.yaml`, `apps/{web,api}/Dockerfile` — deployment.
  `.forgejo/workflows/ci.yml` — tests, then moves `production`, which Coolify deploys.
- `packages/types/src/` — domain types + FE runtime helpers.
- `openapi/openapi.json` — generated API contract.

## Deeper reading

- `DEPLOY.md` — Coolify setup, users, backups.
  `apps/api/README.md` — API setup and layout.
- `docs/architecture.md` — deeper architecture dive (kept current with the
  FastAPI backend). When it drifts from the code, the code wins.
- `docs/ordem-categories.md` — category table; `npm run docs:sync` regenerates
  it from the FE catalog (`packages/types/src/ordem-item.ts`).

## Gotchas

- API: FastAPI path/query params via function signature; raw bodies validated
  manually for pt-PT 400 messages (`Annotated[dict, Body()]`). Web page dynamic
  params are Promises: `{ params }: { params: Promise<{ id: string }> }`.
- Web data fetching goes through `apiFetch()` / SWR hooks (same-origin
  `/api/...`, proxied to the FastAPI service — no Next route handlers).
- `useAuth()`'s `user.role` is `'ADMIN' | 'LEADER' | 'MEMBER'`, separate from
  `Profile.roles[]` (human-readable leader role labels).
- The OS **catalog is duplicated** (Python BE + TS FE) — keep both in sync.
- E2E tests in `e2e/` use Playwright, on a **throwaway SQLite database**
  (`apps/api/e2e.db`, recreated and seeded each run) — never real data. They sign in
  as the seeded user (`e2e/helpers/auth.ts`).
- Full-text search on meetings: FTS5 table `meeting_search`
  (`apps/api/src/app/core/meeting_search.py`), kept current by the meetings
  router (`reindex_meeting`/`unindex_meeting`); accent-insensitive, prefix terms,
  no Portuguese stemming. Raw SQL in `apps/api/src/app/routers/search.py`.
- Old OS documents with the legacy JSON shape still render — the OS body
  renderer tolerates partial/missing buckets.
