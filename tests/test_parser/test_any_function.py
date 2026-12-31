"""A column is traced through any function, whether or not SQL has one like
it. The columns each expression reads are worked out by hand from the SAS.
"""

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main as sas_dbt
from sas_lineage.parser import stub_reader
from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

COLUMNS = ("name", "code", "region", "fare", "rate", "m1", "m2", "m3")

# expression, the columns it reads
EITHER = {
    "propcase(name)": "name",
    "prxchange('s/(code), (\\w+)/$2 $1/', -1, name)": "name",
    "busco_clean(name, 'code')": "name",
    "busco_rate(fare, rate + 1, busco_rate(m1))": "fare rate m1",
    "put(region, $regf.)": "region",
    "put(fare, fare2band.)": "fare",
    "put(fare, code.)": "fare",
    "put(fare, best12. -l)": "fare",
    "put(propcase(name), $code20.)": "name",
    "input(code, ?? best12.)": "code",
    "input(put(fare, z8.), code8.2)": "fare",
    "putn(fare, region)": "fare region",
    "char(name, 1)": "name",
    "translate(name, 'a', 'b')": "name",
    "compress(name, 'code', 'kd')": "name",
    "substr(name, fare, 2)": "name fare",
    "repeat(\"code\", fare)": "fare",
    "propcase(name) || ' of ' || region": "name region",
    "std(fare, rate)": "fare rate",
    "busco_x(fare) ** (rate - 1)": "fare rate",
    "propcase(name) =: 'Mc'": "name",
    "name contains code": "name code",
    "busco_x(code in ('name' 'region'), fare in (1:5))": "code fare",
    "intnx('month', '01jan26'd, fare)": "fare",
    "busco_x('1F'x, '09:30't, .a, name)": "name",
    # a user's function may have a name that is a word of SQL
    "convert(fare, rate)": "fare rate",
    "percent(fare)": "fare",
    "rows(name, m1) || temp(code)": "name m1 code",
    "ranuni(0)": "",
    "name": "name",
}  # fmt: skip
# these become SQL, and are shown as SQL
READABLE = {"put(region, $regf.)", "put(fare, code.)"}
ONLY_SQL = {
    "propcase(r.name)": "name",
    "name =* 'code'": "name",
    "case when propcase(name) = 'Region' then fare else rate end": (
        "name fare rate"
    ),
    "median(distinct fare)": "fare",
    "case when code = 'a' then busco_x(fare) else . end": "code fare",
    "propcase(name) format=$code. label='region'": "name",
}
ONLY_DATA = {
    "busco_x(of m1-m3)": "m1 m2 m3",
    "catx('-', of name code, region)": "name code region",
    "propcase(name) in: ('A', 'B')": "name",
    "vvalue(name)": "name",
}


def sources(p: dict, column: str) -> set[str]:
    return {
        source.removeprefix("raw.r.")
        for target, source in hops(p)
        if target == column
    }


def logic(p: dict, column: str) -> set[str]:
    ids = {c["id"] for c in p["columns"] if c["name"].lower() == column}
    return {
        h["transformation_logic"]
        for h in p["lineage_chain"]
        if h["mart_column_id"] in ids
    }


def assert_traced(
    p: dict, expression: str, reads: str, written: str = "{}"
) -> None:
    """`written` is how the step's logic holds the expression."""
    assert hops(p) == {("mart.t.c", f"raw.r.{name}") for name in reads.split()}
    assert not flags_about(p, "could not be translated")
    if expression not in (*READABLE, "name"):
        shown = expression.partition(" format=")[0]
        assert logic(p, "c") == ({written.format(shown)} if reads else set())
    texts = {s["id"]: s["text"] for s in p["statements"]}
    for hop in p["lineage_chain"]:
        assert expression in texts[hop["statement_id"]]


@pytest.mark.parametrize(
    ("expression", "reads"), [*EITHER.items(), *ONLY_SQL.items()]
)
def test_proc_sql_traces_every_column_read(tmp_path, expression, reads):
    alias = "c" if "format=" not in expression else ""
    item = f"{expression} as c" if alias else "propcase(name) as c"
    if not alias:
        item += expression.removeprefix("propcase(name)")
        expression = item.removeprefix("propcase(name) as c")
        p = parse(tmp_path, {"j.sas": program(item)})
        assert sources(p, "mart.t.c") == {"name"}
        assert logic(p, "c") == {"propcase(name)"}
        return
    assert_traced(parse(tmp_path, {"j.sas": program(item)}), expression, reads)


