"""SAS labels in contracts and lineage.db (#222)."""

import sqlite3

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map

_SAS = """\
data mart.service_day;
  set stg.service(keep=route_ref rider_count plain_one);
  label route_ref = 'Ligne "été"; {{ env_var(1) }} {% x %} {# y'
        rider_count = "Riders & guests: 100%"
        plain_one = 'Plain one';
run;
"""
# by hand from the SAS above; a space keeps dbt from reading Jinja
_WANT = {
    "route_ref": 'Ligne "été"; { { env_var(1) }} { % x %} { # y',
    "rider_count": "Riders & guests: 100%",
    "plain_one": None,
}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("label_contracts")
    (out / "code").mkdir()
    (out / "code" / "service_day.sas").write_text(_SAS)
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "code", "--output", out / "p.json"]
            + ["--report", out / "r.json"],
        ),
        (
            sas_map,
            ["--provenance", out / "p.json", "--db", out / "l.db"]
            + ["--contracts-dir", out / "contracts"],
        ),
    ):
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    return out


def test_a_label_is_the_description_of_the_column(run):
    contract = yaml.safe_load(
        (run / "contracts" / "MART.SERVICE_DAY.yml").read_text()
    )
    found = {p["name"]: p for p in contract["schema"][0]["properties"]}
    custom = {
        name: {c["property"]: c["value"] for c in p["customProperties"]}
        for name, p in found.items()
        if "customProperties" in p
    }

    assert {n: p.get("description") for n, p in found.items()} == _WANT
    assert custom["rider_count"]["labelEvidence"] == "code_statement"


def test_the_database_holds_the_label_and_its_evidence(run):
    with sqlite3.connect(run / "l.db") as db:
        rows = db.execute(
            "SELECT c.name, c.label, c.label_evidence FROM columns c "
            "JOIN tables t ON t.id = c.table_id WHERE upper(t.libref) = 'MART'"
        ).fetchall()

    assert {name: (label, by) for name, label, by in rows} == {
        "route_ref": (
            'Ligne "été"; {{ env_var(1) }} {% x %} {# y',
            "code_statement",
        ),
        "rider_count": ("Riders & guests: 100%", "code_statement"),
        "plain_one": (None, None),
    }
