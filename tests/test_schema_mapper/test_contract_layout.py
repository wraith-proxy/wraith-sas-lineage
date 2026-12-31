"""The bus estate's contracts from sas-map, read as a consumer would."""

import csv
import json
import re
import sqlite3
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map

_FIXTURES = Path(__file__).parents[1] / "fixtures"
_BUS = _FIXTURES / "bus"
_NO_COLUMN = "col_ffffffffffff"
# SAS that dbt would read as Jinja, and the same text as written.
_SNIPPET = "amt{%eval(&i+1)} {{{x}}} {#1}"
_WRITTEN_SNIPPET = "amt{ %eval(&i+1)} { { {x}}} { #1}"


def _column_id(data: dict, table: str, column: str) -> str:
    (table_id,) = (
        t["id"]
        for t in data["tables"]
        if f"{t['libref']}.{t['name']}" == table
    )
    (column_id,) = (
        c["id"]
        for c in data["columns"]
        if c["table_id"] == table_id and c["name"] == column
    )
    return column_id


def _add_writers_the_bus_lacks(data: dict) -> None:
    """MART_DIM_LINE writes DIM_DATE after its owner, as no bus table has
    two writers, and SCRATCH_LOAD writes no table at all."""
    date_id = _column_id(data, "MART.DIM_DATE", "CAL_YEAR")
    hop = next(
        h for h in data["lineage_chain"] if h["mart_column_id"] == date_id
    )
    jobs = {j["name"]: j for j in data["jobs"]}
    line_job = jobs["MART_DIM_LINE"]["id"]
    data["lineage_chain"].append(
        {**hop, "id": "lc_second", "hop_id": "hop_second", "job_id": line_job}
    )
    data["jobs"].append(
        {
            **jobs["MART_DIM_LINE"],
            "id": "job_scratch",
            "name": "SCRATCH_LOAD",
            "outputs": [],
        }
    )


def _write_csv(path: Path, rows: list[list[str]]) -> Path:
    with path.open("w", newline="") as fh:
        csv.writer(fh).writerows(rows)
    return path


