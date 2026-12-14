"""Tests for the Excel reconciler (many workbooks, keyed by job)."""

from pathlib import Path

import openpyxl

from sas_lineage.models import ReconciliationResult
from sas_lineage.parser.reconciler import reconcile

_HOPS = [("J", "A.T.X", "B.U.X"), ("J", "A.T.Y", "B.U.Y")]
_HEADERS = ["source", "target", "job"]


def _workbook(
    tmp_path: Path,
    rows: list[tuple],
    name: str = "mapping.xlsx",
    sheets: dict[str, list[list]] | None = None,
) -> Path:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    sheets = sheets or {"Mapping": [_HEADERS, *map(list, rows)]}
    for title, grid in sheets.items():
        ws = wb.create_sheet(title)
        for row in grid:
            ws.append(row)
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


def _rows(hops=_HOPS):
    return [(s, t, j) for j, s, t in hops]


def _names(entry: dict) -> list[str]:
    return [w["workbook"] for w in entry["workbooks"]]


def test_no_excel_returns_not_supplied():
    result = reconcile(_HOPS, [])
    assert isinstance(result, ReconciliationResult)
    assert result.excel_supplied is False


def test_missing_excel_file(tmp_path: Path):
    result = reconcile(_HOPS, [tmp_path / "nope.xlsx"])
    assert result.excel_supplied is False


def test_agreeing_workbook_reports_only_matches(tmp_path: Path):
    path = _workbook(tmp_path, _rows())
    result = reconcile(_HOPS, [path])
    assert result.excel_supplied is True
    assert result.matches == 2
    assert not (result.mismatches or result.parser_only or result.excel_only)
    assert result.workbooks == [
        {
            "workbook": "mapping.xlsx",
            "sheet": "Mapping",
            "sheets": ["Mapping"],
            "jobs": ["J"],
            "unknown_jobs": [],
            "matches": 2,
        }
    ]


def test_source_feeding_two_targets_keeps_both_pairs(tmp_path: Path):
    hops = [("J", "A.T.X", "B.U.X"), ("J", "A.T.X", "B.U.Z")]
    result = reconcile(hops, [_workbook(tmp_path, _rows(hops))])
    assert result.matches == 2
    assert not (result.mismatches or result.parser_only or result.excel_only)


def test_target_with_other_source_is_a_mismatch(tmp_path: Path):
    path = _workbook(
        tmp_path, [("A.T.X", "B.U.X", "J"), ("A.Z.OLD", "B.U.Y", "J")]
    )
    [entry] = reconcile(_HOPS, [path]).mismatches
    assert (entry["job"], entry["target"]) == ("J", "B.U.Y")
    assert entry["parser"] == ["A.T.Y"]
    assert entry["workbooks"] == [
        {
            "workbook": "mapping.xlsx",
            "sheet": "Mapping",
            "kind": "different rule",
            "sources": ["A.Z.OLD"],
        }
    ]


def test_same_tables_other_columns_is_a_renamed_source(tmp_path: Path):
    path = _workbook(
        tmp_path, [("A.T.X", "B.U.X", "J"), ("A.T.OLD", "B.U.Y", "J")]
    )
    hops = [("J", "A.T.X", "B.U.X"), ("J", "A.T.NEW", "B.U.Y")]
    [entry] = reconcile(hops, [path]).mismatches
    assert entry["workbooks"][0]["kind"] == "renamed source"


def test_target_absent_from_excel_is_parser_only(tmp_path: Path):
    path = _workbook(tmp_path, [("A.T.X", "B.U.X", "J")])
    [entry] = reconcile(_HOPS, [path]).parser_only
    assert (entry["job"], entry["target"]) == ("J", "B.U.Y")
    assert entry["parser"] == ["A.T.Y"]
    assert _names(entry) == ["mapping.xlsx"]


def test_target_absent_from_parser_is_excel_only(tmp_path: Path):
    path = _workbook(tmp_path, _rows() + [("C.V.Q", "B.U.Q", "J")])
    [entry] = reconcile(_HOPS, [path]).excel_only
    assert (entry["job"], entry["target"]) == ("J", "B.U.Q")
    assert entry["workbooks"][0]["sources"] == ["C.V.Q"]


def test_generated_column_row_has_no_source_to_compare(tmp_path: Path):
    path = _workbook(tmp_path, _rows() + [(None, "B.U.GEN", "J")])
    result = reconcile(_HOPS, [path])
    assert not (result.mismatches or result.parser_only or result.excel_only)


def test_target_written_by_two_jobs_is_not_a_false_mismatch(tmp_path: Path):
    hops = [("J1", "A.T.X", "B.U.C"), ("J2", "A.T.Y", "B.U.C")]
    path = _workbook(tmp_path, _rows(hops))
    result = reconcile(hops, [path])
    assert result.matches == 2
    assert not (result.mismatches or result.parser_only or result.excel_only)


def test_two_writer_target_flags_only_the_job_that_differs(tmp_path: Path):
    hops = [("J1", "A.T.X", "B.U.C"), ("J2", "A.T.Y", "B.U.C")]
    path = _workbook(
        tmp_path, [("A.T.X", "B.U.C", "J1"), ("A.T.Z", "B.U.C", "J2")]
    )
    [entry] = reconcile(hops, [path]).mismatches
    assert (entry["job"], entry["target"]) == ("J2", "B.U.C")


def test_job_not_in_workbook_is_not_parser_only(tmp_path: Path):
    hops = _HOPS + [("K", "A.T.Q", "B.U.Q")]
    result = reconcile(hops, [_workbook(tmp_path, _rows())])
    assert result.parser_only == []


