"""Database connection per request (FastAPI dependency).

Each request gets its own connection and transaction. If the endpoint raises,
the `with` block rolls back; endpoints that write call conn.commit() explicitly
before returning, so the client never sees "success" for an uncommitted change.

One connection per request is simple and fine at demo scale. A pool
(psycopg_pool) is the upgrade path if request volume grows.
"""

from collections.abc import Iterator

import psycopg
from fastapi import HTTPException, Request


def get_db(request: Request) -> Iterator[psycopg.Connection]:
    settings = request.app.state.settings
    if not settings.database_url:
        raise HTTPException(503, "Database is not configured (DATABASE_URL)")
    with psycopg.connect(settings.database_url.get_secret_value(), connect_timeout=10) as conn:
        yield conn
