"""A step that copies every column of a table whose columns are not known
still names some of them: each of those is in the table it writes, so it has
a hop of its own. The hops are worked out by hand from the SAS.
"""

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

# how `c` is set: by a function SQL lacks, and by a step always readable
SET_C = ("c = busco_x(y);", "c = y;")

# options of the table written, options of the table read, the statements;
# then the columns written beside `c`, as `new<-old`
ONE_INPUT = {
    "read": ("", "", "a = x;", "a<-x x<-x y<-y"),
    "by": ("", "", "by id;", "id<-id y<-y"),
    "drop": ("", "", "a = x; drop y;", "a<-x x<-x"),
    "drop=": ("(drop=y)", "", "a = x;", "a<-x x<-x"),
    "rename": ("", "", "a = x; rename x = z;", "a<-x z<-x y<-y"),
    "rename=": ("(rename=(x=z))", "", "a = x;", "a<-x z<-x y<-y"),
    "rename of a column not read": ("", "", "rename x = z;", "z<-x y<-y"),
    "rename of the by": ("(rename=(id=k))", "", "by id;", "k<-id y<-y"),
    "rename= on the input": ("", "(rename=(o=y))", "", "y<-o"),
    "drop= on the input": ("", "(drop=q)", "a = x;", "a<-x x<-x y<-y"),
    "keep": ("", "", "a = x; keep a c x;", "a<-x x<-x"),
    "keep=": ("(keep=a c x)", "", "a = x;", "a<-x x<-x"),
    "a known shape": ("", "(keep=x y q)", "a = x;", "a<-x q<-q x<-x y<-y"),
    "where": ("", "", "where w > 1;", "w<-w y<-y"),
    "where=": ("", "(where=(w > 1))", "", "w<-w y<-y"),
    "if": ("", "", "if w; if v > 1 then delete;", "v<-v w<-w y<-y"),
    "assigned": ("", "", "x = x + 1;", "x<-x y<-y"),
    "read, then lost": ("", "", "a = x; a = 1;", "x<-x y<-y"),
    "only given a format": ("", "", "format p date9.;", "y<-y"),
}


def written(p: dict) -> set[str]:
    return {
        f"{target.removeprefix('mart.t.')}<-{source.removeprefix('raw.r.')}"
        for target, source in hops(p)
    }


@pytest.mark.parametrize("set_c", SET_C)
@pytest.mark.parametrize("case", ONE_INPUT)
def test_a_column_the_step_names_has_its_own_hop(tmp_path, case, set_c):
    out, read, body, expected = ONE_INPUT[case]
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.t{out}; set raw.r{read}; {body} {set_c} run;"},
    )

    reads = "o" if "(o=y)" in read else "y"
    assert written(p) == {*expected.split(), f"c<-{reads}"}
    copies = flags_about(p, "mart.t copies every column of raw.r, whose")
    assert bool(copies) == ("keep" not in case and case != "a known shape")
    assert not flags_about(p, "subquery")


@pytest.mark.parametrize("set_c", SET_C)
def test_with_two_inputs_a_column_either_may_hold_is_flagged(tmp_path, set_c):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.t; set raw.r raw.s; {set_c} run;"},
    )

    assert not hops(p)
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    flagged = {
        names[f["ref_id"].partition(":")[2]]
        for f in flags_about(p, "may come from any of raw.r, raw.s")
    }
    assert flagged == {"c", "y"}


@pytest.mark.parametrize("set_c", SET_C)
def test_of_two_inputs_the_one_that_cannot_hold_it_is_left_out(
    tmp_path, set_c
):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.t; set raw.r raw.s(keep=q); {set_c} run;"},
    )

    assert hops(p) == {
        ("mart.t.c", "raw.r.y"),
        ("mart.t.y", "raw.r.y"),
        ("mart.t.q", "raw.s.q"),
    }
    assert flags_about(p, "q may also come from raw.r, whose columns are not")


def test_a_merge_passes_the_columns_one_input_alone_may_hold(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t; merge raw.r raw.s(keep=id q); by id;\n"
            "  c = busco_x(y); run;"
        },
    )

    assert hops(p) == {
        ("mart.t.id", "raw.r.id"),
        ("mart.t.id", "raw.s.id"),
        ("mart.t.q", "raw.s.q"),
        ("mart.t.c", "raw.r.y"),
        ("mart.t.y", "raw.r.y"),
    }


