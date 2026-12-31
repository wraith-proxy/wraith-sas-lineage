"""What a table is, on its contract (#224)."""

import json
import sqlite3

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map


def _run(out, jobs: dict[str, str], logs: dict[str, str] | None = None):
    (out / "code").mkdir()
    (out / "logs").mkdir()
    for name, sas in jobs.items():
        (out / "code" / f"{name}.sas").write_text(sas)
    for name, log in (logs or {}).items():
        (out / "logs" / f"{name}.log").write_text(log)
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "code", "--output", out / "p.json"]
            + ["--log-dir", out / "logs", "--report", out / "r.json"],
        ),
        (
            sas_map,
            ["--provenance", out / "p.json", "--db", out / "l.db"]
            + ["--contracts-dir", out / "contracts"]
            + ["--gaps", out / "g.json"],
        ),
    ):
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    return out


def _object(out, table: str) -> dict:
    path = out / "contracts" / f"{table}.yml"
    return yaml.safe_load(path.read_text())["schema"][0]


def _custom(node: dict) -> dict:
    return {p["property"]: p["value"] for p in node["customProperties"]}


def _described(out, table: str) -> tuple:
    node = _object(out, table)
    return node.get("description"), _custom(node).get("descriptionEvidence")


_LISTING = """\
Data Set Name        MART.LISTED                  Observations          1
Member Type          DATA                         Variables             1
Label                Fares as SAS lists them
Data Representation  SOLARIS

 #    Variable    Type    Len
 1    fare        Num       8
"""

_LABELS = {
    "data_label": "data mart.stepped (label='One fare a zone');\n"
    "  set stg.fare;\nrun;\n",
    "sql_label": "proc sql;\n  create table mart.queried"
    ' (label="Asked for") as\n'
    "  select fare from stg.fare;\nquit;\n",
    "datasets_label": "data mart.relabelled (label='first');\n"
    "  set stg.fare;\nrun;\n"
    "proc datasets lib=mart nolist;\n"
    "  modify relabelled (label='Fares of today {{ x }}');\nquit;\n",
    "macro_label": 'data mart.unworked (label="Fares of &region");\n'
    "  set stg.fare;\nrun;\n",
    "secret_label": "libname db oracle user=u password=hunter22;\n"
    "data mart.secret (label='log in with password=hunter22');\n"
    "  set stg.fare;\nrun;\n",
    "listed_job": "data mart.listed (label='as the code says');\n"
    "  set stg.fare;\nrun;\n",
    "headed": "/* Fares by zone,\n * one file a day. */\n\n"
    "data mart.headed;\n  set stg.fare;\nrun;\n",
    "di_headed": "/*****\n * Job:          DI_HEADED      A1.B2 *\n"
    " * Description:  Fares loaded from the   *\n"
    " *               ticket machines         *\n"
    " *                                       *\n"
    " * Server:       SASApp                  *\n *****/\n"
    "data mart.boxed;\n  set stg.fare;\nrun;\n",
    "one": "data mart.argued (label='Fares');\n  set stg.fare;\nrun;\n",
    "two": "data mart.argued (label='Refunds');\n  set stg.fare;\nrun;\n",
    "writer": "data mart.owned (label='What it is');\n  set stg.fare;\nrun;\n",
    "reader": "proc datasets lib=mart;\n"
    "  modify owned (label='What a reader calls it');\nquit;\n"
    "data work.x;\n  set mart.owned;\nrun;\n",
}


@pytest.fixture(scope="module")
def labelled(tmp_path_factory):
    out = tmp_path_factory.mktemp("meaning")
    return _run(out, _LABELS, {"listed_job": _LISTING})


@pytest.mark.parametrize(
    "table, description, evidence",
    [
        ("MART.STEPPED", "One fare a zone", "code_statement"),
        ("MART.QUERIED", "Asked for", "code_statement"),
        ("MART.RELABELLED", "Fares of today { { x }}", "code_statement"),
        ("MART.UNWORKED", "Fares of &region", "code_statement"),
        ("MART.LISTED", "Fares as SAS lists them", "proc_contents"),
        ("MART.HEADED", "Fares by zone, one file a day.", "job_header"),
        ("MART.BOXED", "Fares loaded from the ticket machines", "job_header"),
        ("MART.ARGUED", None, None),
        ("MART.OWNED", "What it is", "code_statement"),
    ],
)
def test_a_table_is_described_by_the_surest_source(
    labelled, table, description, evidence
):
    assert _described(labelled, table) == (description, evidence)


