"""One odd program does not stop the run (#291)."""

import json
import re

import pytest
from click.testing import CliRunner

from sas_lineage.parser import grain
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.parser.extractors.libname import LibnameExtractor
from sas_lineage.parser.job_reading import JobReader


def _parse(tmp_path, **programs):
    code = tmp_path / "code"
    code.mkdir()
    for name, text in programs.items():
        (code / f"{name}.sas").write_text(text)
    out, report = tmp_path / "p.json", tmp_path / "r"
    args = ["--code-dir", code, "--output", out, "--report", report]
    done = CliRunner().invoke(sas_parse, [str(a) for a in args])
    assert out.exists(), done.output
    return done, json.loads(out.read_text()), json.loads(report.read_text())


def _id(document, name):
    (found,) = [
        t["id"]
        for t in document["tables"]
        if f"{t['libref']}.{t['name']}".lower() == name
    ]
    return found


def _hops(document):
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in document["tables"]
    }
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in document["columns"]
    }
    return {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in document["lineage_chain"]
    }


@pytest.mark.parametrize("read", ["set;", "merge;", "set ;", "update;"])
def test_a_statement_that_names_no_table_does_not_stop_the_run(tmp_path, read):
    code = tmp_path / "code"
    code.mkdir()
    (code / "good.sas").write_text("data mart.a; set raw.a(keep=v); run;\n")
    (code / "odd.sas").write_text(
        "data work.b; set raw.b(keep=v); run;\n%make_tables;\n"
        f"data mart.b; {read} run;\n"
    )
    out = tmp_path / "p.json"
    args = ["--code-dir", code, "--output", out, "--report", tmp_path / "r"]

    done = CliRunner().invoke(sas_parse, [str(a) for a in args])

    assert done.exit_code == 0, done.output
    document = json.loads(out.read_text())
    ids = {t["name"]: t["id"] for t in document["tables"]}
    assert "a" in {n.lower() for n in ids}
    made = {t["id"] for t in document["tables"] if t["name"].lower() == "b"}
    assert made & {g["table_id"] for g in document["gaps"]}


def _scoped(inner):
    def can_extract(self, block):
        if "raw.b" in block:
            raise KeyError("pw='hunter2'")
        return inner(self, block)

    return LibnameExtractor, "can_extract", can_extract


def _extracted(inner):
    def check(self, job_id, code, *args):
        if "raw.b" in code:
            raise KeyError("pw='hunter2'")
        return inner(self, job_id, code, *args)

    return JobReader, "check_step_count", check


@pytest.mark.parametrize(
    ("owner", "name", "fault"),
    [
        (LibnameExtractor, "can_extract", _scoped),
        (JobReader, "check_step_count", _extracted),
    ],
)
def test_a_program_the_tool_fails_on_stops_only_itself(
    tmp_path, monkeypatch, owner, name, fault
):
    monkeypatch.setattr(*fault(getattr(owner, name)))

    done, document, report = _parse(
        tmp_path,
        good="data mart.a; set raw.a(keep=v); run;\n",
        odd="data mart.b; set raw.b(keep=v); run;\n",
    )

    assert done.exit_code == 1, done.output
    gaps = {(g["table_id"], g["reason"]) for g in document["gaps"]}
    assert gaps == {(_id(document, "mart.b"), "step_not_read")}
    assert "KeyError" in document["gaps"][0]["context"]
    assert _hops(document) == {("raw.a.v", "mart.a.v")}
    (failed,) = report["failed_programs"]
    assert failed["program"] == "odd.sas"
    assert re.fullmatch(r"KeyError at \S+\.py:\d+", failed["error"])
    last = done.output.strip().splitlines()[-2:]
    assert last[0] == f"failed: odd.sas: {failed['error']}"
    assert "1 program(s) failed" in last[1]
    assert "hunter2" not in done.output + json.dumps([document, report])


