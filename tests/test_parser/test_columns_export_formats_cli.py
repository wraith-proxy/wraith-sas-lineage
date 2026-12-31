"""sas-parse --columns: TSV and XLSX exports, and every refusal."""

import datetime
import json

import pytest
from click.testing import CliRunner
from openpyxl import Workbook

from sas_lineage.parser.cli import main
from tests.test_parser.test_columns_export_cli import _HEADER, _hops

_NAMES = _HEADER.split(",")
_ID = ["raw", "a", "data", "Id", "num", "8", "1", "", ""]
_AMOUNT = ["Raw", "A", "View", "Amount", "CHAR", "8", "2", "", "a, b"]
_WANTED = {("RAW.A.ID", "OUT.B.ID"), ("RAW.A.AMOUNT", "OUT.B.AMOUNT")}


def _run(tmp_path, export):
    code = tmp_path / "code"
    code.mkdir(exist_ok=True)
    (code / "J.sas").write_text("data OUT.B; set raw.A; run;\n")
    out = tmp_path / "provenance.json"
    args = ["--code-dir", code, "--output", out, "--columns", export]
    args += ["--report", tmp_path / "report.json"]
    return CliRunner().invoke(main, [str(a) for a in args]), out


def _text(rows, delimiter="\t"):
    lines = []
    for row in rows:
        cells = [f'"{c}"' if delimiter in c else c for c in row]
        lines.append(delimiter.join(cells))
    return "\r\n".join(lines) + "\r\n"


_GOOD = _text([_NAMES, _ID, _AMOUNT])


def _file(tmp_path, name, data):
    path = tmp_path / name
    path.write_bytes(data)
    return path


def _xlsx(tmp_path, rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    path = tmp_path / "columns.xlsx"
    book.save(path)
    return path


@pytest.mark.parametrize(
    ("name", "delimiter", "encoding"),
    [
        ("c.tsv", "\t", "utf-8"),
        ("c.TXT", "\t", "utf-16"),
        ("c.txt", "\t", "utf-8-sig"),
        ("c.csv", ",", "utf-8-sig"),
    ],
)
def test_delimited_exports_read_alike(tmp_path, name, delimiter, encoding):
    text = _text([_NAMES, _ID, [""] * 9, _AMOUNT], delimiter)
    export = _file(tmp_path, name, text.encode(encoding))
    result, out = _run(tmp_path, export)
    assert result.exit_code == 0, result.output
    assert set(_hops(json.loads(out.read_text()))) == _WANTED


def test_an_xlsx_export_reads_alike(tmp_path):
    # numbers as numbers, empty trailing cells, a blank row
    rows = [
        [h.upper() for h in _NAMES],
        ["raw", "a", "DATA", "Id", "num", 8, 1.0],
        [],
        ["RAW", "A", "DATA", "Amount", "num", 8, 2],
        ["RAW", "A_IDX", "INDEX", "", "", None, None],
    ]
    result, out = _run(tmp_path, _xlsx(tmp_path, rows))
    assert result.exit_code == 0, result.output
    assert set(_hops(json.loads(out.read_text()))) == _WANTED


def _with(header, value):
    row = list(_AMOUNT)
    row[_NAMES.index(header)] = value
    return _text([_NAMES, _ID, row]).encode()


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("c.tsv", _with("libname", ""), "line 3: libname is empty"),
        ("c.tsv", _with("memname", " "), "line 3: memname is empty"),
        ("c.tsv", _with("name", ""), "line 3: name is empty"),
        ("c.tsv", _with("memtype", ""), "line 3: memtype is empty"),
        ("c.tsv", _with("type", "date"), "line 3: type 'date' is not"),
        ("c.tsv", _with("type", ""), "line 3: type '' is not"),
        ("c.tsv", _with("varnum", ""), "line 3: varnum"),
        ("c.tsv", _with("varnum", "two"), "line 3: varnum"),
        ("c.tsv", _with("varnum", "0"), "line 3: varnum"),
        ("c.tsv", _with("varnum", "1"), "RAW.A is listed twice"),
        ("c.tsv", b"", "is empty"),
        ("c.tsv", _text([_NAMES]).encode(), "no rows"),
        (
            "c.tsv",
            _text([_NAMES, _ID, _AMOUNT[:3]]).encode(),
            "line 3: 3 cells where the header has 9",
        ),
        (
            "c.tsv",
            _text([_NAMES, _ID, [*_AMOUNT, "more"]]).encode(),
            "line 3: 10 cells where the header has 9",
        ),
        ("c.csv", _text([_NAMES, _ID], ",").encode() + b'"raw', "line 3"),
        ("c.tsv", _GOOD.encode() + b"\x81", "save it as UTF-8"),
        ("c.tsv", b"\xef\xbb\xbf" + _GOOD.encode() + b"\xe9", "UTF-8"),
        ("c.tsv", _with("varnum", "3"), "RAW.A: varnum is not 1 to 2"),
        ("c.tsv", _with("varnum", "9" * 5000), "line 3: varnum"),
        (
            "c.tsv",
            _text([[*_NAMES, "NAME"], [*_ID, "x"]]).encode(),
            "header given twice: name",
        ),
        ("c.tsv", _GOOD.encode("utf-16")[:-1], "save it as UTF-8"),
        ("c.xlsx", b"PK\x03\x04 half", "cannot be opened"),
        ("c.xls", _GOOD.encode(), ".csv, .tsv, .txt or .xlsx"),
        ("c", _GOOD.encode(), "a file with no extension"),
    ],
)
def test_a_bad_export_is_refused(tmp_path, name, data, message):
    result, out = _run(tmp_path, _file(tmp_path, name, data))
    assert result.exit_code == 1, result.output
    assert f"Error: {name}" in result.output
    assert message in result.output
    assert not out.exists()


def test_a_cut_xlsx_row_is_refused(tmp_path):
    export = _xlsx(tmp_path, [_NAMES, _ID, _AMOUNT[:3]])
    result, out = _run(tmp_path, export)
    assert result.exit_code == 1, result.output
    assert "columns.xlsx: line 3: name is empty" in result.output
    assert not out.exists()


def test_a_wlatin1_export_is_read(tmp_path):
    text = _with("label", "\u00e9t\u00e9 \u20ac").decode()
    export = _file(tmp_path, "c.tsv", text.encode("cp1252"))
    result, out = _run(tmp_path, export)
    assert result.exit_code == 0, result.output
    assert set(_hops(json.loads(out.read_text()))) == _WANTED


@pytest.mark.parametrize("header", ["libname", "memname", "name"])
@pytest.mark.parametrize(
    "value",
    [datetime.date(2024, 1, 2), datetime.time(3, 4), "#NAME?", "#REF!"],
)
def test_an_xlsx_date_or_error_as_a_name_is_refused(tmp_path, header, value):
    row = list(_AMOUNT)
    row[_NAMES.index(header)] = value
    result, out = _run(tmp_path, _xlsx(tmp_path, [_NAMES, _ID, row]))
    assert result.exit_code == 1, result.output
    assert f"columns.xlsx: line 3: {header} is " in result.output
    assert not out.exists()


def test_an_xlsx_date_or_error_elsewhere_is_read(tmp_path):
    row = [*_AMOUNT[:7], "#N/A", datetime.date(2024, 1, 2)]
    result, out = _run(tmp_path, _xlsx(tmp_path, [_NAMES, _ID, row]))
    assert result.exit_code == 0, result.output
    assert set(_hops(json.loads(out.read_text()))) == _WANTED