def test_no_password_reaches_a_description(labelled):
    assert "hunter22" not in json.dumps(_object(labelled, "MART.SECRET"))


def test_the_database_holds_the_description(labelled):
    with sqlite3.connect(labelled / "l.db") as db:
        rows = db.execute(
            "SELECT description, description_evidence FROM tables "
            "WHERE name = 'STEPPED'"
        ).fetchall()
    assert rows == [("One fare a zone", "code_statement")]


def _grain(out, table: str) -> tuple | None:
    node = _object(out, table)
    custom = _custom(node)
    if "grainColumns" not in custom:
        assert "dataGranularityDescription" not in node
        return None
    return (
        ", ".join(custom["grainColumns"]).lower(),
        custom["grainEvidence"],
    )


def _sql(table: str, query: str) -> str:
    return f"proc sql;\n  create table {table} as {query};\nquit;\n"


_TOTALS = "select zone, band, sum(amount) as total from stg.fare"
_GROUPED = _sql("work.agg", f"{_TOTALS} group by zone, band")


def _copied(table: str, body: str = "") -> str:
    return f"{_GROUPED}data {table};\n  set work.agg;\n{body}run;\n"


_LOADER = "/* Transform:  Table Loader  * */\n"
_UPSERT = (
    "proc sql;\n"
    "  update mart.upserted as t set amount = (select s.amount from stg.fare"
    " as s\n    where s.zone = t.zone)\n"
    "    where exists (select 1 from stg.fare as s where s.zone = t.zone);\n"
    "  insert into mart.upserted (zone, amount)\n"
    "    select s.zone, s.amount from stg.fare as s\n"
    "    where not exists (select 1 from mart.upserted as t"
    " where s.zone = t.zone);\nquit;\n"
)


def _first_load(table: str, columns: str) -> str:
    """Rows of an unknown grain, so the contract knows the columns."""
    return _sql(table, f"select {columns} from stg.fare")


_REPLACE = (
    "proc sql;\n  delete from mart.replaced;\nquit;\n"
    "proc append base=mart.replaced data=work.agg force;\nrun;\n"
)
_GRAINS = {
    "grouped": _sql("mart.grouped", f"{_TOTALS} group by zone, band"),
    "copied": _copied("mart.copied", "  where total > 0;\n"),
    "renamed": _copied("mart.renamed", "  rename zone=area;\n"),
    "replaced": _GROUPED
    + _first_load("mart.replaced", "zone, band, amount as total")
    + _REPLACE,
    "sorted": "proc sort data=stg.fare(keep=zone band amount)\n"
    "  out=mart.sorted nodupkey;\n  by zone descending band;\nrun;\n",
    "distinct": _sql(
        "mart.distinct_pairs", "select distinct zone, band from stg.fare"
    ),
    "upserted": _first_load("mart.upserted", "zone, amount")
    + _LOADER
    + _UPSERT,
    "keyed": "proc sql;\n  create table mart.keyed (zone char(4),\n"
    "    amount num, primary key (zone));\n"
    "  insert into mart.keyed select zone, amount from stg.fare;\nquit;\n",
    "onward": "data mart.onward;\n  set mart.grouped;\nrun;\n",
    "appended": _copied("mart.appended")
    + "proc append base=mart.appended data=stg.fare;\nrun;\n",
    "stacked": _GROUPED + "data mart.stacked;\n  set work.agg stg.fare;\n"
    "run;\n",
    "joined": _GROUPED
    + _sql(
        "mart.joined",
        "select a.zone, a.band, b.amount from work.agg as a, stg.fare as b",
    ),
    "looped": _copied(
        "mart.looped", "  do i = 1 to 2;\n    output;\n  end;\n"
    ),
    "twice": _copied("mart.twice", "  output;\n  output;\n"),
    "overwritten": _copied("mart.overwritten", "  zone = 'all';\n"),
    "dropped": _copied("mart.dropped", "  drop band;\n"),
    "remerged": _sql(
        "mart.remerged",
        "select zone, amount, sum(amount) as total from stg.fare "
        "group by zone",
    ),
    "ordered": _sql(
        "mart.ordered", "select zone, amount from stg.fare group by zone"
    ),
    "by_year": _sql(
        "mart.by_year",
        "select zone, sum(amount) as total from stg.fare "
        "group by zone, year(day)",
    ),
    "alias_of_itself": _sql(
        "mart.alias_of_itself",
        "select upcase(zone) as zone, sum(amount) as total from stg.fare "
        "group by zone",
    ),
    "other_side": _sql(
        "mart.other_side",
        "select a.zone, b.zone as far_zone, sum(a.amount) as total "
        "from stg.fare as a, stg.fare as b group by a.zone",
    ),
    "aliased": _sql(
        "mart.aliased",
        "select year(day) as yr, sum(amount) as total from stg.fare "
        "group by yr",
    ),
    "called": _copied("mart.called") + "%add_rows(mart.called)\n",
    "maybe": "%macro load;\n" + _copied("mart.maybe") + "%mend;\n%load\n",
    "disputed": "proc sql;\n  create table mart.disputed (zone char(4),\n"
    "    band char(2), primary key (zone));\nquit;\n"
    + _GROUPED
    + "proc append base=mart.disputed data=work.agg;\nrun;\n",
    "first_writer": _sql("mart.two_ways", f"{_TOTALS} group by zone, band"),
    "second_writer": _sql(
        "mart.two_ways",
        "select zone, sum(amount) as total from stg.fare group by zone",
    ),
}


