"""Delete ALL claims and their history from the database in DATABASE_URL.

Keeps logins, insured policies and policy documents. Cannot be undone.
Claim numbers restart at CP-10001.

Usage (from backend/, venv active):
    python -m scripts.reset_data          # shows what would be deleted
    python -m scripts.reset_data --yes    # deletes it
"""

import sys

import psycopg

from app.config import get_settings
from app.reset import count_claim_data, reset_claim_data


def main() -> int:
    settings = get_settings()
    if settings.database_url is None:
        print("DATABASE_URL is not set in backend/.env")
        return 1
    confirmed = "--yes" in sys.argv[1:]
    with psycopg.connect(settings.database_url.get_secret_value(), connect_timeout=10) as conn:
        if not confirmed:
            for table, n in count_claim_data(conn).items():
                print(f"  {table:16} {n} row(s)")
            print("Nothing deleted. Run again with --yes to delete all of the above.")
            return 0
        before = reset_claim_data(conn)
        conn.commit()
        after = count_claim_data(conn)
    for table, n in before.items():
        print(f"  {table:16} {n} → {after[table]}")
    print("Done. Logins, insured policies and policy documents were kept.")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    raise SystemExit(main())