def program(item: str) -> str:
    return (
        f"proc sql;\n  create table mart.t as select {item}\n"
        "  from raw.r as r;\nquit;\n"
    )


@pytest.mark.parametrize(
    ("expression", "reads"), [*EITHER.items(), *ONLY_DATA.items()]
)
def test_a_data_step_traces_every_column_read(tmp_path, expression, reads):
    step = (
        f"data mart.t;\n  set raw.r;\n  c = {expression};\n  keep c;\nrun;\n"
    )

    p = parse(tmp_path, {"j.sas": step})
    assert_traced(p, expression, reads, written="c = {};")


def test_joins_views_subqueries_and_unions_around_it(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
proc sql;
  create table work.names as
  select d.driver_id, propcase(d.name) as shown,
         busco_age(calculated shown, d.born) as age
  from ods.driver d;
  create table mart.j as
  select t.trip_id,
         propcase(n.shown) as driver, n.age,
         busco_band(v.total) as band,
         (select busco_top(r.miles) from ods.route r
          where r.route_id = t.route_id) as miles,
         case when soundex(n.shown) = 'K500' then t.fare else v.total end
           as paid
  from ods.trip t
  left join work.names n on n.driver_id = t.driver_id
  inner join (select trip_id, busco_sum(fare) as total from ods.sale
              group by trip_id having busco_sum(fare) > 0) v
    on v.trip_id = t.trip_id;
  create table mart.u as
  select propcase(name) as who from ods.driver
  union all
  select busco_clean(title) from ods.guest;
quit;
"""
        },
    )

    assert hops(p) == {
        ("work.names.driver_id", "ods.driver.driver_id"),
        ("mart.j.trip_id", "ods.trip.trip_id"),
        ("mart.j.driver", "work.names.shown"),
        ("mart.j.age", "work.names.age"),
        ("mart.j.band", "ods.sale.fare"),
        ("mart.j.miles", "ods.route.miles"),
        ("mart.j.paid", "work.names.shown"),
        ("mart.j.paid", "ods.trip.fare"),
        ("mart.j.paid", "ods.sale.fare"),
        ("mart.u.who", "ods.driver.name"),
        ("mart.u.who", "ods.guest.title"),
        # nothing reads it onward, and its trail ends in WORK
        ("work.names.driver_id", "ods.driver.driver_id"),
    }
    assert "propcase(n.shown)" in logic(p, "driver")
    assert "busco_age(calculated shown, d.born)" in logic(p, "age")


def test_a_column_that_two_tables_may_hold_is_flagged_not_guessed(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql; create table mart.t as "
            "select propcase(name) as c from raw.a, raw.b; quit;\n"
        },
    )

    assert not hops(p)
    assert flags_about(p, "name may come from any of raw.a, raw.b")


def test_update_and_insert_are_read_the_same_way(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
proc sql;
  create table mart.t as select name, code, fare from raw.r;
  update mart.t set name = propcase(code) where busco_ok(fare);
  insert into mart.t select busco_x(title), id, 0 from raw.g;
quit;
"""
        },
    )

    assert sources(p, "mart.t.name") == {
        "mart.t.name",
        "mart.t.code",
        "mart.t.fare",
        "raw.g.title",
    }
    # The first load is one write further back, behind the UPDATE.
    names = {c["id"]: c["name"] for c in p["columns"]}
    tables = {t["id"]: t["libref"] for t in p["tables"]}
    library = {c["id"]: tables[c["table_id"]] for c in p["columns"]}
    assert ("MART", "RAW", "name", 2) in {
        (library[target], library[source], names[source], h["chain_order"])
        for h in p["lineage_chain"]
        for target, source in [(h["mart_column_id"], h["source_column_id"])]
    }
    assert "propcase(code)" in " ".join(logic(p, "name"))


