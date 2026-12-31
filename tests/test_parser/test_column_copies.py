"""Kinds, types, lengths and labels through plain copies (#220)."""

import time
from pathlib import Path

import pytest

from tests.test_parser.test_column_jobs import _columns, _parse

_STATES = """data work.a;
    length d 8 t $10;
    format d date9.;
    label d='Day';
    d=0; t='x'; n=1;
run;
"""
_DATE = ("NUM", "date9.", 8, "Day", "date")
_NOTHING = ("UNKNOWN", None, None, None, None)


def _said(column: dict) -> tuple:
    return (
        column["data_type"],
        column.get("format"),
        column.get("length"),
        column.get("label"),
        column.get("kind"),
    )


def _parsed(tmp_path: Path, code: str) -> dict[str, dict]:
    return _columns(_parse(tmp_path, {"job": code}))


def test_a_statement_reaches_the_last_table_through_work_tables(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """proc sort data=work.a out=work.s; by d; run;
data work.st; set work.s; run;
data work.rn; set work.st(rename=(d=r)); run;
proc sql; create table mart.m as select r as x from work.rn; quit;
""",
    )

    last = columns["MART.M.X"]
    assert _said(last) == _DATE
    assert {
        last[f"{f}_evidence"] for f in ("format", "length", "label", "kind")
    } == {"copy"}


def test_an_assignment_carries_type_and_length_only(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES + "data mart.m; set work.a; y = t; z = d; run;\n",
    )

    assert _said(columns["MART.M.Y"]) == ("CHAR", None, 10, None, "text")
    assert _said(columns["MART.M.Z"]) == ("NUM", None, 8, None, None)


def test_a_computed_column_gets_nothing(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """proc sql; create table mart.m as
select coalesce(d, 0) as c, max(d) as top,
    case when n then d else d end as k, d + 1 as plus
from work.a; quit;
proc sql; create table mart.v as
select x from (select d + 1 as x from work.a); quit;
""",
    )

    for name in ("M.C", "M.TOP", "M.K", "M.PLUS", "V.X"):
        assert _said(columns[f"MART.{name}"]) == _NOTHING, name


def test_a_coalesce_in_a_query_is_computed(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """proc sql; create table mart.m as
select coalesce(a.d, b.d) as d from work.a a, work.a b; quit;
""",
    )

    assert _said(columns["MART.M.D"]) == _NOTHING


def test_set_takes_from_the_first_input_that_states_one(tmp_path):
    columns = _parsed(
        tmp_path,
        """data work.a; set raw.a; format d date9.; keep d e; run;
data work.b; set raw.b; format d ddmmyy10. e date9.; keep d e; run;
data mart.m; set work.a work.b; run;
data mart.n; set work.b work.a; run;
""",
    )

    assert columns["MART.M.D"]["format"] == "date9."
    assert columns["MART.M.E"]["format"] == "date9."
    assert columns["MART.N.D"]["format"] == "ddmmyy10."


def test_merge_and_update_carry(tmp_path):
    columns = _parsed(
        tmp_path,
        """data work.a; set raw.a; format d date9.; keep k d; run;
data work.b; set raw.b; format e ddmmyy10.; keep k e; run;
data mart.m; merge work.a work.b; by k; run;
data work.c; set raw.c; format d ddmmyy10.; keep k d; run;
data mart.u; update work.a work.c; by k; run;
""",
    )

    assert columns["MART.M.D"]["format"] == "date9."
    assert columns["MART.M.E"]["format"] == "ddmmyy10."
    assert columns["MART.U.D"]["format"] == "date9."


def test_a_set_operator_takes_from_the_first_query(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """data work.b; set raw.b; d=d; run;
proc sql;
create table mart.m as select d from work.a union select d from work.b;
create table mart.n as select d from work.b union select d from work.a;
quit;
""",
    )

    # The length of d in work.b is not known, and it could be longer.
    want = ("NUM", "date9.", None, "Day", "date")
    assert _said(columns["MART.M.D"]) == want
    assert _said(columns["MART.N.D"]) == _NOTHING


@pytest.mark.parametrize(
    "step, length",
    [
        (
            "proc sql; create table mart.m as select t from work.a "
            "union all select t from work.b; quit;",
            20,
        ),
        (
            "proc sql; create table mart.m as select t from work.a "
            "union all select t from raw.x; quit;",
            None,
        ),
        (
            "proc sql; create table mart.m as select t from work.a "
            "union all select t||t as t from work.b; quit;",
            None,
        ),
        ("data mart.m; set work.a work.b; run;", 10),
        ("data mart.m; set raw.x(keep=t) work.a(keep=t); run;", None),
    ],
)
def test_a_length_is_never_shorter_than_the_data(tmp_path, step, length):
    code = _STATES + "data work.b; length t $20; t='y'; run;\n" + step

    assert _parsed(tmp_path, code)["MART.M.T"].get("length") == length


