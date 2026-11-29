# Voice intake: report a claim by phone

A caller dials a Twilio number and talks to an AI agent (OpenAI Realtime). The agent:
1. says it's an AI and that the call is recorded
2. checks identity
3. takes the claim and reads it back
4. gives a claim number

The call is then saved, and the claim is analyzed like any other. It shows up in the
queue with channel **Voice**.

```
caller ──phone──► Twilio ──POST /voice/incoming──► API (signature check → TwiML)
                    │
                    └──WebSocket /voice/stream (μ-law audio)──► API ◄──WebSocket──► OpenAI Realtime
                                                                 │
                              end of call: call_sessions + claim (voice) + Phase 6 pipeline
```

Code: `backend/app/voice/` (`routes.py` I/O, `call.py` logic, `escalation.py` rules,
`store.py` DB, `twilio.py` TwiML/signatures). Prompt: `backend/prompts/voice_agent_v2.md`
(v2: the greeting asks "English or French?", then the whole call uses only that language).
Docs checked on 2026-11-29 (OpenAI Realtime GA, Twilio Media Streams).

## Escalation to a human

Escalation is decided twice:
- **by the agent**, which follows its prompt, and
- **by code**, on every transcribed caller sentence (`escalation.py`, English and French):
  - injury, and being still at the scene → **immediately**; the caller is also told to
    call 911 if needed
  - "agent", "human" or "representative"
  - billing, payments, cancellation

"Nobody was hurt" does not trigger it. The handoff reason and summary are saved on the
claim's history.

With `VOICE_TRANSFER_NUMBER` set, the call is transferred with `<Dial>`. Otherwise it's a
**simulated transfer**: the caller is told a representative will call back, and the call
ends.

## Setup (about 15 minutes)

1. **Twilio account:** sign up at twilio.com, then verify your own mobile number.
   - **A trial only accepts calls from verified numbers**, so verify the phone you'll call
     from.
   - Trial calls are limited to 10 minutes, with 75 free minutes in total.
2. **A phone number:** Console → Phone Numbers → Buy a number.
   - Canadian local numbers can ask for an address. A US number works too.
   - If the trial gives you only a shared number with no settings, upgrade the account,
     which needs about $20 of prepaid credit.
3. **Point it at the API:** in the number's settings, go to **Voice → A call comes in →
   Webhook**, enter `https://<your-render-service>.onrender.com/voice/incoming`, choose
   **HTTP POST**, and save.
4. **Render → Environment.** Add these, then **Save and deploy**:

   | Key | Value |
   |---|---|
   | `OPENAI_REALTIME_MODEL` | `gpt-realtime-2.1-mini` |
   | `OPENAI_TRANSCRIBE_MODEL` | `gpt-transcribe` |
   | `OPENAI_REALTIME_PRICE_INPUT_PER_1M` / `..._OUTPUT_...` | `10.00` / `20.00` |
   | `TWILIO_ACCOUNT_SID` | Twilio Console → Account Info |
   | `TWILIO_AUTH_TOKEN` | Twilio Console → Account Info (**secret**) |
   | `PUBLIC_BASE_URL` | `https://<your-render-service>.onrender.com` (no trailing slash) |
   | `VOICE_ASSIGNEE_EMAIL` | `adjuster@example.com` (who gets phone claims) |
   | `VOICE_TRANSFER_NUMBER` | optional, e.g. your mobile as `+1416...`; empty = simulated |

5. **Wake the server first.** Render's free tier sleeps, and Twilio waits only a few
   seconds. Open `https://<your-render-service>.onrender.com/health` and wait until it
   answers, then call.

## Try it

- Call the number. Give **policy AUT-4821-0093** and **postal code M5V 2T6** (synthetic
  Jordan Rivera). Describe a fender-bender, confirm the read-back, and note the claim
  number.
- About 20 seconds after hanging up, the claim appears in the queue as **Voice**, analyzed.
- Call again and say **"I'm hurt"**. The agent hands off at once, and the claim's History
  shows **Escalated · Reason: Injury**.
- French: after the greeting, say **« français »**. The rest of the call is in French.
- **If the call fails with "an application error has occurred"**, look in Render's log for
  `Rejected /voice/incoming:`. It says whether `PUBLIC_BASE_URL` or `TWILIO_AUTH_TOKEN` is
  wrong, without printing the token. (`TWILIO_AUTH_TOKEN` is the hidden 32-character Auth
  Token, not the `AC...` Account SID.)

Other synthetic policies: AUT-7710-2245 with postal code M4C 1B5, and AUT-3302-5518 with
K1N 6N5.

## Cost and limits

- **Cost:** OpenAI realtime-mini audio costs $10 in / $20 out per 1M tokens, plus
  transcription. Each call's cost is saved in `call_sessions.cost_usd` and counted under
  **Metrics** (step `voice`).
- **Call length:** calls end at `VOICE_MAX_CALL_SECONDS` (default 300). The agent starts
  wrapping up 45 seconds before.
- **Privacy:** a voice AI has to hear the caller, so names and policy numbers reach the
  realtime model **unmasked**. That is the one exception to "mask PII before any LLM
  call". The saved transcript is masked as usual before extraction. No audio is stored by
  this app.
