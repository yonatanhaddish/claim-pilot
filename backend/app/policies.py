"""Find the insured policy a claim refers to.

The policy number comes from the PII masking map, not from the LLM: the model
only ever sees "[POLICY_1]", and code looks up the real number. The AI can't
choose (or invent) which policy a claim is checked against.
"""

import psycopg

from app.pii import MaskResult
from app.rules import InsuredPolicy


def policy_numbers(masked: MaskResult) -> list[str]:
    """Policy numbers found in the claim text, in order of first appearance."""
    return [value for ph, value in masked.mapping.items() if ph.startswith("[POLICY_")]


def find_insured_policy(conn: psycopg.Connection, numbers: list[str]) -> InsuredPolicy | None:
    """The first policy number that exists in insured_policies (case-insensitive)."""
    for number in numbers:
        row = conn.execute(
            """
            select policy_number, effective_from, effective_to,
                   vehicle_year, vehicle_make, vehicle_model
            from public.insured_policies
            where upper(policy_number) = upper(%s)
            """,
            (number.strip(),),
        ).fetchone()
        if row:
            keys = (
                "policy_number",
                "effective_from",
                "effective_to",
                "vehicle_year",
                "vehicle_make",
                "vehicle_model",
            )
            return InsuredPolicy(**dict(zip(keys, row, strict=True)))
    return None
