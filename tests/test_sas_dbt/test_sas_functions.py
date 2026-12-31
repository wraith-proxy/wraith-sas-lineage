"""SAS functions, dates and types, through `sas-dbt` and `dbt build` on
DuckDB.

Every expected row is worked out by hand from what SAS gives, never from our
output; the pages are the ones of "SAS Functions and CALL Routines:
Reference" at https://documentation.sas.com (the function's own page) and
"SAS Formats and Informats: Reference" for the date formats. The rules
used:

- a missing text is a blank and a blank is missing; `length` of a blank is 1
  and `lengthn` is 0 (LENGTH, LENGTHN);
- `round` goes away from zero (ROUND); `int` cuts toward zero (INT);
- `mod` takes the sign of the first number (MOD);
- `weekday` counts Sunday as 1 (WEEKDAY); `week` is the `u` week, Sunday
  first, the days before the first Sunday in week 0 (WEEK);
- `intnx` goes to the start of the interval unless the alignment is `e` or
  `s` (INTNX); `intck` counts the interval starts crossed (INTCK);
- `scan` ignores leading delimiters and counts repeated ones once, and its
  default delimiters are ` !$%&()*+,-./;<^|` (SCAN);
- `sum`, `max`, `min` and `mean` across columns skip missing values, `n`
  counts those present and `nmiss` those missing (SUM, MEAN, N, NMISS);
- `ifn(c, a, b, m)` gives m where c is missing (IFN);
- `put` of a missing date is a period, as wide as the format (PUT).
"""

import csv
import io
import re

import pytest

from sas_lineage.translator import sas_functions

from .conftest import check_sas, run_sas_dbt

REFUSED = {"propcase", "right", "cat", "timepart"}
NO_ARGUMENT = {"today", "date", "datetime"}

TABLE = {
    "t": [
        ["id", "s", "t", "n", "m", "d"],
        [1, "", "", "", "", ""],
        [2, "Ab Cd ", "x", 2.5, -3, "2026-01-31"],
        [3, "  lead", "y", -2.5, 4, "2026-03-01"],
    ],
    "dt": [
        ["id", "d"],
        [1, "2026-01-31"],
        [2, "2026-02-15"],
        [3, "2026-12-31"],
        [4, "2024-02-29"],
        [5, ""],
    ],
    "pair": [
        ["id", "a", "b"],
        [1, "2026-01-31", "2026-02-01"],
        [2, "2025-12-31", "2026-01-01"],
        [3, "2026-02-15", "2026-02-15"],
        [4, "2026-03-31", "2026-01-01"],
        [5, "", "2026-01-01"],
    ],
    "txt": [
        ["id", "a", "b", "c"],
        [1, "2026-01-31", "31JAN2026", "12"],
        [2, "2026-13-45", "31jan2026", " 7"],
        [3, "bad", "bad", "abc"],
        [4, "", "", ""],
    ],
    "sc": [
        ["id", "s"],
        [1, "a.b,c d"],
        [2, "one"],
        [3, "  lead x"],
        [4, ""],
        [5, "a--b"],
    ],
}