def test_inventory_job_with_no_parsed_hops_gives_excel_only(tmp_path: Path):
    path = _workbook(tmp_path, [("A.T.X", "B.U.X", "INV_JOB")])
    result = reconcile([], [path], known_jobs={"INV_JOB"})
    assert [e["job"] for e in result.excel_only] == ["INV_JOB"]


def test_folder_repeated_flag_and_both_are_one_set(tmp_path: Path):
    a = _workbook(tmp_path, _rows(), name="in/a.xlsx")
    _workbook(tmp_path, _rows(), name="in/b.xlsx")
    other = _workbook(tmp_path, _rows(), name="c.xlsx")
    (tmp_path / "in" / "notes.txt").write_text("x")
    _workbook(tmp_path, _rows(), name="in/~$lock.xlsx")

    def names(paths):
        result = reconcile(_HOPS, paths)
        return sorted(w["workbook"] for w in result.workbooks)

    assert names([tmp_path / "in"]) == ["a.xlsx", "b.xlsx"]
    assert names([a, other]) == ["a.xlsx", "c.xlsx"]
    assert names([tmp_path / "in", a, other]) == [
        "a.xlsx",
        "b.xlsx",
        "c.xlsx",
    ]


def test_first_sheet_with_all_three_headers_is_used(tmp_path: Path):
    other = [["step", "target", "job"], ["s", "B.U.X", "J"]]
    grid = [_HEADERS, *map(list, _rows())]
    path = _workbook(
        tmp_path,
        [],
        sheets={
            "Readme": [["about"], ["x"]],
            "Mapping": grid,
            "Odd": other,
            "Later": grid,
        },
    )
    [wb] = reconcile(_HOPS, [path]).workbooks
    assert wb["sheet"] == "Mapping"
    assert wb["sheets"] == ["Mapping", "Later"]


def test_workbook_is_matched_by_job_values_not_file_name(tmp_path: Path):
    path = _workbook(tmp_path, _rows(), name="J.xlsx")
    wrong = _workbook(
        tmp_path, [("A.T.X", "B.U.X", "NOBODY")], name="other.xlsx"
    )
    result = reconcile(_HOPS, [path, wrong])
    assert [w["workbook"] for w in result.workbooks] == ["J.xlsx"]
    assert result.unmatched_workbooks == [
        {
            "workbook": "other.xlsx",
            "reason": "no_known_job",
            "jobs": ["NOBODY"],
        }
    ]


def test_workbook_without_a_matching_sheet_is_reported(tmp_path: Path):
    path = _workbook(
        tmp_path, [], sheets={"Notes": [["a", "b"], [1, 2]]}, name="n.xlsx"
    )
    result = reconcile(_HOPS, [path])
    assert result.unmatched_workbooks == [
        {
            "workbook": "n.xlsx",
            "reason": "no_matching_sheet",
            "sheets": ["Notes"],
        }
    ]
    assert result.workbooks == []


def test_unknown_jobs_in_a_matched_workbook_are_listed(tmp_path: Path):
    path = _workbook(tmp_path, _rows() + [("A.T.Q", "B.U.Q", "NOBODY")])
    result = reconcile(_HOPS, [path])
    assert result.workbooks[0]["unknown_jobs"] == ["NOBODY"]
    assert [e["job"] for e in result.excel_only] == ["NOBODY"]


def test_workbooks_are_each_reconciled_and_one_entry_names_both(
    tmp_path: Path,
):
    rows = [("A.T.X", "B.U.X", "J"), ("A.T.OLD", "B.U.Y", "J")]
    a = _workbook(tmp_path, rows, name="a.xlsx")
    b = _workbook(tmp_path, rows, name="b.xlsx")
    result = reconcile(_HOPS, [a, b])
    [entry] = result.mismatches
    assert _names(entry) == ["a.xlsx", "b.xlsx"]
    assert result.matches == 2
    assert result.workbook_conflicts == []


def test_workbooks_that_disagree_with_each_other_are_a_conflict(
    tmp_path: Path,
):
    a = _workbook(tmp_path, [("A.T.Y", "B.U.Y", "J")], name="a.xlsx")
    b = _workbook(tmp_path, [("A.T.OLD", "B.U.Y", "J")], name="b.xlsx")
    result = reconcile(_HOPS, [a, b])
    [conflict] = result.workbook_conflicts
    assert (conflict["job"], conflict["target"]) == ("J", "B.U.Y")
    assert [(w["workbook"], w["sources"]) for w in conflict["workbooks"]] == [
        ("a.xlsx", ["A.T.Y"]),
        ("b.xlsx", ["A.T.OLD"]),
    ]
    assert result.matches == 1
    [entry] = result.mismatches
    assert [(w["workbook"], w["kind"]) for w in entry["workbooks"]] == [
        ("a.xlsx", "match"),
        ("b.xlsx", "renamed source"),
    ]


def test_row_of_an_unknown_job_is_excel_only_in_a_known_workbook(
    tmp_path: Path,
):
    path = _workbook(tmp_path, _rows() + [("A.T.Q", "B.U.Q", "PLANNED")])
    result = reconcile(_HOPS, [path])
    [entry] = result.excel_only
    assert (entry["job"], entry["target"]) == ("PLANNED", "B.U.Q")
    assert entry["workbooks"] == [
        {"workbook": "mapping.xlsx", "sheet": "Mapping", "sources": ["A.T.Q"]}
    ]
    assert result.parser_only == []


def test_unreadable_workbook_is_reported_not_raised(tmp_path: Path):
    bad = tmp_path / "bad.xlsx"
    bad.write_text("not a zip")
    good = _workbook(tmp_path, _rows())
    result = reconcile(_HOPS, [bad, good])
    assert result.unmatched_workbooks == [
        {"workbook": "bad.xlsx", "reason": "unreadable"}
    ]
    assert [w["workbook"] for w in result.workbooks] == ["mapping.xlsx"]
