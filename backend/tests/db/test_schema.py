"""Schema, RLS and audit-log guarantees, checked against a real Supabase test DB."""

import psycopg
import pytest
from psycopg import errors

from app.migrations import applied_versions, discover
from app.seed import DEMO_CLAIMS, DEMO_USERS, seed_database
from tests.db.conftest import as_user, make_claim, make_supervisor, make_user


def visible_claim_ids(conn: psycopg.Connection) -> set:
    return {r[0] for r in conn.execute("select id from public.claims").fetchall()}


# --- migrations -------------------------------------------------------------


def test_all_migrations_applied(db: psycopg.Connection) -> None:
    assert {m.version for m in discover()} <= applied_versions(db)


def test_rls_enabled_on_every_public_table(db: psycopg.Connection) -> None:
    rows = db.execute(
        "select relname from pg_class c join pg_namespace n on n.oid = c.relnamespace"
        " where n.nspname = 'public' and c.relkind = 'r' and not c.relrowsecurity"
    ).fetchall()
    assert rows == [], f"tables without RLS: {rows}"


# --- profiles ---------------------------------------------------------------


def test_new_user_gets_adjuster_profile_even_if_metadata_says_supervisor(
    db: psycopg.Connection,
) -> None:
    user = make_user(db, {"full_name": "Eve", "role": "supervisor"})
    row = db.execute("select full_name, role from public.profiles where id = %s", (user,))
    assert row.fetchone() == ("Eve", "adjuster")


# --- claims -----------------------------------------------------------------


def test_claim_number_is_generated(db: psycopg.Connection) -> None:
    claim = make_claim(db, None)
    number = db.execute("select claim_number from public.claims where id = %s", (claim,))
    assert number.fetchone()[0].startswith("CP-")


def test_adjuster_sees_only_assigned_claims(db: psycopg.Connection) -> None:
    alice, bob = make_user(db), make_user(db)
    alice_claim, bob_claim, unassigned = (
        make_claim(db, alice),
        make_claim(db, bob),
        make_claim(db, None),
    )

    with as_user(db, alice):
        seen = visible_claim_ids(db)
    assert alice_claim in seen
    assert bob_claim not in seen
    assert unassigned not in seen


def test_supervisor_sees_all_claims(db: psycopg.Connection) -> None:
    boss, alice = make_supervisor(db), make_user(db)
    claims = {make_claim(db, alice), make_claim(db, None)}
    with as_user(db, boss):
        assert claims <= visible_claim_ids(db)


def test_anonymous_sees_nothing(db: psycopg.Connection) -> None:
    make_claim(db, None)
    with as_user(db, None), pytest.raises(errors.InsufficientPrivilege), db.transaction():
        db.execute("select id from public.claims")


def test_child_rows_follow_claim_visibility(db: psycopg.Connection) -> None:
    alice, bob = make_user(db), make_user(db)
    bob_claim = make_claim(db, bob)
    db.execute(
        "insert into public.extractions (claim_id, fields, model, prompt_version)"
        " values (%s, '{}', 'fake', 'v1')",
        (bob_claim,),
    )
    with as_user(db, alice):
        assert (
            db.execute(
                "select count(*) from public.extractions where claim_id = %s", (bob_claim,)
            ).fetchone()[0]
            == 0
        )
    with as_user(db, bob):
        assert (
            db.execute(
                "select count(*) from public.extractions where claim_id = %s", (bob_claim,)
            ).fetchone()[0]
            == 1
        )


@pytest.mark.parametrize(
    "statement",
    [
        "insert into public.claims (channel, raw_text) values ('web', 'x')",
        "update public.claims set status = 'approved'",
        "delete from public.claims",
        "update public.profiles set role = 'supervisor'",
    ],
)
def test_logged_in_users_cannot_write_directly(db: psycopg.Connection, statement: str) -> None:
    alice = make_user(db)
    make_claim(db, alice)
    with as_user(db, alice), pytest.raises(errors.InsufficientPrivilege), db.transaction():
        db.execute(statement)


# --- audit log --------------------------------------------------------------


def _audit_event(db: psycopg.Connection) -> tuple:
    claim = make_claim(db, None)
    event = db.execute(
        "insert into public.review_events (claim_id, action) values (%s, 'created') returning id",
        (claim,),
    ).fetchone()[0]
    return claim, event


@pytest.mark.parametrize(
    "statement",
    [
        "update public.review_events set action = 'tampered' where id = %s",
        "delete from public.review_events where id = %s",
    ],
)
def test_audit_log_cannot_be_changed_even_by_backend(
    db: psycopg.Connection, statement: str
) -> None:
    _, event = _audit_event(db)
    # Runs as the privileged connection, not an API user: the trigger still blocks it.
    with pytest.raises(errors.InsufficientPrivilege, match="append-only"), db.transaction():
        db.execute(statement, (event,))


def test_claim_with_audit_history_cannot_be_deleted(db: psycopg.Connection) -> None:
    claim, _ = _audit_event(db)
    with pytest.raises(errors.ForeignKeyViolation), db.transaction():
        db.execute("delete from public.claims where id = %s", (claim,))


# --- vector search ----------------------------------------------------------


