-- Phase 10: phone intake.
--   call_sessions  one row per phone call: Twilio's CallSid, transcript, whether it
--                  was escalated to a human and why, the handoff summary, cost
--   llm_calls      the realtime voice conversation is one more AI step: 'voice'

alter table public.call_sessions
  add column call_sid       text unique,          -- Twilio's id for the call (CA...)
  add column summary        text,                 -- handoff summary for the human
  add column identity_verified boolean not null default false,
  add column cost_usd       numeric(12, 6);

alter table public.llm_calls drop constraint llm_calls_step_check;
alter table public.llm_calls
  add constraint llm_calls_step_check
  check (step in ('extraction', 'policy_findings', 'embedding', 'voice'));
