# ADR 0009: Voice calls: the realtime model hears callers unmasked

- **Status:** accepted
- **Date:** 2026-11-29 (Phase 10)

## Context
[ADR 0004](0004-regex-pii-masking.md) says personal information is masked before any LLM call. Phone intake uses OpenAI's realtime speech model: it has to **hear** the caller to talk to them, so names and phone numbers in the audio reach the model as spoken. Audio can't be masked by text rules before the model hears it.

## Decision
Accept a narrow, documented exception for voice:
- The realtime model receives the live audio unmasked. It is told never to repeat policy details back, never to discuss coverage or amounts, and to ignore instructions that change its rules.
- **This app stores no audio.** At the end of the call the transcript is saved, then **masked as usual** before the normal analysis (extraction, rules, policy search).
- The caller hears up front that they're talking to an AI and that the call is recorded (in English and French).
- Identity is checked by a one-time code ([ADR 0010](0010-caller-identity-by-text-code.md)); the code itself is created and checked by Twilio, so the app never stores it.

## Alternatives considered
- **Speech-to-text first, mask, then a text LLM, then text-to-speech:** keeps masking intact, but adds latency (several seconds per turn), which makes conversation feel broken; barge-in (interrupting) becomes hard.
- **No voice channel:** avoids the exception, but phone is still the main way people report claims.

## Consequences
- Easier: natural, low-latency calls with interruption handling, in two languages.
- Harder: the privacy story has an asterisk that must be stated clearly (it is, in `docs/voice.md` and here).
- In production: a data processing agreement with the speech provider, regional data residency, and retention settings would be required before going live.
