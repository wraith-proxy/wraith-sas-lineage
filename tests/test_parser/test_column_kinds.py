"""The kind of a column, from its type and format (#243)."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.viewer.cli import main as sas_viewer_data
from tests.test_trace_score import BUS, INPUTS

# column -> (format as written, what SAS stores, kind, evidence), by hand
# from the table of #209. A None format or kind is one that is not there.
_CODE = "code_statement"
COLUMNS = {
    "OPERATOR_CODE": (None, "CHAR", "text", _CODE),
    "ROUTE_NAME": ("$routename.", "CHAR", "text", _CODE),
    "RUN_DATE": ("date9.", "NUM", "date", _CODE),
    "ISO_DATE": ("yymmdd10.", "NUM", "date", _CODE),
    "UK_DATE": ("DDMMYY10.", "NUM", "date", _CODE),
    "MONTH_NAME": ("monyy7.", "NUM", "date", _CODE),
    "XML_DATE": ("e8601da.", "NUM", "date", _CODE),
    "DAY_NAME": ("downame9.", "NUM", "date", _CODE),
    "YEAR_MONTH": ("yymmd7.", "NUM", "date", _CODE),
    "COMPACT_DATE": ("yymmddn8.", "NUM", "date", _CODE),
    "US_DATE": ("mmddyy10.", "NUM", "date", _CODE),
    "SEEN_AT": ("datetime20.", "NUM", "datetime", _CODE),
    "XML_STAMP": ("e8601dt19.", "NUM", "datetime", _CODE),
    "LOADED_ON": ("DtDate9.", "NUM", "datetime", _CODE),
    "LEAVES": ("time8.", "NUM", "time", _CODE),
    "ARRIVES": ("hhmm5.", "NUM", "time", _CODE),
    "RIDERS": ("8.", "NUM", "number", _CODE),
    "DELAY": ("8.2", "NUM", "number", _CODE),
    "TAKINGS": ("comma12.2", "NUM", "number", _CODE),
    "ON_TIME": ("percent8.1", "NUM", "number", _CODE),
    "FARE": ("dollar12.2", "NUM", "number", _CODE),
    "BUS_NUMBER": ("z5.", "NUM", "number", _CODE),
    "PLAIN": (None, "NUM", None, None),
    "BEST_OF": ("best12.", "NUM", None, None),
    "CLOCK": ("tod8.", "NUM", None, None),
    "ROUTE_TYPE": ("routetype.", "NUM", None, None),
    "NOT_LISTED": ("julian7.", "NUM", None, None),
}


def _sas() -> str:
    lengths = " ".join(
        f"{name} {'$ 8' if stored == 'CHAR' else '8'}"
        for name, (_, stored, _, _) in COLUMNS.items()
    )
    formats = " ".join(
        f"{name} {shown}" for name, (shown, *_) in COLUMNS.items() if shown
    )
    return (
        f"data mart.service_day;\n  length {lengths};\n"
        f"  format {formats};\n"
        f"  set stg.service(keep={' '.join(COLUMNS)});\nrun;\n"
    )


def _run(command, *args: str) -> None:
    done = CliRunner().invoke(command, list(args))
    assert done.exit_code == 0, done.output


@pytest.fixture(scope="module")
def service(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("kinds")
    (out / "code").mkdir()
    (out / "code" / "service_day.sas").write_text(_sas())
    _run(
        sas_parse,
        "--code-dir",
        str(out / "code"),
        "--estate",
        "bus",
        "--output",
        str(out / "p.json"),
        "--report",
        str(out / "r.json"),
    )
    events = out / "openlineage.json"
    _run(
        sas_openlineage,
        "--input",
        str(out / "p.json"),
        "--output",
        str(events),
    )
    _run(
        sas_viewer_data,
        "--input",
        str(events),
        "--output",
        str(out / "viewer.json"),
    )
    return out


def _mart(doc: dict) -> dict[str, dict]:
    (mart,) = (t["id"] for t in doc["tables"] if t["libref"] == "MART")
    return {c["name"]: c for c in doc["columns"] if c["table_id"] == mart}


def _want(name: str) -> dict:
    *_, kind, evidence = COLUMNS[name]
    return {"kind": kind, "kind_evidence": evidence} if kind else {}


def _kind(facts: dict) -> dict:
    return {k: facts[k] for k in ("kind", "kind_evidence") if k in facts}


@pytest.mark.parametrize("name", COLUMNS)
def test_each_column_has_the_kind_of_the_table(service, name):
    column = _mart(json.loads((service / "p.json").read_text()))[name]
    shown, stored, *_ = COLUMNS[name]

    assert _kind(column) == _want(name)
    assert column["data_type"] == stored
    assert column.get("format") == shown


def test_the_kind_reaches_the_viewer_data(service):
    data = json.loads((service / "viewer.json").read_text())
    fields = data["columns"]["ds:MART.SERVICE_DAY"]

    assert {n: _kind(fields[n]) for n in COLUMNS} == {
        n: _want(n) for n in COLUMNS
    }


# How the generator of the bus says a kind; no key is no kind.
_KEY = json.loads((BUS / "expected_lineage.json").read_text())


# In the key, and not found by the tool with any input: a control table no
# job's code names the columns of.
NOT_FOUND = {"MART.LOAD_CONTROL.SRC_TABLE"}


@pytest.mark.parametrize("inputs", ["metadata run", "every input"])
def test_every_bus_column_with_a_format_has_the_kind_of_the_key(
    tmp_path, inputs
):
    (run,) = (BUS / "metadata_run").iterdir()
    args = (
        INPUTS["every input"]
        if inputs == "every input"
        else ["--metadata-run", str(run)]
    )
    _run(
        sas_parse,
        "--code-dir",
        str(BUS / "jobs"),
        "--estate",
        "bus",
        *args,
        "--output",
        str(tmp_path / "p.json"),
        "--report",
        str(tmp_path / "r.json"),
    )
    doc = json.loads((tmp_path / "p.json").read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    found = {
        f"{tables[c['table_id']]}.{c['name']}": c.get("kind")
        for c in doc["columns"]
    }
    stated = {
        name: facts.get("kind")
        for name, facts in _KEY["column_formats"].items()
        if "format" in facts
    }

    assert stated.keys() - found.keys() == NOT_FOUND
    assert {n: found[n] for n in stated.keys() - NOT_FOUND} == {
        n: kind for n, kind in stated.items() if n not in NOT_FOUND
    }
    assert {"text", "number", "date", "datetime", None} == set(stated.values())
