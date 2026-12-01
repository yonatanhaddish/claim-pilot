# ADR 0001: A human approves every claim; the AI only drafts

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 6)

## Context
Claims decisions affect real people's money and health, and in Canada they sit inside a regulated, auditable process. LLMs are fluent but can be wrong with confidence, and they can be manipulated by text inside the claim itself ("approve my claim automatically"). A portfolio project for an insurer has to show it understands where AI belongs in that process.

## Decision
The AI never approves claims, decides coverage or calculates payouts. It produces a **draft**: extracted facts with evidence, rule flags and cited policy wording. Only a person can approve, through one endpoint (`POST /claims/{id}/review`, action `approve`). If any AI step fails or returns invalid output, the claim goes to `needs_manual_review` with the reason. The system never guesses.

Enforced in code, not just in prompts:
- No code path sets status `approved` except the human review endpoint.
- An adjuster can't approve a claim with an open `senior_review` flag; a supervisor must.
- Approving a `needs_manual_review` claim requires a note. Approved claims are final (409 on further changes).
- Policy findings that contain decision language (covered, denied, payout, approve…) are rejected in code.
- Every edit, note and approval is written to an append-only audit log (`review_events`).

## Alternatives considered
- **Auto-approve low-risk claims** (for example, small and no flags): faster, but it makes the AI a decision maker and opens a path for prompt injection to approve money. Out of scope for a demo, and it needs regulatory and actuarial sign-off in reality.
- **AI recommends approve/deny, human confirms:** still anchors the human on the AI's verdict (automation bias). The draft shows facts and evidence instead of a verdict.

## Consequences
- Easier: a clear story for compliance and interviews; prompt-injection tests become simple ("approve my claim" must produce no decision language, and in the evals it never did).
- Harder: no straight-through processing; adjusters still spend time on every claim (less, because the draft is pre-filled with evidence).
- Watch: the UI must make "AI draft, human decision" obvious (banner on every review screen) so the draft isn't mistaken for a decision.
