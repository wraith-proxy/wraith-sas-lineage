"""The kind of a column in contracts and lineage.db (#243)."""

import sqlite3

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map

_SAS = """\
data mart.service_day;
  length OPERATOR_CODE $ 4 RUN_DATE SEEN_AT LEAVES RIDERS PLAIN 8;
  format RUN_DATE date9. SEEN_AT dtdate9. LEAVES hhmm5. RIDERS 8.;
  set stg.service(keep=OPERATOR_CODE RUN_DATE SEEN_AT LEAVES RIDERS PLAIN);
run;
"""
_UNKNOWN_NUM = "numeric in SAS, may be a number, date or datetime"


def _shaped(logical_type, sas_format=None, evidence=None, **more):
    custom = {
        "sasType": "NUM",
        "sasFormat": sas_format,
        "kindEvidence": evidence,
    }
    return {
        "logicalType": logical_type,
        "options": more.get("options"),
        "custom": {
            k: v for k, v in {**custom, **more.get("custom", {})}.items() if v
        },
    }


# by hand from the SAS above and the mapping of #209
_BY_CODE = "code_statement"
WANT = {
    "OPERATOR_CODE": _shaped(
        "string",
        evidence=_BY_CODE,
        options={"maxLength": 4},
        custom={"sasType": "CHAR"},
    ),
    "RUN_DATE": _shaped("date", "date9.", _BY_CODE),
    "SEEN_AT": _shaped("timestamp", "dtdate9.", _BY_CODE),
    "LEAVES": _shaped("time", "hhmm5.", _BY_CODE),
    "RIDERS": _shaped("number", "8.", _BY_CODE),
    "PLAIN": _shaped(None, custom={"unknownType": _UNKNOWN_NUM}),
}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("kind_contracts")
    (out / "code").mkdir()
    (out / "code" / "service_day.sas").write_text(_SAS)
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "code", "--estate", "bus"]
            + ["--output", out / "p.json", "--report", out / "r.json"],
        ),
        (
            sas_map,
            ["--provenance", out / "p.json", "--db", out / "l.db"]
            + ["--contracts-dir", out / "contracts"]
            + ["--gaps", out / "g.json", "--diff", out / "d.json"],
        ),
    ):
        done = CliRunner().invoke(command, [str(a) for a in args])
        assert done.exit_code == 0, done.output
    return out


@pytest.fixture(scope="module")
def contract(run) -> dict:
    (found,) = (
        c
        for path in (run / "contracts").glob("*.yml")
        if (c := yaml.safe_load(path.read_text()))["name"]
        == "MART.SERVICE_DAY"
    )
    return found


def test_each_kind_has_its_logical_type(contract):
    got = {}
    for column in contract["schema"][0]["properties"]:
        assert "physicalType" not in column
        got[column["name"]] = {
            "logicalType": column.get("logicalType"),
            "options": column.get("logicalTypeOptions"),
            "custom": {
                e["property"]: e["value"]
                for e in column["customProperties"]
                if e["property"] not in ("lineageFlags", "hops", "lineageGaps")
            },
        }

    assert got == WANT


def test_the_contract_is_valid_odcs_3_2_0(contract, odcs_errors):
    assert not odcs_errors(contract)


def test_the_database_holds_the_kind(run):
    with sqlite3.connect(run / "l.db") as db:
        rows = db.execute(
            "SELECT c.name, c.kind, c.kind_evidence FROM columns c "
            "JOIN tables t ON t.id = c.table_id WHERE t.libref = 'MART'"
        ).fetchall()

    assert {name: (kind, evidence) for name, kind, evidence in rows} == {
        "OPERATOR_CODE": ("text", _BY_CODE),
        "RUN_DATE": ("date", _BY_CODE),
        "SEEN_AT": ("datetime", _BY_CODE),
        "LEAVES": ("time", _BY_CODE),
        "RIDERS": ("number", _BY_CODE),
        "PLAIN": (None, None),
    }