def test_a_failure_after_the_hops_are_made_is_still_told(
    tmp_path, monkeypatch
):
    inner = grain.read_job

    def read_job(statements, *args):
        if "raw.b" in str(statements):
            raise ValueError("odd")
        return inner(statements, *args)

    monkeypatch.setattr(grain, "read_job", read_job)

    done, document, report = _parse(
        tmp_path,
        good="data mart.a; set raw.a(keep=v); run;\n",
        odd="data mart.b; set raw.b(keep=v); run;\n",
    )

    assert done.exit_code == 1, done.output
    assert _hops(document) == {
        ("raw.a.v", "mart.a.v"),
        ("raw.b.v", "mart.b.v"),
    }
    assert [f["program"] for f in report["failed_programs"]] == ["odd.sas"]
    told = [f for f in document["flags"] if "ValueError" in f["context"]]
    assert len(told) == 1
    ident = _id(document, "mart.b")
    (made,) = [t for t in document["tables"] if t["id"] == ident]
    assert not made.get("grain")


@pytest.mark.parametrize(
    "cut",
    [
        "rsubmit srv;\n",
        "rsubmit srv;\n proc sort data=raw.a out=mart.a; by v; run;\n",
        "rsubmit srv",
    ],
)
def test_a_program_cut_off_is_read(tmp_path, cut):
    done, _, report = _parse(tmp_path, odd=cut)

    assert done.exit_code == 0, done.output
    assert "failed_programs" not in report


@pytest.mark.parametrize(
    ("code", "hops"),
    [
        (
            "data work.b; set raw.b(keep=v); run;\n"
            "data mart.c; set _last_; run;\n",
            {("raw.b.v", "mart.c.v")},
        ),
        (
            "data work.b; set raw.b(keep=v); run;\ndata mart.c; set; run;\n",
            {("raw.b.v", "mart.c.v")},
        ),
        (
            "data work.b; set raw.b(keep=v); run;\n"
            "proc sort data=work.b out=work.s; by v; run;\n"
            "data mart.c; set _last_; run;\n",
            {("raw.b.v", "mart.c.v")},
        ),
        (
            "data; set raw.a(keep=v); run;\n"
            "data; set raw.b(keep=w); run;\n"
            "data mart.c; set data2; run;\n",
            {("raw.b.w", "mart.c.w")},
        ),
    ],
    ids=["last", "bare_set", "last_sorted", "datan"],
)
def test_a_table_sas_picks_is_named_where_the_code_shows_it(
    tmp_path, code, hops
):
    done, document, _ = _parse(tmp_path, odd=code)

    assert done.exit_code == 0, done.output
    assert hops <= _hops(document)
    names = {t["name"].lower() for t in document["tables"]}
    assert "_last_" not in names


@pytest.mark.parametrize(
    "before",
    ["%make_tables;\n", "proc summary data=raw.b; var v; run;\n", ""],
    ids=["macro", "proc", "first_step"],
)
def test_last_is_not_guessed(tmp_path, before):
    done, document, _ = _parse(
        tmp_path,
        odd="data work.b; set raw.b(keep=v); run;\n" * bool(before)
        + before
        + "data mart.c; set _last_; run;\n",
    )

    assert done.exit_code == 0, done.output
    names = {t["name"].lower() for t in document["tables"]}
    assert "_last_" not in names
    made = _id(document, "mart.c")
    assert made in {g["table_id"] for g in document["gaps"]}


UNNAMED = "data; set raw.b(keep=w); run;\n"


@pytest.mark.parametrize(
    "before, names",
    [
        ("proc rank data=raw.a; var x; run;\n", {"work.data1", "work.data2"}),
        (
            "proc transpose data=raw.a; var x; run;\n",
            {"work.data1", "work.data2"},
        ),
        (
            "proc transpose data=raw.a out=work.t; var x; run;\n",
            {"work.data1"},
        ),
        ("proc sort data=raw.a out=work.s; by x; run;\n", {"work.data1"}),
        ("proc newthing data=raw.a; run;\n", set()),
    ],
    ids=["rank", "transpose", "transpose_out", "sort", "not_known"],
)
def test_datan_counts_the_procedures_that_make_one(tmp_path, before, names):
    _, document, _ = _parse(tmp_path, odd=before + UNNAMED)

    made = {
        f"{t['libref']}.{t['name']}".lower()
        for t in document["tables"]
        if re.fullmatch("data[0-9]+", t["name"].lower())
    }
    assert made == names
