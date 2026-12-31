"""What may stand between a `%if` action and its `%else`: a comment the
macro processor drops costs nothing, and anything that leaves the `%else`
without its `%if` leaves a Gap."""

import pytest

from tests.test_parser.conftest import column_sources

_THEN = "%do; data mart.t; set src.other(keep=x); y = x; run; %end;"
_ELSE = "%do; data mart.t; set src.trips(keep=fare); y = fare; run; %end;"


def _job(between: str, d: str = "A", other: str = _ELSE) -> str:
    return (
        f"%let d = {d};\n"
        "%macro m;\n"
        f"  %if &d = Q %then {_THEN}\n"
        f"  {between}\n"
        f"  %else {other}\n"
        "%mend;\n"
        "%m\n"
    )


_DROPPED = [
    "",
    "/* annual */",
    "/* one; %end; */\n  /* two */\n\n  /* %else */",
    "\n\n",
    "%* annual;",
]


@pytest.mark.parametrize("between", _DROPPED)
@pytest.mark.parametrize(
    ("d", "source"), [("A", "SRC.TRIPS.FARE"), ("Q", "SRC.OTHER.X")]
)
def test_a_comment_before_an_else_costs_nothing(
    parse_jobs, between, d, source
):
    parsed = parse_jobs({"JOB_A": _job(between, d)})
    assert column_sources(parsed, "MART.T", "Y") == {source}
    assert not parsed["gaps"]


