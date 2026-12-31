"""What a change to a column reaches: the viewer's pure functions under node,
against the trail back and the bus answer key."""

import json
import shutil

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.viewer.data import build_viewer_data
from tests import bus_misses
from tests.test_pages_build import build_published_viewer_data
from tests.test_viewer.test_core_js import _copy, _events, run
from tests.test_viewer.test_trail import KEY, _columns_of, _keyed

# A macro nobody supplied breaks the hop from STG.C to MART.B.
BROKEN = """\
libname raw '/r';
libname stg '/s';
libname mart '/m';
data stg.c; set raw.a(keep=x y); run;
%mystery(in=stg.c, out=work.t);
data mart.b; set work.t(keep=x); z = x * 2; run;
data mart.d; set mart.b(keep=z); w = z; run;
"""


@pytest.fixture(autouse=True)
def _node():
    if shutil.which("node") is None:
        pytest.skip("node is not installed")


def parsed(out, code, *extra):
    """Viewer data for one job of SAS."""
    (out / "jobs").mkdir()
    (out / "jobs" / "J.sas").write_text(code)
    return viewer_data(out, *extra)


def viewer_data(out, *extra):
    p, ol = out / "p.json", out / "ol.json"
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "jobs", "--estate", "t", "--output", p]
            + ["--report", out / "r.json", *extra],
        ),
        (sas_openlineage, ["--input", p, "--output", ol]),
    ):
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    return build_viewer_data(json.loads(ol.read_text()))


@pytest.fixture(scope="module")
def bus(tmp_path_factory):
    out = tmp_path_factory.mktemp("impact")
    build_published_viewer_data(out)
    return json.loads((out / "viewer-data.json").read_text())


@pytest.fixture(scope="module")
def broken(tmp_path_factory):
    return parsed(tmp_path_factory.mktemp("impactgap"), BROKEN)


def key_of(name):
    return f"C.resolveToken(data,{json.dumps(name)}).cols[0]"


def impact(data, name, scratch):
    return run(f"C.impact(data,{key_of(name)})", data, None, scratch)


def _both_ways(data, scratch):
    """For every column: what its trail back passes, and what it reaches."""
    names = json.dumps(_columns_of(data))
    expr = (
        f"(function(names){{var up={{}},down={{}};names.forEach(function(n){{"
        "var k=C.resolveToken(data,n).cols[0],t=C.trail(data,k);"
        "up[n]={columns:t.hops.map(function(h){return C.colName(h.from)}),"
        "tables:t.passed.map(function(d){return d.slice(3)})};"
        "down[n]=C.impact(data,k).columns.map(function(c){"
        "return [C.colName(c.key),c.may]})});"
        f"return [up,down]}})({names})"
    )
    return run(expr, data, None, scratch)


@pytest.mark.parametrize("estate", ["bus", "broken"])
def test_b_is_reached_by_a_when_a_is_on_the_trail_of_b(
    estate, request, tmp_path
):
    data = request.getfixturevalue(estate)
    up, down = _both_ways(data, tmp_path)
    names = _columns_of(data)
    on_trail, may_be = set(), set()
    for b in names:
        for a in names:
            if a == b:
                continue
            if a in up[b]["columns"]:
                on_trail.add((a, b))
            elif a.rpartition(".")[0] in up[b]["tables"]:
                may_be.add((a, b))
    reached = {(a, b, may) for a in names for b, may in down[a]}
    assert on_trail and (may_be or estate == "bus")
    assert reached == {(*p, False) for p in on_trail} | {
        (*p, True) for p in may_be
    }


def test_past_a_gap_a_column_may_be_reached(broken, tmp_path):
    seen = impact(broken, "RAW.A.x", tmp_path)
    assert {
        (f"{c['key']['ds'][3:]}.{c['key']['col']}", c["distance"], c["may"])
        for c in seen["columns"]
    } == {
        ("STG.C.x", 1, False),
        ("MART.B.x", 2, True),
        ("MART.B.z", 2, True),
        ("MART.D.z", 3, True),
        ("MART.D.w", 3, True),
    }


def _key_impact(column):
    """What the answer key says a column reaches, and in how many hops."""
    ahead = {}
    for job in KEY["jobs"].values():
        for c in job["columns"]:
            for source in c["from"]:
                ahead.setdefault(source, set()).add(c["to"])
    distance, queue = {column: 0}, [column]
    for at in queue:
        for target in ahead.get(at, ()):
            if target not in distance:
                distance[target] = distance[at] + 1
                queue.append(target)
    del distance[column]
    return distance


