# ADR 0007: A small in-house migration runner instead of the Supabase CLI

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 2)

## Context
The schema evolves through numbered SQL files in `supabase/migrations/`. The Supabase CLI applies them, but it needs a global install and, for most workflows, Docker. Neither fits this Windows setup, and the CI and test-project flows need to apply migrations from Python anyway.

## Decision
`app/migrations.py` (run with `python -m scripts.migrate`) applies pending `.sql` files in order with psycopg, each in its own transaction, and records them in `supabase_migrations.schema_migrations`, **the same table the Supabase CLI uses**. `--status` lists applied and pending files. Applied migrations are never edited; changes go in a new file.

## Alternatives considered
- **Supabase CLI:** the official tool, but it needs a global install and Docker for local development.
- **Alembic or another Python framework:** powerful, but built around ORM models we don't use; plain SQL files are easier to read and review.
- **Pasting files into the Supabase SQL editor:** works, but nothing records what was applied.

## Consequences
- Easier: one command on any machine with Python; the DB test fixtures reuse the same runner; the history stays compatible with the CLI if the project switches later.
- Harder: no down-migrations or diffing; rollback means writing a new migration.
