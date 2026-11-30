-- 0900: phone identity check for the voice line.
--   The caller gives full name + phone number + province; if they match a policy,
--   a one-time code is texted to the phone on that policy (Twilio Verify).
--   All values are synthetic: 555 phone numbers can't receive texts, so the demo
--   sends codes to VOICE_DEMO_PHONE instead (see docs/voice.md).

alter table public.insured_policies
  add column phone    text,   -- E.164, e.g. +14165550193
  add column province text
    check (province in ('AB','BC','MB','NB','NL','NS','NT','NU','ON','PE','QC','SK','YT'));

-- Backfill the synthetic demo policies (app/seed.py has the same values).
update public.insured_policies set phone = '+14165550193', province = 'ON'
  where policy_number = 'AUT-4821-0093';
update public.insured_policies set phone = '+14165550245', province = 'ON'
  where policy_number = 'AUT-7710-2245';
update public.insured_policies set phone = '+16135550518', province = 'ON'
  where policy_number = 'AUT-3302-5518';
