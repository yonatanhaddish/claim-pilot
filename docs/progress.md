# Progress

> **AI assistants: read this first.** Update it at the end of every phase (see `docs/workflow.md`).

## Current state
- **Current phase:** Phase 1, done (awaiting "next phase")
- **Next up:** Phase 2, Database schema (Supabase)
- **Blockers / needs user action:** none for Phase 1. Phase 2 needs a Supabase project URL, service-role key and DB connection string in `backend/.env`.

## Phase tracker
| # | Phase | Status |
|---|---|---|
| 1 | Backend foundation | done |
| 2 | Database schema (Supabase) | not started |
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

## Log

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
