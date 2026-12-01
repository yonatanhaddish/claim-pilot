# ADR 0008: The audit log is append-only, with one demo-only reset

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 2; reset added after Phase 8)

## Context
Every review action (edit, note, approval, escalation) must be traceable: who did what, when, and what changed. An audit log that can be edited or deleted isn't an audit log. At the same time, this is a demo: test claims pile up, and the owner sometimes needs to start over with clean data.

## Decision
`review_events` has two independent locks:
1. **Privileges:** browser roles can only `SELECT`.
2. **Triggers** that block `UPDATE`, `DELETE` and `TRUNCATE` for everyone, including the backend's powerful database user. Claims with audit history can't be deleted (`on delete restrict`).

**One exception, for demo data only:** `app/reset.py` (run with `python -m scripts.reset_data --yes`; a dry run by default) disables the trigger, deletes all claims and their history, and re-enables the trigger **in the same transaction**. It isn't reachable from the API. A DB test checks the log is append-only again afterwards. Logins, insured policies and policy documents are kept.

## Alternatives considered
- **No reset:** the cleanest audit story, but the demo would fill with test noise and couldn't be shown fresh.
- **Recreate the database to reset:** also wipes logins and policy embeddings, and is error-prone.
- **Soft delete (hide old claims):** keeps the audit trail, but the queue and metrics would still count them.

## Consequences
- In a real system this exception would be **forbidden**: retention rules would decide when audit records may be purged, and through a controlled, logged process.
- Easier: the demo can be reset in one command; the append-only guarantee holds for everything the app itself does.
- Watch: the reset script is a command-line tool only, and its confirmation flag (`--yes`) must stay.
