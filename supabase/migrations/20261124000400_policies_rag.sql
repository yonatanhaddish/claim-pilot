-- 0400: policy documents and their embedded chunks for RAG (Phase 5).
--
-- Embedding size: 1536 = default output of OpenAI text-embedding-3-small
-- (checked 2026-11-24). If OPENAI_EMBEDDING_MODEL changes to a model with a
-- different size, this column, its index and match_policy_chunks() must change
-- in a new migration, and all chunks must be re-embedded.

create table public.policies (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  version    text not null,
  source     text not null,                -- e.g. 'data/policies/standard_auto_v1.md'
  created_at timestamptz not null default now(),
  unique (name, version)
);

create table public.policy_chunks (
  id           uuid primary key default gen_random_uuid(),
  policy_id    uuid not null references public.policies (id) on delete cascade,
  section      text not null,              -- section id used in citations, e.g. '7.2'
  title        text not null,              -- e.g. 'Collision Coverage'
  content      text not null,
  content_hash text not null,              -- lets ingestion skip unchanged chunks
  embedding    extensions.vector(1536),
  created_at   timestamptz not null default now(),
  -- One row per section per policy: makes ingestion idempotent (upsert).
  unique (policy_id, section)
);

-- HNSW = approximate nearest-neighbour index. Fast at query time and works on
-- an empty table (unlike IVFFlat, which needs data first to build its lists).
-- vector_cosine_ops matches the <=> (cosine distance) operator used below.
create index policy_chunks_embedding_hnsw_idx
  on public.policy_chunks
  using hnsw (embedding extensions.vector_cosine_ops);

-- Vector search, called from the backend (or via supabase.rpc()).
-- similarity = 1 - cosine distance, so 1.0 = identical meaning, ~0 = unrelated.
-- ORDER BY uses the raw distance expression (not the alias) so Postgres can
-- use the HNSW index.
create function public.match_policy_chunks(
  query_embedding extensions.vector(1536),
  match_count     integer default 5,
  match_threshold double precision default 0
)
returns table (
  id         uuid,
  policy_id  uuid,
  section    text,
  title      text,
  content    text,
  similarity double precision
)
language sql
stable
set search_path = public, extensions
as $$
  select
    pc.id,
    pc.policy_id,
    pc.section,
    pc.title,
    pc.content,
    1 - (pc.embedding <=> query_embedding) as similarity
  from public.policy_chunks pc
  where pc.embedding is not null
    and 1 - (pc.embedding <=> query_embedding) > match_threshold
  order by pc.embedding <=> query_embedding
  limit least(greatest(match_count, 1), 50);
$$;
