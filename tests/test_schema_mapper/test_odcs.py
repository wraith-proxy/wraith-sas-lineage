"""Tests for ODCS contract generation."""

from pathlib import Path

import yaml

from sas_lineage.schema_mapper.odcs import generate_contract

_TABLE = {
    "id": "tbl_aabbccddeeff",
    "name": "ALL_EMP",
    "libref": "SALESODS",
    "engine": "BASE",
    "path": "/data/ods",
    "layer": "ODS",
    "is_remote": False,
}
_COLUMNS = [
    {
        "id": "col_aabbccddeeff",
        "table_id": "tbl_aabbccddeeff",
        "name": "ORDER_AMT",
        "data_type": "NUM",
        "nullable": True,
        "layer": "ODS",
    }
]
_JOB = {
    "id": "job_aabb",
    "name": "SALES_LOAD",
    "frequency": "daily",
    "frequency_evidence": ["name_token:daily"],
    "owner": "Alice",
    "domain": "sales",
}
_QUALITY_RULES = [
    {
        "id": "qr_aabb",
        "job_id": "job_aabb",
        "rule_name": "NON_NEGATIVE",
        "rule_definition": "ORDER_AMT >= 0",
        "applies_to_column_id": "col_aabbccddeeff",
    }
]


def test_contract_created(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    assert out.exists()


def test_contract_is_valid_yaml(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    assert parsed["name"] == "ALL_EMP"


def test_contract_has_schema(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    assert "schema" in parsed
    assert parsed["schema"]["layer"] == "ODS"


def test_contract_has_columns(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    cols = parsed["schema"]["columns"]
    assert len(cols) == 1
    assert cols[0]["name"] == "ORDER_AMT"


def test_contract_has_quality_rules(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    assert len(parsed["quality"]) == 1
    assert parsed["quality"][0]["name"] == "NON_NEGATIVE"


def test_contract_owner_and_domain(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    assert parsed["owner"] == "Alice"
    assert parsed["domain"] == "sales"


def test_contract_freshness(tmp_path: Path):
    out = generate_contract(
        _TABLE, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    parsed = yaml.safe_load(out.read_text())
    assert parsed["freshness"]["frequency"] == "daily"


def test_contract_no_job(tmp_path: Path):
    out = generate_contract(_TABLE, _COLUMNS, None, [], [], tmp_path)
    parsed = yaml.safe_load(out.read_text())
    assert parsed["owner"] is None


def test_contract_file_is_named_by_physical_table(tmp_path: Path):
    # `.` cannot occur in a SAS name, so LIB_A.B_C and LIB.A_B_C differ.
    table = {**_TABLE, "libref": "salesods"}
    out = generate_contract(
        table, _COLUMNS, _JOB, _QUALITY_RULES, [], tmp_path
    )
    assert out.name == "SALESODS.ALL_EMP.yml"


def _flag(ref_id: str, reason: str = "macro_unresolved") -> dict:
    return {"ref_id": ref_id, "reason": reason, "context": "", "snippet": ""}


def test_flags_route_by_exact_typed_ref(tmp_path: Path):
    flags = [
        _flag("column:col_aabbccddeeff", "macro_unresolved"),
        _flag("column:col_aabbccddeeff00", "multi_source"),
        _flag("table:tbl_aabbccddeeff", "libref_alias"),
        _flag("table:tbl_aabbccddeeff00", "libref_alias"),
        _flag("job:col_aabbccddeeff", "job_name_mismatch"),
    ]
    out = generate_contract(_TABLE, _COLUMNS, _JOB, [], flags, tmp_path)
    contract = yaml.safe_load(out.read_text())

    (col,) = contract["schema"]["columns"]
    assert col["flags"] == ["macro_unresolved"]
    assert {f["ref_id"] for f in contract["lineageFlags"]} == {
        "column:col_aabbccddeeff",
        "table:tbl_aabbccddeeff",
    }
