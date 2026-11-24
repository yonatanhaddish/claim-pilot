# Progress

> **AI assistants: read this first.** Update it at the end of every phase (see `docs/workflow.md`).

## Current state
- **Current phase:** Phase 2, done (awaiting "next phase")
- **Next up:** Phase 3, PII masking + structured extraction (needs `OPENAI_API_KEY` + `OPENAI_MODEL` in `backend/.env` only for manual runs; tests use the fake provider)
- **Blockers / needs user action:** none. Before Phase 9 (public deploy), change the weak demo password.

## Phase tracker
| # | Phase | Status |
|---|---|---|
| 1 | Backend foundation | done |
| 2 | Database schema (Supabase) | done |
| 3 | PII masking + structured extraction | not started |
| 4 | Deterministic rule checks | not started |
| 5 | Policy RAG with citations | not started |
| 6 | Full pipeline + persistence + telemetry | not started |
| 7 | Frontend (Next.js) | not started |
| 8 | Evaluation + CI quality gate | not started |
| 9 | Deployment | not started |
| 10 | Voice intake (AI phone agent) | not started |
| 11 | Documentation + demo | not started |

## Phase 1 checklist
- [x] `backend/` structure with placeholder modules (`app/`, `llm/`, `rag/`, `voice/`, `prompts/`, `tests/`)
- [x] `requirements.txt` (pinned)
- [x] `config.py` with pydantic-settings (all Phase 1 env vars)
- [x] `main.py`: `GET /health`, CORS restricted to `FRONTEND_ORIGIN`
- [x] `.env.example`
- [x] `/health` test with TestClient (plus CORS and settings tests)
- [x] ruff config + `backend/scripts.md`

## Phase 2 checklist
- [x] Migrations in `supabase/migrations/` (0100 extensions/types, 0200 core tables, 0300 audit log, 0400 policies + RAG, 0500 RLS)
- [x] pgvector enabled; `policy_chunks.embedding vector(1536)` with an HNSW cosine index
- [x] `review_events` append-only (UPDATE/DELETE/TRUNCATE triggers + SELECT-only grants)
- [x] RLS: adjusters see assigned claims, supervisors see all, anon nothing, API roles read-only
- [x] `match_policy_chunks(query_embedding, match_count, match_threshold)`
- [x] Migration runner (`python -m scripts.migrate`) + seed (`python -m scripts.seed`)
- [x] Unit tests (no DB) + DB tests (`tests/db/`, against a Supabase test project, rolled back)
- [x] DB tests run green against the test project (17/17)
- [x] Migrations + seed applied to the real project; RLS confirmed end to end through the Supabase API
- [x] Commit

## Log

### 2026-11-24: Phase 2 complete
**Verified:** ruff clean; pytest 33 passed (16 unit + 17 DB tests against the `claim-pilot-test` project, first try).
Main project: 5 migrations applied; seed created `adjuster@example.com` + `supervisor@example.com` and claims CP-DEMO-001..003; re-running the seed inserts nothing.
End-to-end check through Supabase Auth + REST: the adjuster sees CP-DEMO-001/002, the supervisor sees all 3, both get HTTP 403 trying to PATCH a claim, an invalid token gets 401.
Confirmed: Auth admin API `POST /auth/v1/admin/users` with only the `apikey: sb_secret_...` header works.

#### Phase 2 build notes
**Docs checked (2026-11-24):** Supabase API keys, pgvector/HNSW, RLS, Auth admin, connection strings; OpenAI embeddings.
- Supabase is deprecating legacy `anon`/`service_role` keys by end of 2026, so we use the new secret key (`sb_secret_...`, sent in the `apikey` header). **Renamed env var `SUPABASE_SERVICE_ROLE_KEY` → `SUPABASE_SECRET_KEY`** (deviation from the build plan).
- `text-embedding-3-small`: 1536 dims, $0.02 / 1M tokens, not deprecated. Vector size fixed at 1536.
- Use the **session pooler** connection string (port 5432, IPv4-compatible). The direct connection is IPv6-only on the free plan.

**Design decisions:**
- Browser roles get **SELECT only**; all writes go through the backend, which writes the audit event. RLS decides which rows each role can read.
- The new-user trigger always assigns `adjuster`, ignoring signup metadata, so nobody can self-promote. Supervisors are set server-side.
- The audit log has two independent locks: privileges, and triggers that block even the backend connection. Claims with audit history can't be deleted (`on delete restrict`).
- Our own migration runner (psycopg) instead of the Supabase CLI: no Docker or global install needed. It records versions in `supabase_migrations.schema_migrations`, the same table the CLI uses.
- DB tests run against a **separate Supabase test project** (the user chose this over local Docker), each test inside a rolled-back transaction. They skip without `TEST_DATABASE_URL`, and refuse to run if it equals `DATABASE_URL`.

**Follow-ups:**
- Phase 4 needs synthetic *insured policies* (policy period, vehicle, policy number, postal code) for the rule checks and the voice ID check. Not in the Phase 2 table list; add a migration then.
- Phase 6: the backend connects as `postgres` (bypasses RLS), so the role checks must be enforced in API code too.
- Turn off public sign-ups in Supabase (Authentication > Sign In / Providers), since staff accounts are created by the seed script.

### 2026-11-23: Phase 1 complete
**Built:** FastAPI skeleton with a `create_app()` factory, typed settings (`SecretStr` for secrets, `LLM_PROVIDER` defaults to `fake`), CORS allow-list, a root `.gitignore`, and the docs layer (`CLAUDE.md`, `docs/`).
**Pinned versions (latest at install time, Python 3.13.4):** fastapi 0.165.0, uvicorn 0.54.0, pydantic 2.14.4, pydantic-settings 2.16.3, openai 3.58.0, python-dotenv 1.2.4, httpx 0.28.1, psycopg[binary] 3.3.9, pytest 9.2.0, ruff 0.17.6.
**Verified:** `pytest` gives 5 passed; `ruff check .` and `ruff format --check .` are clean; uvicorn serves `/health` → `{"status":"ok","llm_provider":"fake"}` and `/docs` → 200.
**Deviations from plan:**
- The repo had no `.gitignore` (the plan assumed one). Added one covering Python, Node, Supabase and env files.
- Used `backend/scripts.md` instead of a Makefile, because Git Bash on Windows usually has no `make`.
- `FRONTEND_ORIGIN` accepts a comma-separated list, so localhost and Vercel can both be allowed in Phase 9.
**Follow-ups:**
- A root `.env.local` exists (git-ignored). The backend reads `backend/.env`, so move the needed values there in `KEY=value` form.
- The demo password is weak (fine locally). Change it before the Phase 9 public deploy.
