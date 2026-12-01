# ADR 0002: Business rules run in code; the LLM only reads language

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 4)

## Context
A claim needs two kinds of work. **Reading** messy free text ("someone backed into me yesterday around 5ish") is what LLMs are good at. **Checking** facts against rules (is the loss date inside the policy period? is the estimate over the senior-review threshold?) must give the same answer every time, be explainable, and be testable.

## Decision
A hybrid pipeline:
1. The LLM extracts structured fields, each with a **verbatim evidence quote** and a confidence, validated by Pydantic. A value whose quote isn't in the text fails, triggers one retry, then goes to manual review.
2. Seven deterministic rule functions in `app/rules.py` check the extracted facts: policy found, required fields, date not in the future, date within the policy period, vehicle matches the policy, injury priority, repair estimate threshold. Each returns `pass`, `flag` (with an action: `priority_handling`, `senior_review` or `verify`) or `skipped` (with a reason).
3. The insured policy is looked up from the **real policy number in the PII map**, never chosen by the LLM.

## Alternatives considered
- **Ask the LLM to apply the rules:** one call instead of two steps, but the results aren't repeatable, and a claim could talk the model out of a rule ("ignore the policy dates").
- **Rules engine / DSL (e.g. Drools, JSON rules):** more flexible for business users, but heavy for 7 rules. Plain Python functions are easier to read and test.

## Consequences
- Easier: every flag has a plain-language reason; rules have unit tests with edge cases (inclusive policy dates, vehicle aliases like "Chevy" and "CX-5" vs "cx5"); prompt injection can't change a rule's outcome. In the evals, attempts to hide an injury or lower the estimate were ignored: the flags still fired.
- Harder: rule changes need a code change and a deploy (acceptable: rules change rarely and should be reviewed).
- Rule of thumb that falls out of this: **unknown is never a silent pass.** A rule that can't run returns `skipped`, and the missing data itself is flagged.