def test_a_summary_shows_the_format_and_gives_no_kind(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """proc means data=work.a noprint;
    var d; output out=work.mn max=top;
run;
data mart.m; set work.mn; run;
""",
    )

    for name in ("WORK.MN.TOP", "MART.M.TOP"):
        assert _said(columns[name]) == (
            "UNKNOWN",
            "date9.",
            None,
            None,
            None,
        ), name
        assert columns[name]["format_evidence"] == "copy"


def test_a_transposed_column_gets_nothing(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + "proc transpose data=work.a out=mart.tr; var d; by t; run;\n",
    )

    assert _said(columns["MART.TR.T"]) == _NOTHING


def test_append_carries_only_into_a_base_that_it_creates(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """proc append base=mart.fresh data=work.a(keep=d); run;
data mart.old; set raw.old; keep d; run;
proc append base=mart.old data=work.a(keep=d); run;
""",
    )

    assert _said(columns["MART.FRESH.D"]) == _DATE
    assert _said(columns["MART.OLD.D"]) == _NOTHING


def test_copies_that_differ_state_nothing_and_a_statement_beats_them(
    tmp_path,
):
    data = _parse(
        tmp_path,
        {
            "one": "data work.a; set raw.a; format d date9.; run;\n"
            "data mart.m; set work.a; keep d; run;\n"
            "data mart.s; set work.a; keep d; run;\n",
            "two": "data work.b; set raw.b; format d ddmmyy10.; run;\n"
            "data mart.m; set work.b; keep d; run;\n",
            "three": "data mart.s; set raw.s; length d $8; keep d; run;\n",
        },
    )

    columns = _columns(data)
    assert _said(columns["MART.M.D"]) == _NOTHING
    assert _said(columns["MART.S.D"]) == ("CHAR", None, 8, None, "text")
    assert not [f for f in data["flags"] if f["reason"] == "kind_conflict"]


def test_a_circle_of_copies_ends(tmp_path):
    columns = _parsed(
        tmp_path,
        """data work.c; set raw.c; format d date9.; keep d; run;
data work.b; set work.a work.c; keep d; run;
data work.a; set work.b; keep d; run;
""",
    )

    assert columns["WORK.A.D"]["format"] == "date9."
    assert columns["WORK.B.D"]["format"] == "date9."


def test_an_assignment_into_a_column_that_is_read_takes_nothing(tmp_path):
    columns = _parsed(
        tmp_path,
        """data work.a; set raw.a; length d $4 e $10; keep d e; run;
data mart.m; set work.a; if d = '' then d = e; run;
data mart.n; set work.a; d = e; run;
""",
    )

    assert columns["MART.M.D"].get("length") != 10
    assert columns["MART.N.D"].get("length") != 10


def test_an_array_element_set_from_a_column_is_an_assignment(tmp_path):
    columns = _parsed(
        tmp_path,
        _STATES
        + """data mart.m; set work.a;
    array from{1} d; array to{1} copy1;
    do i = 1 to 1; to{i} = from{i}; end;
run;
""",
    )

    assert columns["MART.M.COPY1"].get("format") is None


@pytest.mark.parametrize(
    "step",
    [
        "data mart.m; set work.a; format d; run;",
        "data mart.m; set work.a; format _all_; run;",
        "data mart.m; set work.a; format d t; run;",
        "proc sort data=work.a out=mart.m; by d; format d; run;",
        "data work.b; set work.a; format d; run;\n"
        "proc sort data=work.b out=mart.m; by d; run;",
    ],
)
def test_a_format_taken_away_is_not_copied(tmp_path, step):
    column = _parsed(tmp_path, _STATES + step + "\n")["MART.M.D"]

    assert (column["data_type"], column["length"]) == ("NUM", 8)
    assert "format" not in column and "kind" not in column


def test_a_label_taken_away_is_not_copied(tmp_path):
    step = "data mart.m; set work.a; label d=' '; run;\n"

    assert "label" not in _parsed(tmp_path, _STATES + step)["MART.M.D"]


def test_a_circle_costs_nothing_for_the_columns_beside_it(tmp_path):
    names = [f"c{n}" for n in range(100)]
    jobs = {
        f"job{j}": f"data work.a; length {' '.join(names)} 8;\n"
        + "".join(f"{n}=1;\n" for n in names)
        + f"run;\ndata mart.t{j}; set work.a; run;\n"
        for j in range(10)
    }
    jobs["circle"] = """data mart.x; set raw.x; format d date9.; keep d; run;
data mart.y; set raw.y; format d ddmmyy10.; keep d; run;
data mart.a; set mart.b mart.x; keep d; run;
data mart.b; set mart.a mart.y; keep d; run;
data mart.a; set mart.b mart.x; keep d; run;
"""
    start = time.process_time()
    columns = _columns(_parse(tmp_path, jobs))

    # Reading takes about 3 s; every round over every column took 60.
    assert time.process_time() - start < 25
    assert columns["MART.T9.C99"]["length"] == 8
