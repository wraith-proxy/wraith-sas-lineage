"""A step that could not be translated loses no column in silence."""

import json

import pytest

from tests.test_parser.test_metadata_run import _RUN as RUN
from tests.test_parser.test_metadata_run import _parse as run_metadata
from tests.test_parser.test_user_program_lineage import parse

HEAD = """\
libname src '/s';
libname mart '/m';
proc sort data=src.trips(keep=route fare) out=work.sorted;
  by route fare;
run;
proc means data=work.sorted noprint;
  by route;
  var fare;
  output out=work.stats(drop=_type_ _freq_) mean=avg_fare n=trips;
run;
"""
KEEP = "keep route avg_fare trips spread;"


def job(
    let="%let keys = route;\n",
    options="",
    merged="",
    by="route",
    keep=KEEP,
) -> str:
    return f"""\
{let}{HEAD}data mart.t{options};
  merge work.sorted{merged} work.stats;
  by {by};
  retain low;
  if first.route then low = fare;
  if last.route;
  spread = low + trips;
  {keep}
run;
"""


def test_a_prefix_list_in_set_names_no_table(tmp_path):
    code = "data mart.t; set src.a: (where=(x>1)) src.b; run;\n"
    p = parse(tmp_path, {"j.sas": code})

    names = {f"{t['libref']}.{t['name']}".lower() for t in p["tables"]}
    assert names == {"mart.t", "src.b"}
    assert [g["context"] for g in p["gaps"]] == [
        "the step could not be read: a list of the tables with one prefix"
    ]


def columns(p: dict) -> set[str]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == "t"}
    return {c["name"].lower() for c in p["columns"] if c["table_id"] in ids}


def sources(p: dict) -> dict[str, set[str]]:
    """Each column of MART.T, with the columns of SRC.TRIPS behind it."""
    tables = {t["id"]: t for t in p["tables"]}
    cols = {c["id"]: c for c in p["columns"]}
    fed: dict[str, set[str]] = {}
    for hop in p["lineage_chain"]:
        fed.setdefault(hop["mart_column_id"], set()).add(
            hop["source_column_id"]
        )

    def ends(i: str, seen: frozenset) -> set[str]:
        t = tables[cols[i]["table_id"]]
        if t["libref"].lower() == "src":
            return {cols[i]["name"].lower()}
        return {
            e for s in fed.get(i, set()) - seen for e in ends(s, seen | {i})
        }

    return {
        cols[i]["name"].lower(): ends(i, frozenset())
        for i in fed
        if tables[cols[i]["table_id"]]["name"].lower() == "t"
    }


def gaps(p: dict) -> list[tuple[str | None, str]]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == "t"}
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    return [
        (names.get(g["column_id"]), g["context"])
        for g in p["gaps"]
        if g["table_id"] in ids
    ]


FILLED = {
    "written out": job(),
    "by": job(by="&keys"),
    "keep": job(keep="keep &keys avg_fare trips spread;"),
    "keep=": job(options="(keep=&keys avg_fare trips spread)", keep=""),
    "where=": job(merged='(where=(route ne "&keys"))'),
    "where= on the output": job(options='(where=(route ne "&keys"))'),
}


@pytest.mark.parametrize("name", FILLED)
def test_a_known_variable_hides_no_column(tmp_path, name):
    p = parse(tmp_path, {"j.sas": FILLED[name]})

    assert columns(p) == {"route", "avg_fare", "trips", "spread"}
    assert sources(p) == {
        "route": {"route"},
        "avg_fare": {"fare"},
        "trips": {"fare"},
        "spread": {"fare", "route"},
    }
    assert gaps(p) == []
    tables = {c["id"]: c for c in p["columns"]}
    assert {"fare", "trips"} <= {
        tables[h["source_column_id"]]["name"].lower()
        for h in p["lineage_chain"]
        if tables[h["mart_column_id"]]["name"].lower() == "spread"
    }


SYMPUT = "data _null_; set src.x; call symput('keys', name); run;\n"
UNKNOWN = {
    "never set": job(let="", by="&keys"),
    "set by call symput": job(by="&keys", let="%let keys = route;\n" + SYMPUT),
    "never set, in keep": job(let="", keep="keep &keys spread;"),
    "never set, in keep=": job(let="", options="(keep=&keys spread)", keep=""),
}


