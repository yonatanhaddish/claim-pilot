"""Fixtures for tests that run against a real Supabase *test* project.

Set TEST_DATABASE_URL in backend/.env (or the environment) to the connection
string of a separate Supabase project used only for tests. If it's unset, every
test in tests/db/ is skipped, so CI and fresh clones still pass.

Safety:
- Refuses to run if TEST_DATABASE_URL equals DATABASE_URL (your real project).
- Each test runs inside a transaction that is ROLLED BACK afterwards, so tests
  leave no rows behind. Only the migrations themselves are applied for real.
"""

import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from dotenv import dotenv_values

from app.migrations import apply_pending

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _env(name: str) -> str | None:
    return os.environ.get(name) or dotenv_values(_ENV_FILE).get(name) or None


@pytest.fixture(scope="session")
def test_database_url() -> str:
    url = _env("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set: skipping database tests")
    if url == _env("DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL equals DATABASE_URL: refusing to test on the real DB")
    return url


@pytest.fixture(scope="session")
def migrated(test_database_url: str) -> str:
    """Apply pending migrations once per test run (idempotent)."""
    with psycopg.connect(test_database_url, autocommit=True) as conn:
        apply_pending(conn)
    return test_database_url


@pytest.fixture(scope="session")
def policies_ingested(migrated: str) -> str:
    """Policy documents with FakeEmbedder vectors, COMMITTED once (the test project
    exists only for tests). Re-runs skip unchanged sections, so this is cheap."""
    from app.llm import FakeEmbedder
    from app.rag.ingest import ingest_documents, load_documents

    with psycopg.connect(migrated) as conn:
        ingest_documents(conn, load_documents(), FakeEmbedder())
    return migrated


@pytest.fixture
def db(migrated: str) -> Iterator[psycopg.Connection]:
    """A connection whose work is rolled back after each test."""
    conn = psycopg.connect(migrated)  # autocommit off → everything is one transaction
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


def make_user(conn: psycopg.Connection, metadata: dict | None = None) -> uuid.UUID:
    """Insert an auth user directly (rolled back with the test).

    The profile row is created by our on_auth_user_created trigger.
    """
    user_id = uuid.uuid4()
    conn.execute(
        "insert into auth.users (id, email, raw_user_meta_data, aud, role)"
        " values (%s, %s, %s, 'authenticated', 'authenticated')",
        (user_id, f"test-{user_id}@example.com", json.dumps(metadata or {})),
    )
    return user_id


def make_supervisor(conn: psycopg.Connection) -> uuid.UUID:
    user_id = make_user(conn)
    conn.execute("update public.profiles set role = 'supervisor' where id = %s", (user_id,))
    return user_id


def make_claim(conn: psycopg.Connection, assigned_to: uuid.UUID | None) -> uuid.UUID:
    row = conn.execute(
        "insert into public.claims (channel, raw_text, assigned_to)"
        " values ('web', 'synthetic claim text', %s) returning id",
        (assigned_to,),
    ).fetchone()
    assert row is not None
    return row[0]


@contextmanager
def as_user(conn: psycopg.Connection, user_id: uuid.UUID | None) -> Iterator[None]:
    """Run queries the way PostgREST does for a logged-in user (or anon if None).

    Supabase's auth.uid() reads the `sub` claim from request.jwt.claims.
    """
    role = "authenticated" if user_id else "anon"
    claims = json.dumps({"sub": str(user_id), "role": role}) if user_id else ""
    conn.execute(f"set local role {role}")
    conn.execute("select set_config('request.jwt.claims', %s, true)", (claims,))
    try:
        yield
    finally:
        conn.execute("reset role")
        conn.execute("select set_config('request.jwt.claims', '', true)")
