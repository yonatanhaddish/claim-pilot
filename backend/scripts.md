# Backend commands (Windows · Git Bash)

All commands run from `backend/`.

## One-time setup
```bash
cd backend
py -m venv .venv
source .venv/Scripts/activate      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env               # then fill in values (never commit .env)
```

## Every session
```bash
cd backend
source .venv/Scripts/activate
```

## Run the API
```bash
uvicorn app.main:app --reload
# http://127.0.0.1:8000/health   → {"status":"ok",...}
# http://127.0.0.1:8000/docs     → interactive Swagger UI
```

## Test
```bash
pytest            # all tests; uses the fake LLM provider, no API key needed
pytest -q -k health   # just tests whose name matches "health"
```

## Try the AI extraction
```bash
python -m scripts.try_extract                      # demo claim 1 (also: 2, 3)
python -m scripts.try_extract "my car was hit..."  # your own text
```
Prints what the AI saw, the extraction, then the rule checks (PASS / FLAG / SKIP).
If DATABASE_URL is set, the policy number in the text is looked up so the policy rules run.
Uses LLM_PROVIDER from .env: `fake` returns an all-null draft (free); `openai` makes a real call.
Or use the API: `POST /claims/extract` with `{"text": "...", "reported_on": "2026-11-24"}` in /docs.

## Database (Supabase)
```bash
python -m scripts.migrate --status   # which migrations are applied / pending
python -m scripts.migrate            # apply pending migrations (uses DATABASE_URL)
python -m scripts.seed               # demo users + claims (idempotent)
```
Migrations live in `../supabase/migrations/` and are named `<timestamp>_<name>.sql`.
To add one: create a new file with a later timestamp. Never edit an applied one.

Alternative without Python: paste each file, in order, into Supabase dashboard > SQL Editor.
(The migrate script records what it applied; the SQL editor does not.)

## Reset claim data (cannot be undone)
```bash
python -m scripts.reset_data          # dry run: shows row counts
python -m scripts.reset_data --yes    # deletes all claims + their history; claim numbers restart at CP-10001
```
Keeps logins, insured policies and policy documents. The only code that bypasses the
append-only audit log (trigger off and on again inside one transaction).

## Change the demo password
```bash
python -m scripts.set_demo_password   # sets both demo logins to DEMO_USER_PASSWORD, then test-logs in
```
`scripts.seed` only creates missing accounts; it does not change an existing password.

## Policy search (RAG)
```bash
python -m scripts.ingest_policies --dry-run   # parse data/policies/*.md, list sections
python -m scripts.ingest_policies             # embed + store (re-run: only changed sections)
python -m scripts.try_rag 1                   # demo claim 1-3 (or your own text): extraction → search → cited findings
python -m scripts.try_rag --search "hail dented my roof"   # search only: scores vs the threshold
```
Needs DATABASE_URL. With `LLM_PROVIDER=openai` it uses real embeddings (needs OPENAI_EMBEDDING_MODEL).
Ingesting with `fake` stores bag-of-words vectors: fine for offline tests, useless for real search.
After switching to `openai`, run ingest again: the model name is part of the hash, so it re-embeds.

## API end to end (real logins, real DB, configured AI)
```bash
python -m scripts.smoke_api   # logs in as the demo users, checks roles, analyzes new demo claims, prints /metrics
```
To try the API in the browser: `uvicorn app.main:app --reload` → http://127.0.0.1:8000/docs →
"Authorize" → paste an access token (from Supabase Auth login; the frontend does this for you).

## Frontend API types
```bash
python -m scripts.export_openapi   # writes frontend/openapi.json (no keys needed)
cd ../frontend && npm run gen:api  # regenerates src/lib/api-schema.ts
```
Run both after changing any request/response model in `app/api_models.py` or `app/schemas.py`.

## Evals (real AI, ~$0.02)
```bash
python ../evals/run_evals.py        # 25 synthetic claims → evals/results/latest.md
```
Exit code 1 when field accuracy is below `EVAL_MIN_FIELD_ACCURACY` (default 0.85). See `evals/README.md`.

## Database tests
```bash
pytest tests/db -v    # needs TEST_DATABASE_URL (separate test project); skipped otherwise
```
Each test runs in a transaction that is rolled back, so the test project stays clean.
The first run applies migrations to the test project.

## Lint / format
```bash
ruff check .          # lint
ruff check . --fix    # auto-fix what it can
ruff format .         # format code
```

## Pre-commit check (what CI runs)
```bash
ruff check . ../evals && ruff format --check . ../evals && pytest -q
# frontend: cd ../frontend && npm run lint && npm run typecheck && npm test && npm run build
```
