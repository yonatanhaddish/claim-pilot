"""Migration runner logic that needs no database."""

from pathlib import Path

import pytest

from app.migrations import MIGRATIONS_DIR, discover


def test_real_migrations_are_discovered_in_order() -> None:
    migrations = discover(MIGRATIONS_DIR)
    assert len(migrations) >= 5
    versions = [m.version for m in migrations]
    assert versions == sorted(versions)
    assert migrations[0].name == "extensions_and_types"


def test_discover_sorts_by_version(tmp_path: Path) -> None:
    (tmp_path / "20260102000000_second.sql").write_text("select 2;")
    (tmp_path / "20260101000000_first.sql").write_text("select 1;")
    assert [m.name for m in discover(tmp_path)] == ["first", "second"]


def test_discover_rejects_bad_filename(tmp_path: Path) -> None:
    (tmp_path / "add_tables.sql").write_text("select 1;")
    with pytest.raises(ValueError, match="Bad migration filename"):
        discover(tmp_path)


def test_discover_rejects_duplicate_versions(tmp_path: Path) -> None:
    (tmp_path / "20260101000000_a.sql").write_text("select 1;")
    (tmp_path / "20260101000000_b.sql").write_text("select 1;")
    with pytest.raises(ValueError, match="same version"):
        discover(tmp_path)


def test_embedding_dimension_is_consistent() -> None:
    """Column, and search-function argument must agree on vector size."""
    sql = (MIGRATIONS_DIR / "20261124000400_policies_rag.sql").read_text()
    assert sql.count("vector(1536)") == 2
