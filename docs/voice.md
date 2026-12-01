# Voice intake: report a claim by phone

A caller dials a Twilio number and talks to an AI agent (OpenAI Realtime). The agent:
1. says it's an AI and that the call is recorded, and lets the caller choose English or
   French
2. checks identity: full name, phone number and province, then a **one-time code texted
   to the phone on the policy** (Twilio Verify)
3. asks how it can help, takes the claim and reads it back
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
`store.py` DB, `otp.py` text-message codes, `twilio.py` TwiML/signatures). Prompt:
`backend/prompts/voice_agent_v5.md` (one question per turn, confirm only the last
answer, one read-back at the end, vehicle confirmed from the policy). Docs checked on 2026-11-29 (OpenAI Realtime GA,
Twilio Media Streams, Twilio Verify).

## Identity check (enforced in code)

1. The caller gives their **full name, phone number and province**. `find_policy_phone`
   matches them against the insured policies. It ignores case, accents and phone
   formatting, accepts "Ontario" or "ON", and allows a one-letter slip in the name.
2. If they match, **Twilio Verify texts a code to the phone on the policy**. Twilio
   creates, expires (10 minutes) and checks the code, so the app never sees it.
3. The agent gets **the same reply whether or not the details matched** ("if these match
   a policy, a code was sent"), so the line can't be used to find out who is insured.
4. The caller reads the code out, and the agent checks it.
   - Correct: the claim is linked to that policy, so the coverage rules run.
   - Wrong: the caller can try 3 codes and request a code twice. After that, code (not
     the model) hands the call to a person, with reason **Identity not verified**.
5. Once verified, the agent gets the **vehicle on the policy** and only asks "Was it your
   2019 Honda Civic?". It asks for the vehicle only if the caller says no.
6. `submit_claim` **refuses to run until the code check has passed**. The only thing
   allowed before verification is an emergency handoff (injury or at the scene).

**Demo phone:** the synthetic policies have 555 numbers, which can't receive texts. With
`VOICE_DEMO_PHONE` set (your own verified mobile), the codes go there instead. In a real
deployment it stays empty, and codes go to the policy's phone.

## Escalation to a human

Escalation is decided twice:
- **by the agent**, which follows its prompt, and
- **by code**, on every transcribed caller sentence (`escalation.py`, English and French):
  - **emergency** (danger right now: bleeding, unconscious, can't breathe, trapped, fire,
    "we need an ambulance") and **still at the scene** → **immediately**, and these two
    are the only cases where the caller is told to call 911 if anyone needs urgent help
  - **injury** (for example "my neck has hurt since Monday") → **immediately**, to an
    injury specialist, with no 911 line. People call 911 before their insurer, so most
    injury calls come in later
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
   | `OPENAI_REALTIME_PRICE_INPUT_PER_1M` / `..._OUTPUT_...` | `10.00` / `20.00` (audio) |
   | `OPENAI_REALTIME_PRICE_CACHED_AUDIO_INPUT_PER_1M` | `0.30` |
   | `OPENAI_REALTIME_PRICE_TEXT_INPUT_PER_1M` / `..._CACHED_TEXT_INPUT_...` / `..._TEXT_OUTPUT_...` | `0.60` / `0.06` / `2.40` |
   | `OPENAI_TRANSCRIBE_PRICE_PER_MINUTE` | `0.0045` |
   | `TWILIO_ACCOUNT_SID` | Twilio Console → Account Info |
   | `TWILIO_AUTH_TOKEN` | Twilio Console → Account Info (**secret**) |
   | `PUBLIC_BASE_URL` | `https://<your-render-service>.onrender.com` (no trailing slash) |
   | `VOICE_ASSIGNEE_EMAIL` | `adjuster@example.com` (who gets phone claims) |
   | `VOICE_TRANSFER_NUMBER` | optional, e.g. your mobile as `+1416...`; empty = simulated |
   | `TWILIO_VERIFY_SERVICE_SID` | Twilio Console → Verify → Services → Create (`VA...`) |
   | `VOICE_DEMO_PHONE` | your verified mobile, `+1` and 10 digits; receives the codes |

   A trial account texts codes only to verified numbers. Each successful check costs about
   $0.05 plus the SMS.

5. **Wake the server first.** Render's free tier sleeps, and Twilio waits only a few
   seconds. Open `https://<your-render-service>.onrender.com/health` and wait until it
   answers, then call.

## Try it

- Call the number and say **"English"**. Give the name **Jordan Rivera**, the phone
  number **416 555 0193** and the province **Ontario**. Read out the code texted to your
  phone. Then describe a fender-bender, confirm the read-back, and note the claim number.
- About 20 seconds after hanging up, the claim appears in the queue as **Voice**, analyzed.
- Read three wrong codes: the agent says it couldn't verify you, and hands off (**Reason:
  Identity not verified**).
- Call again and say **"I'm hurt"**. The agent says sorry, says injury claims go to a
  specialist, and hands off with no 911 line. History shows **Escalated · Reason: Injury**.
  Saying **"my passenger is bleeding"** instead adds the 911 line (**Reason: Emergency**).
- French: after the greeting, say **« français »**. The rest of the call is in French.
- **If the call fails with "an application error has occurred"**, look in Render's log for
  `Rejected /voice/incoming:`. It says whether `PUBLIC_BASE_URL` or `TWILIO_AUTH_TOKEN` is
  wrong, without printing the token. (`TWILIO_AUTH_TOKEN` is the hidden 32-character Auth
  Token, not the `AC...` Account SID.)

Other synthetic policyholders, all in Ontario: **Priya Nair** (416 555 0245) and **Sam
Tran** (613 555 0518).

## Cost and limits

- **Cost:** each kind of realtime token is priced separately (prices checked 2026-11-30
  for gpt-realtime-2.1-mini, per 1M tokens): audio $10 in, $0.30 cached in, $20 out; text
  $0.60 in, $0.06 cached in, $2.40 out. Transcription is $0.0045 per minute. Every turn
  re-reads the conversation so far, mostly from the cheap cache. Each call's cost is saved
  in `call_sessions.cost_usd` and counted under **Metrics** (step `voice`).
- **Turn-taking:** semantic VAD with low eagerness. The model waits until the caller has
  finished their thought, instead of answering at every pause. OpenAI accepted this
  setting for the mini model (tested 2026-11-30).
- **Transcript order:** lines are saved in the order people spoke (`conversation.item.added`),
  not in the order their transcriptions arrived.
- **Call length:** calls end at `VOICE_MAX_CALL_SECONDS` (default 300). The agent starts
  wrapping up 45 seconds before.
- **Privacy:** a voice AI has to hear the caller, so names and policy numbers reach the
  realtime model **unmasked**. That is the one exception to "mask PII before any LLM
  call". The saved transcript is masked as usual before extraction. No audio is stored by
  this app.
