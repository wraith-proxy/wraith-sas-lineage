"""Temporary libraries and the USER library (#288)."""

import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as openlineage
from sas_lineage.parser.cli import main as parse_cli
from sas_lineage.temporary import TEMPORARY_LIBRARIES
from sas_lineage.viewer.cli import main as viewer


@pytest.fixture
def parse(tmp_path):
    def run(jobs):
        code = tmp_path / "code"
        code.mkdir(exist_ok=True)
        for name, text in jobs.items():
            (code / f"{name}.sas").write_text(text)
        out = tmp_path / "p.json"
        args = ["--code-dir", str(code), "--estate", "test"]
        args += ["--output", str(out), "--report", str(tmp_path / "r.json")]
        done = CliRunner().invoke(parse_cli, args, catch_exceptions=False)
        assert done.exit_code == 0, done.output
        return json.loads(out.read_text())

    return run


def names(document):
    """{column id: "LIB.TABLE.COLUMN"}."""
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in document["tables"]
    }
    return {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in document["columns"]
    }


def hops(document):
    name = names(document)
    return {
        (name[r["source_column_id"]], name[r["mart_column_id"]])
        for r in document["lineage_chain"]
        if r["source_column_id"]
    }


def tables(document):
    return sorted(
        (f"{t['libref']}.{t['name']}".upper(), t["is_intermediate"])
        for t in document["tables"]
    )


def reasons(document):
    return [f["context"] for f in document["flags"]]


def scratch_job(source, target, library="spdswork", head=""):
    return (
        f"{head}data {library}.a; set raw.{source}(keep=v); run;\n"
        f"data mart.{target}; set {library}.a; run;\n"
    )


TEMP_LIBNAME = "libname scratch {engine} '/data/s'\n   server=x temp=yes;\n"


@pytest.mark.parametrize(
    "library, head",
    [
        ("spdswork", ""),
        ("scratch", TEMP_LIBNAME.format(engine="spde")),
        ("scratch", TEMP_LIBNAME.format(engine="sasspds")),
    ],
)
def test_temporary_table_belongs_to_its_job(parse, library, head):
    document = parse(
        {
            "one": scratch_job("x", "one", library, head),
            "two": scratch_job("y", "two", library, head),
        }
    )
    scratch = f"{library}.a".upper()
    assert [t for t in tables(document) if t[0] == scratch] == [
        (scratch, True),
        (scratch, True),
    ]
    ends = {
        (s, t)
        for s, t in hops(document)
        if s.startswith("RAW.") and t.startswith("MART.")
    }
    assert ends == {
        ("RAW.X.V", "MART.ONE.V"),
        ("RAW.Y.V", "MART.TWO.V"),
    }


def test_work_and_spdswork_stay_two_tables(parse):
    document = parse(
        {
            "j": "data work.a; set raw.x(keep=v); run;\n"
            "data spdswork.a; set raw.y(keep=w); run;\n"
            "data mart.one; set work.a; run;\n"
            "data mart.two; set spdswork.a; run;\n"
        }
    )
    assert ("RAW.X.V", "MART.ONE.V") in hops(document)
    assert ("RAW.Y.W", "MART.TWO.W") in hops(document)
    assert ("RAW.Y.W", "MART.ONE.W") not in hops(document)


def test_viewer_leaves_spdswork_out(parse, tmp_path):
    parse({"one": scratch_job("x", "one")})
    events, data = tmp_path / "e.json", tmp_path / "v.json"
    for command, given, out in (
        (openlineage, tmp_path / "p.json", events),
        (viewer, events, data),
    ):
        done = CliRunner().invoke(
            command,
            ["--input", str(given), "--output", str(out)],
            catch_exceptions=False,
        )
        assert done.exit_code == 0, done.output
    nodes = {n["name"].upper() for n in json.loads(data.read_text())["nodes"]}
    assert "MART.ONE" in nodes
    assert not [n for n in nodes if "SPDSWORK" in n]


# USER library

PERM = "libname perm '/data/perm';\n"
STEPS = "data sales; set raw.x(keep=v); run;\ndata mart.y; set sales; run;\n"


@pytest.mark.parametrize(
    "head, table",
    [
        ("libname user '/data/perm';\n", "USER.SALES"),
        (PERM + "options user=perm;\n", "PERM.SALES"),
        (PERM + "options ls=80 user='perm' nodate;\n", "PERM.SALES"),
        (PERM, "WORK.SALES"),
        (PERM + "options user=perm;\noptions user=work;\n", "WORK.SALES"),
    ],
)
def test_one_level_name_is_in_the_user_library(parse, head, table):
    document = parse({"j": head + STEPS})
    through = "MART.Y.V" if table.startswith("WORK.") else f"{table}.V"
    assert {
        ("RAW.X.V", through),
        (f"{table}.V", "MART.Y.V"),
    } <= hops(document)
    assert (table, table.startswith("WORK.")) in tables(document)
    assert not [r for r in reasons(document) if "user library" in r]


