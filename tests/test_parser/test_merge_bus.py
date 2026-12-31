"""Full bus run (code, logs, metadata): one merged edge per hop."""

import json
from pathlib import Path

import pytest

from sas_lineage.parser.builder import ProvenanceBuilder
from tests import bus_misses

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())


@pytest.fixture(scope="module")
def full():
    builder = ProvenanceBuilder.with_default_extractors(
        _BUS / "jobs", _BUS / "logs", estate="bus", metadata_run=_RUN
    )
    provenance = builder.build()
    return builder, provenance


def test_one_edge_per_hop(full):
    builder, _ = full
    keys = [
        (e.job_id, e.mart_column_id, e.source_column_id)
        for e in builder.step_edges
    ]
    assert len(keys) == len(set(keys))
    hops = [e.hop_id for e in builder.step_edges]
    assert len(hops) == len(set(hops))


def test_job_level_edges_match_the_key(full):
    _, p = full
    tables = {t.id: t for t in p.tables}
    names = {
        c.id: f"{tables[c.table_id].libref}.{tables[c.table_id].name}."
        f"{c.name}".upper()
        for c in p.columns
    }
    persistent = {
        c.id for c in p.columns if not tables[c.table_id].is_intermediate
    }
    job = {j.id: j.name for j in p.jobs}
    found: dict[str, set] = {n: set() for n in _KEY["jobs"]}
    for h in p.lineage_chain:
        if (
            h.mart_column_id in persistent
            and h.source_column_id in persistent
            and not names[h.source_column_id].startswith("FILE.")
        ):
            found[job[h.job_id]].add(
                (names[h.mart_column_id], names[h.source_column_id])
            )
    for name, spec in _KEY["jobs"].items():
        expected = {
            (c["to"], s)
            for c in spec["columns"]
            for s in c["from"]
            if not s.startswith("FILE:")
        }
        missed = bus_misses.hops(name, metadata=True)
        assert bus_misses.compare(found[name], expected, missed) == {}, name


def test_code_confirms_what_metadata_won(full):
    _, p = full
    won = [h for h in p.lineage_chain if h.evidence == "metadata_query"]
    assert any("parsed_sql" in h.confirmed_by for h in won)
    assert all(h.evidence not in h.confirmed_by for h in p.lineage_chain)


def test_sources_agree_on_bus(full):
    _, p = full
    doc = json.loads(p.to_json())
    assert bus_misses.flagged(doc) == bus_misses.METADATA_FLAGS


def test_job_inputs_name_tables_even_behind_a_remote_libref(tmp_path):
    import shutil

    jobs = tmp_path / "jobs"
    shutil.copytree(_BUS / "jobs", jobs)
    activity = jobs / "RAW_LOAD_VEHICLE_ACTIVITY.sas"
    activity.write_text(
        activity.read_text() + "\nlibname VEHSRC slibref=AVLLIB server=PROD;\n"
    )
    p = ProvenanceBuilder.with_default_extractors(
        jobs, _BUS / "logs", estate="bus", metadata_run=_RUN
    ).build()
    table_ids = {t.id for t in p.tables}
    job = next(j for j in p.jobs if j.name == "RAW_LOAD_VEHICLE_ACTIVITY")
    assert job.inputs
    assert job.inputs <= table_ids
    assert job.outputs <= table_ids


def test_no_table_is_minted_without_a_libref(tmp_path):
    import csv
    import shutil

    run = tmp_path / _RUN.name
    shutil.copytree(_RUN, run)
    path = run / "existing_output.csv"
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    fields = list(rows[0])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(
            r for r in rows if r["job_name"] != "RAW_LOAD_VEHICLE_ACTIVITY"
        )

    p = ProvenanceBuilder.with_default_extractors(
        _BUS / "jobs", _BUS / "logs", estate="bus", metadata_run=run
    ).build()

    assert all(t.libref for t in p.tables)
    assert any(
        f.reason == "unresolved_libref" and f.ref_id.startswith("job:")
        for f in p.flags
    )
