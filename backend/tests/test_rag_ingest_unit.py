"""Parsing and chunking of policy documents (no DB, no API)."""

import pytest

from app.rag.ingest import (
    PolicyFormatError,
    content_hash,
    load_documents,
    parse_document,
    to_pgvector,
)

DOC = """---
name: TEST-POL
version: 1
title: Test Policy
---
# Heading and disclaimer (not indexed)

## Section 1.1 First Section
Line one
wrapped here.

## Section 7.2 Collision Coverage
Pays for collision damage.
"""


def test_parse_splits_by_section_heading() -> None:
    doc = parse_document(DOC, "x.md")
    assert (doc.name, doc.version, doc.title) == ("TEST-POL", "1", "Test Policy")
    assert [(s.section, s.title) for s in doc.sections] == [
        ("1.1", "First Section"),
        ("7.2", "Collision Coverage"),
    ]
    assert doc.sections[0].content == "Line one wrapped here."  # line wraps collapsed
    assert "disclaimer" not in " ".join(s.content for s in doc.sections)


def test_parse_handles_windows_line_endings() -> None:
    doc = parse_document(DOC.replace("\n", "\r\n"), "x.md")
    assert len(doc.sections) == 2


def test_embedding_text_includes_headings() -> None:
    section = parse_document(DOC, "x.md").sections[1]
    text = section.embedding_text("Test Policy")
    assert "Section 7.2 Collision Coverage" in text and "Pays for collision" in text


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("## Section 1 A\ntext", "front matter"),
        ("---\nname: X\n---\n## Section 1 A\ntext", "version, title"),
        ("---\nname: X\nversion: 1\ntitle: T\n---\nno sections", "no '## Section"),
        ("---\nname: X\nversion: 1\ntitle: T\n---\n## Section 1 A\n\n## Section 2 B\nx", "empty"),
        (
            "---\nname: X\nversion: 1\ntitle: T\n---\n## Section 1 A\nx\n## Section 1 B\ny",
            "duplicate",
        ),
    ],
)
def test_parse_rejects_bad_documents(text: str, message: str) -> None:
    with pytest.raises(PolicyFormatError, match=message):
        parse_document(text, "bad.md")


def test_real_policy_documents_parse() -> None:
    docs = {d.name: d for d in load_documents()}
    assert set(docs) == {"CP-AUTO", "CP-END", "CP-GUIDE"}
    auto = {s.section: s for s in docs["CP-AUTO"].sections}
    assert auto["7.2"].title == "Collision or Upset Coverage"
    assert "rear-end" in auto["7.2"].content
    assert all(d.source.startswith("data/policies/") for d in docs.values())


def test_content_hash_changes_with_text_and_model() -> None:
    base = content_hash("m1", "text")
    assert base == content_hash("m1", "text")
    assert base != content_hash("m1", "text!")
    assert base != content_hash("m2", "text")  # switching models re-embeds everything


def test_to_pgvector_format() -> None:
    assert to_pgvector([0.5, -1, 1e-5]) == "[0.5,-1.0,1e-05]"