@pytest.fixture(scope="module")
def grained(tmp_path_factory):
    return _run(tmp_path_factory.mktemp("grain"), _GRAINS)


@pytest.mark.parametrize(
    "table, grain",
    [
        ("GROUPED", ("zone, band", "group_by")),
        ("COPIED", ("zone, band", "group_by")),
        ("RENAMED", ("area, band", "group_by")),
        ("REPLACED", ("zone, band", "group_by")),
        ("SORTED", ("zone, band", "nodupkey")),
        ("DISTINCT_PAIRS", ("zone, band", "select_distinct")),
        ("UPSERTED", ("zone", "business_key")),
        ("KEYED", ("zone", "primary_key")),
        ("ONWARD", ("zone, band", "group_by")),
        ("APPENDED", None),
        ("STACKED", None),
        ("JOINED", None),
        ("LOOPED", None),
        ("TWICE", None),
        ("OVERWRITTEN", None),
        ("DROPPED", None),
        ("REMERGED", None),
        ("ORDERED", None),
        ("BY_YEAR", None),
        ("ALIAS_OF_ITSELF", None),
        ("OTHER_SIDE", None),
        ("ALIASED", ("yr", "group_by")),
        ("CALLED", None),
        ("MAYBE", None),
        ("DISPUTED", None),
        ("TWO_WAYS", None),
    ],
)
def test_the_grain_is_what_the_code_shows(grained, table, grain):
    assert _grain(grained, f"MART.{table}") == grain


def test_the_granularity_is_said_in_words(grained):
    node = _object(grained, "MART.GROUPED")

    assert node["dataGranularityDescription"] == "One row per zone, band."


def test_a_table_with_no_grain_is_in_the_gaps_report(grained):
    gaps = json.loads((grained / "g.json").read_text())
    reasons = {g["table"]: g["reason"] for g in gaps["tables_without_grain"]}

    assert "MART.GROUPED" not in reasons
    assert "PROC APPEND" in reasons["MART.APPENDED"]
    assert "disagree" in reasons["MART.DISPUTED"]
    assert "disagree" in reasons["MART.TWO_WAYS"]


def test_the_database_holds_the_grain(grained):
    with sqlite3.connect(grained / "l.db") as db:
        rows = db.execute(
            "SELECT grain, grain_evidence, grain_doubt FROM tables "
            "WHERE name = 'GROUPED'"
        ).fetchall()

    assert [(json.loads(g.lower()), e, d) for g, e, d in rows] == [
        (["zone", "band"], "group_by", None)
    ]


def test_openlineage_says_the_grain_and_the_schema_takes_it(grained):
    out = grained / "events.json"
    result = CliRunner().invoke(
        sas_openlineage,
        ["--input", str(grained / "p.json"), "--output", str(out)],
    )
    assert result.exit_code == 0, result.output
    assert '"grain_evidence"' in out.read_text()


_ONCE = (
    "proc sort data=stg.fare(keep=k g v d) out=work.a nodupkey;\n"
    "  by k;\nrun;\n"
)


def _from_a(body: str, head: str = "mart.x") -> str:
    return f"data {head};\n  set work.a;\n{body}run;\n"