# what SAS gives on rows 2 and 3 of `t`; row 1 is all missing and gives
# `Function.missing`
VALUES = {
    "upcase": ("AB CD", "  LEAD"),
    "lowcase": ("ab cd", "  lead"),
    "trim": ("Ab Cd", "  lead"),
    "strip": ("Ab Cd", "lead"),
    "left": ("Ab Cd", "lead"),
    "compress": ("AbCd", "lead"),
    "scan": ("Ab", "lead"),
    "substr": ("Ab", None),
    "index": (0, 5),
    "find": (0, 5),
    "tranwrd": ("Ab Cd", "  lebd"),
    "cats": ("Ab Cdx", "leady"),
    "catt": ("Ab Cdx", "  leady"),
    "catx": ("Ab Cd-x", "lead-y"),
    "length": (5, 6),
    "lengthn": (5, 6),
    "round": (2.5, -2.5),
    "int": (2, -2),
    "ceil": (3, -2),
    "floor": (2, -3),
    "abs": (2.5, 2.5),
    "sqrt": (1.5811388300841898, None),
    "mod": (2.5, -2.5),
    "log": (0.9162907318741551, None),
    "log10": (0.3979400086720376, None),
    "exp": (12.182493960703473, 0.0820849986238988),
    "coalesce": (2.5, -2.5),
    "coalescec": ("Ab Cd", "  lead"),
    "rowsum": (-0.5, 1.5),
    "rowmax": (2.5, 4),
    "rowmin": (-3, -2.5),
    "rowmean": (-0.25, 0.75),
    "rown": (2, 2),
    "rownmiss": (0, 0),
    "missing": (0, 0),
    "ifn": (1, 1),
    "ifc": ("a", "a"),
    "datepart": ("2026-01-31", "2026-03-01"),
    "year": (2026, 2026),
    "month": (1, 3),
    "day": (31, 1),
    "qtr": (1, 1),
    "week": (4, 9),
    "weekday": (7, 1),
    "mdy": ("2026-01-31", "2026-03-01"),
    "dhms": ("2026-01-31 01:02:03", "2026-03-01 01:02:03"),
    "intnx": ("2026-02-01", "2026-04-01"),
    "intck": (0, 0),
    "input": (None, None),
    "put": ("2026-01-31", "2026-03-01"),
}
SAMPLES = {
    # a sample whose answer a date or a count gives, written so that row 1
    # still gives the table's `missing`
    "mdy": "mdy(month(d), day(d), 2026)",
}

