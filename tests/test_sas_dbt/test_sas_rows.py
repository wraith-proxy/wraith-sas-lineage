"""PROC SQL gives the rows SAS gives.

One folder of small targets is built three times on DuckDB and each final
table is compared with what SAS gives, worked out by hand from SAS's
rules, never from our output: a missing number is lower than every number
and equal to another missing one, a comparison is always true or false, a
blank text is missing, trailing blanks do not count, dividing by zero gives
a missing value, `sum`, `max` and `min` over columns skip missing values,
and missing values sort first.

1. As written: every target must match.
2. With the rewrite of SAS words to SQL text switched off.
3. With the changes to the tree switched off (and the column qualifier).

In 2 and 3 each target that depends on a rewrite must not match, so each
rewrite is shown to be needed. Targets that SQL already gets right are
controls: they match in all three.
"""

import duckdb
import pytest

from sas_lineage.dbt_project import fold
from sas_lineage.translator import proc_sql_query, sas_rows, sas_sql_text

from .conftest import check_sas

TRIPS = """\
trip_id,route_id,delay,km,note,start_day,end_day
1,R1,3,12.0,late,2026-01-05,2026-01-08
2,R1,,5.0,"   ",2026-01-10,2026-01-10
3,R2,7,,ok,2026-02-01,2026-02-04
4,R2,7,3.5,,,2026-02-10
5,R3,0,4.0,"late ",2026-03-01,2026-03-31
6,R3,12,6.0,bad,2026-03-15,2026-03-20
7,R4,,1.0,x,2026-04-01,2026-04-02
"""
CAP = """\
delay,label
7,seven
,none
0,zero
"""
STOP = """\
id,Stop Name
1,North
2,South
"""
PING = """\
id,seen_at
1,2026-03-01 09:59:59
2,2026-03-01 10:00:00
3,2026-03-01 10:00:01
"""

# name: (select, expected csv lines, differs when SAS rules are not applied)
CASES: dict[str, tuple[str, list[str], bool]] = {}


def case(name, query, expected, differs=True):
    CASES[name] = (query, expected, differs)


def ids(*numbers):
    return ["trip_id", *map(str, numbers)]