def test_the_column_is_followed_through_the_steps_before(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=raw.r out=work.s; by id; run;\n"
            "data mart.t; set work.s; by id; if first.id; run;"
        },
    )

    # one row a hop, each under the column of mart.t it leads to
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    of = {c["id"]: tables[c["table_id"]] for c in p["columns"]}
    assert [
        (of[h["mart_column_id"]], of[h["source_column_id"]], h["chain_order"])
        for h in sorted(p["lineage_chain"], key=lambda h: h["chain_order"])
    ] == [("t", "s", 1), ("t", "r", 2)]


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        (
            "proc sort data=raw.r out=mart.t(rename=(id=k)); by id;\n"
            "  where w > 1; run;",
            {("mart.t.k", "raw.r.id"), ("mart.t.w", "raw.r.w")},
        ),
        (
            "proc sort data=raw.r out=mart.t(drop=id) nodupkey; by id; run;",
            set(),
        ),
        (
            "proc sql; create table mart.t as select *, busco_x(y) as c\n"
            "  from raw.r where w > 1 order by c; quit;",
            {
                ("mart.t.c", "raw.r.y"),
                ("mart.t.y", "raw.r.y"),
                ("mart.t.w", "raw.r.w"),
            },
        ),
        # only r is copied whole: what the step names in s is not in mart.t
        (
            "proc sql; create table mart.t as select r.*, s.z\n"
            "  from raw.r r, raw.s s where r.k = s.k2 and s.q = 1; quit;",
            {("mart.t.k", "raw.r.k"), ("mart.t.z", "raw.s.z")},
        ),
        (
            "proc sql; create table mart.t as select * from raw.r r\n"
            "  where exists (select 1 from raw.s s where s.k2 = r.k); quit;",
            {("mart.t.k", "raw.r.k")},
        ),
    ],
)
def test_a_sort_and_a_query_do_the_same(tmp_path, step, expected):
    assert hops(parse(tmp_path, {"j.sas": step})) == expected


def test_a_step_before_is_not_said_to_hold_what_it_may_not(tmp_path):
    """`c` and `q` are not columns of work.a that its step copied."""
    p = parse(
        tmp_path,
        {
            "j.sas": "data work.a; set raw.r; run;\n"
            "proc sql; create table mart.t as\n"
            "  select a.*, busco_x(s.y) as c from work.a a, raw.s s\n"
            "  where s.q = 1 order by c; quit;"
        },
    )

    assert hops(p) == {("mart.t.c", "raw.s.y")}


# the two statements that fill WORK.LINKS and WORK.NODES with a `p`: each
# earlier step names or assigns it, whatever else its input holds
LINKS = "data work.links; set raw.e(keep=p); run;\n"
NODES = {
    "assigned": "data work.nodes; set work.nodes0; p = n; run;\n",
    "named": "data work.nodes; set work.nodes0; if p > 0; run;\n",
    "renamed to": "data work.nodes; set work.nodes0; rename n = p; run;\n",
    "sorted": "data work.n1; set work.nodes0; p = n; run;\n"
    "proc sort data=work.n1 out=work.nodes; by p; run;\n",
}


@pytest.mark.parametrize("nodes", NODES)
def test_a_column_a_step_before_wrote_is_certain(tmp_path, nodes):
    p = parse(
        tmp_path,
        {
            "j.sas": LINKS
            + NODES[nodes]
            + "data mart.t; set work.nodes work.links; c = p; run;"
        },
    )

    assert {
        ("mart.t.c", "work.nodes.p"),
        ("mart.t.c", "work.links.p"),
        ("mart.t.p", "work.nodes.p"),
        ("mart.t.p", "work.links.p"),
    } <= hops(p)
    assert not flags_about(p, "p may also come from")


@pytest.mark.parametrize("read", ["work.links raw.r", "raw.r work.links"])
def test_the_certain_hop_is_kept_and_the_other_input_flagged(tmp_path, read):
    p = parse(
        tmp_path,
        {"j.sas": LINKS + f"data mart.t; set {read}; c = p; run;"},
    )

    assert {
        ("mart.t.c", "work.links.p"),
        ("mart.t.p", "work.links.p"),
    } <= hops(p)
    assert ("mart.t.c", "raw.r.p") not in hops(p)
    assert flags_about(p, "p may also come from raw.r, whose columns")


