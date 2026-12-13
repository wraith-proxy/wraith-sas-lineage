"""Provenance invariants over every pizza build and the review scenarios."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.invariants import (
    check_all,
    check_openlineage,
    check_provenance,
)
from sas_lineage.openlineage.events import build_job_events
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.cli import main

_PIZZA = Path(__file__).parents[1] / "fixtures" / "pizza"
_RUN = next((_PIZZA / "metadata_run").iterdir())
_INVARIANTS = [
    "flag_ids_unique",
    "column_table_exists",
    "edge_columns_exist",
    "table_has_libref_and_name",
    "edge_source_is_known_column",
    "event_has_stitched_tables",
]


def _build(code_dir, log_dir=None, metadata_run=None) -> dict:
    builder = ProvenanceBuilder.with_default_extractors(
        code_dir, log_dir, estate="t", metadata_run=metadata_run
    )
    return json.loads(builder.build().to_json())


def _pizza_cli(tmp_path) -> dict:
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(_PIZZA / "jobs"),
            "--log-dir",
            str(_PIZZA / "logs"),
            "--metadata-run",
            str(_RUN),
            "--excel",
            str(_PIZZA / "pizza_column_lineage.xlsx"),
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _job(tmp_path, *programs: str) -> dict:
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    for i, code in enumerate(programs):
        (jobs / f"job{i}.sas").write_text(code)
    return _build(jobs)


def _violations(p: dict, invariant: str) -> list:
    found = (
        check_openlineage(p, build_job_events(p))
        if invariant == "event_has_stitched_tables"
        else check_provenance(p)
    )
    return [v for v in found if v.invariant == invariant]


def _pizza_cases():
    return {
        "code-only": lambda tmp: _build(_PIZZA / "jobs"),
        "code-and-logs": lambda tmp: _build(_PIZZA / "jobs", _PIZZA / "logs"),
        "metadata-only": lambda tmp: _build(None, None, _RUN),
        "full-run": lambda tmp: _build(_PIZZA / "jobs", _PIZZA / "logs", _RUN),
        "full-run-with-excel": _pizza_cli,
    }


def _pizza_params():
    return [
        pytest.param(case, invariant, id=f"{case}-{invariant}")
        for case in _pizza_cases()
        for invariant in _INVARIANTS
    ]


@pytest.mark.parametrize(("case", "invariant"), _pizza_params())
def test_pizza_build_satisfies_invariant(case, invariant, tmp_path):
    p = _pizza_cases()[case](tmp_path)
    assert _violations(p, invariant) == []


_DATA_STEP = "data STG.B(keep=id);\n set RAW.A(keep=id);\nrun;\n"
# name -> (programs, invariant, review finding that breaks it today or None)
_SCENARIOS = {
    "sql-keywords-are-not-columns": (
        [
            "proc sql;\n"
            "create table STG.O2 as select id, case when x is null then 0 "
            "else y end as z from RAW.O where q is not null and r in (1,2);\n"
            "quit;\n"
        ],
        "edge_source_is_known_column",
        None,
    ),
    "retained-variable-is-not-a-source-column": (
        [
            "data RAW.ORDERS(keep=id amt);\n set SRC.ORDERS(keep=id amt);\n"
            "run;\n",
            "data STG.ORDERS(keep=id total);\n set RAW.ORDERS;\n"
            " retain total 0;\n total = sum(total, amt);\nrun;\n",
        ],
        "edge_source_is_known_column",
        None,
    ),
    "unresolved-macro-output-is-not-a-table": (
        [
            'data &_OUTPUT;\n infile "/x/y.csv";\n input a b;\nrun;\n',
        ],
        "table_has_libref_and_name",
        None,
    ),
    "unresolved-macro-source-is-not-a-table": (
        ["data STG.X(keep=id);\n set &IN;\nrun;\n"],
        "table_has_libref_and_name",
        None,
    ),
    "hash-lookup-builds": (
        [
            "data STG.X(keep=id v);\n length v 8;\n if _n_=1 then do;\n"
            '  declare hash h(dataset:"REF.LOOKUP");\n'
            "  h.definekey('id'); h.definedata('v'); h.definedone();\n"
            " end;\n set RAW.A(keep=id);\n rc=h.find();\nrun;\n"
        ],
        "column_table_exists",
        None,
    ),
    "hand-written-jobs-reach-their-events": (
        [_DATA_STEP, "data MART.C(keep=id);\n set STG.B;\nrun;\n"],
        "event_has_stitched_tables",
        None,
    ),
    "clean-data-step-has-sound-columns": (
        [_DATA_STEP],
        "edge_source_is_known_column",
        None,
    ),
}


def _scenario_params():
    return [
        pytest.param(
            name,
            programs,
            invariant,
            id=name,
            marks=[
                pytest.mark.xfail(
                    strict=True, reason=f"review finding {finding}"
                )
            ]
            if finding
            else [],
        )
        for name, (programs, invariant, finding) in _SCENARIOS.items()
    ]


@pytest.mark.parametrize(("name", "programs", "invariant"), _scenario_params())
def test_review_scenario_satisfies_invariant(
    name, programs, invariant, tmp_path
):
    p = _job(tmp_path, *programs)
    assert _violations(p, invariant) == []


def _clean() -> dict:
    return _build(_PIZZA / "jobs")


def _first(rows: list[dict], **where) -> dict:
    return next(r for r in rows if all(r[k] == v for k, v in where.items()))


def test_duplicate_flag_ids_are_caught():
    p = _clean()
    p["flags"] = [p["flags"][0], dict(p["flags"][0], context="again")]
    assert _violations(p, "flag_ids_unique")


def test_column_of_missing_table_is_caught():
    p = _clean()
    p["columns"][0]["table_id"] = "tbl_missing"
    assert _violations(p, "column_table_exists")


def test_edge_with_missing_column_is_caught():
    p = _clean()
    p["lineage_chain"][0]["source_column_id"] = "col_missing"
    assert _violations(p, "edge_columns_exist")


@pytest.mark.parametrize("bad", ["", "&_OUTPUT"])
def test_unnamed_table_is_caught(bad):
    p = _clean()
    p["tables"][0]["libref"] = bad
    assert _violations(p, "table_has_libref_and_name")


def test_phantom_source_column_is_caught():
    p = _clean()
    hop = p["lineage_chain"][0]
    source = _first(p["columns"], id=hop["source_column_id"])
    source["name"] = "NULL"
    assert _violations(p, "edge_source_is_known_column")


def test_event_that_drops_a_stitched_table_is_caught():
    p = _clean()
    events = build_job_events(p)
    assert check_openlineage(p, events) == []
    for event in events:
        event["outputs"] = []
    assert check_openlineage(p, events)


def test_check_all_survives_a_provenance_too_broken_for_events():
    p = _clean()
    p["lineage_chain"][0]["source_column_id"] = "col_missing"
    assert "edge_columns_exist" in [v.invariant for v in check_all(p)]


def test_sas_parse_flags_a_violated_invariant_instead_of_crashing(tmp_path):
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    (jobs / "j.sas").write_text(
        "data STG.B(keep=id);\n set RAW.A(keep=id);\nrun;\n"
        "data MART.C(keep=z);\n set STG.B;\n z = nope + 1;\nrun;\n"
    )
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(jobs),
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    flags = json.loads(out.read_text())["flags"]
    assert "invariant_violated" in [
        f["reason"] for f in flags if f["ref_id"].startswith("edge:")
    ]
