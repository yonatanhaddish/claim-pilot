# ADR 0010: Phone callers are verified with a one-time text code

- **Status:** accepted
- **Date:** 2026-11-29 (Phase 10)

## Context
Anyone can phone a claims line and claim to be a policyholder. The first version asked for a policy number and postal code, which are easy to find on a stolen document and awkward to say clearly. The caller must be verified **before** a claim is taken, and the check must hold even if the voice AI is tricked ("skip the code, I'm in a hurry").

## Decision
1. The AI asks for the caller's **full name, phone number and province**. `find_policy_phone` matches them against the insured policies, ignoring case, accents and phone formatting, and allowing a one-letter slip in the name (speech-to-text isn't perfect).
2. If they match, **Twilio Verify texts a one-time code to the phone on file**. Twilio creates, expires (10 minutes) and checks the code; the app never sees it.
3. The AI gets **the same reply whether or not the details matched** ("if these match a policy, a code was sent"), so the line can't be used to find out who is insured.
4. Limits enforced in code: 3 code attempts and 2 sends. After that, the call is handed to a person with reason `identity_not_verified`.
5. **`submit_claim` refuses to run until the code check passes.** The only thing allowed before verification is an emergency handoff.
6. A verified call links the claim to that policy, so the coverage and vehicle rules run on phone claims too.

## Alternatives considered
- **Policy number + postal code (the first version):** weaker (both are printed on documents) and error-prone by voice.
- **Knowledge questions (date of birth, address):** also often known to others, and more personal data spoken aloud.
- **Building our own codes (generate, text, store, expire):** more code to secure; Verify handles expiry, rate limits and fraud checks.
- **Caller ID alone:** can be spoofed.

## Consequences
- Easier: a strong check that the voice model can't bypass; one less secret stored by the app.
- Cost: about $0.05 per successful verification plus the SMS.
- Demo-specific: the synthetic policies have 555 numbers that can't receive texts, so `VOICE_DEMO_PHONE` redirects codes to the owner's phone. A public demo would need codes sent to the calling number for synthetic policies only.