@pytest.mark.parametrize("name", UNKNOWN)
def test_an_unknown_variable_keeps_a_gap_that_says_so(tmp_path, name):
    p = parse(tmp_path, {"j.sas": UNKNOWN[name]})

    whole = [context for column, context in gaps(p) if column is None]
    assert any("keys" in context.lower() for context in whole), gaps(p)


@pytest.mark.parametrize(
    "test", ['route ne "&keys"', "route = &keys", "route in (&keys)"]
)
def test_a_value_nothing_sets_hides_no_column_where_it_picks_rows(
    tmp_path, test
):
    p = parse(tmp_path, {"j.sas": job(let="", merged=f"(where=({test}))")})

    assert columns(p) == {"route", "avg_fare", "trips", "spread"}
    assert sources(p)["spread"] == {"fare", "route"}
    assert gaps(p) == []
    assert any("the value of &keys" in f["context"] for f in p["flags"])


# refused: a value kept from row to row beside a merge
MERGE = "data mart.t; merge src.a src.b; by x; retain n 0; "
PARTLY = {
    "no keep, inputs unknown": MERGE + "run;\n",
    "a name list in keep": MERGE + "keep x total:; run;\n",
    "a range in keep": MERGE + "keep x a--c; run;\n",
    "a filled name list in keep": (
        "%let k = total:;\n" + MERGE + "keep x &k; run;\n"
    ),
    "a filled drop, keep not said": (
        "%let k = a;\n" + MERGE + "drop &k; run;\n"
    ),
}


@pytest.mark.parametrize("name", PARTLY)
def test_a_step_partly_read_keeps_a_gap_for_the_rest(tmp_path, name):
    p = parse(tmp_path, {"j.sas": PARTLY[name]})

    assert "x" in columns(p)
    assert None in [column for column, _ in gaps(p)], gaps(p)
    assert not [c for c in columns(p) if ":" in c or "--" in c]


def test_a_query_partly_read_keeps_a_gap_for_the_rest(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql; create table mart.t as "
            "select x, &u as y from src.a; quit;\n"
            "data work.z; set mart.t(keep=x y); run;\n"
        },
    )

    whole = [context for column, context in gaps(p) if column is None]
    assert any("&u" in context for context in whole), gaps(p)


def test_a_variable_only_declared_is_listed(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data work.a; x = 1; k = 2; run;\n"
            "data mart.t; merge work.a work.a(rename=(x=w)); by k;\n"
            "  length z $ 3; retain n 0; run;\n"
        },
    )

    assert {"k", "x", "w", "z", "n"} <= {c["name"] for c in p["columns"]}
    assert not gaps(p), gaps(p)


def test_the_rename_option_of_the_output_is_applied(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t(keep=m n rename=(n=seats)); "
            "set src.a; rename one=m; n = two; retain z 0; run;\n"
        },
    )

    assert sources(p) == {"m": {"one"}, "seats": {"two"}}


CSV = """\
data work.trips;
  infile '/s/trips.csv' dsd firstobs=2 truncover;
  input route $ fare day;
  {more}
run;
proc sort data=work.trips(keep=route fare) out=mart.t;
  by route;
run;
"""


def table_gaps(p: dict) -> set[str]:
    """The tables with a Gap for the whole of them."""
    names = {t["id"]: t["name"].lower() for t in p["tables"]}
    return {names[g["table_id"]] for g in p["gaps"] if not g["column_id"]}


def test_a_file_read_with_every_column_listed_has_no_table_gap(tmp_path):
    p = parse(
        tmp_path, {"j.sas": "libname mart '/m';\n" + CSV.format(more="")}
    )

    assert columns(p) == {"route", "fare"}
    assert not {"trips", "t"} & table_gaps(p), p["gaps"]


def test_a_file_read_that_is_followed_lists_every_column(tmp_path):
    job_text = "libname mart '/m';\n" + CSV.format(more="drop day;")
    p = parse(tmp_path, {"j.sas": job_text})

    assert "trips" not in table_gaps(p), p["gaps"]


def traced(extra: str, options: str = "", read: str = "keep=route fare"):
    return (
        f"data mart.t{options};\n"
        f"  set src.trips({read});\n"
        f"  retain low;\n  low = route;\n  {extra}\nrun;\n"
    )


DROPS = {
    "a filled prefix in drop=": "%let v = f:;\n" + traced("", "(drop=&v)"),
    "a prefix in drop=": traced("", "(drop=f:)"),
    "a prefix in drop": traced("drop f:;"),
    "a prefix in keep=": traced("", "(keep=r: low)"),
    "a prefix in keep= of the input": traced("", "", "keep=r:"),
}


@pytest.mark.parametrize("name", DROPS)
def test_a_dropped_prefix_is_no_column(tmp_path, name):
    p = parse(tmp_path, {"j.sas": "libname src '/s';\n" + DROPS[name]})

    assert columns(p) == {"route", "low"}


BY_ORDER = {
    "a range in drop=": traced("", "(drop=fare--day)"),
    "a range in drop": traced("drop fare -- day;"),
    "a list by type in drop=": traced("", "(drop=_numeric_)"),
    "a filled list by type": "%let v = _numeric_;\n" + traced("drop &v;"),
}


@pytest.mark.parametrize("name", BY_ORDER)
def test_a_list_not_known_lists_no_doubtful_column(tmp_path, name):
    p = parse(tmp_path, {"j.sas": "libname src '/s';\n" + BY_ORDER[name]})

    assert "fare" not in columns(p)
    assert "t" in table_gaps(p), p["gaps"]


RENAMED = {
    "written out": traced("", read="keep=route fare rename=(fare=price)"),
    "filled": "%let n = price;\n"
    + traced("", read="keep=route fare rename=(fare=&n)"),
}


@pytest.mark.parametrize("name", RENAMED)
def test_a_renamed_input_column_has_only_its_new_name(tmp_path, name):
    text = RENAMED[name].replace("low = route;", "low = price;")
    p = parse(tmp_path, {"j.sas": "libname src '/s';\n" + text})

    assert columns(p) == {"route", "price", "low"}
    assert sources(p) == {
        "route": {"route"},
        "price": {"fare"},
        "low": {"fare"},
    }


# the normal form of a user-written step in generated code
NAMED_BY_MACRO = """\
libname src '/s';
libname mart '/m';
%let MIN = 2;
%let _INPUT1 = work.sorted;
%let _INPUT2 = work.stats;
%let _OUTPUT = work.w1;
proc sort data=src.trips(keep=route fare) out=work.sorted;
  by route fare;
run;
proc means data=work.sorted noprint;
  by route;
  var fare;
  output out=work.stats(drop=_type_ _freq_) mean=avg_fare n=trips;
run;
data &_OUTPUT;
  merge &_INPUT1 (keep = ROUTE FARE)
        &_INPUT2 (where = (TRIPS >= &MIN) in = enough);
  by ROUTE;
  if enough;
  retain seq low;
  if first.ROUTE then do;
    seq = 0;
    low = .;
  end;
  seq + 1;
  position = 0.9 * (TRIPS - 1) + 1;
  if seq = floor(position) then low = FARE;
  if last.ROUTE;
  P90 = low + position;
  keep ROUTE AVG_FARE P90 TRIPS;
run;
proc sql;
  create table mart.t as select * from work.w1;
quit;
"""


def test_tables_named_by_known_variables_are_traced(tmp_path):
    p = parse(tmp_path, {"j.sas": NAMED_BY_MACRO})

    assert columns(p) == {"route", "avg_fare", "p90", "trips"}
    assert sources(p) == {
        "route": {"route"},
        "avg_fare": {"fare"},
        "trips": {"fare"},
        "p90": {"fare", "route"},
    }
    assert not {"w1", "t"} & table_gaps(p), p["gaps"]
    assert gaps(p) == []


CSV_MORE = """\
libname mart '/m';
data mart.t;
  infile '/s/trips.csv' dsd firstobs=2 truncover;
  input route $ fare day;
  {more}
run;
"""

# each with the columns it adds
COMPUTED = {
    "n + 1;": {"n"},
    "retain z 0;": {"z"},
    "length z $8;": {"z"},
}


def test_a_call_that_is_not_followed_keeps_the_table_gap(tmp_path):
    step = CSV_MORE.format(more="call scan(route, 1, p, l);")
    p = parse(tmp_path, {"j.sas": step})

    assert columns(p) == {"route", "fare", "day"}
    assert "t" in table_gaps(p), p["gaps"]


@pytest.mark.parametrize("more", COMPUTED)
def test_a_file_step_with_a_column_of_its_own_lists_it(tmp_path, more):
    p = parse(tmp_path, {"j.sas": CSV_MORE.format(more=more)})

    assert columns(p) == {"route", "fare", "day", *COMPUTED[more]}
    assert "t" not in table_gaps(p), p["gaps"]


@pytest.mark.parametrize(
    "read",
    ["keep=route fare drop=f:", "keep=route fare drop=fare"],
)
def test_the_drop_of_an_input_applies_beside_its_keep(tmp_path, read):
    text = traced("", read=read)
    p = parse(tmp_path, {"j.sas": "libname src '/s';\n" + text})

    assert columns(p) == {"route", "low"}


# the metadata maps NOC_CODE of this job from another table
MAPPED = """\
libname ods '/o';
libname mart '/m';
data mart.operator_checked;
  set ods.operator(keep=noc_code operator_name);
  drop %sysfunc(nofn(x));
run;
"""


def test_a_mapping_does_not_hide_that_the_code_may_drop_a_column(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "MART_OPERATOR_CHECKED.sas").write_text(MAPPED)
    result, out = run_metadata(
        tmp_path, "--metadata-run", str(RUN), "--code-dir", str(code)
    )
    assert result.exit_code == 0, result.output
    p = json.loads(out.read_text())

    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    doubted = {
        names[g["column_id"]]
        for g in p["gaps"]
        if "a column may be left out" in g["context"]
    }
    assert doubted == {"noc_code", "operator_name"}


FILE_FORM = """\
libname src '/s';
libname mart '/m';
data work.a;
  infile '/s/trips.csv' dsd firstobs=2 truncover;
  attrib route length = $4 format = $4. informat = $4. label = 'Route';
  attrib fare length = 8 format = 8.2 informat = 8. label = 'Fare';
  attrib day length = 8 format = date9. informat = date9. label = 'Day';
  input route fare day;
run;
proc sort data=work.a out=work.b;
  by route;
run;
%let _OUTPUT = mart.t;
data &_OUTPUT;
  merge work.b;
  by route;
  retain low;
  if first.route then low = fare;
  keep route fare;
run;
"""


def test_attrib_in_a_file_step_keeps_the_columns_known(tmp_path):
    p = parse(tmp_path, {"j.sas": FILE_FORM})

    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    listed: dict[str, set[str]] = {}
    for c in p["columns"]:
        listed.setdefault(tables[c["table_id"]], set()).add(c["name"].lower())
    assert listed["a"] == listed["b"] == {"route", "fare", "day"}
    assert listed["t"] == {"route", "fare"}
    hops = {h["mart_column_id"] for h in p["lineage_chain"]}
    assert {c["id"] for c in p["columns"] if tables[c["table_id"]] == "t"} <= (
        hops
    )
    assert p["gaps"] == []


