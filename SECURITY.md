# Security

This document describes what the platform enforces today, how to deploy it
safely, and which risks are deliberately left to a follow-up. It is written for
the people who operate the workspace, not just the people who read the code.

## Embedding and clickjacking

The UI ships `frame-ancestors 'none'` and `X-Frame-Options: DENY`, so it cannot be
framed by anyone. Hosted previews and portal embeds opt in explicitly:

```bash
FRAME_ANCESTORS="'self' https://portal.example.com" npm run build
```

When framing is allowed the CSP directive is authoritative and `X-Frame-Options`
is dropped, since it cannot express a list.

### Cookies inside a frame (CHIPS)

A framed document on another site cannot store `SameSite=Strict` cookies — the
browser discards them, so a preview pane would sign in and then 401 on the very
next request. When a request is embedded (`Sec-Fetch-Dest: iframe`, a cross-site
`Referer`, or the SPA's `X-Embed-Frame: 1` hint), the API issues
`SameSite=None; Secure; Partitioned` cookies instead. Partitioning (CHIPS) scopes
the session to the embedding site, so the relaxed SameSite does not widen the
cookie's reach. CSRF protection still applies via double-submit, because
`SameSite=None` alone is not a CSRF defence.

Top-level visits keep `SameSite=Strict`.

If a browser or proxy refuses cookies altogether (sandboxed frames, cookie-
stripping proxies, hardened privacy modes), sign-in falls back to the bearer
endpoint and keeps the token in a JavaScript closure: never in `localStorage`,
never in `document.cookie`, gone when the tab closes. The Account panel states
which mode is in use. The fallback only engages after a cookie sign-in is proven
unusable, so normal deployments stay cookie-only.

## Threat model in one paragraph

A small internal sales team uses the CRM. The assets worth protecting are client
documents (often commercially sensitive), proposal content, contact data,
invoices, and the ability to send email as the company. The realistic threats
are: someone guessing or stuffing credentials, a stolen or leaked session token,
a malicious or malformed upload, a compromised browser session (XSS), an
over-privileged teammate deleting data, and an accidental production
misconfiguration (default secret, open CORS, exposed docs). The API is assumed
to run behind HTTPS on a host you control.

## What is enforced

### Authentication

| Control | Implementation |
| --- | --- |
| Password storage | PBKDF2-HMAC-SHA256, 260,000 iterations, 16-byte random salt, constant-time comparison |
| Password policy | Minimum 8 characters (`PASSWORD_MIN_LENGTH`), rejects common passwords, single-character repeats, and passwords containing your name or email |
| Timing / enumeration | Unknown accounts still run a full hash comparison; the error message is identical to a wrong password |
| Brute force | Sliding-window counters per account and per source IP, `429` + `Retry-After`; `X-Forwarded-For` ignored unless `TRUST_FORWARDED_FOR=true` |
| Session storage | HttpOnly + SameSite=Strict session cookie; no credential is readable by JavaScript |
| CSRF | Double-submit cookie: cookie-authenticated writes must echo `crm_csrf` in `X-CSRF-Token` |
| Session revocation | Tokens carry a `tv` claim checked against `users.token_version`; password change, admin reset, "sign out everywhere" and deactivation bump it |
| Production guard | Startup fails with `ENVIRONMENT=production` and a missing, short, or default `JWT_SECRET` |

### Transport and API surface

- Security headers on every API response: `nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy`,
  `Cross-Origin-Opener-Policy`, restrictive CSP, `Cache-Control: no-store` for
  `/api/*`.
- HSTS in production (`HSTS_SECONDS`).
- CORS is an explicit allowlist with explicit methods/headers. `*` is refused in
  production and disables credentialed requests in development.
- JSON request bodies are capped (`MAX_JSON_REQUEST_BYTES`, default 2 MB).
- Interactive docs (`/docs`, `/redoc`, `/openapi.json`) are disabled in
  production unless `ENABLE_DOCS=true`.
- Unhandled errors return `{"detail": "Internal server error", "request_id": …}`;
  stack traces stay in the server log.
- Every response carries an `X-Request-ID` (client-supplied values are validated
  and otherwise replaced) that also appears in log lines and error bodies.

### Frontend

- CSP, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `X-DNS-Prefetch-Control:
  off`, and HSTS in production (`frontend/next.config.ts`).
- `X-Powered-By` removed; workspace marked `noindex, nofollow, nocache`.
- The API is proxied same-origin by default, so the browser never needs CORS and
  the API host is not exposed to the client.
- Session expiry is surfaced before it happens and a `401` from any endpoint
  ends in a clean sign-in instead of a broken screen.
- Sign-in throttling is visible to the user (`429` message from the API).

### Authorization and data integrity

- Every CRM route requires a valid session; admin routes require the live
  `admin` role from the database (a stale token claim is ignored).
- Deleting a lead (which cascades to documents, proposals, invoices and
  follow-ups) is admin-only. Dispatch and team management are admin-only.
- Lead owners must be active teammates (`422` otherwise).
- Timeline `actor` and outbound-email attribution come from the session, not the
  request body, so audit entries cannot be forged.
- The last active admin cannot be demoted or deactivated.

### Uploads

- Suffix allowlist: PDF, TXT, MD, CSV, JSON.
- Content validation: a `.pdf` must contain a `%PDF-` header within the first
  1 KB; text formats must not contain binary (NUL) bytes.
- Size cap (`MAX_UPLOAD_BYTES`), PDF page cap (`MAX_PDF_PAGES`), sanitized
  filenames, server-generated storage names inside `UPLOAD_DIR`.
- Scanned/encrypted PDFs are rejected with a clear failure state rather than
  silently storing nothing.

### Supply chain and containers

- Containers run as unprivileged users (`app`, `nextjs`) with healthchecks.
- PostgreSQL is not published to the host in `docker-compose.yml` by default.
- `.env` and uploaded files are ignored by git and by Docker build contexts.

## Deployment checklist

1. `ENVIRONMENT=production` and a unique `JWT_SECRET` of 32+ random characters.
2. Terminate TLS in front of the API and frontend; never serve them over plain
   HTTP on a public address.
3. Set `CORS_ORIGINS` to the exact frontend origin(s).
4. Keep `TRUST_FORWARDED_FOR=false` unless a reverse proxy you control sets the
   header — then also run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy>`.
5. Leave `ENABLE_DOCS` unset (docs off) in production.
6. Use PostgreSQL, back up the database and `UPLOAD_DIR` together.
7. Run exactly one scheduler/dispatcher worker, or move dispatch to a queue.
8. Keep dependencies current and review the changelog before upgrading Next.js,
   FastAPI or `pypdf`.
9. Put the login endpoint behind an edge rate limiter as a second layer.
10. Verify from **Account menu → Admin & automation → Email delivery** that
    outbound email uses the transport you expect.

## Known limitations and follow-ups

These are real, documented gaps rather than oversights:

1. **Bearer tokens remain available for scripts** (`ALLOW_BEARER_TOKENS`,
   default on). Set it to `false` for a cookie-only deployment; the web UI never
   uses them.
2. **Rate limiting is in-process.** It resets on restart and is per instance.
   Next step: a shared Redis counter, or enforce it at the edge.
3. **Account lockout can be abused** to keep a known user out for one window
   (15 minutes by default). Acceptable for an internal tool; tune
   `LOGIN_MAX_ATTEMPTS` if it is not.
4. **No MFA or SSO yet.** Next step: TOTP for admins, then OIDC.
5. **CSRF relies on the double-submit pattern** rather than an origin check.
   SameSite=Strict is the primary defence; an `Origin`/`Sec-Fetch-Site` check is
   a cheap next step.
6. **No malware scanning.** Type and content checks stop accidental uploads of
   the wrong file, not deliberately malicious PDFs. Next step: ClamAV on intake.
7. **Auth events are logged, not stored in the database.** Next step: an
   append-only `auth_events` table with an admin view and export.
8. **No idle timeout.** Tokens expire after 12 hours regardless of activity.
   Next step: sliding sessions with a shorter idle limit.
9. **CSP uses `'unsafe-inline'` for scripts** because Next inlines its bootstrap.
   Next step: nonce-based CSP via middleware.

## Reporting a vulnerability

Email the maintainer privately with reproduction steps and impact. Please do not
open a public issue for an unfixed vulnerability. Expect an acknowledgement
within a few business days.
