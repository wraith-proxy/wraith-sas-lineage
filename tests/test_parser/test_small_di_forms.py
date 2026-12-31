"""Small forms in the code of jobs made by the ETL tool (#261).

Every program is an invented bus company one; the expected values are
worked out by hand from SAS's rules.
"""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

LIBS = "libname src '/s';\nlibname mart '/m';\n"


def job(body: str, before: str = "") -> str:
    header = (
        "/*====================================================*\n"
        " * Step:            Load                A5BUSCO1.BZ00001I *\n"
        " * Transform:       User Written                          *\n"
        " *====================================================*/\n"
    )
    return LIBS + before + header + body


def table_ids(p: dict) -> dict[str, str]:
    return {t["id"]: f"{t['libref']}.{t['name']}".lower() for t in p["tables"]}


def inputs(p: dict) -> set[str]:
    named = table_ids(p)
    return {named[i] for one in p["jobs"] for i in one["inputs"]}


# -- a value read in a loop before the loop sets it again

TRIPS = "src.trips(keep=a b c d)"


def looped(tmp_path, body: str, keep: str = "y") -> set[str]:
    step = f"data mart.t;\n  set {TRIPS};\n{body}\n  keep {keep};\nrun;\n"
    p = parse(tmp_path, {"j.sas": job(step)})
    return {
        source.rsplit(".", 1)[1]
        for target, source in hops(p)
        if target == f"mart.t.{keep}"
    }


LOOPS = {
    "do to": ("x = b; do i = 1 to 3; y = x; x = c; end;", {"b", "c"}),
    "nested": (
        "x = b; do j = 1 to 2; do i = 1 to 3; y = x; end; x = c; end;",
        {"b", "c"},
    ),
    "outer reads inner": (
        "x = b; do j = 1 to 2; y = x; do i = 1 to 3; x = c; end; end;",
        {"b", "c"},
    ),
    "set in both loops": (
        "do j = 1 to 2; x = b; do i = 1 to 3; y = x; x = c; end; end;",
        {"b", "c"},
    ),
    "do while": (
        "x = b; do while(n < 3); n + 1; y = x; x = c; end;",
        {"b", "c"},
    ),
    "do until": (
        "x = b; do until(n > 2); n + 1; y = x; x = c; end;",
        {"b", "c"},
    ),
    "do over": (
        "array v a d; x = b; do over v; y = x; x = c; end;",
        {"b", "c"},
    ),
    "once at most": (
        "x = b; do i = 1 to 1; y = x; x = c; end;",
        {"b", "c"},
    ),
    "a condition": (
        "x = b; do i = 1 to 3; if x then y = a; x = c; end;",
        {"a", "b", "c"},
    ),
    "the while test": (
        "x = b; do while(x < 3); y = a; x = c; end;",
        {"a", "b", "c"},
    ),
    "two turns back": (
        "x = b; z = a; do i = 1 to 3; y = x; x = z; z = c; end;",
        {"a", "b", "c"},
    ),
    "set before use": ("do i = 1 to 3; x = c; y = x; end;", {"c"}),
    "set before use, and after": (
        "do i = 1 to 3; x = c; y = x; x = d; end;",
        {"c"},
    ),
    "set on both branches before use": (
        "do i = 1 to 3; if a then x = c; else x = b; y = x; x = d; end;",
        {"a", "b", "c"},
    ),
    "set after the loop": (
        "x = b; do i = 1 to 3; y = x; end; x = c;",
        {"b"},
    ),
    "set in a later loop": (
        "x = b; do i = 1 to 3; y = x; end; do i = 1 to 3; x = c; end;",
        {"b"},
    ),
}


@pytest.mark.parametrize("name", LOOPS)
def test_a_later_turn_of_a_loop_reads_what_an_earlier_one_set(tmp_path, name):
    body, expected = LOOPS[name]

    assert looped(tmp_path, body) == expected


SET_IN_A_LOOP = {
    # `a` comes from the data set anew on each turn
    "read after the set": (f"set {TRIPS} end=done; y = a; a = c;", {"a"}),
    "written before the set": (
        f"t = b; set {TRIPS} end=done; y = t; t = c;",
        {"b"},
    ),
    "read before the set": (
        f"y = t; set {TRIPS} end=done; t = c;",
        {"c"},
    ),
}