case("t_lt", "select trip_id from ods.trip where delay < 5", ids(1, 2, 5, 7))
case("t_le", "select trip_id from ods.trip where delay le 3", ids(1, 2, 5, 7))
case(
    "t_ne", "select trip_id from ods.trip where delay ne 7", ids(1, 2, 5, 6, 7)
)
case(
    "t_not_equal_signs",
    "select trip_id from ods.trip where delay ^= 7 and delay ~= 12 "
    "and delay ¬= 0 and delay <> 3",
    ids(2, 7),
)
case(
    "t_words",
    "select trip_id from ods.trip where delay lt 5 and km ge 4",
    ids(1, 2, 5),
)
case(
    "t_gt_columns",
    "select trip_id from ods.trip where km > delay",
    ids(1, 2, 5, 7),
)
case(
    "t_ge_columns",
    "select trip_id from ods.trip where delay >= km",
    ids(3, 4, 6),
)
case(
    "t_gt_control",
    "select trip_id from ods.trip where delay > 3",
    ids(3, 4, 6),
    differs=False,
)
case(
    "t_not_between",
    "select trip_id from ods.trip where delay not between 0 and 5",
    ids(2, 3, 4, 6, 7),
)
case(
    "t_not_in",
    "select trip_id from ods.trip where delay not in (3, 7)",
    ids(2, 5, 6, 7),
)
case(
    "t_in_missing",
    "select trip_id from ods.trip where delay in (3, .)",
    ids(1, 2, 7),
)
case(
    "t_not_paren",
    "select trip_id from ods.trip where not (delay > 5)",
    ids(1, 2, 5, 7),
)
case(
    "t_case",
    "select trip_id, case when delay < 5 then 'quick' else 'slow' end "
    "as speed from ods.trip",
    [
        "trip_id,speed",
        "1,quick",
        "2,quick",
        "3,slow",
        "4,slow",
        "5,quick",
        "6,slow",
        "7,quick",
    ],
)
case(
    "t_simple_case",
    "select trip_id, case delay when 7 then 'seven' when . then 'none' "
    "else 'other' end as d from ods.trip",
    [
        "trip_id,d",
        "1,other",
        "2,none",
        "3,seven",
        "4,seven",
        "5,other",
        "6,other",
        "7,none",
    ],
)
case(
    "t_having",
    "select route_id from ods.trip group by route_id having min(delay) < 5",
    ["route_id", "R1", "R3", "R4"],
)
case(
    "t_flag",
    "select trip_id, delay < 5 as quick from ods.trip",
    [
        "trip_id,quick",
        "1,1",
        "2,1",
        "3,0",
        "4,0",
        "5,1",
        "6,0",
        "7,1",
    ],
)
case(
    "t_join_missing_keys",
    "select t.trip_id, c.label from ods.trip as t "
    "inner join ods.cap as c on t.delay = c.delay",
    [
        "trip_id,label",
        "2,none",
        "7,none",
        "3,seven",
        "4,seven",
        "5,zero",
    ],
)
case(
    "t_trailing_blank",
    "select trip_id from ods.trip where note = 'late '",
    ids(1, 5),
)
case(
    "t_blank_text",
    "select trip_id from ods.trip where note = ' '",
    ids(2, 4),
)
case(
    "t_is_missing_text",
    "select trip_id from ods.trip where note is missing",
    ids(2, 4),
)
case(
    "t_is_not_missing_text",
    "select trip_id from ods.trip where note is not missing",
    ids(1, 3, 5, 6, 7),
)
case(
    "t_is_missing_number",
    "select trip_id from ods.trip where delay is missing and delay < 5",
    ids(2, 7),
)
case(
    "t_equals_dot",
    "select trip_id from ods.trip where delay = .",
    ids(2, 7),
)
case(
    "t_not_equals_dot",
    "select trip_id from ods.trip where delay ne .",
    ids(1, 3, 4, 5, 6),
)
case(
    "t_count",
    "select route_id, count(note) as c, count(*) as n, avg(delay) as a, "
    "sum(delay) as s from ods.trip group by route_id",
    [
        "route_id,c,n,a,s",
        "R1,1,2,3,3",
        "R2,1,2,7,14",
        "R3,2,2,6,12",
        "R4,1,1,,",
    ],
    differs=False,
)
case(
    "t_across_columns",
    "select trip_id, max(delay, km) as hi, min(delay, km) as lo, "
    "sum(delay, km) as tot from ods.trip",
    [
        "trip_id,hi,lo,tot",
        "1,12,3,15",
        "2,5,5,5",
        "3,7,7,7",
        "4,7,3.5,10.5",
        "5,4,0,4",
        "6,12,6,18",
        "7,1,1,1",
    ],
)
case(
    "t_divide",
    "select trip_id, km / delay as per from ods.trip",
    [
        "trip_id,per",
        "1,4",
        "2,",
        "3,",
        "4,0.5",
        "5,",
        "6,0.5",
        "7,",
    ],
)
case(
    "t_divide_literal",
    "select trip_id, km / 2 as half from ods.trip",
    [
        "trip_id,half",
        "1,6",
        "2,2.5",
        "3,",
        "4,1.75",
        "5,2",
        "6,3",
        "7,0.5",
    ],
    differs=False,
)
case(
    "t_calculated",
    "select trip_id, delay * 2 as dbl from ods.trip where calculated dbl > 10",
    ["trip_id,dbl", "3,14", "4,14", "6,24"],
)
case(
    "t_calculated_brackets",
    "select trip_id, delay + km as s, calculated s * 2 as s2 "
    "from ods.trip where trip_id in (1, 4, 5)",
    ["trip_id,s,s2", "1,15,30", "4,10.5,21", "5,4,8"],
)
case(
    "t_power",
    "select trip_id, 2 * delay ** 2 as sq from ods.trip",
    [
        "trip_id,sq",
        "1,18",
        "2,",
        "3,98",
        "4,98",
        "5,0",
        "6,288",
        "7,",
    ],
)
case(
    "t_double_quotes",
    'select trip_id from ods.trip where route_id = "R1"',
    ids(1, 2),
)
case(
    "t_name_literal",
    "select id, 'Stop Name'n from ods.stop where 'Stop Name'n = 'North'",
    ["id,Stop Name", "1,North"],
)
case(
    "t_date_before",
    "select trip_id from ods.trip where start_day < '01FEB2026'd",
    ids(1, 2, 4),
)
case(
    "t_date_after",
    "select trip_id from ods.trip where start_day >= '01MAR2026'd",
    ids(5, 6, 7),
    differs=False,
)
case(
    "t_datetime",
    "select id from ods.ping where seen_at >= '01MAR2026:10:00:00'dt",
    ["id", "2", "3"],
)
case(
    "t_date_arithmetic",
    "select trip_id, start_day + 7 as due, end_day - start_day as days, "
    "today() - today() as zero from ods.trip",
    [
        "trip_id,due,days,zero",
        "1,2026-01-12,3,0",
        "2,2026-01-17,0,0",
        "3,2026-02-08,3,0",
        "4,,,0",
        "5,2026-03-08,30,0",
        "6,2026-03-22,5,0",
        "7,2026-04-08,1,0",
    ],
    differs=True,
)
case(
    "t_date_functions",
    "select trip_id, intnx('month', start_day, 1) as next_month, "
    "intnx('month', start_day, 0, 'e') as month_end, "
    "intck('month', start_day, '01JUN2026'd) as months_left, "
    "intck('day', start_day, end_day) as days "
    "from ods.trip",
    [
        "trip_id,next_month,month_end,months_left,days",
        "1,2026-02-01,2026-01-31,5,3",
        "2,2026-02-01,2026-01-31,5,0",
        "3,2026-03-01,2026-02-28,4,3",
        "4,,,,",
        "5,2026-04-01,2026-03-31,3,30",
        "6,2026-04-01,2026-03-31,3,5",
        "7,2026-05-01,2026-04-30,2,1",
    ],
)
case(
    "t_datepart",
    "select id, datepart(seen_at) as day from ods.ping",
    ["id,day", "1,2026-03-01", "2,2026-03-01", "3,2026-03-01"],
)
case(
    "t_contains",
    "select trip_id from ods.trip where note contains 'at'",
    ids(1, 5),
    differs=True,
)
case(
    "t_question_mark",
    "select trip_id from ods.trip where note ? 'at'",
    ids(1, 5),
)
case(
    "t_not_contains",
    "select trip_id from ods.trip where note not contains 'at'",
    ids(2, 3, 4, 6, 7),
)
case(
    "t_not_like",
    "select trip_id from ods.trip where note not like 'l%'",
    ids(2, 3, 4, 6, 7),
)
case(
    "t_concatenate",
    "select trip_id, 'n=' || note as label from ods.trip",
    [
        "trip_id,label",
        "1,n=late",
        "2,n=",
        "3,n=ok",
        "4,n=",
        "5,n=late",
        "6,n=bad",
        "7,n=x",
    ],
)
case(
    "t_remerge_all",
    "select route_id, delay, avg(delay) as avg_delay from ods.trip",
    [
        "route_id,delay,avg_delay",
        "R1,3,5.8",
        "R1,,5.8",
        "R2,7,5.8",
        "R2,7,5.8",
        "R3,0,5.8",
        "R3,12,5.8",
        "R4,,5.8",
    ],
)
case(
    "t_remerge_group",
    "select route_id, trip_id, count(*) as n from ods.trip group by route_id",
    [
        "route_id,trip_id,n",
        "R1,1,2",
        "R1,2,2",
        "R2,3,2",
        "R2,4,2",
        "R3,5,2",
        "R3,6,2",
        "R4,7,1",
    ],
)
case(
    "t_functions",
    "select trip_id, substr(route_id, 2, 1) as num, upcase(note) as up, "
    "coalesce(delay, -1) as d from ods.trip where trip_id < 4",
    [
        "trip_id,num,up,d",
        "1,1,LATE,3",
        "2,1,,-1",
        "3,2,OK,7",
    ],
)
case(
    "t_sort_up",
    "select trip_id, delay from ods.trip order by delay",
    [
        "trip_id,delay",
        "1,3",
        "2,",
        "3,7",
        "4,7",
        "5,0",
        "6,12",
        "7,",
    ],
    differs=False,
)
case(
    "t_sort_down",
    "select trip_id, delay from ods.trip order by delay desc",
    [
        "trip_id,delay",
        "1,3",
        "2,",
        "3,7",
        "4,7",
        "5,0",
        "6,12",
        "7,",
    ],
    differs=False,
)
case(
    "t_qualifier",
    "select ods.trip.trip_id, trip.delay from ods.trip "
    "where ods.trip.delay < 5",
    ["trip_id,delay", "1,3", "2,", "5,0", "7,"],
)
case(
    "t_column_order",
    "select route_id, delay + 1 as late, note as depot, km from ods.trip "
    "where trip_id = 1",
    ["route_id,late,depot,km", "R1,4,late,12"],
    differs=False,
)

