"""Tests for the Turso/SQLite loader."""

import json
from pathlib import Path

import pytest

from sas_lineage.schema_mapper.loader import ProvenanceLoader

_MINIMAL_PROVENANCE = {
    "meta": {
        "generated_at": "2026-06-20T00:00:00Z",
        "parser_version": "0.0.1",
        "estate": "test",
        "job_count": 1,
        "flow_count": 1,
    },
    "tables": [
        {
            "id": "tbl_aabbccddeeff",
            "name": "ALL_EMP",
            "libref": "SALESODS",
            "engine": "BASE",
            "path": "/data/ods",
            "layer": "ODS",
            "is_remote": False,
        }
    ],
    "columns": [
        {
            "id": "col_aabbccddeeff",
            "table_id": "tbl_aabbccddeeff",
            "name": "ORDER_AMT",
            "layer": "ODS",
            "data_type": "NUM",
            "nullable": True,
        }
    ],
    "jobs": [
        {
            "id": "job_aabbccddeeff",
            "name": "SALES_ODS_LOAD_DAILY",
            "flow_id": "flow_001",
            "frequency": "daily",
            "frequency_evidence": ["name_token:daily"],
            "owner": None,
            "domain": None,
        }
    ],
    "lineage_chain": [],
    "quality_rules": [],
    "flags": [],
    "reconciliation": {
        "excel_supplied": False,
        "matches": 0,
        "mismatches": [],
        "parser_only": [],
        "excel_only": [],
    },
}


@pytest.fixture()
def provenance_file(tmp_path: Path) -> Path:
    p = tmp_path / "provenance.json"
    p.write_text(json.dumps(_MINIMAL_PROVENANCE))
    return p


def test_loader_creates_tables(tmp_path: Path, provenance_file: Path):
    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.close()
    assert db.exists()


def test_loader_table_count(tmp_path: Path, provenance_file: Path):
    import sqlite3

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.close()

    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
    conn.close()
    assert count == 1


def test_loader_column_count(tmp_path: Path, provenance_file: Path):
    import sqlite3

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.close()

    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM columns").fetchone()[0]
    conn.close()
    assert count == 1


def test_loader_idempotent(tmp_path: Path, provenance_file: Path):
    import sqlite3

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.load(provenance_file)
    loader.close()

    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM tables").fetchone()[0]
    conn.close()
    assert count == 1


def test_loader_tolerates_pre_migration_provenance(
    tmp_path: Path, provenance_file: Path
):
    """_MINIMAL_PROVENANCE has no meta_id/is_intermediate/table_lineage."""
    import sqlite3

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.close()

    conn = sqlite3.connect(db)
    row = conn.execute(
        "SELECT meta_id, is_intermediate FROM tables"
    ).fetchone()
    conn.close()
    assert row == (None, 0)


def test_loader_table_lineage_round_trip(tmp_path: Path):
    import sqlite3

    data = dict(_MINIMAL_PROVENANCE)
    data["tables"] = [
        dict(
            _MINIMAL_PROVENANCE["tables"][0],
            meta_id="A5CGXK2Q.BE0001XY",
            is_intermediate=True,
        ),
        dict(
            _MINIMAL_PROVENANCE["tables"][0],
            id="tbl_112233445566",
            name="SALES_MART",
        ),
    ]
    data["table_lineage"] = [
        {
            "id": "tl_aabbccddeeff",
            "source_table_id": "tbl_aabbccddeeff",
            "target_table_id": "tbl_112233445566",
            "job_id": "job_aabbccddeeff",
            "step_name": "Load SALES_MART",
            "transform_type": "Table Loader",
            "evidence": "metadata_macro",
        }
    ]
    p = tmp_path / "provenance.json"
    p.write_text(json.dumps(data))

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(p)
    loader.close()

    conn = sqlite3.connect(db)
    tl = conn.execute(
        "SELECT source_table_id, target_table_id, evidence FROM table_lineage"
    ).fetchone()
    meta = conn.execute(
        "SELECT meta_id, is_intermediate FROM tables WHERE id = ?",
        ("tbl_aabbccddeeff",),
    ).fetchone()
    conn.close()
    assert tl == ("tbl_aabbccddeeff", "tbl_112233445566", "metadata_macro")
    assert meta == ("A5CGXK2Q.BE0001XY", 1)


