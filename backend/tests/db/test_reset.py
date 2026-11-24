"""The data reset, on the test project (rolled back afterwards like every DB test)."""

import psycopg
import pytest

from app.reset import count_claim_data, reset_claim_data
from tests.db.conftest import make_claim, make_user


def test_reset_deletes_claims_and_history_but_keeps_staff(db: psycopg.Connection) -> None:
    user = make_user(db)
    claim = make_claim(db, assigned_to=user)
    db.execute(
        "insert into public.review_events (claim_id, actor_id, action) values (%s, %s, 'created')",
        (claim, user),
    )
    before = reset_claim_data(db)
    assert before["claims"] >= 1 and before["review_events"] >= 1
    assert all(n == 0 for n in count_claim_data(db).values())
    assert db.execute("select count(*) from public.profiles where id = %s", (user,)).fetchone() == (
        1,
    )
    number = db.execute(
        "insert into public.claims (channel, raw_text) values ('web', 'x') returning claim_number"
    ).fetchone()
    assert number == ("CP-10001",)


def test_audit_log_is_append_only_again_after_reset(db: psycopg.Connection) -> None:
    reset_claim_data(db)
    claim = make_claim(db, assigned_to=None)
    db.execute(
        "insert into public.review_events (claim_id, action) values (%s, 'created')", (claim,)
    )
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
        db.execute("delete from public.review_events")