CODE = (
    "libname ods '/data/ods';\nlibname mi '/data/mi';\n\nproc sql;\n"
    + "".join(
        f"    create table mi.{name} as\n    {query};\n"
        for name, (query, _, _) in CASES.items()
    )
    + "quit;\n"
)

# Rewrites of SAS words to SQL text. Without the rewrite the target does not
# match: `sqlglot` reads SAS as another query, or not at all.
WORDS = [
    "t_name_literal",
    "t_date_before",
    "t_datetime",
    "t_calculated",
    "t_calculated_brackets",
    "t_power",
    "t_double_quotes",
    "t_is_missing_text",
    "t_is_not_missing_text",
    "t_contains",
    "t_question_mark",
    "t_not_contains",
    "t_across_columns",
    "t_not_equal_signs",
    "t_words",
    "t_ne",
    "t_equals_dot",
    "t_in_missing",
    "t_simple_case",
]


def _build(tmp_path_factory, label):
    folder = tmp_path_factory.mktemp(f"folder_{label}")
    (folder / "code").mkdir()
    (folder / "code" / "main.sas").write_text(CODE)
    inputs = folder / "sas_check" / "input"
    inputs.mkdir(parents=True)
    for name, text in {
        "trip": TRIPS,
        "cap": CAP,
        "stop": STOP,
        "ping": PING,
    }.items():
        (inputs / f"ods.{name}.csv").write_text(text)
    expected = folder / "sas_check" / "expected"
    expected.mkdir()
    for name, (_, lines, _) in CASES.items():
        (expected / f"{name}.csv").write_text("\n".join(lines) + "\n")
    work = tmp_path_factory.mktemp(f"work_{label}")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