def test_every_column_of_the_bus_reaches_what_the_answer_key_says(
    bus, tmp_path
):
    names = _columns_of(bus)
    expr = (
        f"Object.fromEntries({json.dumps(names)}.map(function(n){{"
        "var k=C.resolveToken(data,n).cols[0];"
        "return [n,C.impact(data,k).columns.map(function(c){"
        "return [C.colName(c.key),c.distance,c.may]})]}))"
    )
    seen = run(expr, bus, None, tmp_path)
    keyed = {_keyed(n) for n in names}
    missed = bus_misses.columns()
    checked = 0
    for name in names:
        column = _keyed(name)
        if column in missed:
            continue
        # The key holds permanent columns only.
        found = [
            (t, d, may)
            for t, d, may in seen[name]
            if not t.upper().startswith("WORK.")
        ]
        sure = {_keyed(t): d for t, d, may in found if not may}
        may_be = {_keyed(t) for t, _, may in found if may}
        expected = _key_impact(column)
        expected = {t: d for t, d in expected.items() if t in keyed}
        assert {t: d for t, d in sure.items() if t not in missed} == {
            t: d for t, d in expected.items() if t not in missed
        }, name
        # What the tool could not follow is still said, as "may".
        assert set(expected) <= set(sure) | may_be, name
        checked += bool(expected)
    assert checked > 50
    # A Gap on HOME_AREA says it reads ODS.STOP, not which column of it.
    assert ["MART.STOP_AREAS.HOME_AREA", True] in [
        [t, may] for t, _, may in seen["ODS.STOP.ATCO_CODE"]
    ]


def chain():
    """L.A.ID -> L.B.ID -> L.C.ID -> L.D.ID; the first hop is flagged."""
    events = _events(
        [
            ("J1", "L.B", {"ID": [_copy("L.A", "ID")]}),
            ("J2", "L.C", {"ID": [_copy("L.B", "ID")]}),
            ("J3", "L.D", {"ID": [_copy("L.C", "ID")]}),
        ]
    )
    for event, flow in zip(events, ["NIGHTLY", "NIGHTLY", "WEEKLY"]):
        event["job"]["facets"] = {"wraith_job": {"flow_names": [flow]}}
    events[0]["outputs"][0]["facets"]["wraith_dataset"] = {
        "flag_ids": [],
        "flags": [{"id": "f1", "ref": "step:J1#1", "reason": "libref_alias"}],
        "fields": {"ID": {"evidence": [], "flag_ids": ["f1"]}},
    }
    return build_viewer_data(events)


def test_tables_jobs_and_flows_are_listed_with_their_distance(tmp_path):
    seen = impact(chain(), "L.A.ID", tmp_path)
    assert [
        (c["key"]["ds"], c["distance"], c["jobs"], c["flags"])
        for c in seen["columns"]
    ] == [
        ("ds:L.B", 1, ["job:J1"], ["libref_alias"]),
        ("ds:L.C", 2, ["job:J2"], []),
        ("ds:L.D", 3, ["job:J3"], []),
    ]
    assert [(t["ds"], t["distance"], t["may"]) for t in seen["tables"]] == [
        ("ds:L.B", 1, False),
        ("ds:L.C", 2, False),
        ("ds:L.D", 3, False),
    ]
    assert [(j["job"], j["distance"], j["flags"]) for j in seen["jobs"]] == [
        ("job:J1", 1, ["libref_alias"]),
        ("job:J2", 2, []),
        ("job:J3", 3, []),
    ]
    assert [(f["name"], f["distance"], f["jobs"]) for f in seen["flows"]] == [
        ("NIGHTLY", 1, ["job:J1", "job:J2"]),
        ("WEEKLY", 3, ["job:J3"]),
    ]


TEXT = """\
What a change to L.A.ID reaches
3 columns, 3 tables, 3 jobs, 2 flows. Furthest: 3 hops.

Columns: 3 (1 direct, 2 indirect)
Direct
- L.B.ID: 1 hop, job J1, flagged: libref alias
Indirect
- L.C.ID: 2 hops, job J2
- L.D.ID: 3 hops, job J3

Tables: 3 (1 direct, 2 indirect)
Direct
- L.B: 1 hop
Indirect
- L.C: 2 hops
- L.D: 3 hops

Jobs: 3 (1 direct, 2 indirect)
Direct
- J1: 1 hop, flagged: libref alias
Indirect
- J2: 2 hops
- J3: 3 hops

Flows: 2 (1 direct, 1 indirect)
Direct
- NIGHTLY: 1 hop, jobs J1, J2
Indirect
- WEEKLY: 3 hops, job J3
"""


def text(data, name, scratch):
    expr = f"C.impactText(C.impactReport(data,{key_of(name)}))"
    return run(expr, data, None, scratch)


def test_the_list_copies_as_plain_text(tmp_path):
    assert text(chain(), "L.A.ID", tmp_path) == TEXT


def test_the_text_says_may_be_reached_and_names_the_gap(broken, tmp_path):
    seen = text(broken, "RAW.A.x", tmp_path)
    assert "- MART.B.x: 2 hops, may be reached, job J" in seen
    assert "- MART.B: 2 hops, may be reached" in seen
    assert "Gaps passed: 1" in seen
    assert "- macro not supplied, J.sas:" in seen