def _vec(*leading: float) -> str:
    values = list(leading) + [0.0] * (1536 - len(leading))
    return "[" + ",".join(str(v) for v in values) + "]"


def test_match_policy_chunks_orders_by_similarity_and_applies_threshold(
    db: psycopg.Connection,
) -> None:
    policy = db.execute(
        "insert into public.policies (name, version, source)"
        " values ('Test Policy', 'pytest', 'tests') returning id"
    ).fetchone()[0]
    for section, vec in [("7.2", _vec(1, 0)), ("9.1", _vec(0.7, 0.7)), ("12.3", _vec(0, 1))]:
        db.execute(
            "insert into public.policy_chunks"
            " (policy_id, section, title, content, content_hash, embedding)"
            " values (%s, %s, 't', 'c', 'h', %s::extensions.vector)",
            (policy, section, vec),
        )
    user = make_user(db)
    with as_user(db, user):  # logged-in staff can call it
        rows = db.execute(
            "select section, similarity"
            " from public.match_policy_chunks(%s::extensions.vector, 5, 0.5)"
            " where policy_id = %s",
            (_vec(1, 0), policy),
        ).fetchall()
    assert [r[0] for r in rows] == ["7.2", "9.1"]  # 12.3 (similarity 0) is below threshold
    assert rows[0][1] == pytest.approx(1.0)


# --- seed -------------------------------------------------------------------


def test_seed_is_idempotent_and_sets_roles(db: psycopg.Connection) -> None:
    emails = {}
    for user in DEMO_USERS:
        uid = make_user(db)
        emails[user.key] = db.execute(
            "select email from auth.users where id = %s", (uid,)
        ).fetchone()[0]
    # Seed claim numbers may already exist in the test project; start clean in this txn.
    numbers = [c["claim_number"] for c in DEMO_CLAIMS]
    if db.execute(
        "select count(*) from public.claims where claim_number = any(%s)", (numbers,)
    ).fetchone()[0]:
        pytest.skip("demo claims already seeded in the test project")

    first = seed_database(db, emails)
    second = seed_database(db, emails)
    assert first == {"users": 2, "policies": 3, "claims_inserted": 3}
    assert second == {"users": 2, "policies": 3, "claims_inserted": 0}

    roles = dict(
        db.execute(
            "select u.email, p.role from public.profiles p join auth.users u on u.id = p.id"
            " where u.email = any(%s)",
            (list(emails.values()),),
        ).fetchall()
    )
    assert roles[emails["supervisor"]] == "supervisor"
    assert roles[emails["adjuster"]] == "adjuster"


# --- insured policies (0600) --------------------------------------------------


def _insured_policy(db: psycopg.Connection, number: str) -> object:
    return db.execute(
        "insert into public.insured_policies (policy_number, holder_name, postal_code,"
        " effective_from, effective_to) values (%s, 'Test Holder', 'M5V 2T6',"
        " '2026-01-01', '2026-12-31') returning id",
        (number,),
    ).fetchone()[0]


def test_adjuster_sees_only_policies_on_their_claims(db: psycopg.Connection) -> None:
    alice, bob, boss = make_user(db), make_user(db), make_supervisor(db)
    mine, theirs = _insured_policy(db, "TST-0001-0001"), _insured_policy(db, "TST-0002-0002")
    db.execute(
        "insert into public.claims (channel, raw_text, assigned_to, insured_policy_id)"
        " values ('web', 'x', %s, %s), ('web', 'y', %s, %s)",
        (alice, mine, bob, theirs),
    )
    query = "select id from public.insured_policies where id = any(%s)"
    with as_user(db, alice):
        assert {r[0] for r in db.execute(query, ([mine, theirs],)).fetchall()} == {mine}
    with as_user(db, boss):
        assert {r[0] for r in db.execute(query, ([mine, theirs],)).fetchall()} == {mine, theirs}


def test_policy_period_must_be_ordered(db: psycopg.Connection) -> None:
    with pytest.raises(errors.CheckViolation), db.transaction():
        db.execute(
            "insert into public.insured_policies (policy_number, holder_name, postal_code,"
            " effective_from, effective_to) values ('BAD-1', 'x', 'x', '2026-12-31', '2026-01-01')"
        )


def test_rule_results_outcome_and_action_are_constrained(db: psycopg.Connection) -> None:
    claim = make_claim(db, None)
    db.execute(
        "insert into public.rule_results (claim_id, rule_id, passed, message, outcome, action)"
        " values (%s, 'injury_priority', false, 'hurt', 'flag', 'priority_handling')",
        (claim,),
    )
    with pytest.raises(errors.CheckViolation), db.transaction():
        db.execute(
            "insert into public.rule_results (claim_id, rule_id, passed, message, outcome)"
            " values (%s, 'x', true, 'x', 'maybe')",
            (claim,),
        )


def test_find_insured_policy_case_insensitive_and_first_match(db: psycopg.Connection) -> None:
    from app.policies import find_insured_policy

    _insured_policy(db, "TST-0003-0003")
    found = find_insured_policy(db, ["NOPE-0000-0000", "tst-0003-0003"])
    assert found is not None
    assert found.policy_number == "TST-0003-0003"
    assert find_insured_policy(db, ["NOPE-0000-0000"]) is None