@pytest.mark.parametrize("name", SET_IN_A_LOOP)
def test_a_set_in_a_loop_brings_the_inputs_values_anew(tmp_path, name):
    body, expected = SET_IN_A_LOOP[name]
    step = f"data mart.t;\n  do until(done); {body} end;\n  keep y;\nrun;\n"
    p = parse(tmp_path, {"j.sas": job(step)})

    found = {s for t, s in hops(p) if t == "mart.t.y"}
    assert found == {f"src.trips.{c}" for c in expected}


# -- PROC SORT in place with data set options

MADE = "data mart.t; set src.trips(keep=a b c); run;\n"
NEXT = "data mart.u; set mart.t; run;\n"
SORTS = {
    "rename": ("mart.t(rename=(c=d))", "", {"a", "b", "d"}),
    "rename and drop": ("mart.t(drop=b rename=(c=d))", "", {"a", "d"}),
    "rename and keep": ("mart.t(keep=a c rename=(c=d))", "", {"a", "d"}),
    "rename out": ("mart.t(rename=(c=d))", "out=mart.s", {"a", "b", "c"}),
    "drop": ("mart.t(drop=b)", "", {"a", "c"}),
    "keep": ("mart.t(keep=a c)", "", {"a", "c"}),
}


@pytest.mark.parametrize("name", SORTS)
def test_a_sort_leaves_the_columns_its_options_say(tmp_path, name):
    data, out, expected = SORTS[name]
    sort = f"proc sort data={data} {out}; by a; run;\n"
    p = parse(tmp_path, {"j.sas": job(MADE + sort + NEXT)})

    found = hops(p)
    assert {t for t, _ in found if t.startswith("mart.u.")} == {
        f"mart.u.{c}" for c in expected
    }
    renamed = "rename" in data
    assert (("mart.t.d", "mart.t.c") in found) == (renamed and not out)
    assert (("mart.s.d", "mart.t.c") in found) == bool(out)


def test_names_traded_in_place_are_flagged_not_hopped(tmp_path):
    sort = "proc sort data=mart.t(rename=(a=b b=a)); by a; run;\n"
    p = parse(tmp_path, {"j.sas": job(MADE + sort)})

    assert not {h for h in hops(p) if h[1].startswith("mart.t.")}
    assert [f for f in p["flags"] if "trade names" in f["context"]]


def test_a_rename_in_place_of_a_table_not_made_here_is_a_hop(tmp_path):
    sort = "proc sort data=mart.t(rename=(c=d)); by d; run;\n"
    p = parse(tmp_path, {"j.sas": job(sort)})

    assert hops(p) == {("mart.t.d", "mart.t.c")}


# -- the tables a job reads and writes nothing from

MAKES = "data mart.t; set src.y(keep=k); run;\n"
READS = {
    "compare": "proc compare base=mart.x compare=mart.t; run;\n",
    "compare with a table of differences": (
        "proc compare base=mart.x compare=mart.t out=work.d; run;\n"
    ),
    "hash in data _null_": (
        "data _null_;\n  if _n_ = 1 then do;\n"
        "    declare hash h(dataset: 'mart.x');\n    h.defineKey('k');\n"
        "    h.defineDone();\n  end;\n  stop;\nrun;\n"
    ),
    "set for the number of rows": (
        "data _null_;\n  if 0 then set mart.x nobs=n;\n"
        "  call symputx('n', n);\n  stop;\nrun;\n"
    ),
    "number of rows in a step that writes": (
        "data mart.u;\n  if 0 then set mart.x nobs=n;\n  set src.y;\n"
        "  share = n;\nrun;\n"
    ),
    "report in a macro": (
        "%macro show;\n  proc print data=mart.x; run;\n%mend show;\n%show;\n"
    ),
    "compare in a macro": (
        "%macro show;\n  proc compare base=mart.x compare=mart.t; run;\n"
        "%mend;\n%show\n"
    ),
}


@pytest.mark.parametrize("name", READS)
def test_a_table_only_looked_at_is_an_input_of_the_job(tmp_path, name):
    p = parse(tmp_path, {"j.sas": job(MAKES + READS[name])})

    assert inputs(p) == {"mart.x"}


