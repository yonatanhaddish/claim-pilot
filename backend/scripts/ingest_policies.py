"""Load data/policies/*.md into policies + policy_chunks (with embeddings).

Safe to re-run: unchanged sections are skipped, so a second run costs nothing.
Uses LLM_PROVIDER from .env: 'openai' for real embeddings. 'fake' stores
bag-of-words vectors that are only useful for offline testing.

Usage (from backend/, venv active):
    python -m scripts.ingest_policies            # ingest into DATABASE_URL
    python -m scripts.ingest_policies --dry-run  # parse and list sections only
"""

import sys

import psycopg

from app.config import get_settings
from app.llm import build_embedder
from app.rag.ingest import POLICIES_DIR, ingest_documents, load_documents


def main() -> int:
    docs = load_documents(POLICIES_DIR)
    for doc in docs:
        print(f"{doc.name} v{doc.version}  ({len(doc.sections)} sections)  {doc.source}")
    if "--dry-run" in sys.argv:
        for doc in docs:
            for s in doc.sections:
                print(f"  {doc.name} {s.section:6} {s.title}")
        return 0

    settings = get_settings()
    if not settings.database_url:
        print("DATABASE_URL is not set in backend/.env")
        return 1
    embedder = build_embedder(settings)
    print(f"embedder: {embedder.name} ({embedder.model})")
    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        stats = ingest_documents(conn, docs, embedder)
        # Leaving the `with` block commits the transaction.
    print(
        f"sections: {stats.sections}  embedded: {stats.embedded}  unchanged: {stats.unchanged}"
        f"  deleted: {stats.deleted}  tokens: {stats.tokens}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
