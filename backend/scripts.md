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

## Lint / format
```bash
ruff check .          # lint
ruff check . --fix    # auto-fix what it can
ruff format .         # format code
```

## Pre-commit check (what CI runs)
```bash
ruff check . && ruff format --check . && pytest -q
```
