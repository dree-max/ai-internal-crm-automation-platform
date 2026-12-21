# AI Internal CRM & Automation Platform

A practical internal CRM for a small team: Kanban pipeline, client document
intelligence, human-reviewed proposals, automated follow-ups, invoicing, and a
workflow engine that records every automation run.

The app runs with **zero API keys** using a deterministic local extractor and
proposal template. Adding an OpenAI or Anthropic key upgrades the same
endpoints without changing code or data.

## What works

- **Auth and roles** — first registered account becomes `admin`; admins add
  teammates and promote/demote them. Everyone else is a `member`.
- **Lead pipeline** — create, search, edit, drag-and-drop across seven stages,
  activity timeline, notes, owner and deal value.
- **Document intake** — upload PDF/TXT/MD/CSV/JSON, extract text, pull goals,
  deliverables, timeline, budget, constraints, missing details and citations.
  PDFs are page-limited; scanned PDFs are rejected with a clear error.
- **Proposals** — generate drafts from processed documents, edit in the UI,
  approve, then send. **Sending is blocked until a proposal is approved.**
  Editing an approved proposal returns it to draft.
- **Follow-ups** — sending a proposal schedules a 3-step sequence. An admin
  dispatcher (button or background scheduler) sends due steps, retries failures
  up to a configurable limit, and cancels the sequence when a reply arrives.
- **Invoicing** — moving a lead to `won` drafts an invoice and schedules
  onboarding; both subscribe to the same stage-change event.
- **Admin panel** — team access, registered workflows, live due counts, manual
  dispatcher run, and recent workflow runs with durations and failures.
- **Auditability** — every workflow execution is stored in `workflow_runs`;
  every send, extraction, generation, stage change and reply is on the lead
  timeline. Timeline actors come from the session, never from client input.
