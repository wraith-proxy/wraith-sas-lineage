"""Which table a name of a step means, where macro text makes it."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_HEADER = "/*===*\n * Step:      {}   *\n *===*/\n"
_ODS = "libname ods '/o'; libname mart '/m';\n"


def _parsed(tmp_path, code):
    (tmp_path / "jobs").mkdir()
    (tmp_path / "jobs" / "j.sas").write_text(code)
    out = tmp_path / "p.json"
    args = ["--code-dir", tmp_path / "jobs", "--estate", "t"]
    args += ["--output", out, "--report", tmp_path / "r.json"]
    result = CliRunner().invoke(main, [str(a) for a in args])
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _names(data):
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in data["tables"]}
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in data["columns"]
    }
    return {t.upper() for t in tables.values()}, columns


@pytest.mark.parametrize("header", ["", _HEADER.format("Load")])
@pytest.mark.parametrize(
    "step",
    [
        "data mart.d; set %upcase(ods.k)(keep=id nm); run;\n",
        "%let s=ods.k;\ndata mart.d; set %upcase(&s)(keep=id nm); run;\n",
        "%let s=ods.k;\nproc sql; create table mart.d as "
        "select k.id, k.nm from %upcase(&s) k; quit;\n",
        "proc sql; create table mart.d as "
        "select id, nm from %trim(%lowcase(ods.k)); quit;\n",
    ],
)
def test_a_function_that_keeps_its_text_names_no_table(tmp_path, header, step):
    data = _parsed(tmp_path, _ODS + header + step)
    tables, columns = _names(data)

    assert tables == {"ODS.K", "MART.D"}
    hops = {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in data["lineage_chain"]
    }
    assert hops == {("ODS.K.ID", "MART.D.ID"), ("ODS.K.NM", "MART.D.NM")}


_TWO_STEPS = (
    _ODS + _HEADER.format("First") + "%let _OUTPUT=work.w1;\n"
    "proc sql; create table work.w1 as select ID, NM from ods.a; quit;\n"
    + _HEADER.format("User Written")
    + "%let _INPUT=work.w1;\n%let _OUTPUT=mart.t;\n"
    "/*---- Start of User Written Code ----*/\n{}"
    "data &_OUTPUT; set &_INPUT ods.h; Z=NM; run;\n"
    "/*---- End of User Written Code ----*/\n"
)


@pytest.mark.parametrize("extra", ["", "%extra;\n"])
def test_a_gap_is_on_the_table_of_its_own_step(tmp_path, extra):
    data = _parsed(tmp_path, _TWO_STEPS.format(extra))
    _, columns = _names(data)
    tables = {t["id"]: t["name"].upper() for t in data["tables"]}

    assert not any(".W1.Z" in c or c == "WORK.W1.Z" for c in columns.values())
    assert "W1" not in {tables[g["table_id"]] for g in data["gaps"]}