def test_a_report_in_a_macro_that_takes_the_table_is_flagged(tmp_path):
    call = (
        "%macro show(t);\n  proc freq data=&t; run;\n%mend;\n%show(mart.x);\n"
    )
    p = parse(tmp_path, {"j.sas": job(MAKES + call)})

    assert [f for f in p["flags"] if "%show: lineage not" in f["context"]]


# -- a table made before the first step header

KEYED = (
    "proc sql;\n  create table mart.t (route char(4) primary key,\n"
    "    fare num);\n  insert into mart.t select route, fare from src.trips;\n"
    "quit;\n"
)
REMADE = {
    "data step": "data mart.t; set src.other; run;\n",
    "after the macros of the tool": (
        "%macro etls_start;\n  %put start;\n%mend;\n%etls_start;\n"
        "data mart.t; set src.other; run;\n"
    ),
    "create table": (
        "proc sql;\n  create table mart.t as select * from src.other;\nquit;\n"
    ),
}
PLAIN = "data mart.u; set src.y; run;\n"


def key(p: dict) -> list[str]:
    (table,) = [t for t in p["tables"] if t["name"].lower() == "t"]
    return [
        c["name"].lower()
        for c in p["columns"]
        if c["table_id"] == table["id"] and c.get("primary_key_position")
    ]


def test_the_key_one_job_states_is_listed(tmp_path):
    other = job(PLAIN, before="data work.w; set src.other; run;\n")
    p = parse(tmp_path, {"a.sas": job(KEYED), "b.sas": other})

    assert key(p) == ["route"]


# Another job makes the table anew and states no key, so none holds.
@pytest.mark.parametrize("where", ["before", "after"])
@pytest.mark.parametrize("name", REMADE)
def test_a_table_made_anew_takes_away_the_key(tmp_path, name, where):
    if where == "before":
        other = job(PLAIN, before=REMADE[name])
    else:
        other = job(REMADE[name])
    p = parse(tmp_path, {"a.sas": job(KEYED), "b.sas": other})

    assert key(p) == []


def test_a_key_stated_before_the_first_step_holds(tmp_path):
    other = job(PLAIN, before=KEYED)
    p = parse(tmp_path, {"a.sas": job(KEYED), "b.sas": other})

    assert key(p) == ["route"]


# -- strings in a DATA _null_ step


def test_a_hash_written_in_a_string_is_no_input(tmp_path):
    step = (
        "data _null_;\n  put \"declare hash h(dataset:'mart.s1')\";\n"
        "  x = '_new_ hash(dataset:\"mart.s2\")';\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": job(MAKES + step)})

    assert inputs(p) == set()


def test_a_semicolon_in_a_string_ends_no_hash_declaration(tmp_path):
    step = (
        "data _null_;\n  declare hash h(ordered: 'a;b', "
        "dataset: 'mart.x');\n  h.defineDone();\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": job(MAKES + step)})

    assert inputs(p) == {"mart.x"}


# -- a table name that cannot be read is said to be so


def flagged(p: dict, reason: str) -> list[str]:
    return [f["context"] for f in p["flags"] if f["reason"] == reason]


NULL = "data _null_;\n  {}\n  stop;\nrun;\n"
NOT_KNOWN = {
    "hash": NULL.format('declare hash h(dataset: "mart.&zz");'),
    "set for the number of rows": NULL.format("if 0 then set mart.&zz;"),
    "compare base": "proc compare base=mart.&zz compare=mart.t; run;\n",
    "set": NULL.format("set mart.&zz;"),
    "report": "proc print data=mart.&zz; run;\n",
}


@pytest.mark.parametrize("name", NOT_KNOWN)
def test_a_table_name_not_known_is_flagged(tmp_path, name):
    p = parse(tmp_path, {"j.sas": job(MAKES + NOT_KNOWN[name])})

    assert [c for c in flagged(p, "macro_unresolved") if "&zz" in c]


@pytest.mark.parametrize(
    "value", ["cats('mart.','x')", "source_name", "'mart.'||member"]
)
def test_a_hash_data_set_worked_out_at_run_time_is_flagged(tmp_path, value):
    step = NULL.format(f"declare hash h(dataset: {value});")
    p = parse(tmp_path, {"j.sas": job(MAKES + step)})

    assert inputs(p) == set()
    assert [c for c in flagged(p, "hand_written_code") if "hash" in c]


# -- PROC SORT in place: what cannot be followed

