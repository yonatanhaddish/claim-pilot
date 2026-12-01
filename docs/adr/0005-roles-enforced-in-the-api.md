# ADR 0005: The backend enforces roles itself; RLS protects direct access

- **Status:** accepted
- **Date:** 2026-11-24 (Phases 2 and 6)

## Context
Supabase offers Row Level Security (RLS), so a browser can query the database directly and Postgres decides which rows each user sees. This app also needs server-side steps the browser must never do itself: PII masking, AI calls, rule checks, audit logging. The backend connects with a database user that **bypasses RLS**.

## Decision
- **All data goes through FastAPI.** The browser uses Supabase Auth only to log in, then sends its access token to the API. The API verifies the token locally (ES256 via Supabase's public keys) and takes the user's **role from our `profiles` table**, never from the token.
- **Every query in the API filters by role:** supervisors see all claims; adjusters see only claims assigned to them. A claim the user can't see returns **404, not 403**, so its existence isn't revealed.
- **RLS stays on as a second lock** for anyone reaching the database directly: anonymous users see nothing, logged-in staff get read-only access to their rows, and only the backend writes.
- The new-user trigger always assigns `adjuster`; supervisors are set server-side, so nobody can self-promote.

## Alternatives considered
- **Browser talks to Supabase directly, RLS only:** less backend code, but masking, AI calls and audit logging would need edge functions or triggers. It also spreads business logic across two places.
- **Backend connects as each user (RLS applies to the API too):** more secure in theory, but needs per-request database sessions with the user's JWT, which is complex with a connection pool and the analysis transaction.

## Consequences
- Easier: one place where roles are enforced and tested (API integration tests use real token checks with a local key); the UI hides supervisor-only items purely for convenience.
- Harder: role filtering must not be forgotten in any new query. The API tests check that adjusters can't see or change others' claims.
- Watch: the backend's database credentials are powerful, so they live only in Render's environment and `backend/.env` (git-ignored).
