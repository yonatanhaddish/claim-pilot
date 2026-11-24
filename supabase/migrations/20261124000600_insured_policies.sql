-- 0600: synthetic insured policies (who is covered, when, for which vehicle),
-- linked from claims, plus richer rule results.
--
-- Not to be confused with public.policies (the policy *wording* documents used
-- for RAG). An insured policy is one customer's contract: the rule checks need
-- its coverage dates and insured vehicle.

create table public.insured_policies (
  id             uuid primary key default gen_random_uuid(),
  policy_number  text not null unique,
  holder_name    text not null,              -- synthetic
  postal_code    text not null,              -- used by the voice ID check (Phase 10)
  effective_from date not null,
  effective_to   date not null,              -- inclusive
  vehicle_year   integer,
  vehicle_make   text,
  vehicle_model  text,
  created_at     timestamptz not null default now(),
  check (effective_to >= effective_from)
);

alter table public.claims
  add column insured_policy_id uuid references public.insured_policies (id) on delete set null;
create index claims_insured_policy_id_idx on public.claims (insured_policy_id);

-- Rule results: keep `passed` (true = no issue found), and add
--   outcome: 'pass' | 'flag' | 'skipped' (skipped = couldn't check, e.g. date unknown)
--   action:  what a human should do about a flag
alter table public.rule_results
  add column outcome text not null default 'pass'
    check (outcome in ('pass', 'flag', 'skipped')),
  add column action text
    check (action in ('priority_handling', 'senior_review', 'verify'));

-- Security: same pattern as 0500. Read-only for logged-in staff, filtered by RLS.
revoke all on public.insured_policies from anon, authenticated;
grant select on public.insured_policies to authenticated;
alter table public.insured_policies enable row level security;

create policy "insured_policies: supervisors, or policies on visible claims"
  on public.insured_policies for select to authenticated
  using (
    (select private.is_supervisor())
    -- Qualify the outer table: a bare `id` here would mean claims.id.
    or exists (
      select 1 from public.claims c where c.insured_policy_id = insured_policies.id
    )
  );
