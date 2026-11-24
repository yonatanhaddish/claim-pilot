# Workflow

How work is done on this repo, for both the human and AI assistants.

## Phase loop
1. **Orient.** Read `docs/progress.md` to find the current phase and any open notes or blockers.
2. **Plan.** Post a 3–5 bullet plan for the phase before writing code. Flag any step that needs the user (creating keys, dashboard clicks) with exact Windows/Git Bash steps.
3. **Check APIs.** For anything touching OpenAI, Twilio, Supabase or Render, check the current docs or SDK version first, and record what was checked in the progress log.
4. **Build in small steps.** Write tests alongside each module.
5. **Verify.** From `backend/`, run `ruff check . && ruff format --check . && pytest -q` (plus frontend lint/build once it exists). Run the app if the phase has a runnable surface.
6. **Update the docs** (see below).
7. **Commit.** Use small, descriptive commits (see the conventions below).
8. **Report and stop.** List the files created, the commands to run and the test results, then wait for "next phase".

## Keeping docs current (required each phase)
| File | Update when |
|---|---|
| `docs/progress.md` | Every phase: tick tasks, set status, add a log entry (date, what was built, test results, deviations from the plan, follow-ups). |
| `docs/build-plan.md` | Only if the user agrees to change scope. Note the change in the progress log. |
| `docs/architecture.md` | When a component or data flow is added or changed. |
| `docs/adr/NNNN-title.md` | When a non-obvious design choice is made (use `docs/adr/0000-template.md`). |
| `backend/.env.example` | Whenever a new env var is introduced. |
| `backend/scripts.md` | Whenever a new command is needed to run, test or seed. |
| `CLAUDE.md` | Only when the rules or the required-reading list change. |

## Commit conventions
- Format: `<type>(<scope>): <summary>`. Types: `feat`, `fix`, `test`, `docs`, `chore`, `ci`, `refactor`.
  Example: `feat(backend): FastAPI skeleton with /health and settings`.
- One logical change per commit. Never commit `.env`, `.env.local` or keys. Run `git status` before committing.

## Status values used in progress.md
`not started` · `in progress` · `blocked (reason)` · `done`
