"""A step that could not be translated keeps the sources of the columns it
calculates."""

import pytest

from tests.test_parser.test_partly_read_steps import (
    columns,
    gaps,
    sources,
    table_gaps,
)
from tests.test_parser.test_user_program_lineage import parse

HEAD = "libname src '/s';\nlibname mart '/m';\n"
TRIPS = "src.trips(keep=route fare)"
COSTS = "  cost = fare * 2;\n  dearer = cost + 1;\n  keep route cost dearer;\n"
SET_OPTIONS = {
    "end=": f"  set {TRIPS} end=last_row;\n  if last_row then x = 1;\n",
    "indsname=": f"  set {TRIPS} indsname=from;\n  length w $ 41;\n"
    "  w = from;\n",
    "end= never used": f"  set {TRIPS} end=last_row;\n",
}


@pytest.mark.parametrize("name", SET_OPTIONS)
def test_a_set_option_loses_no_source(tmp_path, name):
    step = f"data mart.t;\n{SET_OPTIONS[name]}{COSTS}run;\n"
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert sources(p) == {
        "route": {"route"},
        "cost": {"fare"},
        "dearer": {"fare"},
    }
    assert gaps(p) == []


def test_the_number_of_an_option_is_no_input_column(tmp_path):
    step = (
        f"data mart.t; set {TRIPS} end=done nobs=rows indsname=from;\n"
        "  if done then last = fare;\n  share = fare / rows;\n"
        "  w = from;\n  keep share last w;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert sources(p) == {"share": {"fare"}, "last": {"fare"}}
    assert columns(p) == {"share", "last", "w"}
    assert gaps(p) == []
    names = {c["name"].lower() for c in p["columns"]}
    assert not names & {"done", "rows", "from"}


SORTED = f"proc sort data={TRIPS} out=work.s; by route; run;\n"
FIRST = "  if first.route then top = fare;\n"
TOP = {
    "translated": FIRST,
    "refused": FIRST + "  if fare > top then top = fare;\n",
}


@pytest.mark.parametrize("name", TOP)
def test_a_condition_that_chooses_a_value_is_its_source(tmp_path, name):
    step = (
        "data mart.t; set work.s; by route; retain top;\n"
        f"{TOP[name]}  if last.route then output; keep route top; run;\n"
    )
    p = parse(tmp_path, {"j.sas": HEAD + SORTED + step})

    assert sources(p)["top"] == {"fare", "route"}
    assert gaps(p) == []


ABC = "src.trips(keep=a b c fare)"
# `end=done` is used, so each step is refused and traced
REFUSED = f"data mart.t; set {ABC} end=done; if done then z = 1;\n"
CHOSEN = {
    "if": ("if b then fare = a;", "fare", {"a", "b", "fare"}),
    "if and else": ("if b then x = a; else x = c;", "x", {"a", "b", "c"}),
    "both branches set it": (
        "if b then do; fare = a; end; else do; fare = c; end;",
        "fare",
        {"a", "b", "c"},
    ),
    "else if": (
        "if a then x = 1; else if b then x = 2; else x = c;",
        "x",
        {"a", "b", "c"},
    ),
    "a constant": ("if missing(a) then x = 'R';", "x", {"a"}),
    "a block": ("if a then do; y = 1; x = b; end;", "x", {"a", "b"}),
    "a delete": ("if a then delete; x = b;", "x", {"b"}),
    "a delete with else": ("if a then delete; else x = b;", "x", {"b"}),
    "a subsetting if": ("if a; x = b;", "x", {"b"}),
    "a count under a condition": ("if a then n + 1; x = n;", "x", {"a"}),
    "a count read before it": ("x = n; n + fare;", "x", {"fare"}),
    "a total read before it": (
        "retain n 0; x = n; n = n + fare;",
        "x",
        {"fare"},
    ),
}


@pytest.mark.parametrize("name", CHOSEN)
def test_a_traced_step_has_the_sources_of_each_value(tmp_path, name):
    body, column, expected = CHOSEN[name]
    p = parse(tmp_path, {"j.sas": HEAD + f"{REFUSED}{body}\nrun;\n"})

    assert sources(p)[column] == expected
    assert [g for g in gaps(p) if g[0] == column] == []


def of_file(p: dict) -> dict[str, set[str]]:
    tables = {t["id"]: t for t in p["tables"]}
    cols = {c["id"]: c for c in p["columns"]}
    fed: dict[str, set[str]] = {}
    for hop in p["lineage_chain"]:
        target = cols[hop["mart_column_id"]]
        source = cols[hop["source_column_id"]]
        assert tables[source["table_id"]]["libref"].lower() == "file"
        fed.setdefault(target["name"].lower(), set()).add(
            source["name"].lower()
        )
    return fed


CSV = "data mart.t;\n  infile '/s/trips.csv' {options};\n{body}\nrun;\n"
TOTAL = "  input route $ fare day;\n  total = fare * 2;"
FILES = {
    "dsd": CSV.format(options="dsd", body=TOTAL),
    "lrecl=": CSV.format(options="lrecl=200", body=TOTAL),
    "firstobs=": CSV.format(options="firstobs=2", body=TOTAL),
}


@pytest.mark.parametrize("name", FILES)
def test_a_file_step_traces_its_calculated_column(tmp_path, name):
    p = parse(tmp_path, {"j.sas": HEAD + FILES[name]})

    assert of_file(p) == {
        "route": {"route"},
        "fare": {"fare"},
        "day": {"day"},
        "total": {"fare"},
    }
    assert not table_gaps(p)
    assert p["gaps"] == []


def test_a_value_made_from_a_field_of_the_file_is_traced(tmp_path):
    step = CSV.format(
        options="dsd",
        body="  input price $;\n  fare = input(price, ?? best32.);",
    )
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert of_file(p) == {"price": {"price"}, "fare": {"price"}}
    assert p["gaps"] == []


def test_a_long_chain_of_else_ifs_is_traced(tmp_path):
    chain = "".join(f"else if a = {n} then x = b; " for n in range(1500))
    body = f"if a = -1 then x = c; {chain}"
    p = parse(tmp_path, {"j.sas": HEAD + f"{REFUSED}{body}\nrun;\n"})

    assert sources(p)["x"] == {"a", "b", "c"}


LOAD = """\
data work.places;
  infile '/s/places.csv' dsd firstobs=2 truncover lrecl=2000;
  length code $ 20 kind $ 3 state $ 10 north east $ 20
    village town parish $ 60 place place_norm $ 60;
  input code kind state north east village town parish;
  /* open ones only */
  if kind in ('AAA', 'BBB');
  if lowcase(state) = 'open';
  lat = input(north, ?? best32.);
  lon = input(east, ?? best32.);
  if nmiss(lat, lon) > 0 then delete;
  if not (49.8 <= lat <= 61.0 and -8.7 <= lon <= 2.0) then delete;
  place = coalescec(strip(village), strip(town),
                    strip(parish));
  if missing(place) then delete;
  place_norm = strip(compbl(upcase(
                 prxchange('s/[^A-Za-z0-9 ]/ /', -1, place))));
  keep code lat lon place place_norm;
run;
proc freq data=work.places noprint;
  tables place_norm * place / out=work.spell(drop=percent);
run;
proc sort data=work.spell; by place_norm descending count; run;
data mart.best;
  set work.spell; by place_norm; if first.place_norm;
  keep place_norm place;
run;
"""


def fed_by_file(p: dict, table: str) -> dict[str, set[str]]:
    """Each column of `table`, with the fields of the file behind it."""
    tables = {t["id"]: t for t in p["tables"]}
    cols = {c["id"]: c for c in p["columns"]}
    fed: dict[str, set[str]] = {}
    for hop in p["lineage_chain"]:
        fed.setdefault(hop["mart_column_id"], set()).add(
            hop["source_column_id"]
        )

    def ends(i: str) -> set[str]:
        if tables[cols[i]["table_id"]]["libref"].lower() == "file":
            return {cols[i]["name"].lower()}
        return {e for s in fed.get(i, set()) for e in ends(s)}

    return {
        c["name"].lower(): ends(c["id"])
        for c in p["columns"]
        if tables[c["table_id"]]["name"].lower() == table
    }


NAMES = {"village", "town", "parish"}


def test_a_hand_written_load_with_keep_is_traced(tmp_path):
    # written to a library, as no hop into a WORK table is kept
    step = LOAD[: LOAD.index("proc freq")]
    p = parse(
        tmp_path, {"j.sas": HEAD + step.replace("work.places", "mart.t")}
    )

    assert fed_by_file(p, "t") == {
        "code": {"code"},
        "lat": {"north"},
        "lon": {"east"},
        "place": NAMES,
        "place_norm": NAMES,
    }
    assert p["gaps"] == []
    assert not table_gaps(p)


def test_a_hand_written_load_feeds_the_mart(tmp_path):
    p = parse(tmp_path, {"j.sas": HEAD + LOAD})

    assert fed_by_file(p, "best") == {"place": NAMES, "place_norm": NAMES}
    assert p["gaps"] == []
    assert not table_gaps(p)


LISTED = {
    "keep": "keep route total;",
    "drop": "drop fare day;",
}


@pytest.mark.parametrize("name", LISTED)
def test_the_lists_of_a_file_step_limit_its_table(tmp_path, name):
    step = CSV.format(options="dsd", body=f"{TOTAL}\n  {LISTED[name]}")
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert fed_by_file(p, "t") == {"route": {"route"}, "total": {"fare"}}
    assert p["gaps"] == []
    assert not table_gaps(p)


# a look-up through a format made from a table keeps a step from being
# followed statement by statement, so it is the trace that reads it
MADE = "proc format cntlin=work.f; run;\n"
LOOKED_UP = "zz_ = put(qq_, $made.); drop zz_ qq_;"


def rows_of(tmp_path, body: str, refused: bool, by: str = "") -> dict:
    """One step on a table whose columns are not known. `end=` with a
    `delete` of its own is what makes the translator refuse it."""
    set_ = (
        "set work.s end=zz; if zz then delete;" if refused else "set work.s;"
    )
    step = f"data mart.t; {set_} {by} {body} run;\n"
    if refused:
        step = f"{MADE}data mart.t; {set_} {by} {LOOKED_UP} {body} run;\n"
    tmp_path.mkdir(exist_ok=True)
    return parse(tmp_path, {"j.sas": HEAD + step})


def fed(p: dict) -> dict[str, set[str]]:
    cols = {c["id"]: c["name"].lower() for c in p["columns"]}
    got: dict[str, set[str]] = {}
    for hop in p["lineage_chain"]:
        got.setdefault(cols[hop["mart_column_id"]], set()).add(
            cols[hop["source_column_id"]]
        )
    return got


def not_translated(p: dict) -> bool:
    return any("could not be translated" in f["context"] for f in p["flags"])


BOTH_WAYS = {
    "set in one arm": (
        "if region='N' then fare=0; keep fare;",
        {"fare": {"fare", "region"}},
    ),
    "set in a block": (
        "if g then do; fare=0; end; y=fare; keep y fare;",
        {"y": {"fare", "g"}, "fare": {"fare", "g"}},
    ),
    "a new name in one arm": (
        "if a then x=b; keep x;",
        {"x": {"a", "b", "x"}},
    ),
    "both arms": (
        "if a then x=b; else x=c; keep x;",
        {"x": {"a", "b", "c"}},
    ),
    "two outputs": (
        "x=a; output; x=b; output; keep x;",
        {"x": {"a", "b"}},
    ),
    "a value set after the output": (
        "x=a; if g then output; x=b; keep x;",
        {"x": {"a"}},
    ),
    "output in a block": (
        "do; x=a; output; end; x=b; keep x;",
        {"x": {"a"}},
    ),
    "output in each arm": (
        "if g then do; x=a; output; end; else do; x=b; output; end; keep x;",
        {"x": {"a", "b", "g"}},
    ),
    "output in one arm and after": (
        "x=a; if g then output; else do; x=b; output; end; keep x;",
        {"x": {"a", "b", "g"}},
    ),
    "output in two ifs": (
        "if g then do; x=a; output; end; if h then do; x=b; output; end;"
        " keep x;",
        {"x": {"a", "b"}},
    ),
    "output of a value set under it": (
        "y=a; if g then do; y=b; output; end; keep y;",
        {"y": {"b"}},
    ),
    "a condition of the output alone": (
        "if g then y=b; if h then output; keep y;",
        {"y": {"b", "g", "y"}},
    ),
    "a by edge": ("x=first.k; keep x;", {"x": {"k"}}, "by k;"),
    "a by edge in a sum": (
        "x=first.k*a; keep x;",
        {"x": {"a", "k"}},
        "by k;",
    ),
    "a total by group": (
        "if first.k then t=0; t+fare; keep t;",
        {"t": {"fare", "k"}},
        "by k;",
    ),
    "a rows filter": ("x=a; if g then delete; keep x;", {"x": {"a"}}),
    "an ampersand as and": (
        "if a=1 & b=2 then x=c; keep x;",
        {"x": {"a", "b", "c", "x"}},
    ),
    "a percent sign as text": (
        'y=a; z=cats("5%",b); keep y z;',
        {"y": {"a"}, "z": {"b"}},
    ),
}


@pytest.mark.parametrize("name", BOTH_WAYS)
def test_a_refused_step_has_the_hops_of_the_translated_one(tmp_path, name):
    body, expected, *by = BOTH_WAYS[name]
    translated = rows_of(tmp_path / "a", body, False, *by)
    refused = rows_of(tmp_path / "b", body, True, *by)

    assert not not_translated(translated)
    assert not_translated(refused)
    assert fed(translated) == expected
    assert fed(refused) == expected


LITERALS = {
    "'01jan2020'd": set(),
    "'01jan2020:00:00'dt h '12:00't": {"h"},
    "'ff'x": set(),
}


@pytest.mark.parametrize("literals", LITERALS)
def test_a_retained_literal_names_no_column(tmp_path, literals):
    p = rows_of(tmp_path, f"retain start {literals}; y=a;", True)

    assert columns(p) == {"a", "y", "start"} | LITERALS[literals]
    assert fed(p)["y"] == {"a"}


def test_a_name_no_input_holds_has_no_source(tmp_path):
    step = (
        "data mart.t; set src.trips(keep=a) end=zz; if zz then delete;\n"
        "  y = z + 1; keep y;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert "y" not in sources(p)
    assert columns(p) == {"y"}


@pytest.mark.parametrize("explicit", ["", " output;"])
def test_a_return_ends_the_trace(tmp_path, explicit):
    body = f"x=a; if g then return; x=b;{explicit} keep x;"
    p = rows_of(tmp_path, body, True)

    assert "x" not in fed(p)
    assert p["gaps"]


def test_each_output_of_a_file_step_keeps_its_value(tmp_path):
    step = CSV.format(
        options="dsd",
        body="  input a b;\n  x = a; output;\n  x = b; output;\n  keep x;",
    )
    p = parse(tmp_path, {"j.sas": HEAD + step})

    assert fed_by_file(p, "t") == {"x": {"a", "b"}}
    assert p["gaps"] == []
