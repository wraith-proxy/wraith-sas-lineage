"""Step-level column edges per job, scored against the bus answer key."""

import json
from pathlib import Path

import pytest

from sas_lineage.parser.builder import ProvenanceBuilder

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
# Read from `--code-dir` alone: the metadata-only job has no file to parse.
_JOBS = {n: j for n, j in _KEY["jobs"].items() if j["file"]}


def _key_name(ref: str) -> str:
    """The key's ``~JOB:work.W.COL`` work-table refs, as the parser names."""
    if ref.startswith("FILE:"):
        return "FILE." + ref.rsplit(".", 1)[-1].upper()
    return ref.split(":", 1)[-1].upper()


@pytest.fixture(scope="module")
def built():
    builder = ProvenanceBuilder.with_default_extractors(
        _BUS / "jobs", _BUS / "logs", estate="bus"
    )
    return builder, builder.build()


@pytest.fixture(scope="module")
def found_by_job(built) -> dict[str, set[tuple[str, str]]]:
    builder, provenance = built
    tables = {t.id: f"{t.libref}.{t.name}" for t in provenance.tables}
    columns = {
        c.id: (
            f"FILE.{c.name}".upper()
            if tables[c.table_id].startswith("FILE.")
            else f"{tables[c.table_id]}.{c.name}".upper()
        )
        for c in provenance.columns
    }
    job_name = {j.id: j.name for j in provenance.jobs}
    found: dict[str, set[tuple[str, str]]] = {n: set() for n in _JOBS}
    for e in builder.step_edges:
        found[job_name[e.job_id]].add(
            (columns[e.mart_column_id], columns[e.source_column_id])
        )
    return found


@pytest.mark.parametrize("job", list(_JOBS))
def test_step_level_column_edges_match_the_key(job, found_by_job):
    expected = {
        (_key_name(s["to"]), _key_name(src))
        for s in _JOBS[job]["steps"]
        for src in s["from"]
    }
    found = found_by_job[job]
    assert {"missing": sorted(expected - found)} == {"missing": []}
    assert {"extra": sorted(found - expected)} == {"extra": []}


@pytest.fixture(scope="module")
def stitched_by_job(built) -> dict[str, set[tuple[str, str]]]:
    """(target, source) persistent column pairs per job, after stitching."""
    _, provenance = built
    persistent = {
        t.id: f"{t.libref}.{t.name}".upper()
        for t in provenance.tables
        if not t.is_intermediate and t.libref != "FILE"
    }
    col = {
        c.id: f"{persistent[c.table_id]}.{c.name}".upper()
        for c in provenance.columns
        if c.table_id in persistent
    }
    job_name = {j.id: j.name for j in provenance.jobs}
    found: dict[str, set[tuple[str, str]]] = {n: set() for n in _JOBS}
    for hop in provenance.lineage_chain:
        if hop.mart_column_id in col and hop.source_column_id in col:
            found[job_name[hop.job_id]].add(
                (col[hop.mart_column_id], col[hop.source_column_id])
            )
    return found


@pytest.mark.parametrize("job", list(_JOBS))
def test_job_level_column_lineage_matches_the_key(job, stitched_by_job):
    expected = {
        (c["to"], src)
        for c in _JOBS[job]["columns"]
        for src in c["from"]
        if not src.startswith("FILE:")
    }
    found = stitched_by_job[job]
    assert {"missing": sorted(expected - found)} == {"missing": []}
    assert {"extra": sorted(found - expected)} == {"extra": []}


def test_file_reader_source_is_the_resolved_file_path(built):
    _, provenance = built
    names = {t.name for t in provenance.tables if t.libref == "FILE"}
    assert "/landing/bus/naptan/naptan_stops_20261212.csv" in names
    assert "/landing/bus/reference/noc_operators.csv" in names


def _work_edges(built, job, table_suffix):
    builder, provenance = built
    names = {j.id: j.name for j in provenance.jobs}
    tables = {t.id: t for t in provenance.tables}
    cols = {c.id: c for c in provenance.columns}
    return [
        e
        for e in builder.step_edges
        if names[e.job_id] == job
        and tables[cols[e.mart_column_id].table_id].name.endswith(table_suffix)
    ]


def test_user_written_expressions_are_kept_verbatim(built):
    edges = _work_edges(built, "ODS_JOURNEY", "WQPGWEP6")
    logic = {e.transformation_logic for e in edges}
    assert (
        "catx('-', VEHICLE_REF, put(SERVICE_DT, yymmddn8.), JOURNEY_REF, "
        "JOURNEY_SEQ)"
    ) in logic
    assert "round(2 * 6371 * arsin(sqrt(HAVERSINE)), 0.001)" in logic
    assert {"nrquote": [x for x in logic if "nrquote" in x]} == {"nrquote": []}


def test_literal_default_in_a_generated_expression_is_kept_verbatim(built):
    builder, provenance = built
    names = {j.id: j.name for j in provenance.jobs}
    logic = {
        e.transformation_logic
        for e in builder.step_edges
        if names[e.job_id] == "MART_DIM_LINE"
    }
    assert "coalescec(o.OPERATOR_NAME, 'Unknown')" in logic


def test_user_written_expression_with_literals_is_kept_verbatim(built):
    builder, provenance = built
    names = {j.id: j.name for j in provenance.jobs}
    logic = {
        e.transformation_logic
        for e in builder.step_edges
        if names[e.job_id] == "ODS_JOURNEY"
    }
    assert any(
        "catx('-', VEHICLE_REF, put(SERVICE_DT, yymmddn8.)" in x
        for x in logic
        if x
    )


def test_macro_family_and_data_step_give_one_edge_per_hop(built):
    edges = _work_edges(built, "ODS_JOURNEY", "WQPGWEP6")
    keys = [(e.mart_column_id, e.source_column_id) for e in edges]
    assert len(keys) == len(set(keys))


def test_agreeing_user_written_sources_raise_no_disagreement_flag(built):
    _, provenance = built
    assert [
        f for f in provenance.flags if f.reason == "step_disagreement"
    ] == []