@pytest.fixture(scope="module")
def as_written(tmp_path_factory):
    return _build(tmp_path_factory, "written")


def _build_with(tmp_path_factory, label, module, name, value, *more):
    """The build with `module.name` replaced, and the replacement undone
    before the next build."""
    patch = pytest.MonkeyPatch()
    patch.setattr(module, name, value)
    for other, other_name, other_value in more:
        patch.setattr(other, other_name, other_value)
    try:
        return _build(tmp_path_factory, label)
    finally:
        patch.undo()


@pytest.fixture(scope="module")
def without_words(tmp_path_factory):
    return _build_with(tmp_path_factory, "words", sas_sql_text, "RULES", {})


@pytest.fixture(scope="module")
def without_rows(tmp_path_factory):
    return _build_with(
        tmp_path_factory,
        "rows",
        sas_rows,
        "RULES",
        {},
        (fold, "_requalify_columns", lambda *args: None),
        (proc_sql_query, "_remerge", lambda *args: None),
    )


def _status(result, name):
    return result.results.get(name, ("no model", ""))[0]


@pytest.mark.parametrize("name", list(CASES))
def test_every_target_matches_what_sas_gives(as_written, name):
    assert _status(as_written, name) == "pass", as_written.message


@pytest.mark.parametrize(
    "name", [n for n, (_, _, differs) in CASES.items() if differs]
)
def test_the_sql_way_gives_another_table(without_words, without_rows, name):
    """A target matches in neither build when both rewrites are off, and
    each target needs one of them: words first, then the tree."""
    needs_words = name in WORDS
    broken = without_words if needs_words else without_rows
    assert _status(broken, name) != "pass"


