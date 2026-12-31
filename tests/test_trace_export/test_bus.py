"""The workbook of the bus estate against the answer key, the score of
`trace_score` and what the viewer data says."""

import json
import subprocess

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.trace_export.cli import main as sas_trace
from sas_lineage.viewer.cli import main as sas_viewer_data
from tests import bus_misses
from tests.test_trace_score import BUS, INPUTS, RECORDED, parse
from tests.test_viewer.test_core_js import (
    CORE,
    _node,  # noqa: F401 (a fixture: skips without node)
)
from tests.trace_score import Trace, file_ref, score

KEY = json.loads((BUS / "expected_lineage.json").read_text())
MARTS = {
    column["to"]
    for job, spec in KEY["jobs"].items()
    if job.startswith("MART_")
    for column in spec["columns"]
}


def key_name(name: str) -> str:
    """A column as the answer key names it."""
    table, column = name.rsplit(".", 1)
    if table.upper().startswith("FILE."):
        table = file_ref(table[5:]) or table
    return f"{table}.{column}".upper()


def is_work(name: str) -> bool:
    return name.lower().startswith("work.")


def sheet(book, title) -> list[dict]:
    head, *rows = book[title].values
    return [
        {h: "" if v is None else v for h, v in zip(head, row)} for row in rows
    ]


