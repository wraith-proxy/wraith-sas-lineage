"""Read a flow inventory: which jobs belong to which flows."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from sas_lineage.ids import job_id
from sas_lineage.parser.metadata_run import JobTables, join_flow

FLOW_HEADER = "FlowName"
JOB_HEADER = "JobName"
TABLE_HEADER = "TableName"
USAGE_HEADER = "Usage"

_LIBREF = re.compile(r"[A-Za-z_]\w{0,7}")
_MEMBER = re.compile(r"[A-Za-z_]\w{0,31}")

_REQUIRED = (FLOW_HEADER, JOB_HEADER)


class FlowInventoryError(Exception):
    """The inventory file cannot be used; no provenance.json is written."""


@dataclass
class FlowInventory:
    flow_names: list[str] = field(default_factory=list)
    flows_by_job: dict[str, list[str]] = field(default_factory=dict)
    job_names: dict[str, str] = field(default_factory=dict)
    tables_by_job: dict[str, JobTables] = field(default_factory=dict)
    skipped_rows: dict[str, list[tuple[str, str]]] = field(
        default_factory=dict
    )


def load_inventory(path: Path) -> FlowInventory:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        rows = _read_csv(path)
    elif suffix == ".xlsx":
        rows = _read_xlsx(path)
    else:
        raise FlowInventoryError(
            f"{path.name}: read the .xlsx or .csv export of the inventory"
            f", not {suffix or 'a file with no extension'}"
        )
    inventory = FlowInventory()
    for row in rows:
        flow, job = row[FLOW_HEADER], row[JOB_HEADER]
        if not flow or not job:
            continue
        ident = job_id(job)
        inventory.job_names.setdefault(ident, job)
        join_flow(
            inventory.flows_by_job.setdefault(ident, []),
            inventory.flow_names,
            flow,
        )
        _add_table_row(inventory, ident, row)
    return inventory


def _add_table_row(inventory: FlowInventory, ident: str, row: dict) -> None:
    table = row.get(TABLE_HEADER, "")
    if not table:
        return
    usage = row.get(USAGE_HEADER, "")
    libref, dot, name = table.partition(".")
    directions = [d.strip().lower() for d in usage.split("&")]
    if not dot:
        why = "no libref"
    elif not (_LIBREF.fullmatch(libref) and _MEMBER.fullmatch(name)):
        why = "not a SAS name"
    elif not all(d in ("input", "output") for d in directions):
        why = f"unknown usage {usage!r}"
    else:
        tables = inventory.tables_by_job.setdefault(ident, JobTables())
        for direction in directions:
            tables.add(direction, libref.upper(), name.upper())
        return
    inventory.skipped_rows.setdefault(ident, []).append((table, why))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        return _as_rows(path, list(reader))


def _read_xlsx(path: Path) -> list[dict[str, str]]:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book.worksheets[0]
        return _as_rows(path, list(sheet.iter_rows(values_only=True)))
    finally:
        book.close()


def _as_rows(path: Path, grid: list) -> list[dict[str, str]]:
    cells = [["" if c is None else str(c).strip() for c in r] for r in grid]
    if not cells:
        raise FlowInventoryError(f"{path.name} is empty")
    header = cells[0]
    missing = [h for h in _REQUIRED if h not in header]
    if missing:
        raise FlowInventoryError(
            f"{path.name} has no {', '.join(missing)} column"
        )
    return [
        dict(zip(header, row, strict=False)) for row in cells[1:] if any(row)
    ]
