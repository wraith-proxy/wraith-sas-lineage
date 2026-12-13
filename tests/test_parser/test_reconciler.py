"""Tests for the Excel reconciler."""

from pathlib import Path

import openpyxl

from sas_lineage.models import ReconciliationResult
from sas_lineage.parser.reconciler import reconcile

_PAIRS = [("A.T.X", "B.U.X"), ("A.T.Y", "B.U.Y")]


def _workbook(tmp_path: Path, rows: list[tuple]) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["source", "target", "job"])
    for row in rows:
        ws.append(list(row))
    path = tmp_path / "mapping.xlsx"
    wb.save(path)
    return path


def test_no_excel_returns_not_supplied():
    result = reconcile(_PAIRS, None)
    assert isinstance(result, ReconciliationResult)
    assert result.excel_supplied is False


def test_missing_excel_file(tmp_path: Path):
    assert reconcile(_PAIRS, tmp_path / "nope.xlsx").excel_supplied is False


def test_agreeing_workbook_reports_only_matches(tmp_path: Path):
    path = _workbook(tmp_path, [(s, t, "j") for s, t in _PAIRS])
    result = reconcile(_PAIRS, path)
    assert result.excel_supplied is True
    assert result.matches == 2
    assert not (result.mismatches or result.parser_only or result.excel_only)


def test_source_feeding_two_targets_keeps_both_pairs(tmp_path: Path):
    pairs = [("A.T.X", "B.U.X"), ("A.T.X", "B.U.Z")]
    path = _workbook(tmp_path, [(s, t, "j") for s, t in pairs])
    result = reconcile(pairs, path)
    assert result.matches == 2
    assert not (result.mismatches or result.parser_only or result.excel_only)


def test_target_with_other_source_is_a_mismatch(tmp_path: Path):
    path = _workbook(
        tmp_path, [("A.T.X", "B.U.X", "j"), ("A.T.OLD", "B.U.Y", "j")]
    )
    result = reconcile(_PAIRS, path)
    assert len(result.mismatches) == 1
    assert result.mismatches[0].startswith("B.U.Y:")
    assert "A.T.OLD" in result.mismatches[0]


def test_target_absent_from_excel_is_parser_only(tmp_path: Path):
    path = _workbook(tmp_path, [("A.T.X", "B.U.X", "j")])
    result = reconcile(_PAIRS, path)
    assert result.parser_only == ["B.U.Y: A.T.Y"]


def test_target_absent_from_parser_is_excel_only(tmp_path: Path):
    path = _workbook(
        tmp_path, [(s, t, "j") for s, t in _PAIRS] + [("C.V.Q", "B.U.Q", "j")]
    )
    result = reconcile(_PAIRS, path)
    assert result.excel_only == ["B.U.Q: C.V.Q"]


def test_generated_column_row_has_no_source_to_compare(tmp_path: Path):
    path = _workbook(
        tmp_path, [(s, t, "j") for s, t in _PAIRS] + [(None, "B.U.GEN", "j")]
    )
    result = reconcile(_PAIRS, path)
    assert not (result.mismatches or result.parser_only or result.excel_only)
