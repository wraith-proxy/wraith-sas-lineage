"""Step back from a column: the viewer's pure functions under node, against
the bus answer key and against what `sas_lineage.trace` says."""

import json
import re
import shutil

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.trace import Tracer
from sas_lineage.viewer.data import build_viewer_data
from tests import bus_misses
from tests.test_pages_build import build_published_viewer_data
from tests.test_viewer.test_core_js import BUS, run
from tests.test_viewer.test_gaps import JOB
from tests.trace_score import FILES

KEY = json.loads((BUS / "expected_lineage.json").read_text())


@pytest.fixture(autouse=True)
def _node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")


def _load(out):
    return (
        json.loads((out / "provenance.json").read_text()),
        json.loads((out / "viewer-data.json").read_text()),
    )


@pytest.fixture(scope="module")
def bus(tmp_path_factory):
    out = tmp_path_factory.mktemp("trail")
    build_published_viewer_data(out)
    return _load(out)


@pytest.fixture(scope="module")
def gappy(tmp_path_factory):
    out = tmp_path_factory.mktemp("trailgaps")
    (out / "jobs").mkdir()
    (out / "jobs" / "J.sas").write_text(JOB)
    p, ol = out / "provenance.json", out / "ol.json"
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "jobs", "--estate", "t", "--output", p]
            + ["--report", out / "r.json"],
        ),
        (sas_openlineage, ["--input", p, "--output", ol]),
    ):
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    viewer = build_viewer_data(json.loads(ol.read_text()))
    return json.loads(p.read_text()), viewer


def _names(provenance):
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in provenance["tables"]
    }
    working = {t["id"] for t in provenance["tables"] if t["is_intermediate"]}
    columns = {
        c["id"]: (f"{tables[c['table_id']]}.{c['name']}", c["table_id"])
        for c in provenance["columns"]
    }
    return tables, working, columns


def _traced(provenance):
    """Every permanent column as trace.py sees it, its hops joined across
    temporary tables into one per job."""
    tables, working, columns = _names(provenance)
    jobs = {j["id"]: j["name"] for j in provenance["jobs"]}
    tracer, found = Tracer(provenance), {}
    for ident, (name, table) in columns.items():
        if table in working:
            continue
        trail = tracer.trail(ident)
        feeders = {}
        for hop in trail.hops:
            key = (hop.target_column_id, hop.row["job_id"])
            feeders.setdefault(key, set()).add(hop.source_column_id)
        links = set()
        for target, job in feeders:
            if columns[target][1] in working:
                continue
            stack, seen = [target], set()
            while stack:
                for source in feeders.get((stack.pop(), job), ()):
                    if columns[source][1] not in working:
                        link = (jobs[job], columns[source][0])
                        links.add((*link, columns[target][0]))
                    elif source not in seen:
                        seen.add(source)
                        stack.append(source)
        found[name] = {
            "sources": sorted(
                columns[c][0]
                for c in trail.source_column_ids
                if columns[c][1] not in working
            ),
            "tables": sorted(tables[t] for t in trail.source_table_ids),
            "gaps": sorted({g.gap["id"] for g in trail.gaps}),
            "unknown": trail.end_unknown,
            "links": sorted(map(list, links)),
        }
    return found


def _viewed(data, names, scratch):
    expr = (
        f"Object.fromEntries({json.dumps(names)}.map(function(n){{"
        "var t=C.trail(data,C.resolveToken(data,n).cols[0]);"
        "return [n,{sources:t.sources.map(C.colName).sort(),"
        "tables:t.tables.map(function(d){return d.slice(3)}).sort(),"
        "gaps:t.gaps.map(function(g){return g.id}).sort(),"
        "unknown:t.endUnknown,"
        "links:t.hops.map(function(h){return [h.job.slice(4),"
        "C.colName(h.from),C.colName(h.to)]}),"
        "steps:t.steps,"
        "generated:t.generated.map(C.colName).sort()}]}))"
    )
    out = run(expr, data, None, scratch)
    for trail in out.values():
        trail["links"].sort()
    return out


def _columns_of(data):
    return sorted(
        f"{ds[3:]}.{c}" for ds, cols in data["columns"].items() for c in cols
    )


@pytest.mark.parametrize("estate", ["bus", "gappy"])
def test_the_viewer_and_trace_agree_on_every_column(estate, request, tmp_path):
    provenance, data = request.getfixturevalue(estate)
    traced = _traced(provenance)
    names = [n for n in _columns_of(data) if n in traced]
    viewed = _viewed(data, names, tmp_path)
    assert names
    for name in names:
        seen = viewed[name]
        assert {k: seen[k] for k in traced[name]} == traced[name], name


