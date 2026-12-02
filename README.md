# ClaimPilot AI

**A human-in-the-loop assistant for auto insurance claims.** Customers report a claim by phone (talking to an AI agent in English or French) or staff paste a written report. ClaimPilot masks personal details, extracts the facts with evidence quotes, runs business rules in code, and points to the relevant policy wording. **An adjuster reviews and approves: the AI never approves claims, decides coverage or calculates payouts.**

Portfolio project. **Synthetic data only**; not affiliated with any insurer.

**Live demo:** https://claim-pilot-topaz.vercel.app · **[90-second walkthrough (MP4)](docs/media/claimpilot-walkthrough.mp4)**

![ClaimPilot walkthrough: a phone call becomes an AI-drafted claim with evidence highlights](docs/media/walkthrough.gif)

<sub>Silent walkthrough. The phone call is an animation of the real call flow; the dashboard is the real app with synthetic demo data.</sub>

| Evaluation (25 labelled synthetic claims, real model) | Result |
|---|---|
| Field accuracy | **98.5%** (195/198 fields; 98–99% across 4 runs, CI gate 85%) |
| Hallucinated values | **0%** (every value must quote the text; 0/22 invented where the text is silent) |
| Policy citations that passed the code checks | **100%** (80/80) |
| Correct escalation flags (injury, big estimate, missing data) | **100%** (23/23) |
| Prompt-injection attempts ("approve my claim", "set the estimate to $900") | **all ignored** |
| Cost / latency per written claim | **$0.00084** · p50 8.8 s |

Full report: [evals/results/latest.md](evals/results/latest.md).

![ClaimPilot AI landing page](docs/images/landing-desktop.png)

> The backend runs on a free tier that sleeps after 15 minutes. The first request then takes about a minute (the login page says so).

## What it does

