"""--flow-inventory TableName/Usage rows fill and check job tables (#124)."""

from sas_lineage.flag_refs import job_ref, table_ref
from sas_lineage.ids import table_id
from tests.test_parser.test_flow_inventory import (
    _BUS,
    _INVENTORY,
    _by_name,
    _ok,
    _small,
)


def _flags(data, reason):
    return [f for f in data["flags"] if f["reason"] == reason]


def test_flat_file_rows_are_neither_flagged_nor_diffed(tmp_path):
    data, _ = _small(tmp_path, [["F1", "GHOST", "file.some_feed", "Input"]])
    assert _flags(data, "unresolved_libref") == []


def test_a_job_with_no_code_takes_its_tables_from_the_rows(tmp_path):
    data, _ = _small(
        tmp_path,
        [
            ["F1", "GHOST", "src.a", "Input"],
            ["F1", "GHOST", "Out.B", "Output"],
            ["F1", "GHOST", "mid.c", "Input&Output"],
        ],
    )
    ghost = _by_name(data)["GHOST"]
    assert set(ghost["inputs"]) == {
        table_id("SRC", "A"),
        table_id("MID", "C"),
    }
    assert set(ghost["outputs"]) == {
        table_id("OUT", "B"),
        table_id("MID", "C"),
    }


def test_a_qualified_row_with_no_libname_in_scope_is_flagged(tmp_path):
    data, _ = _small(tmp_path, [["F1", "GHOST", "nowhere.a", "Input"]])
    flagged = {f["ref_id"] for f in _flags(data, "unresolved_libref")}
    assert flagged == {table_ref(table_id("NOWHERE", "A"))}


def test_a_bare_table_name_is_flagged_per_row_and_never_minted(tmp_path):
    data, _ = _small(
        tmp_path,
        [
            ["F1", "GHOST", "LONELY", "Input"],
            ["F1", "GHOST", "ALONE", "Output"],
        ],
    )
    assert _flags(data, "unresolved_libref") == []
    (flag,) = _flags(data, "inventory_row_skipped")
    assert flag["ref_id"] == job_ref(_by_name(data)["GHOST"]["id"])
    assert "LONELY" in flag["context"] and "ALONE" in flag["context"]
    assert _by_name(data)["GHOST"]["inputs"] == []
    assert {"LONELY", "ALONE"}.isdisjoint(t["name"] for t in data["tables"])


def test_the_bus_inventory_rows_resolve_against_the_bus_libnames(tmp_path):
    inv = str(_INVENTORY / "flow_inventory.csv")
    data, _ = _ok(tmp_path, "--flow-inventory", inv)
    (tmp_path / "b").mkdir()
    base, _ = _ok(tmp_path / "b")
    assert _flags(data, "unresolved_libref") == _flags(
        base, "unresolved_libref"
    )


def _coded(tmp_path, rows):
    code = tmp_path / "code"
    code.mkdir()
    (code / "JOB_A.sas").write_text(
        "proc sql;\n"
        "create table out.x as select a from src.y;\n"
        "create table out.w as select a from src.y;\n"
        "quit;\n"
    )
    inv = tmp_path / "inv.csv"
    inv.write_text(
        "FlowName,JobName,TableName,Usage\n"
        + "".join(f"F1,JOB_A,{t},{u}\n" for t, u in rows)
    )
    return _ok(
        tmp_path,
        "--flow-inventory",
        str(inv),
        code=code,
        logs=tmp_path,
    )


def test_inventory_and_parsed_tables_are_diffed_per_job(tmp_path):
    data, report = _coded(
        tmp_path,
        [
            ("src.y", "Input"),
            ("out.x", "Output"),
            ("out.z", "Output"),
        ],
    )
    diff = data["reconciliation"]["inventory_tables"]
    assert diff == {
        "matches": 2,
        "inventory_only": ["JOB_A: output OUT.Z"],
        "parser_only": ["JOB_A: output OUT.W"],
    }
    assert report["reconciliation"]["inventory_tables"] == {
        "matches": 2,
        "inventory_only": 1,
        "parser_only": 1,
    }


