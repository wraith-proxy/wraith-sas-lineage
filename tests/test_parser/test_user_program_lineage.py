"""Column lineage of hand-written code, worked out by hand from SAS rules.

Every program is an invented bus company one. Each test names the hops SAS
makes: `target table.column <- source table.column`.
"""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main


def parse(
    tmp_path: Path,
    programs: dict[str, str],
    macros=None,
    logs=None,
    extra=(),
) -> dict:
    code = tmp_path / "code"
    code.mkdir()
    for name, text in programs.items():
        (code / name).write_text(text)
    args = [
        "--code-dir", str(code),
        "--output", str(tmp_path / "p.json"),
        "--report", str(tmp_path / "r.json"),
    ]  # fmt: skip
    args += map(str, extra)
    for name, text in (macros or {}).items():
        folder = tmp_path / "macros"
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(text)
        args += ["--macro-dir", str(folder)]
    for name, text in (logs or {}).items():
        folder = tmp_path / "logs"
        folder.mkdir(exist_ok=True)
        (folder / name).write_text(text)
        args += ["--log-dir", str(folder)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    return json.loads((tmp_path / "p.json").read_text())


def hops(p: dict, step: str | None = None, every=False) -> set:
    tables = {t["id"]: t for t in p["tables"]}
    cols = {c["id"]: c for c in p["columns"]}

    def label(i):
        c = cols[i]
        t = tables[c["table_id"]]
        return f"{t['libref']}.{t['name']}.{c['name']}".lower()

    return {
        (label(h["mart_column_id"]), label(h["source_column_id"]))
        for h in p["lineage_chain"]
        if every or h["chain_order"] == 1
    }


def flags_about(p: dict, *words: str) -> list[dict]:
    return [
        f
        for f in p["flags"]
        if all(w in (f["context"] + f["snippet"]).lower() for w in words)
    ]


TRIPS = """\
proc sql;
  create table work.trips as
  select trip_id, driver_id, route_id, delay_mins, hours
  from ods.trip;
  create table work.drivers as
  select driver_id, name, rate from ods.driver;
quit;
"""


def test_proc_sql_join_and_aggregate(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
proc sql;
  create table mart.late as
  select t.trip_id, t.delay_mins + 1 as late, r.name as route_name,
         count(*) as n
  from ods.trip t left join ods.route r on t.route_id = r.route_id
  group by t.trip_id, t.delay_mins, r.name;
quit;
"""
        },
    )
    assert hops(p) == {
        ("mart.late.trip_id", "ods.trip.trip_id"),
        ("mart.late.late", "ods.trip.delay_mins"),
        ("mart.late.route_name", "ods.route.name"),
    }
    assert all(h["statement_id"] for h in p["lineage_chain"])


def test_data_step_rename_keep_and_assignment(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
data mart.t;
  set ods.trip(rename=(delay_mins=late));
  minutes_late = late * 60;
  keep trip_id minutes_late late;
run;
"""
        },
    )
    assert hops(p) == {
        ("mart.t.trip_id", "ods.trip.trip_id"),
        ("mart.t.late", "ods.trip.delay_mins"),
        ("mart.t.minutes_late", "ods.trip.delay_mins"),
    }


def test_proc_sort_copies_the_columns_it_knows(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TRIPS + "proc sort data=work.trips out=mart.sorted; "
            "by route_id; run;\n"
        },
    )
    assert {h for h in hops(p) if h[0].startswith("mart.sorted.")} == {
        (f"mart.sorted.{c}", f"work.trips.{c}")
        for c in ("trip_id", "driver_id", "route_id", "delay_mins", "hours")
    }


def test_proc_sort_of_unknown_columns_says_so(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.trip out=mart.sorted; "
            "by route_id; run;\n"
        },
    )
    assert hops(p) == {("mart.sorted.route_id", "ods.trip.route_id")}
    (flag,) = flags_about(p, "ods.trip")
    assert flag["reason"] == "hand_written_code"


