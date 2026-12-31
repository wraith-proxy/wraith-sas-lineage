"""Metadata FeatureMaps become column edges (spec #68 section 3)."""

import json
import re
import shutil
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser.cli import main

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
_LOG_ONLY = {
    ("STG.ROUTES.LINE_NAME", "RAW.ROUTES.AGENCY_ID"),
    ("STG.ROUTES.AGENCY_ID", "RAW.ROUTES.AGENCY_ID"),
}


def _parse(tmp_path: Path, *extra: str, run: Path = _RUN) -> dict:
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--metadata-run",
            str(run),
            *extra,
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _named(data: dict):
    tables = {t["id"]: t for t in data["tables"]}
    cols = {
        c["id"]: f"{tables[c['table_id']]['libref']}."
        f"{tables[c['table_id']]['name']}.{c['name']}".upper()
        for c in data["columns"]
    }
    return tables, cols


def test_metadata_only_job_level_columns_match_the_key(tmp_path):
    data = _parse(tmp_path)
    tables, cols = _named(data)
    persistent = {
        c["id"]
        for c in data["columns"]
        if not tables[c["table_id"]]["is_intermediate"]
    }
    job_name = {j["id"]: j["name"] for j in data["jobs"]}
    found = {n: set() for n in _KEY["jobs"]}
    for hop in data["lineage_chain"]:
        if (
            not cols[hop["source_column_id"]].startswith("FILE.")
            and hop["mart_column_id"] in persistent
            and hop["source_column_id"] in persistent
        ):
            found[job_name[hop["job_id"]]].add(
                (cols[hop["mart_column_id"]], cols[hop["source_column_id"]])
            )
    bad = {}
    for name, job in _KEY["jobs"].items():
        expected = {
            (c["to"], s)
            for c in job["columns"]
            for s in c["from"]
            # A hand-written program is in no metadata run.
            if not s.startswith("FILE:") and "trigger" in job
        }
        # These two hops are seen only in the log, so metadata alone may
        # miss them; any other missing pair is a real failure.
        expected -= _LOG_ONLY - found[name]
        if expected != found[name]:
            bad[name] = {
                "missing": sorted(expected - found[name])[:3],
                "extra": sorted(found[name] - expected)[:3],
            }
    assert bad == {}


def test_every_metadata_edge_carries_evidence_and_transform_type(tmp_path):
    data = _parse(tmp_path)
    assert data["lineage_chain"]
    for hop in data["lineage_chain"]:
        assert hop["evidence"] == "metadata_query"
        assert hop["transform_type"]


def test_metadata_run_creates_table_rows_for_job_sets(tmp_path):
    data = _parse(tmp_path)
    ids = {t["id"] for t in data["tables"]}
    for job in data["jobs"]:
        assert set(job["inputs"]) | set(job["outputs"]) <= ids


def _run_without_feature_maps(tmp_path: Path) -> Path:
    run = tmp_path / "run" / _RUN.name
    shutil.copytree(_RUN, run)
    for xml in run.glob("*_req*.xml"):
        text = re.sub(
            r'(TransformRole="User Written">(?:(?!</ClassifierMap>).)*?)'
            r"<FeatureMaps>.*?</FeatureMaps>",
            r"\1",
            xml.read_text(),
            flags=re.S,
        )
        xml.write_text(text)
    return run


def _hops(data: dict, job: str) -> list[dict]:
    ids = {j["id"] for j in data["jobs"] if j["name"] == job}
    return [h for h in data["lineage_chain"] if h["job_id"] in ids]


def test_custom_code_is_extracted_only_when_the_job_has_no_code_file(
    tmp_path,
):
    run = _run_without_feature_maps(tmp_path)
    only = _parse(tmp_path, run=run)
    both = _parse(tmp_path, "--code-dir", str(_BUS / "jobs"), run=run)
    job = "ODS_JOURNEY"

    def custom(data):
        return [
            h
            for h in _hops(data, job)
            if h["transform_type"] == "User Written"
        ]

    assert custom(only)
    assert all(h["evidence"] == "parsed_sql" for h in custom(only))
    assert not [h for h in custom(both) if h["evidence"] == "parsed_sql"]