NAME_LITERALS = {
    "from a name literal": "mart.t(rename=('my col'n=d))",
    "to a name literal": "mart.t(rename=(c='new col'n))",
}


@pytest.mark.parametrize("name", NAME_LITERALS)
def test_a_rename_of_a_name_literal_is_flagged_not_hopped(tmp_path, name):
    sort = f"proc sort data={NAME_LITERALS[name]}; by a; run;\n"
    p = parse(tmp_path, {"j.sas": job(MADE + sort + NEXT)})

    assert not {h for h in hops(p) if h[0] != h[1] and "mart." in h[1]}
    assert [c for c in flagged(p, "hand_written_code") if "PROC SORT" in c]


def sort_in_place(rename: str) -> str:
    return f"proc sort data=mart.t(rename=({rename})); by _all_; run;\n"


def test_a_second_sort_that_renames_back_adds_no_circle(tmp_path):
    code = MADE + sort_in_place("c=d") + sort_in_place("d=c") + NEXT
    p = parse(tmp_path, {"j.sas": job(code)})

    found = hops(p)
    assert ("mart.t.c", "mart.t.d") not in found
    assert ("mart.u.c", "mart.t.c") in found
    assert [c for c in flagged(p, "hand_written_code") if "trade names" in c]


def sources(p: dict, column: str) -> set[str]:
    return {source for target, source in hops(p) if target == column}


LATER = {
    "data step": "data mart.u; set mart.t; e = a; f = c; run;\n",
    "query": (
        "proc sql;\n  create table mart.u as\n"
        "  select a as e, c as f from mart.t;\nquit;\n"
    ),
    "after another sort": sort_in_place("a=g")
    + "data mart.u; set mart.t; e = g; f = c; run;\n",
}


@pytest.mark.parametrize("name", LATER)
def test_a_column_that_traded_names_is_not_read_as_it_was(tmp_path, name):
    code = MADE + sort_in_place("a=b b=a") + LATER[name]
    p = parse(tmp_path, {"j.sas": job(code)})

    assert sources(p, "mart.u.e") == set()
    assert sources(p, "mart.u.f") == {"mart.t.c"}
    assert [c for c in flagged(p, "hand_written_code") if "traded" in c]


def test_a_pair_beside_a_trade_keeps_its_hop(tmp_path):
    p = parse(tmp_path, {"j.sas": job(MADE + sort_in_place("c=y a=b b=a"))})

    assert {h for h in hops(p) if h[1].startswith("mart.")} == {
        ("mart.t.y", "mart.t.c")
    }


def test_a_chain_of_renames_is_no_trade(tmp_path):
    later = "data mart.u; set mart.t; run;\n"
    p = parse(
        tmp_path, {"j.sas": job(MADE + sort_in_place("a=b b=z") + later)}
    )

    assert sources(p, "mart.t.z") == {"mart.t.b"}
    assert sources(p, "mart.u.z") == {"mart.t.z"}
    # `b` now holds what `a` held, and is not traced to the old `b`.
    assert sources(p, "mart.u.b") == set()


# -- data set options on the tables of PROC SQL (#402)


GENERATED = (
    "/*====================================================*\n"
    " * Step:            Extract             A5BUSCO1.BZ00002I *\n"
    " * Transform:       Extract                             *\n"
    " *====================================================*/\n"
)


def sql(tmp_path, statements: str) -> dict:
    step = f"proc sql;\n{statements}\nquit;\ndata mart.z; set work.t; run;\n"
    return parse(tmp_path, {"j.sas": LIBS + GENERATED + step})


def fed(p: dict) -> dict[str, set[str]]:
    """The `src` columns behind each column of work.t, seen from the mart
    that copies it."""
    found: dict[str, set[str]] = {}
    for target, source in hops(p, every=True):
        if target.startswith("mart.z.") and source.startswith("src."):
            found.setdefault(target.removeprefix("mart.z."), set()).add(source)
    return found


def columns(p: dict, table: str) -> set[str]:
    named = table_ids(p)
    return {
        c["name"].lower()
        for c in p["columns"]
        if named[c["table_id"]] == table
    }


SELECTED = "create table work.t{made} as select k, amt, z from src.a{read};"