def _keyed(name):
    """A file column by the name the answer key has for the file."""
    if not name.startswith("FILE."):
        return name
    path, _, column = name.rpartition(".")
    base = path.rsplit("/", 1)[-1]
    (ref,) = [r for p, r in FILES.items() if re.fullmatch(p, base)]
    return f"{ref}.{column}"


def _key_trail(column):
    """Ultimate sources, made-from-nothing columns and the steps to the
    furthest, by hand from the answer key."""
    behind = {}
    for job in KEY["jobs"].values():
        for c in job["columns"]:
            behind.setdefault(c["to"], set()).update(c["from"])
    distance, queue = {column: 0}, [column]
    sources, generated = set(), set()
    for at in queue:
        if at not in behind or behind[at] == {at}:
            sources.add(at)
        elif not behind[at]:
            generated.add(at)
        for source in behind.get(at, ()):
            if source not in distance:
                distance[source] = distance[at] + 1
                queue.append(source)
    return {
        "sources": sorted(sources),
        "generated": sorted(generated),
        "steps": max(distance.values()),
    }


def test_every_mart_column_matches_the_bus_answer_key(bus, tmp_path):
    _, data = bus
    names = [
        n for n in _columns_of(data) if n.startswith(("MART.", "MARTDB."))
    ]
    keyed = {
        c["to"]
        for job in KEY["jobs"].values()
        for c in job["columns"]
        if c["to"].startswith(("MART.", "MARTDB."))
    }
    missed = bus_misses.columns() & keyed
    assert bus_misses.compare(keyed & set(names), keyed, missed) == {}
    viewed = _viewed(data, names, tmp_path)
    assert len(names) > 50
    for name in names:
        expected = _key_trail(name)
        # A Gap says its hop is not shown, so it is not made from nothing.
        no_field = name in {column for _, column in bus_misses.NO_FIELD}
        if no_field:
            expected["generated"] = []
        seen = viewed[name] | {
            "sources": sorted(map(_keyed, viewed[name]["sources"]))
        }
        assert {k: seen[k] for k in expected} == expected, name
        assert viewed[name]["unknown"] == no_field, name


def _step(data, name, tmp_path):
    expr = f"C.stepBack(data,C.resolveToken(data,{json.dumps(name)}).cols[0])"
    return run(expr, data, None, tmp_path)


def test_a_step_back_has_job_statement_aliases_and_logic(bus, tmp_path):
    _, data = bus
    name = "MART.LINE_PUNCTUALITY_DAILY.ON_TIME_PCT"
    step = _step(data, name, tmp_path)
    assert step["source"] is False and step["gaps"] == []
    for hop in step["hops"]:
        assert hop["job"].startswith("job:") and hop["paths"]
        for path in hop["paths"]:
            for part in path:
                assert part["statement"]["text"] and part["logic"]
                assert part["place"] and part["step"]
    aliased = [
        part
        for hop in step["hops"]
        for path in hop["paths"]
        for part in path
        if part["statement"]["query_aliases"]
    ]
    assert aliased
    assert all(part["aliases"] and part["expression"] for part in aliased)


def test_a_step_back_over_a_gap_says_why_and_where(gappy, tmp_path):
    _, data = gappy
    step = _step(data, "MART.B.x", tmp_path)
    (gap,) = step["gaps"]
    assert gap["reason"] == "macro_not_supplied"
    assert gap["macro"] == "mystery" and gap["place"].startswith("J.sas:")
    assert gap["context"] and gap["job"] == "job:J"
    assert step["source"] is False


def test_loops_end(tmp_path):
    from tests.test_viewer.test_core_js import _copy, _events

    data = build_viewer_data(
        _events(
            [
                ("J1", "L.A", {"ID": [_copy("L.B", "ID")]}),
                ("J2", "L.B", {"ID": [_copy("L.A", "ID")]}),
                ("J3", "L.C", {"ID": [_copy("L.C", "ID")]}),
            ]
        )
    )
    seen = _viewed(data, ["L.A.ID", "L.C.ID"], tmp_path)
    assert seen["L.A.ID"]["sources"] == [] and seen["L.A.ID"]["unknown"]
    assert seen["L.C.ID"]["sources"] == ["L.C.ID"]
    assert not seen["L.C.ID"]["unknown"]


def test_a_trail_link_round_trips(tmp_path):
    trail = ["MART.A.x", "STG.B.y"]
    expr = f"C.formatHash({{tokens:['MART.A.x'],trail:{json.dumps(trail)}}})"
    link = run(expr, scratch_dir=tmp_path)
    assert link == "#q=MART.A.x&trail=MART.A.x,STG.B.y"
    back = run(f"C.parseHash({json.dumps(link)}).trail", scratch_dir=tmp_path)
    assert back == trail