def test_a_column_a_step_before_dropped_is_not_certain(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": LINKS
            + "data work.nodes; set work.nodes0; y = p; drop p; run;\n"
            "data mart.t; set work.nodes work.links; c = p; run;"
        },
    )

    assert ("mart.t.c", "work.links.p") in hops(p)
    assert ("mart.t.c", "work.nodes.p") not in hops(p)
    assert not flags_about(p, "p may also come from")


# `lim` is made by the step, read by it and dropped: statements, and the
# options of the table written
DROPPED = {
    "retain": ("retain lim 10; if x > lim;", ""),
    "constant": ("lim = 10; if x > lim;", ""),
    "sum": ("lim + 1; if x > lim;", ""),
    "do": ("do lim = 1 to 3; if x > lim then output; end;", ""),
    "array": ("array lim{2} v1 v2; if x > v1;", ""),
    "length": ("length lim $8; if lim = '' then a = x;", ""),
    "range": ("retain lim1 0 lim2 0; if x > lim1 and x > lim2;", ""),
}


@pytest.mark.parametrize(
    "how", ["drop", "drop=", "keep", "keep=", "drop after rename"]
)
@pytest.mark.parametrize("case", DROPPED)
def test_a_column_the_step_drops_has_no_hop(tmp_path, case, how):
    body, _ = DROPPED[case]
    name = {"array": "v1", "range": "lim1"}.get(case, "lim")
    gone = {"range": "lim1-lim2", "array": "v1 v2"}.get(case, "lim")
    out, statement = {
        "drop": ("", f"drop {gone};"),
        "drop=": (f"(drop={gone})", ""),
        "keep": ("", "keep x;"),
        "keep=": ("(keep=x)", ""),
        "drop after rename": ("(drop=z)", f"rename {name} = z;"),
    }[how]
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.t{out}; set raw.r; {body} {statement} run;\n"
            f"data mart.u; set mart.t; c = {name}; run;"
        },
    )

    assert not {
        pair for pair in hops(p) if pair[0] in (f"mart.t.{name}", "mart.t.z")
    }
    assert ("mart.u.c", f"raw.r.{name}") not in hops(p)


@pytest.mark.parametrize(
    "read", ["set raw.r raw.s;", "merge raw.r raw.s; by id;"]
)
def test_a_dropped_column_has_no_hop_from_any_input(tmp_path, read):
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.t; {read} retain lim 10; if x > lim;\n"
            "  drop lim; run;"
        },
    )

    assert not {pair for pair in hops(p) if pair[0].endswith(".lim")}


def test_a_column_kept_by_another_output_is_not_dropped(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t(drop=k) mart.u; set raw.r; if k > 0;\n"
            "  if v > 0; run;"
        },
    )

    assert ("mart.t.k", "raw.r.k") not in hops(p)
    assert {("mart.u.k", "raw.r.k"), ("mart.t.v", "raw.r.v")} <= hops(p)


# a step the tool cannot translate, between the step that assigned `p` and
# the one that reads it; `p` is certain after it unless it could remove it,
# and in no doubt where every column of WORK.NODES is known, or the step's own
# lists surely leave `p` out of it
@pytest.mark.parametrize(
    ("body", "certain", "doubted"),
    [
        ("set work.a;", True, False),
        ("merge work.a raw.k(rename=(o=id)); by id;", True, False),
        ("set work.a; drop q;", True, False),
        ("set work.a; drop p;", False, False),
        ("set work.a(drop=p);", False, True),
        ("set work.a; rename p = q;", False, False),
        ("set work.a(keep=id);", False, False),
    ],
)
def test_a_column_is_certain_past_a_step_not_translated(
    tmp_path, body, certain, doubted
):
    p = parse(
        tmp_path,
        {
            "j.sas": "data work.a; set work.a0; p = n; run;\n"
            f"data work.nodes; {body} if _error_ = 0; run;\n"
            + LINKS
            + "data mart.t; set work.nodes work.links; c = p; run;"
        },
    )

    assert ("mart.t.c", "work.links.p") in hops(p)
    assert (("mart.t.c", "work.nodes.p") in hops(p)) == certain
    assert bool(flags_about(p, "p may also come from work.nodes")) == doubted