# target: (select, SAS's rows after the id)
CASES = {
    "sqrt_of_a_negative_is_missing": (
        "sqrt(n) from ods.t",
        ["", "1.5811388300841898", ""],
    ),
    "catt_literal_keeps_leading_blank": (
        "catt(' a ', s) from ods.t",
        [" a", " aAb Cd", " a  lead"],
    ),
    "cats_literal_loses_both_blanks": (
        "cats(' a ', s) from ods.t",
        ["a", "aAb Cd", "alead"],
    ),
    "catx_literal_loses_both_blanks": (
        "catx('-', ' a ', s) from ods.t",
        ["a", "a-Ab Cd", "a-lead"],
    ),
    "intnx_month_b": (
        "intnx('month', d, 1) from ods.dt",
        ["2026-02-01", "2026-03-01", "2027-01-01", "2024-03-01", ""],
    ),
    "intnx_month_e": (
        "intnx('month', d, 1, 'e') from ods.dt",
        ["2026-02-28", "2026-03-31", "2027-01-31", "2024-03-31", ""],
    ),
    "intnx_month_s": (
        "intnx('month', d, 1, 's') from ods.dt",
        ["2026-02-28", "2026-03-15", "2027-01-31", "2024-03-29", ""],
    ),
    "intnx_year_b": (
        "intnx('year', d, 1) from ods.dt",
        ["2027-01-01", "2027-01-01", "2027-01-01", "2025-01-01", ""],
    ),
    "intnx_year_e": (
        "intnx('year', d, 0, 'e') from ods.dt",
        ["2026-12-31", "2026-12-31", "2026-12-31", "2024-12-31", ""],
    ),
    "intnx_qtr_back": (
        "intnx('qtr', d, -1) from ods.dt",
        ["2025-10-01", "2025-10-01", "2026-07-01", "2023-10-01", ""],
    ),
    "intnx_week_b": (
        "intnx('week', d, 0) from ods.dt",
        ["2026-01-25", "2026-02-15", "2026-12-27", "2024-02-25", ""],
    ),
    "intnx_week_e": (
        "intnx('week', d, 0, 'e') from ods.dt",
        ["2026-01-31", "2026-02-21", "2027-01-02", "2024-03-02", ""],
    ),
    "intnx_week_s": (
        "intnx('week', d, 1, 's') from ods.dt",
        ["2026-02-07", "2026-02-22", "2027-01-07", "2024-03-07", ""],
    ),
    "intnx_day": (
        "intnx('day', d, 5) from ods.dt",
        ["2026-02-05", "2026-02-20", "2027-01-05", "2024-03-05", ""],
    ),
    "intnx_dtday": (
        "intnx('dtday', dhms(d, 5, 0, 0), -1) from ods.dt",
        [
            "2026-01-30 00:00:00",
            "2026-02-14 00:00:00",
            "2026-12-30 00:00:00",
            "2024-02-28 00:00:00",
            "",
        ],
    ),
    "intnx_dtmonth_s": (
        "intnx('dtmonth', dhms(d, 5, 0, 0), 1, 's') from ods.dt",
        [
            "2026-02-28 05:00:00",
            "2026-03-15 05:00:00",
            "2027-01-31 05:00:00",
            "2024-03-29 05:00:00",
            "",
        ],
    ),
    "weekday_all": (
        "weekday(d) from ods.dt",
        ["7", "1", "5", "5", ""],
    ),
    "week_all": ("week(d) from ods.dt", ["4", "7", "52", "8", ""]),
    "intck_month": (
        "intck('month', a, b) from ods.pair",
        ["1", "1", "0", "-2", ""],
    ),
    "intck_qtr": (
        "intck('qtr', a, b) from ods.pair",
        ["0", "1", "0", "0", ""],
    ),
    "intck_year": (
        "intck('year', a, b) from ods.pair",
        ["0", "1", "0", "0", ""],
    ),
    "intck_day": (
        "intck('day', a, b) from ods.pair",
        ["1", "1", "0", "-89", ""],
    ),
    "input_ymd": (
        "input(a, yymmdd10.) from ods.txt",
        ["2026-01-31", "", "", ""],
    ),
    "input_date9": (
        "input(b, date9.) from ods.txt",
        ["2026-01-31", "2026-01-31", "", ""],
    ),
    "input_number": ("input(c, 8.) from ods.txt", ["12", "7", "", ""]),
    "put_date9": (
        "put(d, date9.) from ods.dt",
        ["31JAN2026", "15FEB2026", "31DEC2026", "29FEB2024", "        ."],
    ),
    "put_monyy7": (
        "put(d, monyy7.) from ods.dt",
        ["JAN2026", "FEB2026", "DEC2026", "FEB2024", "      ."],
    ),
    "put_ymdn8": (
        "put(d, yymmddn8.) from ods.dt",
        ["20260131", "20260215", "20261231", "20240229", "       ."],
    ),
    "put_dmy10": (
        "put(d, ddmmyy10.) from ods.dt",
        ["31/01/2026", "15/02/2026", "31/12/2026", "29/02/2024", "         ."],
    ),
    "put_mdy10": (
        "put(d, mmddyy10.) from ods.dt",
        ["01/31/2026", "02/15/2026", "12/31/2026", "02/29/2024", "         ."],
    ),
    "scan_second": (
        "scan(s, 2) from ods.sc",
        ["b", "", "x", "", "b"],
    ),
    "scan_last": (
        "scan(s, -1) from ods.sc",
        ["d", "one", "x", "", "b"],
    ),
    "scan_dot": (
        "scan(s, 2, '.') from ods.sc",
        ["b,c d", "", "", "", ""],
    ),
    "compress_chars": (
        "compress(s, 'ab.') from ods.sc",
        [",c d", "one", "  led x", "", "--"],
    ),
    "substr_from": (
        "substr(s, 3) from ods.sc",
        ["b,c d", "e", "lead x", "", "-b"],
    ),
    "round_half": (
        "round(n) as r, round(n, 10) as r10, round(n, 0.1) as r1 from ods.t",
        None,
    ),
}
ROUND_HALF = ["id,r,r10,r1", "1,,,", "2,3,0,2.5", "3,-3,0,-2.5"]


