-- 0700: storage for the full analysis pipeline (Phase 6).
--   policy_findings  cited policy wording per claim (Phase 5 output)
--   llm_calls        one row per AI call: tokens, latency, cost, prompt version
--   claims.policy_status  outcome of the policy search step

-- ---------------------------------------------------------------------------
-- policy_findings: validated findings only (citation was retrieved, quote is
-- verbatim). Snapshot of the wording at analysis time, so later edits to a
-- policy document don't silently change what the adjuster was shown.
-- ---------------------------------------------------------------------------
create table public.policy_findings (
  id             uuid primary key default gen_random_uuid(),
  claim_id       uuid not null references public.claims (id) on delete cascade,
  citation       text not null,            -- e.g. 'CP-AUTO 7.2'
  section_title  text not null,
  quote          text not null,
  relevance      text not null,
  adjuster_check text not null,
  similarity     double precision not null check (similarity between -1 and 1),
  prompt_version text not null,
  created_at     timestamptz not null default now()
);

create index policy_findings_claim_id_idx on public.policy_findings (claim_id);

alter table public.claims
  add column policy_status text
    check (policy_status in ('ok', 'no_relevant_policy', 'needs_manual_review'));

-- ---------------------------------------------------------------------------
-- llm_calls: telemetry for every model call, including retries and embeddings.
-- Cost is estimated at write time from the prices configured in the backend
-- (OPENAI_PRICE_* env vars), so later price changes don't rewrite history.
-- ---------------------------------------------------------------------------
create table public.llm_calls (
  id             bigint generated always as identity primary key,
  claim_id       uuid references public.claims (id) on delete cascade,
  step           text not null check (step in ('extraction', 'policy_findings', 'embedding')),
  model          text not null,
  prompt_version text,                     -- null for embeddings
  tokens_in      integer not null default 0 check (tokens_in >= 0),
  tokens_out     integer not null default 0 check (tokens_out >= 0),
  latency_ms     integer not null default 0 check (latency_ms >= 0),
  cost_usd       numeric(12, 6) not null default 0 check (cost_usd >= 0),
  created_at     timestamptz not null default now()
);

create index llm_calls_claim_id_idx on public.llm_calls (claim_id);

-- Adjuster edits are stored as a NEW extraction row (model = 'human'), so the
-- AI's original draft is never overwritten. clock_timestamp() (not now(), which
-- is fixed for the whole transaction) keeps "latest extraction" well defined.
alter table public.extractions alter column created_at set default clock_timestamp();

-- ---------------------------------------------------------------------------
-- RLS: same model as 0500. Read-only for API roles, rows follow claim visibility.
-- ---------------------------------------------------------------------------
revoke all on public.policy_findings, public.llm_calls from anon, authenticated;
grant select on public.policy_findings, public.llm_calls to authenticated;

alter table public.policy_findings enable row level security;
alter table public.llm_calls       enable row level security;

create policy "policy_findings: follow claim visibility"
  on public.policy_findings for select to authenticated
  using (exists (select 1 from public.claims c where c.id = policy_findings.claim_id));

-- Cost data is operational: supervisors only.
create policy "llm_calls: supervisors read"
  on public.llm_calls for select to authenticated
  using ((select private.is_supervisor()));
