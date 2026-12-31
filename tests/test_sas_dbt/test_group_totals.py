"""A running total, a held highest or lowest value, and `indsname=`.

Expected rows are worked out by hand from SAS's rules: a missing number is
lower than any number, `a + b` is missing when either is, and the sum
statement `a + b;` skips a missing value.
"""

import pytest

from .conftest import Built, dbt_build, run_sas_dbt, write_inputs


def _trip(route, day, fare):
    return {"route": route, "day": day, "fare": fare}


# R1 ties on the sort, R2 starts missing, R3 has one row, R4 is all
# missing and R5 is missing in the middle
TRIPS = [
    _trip("R1", 1, 5),
    _trip("R1", 1, 7),
    _trip("R1", 2, 3),
    _trip("R2", 1, ""),
    _trip("R2", 2, 4),
    _trip("R2", 3, 9),
    _trip("R3", 1, 6),
    _trip("R4", 1, ""),
    _trip("R4", 2, ""),
    _trip("R5", 1, 2),
    _trip("R5", 2, ""),
    _trip("R5", 3, 8),
]
STOPS = [{"route": "S1"}]

HEAD = """\
libname src '/s';
libname mart '/m';
proc sort data=src.trips(keep=route day fare) out=work.s;
  by route day;
run;
"""


def _by_route(name, body, columns):
    return (
        f"data mart.{name};\n  set work.s; by route; {body}\n"
        f"  if last.route then output;\n  keep route {columns};\nrun;\n"
    )


PROGRAM = HEAD + (
    _by_route(
        "totals",
        "retain total;\n  if first.route then total = 0;\n"
        "  total = total + fare;",
        "total",
    )
    + _by_route(
        "tops",
        "retain top;\n  if first.route then top = fare;\n"
        "  if fare > top then top = fare;",
        "top",
    )
    + _by_route(
        "lows",
        "retain low;\n  if first.route then low = fare;\n"
        "  if fare < low then low = fare;",
        "low",
    )
    # the same two written the other way round, and a start other than 0
    + _by_route(
        "turned",
        "retain top low;\n  if first.route then top = fare;\n"
        "  if first.route then low = fare;\n"
        "  if top < fare then top = fare;\n"
        "  if low > fare then low = fare;",
        "top low",
    )
    + _by_route(
        "shifted",
        "retain total 7;\n  if first.route then total = 100;\n"
        "  total = fare + total;\n  twice = total * 2;",
        "total twice",
    )
    + """\
data mart.grand;
  set src.trips(keep=route day fare) end=done;
  retain n 0 days 100;
  n = n + 1;
  days = days + day;
  seen + fare;
  if done then output;
  keep n days seen;
run;
data mart.gaps;
  set work.s end=done;
  retain total 0;
  total = total + fare;
  if done;
  keep total;
run;
data mart.t;
  set src.trips(keep=route) src.stops(keep=route) indsname=whence;
  source = whence;
run;
data mart.one;
  set src.stops(keep=route) indsname=whence;
  source = whence;
run;
data mart.own;
  set work.s(keep=route) indsname=whence;
  source = whence;
  if route = 'R3';
run;
"""
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    result, project = run_sas_dbt(
        {"p.sas": PROGRAM}, tmp_path_factory.mktemp("totals")
    )
    assert result.exit_code == 0, result.output
    assert not list(project.rglob("models/stubs/*.sql")), result.output
    write_inputs(project, {"src.trips": TRIPS, "src.stops": STOPS})
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout
    return Built(project, result.output, done)


def _by(rows, *columns):
    return {r["route"]: tuple(r[c] for c in columns) for r in rows}


def test_a_total_stays_missing_after_a_missing_value(built):
    # R1 5+7+3, R3 6; R2, R4 and R5 each add a missing fare
    assert _by(built.rows("totals"), "total") == {
        "R1": (15,),
        "R2": (None,),
        "R3": (6,),
        "R4": (None,),
        "R5": (None,),
    }


def test_a_missing_start_is_replaced_by_any_higher_number(built):
    # R2: missing, then 4 > missing, then 9. R5: missing is never higher
    assert _by(built.rows("tops"), "top") == {
        "R1": (7,),
        "R2": (9,),
        "R3": (6,),
        "R4": (None,),
        "R5": (8,),
    }


def test_a_missing_value_replaces_the_lowest_and_stays(built):
    # R2: missing, and no number is lower. R5: 2, missing < 2, then
    # 8 is not lower than missing
    assert _by(built.rows("lows"), "low") == {
        "R1": (3,),
        "R2": (None,),
        "R3": (6,),
        "R4": (None,),
        "R5": (None,),
    }


def test_a_comparison_may_be_written_either_way_round(built):
    assert _by(built.rows("turned"), "top", "low") == {
        "R1": (7, 3),
        "R2": (9, None),
        "R3": (6, 6),
        "R4": (None, None),
        "R5": (8, None),
    }


def test_a_total_starts_from_the_number_it_is_reset_to(built):
    assert _by(built.rows("shifted"), "total", "twice") == {
        "R1": (115, 230),
        "R2": (None, None),
        "R3": (106, 212),
        "R4": (None, None),
        "R5": (None, None),
    }


def test_end_writes_the_total_over_the_whole_table(built):
    # 12 rows; days 4+6+1+3+6 = 20; fares 15+13+6+10 = 44
    assert built.rows("grand") == [{"n": 12, "days": 120, "seen": 44}]
    assert built.rows("gaps") == [{"total": None}]


def test_indsname_is_the_table_of_each_row(built):
    rows = built.rows("t")
    assert sorted((r["route"], r["source"]) for r in rows) == sorted(
        [(t["route"], "SRC.TRIPS") for t in TRIPS] + [("S1", "SRC.STOPS")]
    )
    assert list(rows[0]) == ["route", "source"]
    assert built.rows("one") == [{"route": "S1", "source": "SRC.STOPS"}]
    assert built.rows("own") == [{"route": "R3", "source": "WORK.S"}]


def test_another_column_of_the_last_row_needs_a_sort_without_ties(tmp_path):
    # which of R1's rows of day 1 is last is not settled
    program = HEAD + _by_route(
        "t",
        "retain total;\n  if first.route then total = 0;\n"
        "  total = total + fare;",
        "day total",
    )
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"src.trips": TRIPS[:2]})

    done = dbt_build(project)

    assert done.returncode != 0
    assert "unique" in done.stdout