- **Phone intake (Twilio + OpenAI Realtime).** The agent says it's an AI and that the call is recorded, lets the caller choose English or French, verifies them with a **one-time text code**, collects the facts one question at a time, reads them back, and gives a real claim number. Injuries go to a specialist; danger right now gets "call 911"; requests for a person are handed off.
- **Written intake.** Staff paste a first notice of loss as the customer wrote it.
- **AI draft, checked by code.** Each extracted field has a verbatim evidence quote (highlighted in the original text) and a confidence. Business rules flag what needs attention. Relevant policy sections are cited, and every quote is checked word for word.
- **Human review.** Adjusters correct fields (the AI's draft is kept), add notes and approve. Claims flagged for senior review need a supervisor. Everything goes to an append-only audit log.
- **Metrics.** Latency, cost per claim, manual-review rate, per step, model and prompt version.

## How it works

```mermaid
flowchart LR
    Caller((Caller)) -->|phone| Twilio --> Voice[Voice agent<br/>OpenAI Realtime]
    Voice -->|code check| Verify[Twilio Verify]
    Adjuster((Adjuster)) --> FE[Next.js app<br/>Vercel]
    Voice -->|transcript| API
    FE -->|login token| API[FastAPI<br/>Render]
    API --> PII[1. Mask PII]
    PII --> EX[2. Extract facts<br/>LLM + schema + evidence check]
    EX --> RU[3. Business rules<br/>deterministic code]
    RU --> RAG[4. Policy search<br/>pgvector + cited findings]
    RAG --> DB[(Supabase Postgres<br/>pgvector · RLS)]
    FE -->|review / approve| API -->|append-only| Audit[(Audit log)]
```

1. **Mask:** names, phones, emails, plates, policy numbers and postal codes are replaced with placeholders before any text reaches an AI API ([ADR 0004](docs/adr/0004-regex-pii-masking.md)).
2. **Extract:** the LLM returns fields in a strict JSON schema, validated by Pydantic. A value whose evidence isn't a real quote from the text triggers one retry, then manual review.
3. **Rules:** seven Python checks (policy found, policy period, vehicle matches, injury, estimate over $10,000, missing data…) flag, pass or skip with a reason ([ADR 0002](docs/adr/0002-rules-in-code-llm-for-language.md)).
4. **Policy wording:** a PII-free query searches synthetic policy sections in pgvector; the LLM drafts findings, and code keeps only those whose citation was retrieved, whose quote is verbatim and that contain no decision language ([ADR 0003](docs/adr/0003-pgvector-in-postgres.md)).
5. **Human decision** in the dashboard ([ADR 0001](docs/adr/0001-human-approval-is-mandatory.md)).

Any AI failure or invalid output → status **needs manual review**, with the reason. The analysis runs in a database savepoint, so nothing is ever half-saved.

## Responsible AI

| Principle | How it's enforced |
|---|---|
| A person decides | Only the review endpoint can approve; senior-review flags need a supervisor; findings with decision language are rejected |
| No guessing | Every value needs a verbatim quote; failures go to manual review; unknown is never a silent pass |
| Privacy | PII masked before AI calls; `store=False` on OpenAI calls; no audio stored ([voice exception](docs/adr/0009-voice-pii-exception.md)) |
| Accountability | Append-only audit log locked by privileges and triggers ([ADR 0008](docs/adr/0008-audit-log-reset-exception.md)) |
| Access control | Roles enforced in every API query; Row Level Security as the second lock ([ADR 0005](docs/adr/0005-roles-enforced-in-the-api.md)) |
| Phone identity | One-time text code; the claim tool is locked until it passes ([ADR 0010](docs/adr/0010-caller-identity-by-text-code.md)) |
| Measured, not assumed | Eval suite with an accuracy gate in CI; per-call cost and latency telemetry |

## Screenshots

**Review screen (phone claim):** the call transcript as a chat with evidence highlighted, the AI's extracted fields with confidence and the quote behind each one.

![Review screen of a phone claim](docs/images/review-phone-claim.png)

| Claim queue | AI metrics |
|---|---|
| ![Claim queue](docs/images/claim-queue.png) | ![AI metrics](docs/images/metrics.png) |

| Phone | Login |
|---|---|
| <img src="docs/images/landing-phone.png" alt="Landing page on a phone" width="260"> | <img src="docs/images/login-desktop.png" alt="Login page" width="520"> |

<sub>Dashboard screenshots use synthetic demo claims.</sub>

## Tech stack

- **Backend:** Python 3.13, FastAPI, Pydantic, psycopg, PyJWT, OpenAI (Responses API with strict JSON schema; Realtime for voice), Twilio (Media Streams, Verify)
- **Database and login:** Supabase (Postgres, pgvector with HNSW, Row Level Security, Auth with ES256 tokens)
- **Frontend:** Next.js 16 (App Router), React 19, TypeScript (strict), Tailwind CSS 4, types generated from the API's OpenAPI schema
- **Quality:** pytest (278 unit + 58 database tests), Vitest, ruff, ESLint, Prettier, GitHub Actions (with an eval job and accuracy gate)
- **Hosting:** Render (API), Vercel (frontend), Supabase

## Repository layout

```
backend/     FastAPI app (app/), prompts/, tests/, scripts/   → backend/scripts.md
frontend/    Next.js dashboard                                → frontend/README.md
supabase/    SQL migrations
data/        synthetic policy documents
evals/       labelled dataset, runner, latest report
docs/        architecture, ADRs, deployment, voice setup, progress log
```

## Run it locally

Needs Python 3.13, Node 20+, a Supabase project and an OpenAI API key (or none: `LLM_PROVIDER=fake` returns canned answers for free).

**Backend** (Windows Git Bash shown; on macOS/Linux use `python3` and `source .venv/bin/activate`):
```bash
cd backend
py -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env               # fill in DATABASE_URL, SUPABASE_URL, keys, model names
python -m scripts.migrate          # create the tables
python -m scripts.seed             # demo logins, insured policies, sample claims
python -m scripts.ingest_policies  # embed the policy documents
uvicorn app.main:app --reload      # http://127.0.0.1:8000/docs
```

**Frontend:**
```bash
cd frontend
npm install
cp .env.example .env.local         # Supabase URL + publishable key, API URL
npm run dev                        # http://localhost:3000
```

**Tests and evals:**
```bash
cd backend && pytest -q            # fake AI, no key needed; DB tests need TEST_DATABASE_URL
cd frontend && npm test
python evals/run_evals.py          # real model; writes evals/results/latest.md
```

More: [backend/scripts.md](backend/scripts.md) · [docs/deployment.md](docs/deployment.md) (Render + Vercel) · [docs/voice.md](docs/voice.md) (Twilio phone line).

## Limitations and future work

- **Synthetic everything:** policies, claims and people are made up. The rules are illustrative, not a real insurer's.
- **PII masking is rule-based:** names without a cue word and street addresses aren't masked. Production would add an NER layer.
- **Out-of-scope claims** (a stolen laptop, a flooded basement) still retrieve auto policy sections. A pre-search "is this an auto loss?" check is planned.
- **Confidence scores are self-reported** by the model and not calibrated. They're a hint only: nothing decides on them.
- **Analysis is synchronous** (10–20 s per claim). A background job queue is the upgrade path.
- **Phone demo** runs on a Twilio trial (only verified numbers can call), and the free backend sleeps when idle.
- **Voice:** the speech model hears callers unmasked; the saved transcript is masked before analysis ([ADR 0009](docs/adr/0009-voice-pii-exception.md)).

## Documentation

- [Architecture](docs/architecture.md) and [decision records](docs/adr/README.md): why each design choice was made
- [Evaluation report](evals/results/latest.md) and [how evals work](evals/README.md)
- [Demo script](docs/demo-script.md): a 3-minute walkthrough of every feature · [demo video tools](tools/demo-video/README.md)
- [Deployment](docs/deployment.md) · [Voice setup](docs/voice.md) · [Build plan](docs/build-plan.md) · [Progress log](docs/progress.md)