- **Security hardening** — brute-force throttling on sign-in, token revocation
  on password change/reset, password policy, security headers + CSP, strict
  CORS, JSON body caps, upload content sniffing, and admin-only destructive
  actions. See [Security](#security) and [SECURITY.md](./SECURITY.md).

## Architecture

```mermaid
flowchart LR
    UI["Next.js UI\nlogin · Kanban · drawer · admin"] --> API["FastAPI\nsigned bearer auth + routers"]
    API --> DB[("SQLite / PostgreSQL")]
    API --> BUS["Workflow event bus\nsavepoint per handler"]
    BUS --> DOC["AI document extraction"]
    BUS --> SEQ["Proposal follow-up sequence"]
    BUS --> ONB["Won onboarding"]
    BUS --> INV["Invoice generation"]
    BUS --> AUD["Follow-up audit"]
    DOC --> AI["OpenAI / Anthropic / local fallback"]
    SEQ --> SCHED["Dispatcher + asyncio scheduler"]
```

- Core CRM routes (`app/api/*`) own CRUD and emit domain events.
- Workflows (`app/workflows/handlers.py`) subscribe to events. Each handler runs
  in its own savepoint; a failure is recorded without rolling back the business
  transaction that triggered it.
- `app/workflows/dispatcher.py` sends due follow-ups in batches and emits
  `follow_up.sent` after committing.
- `app/workflows/scheduler.py` runs the dispatcher on an interval inside the API
  process. It is deliberately small; for multi-instance deployments run the
  dispatcher as a single worker or move it to a queue.

## Quick start

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

On first start the app creates the SQLite database, applies the Alembic
migration, registers workflows, and starts the scheduler. Open
`http://localhost:8000/docs` for the API.

### Frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

The browser talks to the Next.js origin and Next proxies `/api/*` and `/health`
to `http://localhost:8000` (same-origin, so no CORS and no exposed API host).
Point the proxy elsewhere with `API_PROXY_TARGET=http://localhost:<port>`, or
set `NEXT_PUBLIC_API_URL` in `frontend/.env.local` when the API must be called
cross-origin from the browser.

Open `http://localhost:3000`.

### Demo data (optional)

Want the workspace populated before you click around? With the API running:

```powershell
cd backend
.\.venv\Scripts\python scripts\seed_demo.py --url http://127.0.0.1:8000
```

It creates an admin (`demo@crm.example` / `demo-passphrase-2026`), a member
(`maya@crm.example` / `kestrel-falls-42`), six leads across the pipeline, one
processed client brief and a proposal draft. It is idempotent — existing
companies and users are skipped — so it is safe to re-run.

1. Choose **Create account** on first run — this account becomes admin.
2. Create a lead, open it, upload a brief, generate a proposal.
3. Review/edit it, **Approve**, then **Send**.
4. Use **Send due now** or **Run automation** to dispatch follow-ups.
5. Move the lead to **Won** to create the draft invoice.
6. Open the account menu → **Admin & automation** to add teammates and inspect
   workflow runs.

## Configuration

Copy `.env.example` to `backend/.env` and adjust as needed.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./crm_automation.db` | SQLAlchemy URL. Use PostgreSQL in production. |
| `UPLOAD_DIR` | `uploads` | Where uploaded documents are stored. |
| `AUTO_MIGRATE` | `true` | Create/upgrade the schema at startup. |
| `ENVIRONMENT` | `development` | `production` refuses startup unless `JWT_SECRET` is strong (≥32 chars, not the dev default). |
| `JWT_SECRET` | dev value | Signs bearer tokens. **Must be changed in production.** |
| `ACCESS_TOKEN_TTL_MINUTES` | `720` | Token lifetime (12 hours). |
| `PASSWORD_MIN_LENGTH` | `8` | Minimum password length (≥ 8) on register, reset and change. |
| `LOGIN_MAX_ATTEMPTS` | `8` | Failed sign-ins per account per window before a `429` with `Retry-After`. |
| `LOGIN_MAX_ATTEMPTS_PER_IP` | `40` | Failed sign-ins per source IP per window. |
| `LOGIN_ATTEMPT_WINDOW_SECONDS` | `900` | Sliding window for both counters. |
| `TRUST_FORWARDED_FOR` | `false` | Honour `X-Forwarded-For` for throttling; enable only behind your own proxy. |
| `ALLOW_BEARER_TOKENS` | `true` | Keep `Authorization: Bearer` working for scripts. `false` = cookie-only sessions. |
| `AUTH_COOKIE_NAME` | `crm_session` | HttpOnly session cookie. |
| `CSRF_COOKIE_NAME` | `crm_csrf` | Readable double-submit CSRF cookie echoed in `X-CSRF-Token`. |
| `AUTH_COOKIE_SAMESITE` | `strict` | `strict`, `lax` or `none` (the last needs `AUTH_COOKIE_SECURE=true`). |
| `AUTH_COOKIE_SECURE` | unset | `Secure` flag; defaults to on in production, off in development. |
| `ENABLE_DOCS` | unset | `/docs` is on outside production, off in production; set `true` to override. |
| `SECURITY_HEADERS_ENABLED` | `true` | CSP, `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, HSTS in production. |
| `HSTS_SECONDS` | `31536000` | `Strict-Transport-Security` max-age (production only). |
| `MAX_JSON_REQUEST_BYTES` | `2097152` | Rejects oversized JSON bodies before they are parsed. |
| `AI_PROVIDER` | `local` | `local`, `openai`, or `anthropic`. |
| `OPENAI_API_KEY` | empty | Enables the OpenAI provider when set. |
| `ANTHROPIC_API_KEY` | empty | Enables the Anthropic provider when set. |
| `OPENAI_MODEL` / `ANTHROPIC_MODEL` | sensible defaults | Model names. |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_EMAIL` / `SMTP_USE_TLS` | empty / `587` | Real email delivery when `SMTP_HOST` is set (587 STARTTLS, 465 implicit TLS). |
| `EMAIL_WEBHOOK_URL` | empty | Only used when SMTP is unset; otherwise sends are simulated. |
| `CALENDAR_WEBHOOK_URL` | empty | If set, onboarding events POST there; otherwise simulated. |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins. |
| `SCHEDULER_ENABLED` | `true` | Run the in-process follow-up scheduler. |
| `DISPATCH_INTERVAL_SECONDS` | `60` | Scheduler interval. |
| `FOLLOW_UP_MAX_ATTEMPTS` | `3` | Retry limit before a follow-up is marked failed. |
| `MAX_UPLOAD_BYTES` | `10485760` | Upload size cap. |
| `MAX_PDF_PAGES` | `40` | PDF page processing cap. |

### AI behaviour

Both extraction and drafting go through `app/services/llm.py`. Every call
records whether output was AI-generated and which model produced it. If the
provider is unconfigured, times out, or returns malformed JSON, the request
falls back to the deterministic extractor/template and stores the provider error
on the result — a document or proposal is never lost because an API key is
missing.

## Workflows and extensibility

Events currently emitted:

- `document.uploaded`
- `opportunity.stage_changed`
- `follow_up.reply_received`
- `follow_up.sent`

Subscribers are registered in `register_workflows()`:

| Event | Workflow |
| --- | --- |
| `document.uploaded` | `ai_document_extraction` |
| `opportunity.stage_changed` | `proposal_followup_sequence` (to `proposal_sent`) |
| `opportunity.stage_changed` | `won_onboarding` (to `won`) |
| `opportunity.stage_changed` | `invoice_generation` (to `won`) |
| `follow_up.reply_received` | `stop_follow_ups_on_reply` |
| `follow_up.sent` | `follow_up_audit` |

To add a workflow (for example, a welcome email on `won`), write a handler that
returns a dict and subscribe it:

```python
from app.workflows.engine import event_bus


def handle_won_welcome(db, lead_id, payload):
    ...
    return {"status": "completed"}


event_bus.subscribe("opportunity.stage_changed", "won_welcome", handle_won_welcome)
```

Handlers receive a `Session`, the lead id (which may be `None`), and the event
payload. Return `{"status": "failed", ...}` to mark the run failed; raise for an
unexpected error and the engine records it without breaking the caller.

## Follow-up dispatch

Two ways to run it:

- **UI** — *Run automation* in the header, *Send due now* in a lead drawer, or
  *Run follow-up dispatcher* in the admin panel.
- **Background** — `scheduler_loop` calls `dispatch_due_follow_ups` every
  `DISPATCH_INTERVAL_SECONDS` while the API is running.

Each run sends only `scheduled` steps whose `scheduled_for` is due, increments
`attempts`, stores `last_error`, sets `sent_at`, and emits `follow_up.sent`.
Failures stay scheduled until `FOLLOW_UP_MAX_ATTEMPTS`, then become `failed`.

## Migrations and existing databases

Alembic lives in `backend/migrations`; the current head is created by
`alembic revision --autogenerate`. `init_db()` behaves as follows:

- **New database** — runs `alembic upgrade head`.
- **Legacy MVP database (no `alembic_version`)** — creates missing tables,
  additively adds new columns (`leads.owner_id`, document/proposal/follow-up
  fields, `duration_ms`, etc.), preserves existing rows, then stamps the head.
- **Current database** — runs an upgrade, which is idempotent.

To stamp/adopt an existing database manually:

```powershell
cd backend
.\.venv\Scripts\alembic stamp head
```

## Tests

Backend tests use a temporary SQLite database per test and override the FastAPI
database dependency, so they never touch your real data.

```powershell
cd backend
.\.venv\Scripts\pytest -q
.\.venv\Scripts\pytest -q --cov=app --cov-report=term-missing
```

Current suite: auth, users, leads, documents, proposals, follow-ups, invoices,
workflow engine/handlers, scheduler, migrations (fresh + legacy adoption),
services/LLM fallbacks, integrations, dashboard, and a dedicated
`tests/test_security_hardening.py` covering headers, throttling, token
revocation, password policy, upload sniffing and admin-only actions.

For a live end-to-end check against a running server:

```powershell
# terminal 1
cd backend
$env:DATABASE_URL="sqlite:///./_e2e.db"
$env:UPLOAD_DIR="./_e2e_uploads"
uvicorn app.main:app --port 8010

# terminal 2
cd backend
.\.venv\Scripts\python scripts\e2e_smoke.py http://127.0.0.1:8010
```

The smoke test covers registration, login, anonymous rejection, lead creation,
document upload/extraction, proposal approval gating, editing/versioning,
sending, sequence creation, dispatch, reply handling, win/invoice, workflow
audit and dashboard totals.

### Browser E2E tests (Playwright)

The Playwright suite clicks through the whole app against an **isolated**
stack: it deletes/recreates its own SQLite database, starts the API on port
8010, starts a local SMTP sink (so real SMTP delivery is verified without
external credentials), builds the frontend into `.next-e2e`, serves it on port
3100 and runs the tests. Your dev/prod instance and real data are never
touched.

```powershell
cd frontend
node node_modules/playwright/cli.js install chromium   # once, downloads the browser
node e2e/run.mjs                                        # or: npm.cmd run test:e2e
# No bundled browser available? Point it at any Chromium build:
E2E_CHROMIUM_PATH=/path/to/chromium node e2e/run.mjs
node e2e/run.mjs --no-build                             # reuse the last .next-e2e build
node e2e/run.mjs 03-leads                               # run one spec file
```

Specs live in `frontend/e2e/` and cover: first-admin bootstrap via the UI,
sign in/out and error states, dashboard KPIs, sidebar and account menu, Board
↔ List toggle persistence, search empty states, lead creation, notes, stage
changes (drawer select, card select, drag-and-drop), list sorting/filters,
document upload/processing/reprocess/delete, proposal generate/edit/approve/
send via real SMTP, follow-ups and reply handling, Won → invoice, admin panel
(team invite/role/deactivate, email status + test email, workflow runs,
dispatcher) and the mobile 390px layout. Logs from the last run are kept in
`frontend/.e2e-tmp/`.

## Production notes

SQLite is for local development only. For real use, run PostgreSQL.

### PostgreSQL

Option A — Docker (whole stack: Postgres + API + frontend):

```powershell
$env:JWT_SECRET = "<generated secret, at least 32 characters>"
$env:POSTGRES_PASSWORD = "<strong password>"
docker compose up --build
```

Option B — your own PostgreSQL (a local install or a free cloud instance,
e.g. Neon/Supabase/Railway), then set in `backend/.env`:

```
DATABASE_URL=postgresql+psycopg://user:password@host:5432/crm
```

A fresh database is migrated at startup (`AUTO_MIGRATE=true`, Alembic).
To move existing SQLite data across (row ids preserved, sequences reset;
the target must be empty):

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\migrate_sqlite_to_postgres.py --target-url "postgresql+psycopg://user:password@host:5432/crm"
```

### Security and email

#### Sign-in and sessions

- The browser signs in through `POST /api/auth/session` and receives an
  **HttpOnly, SameSite=Strict** session cookie. No credential is ever exposed to
  JavaScript, so an XSS cannot exfiltrate the session. Mutating requests must
  echo the readable `crm_csrf` cookie in `X-CSRF-Token` (double-submit CSRF).
- API clients can keep using `POST /api/auth/login` and bearer tokens; set
  `ALLOW_BEARER_TOKENS=false` to disable that path entirely.
- `POST /api/auth/logout` clears the cookies; `POST /api/auth/logout-all`
  revokes every session for that account (also exposed as **Sign out of all
  devices** in Account & security).
- Passwords use PBKDF2-HMAC-SHA256 at 260,000 iterations with a per-password
  salt. Login always performs a hash comparison (even for unknown emails) so
  response timing does not reveal whether an account exists.
- Failed sign-ins are throttled per account (`LOGIN_MAX_ATTEMPTS`) and per
  source IP (`LOGIN_MAX_ATTEMPTS_PER_IP`) over a sliding window; over the limit
  the API returns `429` with `Retry-After`. `X-Forwarded-For` is ignored unless
  `TRUST_FORWARDED_FOR=true`.
- Tokens carry a token-version claim. Changing a password, an admin resetting
  one, or deactivating an account bumps the version and immediately invalidates
  every token issued earlier. Changing your own password returns a fresh token
  so the current session keeps working.
- Password policy (`PASSWORD_MIN_LENGTH`, default 8) also refuses common
  passwords, single-character repeats, and passwords containing your name or
  email address.
- With `ENVIRONMENT=production` the app **refuses to start** unless
  `JWT_SECRET` is at least 32 characters and not the known dev default.
  Generate one: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
  Changing the secret invalidates existing tokens (users sign in again).
- Interactive API docs are served outside production and hidden in production
  (`ENABLE_DOCS=true` overrides).

#### Transport and request hardening

- Every API response carries `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy`, `Cross-Origin-Opener-Policy`, a restrictive
  `Content-Security-Policy`, `Cache-Control: no-store` and an `X-Request-ID`
  that is echoed in logs and error bodies.
- CORS only allows the exact `CORS_ORIGINS` list with explicit methods and
  headers; `*` is refused in production and disables credentials elsewhere.
- JSON bodies larger than `MAX_JSON_REQUEST_BYTES` are rejected with `413`.
- Unhandled errors return a generic message plus the request id — never a stack
  trace.
- The frontend sends its own CSP and hardening headers (`next.config.ts`),
  hides `X-Powered-By`, marks the workspace `noindex`, and proxies the API
  same-origin by default — which is what makes `SameSite=Strict` cookies work
  without CORS.

#### Authorization and data integrity

- Deleting a lead cascades to documents, proposals, invoices and follow-ups, so
  it is **admin only**. Members keep full day-to-day access.
- Lead owners must be active teammates; the API returns `422` for anything else.
- Timeline activity actors and email sends are attributed to the authenticated
  user; a client cannot forge an audit entry.
- Uploads are validated by suffix **and** content: a `.pdf` must contain a PDF
  header, and text formats must not contain binary data.
- The workspace must always keep one active admin: demoting or deactivating the
  last admin is refused.
- Containers run as unprivileged users, and docker-compose no longer publishes
  PostgreSQL to the host by default.
- Real email: set `SMTP_HOST`, `SMTP_PORT` (587 STARTTLS or 465 implicit
  TLS), `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` in `backend/.env`
  and restart the API. Without SMTP, `EMAIL_WEBHOOK_URL` is used if set,
  otherwise sends are simulated and nobody actually receives mail.
  Provider examples (Gmail App Password, Resend, Brevo, Mailtrap) are in
  `backend/.env` (locally) and `.env.example`. Verify from the app:
  **Account menu → Admin & automation → Email delivery** shows the active mode
  (SMTP / Webhook / Simulated) without exposing secrets and has a
  **Send test email** button (`GET /api/integrations/email`,
  `POST /api/integrations/email/test`, admin-only). Proposal sends and
  follow-up dispatch use the same transport, so a successful test means real
  email is live.
- Serve the frontend and API over HTTPS; restrict `CORS_ORIGINS`.
  `NEXT_PUBLIC_API_URL` is a build-time frontend setting (Docker build arg).
- Run one dispatcher worker, or replace the in-process scheduler with a queue.
- Uploaded files live on local disk (`UPLOAD_DIR`, a Docker volume in
  compose). For multi-instance deployments, back it with shared/object
  storage.
- Back up the database (`pg_dump`) and uploads together; proposal/document
  rows reference stored files.
