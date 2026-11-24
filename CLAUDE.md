# ClaimPilot AI — instructions for AI coding assistants

Read this first, then the docs below, **before** writing any code.

## Required reading, in order
1. [docs/progress.md](docs/progress.md): **current phase, what's done, what's next.** Always check this first.
2. [docs/build-plan.md](docs/build-plan.md): the full phase-by-phase spec (source of truth for scope).
3. [docs/workflow.md](docs/workflow.md): how each phase is run, the commit rules, and **how to update the docs**.
4. [docs/architecture.md](docs/architecture.md) and [docs/adr/](docs/adr/): design and decisions so far.
5. [backend/scripts.md](backend/scripts.md): run/test/lint commands.

## Non-negotiable product rules
- The AI **never** approves claims, denies coverage or calculates payouts. It drafts; a human decides.
- AI failure or invalid output → status `needs_manual_review`. Never crash, never guess.
- **Synthetic data only.** Never claim to implement a real insurer's policies.
- Mask PII (names, phones, emails, licence plates, policy numbers, postal codes) **before** any LLM call.

## Engineering rules
- Never commit secrets. Real values go in `backend/.env` (git-ignored); keep `backend/.env.example` updated with every variable name.
- Never hardcode model names: read `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `OPENAI_REALTIME_MODEL` from settings.
- APIs change: check current official docs or SDK versions (OpenAI, Twilio, Supabase, Render) before coding against them.
- Every backend module gets tests. LLM calls go through the `LLMProvider` interface; tests use `FakeProvider` (no API key, no cost).
- Simple and readable over clever. Type hints in Python; strict TypeScript.
- The user is newer to Python and AI engineering, so briefly explain what each file does and why.

## Environment
- Windows + **Git Bash**. Python is `py`; venv is `py -m venv .venv` then `source .venv/Scripts/activate`.
- Python 3.13, Node 20+.

## Working loop (summary; details in docs/workflow.md)
One phase at a time → give a 3–5 bullet plan → build → test → update `docs/progress.md` → commit → **stop and wait for "next phase".**