def test_gaps_round_trip(tmp_path: Path):
    import sqlite3

    gap = {
        "id": "gap_aabbccddeeff",
        "job_id": "job_aabbccddeeff",
        "step_name": "macro_mystery",
        "table_id": "tbl_aabbccddeeff",
        "column_id": "col_aabbccddeeff",
        "reason": "macro_not_supplied",
        "context": "the code of %mystery was not supplied",
        "macro": "mystery",
        "location": {
            "kind": "file",
            "path": "J.sas",
            "start_line": 4,
            "end_line": 4,
        },
        "source_table_ids": ["tbl_aabbccddeeff"],
    }
    of_table = gap | {
        "id": "gap_112233445566",
        "column_id": None,
        "macro": None,
        "reason": "job_not_supplied",
        "location": None,
        "source_table_ids": [],
    }
    made = _MINIMAL_PROVENANCE["columns"][0] | {
        "generated_in": ["job_aabbccddeeff"]
    }
    db = tmp_path / "test.db"
    _load(
        db,
        _MINIMAL_PROVENANCE | {"gaps": [gap, of_table], "columns": [made]},
    )

    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM gaps")}
    generated = conn.execute("SELECT generated_in FROM columns").fetchone()[0]
    conn.close()
    whole, bare = rows["gap_aabbccddeeff"], rows["gap_112233445566"]
    assert whole["macro"] == "mystery"
    assert json.loads(whole["location"]) == gap["location"]
    assert json.loads(whole["source_table_ids"]) == ["tbl_aabbccddeeff"]
    assert (bare["column_id"], bare["macro"], bare["location"]) == (
        *(None, None, None),
    )
    assert json.loads(bare["source_table_ids"]) == []
    assert json.loads(generated) == ["job_aabbccddeeff"]


def test_loader_job_frequency(tmp_path: Path, provenance_file: Path):
    import sqlite3

    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(provenance_file)
    loader.close()

    conn = sqlite3.connect(db)
    row = conn.execute("SELECT frequency FROM jobs").fetchone()
    conn.close()
    assert row[0] == "daily"


def _load(db: Path, data: dict, ddl: Path | None = None) -> None:
    loader = (
        ProvenanceLoader(db, ddl_path=ddl) if ddl else (ProvenanceLoader(db))
    )
    loader.connect()
    loader.load(data)
    loader.close()


def _count(db: Path, table: str) -> int:
    import sqlite3

    conn = sqlite3.connect(db)
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


def test_loading_twice_leaves_no_orphan_rows(tmp_path: Path):
    db = tmp_path / "test.db"
    _load(db, _MINIMAL_PROVENANCE)
    smaller = dict(_MINIMAL_PROVENANCE, tables=[], columns=[], jobs=[])
    _load(db, smaller)
    assert _count(db, "tables") == 0
    assert _count(db, "columns") == 0
    assert _count(db, "jobs") == 0


def test_load_replaces_a_stale_schema(tmp_path: Path):
    import sqlite3

    db = tmp_path / "test.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE tables (id TEXT, junk TEXT)")
    conn.commit()
    conn.close()

    _load(db, _MINIMAL_PROVENANCE)
    assert _count(db, "tables") == 1


def test_missing_ddl_is_an_error(tmp_path: Path):
    db = tmp_path / "test.db"
    loader = ProvenanceLoader(db, ddl_path=tmp_path / "nope.sql")
    with pytest.raises(FileNotFoundError):
        loader.connect()
    assert not db.exists()


def test_failed_load_keeps_the_previous_database(tmp_path: Path):
    db = tmp_path / "test.db"
    _load(db, _MINIMAL_PROVENANCE)
    bad_job = dict(_MINIMAL_PROVENANCE["jobs"][0], frequency="hourly")
    loader = ProvenanceLoader(db)
    loader.connect()
    with pytest.raises(Exception):
        loader.load(dict(_MINIMAL_PROVENANCE, jobs=[bad_job]))
    assert _count(db, "jobs") == 1


def test_loader_persists_libref_aliases_and_path_resolved(tmp_path: Path):
    import sqlite3

    t = _MINIMAL_PROVENANCE["tables"][0]
    data = dict(_MINIMAL_PROVENANCE)
    data["tables"] = [
        dict(t, path_resolved="/data/ods"),
        dict(
            t, id="tbl_112233445566", libref="ALT", path_resolved="/data/ods"
        ),
    ]
    data["libref_aliases"] = [
        {
            "table_id_a": "tbl_aabbccddeeff",
            "table_id_b": "tbl_112233445566",
            "path": "/data/ods",
        }
    ]
    p = tmp_path / "provenance.json"
    p.write_text(json.dumps(data))
    loader = ProvenanceLoader(tmp_path / "t.db")
    loader.connect()
    loader.load(p)
    loader.close()
    conn = sqlite3.connect(tmp_path / "t.db")
    alias = conn.execute("SELECT * FROM libref_aliases").fetchone()
    resolved = conn.execute(
        "SELECT path_resolved FROM tables WHERE id = 'tbl_aabbccddeeff'"
    ).fetchone()
    conn.close()
    assert alias == ("tbl_aabbccddeeff", "tbl_112233445566", "/data/ods")
    assert resolved == ("/data/ods",)
