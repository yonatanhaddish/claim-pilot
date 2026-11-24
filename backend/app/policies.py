"""Find the insured policy a claim refers to.

The policy number comes from the PII masking map, not from the LLM: the model
only ever sees "[POLICY_1]", and code looks up the real number. The AI can't
choose (or invent) which policy a claim is checked against.
"""

from uuid import UUID

import psycopg

from app.pii import MaskResult
from app.rules import InsuredPolicy

_COLUMNS = (
    "policy_number",
    "effective_from",
    "effective_to",
    "vehicle_year",
    "vehicle_make",
    "vehicle_model",
)
_SELECT = f"select id, {', '.join(_COLUMNS)} from public.insured_policies"


def policy_numbers(masked: MaskResult) -> list[str]:
    """Policy numbers found in the claim text, in order of first appearance."""
    return [value for ph, value in masked.mapping.items() if ph.startswith("[POLICY_")]


def _to_policy(row: tuple) -> tuple[UUID, InsuredPolicy]:
    return row[0], InsuredPolicy(**dict(zip(_COLUMNS, row[1:], strict=True)))


def find_insured_policy_with_id(
    conn: psycopg.Connection, numbers: list[str]
) -> tuple[UUID, InsuredPolicy] | None:
    """The first policy number that exists in insured_policies (case-insensitive)."""
    for number in numbers:
        row = conn.execute(
            f"{_SELECT} where upper(policy_number) = upper(%s)", (number.strip(),)
        ).fetchone()
        if row:
            return _to_policy(row)
    return None


def find_insured_policy(conn: psycopg.Connection, numbers: list[str]) -> InsuredPolicy | None:
    found = find_insured_policy_with_id(conn, numbers)
    return found[1] if found else None


def get_insured_policy(conn: psycopg.Connection, policy_id: UUID) -> InsuredPolicy | None:
    row = conn.execute(f"{_SELECT} where id = %s", (policy_id,)).fetchone()
    return _to_policy(row)[1] if row else None
