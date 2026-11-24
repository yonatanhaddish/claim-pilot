-- 0500: Row Level Security.
--
-- Who can do what:
--   anon (not logged in) ...... nothing
--   authenticated adjuster .... READ claims assigned to them (+ their child rows)
--   authenticated supervisor .. READ everything
--   backend (direct DB conn) .. writes; it verifies the user's JWT and role first
--
-- Browsers never write directly: every change goes through the FastAPI backend,
-- which validates it and writes the audit event. So the API roles get SELECT
-- only, and RLS decides WHICH rows they can select.

-- ---------------------------------------------------------------------------
-- Role helpers. SECURITY DEFINER lets them read profiles without triggering
-- profiles' own RLS (which would otherwise recurse). search_path = '' plus
-- fully qualified names prevents search-path hijacking.
-- ---------------------------------------------------------------------------
create function private.current_user_role()
returns public.user_role
language sql
stable
security definer
set search_path = ''
as $$
  select p.role from public.profiles p where p.id = auth.uid();
$$;

create function private.is_supervisor()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(private.current_user_role() = 'supervisor', false);
$$;

revoke all on function private.current_user_role() from public;
revoke all on function private.is_supervisor() from public;
grant execute on function private.current_user_role() to authenticated;
grant execute on function private.is_supervisor() to authenticated;

-- Trigger functions must not be callable directly by API users.
revoke all on function private.handle_new_user() from public;
revoke all on function private.set_updated_at() from public;
revoke all on function private.reject_audit_change() from public;

-- ---------------------------------------------------------------------------
-- Privileges: Supabase grants ALL on new public tables to anon/authenticated
-- by default. Take that away, then grant back exactly SELECT.
-- ---------------------------------------------------------------------------
revoke all on
  public.profiles, public.claims, public.extractions, public.rule_results,
  public.review_events, public.policies, public.policy_chunks, public.call_sessions
  from anon, authenticated;

grant select on
  public.profiles, public.claims, public.extractions, public.rule_results,
  public.review_events, public.policies, public.policy_chunks, public.call_sessions
  to authenticated;

revoke all on sequence public.claim_number_seq from anon, authenticated;

revoke all on function public.match_policy_chunks(extensions.vector, integer, double precision)
  from public, anon;
grant execute on function public.match_policy_chunks(extensions.vector, integer, double precision)
  to authenticated;

-- ---------------------------------------------------------------------------
-- Enable RLS everywhere. With RLS on and no matching policy, a role sees 0 rows.
-- ---------------------------------------------------------------------------
alter table public.profiles      enable row level security;
alter table public.claims        enable row level security;
alter table public.extractions   enable row level security;
alter table public.rule_results  enable row level security;
alter table public.review_events enable row level security;
alter table public.policies      enable row level security;
alter table public.policy_chunks enable row level security;
alter table public.call_sessions enable row level security;

-- (select ...) wrappers make Postgres evaluate the function once per query
-- instead of once per row (Supabase performance guidance).

create policy "profiles: read own, supervisors read all"
  on public.profiles for select to authenticated
  using (id = (select auth.uid()) or (select private.is_supervisor()));

create policy "claims: adjusters read assigned, supervisors read all"
  on public.claims for select to authenticated
  using (assigned_to = (select auth.uid()) or (select private.is_supervisor()));

-- Child tables: visible iff the parent claim is visible. The subquery on
-- claims is itself filtered by the claims policy above.
create policy "extractions: follow claim visibility"
  on public.extractions for select to authenticated
  using (exists (select 1 from public.claims c where c.id = claim_id));

create policy "rule_results: follow claim visibility"
  on public.rule_results for select to authenticated
  using (exists (select 1 from public.claims c where c.id = claim_id));

create policy "review_events: follow claim visibility"
  on public.review_events for select to authenticated
  using (exists (select 1 from public.claims c where c.id = claim_id));

create policy "call_sessions: supervisors, or follow claim visibility"
  on public.call_sessions for select to authenticated
  using (
    (select private.is_supervisor())
    or exists (select 1 from public.claims c where c.id = claim_id)
  );

-- Policy wording is not sensitive: any logged-in staff member can read it.
create policy "policies: staff read"
  on public.policies for select to authenticated
  using (true);

create policy "policy_chunks: staff read"
  on public.policy_chunks for select to authenticated
  using (true);

-- No INSERT/UPDATE/DELETE policies exist on purpose: API roles can't write.
