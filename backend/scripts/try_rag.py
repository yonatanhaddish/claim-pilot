"""Claim → extraction → policy search → cited findings, printed.

Needs DATABASE_URL (with policies ingested) and uses LLM_PROVIDER from .env.

Usage (from backend/, venv active):
    python -m scripts.try_rag 1                       # demo claim 1 (1-3)
    python -m scripts.try_rag "my car was hit ..."    # your own claim text
    python -m scripts.try_rag --search "hail dented my roof"   # search only, no LLM
"""

import sys
from datetime import date

import psycopg

from app.config import get_settings
from app.extraction import empty_extraction_payload, extract_claim
from app.llm import build_embedder, build_provider
from app.rag.answer import answer_policy_questions
from app.rag.search import search_policies
from app.seed import DEMO_CLAIMS


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = sys.argv[1:] or ["1"]
    settings = get_settings()
    if not settings.database_url:
        print("DATABASE_URL is not set in backend/.env")
        return 1
    embedder = build_embedder(settings)
    top_k, threshold = settings.rag_top_k, settings.rag_match_threshold

    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        if args[0] == "--search":
            query = " ".join(args[1:])
            # threshold 0 here: show the scores even below the cut-off, to help tuning.
            result = search_policies(conn, embedder, query, top_k=top_k, threshold=0)
            print(f"query: {query}\n(threshold in use: {threshold})")
            for c in result.chunks:
                marker = "  " if c.similarity > threshold else "x "
                print(f"  {marker}{c.similarity:.3f}  {c.citation:14} {c.title}")
            return 0

        arg = args[0]
        text = DEMO_CLAIMS[int(arg) - 1]["raw_text"] if arg in {"1", "2", "3"} else arg
        provider = build_provider(settings, fake_default=empty_extraction_payload())
        extraction = extract_claim(text, provider, reported_on=date.today())
        print(f"extraction: {extraction.status}")
        if extraction.extraction is None:
            print(f"  {extraction.reason}")
            return 0

        # The masked extraction (placeholders, not real names) is what goes out.
        answer = answer_policy_questions(
            conn, extraction.extraction, embedder, provider, top_k=top_k, threshold=threshold
        )

    print(f"\nsearch query: {answer.query}")
    print(f"retrieved (similarity > {threshold}):")
    for c in answer.chunks:
        print(f"  {c.similarity:.3f}  {c.citation:14} {c.title}")
    print(f"\npolicy findings: {answer.status}  attempts: {answer.attempts}")
    if answer.reason:
        print(f"  {answer.reason}")
    for f in answer.findings:
        print(f'\n  [{f.citation}]  "{f.quote}"')
        print(f"    why:   {f.relevance}")
        print(f"    check: {f.adjuster_check}")
    for d in answer.dropped:
        print(f"\n  DROPPED [{d.finding.citation}]: {d.reason}")
    tokens_in = sum(u.tokens_in for u in answer.usages)
    tokens_out = sum(u.tokens_out for u in answer.usages)
    emb = answer.embedding_usage.tokens if answer.embedding_usage else 0
    print(f"\ntokens in/out: {tokens_in}/{tokens_out}  embedding tokens: {emb}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