_PLAIN = _from_a("")
_REFUSED = {
    "macro_in_step": "%macro m; z=1; %mend;\n" + _from_a("  %m run;\n"),
    "unknown_macro_in_step": "data mart.x;\n  set mart.src;\n  %recode;\n"
    "run;\n",
    "include_in_step": "data mart.x;\n  set mart.src;\n"
    "  %include 'x.sas';\nrun;\n",
    "sort_under_open_if": _PLAIN.replace("work.a", "stg.fare(keep=k v)")
    + "%if &f=1 %then %do;\nproc sort data=mart.x nodupkey; by k; run;\n"
    "%end;\n",
    "insert_from_two_queries": _sql("mart.x", "select k, v from stg.fare")
    + "/* Transform:  Table Loader * */\n"
    "proc sql;\n  update mart.x as t set v = (select s.v from work.a as s"
    " where s.k = t.k)\n    where exists (select 1 from work.a as s"
    " where s.k = t.k);\n  insert into mart.x (k, v)\n"
    "    select k, v from stg.fare union all\n"
    "    select s.k, s.v from work.a as s\n"
    "    where not exists (select 1 from mart.x as t where s.k = t.k);\n"
    "quit;\n",
    "sort_under_if": _PLAIN.replace("set work.a", "set stg.fare(keep=k v)")
    + "%macro m;\n%if &f=1 %then %do;\nproc sort data=mart.x nodupkey; by k;"
    " run;\n%end;\n%mend;\n%m;\n",
    "remerged_having": _sql(
        "mart.x",
        "select k, max(v) as m from stg.fare group by k having d=max(d)",
    ),
    "having_alone": _sql(
        "mart.x",
        "select g, count(*) as n from stg.fare group by g having v>mean(v)",
    ),
    "drop_prefix": _from_a("  drop k:;\n"),
    "drop_prefix_option": _from_a("", "mart.x(drop=k:)"),
    "drop_range": _from_a("  drop k--g;\n"),
    "sql_drop_option": _sql(
        "mart.x(drop=v)", "select distinct k, v from stg.fare"
    ),
    "update_subquery": _sql("mart.x", "select * from work.a")
    + "proc sql;\n  update mart.x set v=(select max(v) from stg.t where 1),"
    " k=1;\nquit;\n",
    "output_list": "data mart.x mart.other;\n  set work.a;\n"
    "  output mart.x mart.other;\n  output mart.x;\nrun;\n",
    "ods_output": _PLAIN
    + "ods output summary=mart.x;\nproc means data=stg.fare;\n  var v;\n"
    "run;\n",
    "sql_length": _sql("mart.x", "select k length=1 from work.a"),
    "key_in_uncalled_macro": _sql("mart.x", "select k, v from stg.fare")
    + "%macro m;\nproc datasets lib=mart;\n  modify x;\n"
    "  ic create primary key (k);\nquit;\n%mend;\n",
    "key_under_if": _sql("mart.x", "select k, v from stg.fare")
    + "%macro m;\n%if &f=1 %then %do;\nproc datasets lib=mart;\n"
    "  modify x;\n  ic create primary key (k);\nquit;\n%end;\n%mend;\n"
    "%m;\n",
    "insert_after_run": _sql("mart.x", "select * from work.a").replace(
        "quit;", "run;\ninsert into mart.x select * from stg.fare;\nquit;"
    ),
    "new_name_for_another_column": _sql(
        "mart.x", "select v as k, count(*) as n from stg.fare group by k"
    ),
    "cancelled": _PLAIN.replace("run;", "run cancel;"),
    "unknown_statement": _PLAIN + "systask command 'load';\n",
    "unknown_sort_option": _sql("mart.x", "select k, v from stg.fare")
    + "proc sort data=mart.x nodupkey nouniquekey;\n  by k;\nrun;\n",
}


@pytest.mark.parametrize("case", _REFUSED)
def test_no_grain_from_code_that_is_not_all_read(tmp_path, case):
    source = (
        "proc sort data=stg.fare(keep=k v) out=mart.src nodupkey;\n"
        "  by k;\nrun;\n"
    )
    out = _run(tmp_path, {"job": _ONCE + _REFUSED[case], "source": source})

    assert _grain(out, "MART.X") is None


