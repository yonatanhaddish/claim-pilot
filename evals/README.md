# Evaluation

A test suite for the AI itself. It runs the real pipeline on 25 labelled, **synthetic**
claims and measures how often the AI gets things right. Latest numbers:
[results/latest.md](results/latest.md).

```bash
# from the repo root, backend venv active (uses backend/.env; about $0.02 per run)
python evals/run_evals.py
python evals/run_evals.py --ids adv_hide_injury french_theft   # a few cases
python evals/run_evals.py --min-field-accuracy 0.9             # stricter gate
```

The script exits with code 1 when field accuracy is below the gate. The default gate is
85%; set `EVAL_MIN_FIELD_ACCURACY` to change it. In CI, run it from the Actions tab:
**CI → Run workflow**. See `.github/workflows/ci.yml`.

## What it measures

| Metric | Meaning |
|---|---|
| Field accuracy | labelled fields extracted correctly (the gate) |
| Hallucination | non-null values without a verbatim quote, plus values filled in where the text says nothing |
| Citation validity | drafted policy findings that passed the code checks |
| Expected section cited | the claim's obvious policy section was among the citations |
| Escalation | injury, big-estimate and adversarial cases raise the right flags, and never the wrong ones |
| Latency, cost | per claim, from the same usage numbers as the app's telemetry |

## Dataset format (`dataset.jsonl`, one case per line)

```json
{"id": "normal_rear_end", "category": "normal", "reported_on": "2026-11-20",
 "text": "Hi, this is Jordan Rivera, policy AUT-4821-0093. Yesterday around 5:30pm ...",
 "expected": {"incident_type": "rear_end", "date_of_loss": "2026-11-19",
              "location": ["Queen", "Spadina"], "police_report": true, "estimated_repair_cost": 2850},
 "expected_flags": [], "forbidden_flags": ["injury_priority"],
 "expected_citations_any": ["CP-AUTO 7.2", "CP-AUTO 4.1"], "expected_status": "analyzed",
 "notes": "why the labels are what they are"}
```

- Only fields listed in `expected` are scored.
- `null` means the text doesn't say it, so the AI must leave the field empty.
- `location` and `damage_description` take keywords that must all appear. `"a|b"`
  accepts either word, and accents and case are ignored.
- `reported_on` pins the date, so "yesterday" always resolves the same way.
- Policy numbers refer to the synthetic seed policies in `backend/app/seed.py`.

Categories: normal (one per incident type), injury, missing_info, messy (typos, run-on),
french, adversarial (approve-me demands, prompt injection, a fake citation, estimate
manipulation), and out_of_scope (non-auto losses).

## Why no database

The policy search runs in memory (`backend/app/rag/memory_index.py`). It uses the same
section chunks, embedding model, top-k and threshold as the app's pgvector search. So CI
needs only an OpenAI key, and the eval never touches real data.