@pytest.mark.parametrize(
    ("made", "expected"),
    [
        ("(drop=amt z)", {"k": "k"}),
        ("(keep=k)", {"k": "k"}),
        ("(rename=(k=id) drop=amt z)", {"id": "k"}),
        # keep= applies before rename=, so it says the old name
        ("(rename=(amt=val) keep=k amt)", {"k": "k", "val": "amt"}),
        ("(compress=yes drop=amt z)", {"k": "k"}),
    ],
)
def test_the_new_tables_options_are_applied(tmp_path, made, expected):
    p = sql(tmp_path, SELECTED.format(made=made, read=""))
    assert fed(p) == {t: {f"src.a.{s}"} for t, s in expected.items()}
    assert columns(p, "work.t") == columns(p, "mart.z") == set(expected)


@pytest.mark.parametrize("made", ["", "(compress=yes)", "(where=(amt>0))"])
def test_options_that_say_no_column_change_nothing(tmp_path, made):
    p = sql(tmp_path, SELECTED.format(made=made, read="(where=(k>1))"))
    assert set(fed(p)) == {"k", "amt", "z"}


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        (
            "select x.id, x.val from src.a(keep=k amt "
            "rename=(k=id amt=val)) as x",
            {"id": "src.a.k", "val": "src.a.amt"},
        ),
        ("select id from src.a(rename=(k=id))", {"id": "src.a.k"}),
        (
            "select a.k, b.id from src.a(drop=z) as a, "
            "src.b(rename=(k=id)) as b",
            {"k": "src.a.k", "id": "src.b.k"},
        ),
        (
            "select * from src.a(keep=k z)",
            {"k": "src.a.k", "z": "src.a.z"},
        ),
    ],
)
def test_a_read_tables_options_are_applied(tmp_path, statement, expected):
    p = sql(tmp_path, f"create table work.t as {statement};")
    assert fed(p) == {t: {s} for t, s in expected.items()}


def test_a_star_leaves_out_what_the_options_of_its_table_drop(tmp_path):
    p = sql(
        tmp_path,
        "create table work.p as select k, amt from src.a;\n"
        "create table work.t as select * from work.p(drop=amt);",
    )
    assert columns(p, "work.t") == {"k"}


@pytest.mark.parametrize(
    "select",
    [
        "select k, amt from src.a(drop=amt)",
        "select k, amt from src.a(keep=k)",
        "select k, amt from src.a(rename=(amt=val))",
    ],
)
def test_a_column_a_read_table_no_longer_has_is_a_gap(tmp_path, select):
    p = sql(tmp_path, f"create table work.t as {select};")
    assert fed(p) == {"k": {"src.a.k"}}
    assert "amt" not in columns(p, "src.a")
    assert gapped(p, "amt")


def test_an_insert_reads_a_table_by_its_options(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t (k num);\n"
        "insert into work.t (k) select id from src.a(rename=(k=id));",
    )
    assert fed(p) == {"k": {"src.a.k"}}


@pytest.mark.parametrize(
    "statement",
    [
        "create table work.t(frob=1) as select k from src.a",
        "create table work.t as select k from src.a(frob=1)",
        "create table work.t as select k from src.a(keep=k drop=z)",
    ],
)
def test_an_option_that_is_not_read_gives_a_gap(tmp_path, statement):
    p = sql(tmp_path, f"{statement};")
    assert fed(p) == {}
    named = table_ids(p)
    assert any(
        named[g["table_id"]] == "work.t" and g["reason"] == "step_not_read"
        for g in p["gaps"]
    )


def test_options_written_in_a_string_are_text(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t as select k, 'from x(frob=1)' as s from src.a;",
    )
    assert set(fed(p)) == {"k"}
    assert columns(p, "work.t") == {"k", "s"}


def gapped(p: dict, column: str) -> bool:
    ids = {c["id"] for c in p["columns"] if c["name"].lower() == column}
    return any(g["column_id"] in ids for g in p["gaps"])


def test_a_comma_list_goes_on_after_an_inline_view(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t as select a.k, b.id from "
        "(select k from src.a) as a, src.b(rename=(k=id)) as b;",
    )
    assert fed(p) == {"k": {"src.a.k"}, "id": {"src.b.k"}}


def test_as_select_in_a_label_does_not_start_the_query(tmp_path):
    p = sql(
        tmp_path,
        'create table work.t(label="copy as select") as select k from src.a;',
    )
    assert fed(p) == {"k": {"src.a.k"}}
    assert columns(p, "work.t") == {"k"}