GROUP = "set work.s; by route; "
LAST = " if last.route then output; keep route total;"
START = "retain total; if first.route then total = 0; "


@pytest.mark.parametrize(
    "step",
    [
        # two kept values that feed each other
        GROUP + "retain total other; if first.route then total = 0;"
        " if first.route then other = 0; total = total + other;"
        " other = other + total;" + LAST,
        # a reset in the middle
        GROUP + START + "total = total + fare;"
        " if fare > 5 then total = 0;" + LAST,
        # an update under another condition
        GROUP + START + "if day > 1 then total = total + fare;" + LAST,
        # on the way through, where rows tie
        GROUP + START + "total = total + fare;",
        GROUP + START + "total = total + fare; output;"
        " if last.route then output;",
        GROUP + "retain total; if first.route then total = fare;"
        " if fare >= total then total = fare;" + LAST,
        GROUP + "retain total; if first.route then total = fare;"
        " if fare <= total then total = fare;" + LAST,
        # starts that are not the first row's value or a number
        GROUP + "retain total; if first.route then total = 0;"
        " if fare > total then total = fare;" + LAST,
        GROUP + "retain total; if first.route then total = fare;"
        " total = total + fare;" + LAST,
        GROUP + "retain total; total = total + fare;" + LAST,
        GROUP + "retain total 0; total = total + fare;" + LAST,
        # updated twice, or read before the update
        GROUP + START + "total = total + fare; total = total + fare;" + LAST,
        GROUP + "retain total; if first.route then total = fare;"
        " was = total; if fare > total then total = fare;" + LAST,
        # the last row chosen by more than last.
        GROUP + START + "total = total + fare;"
        " if last.route and total > 5 then output; keep route total;",
        # end= for anything but a total written on the last row
        "set work.s end=done; if done;",
        "set work.s end=done; retain total 0; total = total + fare;"
        " flag = done;",
        "set work.s end=done; total + fare; if done or total > 1;",
    ],
)
def test_a_form_that_is_not_one_of_these_is_a_stub(tmp_path, step):
    result, project = run_sas_dbt(
        {"p.sas": HEAD + f"data mart.t; {step} run;\n"}, tmp_path
    )

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()


