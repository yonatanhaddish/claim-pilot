# ADR 0006: Database tests run against a separate Supabase test project

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 2)

## Context
The schema relies on real Postgres features: pgvector, RLS policies, triggers that make the audit log append-only, Supabase's `auth` schema. Mocking the database would test nothing that matters. The usual answer is a local Supabase stack in Docker, but the developer's Windows machine doesn't run Docker.

## Decision
Database tests (`backend/tests/db/`) run against a **second, free Supabase project** used only for tests (`TEST_DATABASE_URL`). Every test runs inside a transaction that is rolled back, so the test project stays clean. Safety rails:
- DB tests **skip** when `TEST_DATABASE_URL` isn't set (so unit tests and CI run anywhere).
- They **refuse to run** if `TEST_DATABASE_URL` equals `DATABASE_URL`, so they can never touch the real data.
- Migrations are applied to the test project automatically before the tests.

## Alternatives considered
- **Local Supabase in Docker:** the standard approach, but Docker isn't available on this machine.
- **SQLite or an in-memory fake:** no pgvector, no RLS, no Postgres triggers; the tests would pass while production broke.
- **Testing against the main project:** fast to set up, but risks real data.

## Consequences
- Easier: tests exercise the real database features exactly as production does; no local setup beyond one env var.
- Harder: slower (about 4 minutes for 58 DB tests, since each query is a network round trip) and needs internet. The CI job runs unit tests only (DB tests skip there) to stay fast and free of database credentials.
- Watch: the test project's password is a secret like any other (it was rotated once after appearing in a log).