def test_a_column_nothing_is_made_from(tmp_path):
    assert text(chain(), "L.D.ID", tmp_path) == (
        "What a change to L.D.ID reaches\n"
        "Nothing is known to be made from this column.\n"
    )


def test_a_circle_ends_and_says_the_column_feeds_itself(tmp_path):
    data = build_viewer_data(
        _events(
            [
                ("J1", "L.B", {"ID": [_copy("L.A", "ID")]}),
                ("J2", "L.A", {"ID": [_copy("L.B", "ID")]}),
            ]
        )
    )
    seen = impact(data, "L.A.ID", tmp_path)
    assert [c["key"]["ds"] for c in seen["columns"]] == ["ds:L.B"]
    assert seen["feedsItself"]
    assert "This column also feeds itself." in text(data, "L.A.ID", tmp_path)


def test_a_flow_known_only_from_an_inventory_is_listed(tmp_path):
    inventory = tmp_path / "flows.csv"
    inventory.write_text(
        "FlowName,JobName,TableName,Usage\n"
        "FL_LOAD,J,,\n"
        "FL_REPORT,NO_CODE,MART.B,Input\n"
        "FL_REPORT,NO_CODE,MART.EXPORT,Output\n"
    )
    data = parsed(
        tmp_path,
        "libname raw '/r';\nlibname mart '/m';\n"
        "data mart.b; set raw.a(keep=x); run;\n",
        "--flow-inventory",
        inventory,
    )
    seen = impact(data, "RAW.A.x", tmp_path)
    assert [(f["name"], f["distance"], f["may"]) for f in seen["flows"]] == [
        ("FL_LOAD", 1, False),
        ("FL_REPORT", 2, True),
    ]
    # No column of the export is known, so it is only "may be reached".
    assert ("ds:MART.EXPORT", 2, True) in [
        (t["ds"], t["distance"], t["may"]) for t in seen["tables"]
    ]


def test_a_job_is_as_far_as_what_it_reads(tmp_path):
    out = tmp_path / "jobs"
    out.mkdir()
    lib = "libname raw '/r'; libname stg '/s'; libname mart '/m';\n"
    for name, code in {
        "J1": "data stg.t; set raw.a(keep=x); run;",
        "J2": "data mart.u; set stg.t(keep=x); run;",
        "J3": "proc append base=mart.u data=raw.a(keep=x); run;",
    }.items():
        (out / f"{name}.sas").write_text(lib + code)
    seen = impact(viewer_data(tmp_path), "RAW.A.x", tmp_path)

    assert [(j["job"], j["distance"], j["may"]) for j in seen["jobs"]] == [
        ("job:J1", 1, False),
        ("job:J3", 1, False),
        ("job:J2", 2, False),
    ]


def test_a_job_that_only_reads_a_table_is_listed_with_it(tmp_path):
    inventory = tmp_path / "flows.csv"
    inventory.write_text(
        "FlowName,JobName,TableName,Usage\n"
        "FL_LOAD,J,,\n"
        "FL_REPORT,NO_CODE,MART.B,Input\n"
    )
    code = (
        "libname raw '/r';\nlibname mart '/m';\n"
        "data mart.b; set raw.a(keep=x); run;\n"
    )
    data = parsed(tmp_path, code, "--flow-inventory", inventory)
    copied = text(data, "RAW.A.x", tmp_path)

    assert (
        "- NO_CODE: 2 hops, may be reached, reads MART.B, "
        "use of the column not known"
    ) in copied
    assert "- FL_REPORT: 2 hops, may be reached, job NO_CODE" in copied


def test_a_report_with_code_is_listed(tmp_path):
    (tmp_path / "jobs").mkdir()
    libraries = "libname raw '/r';\nlibname mart '/m';\n"
    for name, sas in {
        "LOAD": "data mart.b; set raw.a(keep=x); run;\n",
        "REPORT": "proc print data=mart.b; run;\n",
        "LOG_IT": "data _null_; set mart.b; put x=; run;\n",
    }.items():
        (tmp_path / "jobs" / f"{name}.sas").write_text(libraries + sas)
    copied = text(viewer_data(tmp_path), "RAW.A.x", tmp_path)

    for job in ("REPORT", "LOG_IT"):
        assert f"- {job}: 2 hops, may be reached, reads MART.B" in copied


def test_an_impact_link_round_trips(tmp_path):
    expr = "C.formatHash({tokens:['MART.A.x'],impact:'MART.A.x'})"
    link = run(expr, scratch_dir=tmp_path)
    assert link == "#q=MART.A.x&impact=MART.A.x"
    back = run(f"C.parseHash({json.dumps(link)}).impact", scratch_dir=tmp_path)
    assert back == "MART.A.x"
    # A page has one of the two walks: the one asked for last.
    moved = run(
        "[C.update({impact:'A.B.c'},{trail:['A.B.c']}).impact,"
        "C.update({trail:['A.B.c']},{impact:'A.B.c'}).trail]",
        scratch_dir=tmp_path,
    )
    assert moved == [None, []]
