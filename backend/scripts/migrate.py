"""Apply pending database migrations.

Usage (from backend/, venv active):
    python -m scripts.migrate            # apply pending migrations
    python -m scripts.migrate --status   # list applied / pending, change nothing
"""

import argparse
import sys

import psycopg

from app.config import get_settings
from app.migrations import applied_versions, apply_pending, discover


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true", help="show status only")
    args = parser.parse_args()

    settings = get_settings()
    if settings.database_url is None:
        print("DATABASE_URL is not set (see backend/.env.example).", file=sys.stderr)
        return 1

    with psycopg.connect(settings.database_url.get_secret_value(), autocommit=True) as conn:
        if args.status:
            done = applied_versions(conn)
            for m in discover():
                print(f"  [{'x' if m.version in done else ' '}] {m.version}_{m.name}")
            return 0

        applied = apply_pending(conn)
        for m in applied:
            print(f"  applied {m.version}_{m.name}")
        print(f"Done: {len(applied)} migration(s) applied." if applied else "Up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