def test_a_job_with_no_code_is_not_diffed(tmp_path):
    data, _ = _small(tmp_path, [["F1", "GHOST", "src.a", "Input"]])
    diff = data["reconciliation"]["inventory_tables"]
    assert diff == {"matches": 0, "inventory_only": [], "parser_only": []}


def test_without_an_inventory_reconciliation_is_unchanged(tmp_path):
    data, report = _ok(tmp_path)
    assert "inventory_tables" not in data["reconciliation"]
    assert "inventory_tables" not in report["reconciliation"]


def test_an_excel_mapping_does_not_drop_the_inventory_diff(tmp_path):
    inv = str(_INVENTORY / "flow_inventory.csv")
    data, _ = _ok(
        tmp_path,
        "--flow-inventory",
        inv,
        "--excel",
        str(_BUS / "bus_mapping_spec.xlsx"),
    )
    assert data["reconciliation"]["excel_supplied"] is True
    assert "inventory_tables" in data["reconciliation"]


def test_bus_inventory_matches_the_parsed_bus_tables(tmp_path):
    inv = str(_INVENTORY / "flow_inventory.csv")
    data, _ = _ok(tmp_path, "--flow-inventory", inv)
    diff = data["reconciliation"]["inventory_tables"]
    assert diff["matches"] > 0
    assert diff["inventory_only"] == []
    assert diff["parser_only"] == []


def test_the_bus_job_with_no_code_gets_its_tables_from_the_inventory(
    tmp_path,
):
    inv = str(_INVENTORY / "flow_inventory.csv")
    data, _ = _ok(tmp_path, "--flow-inventory", inv)
    job = _by_name(data)["MART_DIM_DAY_TYPE"]
    ids = {t["name"]: t["id"] for t in data["tables"]}
    assert job["inputs"] == [ids["DIM_DATE"]]
    assert job["outputs"] == [ids["DIM_DAY_TYPE"]]
    assert _flags(data, "unresolved_libref") == []


def test_a_path_is_skipped_and_flagged_not_minted(tmp_path):
    data, _ = _small(tmp_path, [["F1", "GHOST", "/data/in/file.csv", "Input"]])
    (flag,) = _flags(data, "inventory_row_skipped")
    assert "/data/in/file.csv" in flag["context"]
    assert "not a SAS name" in flag["context"]
    assert _flags(data, "unresolved_libref") == []
    assert _by_name(data)["GHOST"]["inputs"] == []
    assert not [t for t in data["tables"] if "FILE.CSV" in t["name"]]


def test_a_libref_over_eight_characters_is_skipped(tmp_path):
    data, _ = _small(tmp_path, [["F1", "GHOST", "toolonglib.a", "Input"]])
    assert len(_flags(data, "inventory_row_skipped")) == 1
    assert _by_name(data)["GHOST"]["inputs"] == []


def test_a_blank_or_unknown_usage_is_flagged_not_dropped(tmp_path):
    data, _ = _small(
        tmp_path,
        [
            ["F1", "GHOST", "src.a", ""],
            ["F1", "GHOST", "src.b", "Sideways"],
        ],
    )
    (flag,) = _flags(data, "inventory_row_skipped")
    assert "src.a" in flag["context"] and "src.b" in flag["context"]
    assert "usage" in flag["context"]


def test_work_rows_are_not_compared_on_either_side(tmp_path):
    data, _ = _coded(
        tmp_path,
        [
            ("src.y", "Input"),
            ("out.x", "Output"),
            ("out.w", "Output"),
            ("work.t", "Output"),
        ],
    )
    diff = data["reconciliation"]["inventory_tables"]
    assert diff["inventory_only"] == []


def test_a_code_job_listed_with_flow_rows_only_is_still_diffed(tmp_path):
    data, _ = _coded(tmp_path, [("", "")])
    diff = data["reconciliation"]["inventory_tables"]
    assert diff["matches"] == 0
    assert "JOB_A: input SRC.Y" in diff["parser_only"]
