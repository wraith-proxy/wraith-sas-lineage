"""Tests for ODCS contract generation."""

from pathlib import Path

import pytest
import yaml

from sas_lineage.schema_mapper.odcs import Written, write_contracts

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


def _write(tmp_path: Path, table: dict = _TABLE, **data) -> Written:
    data = {"tables": [table], "columns": _COLUMNS, "jobs": [_JOB], **data}
    return write_contracts(data, tmp_path)


def test_contract_created(tmp_path: Path):
    (out,) = _write(tmp_path, quality_rules=_QUALITY_RULES).paths
    assert out.exists()


def test_contract_is_valid_yaml(tmp_path: Path):
    (out,) = _write(tmp_path, quality_rules=_QUALITY_RULES).paths
    parsed = yaml.safe_load(out.read_text())
    assert parsed["name"] == "SALESODS.ALL_EMP"


def test_contract_file_is_named_by_physical_table(tmp_path: Path):
    # `.` cannot occur in a SAS name, so LIB_A.B_C and LIB.A_B_C differ.
    table = {**_TABLE, "libref": "salesods"}
    (out,) = _write(tmp_path, table).paths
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
    written = _write(tmp_path, flags=flags)

    assert written.unplaced_flags == [flags[1], flags[3], flags[4]]


_OTHER_JOB = {
    **_JOB,
    "id": "job_ccdd",
    "name": "OTHER_LOAD",
    "owner": "Bob",
    "domain": "stock",
}
_TABLE_RULE = {
    "id": "qr_ccdd",
    "job_id": "job_aabb",
    "rule_name": "ONE_PER_ORDER",
    "rule_definition": "one row per order",
    "applies_to_column_id": None,
}
_TABLE_EDGE = {
    "id": "tl_aabb",
    "source_table_id": "tbl_source",
    "target_table_id": "tbl_aabbccddeeff",
    "job_id": "job_aabb",
    "step_name": "USER_1",
    "transform_type": "User Written",
}
_HOP = {
    "id": "lc_aabb",
    "hop_id": "hop_aabb",
    "mart_column_id": "col_aabbccddeeff",
    "source_column_id": "col_source",
    "job_id": "job_ccdd",
}


@pytest.mark.parametrize(
    "written_by",
    [
        {"jobs": [{**_JOB, "outputs": ["tbl_aabbccddeeff"]}]},
        {"table_lineage": [_TABLE_EDGE]},
    ],
    ids=["outputs", "table_lineage"],
)
def test_a_table_with_no_column_lineage_gets_its_jobs_facts(
    tmp_path: Path, written_by: dict
):
    written = _write(tmp_path, quality_rules=[_TABLE_RULE], **written_by)

    contract = yaml.safe_load(written.paths[0].read_text())
    (table,) = contract["schema"]
    assert contract["team"] == {"name": "Alice"}
    assert contract["domain"] == "sales"
    assert [q["name"] for q in table["quality"]] == ["ONE_PER_ORDER"]
    assert {
        "property": "inferredFrequency",
        "value": {"frequency": "daily", "evidence": ["name_token:daily"]},
    } in table["customProperties"]
    assert written.unplaced_rules == []


def test_the_job_with_column_lineage_owns_the_table(tmp_path: Path):
    written = _write(
        tmp_path,
        jobs=[{**_JOB, "outputs": ["tbl_aabbccddeeff"]}, _OTHER_JOB],
        tables=[_TABLE, {**_TABLE, "id": "tbl_source", "name": "RAW_EMP"}],
        columns=[
            *_COLUMNS,
            {**_COLUMNS[0], "id": "col_source", "table_id": "tbl_source"},
        ],
        lineage_chain=[_HOP],
        table_lineage=[_TABLE_EDGE],
        quality_rules=[_TABLE_RULE],
    )

    contract = yaml.safe_load(written.paths[0].read_text())
    (table,) = contract["schema"]
    assert contract["team"] == {"name": "Bob"}
    assert contract["domain"] == "stock"
    # The other writer still brings its rules.
    assert [q["name"] for q in table["quality"]] == ["ONE_PER_ORDER"]


def test_a_job_flag_reaches_a_table_known_only_from_its_outputs(
    tmp_path: Path,
):
    flags = [_flag("job:job_aabb", "job_name_mismatch")]
    written = _write(
        tmp_path,
        jobs=[{**_JOB, "outputs": ["tbl_aabbccddeeff"]}],
        flags=flags,
    )

    contract = yaml.safe_load(written.paths[0].read_text())
    (table,) = contract["schema"]
    assert {
        "property": "lineageFlags",
        "value": [{**flags[0], "jobRef": "job:job_aabb"}],
    } in table["customProperties"]
    assert written.unplaced_flags == []
