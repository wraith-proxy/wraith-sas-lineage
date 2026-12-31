"""The lineage a contract carries: it must stand alone."""

from pathlib import Path

import yaml

from sas_lineage.schema_mapper.odcs import write_contracts

_TEXT = "create table mart.sales as select o.amt * &rate as net from t o {%x"


def _table(id_: str, libref: str, name: str, **more) -> dict:
    return {
        "id": id_,
        "libref": libref,
        "name": name,
        "engine": "BASE",
        "layer": "ODS",
        "is_intermediate": libref == "WORK",
        **more,
    }


def _column(id_: str, table_id: str, name: str) -> dict:
    return {
        "id": id_,
        "table_id": table_id,
        "name": name,
        "data_type": "NUM",
        "nullable": True,
    }


def _hop(n: int, target: str, source: str, statement: str | None) -> dict:
    return {
        "hop_id": f"hop_{n}",
        "mart_column_id": target,
        "source_column_id": source,
        "job_id": "job_a",
        "step_name": "load",
        "transformation_logic": "o.amt * &rate",
        "transform_type": None,
        "statement_id": statement,
        "no_statement_reason": None if statement else "no_code",
        "fed_by": [],
    }


def _statement(id_: str, text: str, writes: list[str]) -> dict:
    return {
        "id": id_,
        "job_id": "job_a",
        "text": text,
        "location": {"kind": "file", "start_line": 1, "end_line": 2},
        "query_aliases": [
            {"alias": "o", "table_id": "tbl_w", "resolves_to": ["tbl_s"]}
        ],
        "macro_values": [{"name": "rate", "value": "0.9"}],
        "writes": writes,
    }


_DOCUMENT = {
    "tables": [
        _table("tbl_s", "SRC", "ORDERS"),
        _table("tbl_w", "WORK", "T"),
        _table("tbl_m", "MART", "SALES"),
    ],
    "columns": [
        _column("col_s", "tbl_s", "AMT"),
        _column("col_w", "tbl_w", "AMT"),
        _column("col_m", "tbl_m", "NET"),
        _column("col_u", "tbl_m", "UNSTATED"),
        _column("col_g", "tbl_m", "LOST"),
    ],
    "jobs": [{"id": "job_a", "name": "SALES_LOAD"}],
    "table_lineage": [],
    "lineage_chain": [
        _hop(1, "col_w", "col_s", "st_1") | {"choosing": True},
        _hop(2, "col_m", "col_w", "st_2") | {"fed_by": ["hop_1"]},
        _hop(3, "col_u", "col_s", None),
    ],
    "statements": [
        _statement("st_1", "data t; set src.orders; run;", ["tbl_w"]),
        _statement("st_2", _TEXT, ["tbl_m"]),
        _statement("st_3", "delete from mart.sales where x;", ["tbl_m"]),
    ],
    "gaps": [
        {
            "id": "gap_1",
            "job_id": "job_a",
            "step_name": "load",
            "table_id": "tbl_m",
            "column_id": column,
            "reason": "macro_unresolved",
            "context": context,
            "source_table_ids": [],
        }
        for column, context in (("col_g", "lost"), (None, "some columns"))
    ],
}


def _custom(node: dict) -> dict:
    return {
        p["property"]: p["value"] for p in node.get("customProperties", [])
    }


def _mart(tmp_path: Path) -> tuple[dict, dict]:
    write_contracts(_DOCUMENT, tmp_path)
    text = (tmp_path / "MART.SALES.yml").read_text()
    (table,) = yaml.safe_load(text)["schema"]
    return table, {p["name"]: p for p in table["properties"]}


def test_column_names_its_permanent_sources_and_every_hop(tmp_path: Path):
    _, columns = _mart(tmp_path)
    net = columns["NET"]
    assert net["transformSourceObjects"] == ["SRC.ORDERS.AMT"]
    assert "transformLogic" not in net
    first, second = _custom(net)["hops"]
    assert first == {
        "distance": 1,
        "source": "WORK.T.AMT",
        "target": "MART.SALES.NET",
        "expression": "o.amt * &rate",
        "sourceOnlyChooses": False,
        "job": "SALES_LOAD",
        "statementId": "st_2",
    }
    assert second["target"] == "WORK.T.AMT"
    assert second["sourceOnlyChooses"] is True


def test_table_holds_each_statement_once_with_its_context(tmp_path: Path):
    table, _ = _mart(tmp_path)
    statements = {s["id"]: s for s in _custom(table)["statements"]}
    # st_3 feeds no hop
    assert sorted(statements) == ["st_1", "st_2", "st_3"]
    assert statements["st_2"] == {
        "id": "st_2",
        "text": _TEXT.replace("{%", "{ %"),
        "textChanged": True,
        "queryAliases": [
            {"alias": "o", "table": "WORK.T", "resolvesTo": ["SRC.ORDERS"]}
        ],
        "macroValues": [{"name": "rate", "value": "0.9"}],
        "location": {"kind": "file", "start_line": 1, "end_line": 2},
    }
    assert "textChanged" not in statements["st_1"]


def test_missing_lineage_is_said(tmp_path: Path):
    table, columns = _mart(tmp_path)
    (unstated,) = _custom(columns["UNSTATED"])["lineageGaps"]
    assert unstated["reason"] == "no_statement"
    assert unstated["context"] == "No Statement: this step has no code"
    (lost,) = _custom(columns["LOST"])["lineageGaps"]
    assert lost["context"] == "lost"
    (whole,) = _custom(table)["lineageGaps"]
    assert whole["context"] == "some columns"
    assert "lineageGaps" not in _custom(columns["NET"])