@pytest.mark.parametrize(
    "name", [n for n, (_, _, differs) in CASES.items() if not differs]
)
def test_what_sql_already_gets_right_is_left_alone(
    without_words, without_rows, name
):
    if name == "t_column_order":
        pytest.skip("checked on the table itself, below")
    assert _status(without_rows, name) == "pass"


def _mart(result, name):
    return (result.project / "models" / "marts" / f"{name}.sql").read_text()


def _rows(result, sql):
    con = duckdb.connect(str(result.project / "dev.duckdb"), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_missing_values_sort_first_going_up_and_last_going_down(as_written):
    up = [r[0] for r in _rows(as_written, "select delay from main.t_sort_up")]
    down = [
        r[0] for r in _rows(as_written, "select delay from main.t_sort_down")
    ]
    assert up == [None, None, 0, 3, 7, 7, 12]
    assert down == [12, 7, 7, 3, 0, None, None]


def test_sorting_says_nothing_but_the_order(as_written):
    assert "nulls first" in _mart(as_written, "t_sort_up")
    assert "/*" not in _mart(as_written, "t_sort_up")


def test_columns_come_out_in_the_order_written(as_written):
    names = [
        r[0]
        for r in _rows(
            as_written,
            "select column_name from information_schema.columns "
            "where table_name = 't_column_order' order by ordinal_position",
        )
    ]
    assert names == ["route_id", "late", "depot", "km"]


@pytest.mark.parametrize(
    "name, comment",
    [
        ("t_lt", "SAS: a missing value is lower than any value"),
        ("t_ne", "SAS: ne is true when one side is missing"),
        ("t_divide", "SAS: dividing by zero gives a missing value"),
        ("t_trailing_blank", "SAS: trailing blanks do not count"),
        ("t_across_columns", "SAS: sum(a, b) skips a missing value"),
        ("t_concatenate", "SAS: a missing text joins as a blank"),
        ("t_flag", "SAS: a comparison is 1 or 0"),
        ("t_remerge_all", "SAS: a column beside a summary gets"),
    ],
)
def test_a_comment_says_where_sas_differs(as_written, name, comment):
    assert comment in _mart(as_written, name)


@pytest.mark.parametrize(
    "name, absent",
    [
        ("t_gt_control", "is null"),
        ("t_divide_literal", "nullif"),
        ("t_is_missing_number", "cast("),
        ("t_date_after", "is null"),
        ("t_date_arithmetic", "/*"),
    ],
)
def test_no_condition_where_it_cannot_change_the_result(
    as_written, name, absent
):
    assert absent not in _mart(as_written, name).lower()


def test_sqlfluff_finds_nothing_in_the_project(as_written):
    import subprocess
    import sys

    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=as_written.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout
