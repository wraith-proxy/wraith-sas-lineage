"""A target whose model cannot be written leaves nothing behind in the
project: no staging view, source entry or name made only for it."""

import pytest

from .conftest import run_sas_dbt

PROGRAMS = {
    "a_late_route.sas": (
        "proc sql; create table mi.late_route as "
        "select route_id from ods.late_routes; quit;\n"
    ),
    "b_fine.sas": (
        "proc sql; create table mi.fine as "
        "select trip_id from ods.trip; quit;\n"
    ),
    "c_clash.sas": (
        "proc sql; create table mi.stg_ods__late_routes as "
        "select trip_id from ods.trip; quit;\n"
    ),
}


@pytest.fixture
def project(tmp_path, monkeypatch):
    from sas_lineage.dbt_project import fold

    real = fold._comment

    def broken(step):
        if step.output.name == "late_route":
            raise RuntimeError("boom")
        return real(step)

    monkeypatch.setattr(fold, "_comment", broken)
    result, project = run_sas_dbt(PROGRAMS, tmp_path)
    assert result.exit_code == 0, result.output
    return project


def test_the_failed_target_is_skipped_with_its_reason(project):
    assert not (project / "models/marts/late_route.sql").exists()
    report = (project / "report.md").read_text()
    assert "not built, RuntimeError: boom" in report


def test_it_leaves_no_staging_view_or_source_entry(project):
    assert not list((project / "models/staging").rglob("*late_routes*"))
    sources = (project / "models/staging/ods/_ods__sources.yml").read_text()
    assert "late_routes" not in sources
    assert "trip" in sources


def test_it_leaves_no_name_claim(project):
    assert (project / "models/marts/stg_ods__late_routes.sql").exists()
    assert not list(project.rglob("stg_ods__late_routes_2.sql"))
