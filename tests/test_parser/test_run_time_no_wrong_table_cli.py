"""Run-time code: no wrong table and no silent table (#318)."""

import json

import pytest

_LIBS = "libname raw '/d/raw';\nlibname mart '/d/mart';\n"
_ROWS = "data work.t;\n  input name $;\n  datalines;\nzed\nabc\n;\nrun;\n"
_PICK = "data _null_; set work.t; call symputx('t', name); run;\n"
_COPY = "data mart.out; set raw.&t(keep=v); run;\n"


def _parse(parse_jobs, code: str) -> dict:
    return parse_jobs({"JOB_A": _LIBS + code})


def _raw(parsed: dict) -> set[str]:
    return {
        t["name"].lower()
        for t in parsed["tables"]
        if t["libref"].lower() == "raw"
    }


def _gaps(parsed: dict) -> str:
    return "\n".join(g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize(
    "option", ["obs=1", "obs=1 nodate", "firstobs=2", "obs=&n"]
)
def test_rows_a_system_option_may_cut_are_not_trusted(parse_jobs, option):
    parsed = _parse(parse_jobs, f"options {option};\n{_ROWS}{_PICK}{_COPY}")
    assert not _raw(parsed) & {"abc", "zed"}
    assert _gaps(parsed)


def test_a_table_made_under_a_limit_stays_cut(parse_jobs):
    code = f"options obs=1;\n{_ROWS}options obs=max;\n{_PICK}{_COPY}"
    assert not _raw(_parse(parse_jobs, code)) & {"abc", "zed"}


def test_a_limit_lifted_before_the_rows_changes_nothing(parse_jobs):
    code = f"options obs=1;\noptions obs=max;\n{_ROWS}{_PICK}{_COPY}"
    assert _raw(_parse(parse_jobs, code)) == {"abc"}


@pytest.mark.parametrize(
    "call",
    [
        "call execute('data mart.' || name || '; set raw.base; run;');",
        "call execute(cats('data mart.', name, '; set raw.base; run;'));",
    ],
)
def test_a_table_built_from_data_is_listed(parse_jobs, tmp_path, call):
    _parse(parse_jobs, f"data _null_; set raw.list; {call} run;\n")
    report = json.loads((tmp_path / "r.json").read_text())
    (write,) = report["unread_unsettled_writes"]
    assert write["name"] == "mart.*"
    assert write["missing"] == "a value made from data"


def test_a_read_of_a_table_built_from_data_gets_a_gap(parse_jobs):
    build = "call execute('data mart.n_' || name || '; set raw.base; run;');"
    code = (
        f"data _null_; set raw.list; {build} run;\n"
        "data mart.out; set mart.n_north(keep=v); run;\n"
    )
    assert "made from data" in _gaps(_parse(parse_jobs, code))


@pytest.mark.parametrize(
    "late",
    [
        "data work.&nm; x = 1; run;\n",
        "%macro later(n); data work.&n; x = 1; run; %mend;\n",
    ],
)
def test_an_unsettled_write_after_the_read_leaves_the_rows(parse_jobs, late):
    parsed = _parse(parse_jobs, f"{_ROWS}{_PICK}{_COPY}{late}")
    assert _raw(parsed) >= {"abc"}


def test_an_unsettled_write_before_the_read_disqualifies(parse_jobs):
    early = "data work.&nm; input name $; datalines;\nqq\n;\nrun;\n"
    parsed = _parse(parse_jobs, f"{_ROWS}{early}{_PICK}{_COPY}")
    assert not _raw(parsed) & {"abc", "zed"}
