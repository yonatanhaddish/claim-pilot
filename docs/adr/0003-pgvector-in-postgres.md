# ADR 0003: Policy search uses pgvector in the same Postgres database

- **Status:** accepted
- **Date:** 2026-11-24 (Phases 2 and 5)

## Context
The review screen shows the policy wording relevant to each claim, so the app needs semantic search over policy documents. The corpus is small (3 synthetic documents, 32 sections) and changes rarely. The app already uses Supabase Postgres for claims, users and the audit log.

## Decision
Store section embeddings (`text-embedding-3-small`, 1536 dimensions) in a `policy_chunks` table with **pgvector** and an HNSW cosine index, and search with a SQL function (`match_policy_chunks`: top-k plus a similarity threshold). Chunks are whole numbered sections, so a clause is never cut in half and every chunk carries the id a citation needs. Ingest is idempotent (a hash of model plus text).

## Alternatives considered
- **A dedicated vector database** (Pinecone, Weaviate, Qdrant): built for scale we don't have, and it adds another service, another key, another bill and another place for data to live.
- **No vector search, keyword search only:** misses paraphrases ("rear-ended" vs "collision").
- **Embeddings in application memory:** fine for evals (see below), but the app would rebuild the index on every cold start.

## Consequences
- Easier: one database, one backup, one set of access rules (RLS); policy search can join with claim data if ever needed; the free tier is enough.
- Easier testing: the evals use an in-memory index (`app/rag/memory_index.py`) that mirrors `match_policy_chunks` exactly (same chunks, top-k, threshold), so CI needs no database.
- Harder: Postgres isn't tuned for millions of vectors. At that scale, revisit (pgvector still scales well into the millions with HNSW).
- Watch: the similarity threshold (0.3) was tuned on real embeddings; out-of-scope claims (a stolen laptop, a flooded basement) still scored above it in the evals. A pre-search "is this an auto loss?" check is a known follow-up.