def _sample(name):
    return SAMPLES.get(name, sas_functions.FUNCTIONS[name].sample)


def _shown(value):
    return "" if value is None else str(value)


def _mapped():
    return [
        name
        for name in sas_functions.FUNCTIONS
        if name not in REFUSED | NO_ARGUMENT
    ]


def _csv(rows):
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue()


def _targets():
    found = {}
    for name in _mapped():
        function = sas_functions.FUNCTIONS[name]
        first = _shown(function.missing)
        low, high = VALUES[name]
        rows = [first, _shown(low), _shown(high)]
        found[f"f_{name}"] = (
            f"{_sample(name)} as r from ods.t",
            ["id,r", *(f"{i},{_quote(v)}" for i, v in enumerate(rows, 1))],
        )
    for name, (query, rows) in CASES.items():
        if rows is None:
            found[name] = (query, ROUND_HALF)
        else:
            found[name] = (
                query.replace(" from ", " as r from ", 1),
                [
                    "id,r",
                    *(f"{i},{_quote(v)}" for i, v in enumerate(rows, 1)),
                ],
            )
    return found


def _quote(value):
    value = _shown(value)
    if value.startswith(" ") or "," in value:
        return f'"{value}"'
    return value


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("functions")
    targets = _targets()
    (folder / "code").mkdir()
    code = "libname ods '/data/ods';\nlibname mi '/data/mi';\nproc sql;\n"
    for name, (query, _) in targets.items():
        select = query if query.startswith("round(") else query
        code += f"create table mi.{name} as select id, {select};\n"
    (folder / "code" / "main.sas").write_text(code + "quit;\n")
    inputs = folder / "sas_check" / "input"
    inputs.mkdir(parents=True)
    for table, rows in TABLE.items():
        (inputs / f"ods.{table}.csv").write_text(_csv(rows))
    expected = folder / "sas_check" / "expected"
    expected.mkdir()
    for name, (_, lines) in targets.items():
        (expected / f"{name}.csv").write_text("\n".join(lines) + "\n")
    work = tmp_path_factory.mktemp("work")
    result = check_sas(folder, work)
    result.project = work / "project"
    result.code = code
    return result


def _status(built, name):
    return built.results.get(name, ("no model", ""))[0]


@pytest.mark.parametrize("name", list(_targets()))
def test_each_target_gives_what_sas_gives(built, name):
    assert _status(built, name) == "pass", built.message


@pytest.mark.parametrize("name", _mapped())
def test_each_mapped_function_has_a_row_with_a_missing_argument(name):
    """Row 1 of `t` has every column missing, and `f_<name>` is built from
    it; the expected row is what the map says the function gives."""
    function = sas_functions.FUNCTIONS[name]
    assert function.sample, name
    assert name in VALUES, f"{name} has no row worked out from SAS"


def test_a_function_with_no_argument_is_not_a_missing_case():
    assert {
        n
        for n, f in sas_functions.FUNCTIONS.items()
        if f.missing == sas_functions.NO_ARGUMENT
    } == NO_ARGUMENT