@pytest.mark.parametrize("read", ["work.a raw.r", "raw.r work.a"])
def test_a_merge_keeps_the_certain_hop_and_flags_the_other(tmp_path, read):
    p = parse(
        tmp_path,
        {
            "j.sas": "data work.a; set work.a0; p = n; run;\n"
            f"data mart.t; merge {read}; by id; c = p; run;"
        },
    )

    assert ("mart.t.c", "work.a.p") in hops(p)
    assert ("mart.t.c", "raw.r.p") not in hops(p)
    assert flags_about(p, "may also come from raw.r, whose columns")


# `work.a` holds a `p`; each step leaves WORK.NODES with one list on it
A = "data work.a; set work.a0; p = n; run;\n"
AFTER = "data mart.t; set work.nodes work.links; c = p; run;"
PLACES = {
    "statement": "data work.nodes; set work.a; {statement} {stub} run;\n",
    "output": "data work.nodes({option}); set work.a; {stub} run;\n",
    "input": "data work.nodes; set work.a({option}); {stub} run;\n",
    "sort output": "proc sort data=work.a out=work.nodes({option});\n"
    "  by k; run;\n",
    "sort input": "proc sort data=work.a({option}) out=work.nodes;\n"
    "  by k; run;\n",
}
STEPS = [
    *((place, "") for place in PLACES),
    *((p, "if _n_ > 1;") for p in PLACES if "sort" not in p),
]


def filtered(tmp_path, verb, names, place, stub, before=A):
    said = f"{names}=z" if verb == "rename" else names
    option = f"rename=({said})" if verb == "rename" else f"{verb}={said}"
    step = PLACES[place].format(
        statement=f"{verb} {said};", option=option, stub=stub
    )
    return parse(tmp_path, {"j.sas": before + LINKS + step + AFTER})


@pytest.mark.parametrize("place, stub", STEPS)
@pytest.mark.parametrize("verb", ["drop", "keep", "rename"])
@pytest.mark.parametrize(
    "names", ["_numeric_", "_character_", "&gone", "o--q", "o-numeric-q"]
)
def test_a_list_that_does_not_name_its_columns_is_a_doubt(
    tmp_path, names, verb, place, stub
):
    p = filtered(tmp_path, verb, names, place, stub)

    assert ("mart.t.c", "work.links.p") in hops(p)
    assert ("mart.t.p", "work.links.p") in hops(p)
    assert not {h for h in hops(p) if h[1] == "work.nodes.p"}
    assert flags_about(p, "p may also come from work.nodes") or flags_about(
        p, "p may be left out"
    )


@pytest.mark.parametrize("place, stub", STEPS)
@pytest.mark.parametrize(
    "verb, names",
    [
        ("drop", "_all_"),
        ("drop", "q _all_"),
        ("drop", "p:"),
        ("drop", "p _numeric_"),
        ("keep", "q:"),
        ("keep", "p1-p5"),
        ("rename", "p"),
    ],
)
def test_a_column_a_list_surely_removes_has_no_hop(
    tmp_path, verb, names, place, stub
):
    p = filtered(tmp_path, verb, names, place, stub)

    assert ("mart.t.c", "work.links.p") in hops(p)
    assert not {h for h in hops(p) if h[1] == "work.nodes.p"}


@pytest.mark.parametrize("place, stub", STEPS)
@pytest.mark.parametrize(
    "verb, names",
    [
        ("drop", "q:"),
        ("drop", "p1-p5"),
        ("drop", "q"),
        ("keep", "_all_"),
        ("keep", "p:"),
        ("keep", "p _numeric_"),
        ("keep", "p"),
        ("rename", "q"),
        ("rename", "p1"),
    ],
)
def test_a_column_a_list_surely_leaves_keeps_its_hop(
    tmp_path, verb, names, place, stub
):
    p = filtered(tmp_path, verb, names, place, stub)

    assert {
        ("mart.t.c", "work.links.p"),
        ("mart.t.c", "work.nodes.p"),
        ("mart.t.p", "work.nodes.p"),
    } <= hops(p)
    assert not flags_about(p, "p may also come from")


