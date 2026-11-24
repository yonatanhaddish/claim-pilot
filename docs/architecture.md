# Architecture

> Living document. Updated as components are built (see `docs/workflow.md`).

## Target data flow

```mermaid
flowchart LR
    Caller((Caller)) -->|phone| Twilio --> Voice[voice/ agent<br/>OpenAI Realtime]
    Adjuster((Adjuster)) --> FE[Next.js frontend<br/>Vercel]
    Voice --> API
    FE -->|Supabase JWT| API[FastAPI backend<br/>Render]
    API --> PII[pii.py<br/>mask]
    PII --> EX[extraction.py<br/>LLM + Pydantic]
    EX --> RU[rules.py<br/>deterministic]
    RU --> RAG[rag/<br/>pgvector search + cited findings]
    RAG --> DB[(Supabase Postgres<br/>+ pgvector, RLS)]
    API --> DB
    FE -->|review / approve| API -->|append-only| Audit[(review_events)]
```

## Built so far
| Component | Status | Notes |
|---|---|---|
| FastAPI app (`backend/app/main.py`) | done (Phase 1) | `create_app()` factory; `/health`; CORS limited to `FRONTEND_ORIGIN` |
| Settings (`backend/app/config.py`) | done (Phase 1) | pydantic-settings; secrets as `SecretStr`; `LLM_PROVIDER` defaults to `fake` |
| DB schema (`supabase/migrations/`) | done (Phase 2) | profiles, claims, extractions, rule_results, review_events (append-only), policies, policy_chunks (vector 1536, HNSW), call_sessions |
| Security (RLS) | done (Phase 2) | anon: nothing · adjuster: assigned claims + child rows · supervisor: all · API roles SELECT-only; writes go via the backend |
| Migration runner + seed (`app/migrations.py`, `app/seed.py`, `scripts/`) | done (Phase 2) | psycopg; tracked in `supabase_migrations.schema_migrations` |
| Everything else | placeholder | see `docs/progress.md` |
