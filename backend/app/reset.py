"""Wipe all claim data (a deliberate, one-off reset of a demo database).

Deletes every claim and everything derived from it: extractions, rule
results, policy findings, AI call telemetry and the audit log. Keeps staff
logins/profiles, the insured policies and the policy documents (RAG chunks).

The audit log (review_events) is append-only: a trigger rejects DELETE for
every role. This is the ONE place that switches that trigger off, inside the
caller's transaction, and switches it back on before returning. If anything
fails, the whole transaction rolls back, trigger state included, because
Postgres DDL is transactional.

Never call this from the API. It's for scripts/reset_data.py only.
"""

import psycopg

TABLES = ["policy_findings", "rule_results", "extractions", "llm_calls", "review_events", "claims"]


def count_claim_data(conn: psycopg.Connection) -> dict[str, int]:
    counts = {}
    for table in TABLES:
        row = conn.execute(f"select count(*) from public.{table}").fetchone()
        counts[table] = row[0] if row else 0
    return counts


def reset_claim_data(conn: psycopg.Connection) -> dict[str, int]:
    """Delete all claim data; returns how many rows each table had. The caller commits."""
    before = count_claim_data(conn)
    conn.execute("alter table public.review_events disable trigger review_events_no_update_delete")
    conn.execute("delete from public.review_events")
    conn.execute("alter table public.review_events enable trigger review_events_no_update_delete")
    conn.execute("delete from public.llm_calls")  # includes calls not tied to a claim
    conn.execute("delete from public.claims")  # cascades to extractions, rules, findings
    conn.execute("alter sequence public.claim_number_seq restart with 10001")
    return before
