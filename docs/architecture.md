# Architecture

Deeper notes for QTScout. Pair this with `CLAUDE.md` (operating notes / quick
reference). When something here drifts from the code, the code wins — update
this file or delete the stale section.

Everything runs as containers on one server, deployed by Coolify: the Next.js web
(`apps/web`), the FastAPI backend (`apps/api`) on a SQLite file, and a daily
backup. See `DEPLOY.md` and `apps/api/README.md`.

## Monorepo layout

npm workspaces + Turborepo for the TS side; the backend is a self-contained
Python project with its own tooling (`uv`).

```
apps/
├── web/                          # Next.js 16 UI (no business logic / DB)
│   ├── src/app/(app)/            # Authenticated, sidebar-shell pages
│   │   ├── meetings/ documents/ ordem-servico/ membros/ profile/ settings/ search/
│   ├── src/app/(login)/          # entrar/ (login), palavra-passe/ (one-time link)
│   ├── src/components/           # ordem-servico, membros, documents, editor, providers, ui
│   └── src/lib/                  # api-client (apiFetch), api-hooks (SWR), flags,
│                                 #   api-types/api-schemas (generated)
└── api/                          # FastAPI (reached only through the web)
    ├── pyproject.toml  uv.lock  Dockerfile
    ├── src/app/
    │   ├── main.py config.py db.py deps.py auth.py migrate.py backup.py
    │   ├── routers/  models/  schemas/   # 13 routers · models · Pydantic schemas
    │   ├── core/                 # ordem_*, siie_*, document_utils, meeting_search, ordem_categories(.json)
    │   └── pdf/                  # render.py (Chromium) + html_builders + templates + fonts + assets
    ├── migrations/               # database schema (0001 generated from the models)
    ├── scripts/                  # gen_schema, local_db, password_link, export_openapi, import_d1 (one-off)
    └── tests/                    # pytest

packages/
└── types/   # @qtscout/types — the only shared TS package: types + FE runtime
              #   helpers (labels, scoutDisplayName, ano-escutista) + the OS catalog
              #   (ordem-categories.generated.ts <- apps/api/.../ordem_categories.json)

openapi/openapi.json              # generated API contract (FE typegen source)
```

Internal TS packages ship **raw TypeScript** (no build), consumed by Next via
`transpilePackages`. The web depends only on `@qtscout/types` and the generated
`api-types`/`api-schemas`.

## Domain model

SQLAlchemy models in `apps/api/src/app/models/`, keeping the
camelCase column names the schema was born with under Prisma. `login.py` holds the login's own three tables.

```
Profile (profiles; signs in with Profile.email)
  │   role: ADMIN | LEADER | MEMBER             # coarse system permission
  │   roles: string[]                           # human-readable functions
  │   section: OrdemSection?                    # only meaningful with section-level roles
  │   signature: string?                        # base64 PNG data URL
  ├──< Meeting (createdBy)  ├──< Document (createdBy / signedBy)
  ├──< OrdemItem (createdBy)  └──< Scout (profileId, optional 1:1)

Scout (scouts)                                   # member, may or may not be a leader
  │   numeroAssociado: string? @unique          # NIN, SIIE upsert key
  │   firstName/lastName, dateOfBirth, joinedAt
  │   section: OrdemSection?                    # null = leader / unassigned
  │   profileId?                                # set when this scout is also a leader
  ├──< ScoutLeader                              # responsible leaders (UI not yet built)
  └──< ScoutNightsBadge                         # milestone per scout (25/50/75/100/200)

Meeting (meetings)
  │   type: CA | RD (via MeetingType)           identifier: "{TYPE}-YYYYMMDD"
  │   agenda: Json (items, attendees, chefe, secretário)
  │   (search: FTS5 table meeting_search, kept current by the app)
  └──< MeetingAttendee (profileId)

Document (documents)
  │   type: OFICIO | CIRCULAR | ORDEM_SERVICO
  │   number: Int (via DocumentSequence; year=0 sentinel for OS), year: Int? (null for OS)
  │   content: string (HTML for OF/CI, JSON snapshot for OS); signedBy/signedAt
  └──< OrdemItem (sourceItems via includedInOsId)

OrdemItem (ordem_items)
      externalId? @unique (SIIE upsert key); category (ORDEM_CATEGORIES catalog)
      section: OrdemSection?; date; data: Json (shape per category.shape)
      includedInOsId? → Document.id            # set on OS generation; locks the item
```

## Auth flow

