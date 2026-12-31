"""A DATA step the translator refuses, over inputs whose columns are not
listed. Every answer is worked out by hand from SAS's rules."""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

LIB = "libname l 'x';\n"


def sources(p: dict, table: str) -> dict[str, set[str]]:
    found: dict = {}
    for target, source in hops(p):
        name, column = target.rsplit(".", 1)
        if name == table:
            found.setdefault(column, set()).add(source)
    return found


def column_gaps(p: dict) -> dict[str, str]:
    """`{table.column: why}` for the Gaps that name one column."""
    tables = {t["id"]: t for t in p["tables"]}
    columns = {c["id"]: c for c in p["columns"]}
    found = {}
    for gap in p["gaps"]:
        if gap["column_id"]:
            c = columns[gap["column_id"]]
            t = tables[c["table_id"]]
            name = f"{t['libref']}.{t['name']}.{c['name']}".lower()
            found[name] = gap["context"]
    return found


# `link` is not translated, so each of these steps is one the translator
# refuses or the follower's own answer
UNSET = "may come from there or be new"


@pytest.mark.parametrize(
    "body",
    [
        "retain prev; if first.g then do; lag = .; prev = at; end;"
        " else do; lag = prev; prev = at; end;",
        "retain prev 0; lag = prev; prev = at;",
    ],
)
def test_a_retained_name_read_before_it_is_set(tmp_path, body):
    code = f"{LIB}data t; set l.src; by g; {body} drop z; len = 1;"
    p = parse(tmp_path, {"j.sas": code + " do; drop len; end; run;\n"})

    found = sources(p, "work.t")
    assert "l.src.at" in found["lag"]
    assert not any("l.src.prev" in s for s in found.values())
    assert UNSET in column_gaps(p)["work.t.lag"]