def test_macro_variables_are_never_columns(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
%let width = 3;
proc sql;
  create table mart.t as
  select busco_x(name, &width) as c, propcase(code) as d,
         busco_x('&region', "fare") as e from raw.r;
  create table mart.v as select busco_x(name, &unknown) as c from raw.r;
quit;
"""
        },
    )

    assert hops(p) == {
        ("mart.t.c", "raw.r.name"),
        ("mart.t.d", "raw.r.code"),
    }
    assert flags_about(p, "mart.v could not be translated", "unknown")


def test_a_data_step_follows_values_through_branches(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
data mart.t;
  set raw.r;
  shown = propcase(name);
  label = shown || code;
  if busco_ok(region) then paid = fare;
  else paid = busco_x(rate);
  keep shown label paid;
run;
"""
        },
    )

    assert sources(p, "mart.t.shown") == {"name"}
    assert sources(p, "mart.t.label") == {"name", "code"}
    assert sources(p, "mart.t.paid") == {"region", "fare", "rate"}
    assert logic(p, "label") == {
        "shown = propcase(name); label = shown || code;"
    }
    (paid,) = logic(p, "paid")
    assert "busco_ok(region)" in paid and "busco_x(rate)" in paid


def test_the_other_columns_of_the_step_are_copied_as_before(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
data work.a;
  set raw.r(keep=name fare rename=(fare=paid));
  who = propcase(name);
run;
proc sort data=work.a out=mart.t; by who; run;
"""
        },
    )

    assert hops(p) == {
        ("mart.t.name", "work.a.name"),
        ("mart.t.paid", "work.a.paid"),
        ("mart.t.who", "work.a.who"),
    }


ARRAYS = """\
data mart.t;
  set raw.r;
  array month{3} m1-m3;
  first = propcase(month(1));
  size = busco_x(dim(month), hbound(month));
  all = busco_x(of month{*});
  any = busco_x(month(fare));
  other = busco_x(rate);
  keep first size all any other;
run;
"""


def test_an_array_reference_is_not_a_function(tmp_path):
    p = parse(tmp_path, {"j.sas": ARRAYS})

    assert sources(p, "mart.t.first") == {"m1"}
    assert sources(p, "mart.t.size") == set()
    assert sources(p, "mart.t.all") == {"m1", "m2", "m3"}
    assert sources(p, "mart.t.other") == {"rate"}


def test_an_element_the_code_does_not_settle_is_flagged(tmp_path):
    p = parse(tmp_path, {"j.sas": ARRAYS})

    assert sources(p, "mart.t.any") == {"m1", "m2", "m3", "fare"}
    (flag,) = flags_about(p, "array month", "does not settle")
    (column,) = [c for c in p["columns"] if c["name"].lower() == "any"]
    assert flag["ref_id"] == f"column:{column['id']}"


def test_the_text_of_such_an_element_is_the_sas(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t; set raw.r; array month{3} m1-m3;\n"
            "  picked = month{fare}; keep picked;\nrun;\n"
        },
    )

    assert sources(p, "mart.t.picked") == {"m1", "m2", "m3", "fare"}
    assert logic(p, "picked") == {"picked = month{fare};"}


def test_a_function_that_names_its_variable_in_a_text_is_flagged(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t; set raw.r; keep c d;\n"
            "  c = vvaluex(name); d = propcase(name);\nrun;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.c", "raw.r.name"),
        ("mart.t.d", "raw.r.name"),
    }
    (flag,) = flags_about(p, "vvaluex")
    assert flag["ref_id"].startswith("column:")


def test_two_tables_that_share_a_name_are_told_apart(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql; create table mart.t as select propcase(\n"
            "  a.name) as c, busco_x(b.name, a.fare) as d\n"
            "  from raw.a a, raw.b as b where a.id = b.id; quit;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.c", "raw.a.name"),
        ("mart.t.d", "raw.b.name"),
        ("mart.t.d", "raw.a.fare"),
    }
    (statement,) = p["statements"]
    assert {a["alias"] for a in statement["query_aliases"]} == {"a", "b"}


@pytest.mark.parametrize(
    "variables", ["_numeric_", "m:", "m1--rate", "_character_"]
)
def test_a_variable_list_that_names_nothing_is_flagged(tmp_path, variables):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t; set raw.r; keep c d;\n"
            f"  c = busco_x(of {variables}); d = propcase(name);\nrun;\n"
        },
    )

    assert hops(p) == {("mart.t.d", "raw.r.name")}
    assert flags_about(p, f"variable list {variables}")


@pytest.mark.parametrize(
    "statement",
    [
        "c = propcase(name; ",
        "c = lookup.check(key: name);",
        "c = busco_x(_infile_);",
        "c = busco_x(name) + ;",
    ],
)
def test_what_cannot_be_read_is_still_flagged(tmp_path, statement):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.t; set raw.r; {statement} keep c; run;\n"},
    )

    assert not hops(p)
    assert flags_about(p, "mart.t could not be translated")


def test_a_step_given_up_for_its_row_order_takes_no_format_for_a_column(
    tmp_path,
):
    p = parse(
        tmp_path,
        {
            "j.sas": """\
data mart.t;
  set raw.r;
  retain total 0;
  total = total + fare;
  band = put(m1, code.) || put(region, $rate.);
  who = propcase('name');
  keep total band who;
run;
"""
        },
    )

    assert hops(p) == {
        ("mart.t.total", "raw.r.fare"),
        ("mart.t.band", "raw.r.m1"),
        ("mart.t.band", "raw.r.region"),
    }


# words of SQL that are plain variable names in SAS
WORDS = (
    "all", "distinct", "unique", "case", "end", "from", "order", "group",
    "when", "then", "else", "table", "union", "where", "having", "user",
    "current_date", "interval", "true", "values", "limit", "desc", "left",
)  # fmt: skip


@pytest.mark.parametrize("word", WORDS)
def test_a_variable_named_like_a_word_of_sql_is_a_column(tmp_path, word):
    step = (
        "data mart.{0}; set raw.r; keep c d e f;\n"
        f"  c = {word}; d = busco_x({word}, name); e = {word} - 1;\n"
        f"  f = name || {word};{{1}}\nrun;\n"
    )
    p = parse(
        tmp_path,
        {"j.sas": step.format("t", "") + step.format("u", " n = _error_;")},
    )

    assert hops(p) == {
        (f"mart.{table}.{target}", f"raw.r.{source}")
        for table in "tu"
        for target, source in [
            ("c", word), ("d", word), ("d", "name"),
            ("e", word), ("f", "name"), ("f", word),
        ]
    }  # fmt: skip
    assert not flags_about(p, "mart.t")


@pytest.mark.parametrize(
    "word", ["all", "distinct", "unique", "case", "end", "order", "group"]
)
def test_a_select_item_named_like_a_word_of_sql_is_a_column(tmp_path, word):
    p = parse(
        tmp_path,
        {
            "j.sas": f"proc sql; create table mart.t as select {word} as c,\n"
            f"  busco_x({word}, r.{word}) as d, propcase(name) as e,\n"
            f"  {word} from raw.r as r; quit;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.c", f"raw.r.{word}"),
        ("mart.t.d", f"raw.r.{word}"),
        ("mart.t.e", "raw.r.name"),
        (f"mart.t.{word}", f"raw.r.{word}"),
    }
    assert logic(p, "d") == {f"busco_x({word}, r.{word})"}


@pytest.mark.parametrize("word", ["all", "distinct", "unique"])
def test_a_word_before_the_select_list_is_not_part_of_an_item(tmp_path, word):
    p = parse(
        tmp_path,
        {
            "j.sas": f"proc sql; create table mart.t as select {word}\n"
            "  propcase(name) as c, busco_n(distinct fare) as d\n"
            "  from raw.r; quit;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.c", "raw.r.name"),
        ("mart.t.d", "raw.r.fare"),
    }
    assert logic(p, "c") == {"propcase(name)"}


@pytest.mark.parametrize(
    ("doubtful", "reads"),
    [
        ("sum(of q:)", ""),
        ("sum(of _numeric_)", ""),
        ("sum(of m1--m3)", ""),
        ("vvaluex(name)", "name"),
        ("lookup.check()", ""),
        ("busco_x(_infile_)", ""),
        ("busco_x(name) + ", ""),
    ],
)
def test_one_unclear_expression_leaves_the_other_columns_traced(
    tmp_path, doubtful, reads
):
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.t; set raw.r; a = fare; c = {doubtful};\n"
            "  later = c; n = _error_; b = code; keep a b c later; run;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.a", "raw.r.fare"),
        ("mart.t.b", "raw.r.code"),
        *(
            (f"mart.t.{target}", f"raw.r.{name}")
            for target in ("c", "later")
            for name in reads.split()
        ),
    }
    ids = {c["id"]: c["name"].lower() for c in p["columns"]}
    unclear = flags_about(p, "is not certain what it reads")
    assert {ids[f["ref_id"].removeprefix("column:")] for f in unclear} == {
        "c",
        "later",
    }


def test_a_word_of_sql_is_a_column_in_a_step_that_can_be_translated(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.t; set raw.r; c = current_date; d = true;\n"
            "  keep c d; run;\n"
        },
    )

    assert hops(p) == {
        ("mart.t.c", "raw.r.current_date"),
        ("mart.t.d", "raw.r.true"),
    }


def test_what_the_step_names_is_traced_beside_columns_it_does_not(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.a(drop=fare rename=(code=kind)); set raw.r;\n"
            "  c = busco_x(fare); run;\n"
            "data mart.b; merge raw.r raw.s; by id; run;\n"
        },
    )

    assert hops(p) == {
        ("mart.a.c", "raw.r.fare"),
        ("mart.a.kind", "raw.r.code"),
        # the BY of the merge shows RAW.R has `id`, so its copy has it too
        ("mart.a.id", "raw.r.id"),
        ("mart.b.id", "raw.r.id"),
        ("mart.b.id", "raw.s.id"),
        # the merge holds every input's variables (#451)
        ("mart.b.fare", "raw.r.fare"),
        ("mart.b.code", "raw.r.code"),
    }
    assert flags_about(p, "may also come from raw.s")


def test_an_expression_too_deep_to_follow_does_not_end_the_run(tmp_path):
    deep = " = ".join(["fare"] * 300)
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.bad; set raw.r; c = {deep}; keep c; run;\n"
            "data mart.good; set raw.r; c = propcase(name); keep c; run;\n"
        },
    )

    assert hops(p) == {("mart.good.c", "raw.r.name")}
    assert flags_about(p, "mart.bad", "reader failed: recursionerror")


def test_a_step_that_trips_the_reader_does_not_end_the_run(
    tmp_path, monkeypatch
):
    """No SAS is known to trip it, so the fault is put in by hand."""
    trace = stub_reader.trace_data_step

    def trips(text, output, known):
        if output[1] == "bad":
            raise ValueError("raw.r")
        return trace(text, output, known)

    monkeypatch.setattr(stub_reader, "trace_data_step", trips)
    p = parse(
        tmp_path,
        {
            # `link` keeps the step from being followed statement by
            # statement, so the reader that trips is the one that reads it
            "j.sas": "data mart.bad; set raw.r; a = fare; n = _error_;\n"
            "  link far; return; far: return; run;\n"
            "data mart.good; set raw.r; a = fare; n = _error_; keep a; run;\n"
        },
    )

    assert hops(p) == {("mart.good.a", "raw.r.fare")}
    assert flags_about(p, "mart.bad", "reader failed: valueerror")


def test_a_test_that_is_always_true_still_reads_its_column(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.d; set raw.r; c = (fare >= .);\n"
            "  if rate < . then e = name; else e = code; keep c e;\nrun;\n"
            "proc sql; create table mart.s as select a.fare + b.rate >= .\n"
            "  as c from raw.a as a, raw.b as b where a.id = b.id; quit;\n"
        },
    )

    assert hops(p) == {
        ("mart.d.c", "raw.r.fare"),
        ("mart.d.e", "raw.r.rate"),
        ("mart.d.e", "raw.r.name"),
        ("mart.d.e", "raw.r.code"),
        ("mart.s.c", "raw.a.fare"),
        ("mart.s.c", "raw.b.rate"),
    }


@pytest.mark.parametrize("compared", [">=", "<"])
def test_such_a_test_reads_its_column_where_the_step_keeps_all(
    tmp_path, compared
):
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.a; set raw.r; c = fare {compared} .; run;\n"
            f"data mart.b; set raw.r; if fare {compared} . then c = name;\n"
            "run;\n"
        },
    )

    assert {
        ("mart.a.c", "raw.r.fare"),
        ("mart.b.c", "raw.r.fare"),
        ("mart.b.c", "raw.r.name"),
    } <= hops(p)
    assert not flags_about(p, "names no source")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (
            "proc sql; create table mart.t as select propcase(name) as c "
            "from raw.r; quit;",
            "propcase has no SQL function",
        ),
        (
            "proc sql; create table mart.t as select name from raw.r "
            "(obs=10); quit;",
            "the function r has no certain SQL form yet",
        ),
    ],
)
def test_sas_dbt_still_makes_a_stub(tmp_path, text, reason):
    code = tmp_path / "code"
    code.mkdir()
    (code / "j.sas").write_text(text)
    out = tmp_path / "dbt"

    done = CliRunner().invoke(
        sas_dbt, ["--code-dir", str(code), "--output", str(out)]
    )

    assert done.exit_code == 0, done.output
    (stub,) = (out / "models" / "stubs").glob("*.sql")
    assert reason in stub.read_text()