@pytest.fixture(scope="module", params=INPUTS)
def bus(request, tmp_path_factory):
    out = tmp_path_factory.mktemp("trace")
    done = parse(
        BUS / "jobs", out, ["--estate", "bus", *INPUTS[request.param]]
    )
    assert done.exit_code == 0, done.output
    # With code alone the tool does not see every mart table of the key,
    # and a name it lacks is refused.
    doc = json.loads((out / "p.json").read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    kept = {f"{tables[c['table_id']]}.{c['name']}" for c in doc["columns"]}
    present = {name for name in kept if key_name(name) in MARTS}
    marts = sorted({name.rsplit(".", 1)[0] for name in present})
    args = ["--provenance", out / "p.json", "--output", out / "t.xlsx"]
    args += [a for table in marts for a in ("--table", table)]
    done = CliRunner().invoke(sas_trace, [str(a) for a in args])
    assert done.exit_code == 0, done.output
    book = load_workbook(out / "t.xlsx")
    finals = sheet(book, "Columns")
    return request.param, out, sheet(book, "Hops"), finals, present


def collapsed(hops: list[dict]) -> dict[tuple, bool]:
    """The rows' hops between permanent columns, per job, through the work
    tables; each with whether every step of one path has a Statement."""
    steps: dict[tuple, dict] = {}
    for row in hops:
        if row["Expression"] or row["Statement"]:
            feeders = steps.setdefault((row["Job"], row["Target column"]), {})
            source = row["Source column"]
            feeders[source] = feeders.get(source, False) or bool(
                row["Statement"]
            )
    found: dict[tuple, bool] = {}
    for job, target in steps:
        if is_work(target):
            continue
        stack, seen = [(target, True)], set()
        while stack:
            column, stated = stack.pop()
            for source, ok in steps.get((job, column), {}).items():
                ok = ok and stated
                if not is_work(source):
                    hop = (job, key_name(source), key_name(target))
                    found[hop] = found.get(hop, False) or ok
                elif (source, ok) not in seen:
                    seen.add((source, ok))
                    stack.append((source, ok))
    return found


def test_every_mart_column_of_the_key_has_its_row(bus):
    inputs, _, _, finals, present = bus
    rows = {row["Final column"] for row in finals}
    assert present <= rows
    if inputs == "every input":
        found = MARTS & {key_name(name) for name in rows}
        missed = bus_misses.columns() & MARTS
        assert bus_misses.compare(found, MARTS, missed) == {}


def test_the_rows_score_what_the_trace_scores(bus):
    inputs, _, hops, finals, _ = bus
    columns, gaps = set(), set()
    for row in finals:
        columns.add(key_name(row["Final column"]))
        if row["Fully traced"] != "yes":
            gaps.add(key_name(row["Final column"]))
    for row in hops:
        for name in (row["Source column"], row["Target column"]):
            # A Gap's row names tables; only a hop's row names columns.
            if not (row["Reason"] or is_work(name)) and row["Job"]:
                columns.add(key_name(name))
    now = score(KEY, Trace(collapsed(hops), columns, gaps))

    recorded = json.loads(RECORDED.read_text())[inputs]
    assert now["invented"] == recorded["invented"]
    for what in ("hops", "fully traced", "right source"):
        found, total = now[what]
        assert [found, total - found] == recorded[what], what


def viewer_data(out) -> dict:
    args = ["--input", str(out / "p.json")]
    args += ["--output", str(out / "openlineage.json")]
    done = CliRunner().invoke(sas_openlineage, args)
    assert done.exit_code == 0, done.output
    args = ["--input", str(out / "openlineage.json")]
    args += ["--output", str(out / "viewer.json")]
    done = CliRunner().invoke(sas_viewer_data, args)
    assert done.exit_code == 0, done.output
    return json.loads((out / "viewer.json").read_text())


def test_the_rows_say_what_the_viewer_says(bus, _node):  # noqa: F811
    """The same hops into each mart column, and each Statement resolved as
    the viewer's own code resolves it."""
    _, out, hops, _, _ = bus
    data = viewer_data(out)

    def name(ds, column):
        return f"{ds.removeprefix('ds:')}.{column}"

    seen = {
        (name(i["ds"], i["field"]), name(ds, column))
        for ds, columns in data["columns"].items()
        for column, field in columns.items()
        if key_name(name(ds, column)) in MARTS
        for i in field["inputs"]
    }
    mine = {
        (source, target)
        for _, source, target in collapsed(hops)
        if target in MARTS
    }
    assert mine == {(key_name(s), key_name(t)) for s, t in seen}

    stated = [row for row in hops if row["Statement"]]
    by_text = {}
    for row in stated:
        by_text.setdefault((row["Source column"], row["Statement"]), row)
    script = (
        f"const C=require({json.dumps(str(CORE))});"
        "const d=JSON.parse(require('fs').readFileSync(0));"
        "const out=[];"
        "for (const s of Object.values(d.data.statements))"
        " for (const c of d.sources) {"
        "  const ds='ds:'+c.slice(0, c.lastIndexOf('.'));"
        "  out.push([c, C.resolveExpression(d.data, s, s.text, ds).text]);"
        " }"
        "process.stdout.write(JSON.stringify(out));"
    )
    sources = sorted({source for source, _ in by_text})
    done = subprocess.run(
        ["node", "-e", script],
        input=json.dumps({"data": data, "sources": sources}),
        capture_output=True,
        text=True,
        check=True,
    )
    viewer = {tuple(pair) for pair in json.loads(done.stdout)}
    assert set(by_text) <= viewer


# Read by another step of MART, so only `--library MART` brings them.
READ_ON_MARTS = {
    "MART.DIM_DATE",
    "MART.DIM_LINE",
    "MART.DIM_OPERATOR",
    "MART.DIM_STOP",
    "MART.FACT_JOURNEY",
    "MART.LINE_DAY_TYPE_SUMMARY",
    "MART.LINE_PUNCTUALITY_DAILY",
}


def test_the_default_and_the_library_of_the_bus(bus, tmp_path):
    """The default names each mart table it leaves out; `--library MART`
    takes them all."""
    inputs, out, _, _, present = bus
    args = ["--provenance", str(out / "p.json")]
    args += ["--output", str(tmp_path / "t.xlsx")]

    def columns_of(*more):
        done = CliRunner().invoke(sas_trace, [*args, *more])
        assert done.exit_code == 0, done.output
        book = load_workbook(tmp_path / "t.xlsx")
        names = {row["Final column"] for row in sheet(book, "Columns")}
        return done.output, names

    said, default = columns_of()
    tables = {name.rsplit(".", 1)[0] for name in default}
    assert not tables & READ_ON_MARTS
    assert "STG.TRIP_REJECTS" in tables
    named = said.split("reads on: ")[1].split(". --library")[0]
    assert named.endswith("more")

    _, library = columns_of("--library", "mart")
    assert all(name.startswith("MART.") for name in library)
    assert {n for n in present if n.startswith("MART.")} <= library
    assert READ_ON_MARTS <= {name.rsplit(".", 1)[0] for name in library}
    if inputs == "every input":
        mine = {key_name(name) for name in library}
        marts = {m for m in MARTS if m.startswith("MART.")}
        missed = bus_misses.columns() & marts
        assert bus_misses.compare(mine & marts, marts, missed) == {}