# Stubs: what has no certain SQL form names itself in the reason.
STUBS = {
    "propcase": ("select propcase(s) as r from ods.t", "propcase"),
    "right": ("select right(s) as r from ods.t", "right"),
    "cat": ("select cat(s, t) as r from ods.t", "cat joins"),
    "timepart": ("select timepart(d) as r from ods.t", "timepart"),
    "unknown": ("select frobnicate(s) as r from ods.t", "frobnicate"),
    "substr_column": ("select substr(s, n) as r from ods.t", "substr"),
    "substr_zero": ("select substr(s, 0, 2) as r from ods.t", "substr"),
    "scan_column": ("select scan(s, n) as r from ods.t", "scan"),
    "tranwrd_blank": (
        "select tranwrd(s, 'a', ' ') as r from ods.t",
        "tranwrd",
    ),
    "compress_modifier": (
        "select compress(s, 'a', 'k') as r from ods.t",
        "compress",
    ),
    "put_z": ("select put(n, z3.) as r from ods.t", "z3."),
    "put_number_format": ("select put(n, 8.2) as r from ods.t", "8.2"),
    "input_text": ("select input(s, $8.) as r from ods.t", "$8."),
    "input_decimals": ("select input(s, 8.2) as r from ods.t", "8.2"),
    "intnx_end_datetime": (
        "select intnx('dtday', datetime(), 1, 'e') as r from ods.t",
        "dtday",
    ),
    "intnx_semiyear": (
        "select intnx('semiyear', d, 1) as r from ods.t",
        "semiyear",
    ),
    "intck_week": ("select intck('week', d, d) as r from ods.t", "week"),
    "cats_number": ("select cats(s, n + 1) as r from ods.t", "cats"),
    "length_number": (
        "select length(n) as r from ods.t where n > 1",
        "length",
    ),
    "text_equals_number": (
        "select id from ods.t where upcase(s) = 3",
        "text compared with a number",
    ),
    "column_text_and_number": (
        "select id from ods.t where n > 1 and n = 'a'",
        "text compared with a number",
    ),
}


@pytest.fixture(scope="module")
def stubs(tmp_path_factory):
    code = "proc sql;\n" + "".join(
        f"create table mi.{name} as {query};\n"
        for name, (query, _) in STUBS.items()
    )
    workdir = tmp_path_factory.mktemp("function_stubs")
    result, project = run_sas_dbt({"main.sas": code + "quit;\n"}, workdir)
    assert result.exit_code == 0, result.output
    return {
        path.stem: path.read_text()
        for path in (project / "models" / "stubs").glob("*.sql")
    }, project


@pytest.mark.parametrize("name", list(STUBS))
def test_what_has_no_certain_form_is_a_stub_that_names_it(stubs, name):
    found, _ = stubs
    assert name in found, "no Stub"
    first = found[name].split("select error")[0].split("-- From:")[0]
    assert STUBS[name][1] in first, first


def test_no_model_is_made_from_what_is_refused(stubs):
    _, project = stubs
    assert not list((project / "models" / "marts").glob("*.sql"))


def test_a_refused_function_is_one_the_map_says_so_of():
    assert REFUSED == {
        name
        for name, function in sas_functions.FUNCTIONS.items()
        if name in REFUSED
    }
    for name in REFUSED:
        assert name in STUBS


# The text each model is written with, so that BigQuery, which is not run
# here, is given what its own macros fill in, not DuckDB's names.
DUCKDB_ONLY = (
    "to_months",
    "to_days",
    "make_date",
    "strftime",
    "strptime",
    "date_diff(",
    "date_trunc(",
    "list_extract",
    "dayofweek",
    "try_cast",
    "double)",
    "varchar",
)


@pytest.mark.parametrize(
    "name",
    [
        "f_intnx",
        "f_mdy",
        "f_put",
        "f_input",
        "f_week",
        "f_weekday",
        "f_scan",
        "f_dhms",
        "intnx_month_e",
        "intnx_week_b",
        "intnx_dtmonth_s",
        "intck_qtr",
        "input_number",
        "put_date9",
    ],
)
def test_a_difference_between_the_databases_is_a_macro_call(built, name):
    text = (built.project / "models" / "marts" / f"{name}.sql").read_text()
    lowered = text.lower()
    assert "{{ sas_" in lowered, text
    for word in DUCKDB_ONLY:
        found = re.search(rf"(?<![a-z_]){re.escape(word)}", lowered)
        assert not found, f"{word} in {name}:\n{text}"


def test_what_is_the_same_on_both_is_written_once_and_with_no_macro(built):
    for name in ("f_upcase", "f_substr", "f_index", "f_year"):
        text = (built.project / "models" / "marts" / f"{name}.sql").read_text()
        assert "sas_" not in text.lower().replace("sas:", ""), text


