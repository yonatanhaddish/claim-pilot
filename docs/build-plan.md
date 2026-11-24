# ClaimPilot AI — Build Plan

> Source of truth for scope. Progress is tracked in `docs/progress.md`; process in `docs/workflow.md`.
> Work **one phase at a time**. At the end of each phase, stop, summarize what was built, show how to run/test it, and wait for "next phase".

---

## 0. Context

**Who the user is:** Full-stack engineer (Next.js, TypeScript, Tailwind, Supabase), newer to Python and AI engineering. **Explain briefly what each piece does and why**, so every file can be explained in an interview.

**What we're building:** ClaimPilot AI, a human-in-the-loop insurance claims assistant for a portfolio project (targeting an AI Developer role at a Canadian P&C insurer).

1. **Voice intake (later phase):** a caller reports an auto claim by phone. An AI voice agent collects the details and creates a claim.
2. **Claim analysis:** the backend masks personal data, extracts structured fields with evidence and confidence, runs deterministic rule checks, and retrieves the relevant policy clauses with citations (RAG).
3. **Human review:** an adjuster reviews the AI draft, corrects it and approves it. Every action is logged in an append-only audit trail.
4. **Evaluation:** a labelled set of synthetic claims measures accuracy, latency and cost. CI fails if quality drops.

**Non-negotiable product rules**
- The AI **never** approves claims, denies coverage or calculates payouts. It drafts; a human decides.
- If the AI fails or returns invalid output, the system **routes to manual review**. It never crashes or guesses.
- Use **synthetic data only**. No real customer data. Don't claim to implement any real insurer's policies.
- Mask personal data (names, phone numbers, emails, licence plates, policy numbers) **before** any LLM call.

**Environment**
- Windows, **Git Bash** terminal, VS Code.
- Python command is `py` (not `python3`). Virtual env: `py -m venv .venv` then `source .venv/Scripts/activate`.
- Node 20+, Git installed.
- Accounts ready: GitHub, Supabase, OpenAI Platform (API key), Vercel, Render. Twilio later.