def test_proc_means_and_freq_outputs(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TRIPS
            + """\
proc means data=work.trips noprint nway;
  class route_id;
  var delay_mins;
  output out=mart.by_route sum(delay_mins)=total_late;
run;
proc freq data=work.trips noprint;
  tables driver_id / out=mart.by_driver;
run;
"""
        },
    )
    got = hops(p)
    assert ("mart.by_route.route_id", "work.trips.route_id") in got
    assert ("mart.by_route.total_late", "work.trips.delay_mins") in got
    assert not {h for h in got if h[0].startswith("mart.by_route.")} - {
        ("mart.by_route.route_id", "work.trips.route_id"),
        ("mart.by_route.total_late", "work.trips.delay_mins"),
    }
    assert ("mart.by_driver.driver_id", "work.trips.driver_id") in got
    assert not {h for h in got if h[0] == "mart.by_driver.count"}


def freq_of(tmp_path: Path, request: str) -> dict:
    return parse(
        tmp_path,
        {
            "j.sas": f"""\
proc freq data=src.trips noprint;
  tables {request} / out=mart.t;
run;
"""
        },
    )


@pytest.mark.parametrize(
    "request_", ["route*day", "route * day", "route\n  * day", "route *\nday"]
)
def test_spaces_beside_the_star_leave_one_table_request(tmp_path, request_):
    p = freq_of(tmp_path, request_)
    assert hops(p) == {
        ("mart.t.route", "src.trips.route"),
        ("mart.t.day", "src.trips.day"),
    }
    assert not flags_about(p, "several")
    made = {c["id"]: c["name"].lower() for c in p["columns"]}
    assert set(made.values()) >= {"route", "day", "count", "percent"}


@pytest.mark.parametrize(
    "request_",
    ["route*(day hour)", "route * (day hour)", "route*\n(day hour)"],
)
def test_a_grouped_request_is_several_however_it_is_spaced(tmp_path, request_):
    p = freq_of(tmp_path, request_)
    # SAS writes the last request, route*hour
    assert hops(p) == {
        (f"mart.t.{name}", f"src.trips.{read}")
        for name, reads in {
            "route": ["route"],
            "hour": ["hour"],
            "count": ["route", "hour"],
            "percent": ["route", "hour"],
        }.items()
        for read in reads
    }
    assert flags_about(p, "several table requests")


def test_merge_takes_each_column_from_the_table_that_has_it(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TRIPS
            + """\
proc sort data=work.trips; by driver_id; run;
proc sort data=work.drivers; by driver_id; run;
data mart.pay;
  merge work.trips(in=a) work.drivers(in=b);
  by driver_id;
  if a;
  pay = hours * rate;
  keep trip_id driver_id name pay;
run;
"""
        },
    )
    got = {h for h in hops(p) if h[0].startswith("mart.pay.")}
    assert got == {
        ("mart.pay.trip_id", "work.trips.trip_id"),
        ("mart.pay.driver_id", "work.trips.driver_id"),
        ("mart.pay.driver_id", "work.drivers.driver_id"),
        ("mart.pay.name", "work.drivers.name"),
        ("mart.pay.pay", "work.trips.hours"),
        ("mart.pay.pay", "work.drivers.rate"),
    }


def test_first_dot_flag_keeps_the_copies(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TRIPS
            + """\
proc sort data=work.trips; by route_id; run;
data mart.first_trip;
  set work.trips;
  by route_id;
  if first.route_id;
  keep route_id trip_id;
run;
"""
        },
    )
    got = {h for h in hops(p) if h[0].startswith("mart.first_trip.")}
    assert got == {
        ("mart.first_trip.route_id", "work.trips.route_id"),
        ("mart.first_trip.trip_id", "work.trips.trip_id"),
    }