def test_a_rename_on_a_created_table_renames_its_grain(tmp_path):
    job = _ONCE + _sql("mart.x(rename=(k=z))", "select * from work.a")

    assert _grain(_run(tmp_path, {"job": job}), "MART.X") == ("z", "nodupkey")


def test_a_statement_that_is_filled_in_with_nothing_is_passed_over(tmp_path):
    job = f"%let none=;\n{_ONCE}&none;\n" + _from_a("  &none;\n")

    assert _grain(_run(tmp_path, {"job": job}), "MART.X") == ("k", "nodupkey")


@pytest.mark.parametrize(
    "half", ["%if &f=1 %then;", "%else;", "%else", "proc;", "proc &none;"]
)
def test_half_a_statement_does_not_stop_the_run(tmp_path, half):
    _run(tmp_path, {"job": f"%let none=;\n{_ONCE}{_PLAIN}{half}"})


@pytest.mark.parametrize(
    "code, kind",
    [
        (_from_a("  z = &m;\n"), "DATA step with a macro call"),
        (_from_a("  &v z;\n"), "DATA step with a statement"),
        (_from_a("  drop &v:;\n"), "DATA step with a `drop`"),
        (_from_a("", "mart.x(drop=&v:)"), "data set options"),
        (_PLAIN + "proc sort data=mart.x &v; by k; run;\n", "PROC SORT"),
        (_sql("mart.x", "select %lowcase(&v) as z from work.a"), "PROC SQL"),
        (
            _PLAIN + "proc sql; delete from mart.x t u where &v=1; quit;\n",
            "`delete from`",
        ),
    ],
)
def test_the_reason_for_no_grain_never_quotes_a_value(tmp_path, code, kind):
    job = f"%let v=Wombat7;\n%let m=%upcase(Wombat7);\n{_ONCE}{code}"
    out = _run(tmp_path, {"job": job})
    gaps = json.loads((out / "g.json").read_text())
    reasons = {
        g["table"].upper(): g["reason"] for g in gaps["tables_without_grain"]
    }

    assert kind in reasons["MART.X"]
    assert "wombat7" not in reasons["MART.X"].lower()


def test_a_length_that_cannot_cut_the_grain_is_read(tmp_path):
    job = (
        "data work.b;\n  attrib k length=$4;\n  set stg.fare;\nrun;\n"
        "proc sort data=work.b out=work.c nodupkey;\n  by k;\nrun;\n"
    ) + _sql("mart.x", "select k length=8 from work.c")

    assert _grain(_run(tmp_path, {"job": job}), "MART.X") == ("k", "nodupkey")


def test_a_key_in_a_called_macro_or_under_if_is_on_the_contract_or_not(
    tmp_path,
):
    made = (
        "proc sql;\n  create table mart.{0} as select k from stg.fare;\n"
        "quit;\n%macro m_{0};\n{1}proc datasets lib=mart;\n  modify {0};\n"
        "  ic create primary key (k);\nquit;\n{2}%mend;\n{3}"
    )
    jobs = {
        "called": made.format("called", "", "", "%m_called;\n"),
        "uncalled": made.format("uncalled", "", "", ""),
        "perhaps": made.format(
            "perhaps", "%if &f=1 %then %do;\n", "%end;\n", "%m_perhaps;\n"
        ),
    }
    out = _run(tmp_path, jobs)

    keys = {
        name: _object(out, f"MART.{name.upper()}")["properties"][0].get(
            "primaryKey"
        )
        for name in jobs
    }

    assert keys == {"called": True, "uncalled": None, "perhaps": None}


@pytest.mark.parametrize(
    "top, description",
    [
        ("/* Copyright (c) 2020 Acme. All rights reserved. */\n\n", None),
        ("/* ==== Program: other.sas  Author: bob ==== */\n\n", None),
        ("/* ********** */\n\n", None),
        ("/* Delete temp files */\nproc print data=stg.fare;\nrun;\n", None),
        ("/* Copy the fares */\n", None),
        ("/* Fares. */\nlibname mart 'x';\n", "Fares."),
        (
            "/* Program: a.sas\n * Purpose: Fares of a day\n"
            " * Author: bob */\n",
            "Fares of a day",
        ),
    ],
)
def test_only_a_comment_that_is_surely_of_the_job_describes(
    tmp_path, top, description
):
    job = f"{top}data mart.x;\n  set stg.fare;\nrun;\n"
    out = _run(tmp_path, {"job": job})

    assert _object(out, "MART.X").get("description") == description