def test_every_model_prints_alike_on_both_or_is_flagged(built):
    report = (built.project / "report.md").read_text()
    assert "warehouses:" not in report, report


def test_no_cast_is_written_that_the_code_does_not_prove(built):
    """A plain column passes through staging untouched; a cast appears only
    for a date literal, `input` or what a function gives."""
    for name in ("f_upcase", "f_coalesce", "f_substr", "f_length"):
        text = (built.project / "models" / "marts" / f"{name}.sql").read_text()
        assert "cast(" not in text.lower(), text
    staging = list((built.project / "models" / "staging").rglob("*.sql"))
    assert staging
    for path in staging:
        assert "cast(" not in path.read_text().lower(), path


def test_the_report_lists_the_columns_treated_as_dates(built):
    report = (built.project / "report.md").read_text()
    section = report.split("## Source columns treated as dates")[1]
    section = section.split("\n## ")[0]
    for column in ("ods.t.d", "ods.dt.d", "ods.pair.a", "ods.pair.b"):
        assert column in section, section
    assert "ods.txt.a" not in section, "text read by an informat"
    assert "ods.t.s" not in section


def test_the_cast_to_a_type_is_dbt_s_own_type_macro(tmp_path):
    code = "proc sql;\ncreate table mi.a as select . as x from ods.t;\nquit;\n"
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    text = (project / "models" / "marts" / "a.sql").read_text().lower()
    assert "{{ sas_float() }}" in text, text
    assert "double" not in text


def test_round_gives_no_flag_about_halves(built):
    text = (built.project / "models" / "marts" / "f_round.sql").read_text()
    assert "/* SAS" not in text and "{{ sas_round(" in text
    assert "SAS: round()" not in (built.project / "report.md").read_text()


def _round_grid(unit, lo, hi, macro=None):
    """Every x from lo to hi in thousandths, rounded by the macro on DuckDB,
    against Python's decimal ROUND_HALF_UP (halves away from zero)."""
    import decimal

    import duckdb

    sql = (macro or _macros("duckdb")).sas_round("x", unit)
    rows = duckdb.sql(
        f"select k, {sql} from (select k, k / 1000 as x "
        f"from range({lo * 1000}, {hi * 1000 + 1}) t(k))"
    ).fetchall()
    step = decimal.Decimal(unit)
    wrong = []
    for k, got in rows:
        exact = decimal.Decimal(k) / 1000 / step
        want = exact.quantize(1, decimal.ROUND_HALF_UP) * step
        if got != float(want):
            wrong.append((k / 1000, got, float(want)))
    return len(rows), wrong


@pytest.mark.parametrize("unit", ["0.01", "0.1", "5", "0.25"])
def test_round_to_a_unit_gives_sas_answer_on_halves(unit):
    count, wrong = _round_grid(unit, -20, 20)
    assert count == 40001 and not wrong, wrong[:5]


def test_round_keeps_a_missing_and_the_size_of_large_values():
    import duckdb

    sql = _macros("duckdb").sas_round

    def one(x, unit="1"):
        return duckdb.sql(f"select {sql(x, unit)}").fetchall()[0][0]

    assert one("cast(null as double)", "0.01") is None
    assert one("2.4999999999::double") == 2
    assert one("2.4999999999::double", "0.01") == 2.5
    assert one("1000000.005::double", "0.01") == 1000000.01
    assert one("100000000.005::double", "0.05") == 100000000.0
    assert one("2.5::double") == 3 and one("-2.5::double") == -3
    assert one("9007199254740991.0::double") == 9007199254740991
    assert one("1e15::double + 0.4") == 1e15