def test_the_counter_of_a_sum_statement_read_before_it_adds(tmp_path):
    code = (
        f"{LIB}data t; set l.src; was = n; if a > 0 then n + 1;"
        " if b > 0 then n + 1; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    found = sources(p, "work.t")
    assert not any("l.src.n" in s for s in found.values())
    assert found["n"] == {"l.src.a", "l.src.b"}
    assert UNSET in column_gaps(p)["work.t.was"]


def test_a_retained_value_the_step_never_sets(tmp_path):
    """With a first value it is a constant, unless the input holds it."""
    code = (
        f"{LIB}data t; set l.src; retain rate 0.5; y = x * rate;"
        " if a > 0 then n + 1; if b > 0 then n + 1; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert sources(p, "work.t")["y"] == {"l.src.x"}
    assert UNSET in column_gaps(p)["work.t.y"]


def test_a_name_that_is_not_retained_is_one_of_the_input(tmp_path):
    code = (
        f"{LIB}data t; set l.src; y = prev; prev = at;"
        " if a > 0 then n + 1; if b > 0 then n + 1; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert "l.src.prev" in sources(p, "work.t")["y"]
    assert "work.t.y" not in column_gaps(p)


@pytest.mark.parametrize(
    "sums", ["", " if a > 0 then n + 1; if b > 0 then n + 1;"]
)
def test_a_name_set_on_some_rows_keeps_what_the_input_has(tmp_path, sums):
    """The same line with and without the steps the translator refuses."""
    code = f"{LIB}data t; set l.src; if region = 'N' then fare = 0;{sums}"
    p = parse(tmp_path, {"j.sas": f"{code} run;\n"})

    assert "l.src.fare" in sources(p, "work.t")["fare"]


@pytest.mark.parametrize(
    "body",
    [
        "set l.src; y = prev; prev = at;",
        "merge l.src l.b; by g; y = prev; prev = at;",
        "update l.src l.b; by g; y = prev; prev = at;",
    ],
)
def test_no_value_reaches_the_next_row_in_a_name_that_is_read_afresh(
    tmp_path, body
):
    code = f"{LIB}data t; {body} if a > 0 then n + 1;"
    p = parse(tmp_path, {"j.sas": f"{code} if b > 0 then n + 1; run;\n"})

    # two tables that are not listed leave `y` a Gap and no hop
    assert "l.src.at" not in sources(p, "work.t").get("y", set())


@pytest.mark.parametrize(
    "body",
    [
        # SET has not yet read the row, so the name still holds the last one
        "y = prev; set l.src; prev = at;",
        "set l.src; y = prev; prev = at; retain prev;",
        "if _n_ = 1 then set p; set l.src; y = prev; prev = at;",
    ],
)
def test_a_value_that_does_reach_the_next_row(tmp_path, body):
    code = f"{LIB}data p; prev = 1; run;\ndata t; {body}"
    p = parse(
        tmp_path,
        {"j.sas": f"{code} if a > 0 then n + 1; if b > 0 then n + 1; run;\n"},
    )

    assert "l.src.at" in sources(p, "work.t")["y"]


def test_a_merge_keeps_a_value_for_the_next_row_of_the_group(tmp_path):
    code = (
        f"{LIB}data p; set l.p; keep g at; run;\n"
        "data t; merge p l.src; by g; y = prev; prev = at;"
        " if a > 0 then n + 1; if b > 0 then n + 1; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    # one row of l.src for two of p: SAS does not read prev again
    assert "work.p.at" in sources(p, "work.t").get("y", set()), hops(p)


def test_a_table_read_once_that_is_listed(tmp_path):
    code = (
        f"{LIB}data p; lo = 1; hi = 2; run;\n"
        "data t; if _n_ = 1 then set p; set l.src;"
        " if x < lo then x = lo; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert sources(p, "work.t")["x"] == {"l.src.x", "work.p.lo"}


def every(table: str, **columns: str) -> dict[str, set[str]]:
    """`{table.column: sources}`, the sources given space separated."""
    return {f"{table}.{c}": set(s.split()) for c, s in columns.items()}


# (the step, every hop, the columns that have a Gap of their own)
EXAMPLES = {
    "two sum statements": (
        "data t; set l.src; if f = 1 then n = 2; else n = 1;"
        " if a > 0 then n + 1; if b > 0 then n + 1; y = n * 2; run;",
        every(
            "work.t",
            f="l.src.f",
            a="l.src.a",
            b="l.src.b",
            n="l.src.a l.src.b l.src.f",
            y="l.src.a l.src.b l.src.f",
        ),
        set(),
    ),
    # `x` and a `k` the inputs may hold: which of them is not known
    "retain beside merge": (
        "data m; merge l.a l.b; by id; if first.id then k = 1; retain k;"
        " z = x * k; run;",
        every(
            "work.m",
            id="l.a.id l.b.id",
            k="l.a.id l.b.id",
            z="l.a.id l.b.id",
        ),
        {"work.m.k", "work.m.x", "work.m.z"},
    ),
    "drop in a do block": (
        "data t; set l.src; if a then c = 1; else do; len = b;"
        " if len = 6 then c = 1; else c = 2; drop len; end; run;",
        every("work.t", a="l.src.a", b="l.src.b", c="l.src.a l.src.b"),
        set(),
    ),
    "set of two tables with by": (
        "data t; set l.a l.b; by k; run;\ndata u; set t; y = v + 1; run;",
        every("work.t", k="l.a.k l.b.k")
        | every("work.u", y="work.t.v", v="work.t.v"),
        {"work.t.v"},
    ),
    "a value kept for the next row": (
        "data t; set l.src; by g; retain prev; if first.g then do; lag = .;"
        " prev = at; end; else do; lag = prev; prev = at; end; run;",
        every(
            "work.t",
            g="l.src.g",
            at="l.src.at",
            prev="l.src.at l.src.g",
            lag="l.src.at l.src.g",
        ),
        {"work.t.lag"},
    ),
    "a length written with a dot": (
        "data t; length c 8.; set l.src; c = a; run;",
        every("work.t", a="l.src.a", c="l.src.a"),
        set(),
    ),
    "a numbered range of tables": (
        "data t; set work.q1 - work.q3; run;\ndata u; set t; y = a + 1; run;",
        every("work.u", a="work.t.a", y="work.t.a"),
        {"work.t.a"},
    ),
    "a table read once": (
        "data t; if _n_ = 1 then set p; set l.src;"
        " if x < lo then x = lo; run;",
        {},
        {"work.t.x", "work.t.lo"},
    ),
    "a table read twice": (
        "data t; set l.src; set l.src(keep=k w rename=(w=prior));"
        " if a > 0 then n + 1; if b > 0 then n + 1; z = prior + k; run;",
        every(
            "work.t",
            a="l.src.a",
            b="l.src.b",
            k="l.src.k",
            prior="l.src.w",
            n="l.src.a l.src.b",
            z="l.src.k l.src.w",
        ),
        {"work.t.n"},
    ),
    "two output tables": (
        "data t u; set l.src; if a > 0 then n + 1; if b > 0 then n + 1;"
        " if f then output t; else output u; run;",
        every(
            "work.t",
            a="l.src.a",
            b="l.src.b",
            f="l.src.f",
            n="l.src.a l.src.b",
        )
        | every(
            "work.u",
            a="l.src.a",
            b="l.src.b",
            f="l.src.f",
            n="l.src.a l.src.b",
        ),
        {"work.t.n", "work.u.n"},
    ),
    # the other rows keep what the input has, as any other reader draws it
    "set in one arm": (
        "data t; set l.src end=zz; if zz then delete;"
        " if region = 'N' then fare = 0; run;",
        every("work.t", fare="l.src.fare l.src.region", region="l.src.region"),
        set(),
    ),
    # the row that returns is written with what `x` held
    "a return": (
        "data t; set l.src; x = a; if g then return; x = b; run;",
        every(
            "work.t",
            a="l.src.a",
            b="l.src.b",
            g="l.src.g",
            x="l.src.a l.src.b l.src.g",
        ),
        set(),
    ),
    "a hash look-up": (
        "data t; if _n_ = 1 then do; declare hash h(dataset: 'l.dim');"
        " h.definekey('k'); h.definedata('v'); h.definedone(); end;"
        " set l.src; rc = h.find(); if a > 0 then n + 1;"
        " if b > 0 then n + 1; run;",
        every(
            "work.t",
            k="l.src.k",
            a="l.src.a",
            b="l.src.b",
            n="l.src.a l.src.b",
            v="l.dim.v",
        ),
        {"work.t.n", "work.t.v"},
    ),
}


@pytest.mark.parametrize(
    "code, found, gaps", EXAMPLES.values(), ids=EXAMPLES.keys()
)
def test_the_hops_and_gaps_of_a_refused_step(tmp_path, code, found, gaps):
    p = parse(tmp_path, {"j.sas": f"{LIB}{code}\n"})

    got: dict = {}
    for target, source in hops(p):
        got.setdefault(target, set()).add(source)
    assert got == found
    assert set(column_gaps(p)) == gaps
    assert all(h["transformation_logic"] for h in p["lineage_chain"])
    assert not [g for g in p["gaps"] if "could not be read" in g["context"]]
    assert not [
        f for f in p["flags"] if "could not be translated" in f["context"]
    ]
    # the input's columns are not listed, and that stays shown
    assert any(
        g["column_id"] is None and "not listed" in g["context"]
        for g in p["gaps"]
    )


def test_two_sum_statements_read_as_one_retained_sum_each(tmp_path):
    """#386: the same as `n = n + 1` for each, with `n` retained."""
    sums = EXAMPLES["two sum statements"][0]
    spelt = sums.replace("n + 1;", "n = n + 1;").replace(
        "set l.src;", "set l.src; retain n;"
    )
    found = []
    for folder, code in (("sums", sums), ("spelt", spelt)):
        (tmp_path / folder).mkdir()
        found.append(
            hops(parse(tmp_path / folder, {"j.sas": f"{LIB}{code}\n"}))
        )

    assert set(found[0]) == set(found[1])


def test_retain_beside_a_merge_of_listed_tables(tmp_path):
    """#395: as without the RETAIN: `k` is made from nothing and chosen by
    `id`, and `z` comes from `x` and what `k` comes from."""
    code = (
        f"{LIB}data a; id = 1; x = 2; run;\ndata b; id = 1; run;\n"
        "data m; merge a b; by id; if first.id then k = 1; retain k;"
        " z = x * k; run;\n"
    )
    found = []
    for folder, text in (("with", code), ("without", code)):
        (tmp_path / folder).mkdir()
        if folder == "without":
            text = text.replace(" retain k;", "")
        found.append(parse(tmp_path / folder, {"j.sas": text}))

    got = sources(found[0], "work.m")
    assert got["k"] == {"work.a.id", "work.b.id"}
    assert got["z"] == {"work.a.x", "work.a.id", "work.b.id"}
    assert got == sources(found[1], "work.m")
    assert column_gaps(found[0]) == column_gaps(found[1])


EVENTS = "libname r 'r';\ndata out.t; set r.ev;\n  array v{3} v1-v3;\n"
FIRST = {"r.ev.v1", "r.ev.v2", "r.ev.v3"}


def events(tmp_path, body: str) -> tuple[dict, dict]:
    p = parse(tmp_path, {"j.sas": f"{EVENTS}{body}\nrun;\n"})
    return sources(p, "out.t"), column_gaps(p)


def test_a_leave_loop_beside_a_macro_value_that_is_not_known(tmp_path):
    """#454"""
    got, gaps = events(
        tmp_path,
        "if code in (&codes) then hit = 1;\n"
        "total = net + tax;\n"
        "do i = 1 to 3;\n"
        "  if v{i} ne . then do; first = v{i}; leave; end;\n"
        "end;",
    )

    assert got["total"] == {"r.ev.net", "r.ev.tax"}
    assert got["first"] >= FIRST
    assert "out.t.hit" in gaps
    assert not {"out.t.total", "out.t.first"} & set(gaps)


def test_a_leave_every_turn_makes_ends_the_loop_at_once(tmp_path):
    got, _ = events(
        tmp_path,
        "if code in (&codes) then hit = 1;\n"
        "do i = 1 to 3; first = v{i}; leave; last = net; end;",
    )

    assert got["first"] == {"r.ev.v1"}
    assert got.get("last", set()) <= {"r.ev.last"}


@pytest.mark.parametrize(
    "unknown",
    [
        "&step;",  # a whole statement
        "total = net &more;",  # more than one value
        "do j = 1 to &n; x = net; end;",  # a bound
        "x = v{&k};",  # an element
    ],
)
def test_a_macro_value_that_may_be_more_than_one_still_stops(
    tmp_path, unknown
):
    got, _ = events(
        tmp_path,
        f"{unknown}\ndo i = 1 to 3; first = v{{i}}; leave; end;",
    )

    assert not got.get("first", set()) & FIRST


@pytest.mark.parametrize(
    "body",
    [
        # the value may be empty or 0, and `y` keeps `net`
        'y = net; if "&flag" then y = tax;',
        "y = net; if &flag then y = tax;",
        # no Gap would reach a column made with it through an array
        "v1 = net + &extra; y = v{1};",
    ],
)
def test_an_unknown_value_that_is_not_compared_still_stops(tmp_path, body):
    got, _ = events(
        tmp_path,
        f"{body}\ndo i = 1 to 3; if v{{i}} then leave; end;",
    )

    # refused: of `y` at most its plain copy is left
    assert got.get("y", set()) <= {"r.ev.net", "r.ev.y"}


def test_a_comparison_with_an_unknown_value_in_quotes(tmp_path):
    got, gaps = events(
        tmp_path,
        'if code = "&one" then hit = 1;\n'
        "do i = 1 to 3; if v{i} then do; first = v{i}; leave; end; end;",
    )

    assert got["first"] >= FIRST
    assert "out.t.hit" in gaps
    assert "out.t.first" not in gaps
