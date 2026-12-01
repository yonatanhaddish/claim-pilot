# Architecture decision records

Short notes on the non-obvious design choices: the context, what was decided, what else was considered, and the trade-offs. New ones use [0000-template.md](0000-template.md).

| # | Decision | In one line |
|---|---|---|
| [0001](0001-human-approval-is-mandatory.md) | A human approves every claim | The AI drafts; only a person can approve, enforced in code |
| [0002](0002-rules-in-code-llm-for-language.md) | Rules in code, LLM for language | The LLM reads messy text; deterministic Python checks the facts |
| [0003](0003-pgvector-in-postgres.md) | pgvector in Postgres | Policy search lives in the same database, no separate vector DB |
| [0004](0004-regex-pii-masking.md) | Rule-based PII masking | Personal details are replaced before any text reaches an AI API |
| [0005](0005-roles-enforced-in-the-api.md) | Roles enforced in the API | All data goes through FastAPI; RLS is the second lock |
| [0006](0006-separate-supabase-test-project.md) | Separate test database | Real Postgres features tested in a second Supabase project, not Docker |
| [0007](0007-own-migration-runner.md) | Own migration runner | Plain SQL files applied by a small Python runner |
| [0008](0008-audit-log-reset-exception.md) | Append-only audit log | Locked by privileges and triggers; one demo-only reset |
| [0009](0009-voice-pii-exception.md) | Voice PII exception | The speech model hears callers; the transcript is masked before analysis |
| [0010](0010-caller-identity-by-text-code.md) | Caller identity by text code | Name + phone + province, then a one-time code via Twilio Verify |
