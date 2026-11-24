"""Run extraction + rule checks on one claim and print the result.

Uses LLM_PROVIDER from .env. If DATABASE_URL is set, the insured policy quoted in
the text is looked up so the policy rules can run; otherwise they're skipped.

Usage (from backend/, venv active):
    python -m scripts.try_extract                       # demo claim 1
    python -m scripts.try_extract 2                     # demo claim 2 (1-3)
    python -m scripts.try_extract "my car was hit ..."  # your own text
"""

import json
import sys
from datetime import date

import psycopg

from app.config import get_settings
from app.extraction import empty_extraction_payload, extract_claim
from app.llm import build_provider
from app.policies import find_insured_policy, policy_numbers
from app.rules import InsuredPolicy, flags, run_rules
from app.seed import DEMO_CLAIMS

ICONS = {"pass": "PASS ", "flag": "FLAG ", "skipped": "SKIP "}


def main() -> int:
    # The Windows console defaults to cp1252, which can't print some characters.
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    arg = sys.argv[1] if len(sys.argv) > 1 else "1"
    text = DEMO_CLAIMS[int(arg) - 1]["raw_text"] if arg in {"1", "2", "3"} else arg
    settings = get_settings()
    provider = build_provider(settings, fake_default=empty_extraction_payload())
    today = date.today()

    result = extract_claim(text, provider, reported_on=today)

    print(f"provider: {provider.name}  model: {result.model}  prompt: {result.prompt_version}")
    print(f"status: {result.status}  attempts: {result.attempts}")
    print(
        f"tokens in/out: {sum(u.tokens_in for u in result.usages)}"
        f"/{sum(u.tokens_out for u in result.usages)}"
        f"  latency: {sum(u.latency_ms for u in result.usages)} ms"
    )
    print(f"\nWhat the AI saw:\n  {result.masked.masked_text}\n")
    if result.reason:
        print(f"Reason: {result.reason}")
    restored = result.restored_extraction()
    if restored is None:
        return 0
    print(json.dumps(restored.model_dump(mode="json"), indent=2, ensure_ascii=False))

    policy: InsuredPolicy | None = None
    if settings.database_url:
        with psycopg.connect(settings.database_url.get_secret_value()) as conn:
            policy = find_insured_policy(conn, policy_numbers(result.masked))

    results = run_rules(restored, policy, today, settings.senior_review_threshold_cad)
    print("\nRule checks:")
    for r in results:
        action = f"  -> {r.action}" if r.action else ""
        print(f"  {ICONS[r.outcome]} {r.rule_id:26} {r.message}{action}")
    flagged = flags(results)
    summary = ", ".join(f"{r.action} ({r.rule_id})" for r in flagged) or "none"
    print(f"\nFlags for the adjuster: {summary}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
