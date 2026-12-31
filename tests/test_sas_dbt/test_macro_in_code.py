"""Macro functions of SAS in open code (#227), through `sas-dbt`. What a
Stub says of them, and what they give where every argument is known."""

import pytest

from sas_lineage.macro_words import FUNCTIONS

from .conftest import run_sas_dbt

HEAD = "libname ods '/data/ods';\n"


def _report(tmp_path, body):
    result, project = run_sas_dbt({"a.sas": HEAD + body}, tmp_path)
    assert result.exit_code == 0, result.output
    return (project / "report.md").read_text()


def test_no_function_built_into_sas_is_found_nowhere(tmp_path):
    body = "".join(
        f"data work.t_{name}; set ods.t; y = %{name}(&q); run;\n"
        for name in sorted(FUNCTIONS)
    )

    assert "found nowhere" not in _report(tmp_path, body)


@pytest.mark.parametrize(
    "call",
    [
        "%eval(&q + 1)",
        "%upcase(&q)",
        "%eval(2 * &q)",
        "%sysfunc(compress(&q))",
    ],
)
def test_a_stub_names_the_argument_that_is_not_known(tmp_path, call):
    body = f"data work.out; set ods.t; y = {call}; run;\n"

    assert "&q is not known" in _report(tmp_path, body)


WORKED = """\
%let d = 5;
data mi.worked;
  set ods.t;
  square = x * %eval(&d*&d);
  less = x - %eval((&d - 1) * 2);
  big = %eval(&d > 4);
run;
"""


def test_eval_of_whole_numbers_is_worked_out(build_programs):
    built = build_programs(
        {"worked.sas": HEAD + WORKED},
        {"ods.t": [{"x": 2}, {"x": 3}]},
    )

    assert built.build.returncode == 0, built.build.stdout
    rows = sorted(built.rows("worked"), key=lambda r: r["x"])
    assert rows == [
        {"x": 2, "square": 50, "less": -6, "big": 1},
        {"x": 3, "square": 75, "less": -5, "big": 1},
    ]


# Integer division, blanks around an argument, a negative result (`5--3` is a
# comment in SQL) and a number past what SAS counts with.
@pytest.mark.parametrize(
    "call",
    ["%eval(7 / 2)", "%eval( 2 + 1 )", "5-%eval(-3)", "%eval(9999999999+1)"],
)
def test_a_call_whose_result_is_not_certain_stays_a_stub(tmp_path, call):
    body = f"data work.out; set ods.t; y = {call}; run;\n"

    assert "is not worked out here" in _report(tmp_path, body)