Email and password, in the app itself (`apps/api/src/app/auth.py`).

1. An ADMIN creates the user (`POST /api/users`) and gets a one-time link,
   `/palavra-passe#<token>`, to send them (the API sends no email). It lasts 7
   days; `POST /api/users/{id}/password-link` makes another, which is also the way
   to reset a password. Setting the password ends the profile's other sessions.
2. `POST /api/auth/login` checks the password (scrypt) and creates a row in
   `sessions`. The browser gets a random token in an HttpOnly, Secure,
   SameSite=Lax cookie, for 7 days. The database only has hashes of the tokens.
3. The web forwards same-origin `/api/*` to the API with its cookies.
   `current_user` (`deps.py`) finds the session's `Profile` — 401 without one —
   and returns `SessionUser {id, email, name, username, role}`. `AdminUser` adds
   the ADMIN check.
4. On a 401, `apiFetch()` goes to `/entrar?next=…`.

Failed logins are limited per address and per email, in the process's memory. No
per-route authZ beyond the deps; handlers check `user.role` directly. Errors
render as `{"error": …}` (an exception handler in `app/main.py`).

## Ordem de Serviço pipeline

The OS feature has the most moving parts. Two phases.

### Phase 1: logging items

Leaders log individual `OrdemItem`s via `/ordem-servico` as events happen.

```
User picks category (filtered by permissions)
  └─> ItemForm renders inputs based on category.shape
        STRING/TEXT · ATIVIDADE · NOMEACAO · NOITES · MEMBER_REF ·
        NOITES_REF · PROFILE_REF · SCOUT_OR_PROFILE_REF
  └─> POST /api/ordem-items   (apps/api/src/app/routers/ordem_items.py)
        ├─ validate_item_data(shape, data)      # app/core/ordem_categories.py
        ├─ can_manage_item(profile, category, section)  # app/core/ordem_permissions.py
        ├─ _validate_refs(scoutId/profileId exists; scout.section matches)
        └─ INSERT
```

The catalog is **single-sourced** from `apps/api/src/app/core/ordem_categories.json`: the
Python backend loads it; the web's typed copy
(`packages/types/src/ordem-categories.generated.ts`) is generated from it by
`npm run sync:categories` (CI guards drift with `:check`).

Permissions matrix:

| Category scope | ADMIN | Group-level role | Section-level role (own section) |
|---|---|---|---|
| GROUP | yes | yes | no |
| SECTION | yes | no | yes |
| BOTH (section=null) | yes | yes | no |
| BOTH (section set) | yes | yes (any section) | yes (only their own) |

Group-level roles: Chefe de Agrupamento (+ Adjunto), Secretário, Tesoureiro,
Assistente. Section-level: Chefe de Unidade (+ Adjunto), Instrutor — all require
`Profile.section`. (`GROUP_ROLES` / `SECTION_ROLES` in `ordem_permissions.py`.)

### Phase 2: assembly into a Document

`POST /api/ordens-servico/generate { from, to }` (ADMIN; `ordens_servico.py`):

```
1. Load OrdemItems  : date in [from,to] AND includedInOsId IS NULL
2. Load Scouts      : joinedAt in [from,to] AND section IS NOT NULL   (admissions)
3. Load NightsBadge : awardedAt in [from,to] AND scout.section NOT NULL
4. resolve_refs(items)            # one query for scouts, one for profiles
5. assemble_ordem_servico(...)    # fold each item into its OrdemServicoData bucket
                                  #   (app/core/ordem_assembler.py + ordem_servico.py);
                                  #   snapshot holds resolved names, not refs
6. Auto-include admissions  → efetivo.admissao[section]
7. Auto-include noites      → group badges by (section,count) → noitesCampo[section]
8. One transaction (create_numbered_document): bump DocumentSequence →
   insert Document (content = JSON) → mark source items includedInOsId
9. Return { …document, identifier, itemCount, autoAdmissions, autoNightsBadges }
```

The snapshot is immutable thereafter. Items already `includedInOsId` return 409
from PATCH/DELETE. The OS PDF reads only `Document.content`.

## PDF rendering

`apps/api/src/app/pdf/` — `render.py` prints the page HTML with Playwright's
headless Chromium (A4, print backgrounds), one PDF at a time. The repeating
header (logos + group name) and footer (page X of Y) are Chromium print
templates, which can't load URLs or page fonts, so they use inline styles and
data-URI logos. Page fonts (Lato, Caveat) are subset to Latin WOFF2 and inlined.
The page holds what users wrote, so it runs without JavaScript or network.

