"""Load policy documents into the database: parse → chunk by section → embed → upsert.

One chunk = one numbered section ("Section 7.2 Collision or Upset Coverage"). Policy
wording is already organised into self-contained sections, and a section number is
exactly what a citation needs. Cutting by token count would split a coverage
clause in half and lose its section id.

Idempotent: each chunk stores a hash of (embedding model + embedded text).
Re-running ingestion skips unchanged sections (no API cost), re-embeds changed
ones, and deletes sections that were removed from the document. Changing
OPENAI_EMBEDDING_MODEL changes every hash, so everything is re-embedded.

The caller owns the transaction: nothing is committed here.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import psycopg

from app.llm.embeddings import Embedder

POLICIES_DIR = Path(__file__).resolve().parents[3] / "data" / "policies"

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
_SECTION_HEADING = re.compile(r"^## Section (\S+)\s+(.+?)\s*$", re.MULTILINE)


class PolicyFormatError(ValueError):
    """A policy document doesn't follow the format in data/policies/README.md."""


@dataclass(frozen=True)
class Section:
    section: str  # "7.2"
    title: str  # "Collision or Upset Coverage"
    content: str  # the section body

    def embedding_text(self, doc_title: str) -> str:
        """What gets embedded: the headings add meaning the body may not repeat."""
        return f"{doc_title}\nSection {self.section} {self.title}\n{self.content}"


@dataclass(frozen=True)
class PolicyDocument:
    name: str  # "CP-AUTO", used in citations
    version: str
    title: str
    source: str  # path relative to the repo, e.g. data/policies/cp_standard_auto_v1.md
    sections: list[Section]


def parse_document(text: str, source: str) -> PolicyDocument:
    text = text.replace("\r\n", "\n")  # files edited on Windows
    match = _FRONT_MATTER.match(text)
    if not match:
        raise PolicyFormatError(f"{source}: missing --- front matter ---")
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key, sep, value = line.partition(":")
        if sep:
            meta[key.strip()] = value.strip()
    missing = [k for k in ("name", "version", "title") if not meta.get(k)]
    if missing:
        raise PolicyFormatError(f"{source}: front matter is missing {', '.join(missing)}")

    body = text[match.end() :]
    headings = list(_SECTION_HEADING.finditer(body))
    if not headings:
        raise PolicyFormatError(f"{source}: no '## Section <id> <title>' headings")
    sections = []
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(body)
        content = " ".join(body[heading.end() : end].split())  # collapse line wraps
        if not content:
            raise PolicyFormatError(f"{source}: section {heading.group(1)} is empty")
        sections.append(Section(heading.group(1), heading.group(2), content))

    ids = [s.section for s in sections]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise PolicyFormatError(f"{source}: duplicate section ids {duplicates}")
    return PolicyDocument(meta["name"], meta["version"], meta["title"], source, sections)


def load_documents(directory: Path = POLICIES_DIR) -> list[PolicyDocument]:
    """Every *.md in the folder except README.md, sorted for stable order."""
    repo_root = directory.resolve().parents[1]
    docs = []
    for path in sorted(directory.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        try:
            source = path.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            source = path.name
        docs.append(parse_document(path.read_text(encoding="utf-8"), source))
    names = [d.name for d in docs]
    if len(set(names)) != len(names):
        raise PolicyFormatError(f"Two documents share a name: {names}")
    return docs


def content_hash(model: str, text: str) -> str:
    return hashlib.sha256(f"{model}\n{text}".encode()).hexdigest()


def to_pgvector(vector: list[float]) -> str:
    """pgvector's text format '[0.1,0.2,...]', so no extra Python package is needed."""
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


@dataclass
class IngestStats:
    documents: int = 0
    sections: int = 0
    embedded: int = 0  # new or changed → sent to the embedding API
    unchanged: int = 0  # hash matched → skipped, no cost
    deleted: int = 0  # removed from the document → deleted from the DB
    tokens: int = 0


def ingest_documents(
    conn: psycopg.Connection, docs: list[PolicyDocument], embedder: Embedder
) -> IngestStats:
    stats = IngestStats(documents=len(docs))
    for doc in docs:
        row = conn.execute(
            """
            insert into public.policies (name, version, source)
            values (%s, %s, %s)
            on conflict (name, version) do update set source = excluded.source
            returning id
            """,
            (doc.name, doc.version, doc.source),
        ).fetchone()
        assert row is not None
        policy_id = row[0]

        existing = dict(
            conn.execute(
                "select section, content_hash from public.policy_chunks where policy_id = %s",
                (policy_id,),
            ).fetchall()
        )

        texts = {s.section: s.embedding_text(doc.title) for s in doc.sections}
        hashes = {sid: content_hash(embedder.model, text) for sid, text in texts.items()}
        changed = [s for s in doc.sections if existing.get(s.section) != hashes[s.section]]
        stats.sections += len(doc.sections)
        stats.unchanged += len(doc.sections) - len(changed)

        if changed:
            vectors, usage = embedder.embed([texts[s.section] for s in changed])
            stats.embedded += len(changed)
            stats.tokens += usage.tokens
            for section, vector in zip(changed, vectors, strict=True):
                conn.execute(
                    """
                    insert into public.policy_chunks
                      (policy_id, section, title, content, content_hash, embedding)
                    values (%s, %s, %s, %s, %s, %s::extensions.vector)
                    on conflict (policy_id, section) do update set
                      title = excluded.title,
                      content = excluded.content,
                      content_hash = excluded.content_hash,
                      embedding = excluded.embedding
                    """,
                    (
                        policy_id,
                        section.section,
                        section.title,
                        section.content,
                        hashes[section.section],
                        to_pgvector(vector),
                    ),
                )

        removed = sorted(set(existing) - set(texts))
        if removed:
            conn.execute(
                "delete from public.policy_chunks where policy_id = %s and section = any(%s)",
                (policy_id, removed),
            )
            stats.deleted += len(removed)
    return stats