def test_a_table_only_if_0_then_set_names_gives_no_value(tmp_path):
    code = (
        "data mart.t; if 0 then set src.a(keep=route fare);"
        " set src.b; twice = fare; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert columns(p) == {"route", "fare", "twice"}
    assert sources(p) == {"fare": {"fare"}, "twice": {"fare"}}
    assert {c["table_id"] for c in p["columns"] if c["name"] == "fare"} == {
        t["id"] for t in p["tables"] if t["name"].lower() in {"b", "t"}
    }
    assert "route" in {column for column, _ in gaps(p)}


STATS = (
    "proc means data=src.a noprint nway; class route; var fare;\n"
    "output out=work.stats sum(fare)=total n=days; run;\n"
)


@pytest.mark.parametrize(
    "other, placed",
    [("src.b(keep=route name)", True), ("src.b", False)],
)
def test_a_name_is_placed_when_no_other_input_can_hold_it(
    tmp_path, other, placed
):
    code = STATS + (
        f"data mart.t; merge work.stats {other}; by route;"
        " mean = total / days; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert ("mean" not in {column for column, _ in gaps(p)}) is placed


def hops(p: dict) -> set[tuple[str, str]]:
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    cols = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in p["columns"]
    }
    return {
        (cols[h["source_column_id"]], cols[h["mart_column_id"]])
        for h in p["lineage_chain"]
    }


BUILT_NAME = """\
libname l 'x';
%let vars=a-b;
%macro m;
  %let w=base;
  %let keep&w = id;
  data &w;
    set l.src;
    %do j=1 %to 2;
      %let v=%scan(&vars,&j,'-');
      %let keep&w = &&keep&w &v._&w;
      &v._&w = &v + 1;
    %end;
  run;
  data out; set &w(keep=&&keep&w); run;
%mend;
%m;
"""


def test_a_let_whose_name_is_built_from_macro_variables(tmp_path):
    p = parse(tmp_path, {"j.sas": BUILT_NAME})

    # only the columns of L.SRC that no code names are not listed
    assert [g["context"] for g in p["gaps"]] == [
        "it copies every column of its input, and they are not listed"
    ]
    assert hops(p) >= {
        ("l.src.a", "work.out.a_base"),
        ("l.src.b", "work.out.b_base"),
        ("l.src.id", "work.out.id"),
        ("work.base.a_base", "work.out.a_base"),
        ("work.base.b_base", "work.out.b_base"),
        ("work.base.id", "work.out.id"),
    }


def unsettled(statement: str) -> str:
    return f"""\
libname l 'x';
%macro m;
  %let old = a;
  {statement}
  data out; set l.src(keep=&old); run;
%mend;
%m;
"""


UNSETTLED = {
    "a name nothing gives": "%let o&nowhere = b;",
    "nothing but a reference": "%let &nowhere = b;",
    "no macro name": "%let w = x y; %let o&w = b;",
    "a function": "%let %upcase(old) = b;",
    "local": "%local o&nowhere;",
}


@pytest.mark.parametrize("name", UNSETTLED)
def test_after_a_name_that_is_not_settled_no_value_is_certain(tmp_path, name):
    p = parse(tmp_path, {"j.sas": unsettled(UNSETTLED[name])})

    assert hops(p) == set()
    assert any("&old" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "statement",
    [
        "%let cnt_&nowhere = 1;",
        "%let %upcase(x)_n = 1;",
        "%local x&nowhere;",
        "%let vars=i j; %local &vars;",
        "%let vars=i j; %global &vars;",
    ],
)
def test_a_name_that_cannot_be_the_one_read_leaves_it(tmp_path, statement):
    p = parse(tmp_path, {"j.sas": unsettled(statement)})

    assert hops(p) == {("l.src.a", "work.out.a")}


def test_a_built_name_leaves_the_name_of_a_table(tmp_path):
    code = """\
libname l 'x';
%let n=p;
%let cnt_&nowhere=1;
data &n; set l.src(keep=id); run;
"""
    p = parse(tmp_path, {"j.sas": code})

    assert hops(p) == {("l.src.id", "work.p.id")}


@pytest.mark.parametrize(
    "statement", ["%let k = old; %let &k = b;", "%local x y; %let x&nil=b;"]
)
def test_a_settled_name_is_the_one_set(tmp_path, statement):
    p = parse(tmp_path, {"j.sas": unsettled("%let nil=;" + statement)})

    column = "b" if "&k" in statement else "a"
    assert hops(p) == {(f"l.src.{column}", f"work.out.{column}")}
    assert p["gaps"] == []


def test_a_built_name_between_steps_is_the_one_set(tmp_path):
    code = """\
libname l 'x';
%macro m;
  %do k=1 %to 2;
    %if &k=1 %then %let w=base;
    %else %let w=sim;
    %let inc&w = ;
    %do j=1 %to 2;
      %let v=%scan(a-b,&j,-);
      %let inc&w = &&inc&w &v._&w;
    %end;
    proc means data=l.src noprint nway;
      class h;
      var &&inc&w;
      output out=hh&w sum(&&inc&w)=;
    run;
  %end;
%mend;
%m;
"""
    p = parse(tmp_path, {"j.sas": code})

    assert p["gaps"] == []
    assert hops(p) == {
        (f"l.src.{c}", f"work.hh{w}.{c}")
        for w in ("base", "sim")
        for c in ("h", f"a_{w}", f"b_{w}")
    }


def downstream(
    logic: str = "retain seen;",
    flags: str = "data flags; input pid flag;\ndatalines;\n1 2\n;\nrun;",
    merged: str = "flags",
    options: str = "",
    asked: str = "height",
) -> str:
    return f"""\
libname inlib 'x';
data visits;
  set inlib.visits;
run;
{flags}
data joined{options};
  merge visits {merged};
  by pid;
  {logic}
run;
data picked;
  set joined;
  where weight > 0;
run;
data report;
  set picked;
  keep pid {asked};
run;
"""


def reported(tmp_path, code: str) -> tuple[set, set]:
    p = parse(tmp_path, {"j.sas": code})
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".lower() for t in p["tables"]
    }
    of = {
        c["id"]: (tables[c["table_id"]], c["name"].lower())
        for c in p["columns"]
    }
    hops = {
        (of[h["source_column_id"]], of[h["mart_column_id"]])
        for h in p["lineage_chain"]
        if h["source_column_id"] in of
    }
    told = {of[g["column_id"]][1] for g in p["gaps"] if g["column_id"]}
    return hops, told