def _add_what_the_bus_lacks(data: dict) -> None:
    """Two flags on one table and on one column, a required column and one
    of unknown type: no bus column of unknown type reaches a contract."""
    stop_id = _column_id(data, "MART.DIM_STOP", "STOP_NAME")
    (table_id,) = (
        c["table_id"] for c in data["columns"] if c["id"] == stop_id
    )
    for ref in (f"table:{table_id}", f"column:{stop_id}"):
        for reason in ("macro_unresolved", "multi_source"):
            data["flags"].append(
                {
                    "id": f"added_{ref}_{reason}",
                    "ref_id": ref,
                    "reason": reason,
                    "context": "added by the test",
                    "snippet": "",
                }
            )
    atco_id = _column_id(data, "MART.DIM_STOP", "ATCO_CODE")
    data["flags"].append(
        {
            "id": "added_jinja",
            "ref_id": f"column:{atco_id}",
            "reason": "macro_unresolved",
            "context": "added with SAS braces",
            "snippet": _SNIPPET,
        }
    )
    for column in data["columns"]:
        if column["id"] == stop_id:
            column["nullable"] = False
    unknown_id = _column_id(data, "MART.DIM_STOP", "LOCALITY_NAME")
    for column in data["columns"]:
        if column["id"] == unknown_id:
            column["data_type"] = "UNKNOWN"
            column.pop("kind", None)
            column.pop("kind_evidence", None)


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("bus_contracts")
    (metadata_run,) = (_BUS / "metadata_run").iterdir()
    runner = CliRunner()
    provenance = out / "p.json"
    result = runner.invoke(
        sas_parse,
        [
            "--code-dir",
            str(_BUS / "jobs"),
            "--log-dir",
            str(_BUS / "logs"),
            "--metadata-run",
            str(metadata_run),
            "--estate",
            "bus",
            "--output",
            str(provenance),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output

    data = json.loads(provenance.read_text())
    _add_what_the_bus_lacks(data)
    _add_writers_the_bus_lacks(data)
    provenance.write_text(json.dumps(data))
    owners = _write_csv(
        out / "owners.csv",
        [
            ["job", "owner", "domain"],
            ["MART_DIM_LINE", "Network Team", "network"],
            ["MART_LINE_PUNCTUALITY_DAILY", "Performance Team", ""],
        ],
    )
    route_id = _column_id(data, "MART.DIM_LINE", "ROUTE_ID")
    work_tables = {t["id"] for t in data["tables"] if t["is_intermediate"]}
    work_id = next(
        c["id"] for c in data["columns"] if c["table_id"] in work_tables
    )
    params = _write_csv(
        out / "params.csv",
        [
            ["job", "rule_name", "rule_definition", "column_id"],
            ["MART_DIM_LINE", "ROUTE_KNOWN", "ROUTE_ID is filled", route_id],
            ["MART_DIM_LINE", "ONE_PER_LINE", "one row per line", ""],
            ["MART_DIM_LINE", "NOWHERE", "never written", work_id],
            ["MART_DIM_LINE", "MISSPELT", "never written", _NO_COLUMN],
            [
                "MART_DIM_OPERATOR",
                "YEAR_KNOWN",
                "CAL_YEAR is filled",
                _column_id(data, "MART.DIM_DATE", "CAL_YEAR"),
            ],
            ["SCRATCH_LOAD", "ONE_PER_RUN", "one row per run", ""],
            ["MART_DIM_LINE", "FILLED", "is {{filled}}", route_id],
            ["MART_DIM_LINE", "FILLED", "is filled", _NO_COLUMN],
        ],
    )
    result = runner.invoke(
        sas_map,
        [
            "--provenance",
            str(provenance),
            "--db",
            str(out / "l.db"),
            "--contracts-dir",
            str(out / "contracts"),
            "--gaps",
            str(out / "g.json"),
            "--diff",
            str(out / "d.json"),
            "--owners",
            str(owners),
            "--params",
            str(params),
        ],
    )
    assert result.exit_code == 0, result.output
    (out / "sas_map.txt").write_text(result.output)
    return out


@pytest.fixture(scope="module")
def contracts(run) -> dict[str, dict]:
    return {
        path.stem: yaml.safe_load(path.read_text())
        for path in (run / "contracts").glob("*.yml")
    }


def test_every_contract_is_valid_odcs_3_2_0(contracts, odcs_errors):
    assert contracts
    invalid = {n: e for n, c in contracts.items() if (e := odcs_errors(c))}
    assert invalid == {}


def _table(contract: dict) -> dict:
    (table,) = contract["schema"]
    return table


def _column(contract: dict, name: str) -> dict:
    (column,) = (
        p for p in _table(contract)["properties"] if p["name"] == name
    )
    return column


def _custom(obj: dict) -> dict:
    """The custom properties of one object, none of them repeated."""
    pairs = obj.get("customProperties", [])
    named = {p["property"]: p["value"] for p in pairs}
    assert len(named) == len(pairs)
    return named


def _reasons(obj: dict) -> list[str]:
    return [f["reason"] for f in _custom(obj).get("lineageFlags", [])]


def test_table_is_one_schema_object_with_the_columns(run, contracts):
    contract = contracts["MART.DIM_STOP"]
    table = _table(contract)
    data = json.loads((run / "p.json").read_text())
    (table_id,) = (
        t["id"]
        for t in data["tables"]
        if t["name"] == "DIM_STOP" and t["libref"] == "MART"
    )

    assert contract["id"] == table_id
    assert table["name"] == "DIM_STOP"
    assert table["physicalName"] == "MART.DIM_STOP"
    assert table["physicalType"] == "table"
    assert "id" not in table
    assert [p["name"] for p in table["properties"]] == [
        c["name"] for c in data["columns"] if c["table_id"] == table_id
    ]


def test_the_contract_is_named_by_library_and_table(contracts):
    # A reader names its files after the contract, and two libraries can
    # hold a table of one name.
    for stem, contract in contracts.items():
        assert contract["name"] == stem
        assert _table(contract)["name"] == stem.split(".")[1]


def test_required_is_written_only_for_a_column_that_may_not_be_missing(
    contracts,
):
    # The parser does not read nullability, so "may be missing" is its
    # default and not something the source said.
    said = [
        (name, column["name"], column["required"])
        for name, contract in contracts.items()
        # A table with no known columns has no `properties`.
        for column in _table(contract).get("properties", [])
        if "required" in column
    ]

    assert said == [("MART.DIM_STOP", "STOP_NAME", True)]


def _strings(node) -> list[str]:
    if isinstance(node, dict):
        return _strings([*node.keys(), *node.values()])
    if isinstance(node, list):
        return [s for item in node for s in _strings(item)]
    return [node] if isinstance(node, str) else []


def test_no_string_reads_as_jinja_and_no_fact_is_dropped(run, contracts):
    assert not [
        s
        for s in _strings(list(contracts.values()))
        if re.search(r"\{[{%#]", s)
    ]
    column = _column(contracts["MART.DIM_STOP"], "ATCO_CODE")
    (flag,) = _custom(column)["lineageFlags"]
    assert flag["snippet"] == _WRITTEN_SNIPPET
    route = _column(contracts["MART.DIM_LINE"], "ROUTE_ID")
    assert route["quality"][1]["description"] == "is { {filled}}"
    # Placed, so the summary does not report it.
    assert f"  {flag['ref_id']} (" not in (run / "sas_map.txt").read_text()


def test_layer_and_engine_sit_on_the_table_and_no_server_is_named(contracts):
    custom = _custom(_table(contracts["MART.DIM_STOP"]))

    assert (custom["layer"], custom["sasEngine"]) == ("MART", "BASE")
    assert not any("servers" in c for c in contracts.values())


def test_every_flag_sits_once_on_its_table_or_column(run, contracts):
    contract = contracts["MART.DIM_STOP"]
    added = ["macro_unresolved", "multi_source"]

    assert set(added) <= set(_reasons(_table(contract)))
    assert _reasons(_column(contract, "STOP_NAME")) == added
    assert not any(
        f["ref_id"].startswith("column:")
        for c in contracts.values()
        for f in _custom(_table(c)).get("lineageFlags", [])
    )
    (flag,) = (
        f
        for f in _custom(_column(contract, "STOP_NAME"))["lineageFlags"]
        if f["reason"] == "multi_source"
    )
    assert flag["context"] == "added by the test"


def test_summary_does_not_report_a_placed_column_flag(run):
    data = json.loads((run / "p.json").read_text())
    (ref,) = {
        f["ref_id"]
        for f in data["flags"]
        if f["context"] == "added by the test"
        and f["ref_id"].startswith("column:")
    }

    assert f"  {ref} (" not in (run / "sas_map.txt").read_text()


def test_owner_is_the_team_and_domain_is_written_only_when_set(contracts):
    both = contracts["MART.DIM_LINE"]
    owner_only = contracts["MART.LINE_PUNCTUALITY_DAILY"]
    neither = contracts["MART.DIM_STOP"]

    assert both["team"] == {"name": "Network Team"}
    assert both["domain"] == "network"
    assert owner_only["team"] == {"name": "Performance Team"}
    assert "domain" not in owner_only
    assert "team" not in neither and "domain" not in neither


def test_inferred_frequency_is_a_hint_and_never_a_service_level(contracts):
    custom = _custom(_table(contracts["MART.LINE_PUNCTUALITY_DAILY"]))

    assert custom["inferredFrequency"] == {
        "frequency": "daily",
        "evidence": ["name_token:daily"],
    }
    assert "inferredFrequency" not in _custom(
        _table(contracts["MART.DIM_STOP"])
    )
    for contract in contracts.values():
        assert "slaProperties" not in contract
        assert "freshness" not in _custom(_table(contract))


def test_a_rule_sits_on_its_column_or_else_on_the_table(contracts):
    on_column = {
        "name": "ROUTE_KNOWN",
        "type": "text",
        "description": "ROUTE_ID is filled",
    }
    on_table = {
        "name": "ONE_PER_LINE",
        "type": "text",
        "description": "one row per line",
    }
    line = contracts["MART.DIM_LINE"]
    # The same job writes this table, which has no ROUTE_ID.
    other = contracts["MART.DIM_LINE_OPERATOR"]

    assert [q["name"] for q in _column(line, "ROUTE_ID")["quality"]] == [
        on_column["name"],
        "FILLED",
    ]
    assert _column(line, "ROUTE_ID")["quality"][0] == on_column
    assert _table(line)["quality"] == [on_table]
    assert _table(other)["quality"] == [on_table]
    assert not any("quality" in p for p in _table(other)["properties"])
    assert "NOWHERE" not in yaml.safe_dump(contracts)


def test_a_column_rule_sits_on_its_column_whichever_job_writes_it(contracts):
    date = contracts["MART.DIM_DATE"]

    assert [q["name"] for q in _column(date, "CAL_YEAR")["quality"]] == [
        "YEAR_KNOWN"
    ]


def test_a_table_rule_sits_on_every_table_its_job_writes(contracts):
    date = contracts["MART.DIM_DATE"]

    for name in ("DIM_DATE", "DIM_LINE", "DIM_LINE_OPERATOR"):
        table = _table(contracts[f"MART.{name}"])
        assert [q["name"] for q in table["quality"]] == ["ONE_PER_LINE"]
    # The second writer brings its rules, not its owner or domain.
    assert "team" not in date and "domain" not in date


def _rule_gaps(run: Path) -> list[tuple[str, str | None]]:
    gaps = json.loads((run / "g.json").read_text())
    return [
        (r["rule_name"], r.get("column_id"))
        for r in gaps["unmapped_quality_rules"]
    ]


def test_a_rule_in_no_contract_is_reported_with_its_column(run):
    data = json.loads((run / "p.json").read_text())
    work_tables = {t["id"] for t in data["tables"] if t["is_intermediate"]}
    work_id = next(
        c["id"] for c in data["columns"] if c["table_id"] in work_tables
    )

    assert _rule_gaps(run) == [
        ("NOWHERE", work_id),
        ("MISSPELT", _NO_COLUMN),
        ("ONE_PER_RUN", None),
        ("FILLED", _NO_COLUMN),
    ]


def test_the_database_keeps_no_rule_for_a_column_it_does_not_have(run):
    with sqlite3.connect(run / "l.db") as db:
        names = {
            n for (n,) in db.execute("SELECT rule_name FROM quality_rules")
        }

    assert names == {
        "ROUTE_KNOWN",
        "ONE_PER_LINE",
        "NOWHERE",
        "YEAR_KNOWN",
        "ONE_PER_RUN",
        "FILLED",
    }


@pytest.mark.parametrize(
    ("sas_type", "logical_type", "custom"),
    [
        ("CHAR", "string", {"sasType": "CHAR"}),
        (
            "NUM",
            None,
            {
                "sasType": "NUM",
                "unknownType": (
                    "numeric in SAS, may be a number, date or datetime"
                ),
            },
        ),
        ("UNKNOWN", None, {"unknownType": "the source gives no type"}),
    ],
)
def test_only_a_type_that_maps_unambiguously_is_written(
    run, contracts, sas_type, logical_type, custom
):
    data = json.loads((run / "p.json").read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in data["tables"]}
    expected = [
        (tables[c["table_id"]].upper(), c["name"])
        for c in data["columns"]
        if c["data_type"] == sas_type
        # a NUM with a kind is typed by it: test_column_kinds
        and (sas_type != "NUM" or "kind" not in c)
        and tables[c["table_id"]].upper() in contracts
    ]

    assert expected
    for table, name in expected:
        column = _column(contracts[table], name)
        facts = _custom(column)
        for more in (
            "lineageFlags",
            "sasFormat",
            "labelEvidence",
            "hops",
            "lineageGaps",
        ):
            facts.pop(more, None)
        # only a column with a kind says where it came from
        assert ("kindEvidence" in facts) == (logical_type is not None)
        facts.pop("kindEvidence", None)
        assert column.get("logicalType") == logical_type
        assert "physicalType" not in column
        assert facts == custom