- `html_builders.py` — meeting body (incl. the CA-only signature page) and the
  document body/signature; `format_date_pt` for pt-PT dates.
- `os_content.py` — renders the `OrdemServicoData` snapshot into the OS body.
- `templates/{meeting,document}.html.j2` — Jinja2 page shells holding the CSS.

Endpoints: `GET /api/{documents,meetings}/{id}/pdf?download=`. Signature block:
"Saudações Escutistas," → signature image (or Caveat name) → "Name (Role 1, …)".

## SIIE imports

Two ADMIN-only multipart endpoints, same shape:

```
POST /api/scouts/import                 (members; app/core/siie_import.py)
POST /api/ordem-items/import-activities (activities; siie_atividades_import.py)

For each: read (openpyxl) → map per row → pre-fetch → per-row upsert
  1. load_workbook → rows as dicts keyed by header
  2. map_row / map_activity_row (pure): field mapping, section from CNE category
     letter / Sigla Seccao, date parsing (DD/MM/YYYY + Excel serial)
  3. ONE pre-fetch (existing by NIN / externalId); scouts also pre-fetch profile
     emails for leader linking
  4. per-row upsert with per-row commit + try/except (granular error summary)
  5. Activities: rows already in an OS are skipped. Scouts: profile link applied
     only on create (preserves manual edits).
```

Section mapping — members: last letter of `Categoria`
(`L→ALCATEIA, E→EXPEDICAO, P→COMUNIDADE, C→CLA`, else null = leader).
Activities: a single-letter `Sigla Seccao` → its section; else null (Agrupamento).

## Database (SQLite)

- One file (`DATABASE_URL`), one API process. The ORM is **synchronous**:
  handlers stay `async def`, session calls have no `await`.
- Raw writes that must land together go through `atomic_batch()` (one
  transaction): document numbering and OS generation use it.
- Models map snake_case attrs to the camelCase columns; enums are plain
  strings, JSON columns are text, timestamps are naive-UTC text set app-side.
- Schema: `migrations/` (`0001_init.sql` generated from the models by
  `scripts/gen_schema.py`; later changes are new numbered files). `app/migrate.py`
  applies the missing ones when the container starts.
- Search: FTS5 table `meeting_search` (`core/meeting_search.py`), filled by the
  meetings router with HTML-stripped text; accent-insensitive
  (`remove_diacritics`), prefix terms, ranked by weighted bm25.
- Response parity: `apps/api/src/app/schemas/base.py` — `ORMModel` emits
  camelCase keys; `PrismaDateTime` serialises datetimes as UTC `…000Z` so the
  web's `new Date()` parsing is unchanged.

## Feature flags

Three settings of the web container, read in `apps/web/src/lib/flags.ts` and on
unless "false": `OFICIO_ENABLED`, `CIRCULAR_ENABLED`, `ORDEM_SERVICO_ENABLED`.
They gate the document types in the UI and the `/ordem-servico` nav entry. Flags
live **only in `apps/web`** (UI visibility); the API does not enforce them.

## Deployment

`compose.yaml` on Coolify; pushes to `main` that pass Forgejo Actions move the
`production` branch, which Coolify deploys. Runbook: `DEPLOY.md`.

## Commands

- **API** (from `apps/api/`): `uv run pytest`, `uv run ruff check src tests scripts`,
  `uv run mypy src/app`, `uv run python scripts/export_openapi.py`,
  `uv run python -m app.migrate`.
- **Web** (root): `npm run dev` (web :3000), `npm run build` / `typecheck` /
  `lint`, `npm run gen:api-types`, `npm run sync:categories[:check]`,
  `npm run docs:sync | docs:check`, `npm run test:e2e`.
- Local full stack: see the root `README.md`.

## Conventions

- pt-PT user-facing strings everywhere. Code/identifiers in English.
- No emojis in code or UI unless asked.
- Web server routes: dynamic params are `Promise<{ id: string }>`.
- API: FastAPI path/query params via the function signature; raw bodies as
  `Annotated[dict, Body()]` where pt-PT 400 messages must match the old API.
- DB writes: per-row upsert with per-row commit + `try/except` for imports (so
  one conflict doesn't roll back a whole import); `atomic_batch` for writes
  that must land together.
- The OS catalog is single-sourced via `ordem_categories.json` — edit the JSON,
  run `npm run sync:categories`.
- Comments explain a non-obvious *why*, not what the code does.
- Admin-gate via the `AdminUser` dependency — never trust the client.
