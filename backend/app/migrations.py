"""Apply the SQL files in supabase/migrations/ to a Postgres database.

Why our own tiny runner instead of the Supabase CLI: it needs only Python and
DATABASE_URL (no Docker, no global CLI install), which keeps setup simple on
Windows. Each file runs in its own transaction, so a failing migration leaves
the database exactly as it was before that file.

Applied versions are recorded in `supabase_migrations.schema_migrations`, the
same table the Supabase CLI uses, so switching to the CLI later won't try to
re-run these files.
"""

from dataclasses import dataclass
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"

_TRACKING_DDL = """
create schema if not exists supabase_migrations;
create table if not exists supabase_migrations.schema_migrations (
    version    text primary key,
    statements text[],
    name       text
);
"""


@dataclass(frozen=True)
class Migration:
    version: str  # timestamp prefix, e.g. "20261124000100"
    name: str  # rest of the filename, e.g. "extensions_and_types"
    path: Path

    @property
    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Return migrations sorted by version. Filenames: <version>_<name>.sql."""
    migrations = []
    for path in sorted(directory.glob("*.sql")):
        version, sep, name = path.stem.partition("_")
        if not (sep and version.isdigit()):
            raise ValueError(f"Bad migration filename (want <digits>_<name>.sql): {path.name}")
        migrations.append(Migration(version=version, name=name, path=path))

    versions = [m.version for m in migrations]
    if len(versions) != len(set(versions)):
        raise ValueError("Two migration files share the same version prefix")
    return migrations


def applied_versions(conn: psycopg.Connection) -> set[str]:
    with conn.transaction():
        conn.execute(_TRACKING_DDL)
    rows = conn.execute("select version from supabase_migrations.schema_migrations").fetchall()
    return {row[0] for row in rows}


def apply_pending(conn: psycopg.Connection, directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Apply every migration not yet recorded. Returns the ones applied now."""
    done = applied_versions(conn)
    applied_now = []
    for migration in discover(directory):
        if migration.version in done:
            continue
        with conn.transaction():  # all-or-nothing per file
            # No query parameters → psycopg sends the whole file as one
            # multi-statement script.
            conn.execute(migration.sql)
            conn.execute(
                "insert into supabase_migrations.schema_migrations (version, name) values (%s, %s)",
                (migration.version, migration.name),
            )
        applied_now.append(migration)
    return applied_now