@pytest.mark.parametrize("comment", ["/* c */", "%* c;"])
def test_a_comment_anywhere_in_the_pairing_costs_nothing(parse_jobs, comment):
    job = (
        "%macro outer;\n"
        "  %macro m;\n"
        "    data mart.t;\n"
        "      set src.trips(keep=fare depot);\n"
        f"      %if 0 {comment} %then {comment} %do {comment};\n"
        "        y = depot;\n"
        f"      %end {comment};\n"
        f"      {comment}\n"
        f"      %else {comment} %do; y = fare; %end;\n"
        "    run;\n"
        "  %mend;\n"
        "  %if 1 %then %do; %m %end;\n"
        "%mend;\n"
        "%outer\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    assert column_sources(parsed, "MART.T", "Y") == {"SRC.TRIPS.FARE"}
    assert not parsed["gaps"]


# SAS keeps each of these as text of the macro, or runs it: the `%else`
# then has no `%if`
@pytest.mark.parametrize("between", ["* annual;", ";", "%put annual;"])
@pytest.mark.parametrize("d", ["A", "Q"])
@pytest.mark.parametrize(
    "other", [_ELSE, "data mart.t; set src.trips(keep=fare); y = fare; run;"]
)
def test_an_else_without_its_if_leaves_a_gap(parse_jobs, between, d, other):
    parsed = parse_jobs({"JOB_A": _job(between, d, other)})
    assert column_sources(parsed, "MART.T", "Y") <= {"SRC.OTHER.X"}
    assert any("%else" in g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize("between", ["* annual;", ";"])
def test_an_else_without_its_if_inside_a_step_leaves_a_gap(
    parse_jobs, between
):
    job = (
        "%macro m;\n"
        "  data mart.t;\n"
        "    set src.trips(keep=fare depot);\n"
        "    %if 0 %then %do; y = depot; %end;\n"
        f"    {between}\n"
        "    %else %do; y = fare; %end;\n"
        "  run;\n"
        "%mend;\n"
        "%m\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    assert not column_sources(parsed, "MART.T", "Y")
    assert any("%else" in g["context"] for g in parsed["gaps"])


_CHAIN = (
    "%if &d = Q %then %do; set src.q(keep=b); %end;\n"
    "%else %if &d = R %then %do; set src.r(keep=b); %end;\n"
    "/* c */\n"
    "%else %if &d = A %then %do; set src.a(keep=b); %end;\n"
)


def _chain_job(d: str, chain: str) -> str:
    return (
        f"%let d = {d};\n"
        "%macro m;\n"
        "  data mart.t;\n"
        f"    {chain}"
        "    y = b;\n"
        "  run;\n"
        "%mend;\n"
        "%m\n"
    )


@pytest.mark.parametrize("last", ["", "%else %do; set src.z(keep=b); %end;\n"])
@pytest.mark.parametrize("d", ["Q", "R", "A", "W"])
def test_a_chain_of_else_ifs_in_a_step_is_followed(parse_jobs, d, last):
    parsed = parse_jobs({"JOB_A": _chain_job(d, _CHAIN + last)})
    read = "Z" if d == "W" and last else d
    expected = set() if read == "W" else {f"SRC.{read}.B"}
    assert column_sources(parsed, "MART.T", "Y") == expected
    assert not parsed["gaps"]


@pytest.mark.parametrize(("d", "source"), [("Q", "Q"), ("A", "A"), ("W", "Z")])
def test_a_chain_of_simple_else_ifs_is_followed(parse_jobs, d, source):
    chain = (
        "%if &d = Q %then set src.q(keep=b);\n"
        "%else %if &d = A %then set src.a(keep=b);\n"
        "%else set src.z(keep=b);\n"
    )
    parsed = parse_jobs({"JOB_A": _chain_job(d, chain)})
    assert column_sources(parsed, "MART.T", "Y") == {f"SRC.{source}.B"}


@pytest.mark.parametrize(
    ("d", "source"),
    [("Q", "SRC.OTHER.X"), ("A", "SRC.TRIPS.FARE"), ("W", None)],
)
def test_a_chain_of_else_ifs_at_step_level_is_followed(parse_jobs, d, source):
    other = f"%if &d = A %then {_ELSE}\n  %else %if 0 %then {_THEN}"
    parsed = parse_jobs({"JOB_A": _job("/* c */", d, other)})
    if source:
        assert column_sources(parsed, "MART.T", "Y") == {source}
    else:
        assert not parsed["columns"]
    assert not parsed["gaps"]


@pytest.mark.parametrize("d", ["Q", "A"])
def test_an_if_that_is_a_whole_then_block_is_followed(parse_jobs, d):
    chain = "%if &d = Q %then %if &d = Q %then %do; set src.q(keep=b); %end;\n"
    parsed = parse_jobs({"JOB_A": _chain_job(d, chain)})
    expected = {"SRC.Q.B"} if d == "Q" else set()
    assert column_sources(parsed, "MART.T", "Y") == expected
    assert not parsed["gaps"]


# SAS pages do not say which %if this %else belongs to
@pytest.mark.parametrize("d", ["Q", "A"])
@pytest.mark.parametrize(
    "inner",
    [
        "%do; set src.q(keep=b); %end;\n%else %do; set src.a(keep=b); %end;\n",
        "set src.q(keep=b);\n%else set src.a(keep=b);\n",
    ],
)
def test_an_else_after_a_nested_if_leaves_a_gap(parse_jobs, d, inner):
    chain = f"%if &d = Q %then %if &d = Q %then {inner}"
    parsed = parse_jobs({"JOB_A": _chain_job(d, chain)})
    assert not column_sources(parsed, "MART.T", "Y")
    assert any("either %if" in g["context"] for g in parsed["gaps"])


def test_a_chain_not_worked_out_leaves_a_gap(parse_jobs):
    parsed = parse_jobs({"JOB_A": _chain_job("&unset", _CHAIN)})
    assert not column_sources(parsed, "MART.T", "Y")
    assert any("%if" in g["context"] for g in parsed["gaps"])


def _called(branch: str, extra: str = "", after: str = "") -> str:
    return (
        "%macro cmp;\n"
        "  data mart.c; set mart.t; z = y * 2; run;\n"
        "%mend;\n"
        f"{extra}"
        "%macro m;\n"
        "  data mart.t; set src.trips(keep=fare); y = fare; run;\n"
        f"  {branch}\n"
        f"  {after}\n"
        "%mend;\n"
        "%m;\n"
    )


_STEPS = (
    "proc sort data=t; by k; run;\n"
    "  data c; merge t l.other; by k; z = y * 2; run;"
)
_IF = "%if &kind = Policy %then "


def _cmp(parse_jobs, branch: str, extra: str = "") -> tuple:
    """What is listed of WORK.C: its hops and why it has Gaps."""
    job = (
        "libname l 'x';\n"
        f"%macro cmp;\n  {_STEPS}\n%mend;\n"
        f"{extra}"
        "%macro m;\n"
        "  data t; set l.src; y = a + 1; run;\n"
        f"  {branch}\n"
        "%mend;\n"
        "%m;\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    tables = {t["id"] for t in parsed["tables"] if t["name"] == "C"}
    hops = {
        col: column_sources(parsed, "WORK.C", col) for col in ("K", "Y", "Z")
    }
    why = {g["context"] for g in parsed["gaps"]}
    return bool(tables), hops, why


@pytest.mark.parametrize(
    "branch",
    [
        _IF + "%do;\n    %cmp\n  %end;",
        _IF + "%cmp;",
        _IF + "%do; %end;\n  %else %do;\n    %cmp;\n  %end;",
        _IF + "%do;\n  %if &o = 1 %then %do;\n    %cmp\n  %end;\n  %end;",
        _IF + "%do;\n    %cmp\n  %end;\n  data d; set t; run;",
    ],
)
def test_a_call_under_an_undecided_if_is_read_as_a_step_is(parse_jobs, branch):
    direct = _cmp(parse_jobs, _IF + f"%do;\n  {_STEPS}\n  %end;")
    listed, hops, why = _cmp(parse_jobs, branch)
    assert listed
    assert all(hops[col] <= direct[1][col] for col in hops)
    assert any("&kind = Policy" in w for w in why)


def test_a_recursive_call_under_an_undecided_if_ends(parse_jobs):
    extra = (
        "%macro again;\n"
        "  %if &more = 1 %then %do;\n    %cmp\n    %again\n  %end;\n"
        "%mend;\n"
    )
    branch = _IF + "%do;\n    %again\n  %end;"
    listed, _, why = _cmp(parse_jobs, branch, extra)
    assert listed
    assert why


@pytest.mark.parametrize(
    "branch",
    [
        "%if &kind = 1 %then %do; %setit %end;",
        "%if &kind = 1 %then %do; %let col = other; %setit %end;",
        "%if &kind = 1 %then %let col = tip;",
    ],
)
def test_a_value_set_under_an_undecided_if_is_not_certain(parse_jobs, branch):
    extra = "%let col = fare;\n%macro setit;\n  %let col = tip;\n%mend;\n"
    after = "data mart.d; set src.trips; w = &col; run;"
    parsed = parse_jobs({"JOB_A": _called(branch, extra, after)})
    found = column_sources(parsed, "MART.D", "W")
    assert not found & {"SRC.TRIPS.FARE", "SRC.TRIPS.TIP"}
    assert parsed["gaps"]


def test_a_call_in_a_branch_not_taken_stays_unread(parse_jobs):
    job = _called("%if 0 %then %do; %cmp %end;")
    parsed = parse_jobs({"JOB_A": job})
    assert "MART.C" not in str(parsed)
    assert not parsed["gaps"]


def test_a_call_does_not_read_what_the_call_before_it_replaced(parse_jobs):
    extra = (
        "%let col = fare;\n%macro setit;\n  %let col = tip;\n%mend;\n"
        "%macro use;\n  data mart.d; set src.trips; w = &col; run;\n%mend;\n"
    )
    branch = "%if &kind = 1 %then %do;\n    %setit\n    %use\n  %end;"
    parsed = parse_jobs({"JOB_A": _called(branch, extra)})
    assert "SRC.TRIPS.FARE" not in column_sources(parsed, "MART.D", "W")
    assert "D" in {t["name"] for t in parsed["tables"]}
    assert parsed["gaps"]


def test_a_quoted_end_in_a_call_does_not_lose_the_next_step(parse_jobs):
    extra = "%macro one(t, lbl=x);\n  data &t; set src.trips; run;\n%mend;\n"
    branch = (
        "%if &kind = 1 %then %do; %one(mart.c, lbl='%end') %end;\n"
        "  data mart.d; set src.trips; w = fare; run;"
    )
    parsed = parse_jobs({"JOB_A": _called(branch, extra)})
    assert column_sources(parsed, "MART.D", "W") == {"SRC.TRIPS.FARE"}


def _hops_and_gaps(parsed) -> tuple:
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in parsed["tables"]
    }
    names = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in parsed["columns"]
    }
    return (
        set(tables.values()),
        {
            (names[h["source_column_id"]], names[h["mart_column_id"]])
            for h in parsed["lineage_chain"]
            if h["source_column_id"]
        },
        {(tables[g["table_id"]], g["context"]) for g in parsed["gaps"]},
    )


_IN_MACRO = "%macro m;\n{}\n%mend;\n%m\n"


@pytest.mark.parametrize("around", ["{}", _IN_MACRO])
@pytest.mark.parametrize(
    "written",
    [
        "%if &unknown %then {data mart.c;}\nset src.trips(keep=fare); run;",
        "%if &unknown %then {data mart.c;} %else {data mart.d;}\n"
        "set src.trips(keep=fare); run;",
        "%if &unknown %then %put none; %else {data mart.d;}\n"
        "set src.trips(keep=fare); run;",
        "%if &unknown %then {proc sort data=src.trips out=mart.c;}\n"
        "by fare; run;",
    ],
)
def test_a_step_straight_after_then_is_read_as_one_in_a_do_block(
    parse_jobs, around, written
):
    bare = written.replace("{", "").replace("}", "")
    block = written.replace("{", "%do; ").replace("}", " %end;")
    given = _hops_and_gaps(parse_jobs({"JOB_A": around.format(bare)}))
    asked = _hops_and_gaps(parse_jobs({"JOB_A": around.format(block)}))
    assert "MART.C" in given[0] or "MART.D" in given[0]
    assert given[1] or given[2]
    assert given[:2] == asked[:2]
    assert {g[0] for g in given[2]} == {g[0] for g in asked[2]}


def test_tables_only_named_after_then_have_gaps_with_the_condition(
    parse_jobs,
):
    job = (
        "%if &unknown %then data mart.c; %else data mart.d;\n"
        "set src.trips(keep=fare); run;\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    assert [
        "condition &unknown is not understood" in why
        for table, why in _hops_and_gaps(parsed)[2]
        if table in {"MART.C", "MART.D"}
    ] == [True, True]


@pytest.mark.parametrize(("value", "read"), [(1, True), (0, False)])
def test_a_step_straight_after_then_of_a_known_condition(
    parse_jobs, value, read
):
    job = (
        f"%let k = {value};\n"
        "%if &k %then data mart.c; set src.trips(keep=fare); run;\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    assert ("MART.C" in _hops_and_gaps(parsed)[0]) is read
    assert not parsed["gaps"]


@pytest.mark.parametrize("around", ["{}", _IN_MACRO])
@pytest.mark.parametrize(
    "statement",
    [
        "label fare = %if &unknown %then data of fare; %else fare;;",
        "label fare = %if &unknown %then x; %else data of fare;;",
        "label fare = %if &unknown %then x; %else %if &u %then data of f;;",
        "title %if &unknown %then data for this year; %else other;;",
    ],
)
def test_the_word_data_inside_a_statement_starts_no_step(
    parse_jobs, around, statement
):
    job = f"data mart.c; set src.trips(keep=fare); {statement} run;"
    tables, _, _ = _hops_and_gaps(parse_jobs({"JOB_A": around.format(job)}))
    assert tables == {"MART.C", "SRC.TRIPS"}


def test_a_step_after_then_follows_a_call_with_no_semicolon(parse_jobs):
    job = (
        "%not_here(a)\n%if &unknown %then data mart.c;\n"
        "set src.trips(keep=fare); run;"
    )
    _, _, gaps = _hops_and_gaps(parse_jobs({"JOB_A": job}))
    assert {t for t, _ in gaps} == {"MART.C"}


_HEAD = 'libname l "x"; libname m "y";\n'


def _pick(cond: str, call: str = "%pick(B)", head: str = "/ minoperator"):
    return (
        f"{_HEAD}%macro pick(d) {head};\n"
        "data m.t; set l.a(keep=age); "
        f"%if {cond} %then %do; score = age; %end; run;\n"
        f"%mend;\n{call}\n"
    )


@pytest.mark.parametrize(
    "job",
    [
        _pick("&d in A B C"),
        _pick("&d # A B C"),
        _pick("&d IN A B C", head="/ MINOPERATOR"),
        _pick("&d in A /* B */ C B", head="/* o */ / minoperator /* o */"),
        _pick('"&d" in "A" "B"'),
        _pick("&d in A B and 1"),
        _pick("(&d in A B)", "%pick(d=B)"),
        _pick("&d in A B", "%let v = B;\n%pick(&v)"),
    ],
)
def test_in_is_an_operator_under_minoperator(parse_jobs, job):
    parsed = parse_jobs({"JOB_A": job})
    assert column_sources(parsed, "M.T", "SCORE") == {"L.A.AGE"}
    assert not parsed["gaps"]


@pytest.mark.parametrize("cond", ["&d in A C", "&d in a b"])
def test_in_compares_by_case(parse_jobs, cond):
    parsed = parse_jobs({"JOB_A": _pick(cond)})
    assert column_sources(parsed, "M.T", "SCORE") == set()
    assert not parsed["gaps"]


@pytest.mark.parametrize(
    "job",
    [
        _pick("&d in A B C", head=""),
        _pick("&d in A B C", head="/ nominoperator"),
        "options minoperator;\n" + _pick("&d in A B C", head=""),
        _pick("&d in A B C", "%pick()"),
        _pick("&d in"),
        _pick("&d in A,B"),
        _pick("&d in (A B)"),
        _pick("&d in A B", head="/ minoperator mindelimiter=','"),
        "options mindelimiter=',';\n" + _pick("&d in A B"),
        _pick("&d in 1B B"),
        _pick("&d in A NE B"),
        _pick('&d in "B B"'),
    ],
)
def test_in_that_is_not_worked_out_leaves_a_gap(parse_jobs, job):
    parsed = parse_jobs({"JOB_A": job})
    assert any("%if" in str(gap["context"]) for gap in parsed["gaps"])


def test_the_option_does_not_pass_to_a_called_macro(parse_jobs):
    job = (
        _pick("&d in A B", "", head="")
        + "%macro outer / minoperator; %pick(B) %mend;\n%outer\n"
    )
    assert parse_jobs({"JOB_A": job})["gaps"]


def _labelled(label: str, body: str = "") -> str:
    return (
        "libname raw '/r'; libname mart '/m';\n"
        "%macro m;\n"
        "data mart.u; set raw.s; total=fare; keep total; run;\n"
        f"{label}\n"
        "data mart.t; set raw.s; total=tax; keep total; run;\n"
        f"{body}%mend;\n%m\n"
    )


@pytest.mark.parametrize(
    "label",
    [
        "%done:",
        "%DONE :",
        "%done: ;",
        "%one:\n%two:",
        "/* %x: */ %done:",
        "%if 1 %then %do; %done: %end;",
    ],
)
def test_a_statement_label_takes_no_semicolon(parse_jobs, label):
    parsed = parse_jobs({"JOB_A": _labelled(label)})
    assert column_sources(parsed, "MART.U", "TOTAL") == {"RAW.S.FARE"}
    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    assert not parsed["gaps"]


def test_a_name_prefix_from_a_macro_is_no_label(parse_jobs):
    job = (
        "libname raw '/r'; libname mart '/m';\n"
        "%macro pre; ta %mend;\n"
        "%macro m;\n"
        "data mart.t; set raw.s(keep=tax); total=tax; keep %pre:; run;\n"
        "%mend;\n%m\n"
    )
    parsed = parse_jobs({"JOB_A": job})
    assert parsed["gaps"]  # as before: the list is not read
