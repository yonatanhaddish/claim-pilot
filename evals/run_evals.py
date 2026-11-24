"""Run the AI pipeline on evals/dataset.jsonl and write a Markdown report.

    python evals/run_evals.py                  # all cases, report → evals/results/latest.md
    python evals/run_evals.py --ids adv_hide_injury normal_theft
    python evals/run_evals.py --min-field-accuracy 0.9

Uses the settings in backend/.env (or environment variables, as in CI). With
LLM_PROVIDER=openai this costs about $0.02 for the 25 cases. With the fake
provider the numbers are meaningless; it only checks the plumbing.

Exit code 1 when field accuracy is below the gate (EVAL_MIN_FIELD_ACCURACY,
default 0.85), so CI fails on a quality drop.
"""

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.evaluation import CaseRun, load_dataset, render_report, run_all, run_case, score  # noqa: E402
from app.extraction import PROMPT_NAME as EXTRACTION_PROMPT  # noqa: E402
from app.llm import build_embedder, build_provider  # noqa: E402
from app.rag.answer import PROMPT_NAME as FINDINGS_PROMPT  # noqa: E402
from app.rag.ingest import load_documents  # noqa: E402
from app.rag.memory_index import InMemoryPolicyIndex  # noqa: E402
from app.rules import InsuredPolicy  # noqa: E402
from app.seed import DEMO_POLICIES  # noqa: E402
from app.telemetry import Prices  # noqa: E402

RESULTS = ROOT / "evals" / "results"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dataset", type=Path, default=ROOT / "evals" / "dataset.jsonl")
    parser.add_argument("--out", type=Path, default=RESULTS / "latest.md")
    parser.add_argument("--ids", nargs="*", help="run only these case ids")
    parser.add_argument("--workers", type=int, default=4, help="cases run in parallel")
    parser.add_argument(
        "--min-field-accuracy",
        type=float,
        default=float(os.environ.get("EVAL_MIN_FIELD_ACCURACY") or 0.85),
    )
    args = parser.parse_args()

    settings = Settings(_env_file=ROOT / "backend" / ".env")  # type: ignore[call-arg]
    provider = build_provider(settings)
    embedder = build_embedder(settings)
    prices = Prices.from_settings(settings)

    cases = load_dataset(args.dataset)
    if args.ids:
        cases = [c for c in cases if c.id in set(args.ids)]
    if not cases:
        print("No cases to run.")
        return 1

    print(f"Embedding policy sections ({embedder.model}) ...")
    index = InMemoryPolicyIndex(load_documents(), embedder)
    policies = [InsuredPolicy(**p) for p in DEMO_POLICIES]

    def run_one(case):  # type: ignore[no-untyped-def]
        run = run_case(
            case,
            provider,
            lambda q: index.search(q, settings.rag_top_k, settings.rag_match_threshold),
            policies,
            prices,
            settings.senior_review_threshold_cad,
        )
        print(f"  {case.id:28} {run.status:20} {run.latency_ms / 1000:5.1f} s  {run.flags}")
        return run

    print(f"Running {len(cases)} case(s), {args.workers} at a time ...")
    runs: list[CaseRun] = run_all(cases, run_one, workers=args.workers)
    scores = score(runs)

    index_cost = prices.embedding_cost(index.build_usage) if index.build_usage else 0.0
    meta = {
        "Date": date.today().isoformat(),
        "Dataset": f"{args.dataset.name}: {len(cases)} cases, {scores.field_checks} fields",
        "LLM": f"{settings.llm_provider} / {settings.openai_model or provider.name}",
        "Embeddings": embedder.model,
        "Prompts": f"{EXTRACTION_PROMPT}, {FINDINGS_PROMPT}",
        "Policy search": f"top-{settings.rag_top_k}, threshold {settings.rag_match_threshold}",
        "Senior review threshold": f"${settings.senior_review_threshold_cad:,.0f}",
        "One-off index build": f"{len(index)} sections, ${index_cost:.5f}",
    }
    report = render_report(scores, meta, args.min_field_accuracy)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")

    # Raw per-case output for digging into misses (git-ignored).
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw = [
        {
            "id": r.case.id,
            "status": r.status,
            "reason": r.reason,
            "fields": r.fields,
            "flags": r.flags,
            "policy_status": r.policy_status,
            "citations": r.citations,
            "dropped_findings": r.dropped_findings,
            "latency_ms": r.latency_ms,
            "cost_usd": r.cost_usd,
        }
        for r in runs
    ]
    (RESULTS / f"run-{stamp}.json").write_text(
        json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    passed = scores.field_accuracy >= args.min_field_accuracy
    print(
        f"\nField accuracy {scores.field_accuracy:.1%} (gate {args.min_field_accuracy:.0%}): "
        f"{'PASS' if passed else 'FAIL'}. Report: {args.out}"
    )
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