MORE = [{"route": "R9", "fare": 100}, {"route": "R0", "fare": 1}]
BOTH = "set src.trips(keep=route day fare) src.more(keep=route fare)"
NONE = "src.trips(keep=route fare where=(route = 'no'))"
SOME = "src.trips(keep=route fare)"
STACKED = (
    "  retain n 0 total 0 top low 4;\n"
    "  n = n + 1;\n  total = total + fare;\n  seen + fare;\n"
    "  top = max(top, fare);\n  low = min(fare, low);\n"
    "  if done then output;\n  keep n total seen top low;\nrun;\n"
)

FORMS = HEAD + (
    _by_route(
        "tops",
        "retain top;\n  if first.route then top = fare;\n"
        "  top = max(top, fare);",
        "top",
    )
    + _by_route(
        "lows",
        "retain low;\n  if first.route then low = .;\n"
        "  low = min(fare, low);",
        "low",
    )
    + _by_route(
        "floors",
        "retain top;\n  if first.route then top = 8;\n"
        "  top = max(top, fare);",
        "top",
    )
    # whole groups are dropped ahead of what is kept
    + _by_route(
        "some",
        "if route ne 'R2';\n  if route = 'R4' then delete;\n"
        "  retain total top;\n  if first.route then total = 0;\n"
        "  if first.route then top = fare;\n"
        "  if fare > top then top = fare;\n  total = total + fare;",
        "total top",
    )
    + f"data mart.both;\n  {BOTH} end=done;\n" + STACKED
    + f"data mart.left;\n  set {SOME} {NONE} end=done;\n" + STACKED
    + f"data mart.right;\n  set {NONE} {SOME} end=done;\n" + STACKED
    + f"data mart.neither;\n  set {NONE} {NONE} end=done;\n" + STACKED
)  # fmt: skip


@pytest.fixture(scope="module")
def forms(tmp_path_factory):
    result, project = run_sas_dbt(
        {"p.sas": FORMS}, tmp_path_factory.mktemp("forms")
    )
    assert result.exit_code == 0, result.output
    assert not list(project.rglob("models/stubs/*.sql")), result.output
    write_inputs(project, {"src.trips": TRIPS, "src.more": MORE})
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout
    return Built(project, result.output, done)


def test_max_and_min_skip_a_missing_value(forms):
    assert _by(forms.rows("tops"), "top") == {
        "R1": (7,),
        "R2": (9,),
        "R3": (6,),
        "R4": (None,),
        "R5": (8,),
    }
    assert _by(forms.rows("lows"), "low") == {
        "R1": (3,),
        "R2": (4,),
        "R3": (6,),
        "R4": (None,),
        "R5": (2,),
    }


def test_max_starts_from_the_number_it_is_reset_to(forms):
    assert _by(forms.rows("floors"), "top") == {
        "R1": (8,),
        "R2": (9,),
        "R3": (8,),
        "R4": (8,),
        "R5": (8,),
    }


def test_a_condition_on_the_by_variable_drops_whole_groups(forms):
    assert _by(forms.rows("some"), "total", "top") == {
        "R1": (15, 7),
        "R3": (6, 6),
        "R5": (None, 8),
    }


def test_end_is_the_last_row_of_all_the_tables_set(forms):
    # 12 trips of fares 44, four of them missing, then 100 and 1
    assert forms.rows("both") == [
        {"n": 14, "total": None, "seen": 145, "top": 100, "low": 1}
    ]
    one = [{"n": 12, "total": None, "seen": 44, "top": 9, "low": 2}]
    assert forms.rows("left") == one
    assert forms.rows("right") == one
    assert forms.rows("neither") == []


def test_a_kept_variable_that_a_later_table_has_fails_the_build(tmp_path):
    program = f"data mart.t; set src.trips src.more end=done; {STACKED}"
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    more = [{**row, "total": 1} for row in MORE]
    write_inputs(project, {"src.trips": TRIPS, "src.more": more})

    assert dbt_build(project).returncode != 0


KEPT = START + "total = total + fare;" + LAST
TWO = "set work.s src.more end=done; "