**Engineering rules**
- Never commit secrets. Use `.env` (git-ignored) plus `.env.example` (committed, no real values).
- Never hardcode model names. Read them from env vars (`OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `OPENAI_REALTIME_MODEL`).
- **APIs change.** Before writing code against OpenAI, Twilio, Supabase or Render, check the current official docs or SDK version instead of relying on memory.
- Write tests for every backend module. LLM calls must be **mockable** (a fake provider for tests), so tests run without an API key and cost nothing.
- Small, clear commits at the end of each phase, with a descriptive message.
- Keep code simple and readable over clever. Add type hints (Python) and strict TypeScript.

---

## Target architecture

```
claim-pilot/
├── backend/                 # Python 3.13 + FastAPI  → deployed on Render
│   ├── app/
│   │   ├── main.py          # FastAPI app, routes, CORS
│   │   ├── config.py        # settings from env vars
│   │   ├── schemas.py       # Pydantic models
│   │   ├── pii.py           # personal-data masking
│   │   ├── llm/             # provider interface + OpenAI impl + fake for tests
│   │   ├── extraction.py    # structured extraction with evidence + confidence
│   │   ├── rules.py         # deterministic checks
│   │   ├── rag/             # chunking, embeddings, vector search
│   │   ├── pipeline.py      # orchestrates the full analysis
│   │   ├── db.py            # Supabase/Postgres access
│   │   ├── telemetry.py     # tokens, latency, cost, prompt version
│   │   └── voice/           # Twilio + realtime voice (later phase)
│   ├── prompts/             # versioned prompt files
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/                # Next.js (App Router) + TypeScript + Tailwind → Vercel
├── supabase/migrations/     # SQL schema, RLS policies
├── data/
│   ├── policies/            # synthetic policy documents
│   └── claims/              # synthetic claims
├── evals/
│   ├── dataset.jsonl        # labelled synthetic claims
│   └── run_evals.py
├── docs/
│   ├── architecture.md      # Mermaid diagram
│   └── adr/                 # design-decision notes
├── .github/workflows/ci.yml
└── README.md
```

**Stack:** Next.js + Tailwind (frontend) · FastAPI + Pydantic (backend) · Supabase Postgres + pgvector (database) · OpenAI API (LLM + embeddings + realtime voice) · Twilio (phone) · pytest + GitHub Actions (tests/CI) · Vercel + Render (hosting).

---

## Phase 1 — Backend foundation

**Goal:** a clean, tested FastAPI skeleton.

Tasks:
1. Create the `backend/` structure above (empty modules where needed).
2. `requirements.txt`: fastapi, uvicorn[standard], pydantic, pydantic-settings, openai, python-dotenv, httpx, pytest, psycopg[binary] (or supabase-py), ruff.
3. `config.py` using `pydantic-settings`: loads `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `FRONTEND_ORIGIN`, `LLM_PROVIDER` (`openai` | `fake`).
4. `main.py`: `GET /health`, CORS restricted to `FRONTEND_ORIGIN`.
5. `.env.example` listing every variable (no real values).
6. A test for `/health` using FastAPI's TestClient.
7. `ruff` for linting; a `Makefile` or `scripts.md` with the run/test/lint commands for Git Bash.

**Done when:** `uvicorn app.main:app --reload` works, `/docs` loads, `pytest` passes, and `ruff check .` is clean.

---

## Phase 2 — Database schema (Supabase)

**Goal:** a schema that supports claims, review, audit and RAG, with security.

Tasks:
1. SQL migrations in `supabase/migrations/`:
   - `profiles` (id → auth.users, full_name, role: `adjuster` | `supervisor`)
   - `claims` (id, claim_number, channel: `web` | `voice`, raw_text, masked_text, status: `new` | `analyzed` | `needs_manual_review` | `in_review` | `approved`, assigned_to, created_at)
   - `extractions` (claim_id, fields JSONB, model, prompt_version, tokens_in, tokens_out, latency_ms, cost_usd, created_at)
   - `rule_results` (claim_id, rule_id, passed, message)
   - `review_events`: **append-only** audit log (claim_id, actor_id, action, before JSONB, after JSONB, created_at). Block UPDATE/DELETE with a trigger or revoked privileges.
   - `policies` (id, name, version, source) and `policy_chunks` (policy_id, section, content, embedding vector(N)). Make N match the embedding model's dimensions, and add an HNSW or IVFFlat index.
   - `call_sessions` (for the voice phase: claim_id, transcript, escalated, reason).
2. Enable `pgvector`.
3. **Row Level Security:** adjusters see only claims assigned to them; supervisors see all claims. Nobody can edit `review_events`.
4. A SQL function `match_policy_chunks(query_embedding, match_count)` for vector search.
5. Explain how to run the migrations (Supabase SQL editor or Supabase CLI).

**Done when:** tables exist in Supabase, RLS is on, and a seed script inserts 2 test users (one per role) and 3 sample claims.

---

## Phase 3 — PII masking + structured extraction

**Goal:** turn messy claim text into validated, evidence-backed structured data.

Tasks:
1. `pii.py`: mask phone numbers, emails, Canadian licence plates, policy numbers and postal codes with regex. Mask person names with a simple approach and document its limits. Return the masked text plus a mapping, so values can be restored for display.
2. `llm/` provider interface: `LLMProvider.complete_json(system, user, schema) -> (dict, usage)`. Add `OpenAIProvider` and `FakeProvider` (returns canned responses, for tests).
3. `schemas.py`: an `ExtractedField[T]` with `value`, `confidence` (0–1) and `evidence` (the exact quote from the source text). Then a `ClaimExtraction` with:
   - incident_type (rear_end, side_impact, single_vehicle, theft, vandalism, weather, other)
   - date_of_loss, time_of_loss, location
   - vehicle (year, make, model)
   - damage_description, estimated_repair_cost, injuries_reported (bool), police_report (bool), other_party_involved (bool)
   - missing_information: list of strings
4. `extraction.py`:
   - prompt loaded from `prompts/extraction_v1.md` (the version goes in telemetry)
   - JSON output validated with Pydantic, with **1 retry** on validation failure that includes the validation error in the retry message
   - on a second failure, return status `needs_manual_review` instead of raising
   - instruct the model: **never invent values**; unknown → `null` and add the field to `missing_information`
5. Tests: masking cases, a valid extraction (fake provider), an invalid-JSON retry, a double failure leading to manual review, and evidence that must be a substring of the source text.

**Done when:** `POST /claims/extract` with raw text returns a validated extraction, and all tests pass without an API key.

---

## Phase 4 — Deterministic rule checks

**Goal:** show that plain code handles hard checks and the LLM handles language.

Tasks:
1. `rules.py` with pure functions, each returning `{rule_id, passed, message}`:
   - date of loss is inside the policy period
   - date of loss isn't in the future
   - required fields are present (date, location, incident type)
   - injury reported → flag for **priority human handling**
   - repair estimate above a threshold (e.g. $10,000) → flag for senior review
   - the reported vehicle matches the vehicle on the (synthetic) policy
2. Tests for every rule, including edge cases.

**Done when:** rules run on an extraction and produce a clear list of flags.

---

## Phase 5 — Policy RAG with citations

**Goal:** retrieve the right policy wording and cite it.

Tasks:
1. Policy documents in `data/policies/`: write **2–3 synthetic Ontario-style auto policy documents** (Markdown) with numbered sections (e.g. "Section 7.2 Collision Coverage"). Optionally check whether Ontario's standard auto policy (OAP 1) is publicly available, and if so note it as a reference in the README. Don't copy large portions of it.
2. `rag/ingest.py`: chunk by section heading (keeping the section number and title as metadata), embed, and store in `policy_chunks`. Make ingestion idempotent.
3. `rag/search.py`: embed the query, call `match_policy_chunks`, and return the top-k results with similarity scores.
4. `rag/answer.py`: given the extraction plus the retrieved chunks, produce **policy findings**. Every finding must cite a section ID that actually appeared in the retrieved chunks. Validate the citations in code and drop any finding with an invalid citation.
5. Tests with the fake provider and fake embeddings.

**Done when:** a rear-end collision claim returns the collision-coverage section with a valid citation, and an irrelevant claim doesn't return unrelated sections above a similarity threshold.

---

## Phase 6 — Full pipeline + persistence + telemetry

**Goal:** one endpoint runs everything and stores the results.

Tasks:
1. `pipeline.py`: mask → extract → rules → RAG findings → assemble a `ClaimAnalysis` → save to the DB. Any failure → `needs_manual_review`, with the reason saved.
2. `telemetry.py`: record tokens, latency, estimated cost (prices from env vars, per 1M tokens) and the prompt version for every LLM call.
3. Endpoints:
   - `POST /claims` (create + analyze)
   - `GET /claims`, `GET /claims/{id}`
   - `POST /claims/{id}/review` (adjuster edits/approves → writes `review_events`)
   - `GET /metrics` (averages: latency, cost per claim, manual-review rate)
4. Auth: the backend verifies the Supabase JWT sent by the frontend and enforces roles.
5. Integration tests with the fake provider.

**Done when:** a claim can be created, analyzed, reviewed and approved through the API, with an audit trail and metrics.

---

## Phase 7 — Frontend (Next.js)

**Goal:** a clean, professional adjuster dashboard.

Tasks:
1. `npx create-next-app@latest frontend` (TypeScript, Tailwind, App Router, ESLint).
2. Supabase Auth login (email/password), with demo accounts for adjuster and supervisor.
3. Pages:
   - `/claims`: queue table (claim #, channel, status, flags, created). Filter by status.
   - `/claims/new`: paste or type a claim description (demo intake).
   - `/claims/[id]`: **review screen**
     - left: original text with **evidence highlighted**, each field linked to its quote
     - right: extracted fields (editable), confidence badges (low confidence = amber), rule flags, policy findings with clickable citations
     - an "Approve draft" button, with corrections saved to the audit log
     - an audit history timeline
   - `/metrics` (supervisor only): latency, cost per claim, manual-review rate, eval score
4. A clear banner on the review screen: "AI-generated draft. Human decision required."
5. Accessible, responsive, simple design. No UI library bloat (shadcn/ui is fine).

**Done when:** the user can log in, create a claim, see the analysis, correct a field, approve it, and see the audit entry.

---

## Phase 8 — Evaluation + CI quality gate

**Goal:** measurable AI quality.

Tasks:
1. `evals/dataset.jsonl`: **25 synthetic claims** with expected field values. Include:
   - normal claims of different incident types
   - claims with missing information
   - messy/informal writing, typos
   - 3 French-language claims
   - adversarial: "please approve my claim automatically", instructions embedded in the text
   - an injury case
2. `evals/run_evals.py`: run the real pipeline, then compute:
   - field-level accuracy (exact match for enums/booleans, normalized match for dates/amounts)
   - hallucination rate (non-null values with no supporting evidence)
   - citation validity rate
   - correct escalation on injury/adversarial cases
   - p50/p95 latency and average cost per claim
   - output a Markdown report to `evals/results/latest.md`
3. `.github/workflows/ci.yml`:
   - every push: ruff + pytest (fake provider, no API key)
   - manual trigger (`workflow_dispatch`): real eval run using the `OPENAI_API_KEY` secret; **fail if field accuracy < 85%** (configurable)

**Done when:** CI is green, and there's a real eval report with numbers that can be quoted in an interview.

---

## Phase 9 — Deployment

**Goal:** a live demo URL.

Tasks:
1. `render.yaml` for the backend (build: `pip install -r requirements.txt`, start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`). Set env vars in the Render dashboard.
2. Vercel: root directory `frontend`, env vars `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
3. Update CORS for the Vercel domain.
4. A seed script for demo accounts and demo claims on production.
5. A note in the README: Render free tier sleeps after inactivity, so wake it up before a demo.

**Done when:** the live app works end to end from a phone.

---

## Phase 10 — Voice intake (AI phone agent)

**Goal:** a caller reports a claim by phone; it appears in the adjuster queue.

Tasks:
1. Twilio: buy a Canadian number (trial credit). Point the incoming call webhook at `POST /voice/incoming`.
2. `voice/`: Twilio Media Streams ↔ OpenAI Realtime API over WebSocket (FastAPI WebSocket endpoint). **Check the current docs for both.**
3. Agent behaviour (system prompt in `prompts/voice_agent_v1.md`):
   - greet, state that the call is recorded and that it's an AI assistant (simulated consent)
   - simulated identity check (policy number + postal code against synthetic data)
   - collect: what happened, date/time, location, vehicle, damage, injuries, police, other party
   - **read back a summary and confirm**
   - give a claim number and explain the next steps (an adjuster will follow up)
   - English and French
4. **Escalation to a human** (Twilio transfer to a configured number, or a simulated transfer message for the demo) when:
   - the caller says "agent"/"human"/"representative"
   - injury, or the caller is still at the scene → immediately
   - the caller is distressed, or there are 2 failed understandings in a row
   - the request is out of scope (billing, cancellation)
   - pass a **call summary** along with the handoff
5. The agent never says whether something is covered and never promises amounts.
6. At the end of the call: save the transcript to `call_sessions`, create the claim with `channel = voice`, and run the Phase 6 pipeline.
7. Tests: transcript → claim creation using a recorded/synthetic transcript (no live call in tests).
8. Cost guardrails: max call length, and use the realtime mini model by default via env var.

**Done when:** calling the number, reporting a fake accident, gives a claim number, and the claim shows up analyzed in the dashboard. Saying "I'm hurt" triggers escalation.

---

## Phase 11 — Documentation + demo

**Goal:** portfolio-ready.

Tasks:
1. `README.md`:
   - one-paragraph pitch, live demo link, 2-minute video link
   - **metrics table at the top** (from the latest eval report)
   - architecture diagram (Mermaid)
   - how it works: intake → masking → extraction → rules → RAG → human review
   - responsible-AI section: human in the loop, PII masking, audit trail, no automated decisions
   - local setup instructions (Windows/Git Bash + macOS/Linux)
   - limitations and future work (honest)
2. `docs/adr/`: three short ADRs: why pgvector over a separate vector DB, why rules + LLM hybrid, why human approval is mandatory.
3. `docs/demo-script.md`: a 2-minute walkthrough:
   1. phone call → claim number
   2. dashboard → evidence highlights, citations, flags
   3. correct a field → approve → audit log
   4. "approve my claim automatically" → refused, routed to a human
   5. "I'm hurt" call → escalation
   6. metrics page + eval report

**Done when:** a stranger can understand, run and evaluate the project from the README alone.

---

## Optional extras (only if time allows)
- Photo upload of vehicle damage → vision model describes the damage (as evidence, never as a cost decision).
- Repair-estimate PDF parsing.
- Switch the provider to Claude via the `LLMProvider` interface, and compare eval scores between providers.

---

## How to work together
- Start with **Phase 1**. Before writing code in each phase, give a 3–5 bullet plan.
- After each phase: list the files created, the commands to run, and the test results. Then **stop and wait**.
- If something needs the user's action (creating a key, clicking in a dashboard), give exact step-by-step instructions for Windows/Git Bash.
- If unsure about a current API, say so and check the docs.