def test_retain_that_cannot_be_translated_is_traced_and_flagged(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TRIPS
            + """\
data mart.running;
  set work.trips;
  by route_id;
  retain total 0;
  total = total + delay_mins;
  keep route_id total;
run;
"""
        },
    )
    got = {h for h in hops(p) if h[0].startswith("mart.running.")}
    assert ("mart.running.route_id", "work.trips.route_id") in got
    assert ("mart.running.total", "work.trips.delay_mins") in got
    assert flags_about(p, "mart.running") or any(
        f["reason"] == "hand_written_code" for f in p["flags"]
    )
    assert any(
        f["reason"] == "hand_written_code" and "running" in f["context"]
        for f in p["flags"]
    )


@pytest.mark.parametrize(
    "body",
    [
        "set ods.trip;\n"
        "  if fare > 0 then n + paid;\n  if late > 0 then n + owed;",
        # rows in a settled order, which one sum statement would total
        "set work.sorted;\n  by route;\n  if first.route then n = 0;\n"
        "  if fare > 0 then n + paid;\n  if late > 0 then n + owed;\n"
        "  if last.route;",
    ],
)
def test_two_sum_statements_for_one_variable_are_read(tmp_path, body):
    program = f"""proc sort data=ods.trip out=work.sorted;
  by route day;
run;
data mart.counts;
  {body}
  keep n;
run;
"""
    p = parse(tmp_path, {"j.sas": program})

    got = {
        source.split(".")[-1]
        for target, source in hops(p, every=True)
        if target == "mart.counts.n" and source.startswith("ods.trip.")
    }
    assert got >= {"fare", "late", "paid", "owed"}
    # `ods.trip` may hold an `n` of its own, which each row would read
    assert not [g for g in p["gaps"] if "could not be read" in g["context"]]


def test_a_dropped_counter_with_two_sum_statements_stops_nothing(tmp_path):
    program = """data mart.late;
  set ods.trip;
  if fare > 0 then n + 1;
  if late > 0 then n + 1;
  if n > 1 then worst = route;
  drop n;
run;
"""
    p = parse(tmp_path, {"j.sas": program})

    got = {s for t, s in hops(p) if t == "mart.late.worst"}
    assert got >= {"ods.trip.route", "ods.trip.fare", "ods.trip.late"}
    assert not [g for g in p["gaps"] if "could not be read" in g["context"]]


def test_macro_expanded_in_the_program(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
%macro by_route(lib, tbl);
proc sql;
  create table mart.late_&tbl as
  select route_id, sum(delay_mins) as total_late from &lib..&tbl
  group by route_id;
quit;
%mend;
%by_route(ods, trip);
"""
        },
    )
    assert hops(p) == {
        ("mart.late_trip.route_id", "ods.trip.route_id"),
        ("mart.late_trip.total_late", "ods.trip.delay_mins"),
    }


def test_macro_from_a_macro_dir(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "%include 'dates.sas';\n"
            "data mart.dated;\n"
            "  set ods.trip(keep=trip_id service_dt);\n"
            "  where service_dt >= &start_dt;\n"
            "run;\n"
        },
        macros={"dates.sas": "%let start_dt = '01JAN2026'd;\n"},
    )
    assert hops(p) == {
        ("mart.dated.trip_id", "ods.trip.trip_id"),
        ("mart.dated.service_dt", "ods.trip.service_dt"),
    }


def test_a_hop_has_statement_and_query_aliases(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql; create table mart.x as select a.trip_id "
            "from ods.trip a; quit;\n"
        },
    )
    (hop,) = p["lineage_chain"]
    (statement,) = [
        s for s in p["statements"] if s["id"] == hop["statement_id"]
    ]
    assert "create table mart.x" in statement["text"]
    tables = {t["id"]: t["name"] for t in p["tables"]}
    assert {tables[a["table_id"]] for a in statement["query_aliases"]} >= {
        "TRIP"
    }


def test_a_parenthesised_join_keeps_the_outer_alias(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql;\n"
            "create table MART.T as select j.x from "
            "(SRC.A as j inner join SRC.B as k on j.id = k.id)\n"
            "where j.x in (select j.x from SRC.C as j);\n"
            "quit;\n"
        },
    )
    assert hops(p) == {("mart.t.x", "src.a.x")}
    assert flags_about(p, "alias j")


def test_a_stub_traces_a_running_total_to_its_source(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.r3(keep=route_id total);\n"
            "  set ods.trip; by route_id;\n"
            "  if first.route_id then total = 0;\n"
            "  total + fare;\n"
            "  if _error_ = 0;\n"
            "  if last.route_id then output;\n"
            "run;\n"
        },
    )
    assert hops(p) == {
        ("mart.r3.route_id", "ods.trip.route_id"),
        ("mart.r3.total", "ods.trip.fare"),
        ("mart.r3.total", "ods.trip.route_id"),
    }
    # followed: only the total is in doubt, `ods.trip` may hold one already
    tables = {c["id"]: c["name"] for c in p["columns"]}
    assert {
        tables[f["ref_id"].removeprefix("column:")]
        for f in p["flags"]
        if f["ref_id"].startswith("column:")
    } == {"total"}


def test_a_stub_merge_traces_each_column_to_its_table(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.merged;\n"
            "  merge ods.trip(in=a) ods.driver(keep=driver_id name);\n"
            "  by driver_id; if a;\n"
            "  retain running 0; running = running + fare;\n"
            "run;\n"
        },
    )
    got = hops(p)
    assert ("mart.merged.fare", "ods.trip.fare") in got
    assert ("mart.merged.name", "ods.driver.name") in got
    assert ("mart.merged.driver_id", "ods.trip.driver_id") in got
    assert ("mart.merged.driver_id", "ods.driver.driver_id") in got
    assert ("mart.merged.running", "ods.trip.fare") in got
    assert not {h for h in got if h[0] == "mart.merged.name"} - {
        ("mart.merged.name", "ods.driver.name")
    }


def test_a_later_assignment_replaces_the_earlier_one(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.xy(keep=x y total);\n"
            "  set ods.trip;\n"
            "  retain total 0;\n"
            "  total = total + fare;\n"
            "  x = fare; x = route_id;\n"
            "  y = fare; y = 0;\n"
            "run;\n"
        },
    )
    got = hops(p)
    assert ("mart.xy.x", "ods.trip.route_id") in got
    assert ("mart.xy.x", "ods.trip.fare") not in got
    assert not {h for h in got if h[0] == "mart.xy.y"}


def test_a_conditional_assignment_keeps_both_sources(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.c(keep=x);\n"
            "  set ods.trip;\n"
            "  retain total 0; total = total + fare;\n"
            "  x = fare;\n"
            "  if route_id = 'R1' then x = delay_mins;\n"
            "run;\n"
        },
    )
    assert {h for h in hops(p) if h[0] == "mart.c.x"} == {
        ("mart.c.x", "ods.trip.fare"),
        ("mart.c.x", "ods.trip.delay_mins"),
        ("mart.c.x", "ods.trip.route_id"),
    }


# `(statements of the step, the tables they read)`: the words of a
# statement option name no table.
STATEMENT_OPTIONS = [
    ("set src.trips(keep=route fare) end=last_row;", {"src.trips"}),
    ("merge src.trips src.fares end=e; by route;", {"src.trips", "src.fares"}),
    ("set src.trips indsname=z;", {"src.trips"}),
    ("set src.trips point=p;", {"src.trips"}),
    ("set src.trips key=route;", {"src.trips"}),
    ("set src.trips key=route / unique;", {"src.trips"}),
    ("set src.trips open=defer;", {"src.trips"}),
    ("set src.trips curobs=c;", {"src.trips"}),
    ("set src.trips end=e nobs=n;", {"src.trips"}),
    ("set src.trips nobs=n;", {"src.trips"}),
    ("set src.trips src.fares\n  end = e;", {"src.trips", "src.fares"}),
    (
        "set src.trips(where=(fare / 2 > 1) in=a)\n"
        "  src.fares(rename=(price=fare))\n"
        "  indsname=z end=e;",
        {"src.trips", "src.fares"},
    ),
    ("set end key;", {"work.end", "work.key"}),
    ("modify mart.t src.fares end=e; by route;", {"mart.t", "src.fares"}),
    (
        "update src.trips src.fares end=e; by route;",
        {"src.trips", "src.fares"},
    ),
]


@pytest.mark.parametrize("statements,read", STATEMENT_OPTIONS)
def test_a_statement_option_is_no_input_table(tmp_path, statements, read):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.t;\n  {statements}\n  x = 1;\nrun;\n"},
    )

    tables = {f"{t['libref']}.{t['name']}".lower() for t in p["tables"]}
    assert tables == read | {"mart.t"}


@pytest.mark.parametrize("written", ["mid", "out"])
def test_a_column_a_later_step_makes_is_on_no_earlier_table(tmp_path, written):
    text = f"""\
data ods.mid;
  set ods.fare;
run;
data ods.{written};
  set ods.mid;
  total = price * qty;
run;
"""
    made = f"ods.{written}"
    found = hops(parse(tmp_path, {"j.sas": text}), every=True)
    assert ("ods.mid.total", "ods.fare.total") not in found
    assert (f"{made}.total", "ods.mid.total") not in found
    assert {
        ("ods.mid.price", "ods.fare.price"),
        ("ods.mid.qty", "ods.fare.qty"),
        (f"{made}.total", "ods.mid.price"),
        (f"{made}.total", "ods.mid.qty"),
    } <= found


@pytest.mark.parametrize(
    "statement",
    ["total = total + 1", "if price > 0 then total = price"],
)
def test_a_column_the_step_may_keep_is_on_earlier_tables(tmp_path, statement):
    text = f"""\
data ods.mid;
  set ods.fare;
run;
data ods.mid;
  set ods.mid;
  {statement};
run;
"""
    found = hops(parse(tmp_path, {"j.sas": text}), every=True)
    assert ("ods.mid.total", "ods.fare.total") in found


@pytest.mark.parametrize(
    "made",
    ["", "data lib.src; set lib.raw; keep paid billed; run;\n"],
    ids=["unlisted", "listed"],
)
def test_alias_repeating_a_star_column_does_not_replace_it(tmp_path, made):
    program = (
        made + "proc sql;\n  create table lib.out as\n"
        "  select *, billed as paid, month(paid) as paid_month\n"
        "  from lib.src;\nquit;\n"
    )
    found = hops(parse(tmp_path, {"a.sas": program}))
    assert ("lib.out.paid", "lib.src.paid") in found
    assert ("lib.out.paid", "lib.src.billed") not in found


def test_a_by_variable_of_proc_rank_is_not_a_source_of_the_rank(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc rank data=ods.trip out=mart.ranked; "
            "by route_id; var hours; ranks place; run;"
        },
    )
    found = {s for t, s in hops(p) if t == "mart.ranked.place"}
    assert found == {"ods.trip.hours"}


@pytest.mark.parametrize(
    "options",
    [
        "normal=blom",
        "fraction",
        "f",
        "percent",
        "p",
        "nplus1",
        "fn1",
        "n1",
        "savage",
        "groups=&g",
        "ties=dense groups=4",
    ],
)
def test_a_score_of_proc_rank_keeps_the_columns(tmp_path, options):
    text = (
        "data ods.trip; set ods.raw; keep hours; run;\n"
        f"proc rank data=ods.trip out=mart.ranked {options}; "
        "var hours; ranks place; run;"
    )
    p = parse(tmp_path, {"j.sas": text})
    found = hops(p)
    assert {(t, s) for t, s in found if t.startswith("mart.")} == {
        ("mart.ranked.hours", "ods.trip.hours"),
        ("mart.ranked.place", "ods.trip.hours"),
    }
    assert not p["gaps"]


def shown(p: dict, column: str) -> str:
    """The transform shown on the first hop into `column`."""
    ids = {c["id"] for c in p["columns"] if c["name"].lower() == column}
    return next(
        h["transformation_logic"]
        for h in p["lineage_chain"]
        if h["mart_column_id"] in ids and h["chain_order"] == 1
    )


@pytest.mark.parametrize(
    "step, call",
    [
        ("normal=blom; var hours;", "NORMAL_BLOM"),
        ("normal=&m; var hours;", "NORMAL"),
        ("fraction; var hours;", "FRACTION"),
        ("f; var hours;", "FRACTION"),
        ("percent; var hours;", "PERCENT"),
        ("p descending; var hours;", "PERCENT"),
        ("nplus1; var hours;", "NPLUS1"),
        ("n1; var hours;", "NPLUS1"),
        ("savage; var hours;", "SAVAGE"),
        ("groups=&g; var hours;", "GROUPS"),
        ("ties=dense groups=4; var hours;", "GROUPS"),
        ("; by route_id notsorted; var hours;", "RANK"),
        # without var a character column is left as it is
        (";", "RANK_IF_NUMERIC"),
        ("percent;", "PERCENT_IF_NUMERIC"),
    ],
)
def test_a_score_of_proc_rank_is_named_not_shown_as_a_plain_rank(
    tmp_path, step, call
):
    text = (
        "data ods.trip; set ods.raw; keep route_id hours; run;\n"
        f"proc rank data=ods.trip out=mart.ranked {step} run;"
    )
    logic = shown(parse(tmp_path, {"j.sas": text}), "hours")
    assert logic.upper() == f"{call}(SRC.HOURS)"


@pytest.mark.parametrize("options", ["groups=0", "normal=nonsense"])
def test_a_value_proc_rank_rejects_keeps_its_gap(tmp_path, options):
    text = f"proc rank data=ods.trip out=mart.ranked {options}; var a; run;"
    p = parse(tmp_path, {"j.sas": text})
    assert p["gaps"]
    assert not hops(p)


@pytest.mark.parametrize(
    "statements",
    [
        "var hours;",
        "by route_id notsorted; var hours;",
        "var hours; label hours='x'; format hours 8.1; "
        "attrib hours length=8; informat hours 8.;",
    ],
)
def test_without_ranks_the_var_of_proc_rank_is_its_own_source(
    tmp_path, statements
):
    text = (
        "data ods.trip; set ods.raw; keep route_id hours; run;\n"
        f"proc rank data=ods.trip out=mart.ranked savage; {statements} run;"
    )
    found = hops(parse(tmp_path, {"j.sas": text}))
    assert {(t, s) for t, s in found if t.startswith("mart.")} == {
        ("mart.ranked.hours", "ods.trip.hours"),
        ("mart.ranked.route_id", "ods.trip.route_id"),
    }


def test_proc_rank_of_every_numeric_variable_keeps_the_columns(tmp_path):
    text = (
        "data ods.trip; set ods.raw; keep route_id hours; run;\n"
        "proc rank data=ods.trip out=mart.ranked percent; run;"
    )
    found = hops(parse(tmp_path, {"j.sas": text}))
    assert {(t, s) for t, s in found if t.startswith("mart.")} == {
        ("mart.ranked.hours", "ods.trip.hours"),
        ("mart.ranked.route_id", "ods.trip.route_id"),
    }


@pytest.mark.parametrize(
    "step",
    [
        "proc rank data=ods.trip out=mart.ranked; ranks place; run;",
        "proc rank data=ods.trip out=mart.ranked; var a b; ranks c; run;",
        "proc rank data=ods.trip out=mart.ranked bogus; var a; run;",
    ],
)
def test_proc_rank_with_unknown_columns_keeps_its_gap(tmp_path, step):
    p = parse(tmp_path, {"j.sas": step})
    assert p["gaps"]
    assert not hops(p)


def test_the_name_column_of_a_transpose_has_no_source(tmp_path):
    program = """proc means data=lib.src noprint;
  by id group;
  var amount;
  output out=lib.means mean=avg;
run;
proc transpose data=lib.means out=lib.wide prefix=g_;
  by id;
  id group;
  var avg;
run;
data lib.out;
  set lib.wide;
run;
"""
    found = hops(parse(tmp_path, {"a.sas": program}))
    assert not [h for h in found if h[0] == "lib.wide._name_"]