def test_only_from_the_statement_on(parse):
    document = parse(
        {
            "j": PERM + "data early; set raw.x(keep=v); run;\n"
            "options user=perm;\n"
            "data late; set work.early; run;\n"
        }
    )
    assert ("WORK.EARLY.V", "PERM.LATE.V") in hops(document)


def test_one_level_names_in_proc_sql_and_options(parse):
    document = parse(
        {
            "j": PERM + "options user=perm;\n"
            "proc sql;\n"
            "  create table a as select v from raw.x;\n"
            "  create table b as select t.v from a as t;\n"
            "quit;\n"
            "proc sort data=b out=c; by v; run;\n"
            "data mart.y; set c; run;\n"
        }
    )
    assert {
        ("RAW.X.V", "PERM.A.V"),
        ("PERM.A.V", "PERM.B.V"),
        ("PERM.B.V", "PERM.C.V"),
        ("PERM.C.V", "MART.Y.V"),
    } <= hops(document)
    assert not [n for n, _ in tables(document) if n.startswith("WORK.")]


@pytest.mark.parametrize(
    "tail",
    [
        "%let t=sales;\ndata mart.z; set &t; run;\n",
        "%load_it(sales);\n",
    ],
)
def test_name_that_cannot_be_read_keeps_the_flag(parse, tail):
    document = parse({"j": PERM + "options user=perm;\n" + STEPS + tail})
    assert [r for r in reasons(document) if "user library" in r]


def test_a_place_no_rule_knows_is_flagged(parse):
    sort = (
        "proc sort data=sales out=mart.y dupout=twice nodupkey; by v; run;\n"
    )
    document = parse({"j": PERM + "options user=perm;\n" + sort})
    assert ("WORK.TWICE", True) in tables(document)
    assert [r for r in reasons(document) if "user library" in r]


def test_a_work_table_the_code_names_so_is_not_flagged(parse):
    code = "data work.t; set raw.x(keep=v); run;\n"
    document = parse({"j": PERM + "options user=perm;\n" + code})
    assert ("WORK.T", True) in tables(document)
    assert not [r for r in reasons(document) if "user library" in r]


def test_unknown_user_library_keeps_the_flag(parse):
    document = parse({"j": "options user=&lib;\n" + STEPS})
    assert [r for r in reasons(document) if "user library" in r]


def test_other_places_a_one_level_name_is_written(parse):
    document = parse(
        {
            "j": PERM + "options user=perm;\n"
            "data a; set raw.x(keep=k v); run;\n"
            "data b; set a; output; run;\n"
            "proc sql; create table c like b;\n"
            "insert into c select k, v from b; quit;\n"
            "proc sql; create table d as\n"
            "select x.k, y.v from a as x, c as y where x.k = y.k; quit;\n"
            "data mart.y; set d; run;\n"
        }
    )
    assert {("PERM.A.V", "PERM.B.V"), ("PERM.C.V", "PERM.D.V")} <= hops(
        document
    )
    assert not [n for n, _ in tables(document) if n.startswith("WORK.")]
    assert not [r for r in reasons(document) if "user library" in r]


def test_user_library_set_in_a_macro_file_keeps_the_flag(parse, tmp_path):
    macros = tmp_path / "macros"
    macros.mkdir()
    (macros / "setup.sas").write_text(
        "%macro setup; options user=perm; %mend;\n"
    )
    code = tmp_path / "code"
    code.mkdir()
    (code / "j.sas").write_text(PERM + "%setup;\n" + STEPS)
    out = tmp_path / "p.json"
    args = ["--code-dir", str(code), "--macro-dir", str(macros)]
    args += ["--estate", "test", "--output", str(out)]
    args += ["--report", str(tmp_path / "r.json")]
    done = CliRunner().invoke(parse_cli, args, catch_exceptions=False)
    assert done.exit_code == 0, done.output
    document = json.loads(out.read_text())
    assert [r for r in reasons(document) if "user library" in r]


def test_viewer_page_names_the_same_temporary_libraries():
    page = Path(__file__).parents[1] / "docs/viewer/viewer-core.js"
    listed = re.search(r"/\^\(([\w|]+)\)\\\./i", page.read_text())
    assert set(listed[1].upper().split("|")) == TEMPORARY_LIBRARIES
