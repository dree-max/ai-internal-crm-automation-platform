# Improvement plan

A working document for the UI/UX and security pass. Wave 1 is merged into this
branch; the backlog below is ordered by user impact per unit of risk.

## Wave 1 — done in this pass

### Security

| Area | Change |
| --- | --- |
| Sign-in | Per-account and per-IP sliding-window throttling with `429` + `Retry-After`; spoof-resistant IP handling |
| Enumeration | Constant-work hash comparison for unknown accounts, identical error message |
| Sessions | Token-version claim; password change/reset/deactivation revoke every earlier token; self-service change returns a fresh token |
| Passwords | Shared policy (length, common-password blocklist, repeats, name/email reuse) on register, reset and change |
| Accounts | Last active admin cannot be demoted or deactivated |
| API surface | Security headers + CSP, `no-store` for API data, HSTS, request ids, JSON body cap, generic 500s, docs off in production |
| CORS | Explicit allowlist/methods/headers; wildcard refused in production, credentials disabled elsewhere |
| Authorization | Lead delete is admin-only; owner must be an active teammate; audit actors cannot be forged |
| Uploads | Content sniffing (`%PDF-` header, no binary in text files) on top of the suffix allowlist |
| Frontend | CSP + hardening headers, `X-Powered-By` removed, `noindex`, same-origin API proxy |
| Deployment | Non-root containers with healthchecks, PostgreSQL no longer published, `.env`/upload exclusions verified |
| Tests | `backend/tests/test_security_hardening.py` — 33 tests pinning the above |

### UI / UX

| Area | Change |
| --- | --- |
| Feedback | Toast system (success / error / info, auto-dismiss, `aria-live`) replaces the amber banner that was used for both errors and successes |
| Errors | Persistent banner is now only for connectivity/load failures, with **Retry** and **Dismiss** |
| Dialogs | Shared focus trap: Tab cycling, Escape, background scroll lock, focus restore, nested-dialog aware — applied to lead drawer, new lead, upload and admin panel |
| Account | New **Account & security** modal: change password with show/hide, confirmation, server policy messages, other sessions revoked |
| Sign-in | Show/hide password, Caps Lock warning, autocomplete hints, strength meter and policy hint on registration |
| First load | Skeleton board instead of a flash of "No leads yet" |
| Keyboard | `/` focuses search, `n` opens a new lead, `?` lists shortcuts; `aria-keyshortcuts` on both controls |
| Session | Warns five minutes before expiry, signs out cleanly on `401`, single logout path for every request |
| Resilience | Branded `error.tsx` boundary with support code, `not-found.tsx`, skip-to-content link |
| Accessibility | Reduced-motion support, higher-contrast mode, search labelled, alerts with `role` |
| Metadata | Title template, theme colour, `noindex` robots, app icon |

## Wave 2 — shipped: cookie sessions

| Area | Change |
| --- | --- |
| Session storage | HttpOnly + SameSite=Strict session cookie; bearer path kept for scripts and switchable off |
| CSRF | Double-submit cookie enforced on cookie-authenticated writes; bearer requests exempt |
| Endpoints | `POST /api/auth/session`, `POST /api/auth/logout`, `POST /api/auth/logout-all`, `GET /api/auth/csrf` |
| UI | Sign-in/sign-out use cookies; Account & security gained **Sign out of all devices**; session expiry comes from a server-issued lifetime |
| Tests | 12 new backend tests (`tests/test_cookie_sessions.py`) and the full 17-test Playwright suite now exercises cookies through the same-origin proxy |

## Wave 3 — next, highest value first

1. **Pagination + server-side search.** `listLeads(limit 500)` is already the
   ceiling; add cursor pagination and use `q`/`stage`/`owner_id` filters (the
   API supports them today) so the board stays fast past a few thousand leads.
2. **Saved views and filters.** "My leads", "Stale > 7 days", "Proposals
   awaiting approval" — the schema already has everything needed.
3. **Optimistic stage moves with rollback.** The board currently refetches after
   every drag; optimistic updates with an error rollback would feel instant.
4. **Proposal editor polish.** Side-by-side markdown preview, unsaved-change
   guard when closing the drawer, and inline character/word count.
5. **Activity timeline filters.** Filter by kind (note/stage/ai/email) and actor.
6. **Command palette (⌘K).** Jump to a lead, run the dispatcher, open admin —
   reuses the existing shortcuts and modal primitives.
7. **Empty/error states per tab** in the lead drawer, with retry, instead of a
   single drawer-level error line.
8. **Bulk actions in list view.** Reassign owner, move stage, export CSV
   (admin-gated for delete).
9. **Mobile navigation.** The sidebar is desktop-only; add a bottom bar or sheet
   for Pipeline / Leads / Automation at 390px.
10. **Onboarding checklist** for a brand-new workspace: create lead → upload
    brief → generate proposal → approve → send.

## Wave 4 — security depth

1. **TOTP MFA for admins**, then OIDC/SSO for the whole workspace.
2. **Shared rate-limit store** (Redis) and edge throttling.
3. **`auth_events` audit table** with admin view/export and login alerts.
4. **Malware scanning** on upload (ClamAV) and an antivirus failure state.
5. **Nonce-based CSP** via Next middleware; drop `'unsafe-inline'`.
6. **Origin/Sec-Fetch-Site checks** alongside the double-submit CSRF token.
7. **Refresh/rotation tokens** with idle timeout and "sign out everywhere".
8. **CI gates**: `pip-audit`, `npm audit`, `ruff`, `eslint`, Playwright a11y
   assertions, and the security test file as required checks.

## How to verify this pass

```bash
# Backend: unit + integration (includes the hardening suite)
cd backend && .venv/bin/pytest -q

# Frontend: types and production build
cd frontend && npx tsc --noEmit && npm run build

# Full-stack smoke against a running API
cd backend && .venv/bin/python scripts/e2e_smoke.py http://127.0.0.1:8000

# Browser suite (isolated stack; needs a Chromium, bundled or via E2E_CHROMIUM_PATH)
cd frontend && node e2e/run.mjs
```
