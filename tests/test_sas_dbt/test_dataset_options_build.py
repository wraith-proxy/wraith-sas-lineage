"""Data set options through `sas-dbt` and DuckDB, on a table whose columns
the code does not name (`ods.trip`) and on one it does (`work.known`), for
an input data set and an output data set.

SAS's page for RENAME=: "If you use RENAME= with WHERE processing such as a
WHERE statement or a WHERE= data set option, the new name is applied before
the data is processed. You must use the new name in the WHERE expression."
and "The DROP= and KEEP= data set options are applied before RENAME=."
https://support.sas.com/documentation/cdl/en/ledsoptsref/69751/HTML/default/p09ikb01zz9knnn16y401utyq4un.htm

Rows are worked out by hand: a missing number is lower than any number, so
`delay_mins > 3` leaves trips 1, 2 and 5.
"""

import pytest

from .conftest import run_sas_dbt

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "driver": "Ann", "delay_mins": 5},
    {"trip_id": 2, "route_id": "R1", "driver": "Bob", "delay_mins": 9},
    {"trip_id": 3, "route_id": "R2", "driver": "Cy", "delay_mins": 2},
    {"trip_id": 4, "route_id": "R2", "driver": "Dee", "delay_mins": None},
    {"trip_id": 5, "route_id": None, "driver": "Eve", "delay_mins": 4},
]


def pick(names, rows=(1, 2, 3, 4, 5), rename=None):
    rename = rename or {}
    return [{rename.get(n, n): TRIPS[i - 1][n] for n in names} for i in rows]


ALL = ["trip_id", "route_id", "driver", "delay_mins"]
CASES = {
    "keep": ("keep=trip_id delay_mins", pick(["trip_id", "delay_mins"])),
    "drop": ("drop=driver route_id", pick(["trip_id", "delay_mins"])),
    "rename": (
        "rename=(delay_mins=late)",
        pick(ALL, rename={"delay_mins": "late"}),
    ),
    "where": ("where=(delay_mins > 3)", pick(ALL, rows=(1, 2, 5))),
    "keep_where": (
        "keep=trip_id delay_mins where=(delay_mins > 3)",
        pick(["trip_id", "delay_mins"], rows=(1, 2, 5)),
    ),
    "keep_rename": (
        "keep=trip_id delay_mins rename=(delay_mins=late)",
        pick(["trip_id", "delay_mins"], rename={"delay_mins": "late"}),
    ),
    "drop_rename": (
        "drop=driver rename=(delay_mins=late)",
        pick(
            ["trip_id", "route_id", "delay_mins"],
            rename={"delay_mins": "late"},
        ),
    ),
    "drop_where": (
        "drop=driver where=(route_id = 'R1')",
        pick(["trip_id", "route_id", "delay_mins"], rows=(1, 2)),
    ),
    "rename_where": (
        "rename=(delay_mins=late) where=(late > 3)",
        pick(ALL, rows=(1, 2, 5), rename={"delay_mins": "late"}),
    ),
    "case_only_rename": (
        "rename=(delay_mins=Delay_Mins)",
        pick(ALL, rename={"delay_mins": "Delay_Mins"}),
    ),
    "swap_where": (
        "rename=(route_id=driver driver=route_id) where=(driver = 'R1')",
        pick(
            ALL,
            rows=(1, 2),
            rename={"route_id": "driver", "driver": "route_id"},
        ),
    ),
}
SOURCES = {"u": "ods.trip", "k": "work.known"}


def known(case):
    return (
        f"proc sql;\n create table work.known_{case} as select trip_id,"
        " route_id, driver, delay_mins from ods.trip;\nquit;\n"
    )


def programs():
    found = {}
    for key, source in SOURCES.items():
        for name, (options, _) in CASES.items():
            for side in ("in", "out"):
                case = f"{side}_{key}_{name}"
                table = source if key == "u" else f"{source}_{case}"
                prefix = known(case) if key == "k" else ""
                shaped = (
                    f"{table}({options}) out=mi.{case}"
                    if side == "in"
                    else f"{table} out=mi.{case}({options})"
                )
                found[f"{case}.sas"] = (
                    f"{prefix}proc sort data={shaped};\n by trip_id;\nrun;\n"
                )
    return found


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(programs(), {"ods.trip": TRIPS})


def ordered(rows):
    return sorted(rows, key=lambda r: tuple(str(v) for v in r.values()))


@pytest.mark.parametrize("name", CASES)
@pytest.mark.parametrize("side", ["in", "out"])
@pytest.mark.parametrize("key", SOURCES)
def test_options_apply_in_the_order_keep_rename_where(built, key, side, name):
    got = built.rows(f"{side}_{key}_{name}")
    want = CASES[name][1]
    assert ordered(got) == ordered(want)
    assert list(got[0]) == list(want[0]) or set(got[0]) == set(want[0])


def stub_of(tmp_path, text):
    result, project = run_sas_dbt({"x.sas": text}, tmp_path)
    assert result.exit_code == 0, result.output
    return next((project / "models/stubs").glob("*.sql")).read_text()


@pytest.mark.parametrize("side", ["in", "out"])
def test_a_where_on_an_old_name_is_not_sas_and_is_a_stub(tmp_path, side):
    options = "rename=(delay_mins=late) where=(delay_mins > 3)"
    shaped = (
        f"ods.trip({options}) out=mi.x"
        if side == "in"
        else f"ods.trip out=mi.x({options})"
    )
    text = f"proc sort data={shaped};\n by trip_id;\nrun;\n"
    stub = stub_of(tmp_path, text)
    assert "Stub:" in stub and "delay_mins" in stub and "new name" in stub


def test_a_where_on_a_dropped_column_is_a_stub(tmp_path):
    text = (
        "proc sort data=ods.trip(drop=driver where=(driver = 'Ann'))"
        " out=mi.x;\n by trip_id;\nrun;\n"
    )
    assert "driver" in stub_of(tmp_path, text)


def test_a_new_name_that_a_kept_column_has_is_a_stub(tmp_path):
    text = (
        "proc sort data=ods.trip(keep=trip_id delay_mins"
        " rename=(delay_mins=trip_id)) out=mi.x;\n by trip_id;\nrun;\n"
    )
    assert "trip_id" in stub_of(tmp_path, text)


def test_where_option_and_where_statement_on_a_proc_are_a_stub(tmp_path):
    text = (
        "proc sort data=ods.trip(where=(delay_mins > 3)) out=mi.x;\n"
        " by trip_id;\n where route_id = 'R1';\nrun;\n"
    )
    stub = stub_of(tmp_path, text)
    assert "where" in stub and "not for a PROC" in stub


def test_the_where_statement_alone_sees_the_new_names(tmp_path):
    text = (
        "proc sort data=ods.trip(rename=(delay_mins=late)) out=mi.x;\n"
        " by trip_id;\n where late > 3;\nrun;\n"
    )
    result, project = run_sas_dbt({"x.sas": text}, tmp_path)
    assert result.exit_code == 0, result.output
    assert not list((project / "models/stubs").glob("*.sql"))