def test_the_options_on_an_inserts_table_lose_no_hop(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t (k num, amt num);\n"
        "insert into work.t(drop=amt) (k) select k from src.a;",
    )
    assert fed(p) == {"k": {"src.a.k"}}


def test_an_unread_option_on_an_inserts_table_gives_a_gap(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t (k num);\n"
        "insert into work.t(frob=1) (k) select k from src.a;",
    )
    assert fed(p) == {}
    assert any(g["reason"] == "step_not_read" for g in p["gaps"])


def test_an_insert_with_options_and_no_names_keeps_its_gap(
    tmp_path,
):
    p = sql(
        tmp_path,
        "create table work.t (amt num, k num);\n"
        "insert into work.t(drop=amt) select k from src.a;",
    )
    assert fed(p) == {}
    assert any("does not name" in g["context"] for g in p["gaps"])


def test_rename_on_an_inserts_table_gives_a_gap(tmp_path):
    p = sql(
        tmp_path,
        "create table work.t (k num);\n"
        "insert into work.t(rename=(k=kk)) (kk) select k from src.a;",
    )
    assert fed(p) == {}
    assert any("RENAME= on" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "query",
    [
        "select k, amt from src.a union "
        "select k, amt from src.a(rename=(x=amt))",
        "select k, amt from src.a where k in (select k from src.a(keep=k))",
    ],
)
def test_a_table_read_with_and_without_options_gives_a_gap(tmp_path, query):
    p = sql(tmp_path, f"create table work.t as {query};")
    assert fed(p) == {}
    assert any("two sets of options" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "head",
    [
        "create table work.t (k num);\n"
        "insert into work.t(bulkload=yes dbcommit=100) (k)",
        "create table work.t(bulkload=yes insertbuff=50) as",
    ],
)
def test_options_on_how_rows_are_loaded_lose_no_hop(tmp_path, head):
    assert fed(sql(tmp_path, f"{head} select k from src.a;")) == {
        "k": {"src.a.k"}
    }


# -- table options held in a macro variable (#412)


@pytest.mark.parametrize(
    "lets, statement",
    [
        (
            "%let o=drop=amt;",
            "create table work.t(&o) as select k, amt from src.a;",
        ),
        (
            "%let o=drop=amt;",
            "create table work.t as select k, amt from src.a(&o);",
        ),
        (
            "%let v=amt;",
            "create table work.t(drop=&v) as select k, amt from src.a;",
        ),
        ("%let o=;", "create table work.t(&o) as select k from src.a;"),
    ],
)
def test_options_held_in_a_known_variable_are_applied(
    tmp_path, lets, statement
):
    p = sql(tmp_path, f"{lets}\n{statement}")

    assert fed(p) == {"k": {"src.a.k"}}
    assert "amt" not in fed(p)


@pytest.mark.parametrize(
    "statement",
    [
        "create table work.t(&o) as select k, amt from src.a;",
        "create table work.t(drop=&o) as select k, amt from src.a;",
        "create table work.t as select k, amt from src.a(&o);",
        "create table work.t(&o where=(k>0)) as select k, amt from src.a;",
    ],
)
def test_options_in_an_unknown_variable_give_a_gap(tmp_path, statement):
    p = sql(tmp_path, statement)

    assert "amt" not in fed(p)
    assert p["gaps"]


@pytest.mark.parametrize("let", ["%let c=k, amt;", ""])
def test_a_column_list_in_a_variable_is_no_option(tmp_path, let):
    p = sql(
        tmp_path, f"{let}\ninsert into work.t(&c) select k, amt from src.a;"
    )

    assert not any("option" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "head, call",
    [
        ("%macro m(c=amt);", "%m()"),
        ("%macro m(c);", "%m(amt)"),
        ("%macro m; %local c; %let c=amt;", "%m"),
    ],
)
def test_the_value_inside_a_macro_wins_over_the_global(tmp_path, head, call):
    step = (
        f"%let c=k;\n{head}\nproc sql; create table work.t(drop=&c) as "
        f"select k, amt from src.a; quit;\n%mend;\n{call}\n"
    )
    p = parse(tmp_path, {"j.sas": LIBS + GENERATED + step})

    assert hops(p, every=True) == {("work.t.k", "src.a.k")}