ASKED = {"height", "weight"}
KEPT = "data flags; set inlib.flags(keep=pid flag); run;"


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"logic": "if first.pid then do; seen = 1; end;"},
        {"flags": KEPT},
    ],
)
def test_a_column_named_only_downstream_is_carried(tmp_path, changes):
    hops, told = reported(tmp_path, downstream(**changes))

    assert (("inlib.visits", "height"), ("work.report", "height")) in hops
    assert (("inlib.visits", "weight"), ("work.picked", "weight")) in hops
    assert not [a for a, _ in hops if a[0] == "work.flags" and a[1] in ASKED]
    assert not told & ASKED


def test_two_unlisted_inputs_leave_a_gap_for_the_column(tmp_path):
    code = downstream(flags="data flags; set inlib.flags; run;")
    hops, told = reported(tmp_path, code)

    assert (("work.joined", "height"), ("work.report", "height")) in hops
    assert not [a for a, _ in hops if a == ("work.visits", "height")]
    assert "height" in told


@pytest.mark.parametrize(
    "changes",
    [
        {"logic": "retain seen; drop height;"},
        {"options": "(drop=height)"},
        {"logic": "retain seen; keep pid weight;"},
        {"logic": "retain seen; rename height=tall;"},
        {"options": "(rename=(height=tall))"},
    ],
)
def test_a_name_the_step_does_not_leave_is_not_carried(tmp_path, changes):
    hops, _ = reported(tmp_path, downstream(**changes))

    assert (("work.joined", "weight"), ("work.picked", "weight")) in hops
    assert (("work.visits", "height"), ("work.report", "height")) not in hops


@pytest.mark.parametrize(
    "changes",
    [
        {"logic": "retain seen; rename height=tall;"},
        {"options": "(rename=(height=tall))"},
    ],
)
def test_a_renamed_column_is_carried_from_its_old_name(tmp_path, changes):
    hops, told = reported(tmp_path, downstream(**changes, asked="tall"))

    assert (("inlib.visits", "height"), ("work.report", "tall")) in hops
    assert "tall" not in told


@pytest.mark.parametrize(
    "option", ["rename=(weight=wt)", "RENAME=(WEIGHT=wt)"]
)
def test_a_name_an_input_renames_away_is_not_carried(tmp_path, option):
    code = downstream(asked="weight wt").replace(
        "merge visits", f"merge visits({option})"
    )
    hops, _ = reported(tmp_path, code)

    assert (("inlib.visits", "weight"), ("work.report", "wt")) in hops
    assert (("inlib.visits", "weight"), ("work.report", "weight")) not in hops


@pytest.mark.parametrize(
    "logic",
    [
        "n + 1;",
        "n + 1; n + 2;",
        "n + 1; if a > 2 then do; n + 2; end;",
        "do i = 1 to 3; n + i; end; n + 2;",
        "do while(n < 3); n + 1; end;",
        "if a = 'then do' then b = 1; n + 1; n + 2;",
        "if a = 'x' then do i = 1 to 3; n + i; end; n + 2;",
        "retain n; if a then do i = 1 to 3; n = i; end; else n = 0;",
    ],
)
def test_sum_statements_on_one_name_leave_the_other_columns(tmp_path, logic):
    code = f"data w2; set w1; {logic} run; data z; set w2; keep p q; run;"
    hops, _ = reported(tmp_path, code)

    for name in ("p", "q"):
        assert (("work.w1", name), ("work.z", name)) in hops


def test_a_column_summed_twice_is_no_plain_copy(tmp_path):
    code = "data w2; set w1; p + 1; p + 2; run;data z; set w2; keep p q; run;"
    hops, told = reported(tmp_path, code)

    assert (("work.w1", "q"), ("work.z", "q")) in hops
    assert (("work.w1", "p"), ("work.z", "p")) not in hops
    assert "p" in told


@pytest.mark.parametrize(
    "logic",
    [
        "do i = 1 to 3; n + i; p = n; end; n + 2;",
        "do p = 1 to 3; n + p; end; n + 2;",
        "array x{2} p r; do i = 1 to 2; x{i} = i; n + i; end; n + 2;",
    ],
)
def test_a_column_a_loop_sets_is_not_carried(tmp_path, logic):
    code = f"data w2; set w1; {logic} run; data z; set w2; keep p q; run;"
    hops, _ = reported(tmp_path, code)

    assert (("work.w1", "p"), ("work.z", "p")) not in hops
