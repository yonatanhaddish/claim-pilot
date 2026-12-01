# ADR 0004: Mask personal information with rules before every LLM call

- **Status:** accepted
- **Date:** 2026-11-24 (Phase 3)

## Context
Claim text is full of personal information: names, phone numbers, emails, licence plates, policy numbers, postal codes. Sending it to a third-party AI API is a privacy risk, and a real insurer would need a strong reason to allow it. The model doesn't need to know *who* someone is to extract *what happened*.

## Decision
`app/pii.py` replaces personal details with consistent placeholders (`[NAME_1]`, `[PHONE_1]`, `[POLICY_1]`…) **before any text reaches an LLM or embedding API**, using regular expressions plus cue words for names ("my name is", "this is", "caller"). A placeholder map, kept only on our server, restores the real values for display and for the policy lookup. Search queries are built only from non-personal fields (incident type, damage, yes/no flags). OpenAI calls also use `store=False`.

## Alternatives considered
- **An NER model** (spaCy, Presidio, a cloud DLP API): catches names without cue words, but adds a large dependency or another external service (sending the data out to protect it), and is harder to make deterministic.
- **An LLM to do the masking:** sends the unmasked text to an LLM, which defeats the purpose.
- **No masking:** simplest, and unacceptable for an insurer.

## Consequences
- Easier: deterministic, fast, free, fully unit-tested; the review screen can show "what the AI saw" (the masked text) next to the original.
- Known gaps (documented in `pii.py`): names without a cue word aren't masked; street addresses aren't masked; non-Ontario plates need a cue word. In production, add an NER layer on top and keep regex for the structured identifiers.
- Exception: voice calls (see [ADR 0009](0009-voice-pii-exception.md)).
