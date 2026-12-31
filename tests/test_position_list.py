"""`a--c` is the columns from `a` to `c` by position: it is written out only
where the code alone says that order."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_MADE = (
    "proc sql; create table work.trips as "
    "select id, fare, toll, tip from src.rides; quit;\n"
)


def _sources(tmp_path, code: str, column: str) -> set[str]:
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "a.sas").write_text(code)
    out = tmp_path / "provenance.json"
    args = ["--code-dir", str(tmp_path / "code"), "--output", str(out)]
    args += ["--report", str(tmp_path / "report.json")]
    assert CliRunner().invoke(main, args).exit_code == 0
    found = json.loads(out.read_text())
    names = {c["id"]: c["name"].lower() for c in found["columns"]}
    return {
        names[hop["source_column_id"]]
        for hop in found["lineage_chain"]
        if names[hop["mart_column_id"]] == column and hop["source_column_id"]
    }


def test_range_is_written_out_from_the_order_sql_gave(tmp_path):
    code = _MADE + (
        "data mart.totals; set work.trips; total = sum(of fare--tip); run;\n"
    )
    assert _sources(tmp_path, code, "total") == {"fare", "toll", "tip"}


@pytest.mark.parametrize(
    "code",
    [
        # no step here makes the table
        "data mart.t; set src.rides; total = sum(of fare--tip); run;",
        # the step moves `toll` before the others
        _MADE + "data mart.t; retain toll; set work.trips; "
        "total = sum(of fare--tip); run;",
        # `select *` names no order
        "proc sql; create table work.trips as select * from src.rides; quit;"
        " data mart.t; set work.trips; total = sum(of fare--tip); run;",
    ],
)
def test_range_stays_unread_where_the_order_is_not_known(tmp_path, code):
    assert not _sources(tmp_path, code, "total") & {"fare", "toll", "tip"}