def test_sqlfluff_finds_nothing_in_the_project(built):
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def _macros(target):
    """The project's macros as Jinja runs them for `target`, with dbt's own
    macros replaced by ones that say what they were asked."""
    from importlib.resources import files
    from types import SimpleNamespace

    import jinja2

    source = (
        files("sas_lineage.dbt_project")
        / "templates"
        / "static"
        / "macros"
        / "sas_functions.sql"
    ).read_text()
    asked = SimpleNamespace(
        **{
            name: (lambda *a, _n=name: f"dbt.{_n}({', '.join(map(str, a))})")
            for name in (
                "dateadd",
                "date_trunc",
                "datediff",
                "last_day",
                "current_timestamp",
                "safe_cast",
                "type_float",
                "type_string",
                "type_int",
                "type_timestamp",
            )
        }
    )
    env = jinja2.Environment()
    env.globals.update(
        execute=True, target=SimpleNamespace(type=target), dbt=asked
    )
    return env.from_string(source).module


SCAN = "regexp_extract_all(x, '[^ ]+')"


@pytest.mark.parametrize(
    "name, arguments, expected",
    [
        ("sas_weekday", ("d",), "extract(dayofweek from d)"),
        ("sas_week", ("d",), "extract(week from d)"),
        ("sas_mdy", ("m", "dd", "y"), "safe.date(y, m, dd)"),
        (
            "sas_parse_date",
            ("x", "'%Y-%m-%d'"),
            "safe.parse_date('%Y-%m-%d', x)",
        ),
        (
            "sas_format_date",
            ("d", "'%Y-%m-%d'"),
            "format_date('%Y-%m-%d', d)",
        ),
        ("sas_scan", ("x", "2", "'[^ ]+'"), f"{SCAN}[safe_offset(1)]"),
        (
            "sas_scan",
            ("x", "-1", "'[^ ]+'"),
            f"{SCAN}[safe_offset(array_length({SCAN}) - 1)]",
        ),
    ],
)
def test_the_bigquery_text_of_a_macro_is_bigquerys_own(
    name, arguments, expected
):
    """BigQuery is not run here, so what the macros give it is read."""
    assert str(getattr(_macros("bigquery"), name)(*arguments)) == expected


@pytest.mark.parametrize(
    "name, arguments, expected",
    [
        ("sas_dateadd", ("day", "3", "d"), "dbt.dateadd(day, 3, d)"),
        ("sas_date_trunc", ("month", "d"), "dbt.date_trunc(month, d)"),
        ("sas_datediff", ("month", "a", "b"), "dbt.datediff(a, b, month)"),
        ("sas_last_day", ("d", "quarter"), "dbt.last_day(d, quarter)"),
        ("sas_now", (), "dbt.current_timestamp()"),
        ("sas_timestamp", (), "dbt.type_timestamp()"),
        ("sas_float", (), "dbt.type_float()"),
    ],
)
def test_where_dbt_has_a_macro_the_project_macro_calls_it(
    name, arguments, expected
):
    for target in ("bigquery", "duckdb"):
        macro = getattr(_macros(target), name)
        assert str(macro(*arguments)) == expected


def test_a_text_that_prints_differently_with_no_macro_is_flagged(tmp_path):
    """`contains` is a `like ... escape` that BigQuery has no form of; it is
    reported, never left to fail there."""
    code = (
        "proc sql;\ncreate table mi.a as select id from ods.t "
        "where s contains 'x';\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    assert "warehouses: in final:" in report
    assert "ESCAPE" in report


def test_the_two_prints_of_a_tree_are_compared_once_macros_are_written():
    from sqlglot import exp

    from sas_lineage.dbt_project.parts import warehouses

    same = exp.select(
        exp.Extract(this=exp.var("YEAR"), expression=exp.column("d"))
    )
    assert warehouses.differences(same) == []
    assert warehouses.differences(exp.select(exp.CurrentTimestamp())) != []


def test_sqrt_is_guarded_so_a_negative_cannot_raise_in_a_warehouse(built):
    text = (
        built.project
        / "models"
        / "marts"
        / "sqrt_of_a_negative_is_missing.sql"
    ).read_text()
    assert "case" in text.lower() and ">= 0" in text, text
