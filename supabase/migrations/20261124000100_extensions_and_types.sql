-- 0100: extensions, schemas and enum types.
--
-- pgvector adds the `vector` column type and the distance operators used for
-- RAG. Supabase recommends installing extensions into the `extensions` schema
-- rather than `public`.
create extension if not exists vector with schema extensions;

-- `private` holds helper functions that RLS policies call. It is not exposed
-- through the Supabase REST API, so clients can't call these directly.
create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

-- Enums make invalid values impossible at the database level.
create type public.user_role as enum ('adjuster', 'supervisor');
create type public.claim_channel as enum ('web', 'voice');
create type public.claim_status as enum (
  'new',
  'analyzed',
  'needs_manual_review',
  'in_review',
  'approved'
);