@pytest.mark.parametrize(
    "step",
    [
        # rows dropped from inside a group
        GROUP + "if fare > 0; " + KEPT,
        "set work.s; by route day; if day > 1; " + KEPT,
        # what runs over the groups sees the dropped ones
        GROUP + "if route ne 'R2'; was = lag(fare); " + KEPT,
        GROUP + "if route ne 'R2'; total + fare;" + LAST,
        "set work.s end=done; if route ne 'R2'; total + fare; if done;",
        # end= on several tables, for more than a total on the last row
        TWO + "total + fare; if done; keep total route;",
        TWO + "was = lag(fare); total + was; if done; keep total;",
        TWO + "total + fare;",
        TWO + "retain total; if fare > total then total = fare; if done;",
        "set work.s src.more end=done; by route; total + fare;" + LAST,
        # max that is not of the value kept and one other, in one group
        GROUP + "retain total; total = max(total, fare);" + LAST,
        GROUP + START + "total = max(total, fare, day);" + LAST,
        GROUP + START + "total = max(total, fare); total = max(total, day);"
        + LAST,
        GROUP + START + "total = max(fare, day);" + LAST,
    ],
)  # fmt: skip
def test_a_form_whose_rows_are_not_settled_is_a_stub(tmp_path, step):
    result, project = run_sas_dbt(
        {"p.sas": HEAD + f"data mart.t; {step} run;\n"}, tmp_path
    )

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()


def test_a_stub_says_why_the_dropped_rows_matter(tmp_path):
    program = HEAD + f"data mart.t; {GROUP} if fare > 0; {KEPT} run;\n"
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output

    assert "by variable" in (project / "models/stubs/t.sql").read_text()


def _summed(body, columns):
    return HEAD + (
        "data mart.t;\n  set work.s; by route;\n"
        f"  if first.route then total = 0;\n  {body}\n"
        f"  if last.route then output;\n  keep route {columns};\nrun;\n"
    )


@pytest.mark.parametrize("trips", [TRIPS, TRIPS[::-1]])
def test_a_sum_statement_kept_on_the_last_row_allows_ties(tmp_path, trips):
    # rows of R1 tie on the sort, and the total is the same whichever is last
    body = (
        "if first.route then big = 100;\n  total + fare;\n"
        "  if fare > 4 then big + fare;\n  half = total / 2;"
    )
    result, project = run_sas_dbt(
        {"p.sas": _summed(body, "total big half")}, tmp_path
    )
    assert result.exit_code == 0, result.output
    write_inputs(project, {"src.trips": trips})

    done = dbt_build(project)

    assert done.returncode == 0, done.stdout
    assert _by(Built(project, "").rows("t"), "total", "big", "half") == {
        "R1": (15, 112, 7.5),
        "R2": (13, 109, 6.5),
        "R3": (6, 106, 3),
        "R4": (0, 100, 0),
        "R5": (10, 108, 5),
    }


@pytest.mark.parametrize(
    "body, columns",
    [
        # a column of whichever of the tied rows comes last
        ("total + fare;", "day total"),
        ("total + fare;\n  was = fare;", "total was"),
        ("total + fare;\n  before = lag(fare);", "total before"),
    ],
)
def test_a_sum_statement_beside_what_ties_decide_is_tested(
    tmp_path, body, columns
):
    result, project = run_sas_dbt({"p.sas": _summed(body, columns)}, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"src.trips": TRIPS[:2]})

    done = dbt_build(project)

    assert done.returncode != 0
    assert "unique" in done.stdout


def test_a_total_over_all_the_groups_so_far_allows_ties(tmp_path):
    # no first. starts n again: at a last row it counts every row up to it
    result, project = run_sas_dbt(
        {"p.sas": _summed("total + fare;\n  n + 1;", "total n")}, tmp_path
    )
    assert result.exit_code == 0, result.output
    write_inputs(project, {"src.trips": TRIPS[::-1]})

    done = dbt_build(project)

    assert done.returncode == 0, done.stdout
    assert _by(Built(project, "").rows("t"), "total", "n") == {
        "R1": (15, 3),
        "R2": (13, 6),
        "R3": (6, 7),
        "R4": (0, 9),
        "R5": (10, 12),
    }
