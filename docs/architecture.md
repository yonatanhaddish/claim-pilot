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
| PII masking (`app/pii.py`) | done (Phase 3) | regex + cue-based names; placeholder map restores values for display |
| LLM layer (`app/llm/`) | done (Phase 3) | `LLMProvider` protocol; `FakeProvider`; `OpenAIProvider` (Responses API, strict JSON schema, `store=False`) |
| Extraction (`app/extraction.py`, `prompts/extraction_v1.md`) | done (Phase 3) | validate → evidence-is-a-quote check → 1 retry → `needs_manual_review` |
| Rules (`app/rules.py`) | done (Phase 4) | 7 pure checks → pass / flag (+ action) / skipped |
| Insured policies (`insured_policies`, `app/policies.py`) | done (Phase 4) | looked up from the PII map's policy number, never chosen by the LLM |
| Policy documents (`data/policies/`) | done (Phase 5) | 3 synthetic Markdown docs, `## Section <id> <title>` = one chunk |
| Embeddings (`app/llm/embeddings.py`) | done (Phase 5) | `Embedder` protocol; `OpenAIEmbedder` (text-embedding-3-small, 1536); `FakeEmbedder` for tests |
| RAG (`app/rag/ingest.py`, `search.py`, `answer.py`) | done (Phase 5) | idempotent ingest → PII-free query → `match_policy_chunks` (top-k + threshold) → findings with citations validated in code |
| Pipeline (`app/pipeline.py`) | done (Phase 6) | mask → extract → policy lookup → rules → RAG → save, in a savepoint; failure → `needs_manual_review` |
| Telemetry (`app/telemetry.py`, `llm_calls`) | done (Phase 6) | per-call tokens, latency, estimated cost, prompt version; `/metrics` |
| Auth (`app/auth.py`) | done (Phase 6) | Supabase JWT verified via JWKS (ES256); role from `profiles`; anonymous sessions rejected |
| Claims API (`app/api.py`, `app/claims.py`) | done (Phase 6) | create/analyze, list, detail, review (edit/approve, audit-logged), metrics; roles enforced in SQL |
| `GET /me`, OpenAPI export (`app/api.py`, `scripts/export_openapi.py`) | done (Phase 7) | the frontend's role lookup; schema → generated TypeScript types |
| Frontend (`frontend/`) | done (Phase 7) | Next.js 16 + Tailwind; Supabase Auth login in the browser, all data via FastAPI with the access token; queue, new claim, review screen (evidence highlighting, edit, approve, audit), metrics |
| Evals (`evals/`, `app/evaluation.py`, `app/rag/memory_index.py`) | done (Phase 8) | 25 labelled synthetic claims → accuracy, hallucination, citations, escalation, latency, cost → `evals/results/latest.md`; in-memory policy search, no DB |
| CI (`.github/workflows/ci.yml`) | done (Phase 8) | every push: ruff + pytest (fake AI), frontend lint/types/tests/build, API-types drift check; manual: real evals with an accuracy gate |
| Deployment (`render.yaml`, `docs/deployment.md`) | done (Phase 9) | backend on Render free tier (virginia), frontend on Vercel (root `frontend`), main Supabase project; CORS = the Vercel production domain only |
| Voice intake (`app/voice/`, `prompts/voice_agent_v1.md`) | built (Phase 10) | Twilio Media Streams ⇄ OpenAI Realtime (μ-law passthrough); code + prompt escalation; end of call → call_sessions + voice claim → pipeline. See `docs/voice.md` |
| Everything else | placeholder | see `docs/progress.md` |