@pytest.mark.parametrize("place", PLACES)
@pytest.mark.parametrize("verb", ["drop", "keep", "rename"])
def test_a_known_column_a_list_may_remove_is_flagged(tmp_path, verb, place):
    p = filtered(
        tmp_path,
        verb,
        "_numeric_",
        place,
        "",
        before="data work.a; set raw.r(keep=k p); run;\n",
    )

    assert ("mart.t.c", "work.links.p") in hops(p)
    assert not {h for h in hops(p) if h[1] == "work.nodes.p"}
    # a list in RENAME= stops the step, so it is a Stub whose plain copies
    # are traced, and its trail ends in WORK
    stubbed = (verb, place) == ("rename", "output")
    assert (("work.nodes.p", "work.a.p") in hops(p)) == stubbed
    assert flags_about(p, "p may")


@pytest.mark.parametrize("stub", ["", "if _n_ > 1;"])
@pytest.mark.parametrize(
    "drop", ["_all_", "_numeric_", "_character_", "&gone"]
)
def test_a_step_gives_no_hop_for_a_column_its_list_may_drop(
    tmp_path, drop, stub
):
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.t; set raw.r; if v > 0; {stub}\n"
            f"  drop {drop}; run;"
        },
    )

    assert ("mart.t.v", "raw.r.v") not in hops(p)
    assert flags_about(p, "mart.t")


@pytest.mark.parametrize("drop", ["_numeric_", "p"])
def test_a_list_on_one_input_does_not_touch_the_other(tmp_path, drop):
    p = parse(
        tmp_path,
        {
            "j.sas": A
            + LINKS
            + f"data work.nodes; set work.b(drop={drop}) work.a;\n"
            "  if _n_ > 1; run;\n" + AFTER
        },
    )

    assert ("mart.t.c", "work.nodes.p") in hops(p)
    assert not flags_about(p, "p may also come from work.nodes")


APPLES_AND_PEARS = (
    "data work.a; set raw.apples(keep=crate weight); run;\n"
    "data work.p; set raw.pears(keep=crate weight ripe); run;\n"
)


@pytest.mark.parametrize(
    "query",
    [
        "select * from work.a, work.p where a.crate = p.crate",
        "select * from work.a x left join work.p y on x.crate = y.crate",
        "select x.*, y.* from work.a x full join work.p y\n"
        "  on x.crate = y.crate",
    ],
)
def test_a_star_takes_a_shared_name_from_the_first_table(tmp_path, query):
    """SAS keeps the first: `Variable weight already exists`."""
    step = f"proc sql; create table mart.t as {query}; quit;"

    p = parse(tmp_path, {"j.sas": APPLES_AND_PEARS + step})

    assert {h for h in hops(p) if h[0].startswith("mart.")} == {
        ("mart.t.crate", "work.a.crate"),
        ("mart.t.weight", "work.a.weight"),
        ("mart.t.ripe", "work.p.ripe"),
    }


def test_a_natural_join_takes_a_shared_name_from_both(tmp_path):
    step = (
        "proc sql; create table mart.t as select *\n"
        "  from work.a natural full join work.p; quit;"
    )

    p = parse(tmp_path, {"j.sas": APPLES_AND_PEARS + step})

    assert {h for h in hops(p) if h[0].startswith("mart.")} == {
        ("mart.t.crate", "work.a.crate"),
        ("mart.t.crate", "work.p.crate"),
        ("mart.t.weight", "work.a.weight"),
        ("mart.t.weight", "work.p.weight"),
        ("mart.t.ripe", "work.p.ripe"),
    }


def test_a_shared_name_the_step_tests_on_both_is_the_first_s(tmp_path):
    step = (
        "proc sql; create table work.two as select *\n"
        "  from raw.apples a, raw.pears p\n"
        "  where p.weight > 0 and a.weight > 0; quit;\n"
        "data mart.t; set work.two; keep weight; run;"
    )

    p = parse(tmp_path, {"j.sas": step})

    # the hops into work.two stand under mart.t, one further back
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    of = {c["id"]: tables[c["table_id"]] for c in p["columns"]}
    assert [
        (of[h["source_column_id"]], names[h["source_column_id"]])
        for h in p["lineage_chain"]
        if h["chain_order"] == 2
    ] == [("apples", "weight")]
