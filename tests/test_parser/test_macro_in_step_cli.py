"""A macro called inside a step, whose code the reading ran, is no Gap."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_POUNDS = """%macro pounds(pence, out);
  &out = &pence / 100;
%mend pounds;
"""


def _step(body: str, keep: str = "route cost") -> str:
    return f"data mart.t;\n  set src.trips;\n  {body}\n  keep {keep};\nrun;\n"


def _gaps_and_hops(parsed: dict) -> tuple[set, set]:
    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    gaps = {names.get(g["column_id"]) for g in parsed["gaps"]}
    hops = {
        (names[h["mart_column_id"]], names[h["source_column_id"]])
        for h in parsed["lineage_chain"]
    }
    return gaps, hops


@pytest.mark.parametrize(
    "call",
    [
        "%pounds(fare, cost)",
        "%pounds(fare, cost);",
        "if route = 'A' then do; %pounds(fare, cost) end;",
    ],
)
def test_a_macro_that_was_run_leaves_no_gap(parse_jobs, call):
    parsed = parse_jobs({"JOB_A": _POUNDS + _step(call)})
    gaps, hops = _gaps_and_hops(parsed)
    assert not gaps
    assert {("route", "route"), ("cost", "fare")} <= hops


def test_keyword_parameters_are_run_too(parse_jobs):
    code = (
        "%macro pounds(pence=, out=);\n  &out = &pence / 100;\n%mend;\n"
        + _step("%pounds(out=cost, pence=fare)")
    )
    gaps, hops = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert not gaps
    assert ("cost", "fare") in hops


def test_the_same_macro_twice_in_a_step_leaves_no_gap(parse_jobs):
    body = "%pounds(fare, cost)\n  %pounds(tip, extra)"
    code = _POUNDS + _step(body, "route cost extra")
    gaps, hops = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert not gaps
    assert {("cost", "fare"), ("extra", "tip")} <= hops


def test_a_macro_that_calls_a_macro_it_has_leaves_no_gap(parse_jobs):
    code = (
        _POUNDS
        + "%macro money;\n  %pounds(fare, cost)\n%mend;\n"
        + _step("%money")
    )
    gaps, hops = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert not gaps
    assert ("cost", "fare") in hops


def _parse_with_folder(tmp_path, job: str, macro: str) -> dict:
    """sas-parse over one job, with `macro` alone in a macro folder."""
    (tmp_path / "code").mkdir()
    (tmp_path / "macros").mkdir()
    name = macro.split()[1].split("(")[0]
    (tmp_path / "macros" / f"{name}.sas").write_text(macro)
    (tmp_path / "code" / "JOB_A.sas").write_text(job)
    args = ["--code-dir", tmp_path / "code", "--macro-dir"]
    args += [tmp_path / "macros", "--estate", "test", "--output"]
    args += [tmp_path / "p.json", "--report", tmp_path / "r.json"]
    result = CliRunner().invoke(main, [str(a) for a in args])
    assert result.exit_code == 0, result.output
    return json.loads((tmp_path / "p.json").read_text())


def test_a_macro_from_a_macro_folder_leaves_no_gap(tmp_path):
    job = _step("%pounds(fare, cost)")
    gaps, hops = _gaps_and_hops(_parse_with_folder(tmp_path, job, _POUNDS))
    assert not gaps
    assert ("cost", "fare") in hops


def test_a_macro_over_one_kept_as_a_call_keeps_its_gap(tmp_path):
    inner = "%macro inner(c);\n&c + tip\n%mend;\n"
    job = "%macro outer;\n  cost = %inner(fare);\n%mend;\n" + _step(
        "%outer", "route cost tip"
    )
    gaps, hops = _gaps_and_hops(_parse_with_folder(tmp_path, job, inner))
    # `tip` is read inside the call that was kept, so no hop shows it
    assert ("cost", "tip") not in hops
    assert "cost" in gaps


def test_a_macro_that_also_logs_leaves_no_gap(parse_jobs):
    code = (
        "%macro pounds(pence, out);\n  %put NOTE: &pence;\n"
        "  &out = &pence / 100;\n%mend;\n" + _step("%pounds(fare, cost)")
    )
    gaps, hops = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert not gaps
    assert ("cost", "fare") in hops


def test_a_macro_run_in_a_proc_sql_leaves_no_gap(parse_jobs):
    code = (
        "%macro pounds(pence);\n  &pence / 100\n%mend;\n"
        "proc sql;\n  create table mart.t as\n"
        "  select route, %pounds(fare) as cost from src.trips;\n"
        "quit;\n"
    )
    gaps, hops = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert not gaps
    assert ("cost", "fare") in hops


@pytest.mark.parametrize(
    "code",
    [
        pytest.param(
            "%macro money;\n  %nowhere(fare)\n  cost = fare;\n%mend;\n"
            + _step("%money"),
            id="calls a macro not found",
        ),
        pytest.param(
            "%macro money;\n  %nowhere\n  cost = fare;\n%mend;\n"
            + _step("%money"),
            id="calls a macro not found, no semicolon",
        ),
        pytest.param(
            "%macro money;\n  %if &rate = 1 %then %do;\n  cost = fare;\n"
            "  %end;\n%mend;\n" + _step("%money"),
            id="condition not worked out",
        ),
        pytest.param(
            _step("%pounds(fare, cost)") + _POUNDS,
            id="defined after the call",
        ),
        pytest.param(
            _POUNDS
            + "%macro pounds(pence, out);\n  &out = &pence;\n%mend;\n"
            + _step("%pounds(fare, cost)"),
            id="defined twice",
        ),
        pytest.param(
            _POUNDS + _step("%pounds(fare, cost)\n  %pounds(a, b, c)"),
            id="second call not worked out",
        ),
        pytest.param(
            _POUNDS + _step("%pounds(fare, cost) %pounds(a, b, c)"),
            id="one of two calls on a line not worked out",
        ),
    ],
)
def test_a_macro_that_was_not_run_whole_keeps_its_gap(parse_jobs, code):
    gaps, _ = _gaps_and_hops(parse_jobs({"JOB_A": code}))
    assert gaps


def test_a_call_of_unknown_code_leaves_no_copy_but_a_gap(parse_jobs):
    """The macro may assign, rename or drop any column (`route = depot;`),
    so not even a column the step only copies has a certain source."""
    body = "%nowhere(fare, cost)\n  w = tip;"
    parsed = parse_jobs({"JOB_A": _step(body, "route cost w")})
    assert not parsed["lineage_chain"]
    (gap,) = parsed["gaps"]
    assert gap["reason"] == "macro_not_supplied"
    assert gap["column_id"] is None
    assert gap["source_table_ids"]
