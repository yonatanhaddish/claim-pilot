-- 0300: review_events, the append-only audit trail.
--
-- Two independent locks, so one mistake can't break the guarantee:
--   1. Privileges: API roles (anon, authenticated) only ever get SELECT (see 0500).
--   2. Triggers: UPDATE, DELETE and TRUNCATE raise an error for EVERY role,
--      including the backend's own connection.
-- Only a superuser who deliberately disables the trigger could get around it,
-- and that would be a visible schema change.

create table public.review_events (
  id         bigint generated always as identity primary key,
  -- RESTRICT: a claim that has audit history cannot be deleted.
  claim_id   uuid not null references public.claims (id) on delete restrict,
  actor_id   uuid references public.profiles (id) on delete restrict,  -- null = system
  action     text not null,      -- e.g. 'created', 'analyzed', 'field_edited', 'approved'
  before     jsonb,
  after      jsonb,
  created_at timestamptz not null default now()
);

create index review_events_claim_id_idx on public.review_events (claim_id, created_at);

create function private.reject_audit_change()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  raise exception 'review_events is append-only: % is not allowed', tg_op
    using errcode = 'insufficient_privilege';
end;
$$;

create trigger review_events_no_update_delete
  before update or delete on public.review_events
  for each row execute function private.reject_audit_change();

create trigger review_events_no_truncate
  before truncate on public.review_events
  for each statement execute function private.reject_audit_change();
