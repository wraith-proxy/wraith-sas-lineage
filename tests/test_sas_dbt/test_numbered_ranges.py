"""Numbered range lists in `keep` and `drop` (#227). SAS reads
`x1-x3` as x1, x2 and x3, and keeps leading zeros: `y08-y10` is y08, y09
and y10."""

import pytest

from .conftest import run_sas_dbt

PROGRAM = """\
libname ods '/data/ods';
data mi.dropped;
  set ods.w;
  drop x2-x3 y08-y10;
run;
data mi.kept;
  set ods.w;
  keep id y08-y09;
run;
"""

ROW = {"id": 1, "x1": 10, "x2": 20, "x3": 30, "y08": 8, "y09": 9, "y10": 7}


def test_a_numbered_range_names_every_variable_in_it(build_programs):
    built = build_programs({"ranges.sas": PROGRAM}, {"ods.w": [ROW]})

    assert built.build.returncode == 0, built.build.stdout
    assert built.rows("dropped") == [{"id": 1, "x1": 10}]
    assert built.rows("kept") == [{"id": 1, "y08": 8, "y09": 9}]


def test_a_list_by_position_stays_a_stub(tmp_path):
    body = "data mi.t; set ods.w; drop x1--x3; run;\n"
    result, project = run_sas_dbt({"a.sas": body}, tmp_path)

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()


@pytest.mark.parametrize("reads", ["ods.w1-ods.v3", "ods.w1-ods.w999999999"])
def test_a_list_of_tables_not_written_out_stays_a_stub(tmp_path, reads):
    body = f"data mi.t; set {reads}; run;\n"
    result, project = run_sas_dbt({"a.sas": body}, tmp_path)

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()


@pytest.mark.parametrize("reads", ["ods.w1-ods.w3", "ods.w1 - ods.w3"])
def test_a_range_of_tables_in_set_stays_a_stub(tmp_path, reads):
    body = f"data mi.t; set {reads}; run;\n"
    result, project = run_sas_dbt({"a.sas": body}, tmp_path)

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()
