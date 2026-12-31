"""Read a flow inventory: which jobs belong to which flows."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from sas_lineage.flag_refs import job_ref
from sas_lineage.ids import flow_id as make_flow_id
from sas_lineage.ids import job_id
from sas_lineage.models import Flag, FlagReason, Flow, Frequency, Job
from sas_lineage.parser import freshness
from sas_lineage.parser.assembly import NOT_COMPARED, Assembly
from sas_lineage.parser.grid import GridError, read_delimited, read_xlsx
from sas_lineage.parser.metadata_run import (
    JobTables,
    join_flow,
    two_flow_flags,
)
from sas_lineage.parser.walker import JobPair, relative_path

FLOW_HEADER = "FlowName"
JOB_HEADER = "JobName"
TABLE_HEADER = "TableName"
USAGE_HEADER = "Usage"

_LIBREF = re.compile(r"[A-Za-z_]\w{0,7}")
_MEMBER = re.compile(r"[A-Za-z_]\w{0,31}")

_REQUIRED = (FLOW_HEADER, JOB_HEADER)


class FlowInventoryError(Exception):
    """The inventory file cannot be used.

    Raised when the file has the wrong type, is empty or lacks a required
    column; the run then writes no provenance.json.
    """


@dataclass
class FlowInventory:
    """The flow membership and table rows read from an inventory file.

    Holds what the run needs to join flows onto jobs and to compare the
    inventory's tables with the tables the code parses.
    """

    flow_names: list[str] = field(default_factory=list)
    flows_by_job: dict[str, list[str]] = field(default_factory=dict)
    job_names: dict[str, str] = field(default_factory=dict)
    tables_by_job: dict[str, JobTables] = field(default_factory=dict)
    skipped_rows: dict[str, list[tuple[str, str]]] = field(
        default_factory=dict
    )


def load_inventory(path: Path) -> FlowInventory:
    """Read an inventory export into flows, jobs and table rows.

    Rows without a flow or a job are skipped. A table that cannot be used is
    kept aside so it can be reported as a flag.

    Args:
        path: The .xlsx or .csv export of the inventory.

    Returns:
        The inventory as read.

    Raises:
        FlowInventoryError: The file type is not .xlsx or .csv, the grid
            cannot be read, or the file lacks a required column.
    """
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise FlowInventoryError(
            f"{path.name}: read the .xlsx or .csv export of the inventory"
            f", not {suffix or 'a file with no extension'}"
        )
    try:
        grid = read_xlsx(path) if suffix == ".xlsx" else read_delimited(path)
    except GridError as exc:
        raise FlowInventoryError(str(exc)) from exc
    rows = _as_rows(path, [cells for _, cells in grid])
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
    """Record one inventory row's table against its job, or skip it.

    A row whose table is not a usable libref.member pair, or whose usage is
    not input or output, is kept in the skipped rows with the reason.

    Args:
        inventory: The inventory being filled.
        ident: The job's id.
        row: The row, keyed by the header names.
    """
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


def _as_rows(path: Path, cells: list) -> list[dict[str, str]]:
    """Key each non-blank row of a grid by the header row.

    Args:
        path: The inventory file, named in errors.
        cells: The grid's rows; the first is the header.

    Returns:
        Each non-blank data row as a dict of header name to cell.

    Raises:
        FlowInventoryError: The grid is empty or lacks a required column.
    """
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


def add_flows(
    inventory: FlowInventory,
    assembly: Assembly,
    jobs: dict[str, Job],
    flows: list[Flow],
    pairs: list[JobPair],
    code_dir: Path | None,
) -> dict:
    """Merge the inventory's flow membership into each job.

    Args:
        inventory: The inventory as read.
        assembly: The Provenance under construction.
        jobs: The run's jobs by id; takes a job the inventory alone names.
        flows: The run's flows; takes the inventory's new ones.
        pairs: The jobs' code and log files.
        code_dir: The folder of the code; None where there is none.

    Returns:
        The inventory report: each flow's jobs, the jobs with no code and the
        code files in no flow.
    """
    joined: dict[str, list[str]] = {}
    for ident, named in inventory.flows_by_job.items():
        job = jobs.get(ident)
        if job is None:
            label, evidence = freshness.infer_from_name(
                inventory.job_names[ident]
            )
            job = Job(
                id=ident,
                name=inventory.job_names[ident],
                flow_id=None,
                frequency=Frequency(label) if label else None,
                frequency_evidence=evidence,
            )
            jobs[ident] = job
        job.flow_names = sorted({*job.flow_names, *named})
        job.flow_id = make_flow_id(job.flow_names[0])
        joined[ident] = job.flow_names
    known = {f.name for f in flows}
    flows.extend(
        Flow(make_flow_id(n), n)
        for n in sorted(inventory.flow_names)
        if n not in known
    )
    assembly.add_flags(two_flow_flags(joined))

    with_code = {job_id(p.name) for p in pairs}
    no_code = [i for i in inventory.flows_by_job if i not in with_code]
    return {
        "flows": {
            name: {
                "jobs": len(members),
                "with_code": len(members & with_code),
            }
            for name in sorted(inventory.flow_names)
            for members in [
                {
                    i
                    for i, joins in inventory.flows_by_job.items()
                    if name in joins
                }
            ]
        },
        "jobs_without_code": [inventory.job_names[i] for i in no_code],
        "code_files_in_no_flow": sorted(
            relative_path(p.code_path, code_dir)
            for p in pairs
            if job_id(p.name) not in inventory.flows_by_job
        ),
    }


def add_tables(
    inventory: FlowInventory,
    assembly: Assembly,
    jobs: Mapping[str, Job],
    pairs: list[JobPair],
) -> dict[str, JobTables]:
    """Fill jobs that have no code from the inventory's table rows.

    Args:
        inventory: The inventory as read.
        assembly: The Provenance under construction.
        jobs: The run's jobs by id, the inventory's among them.
        pairs: The jobs' code and log files.

    Returns:
        The rows of each job that has code, to compare with what is parsed.
    """
    with_code = {job_id(p.name) for p in pairs}
    listed: dict[str, JobTables] = {}
    for ident, rows in inventory.skipped_rows.items():
        for table, why in rows:
            assembly.add_flag(
                Flag(
                    ref_id=job_ref(ident),
                    reason=FlagReason.INVENTORY_ROW_SKIPPED,
                    context=f"inventory row {table!r} skipped: {why}",
                    snippet="",
                )
            )
    for ident in inventory.flows_by_job:
        if ident in with_code:
            listed[ident] = inventory.tables_by_job.get(ident, JobTables())
    for ident, tables in inventory.tables_by_job.items():
        if ident in with_code:
            continue
        job = jobs[ident]
        job.inputs |= {
            assembly.table_row(lib, name, ident, True).id
            for lib, name in tables.inputs
        }
        job.outputs |= {
            assembly.table_row(lib, name, ident, True).id
            for lib, name in tables.outputs
        }
    return listed


def _parsed_tables(assembly: Assembly) -> dict[str, JobTables]:
    """Each code job's tables, from its table edges and column hops.

    A parsed job does not set `job.inputs`/`job.outputs`, so they are read off
    what its statements produced. WORK tables are session scratch, and flat
    files are named by path in code but by object name in an inventory, so
    neither is compared.

    Args:
        assembly: The Provenance under construction.

    Returns:
        The tables by job id.
    """
    found: dict[str, JobTables] = {}

    def add(job_id: str, direction: str, table_id: str) -> None:
        """Count one table of a job, where it is compared.

        Args:
            job_id: The job.
            direction: "input" or "output".
            table_id: The table.
        """
        table = assembly.tables.get(table_id)
        if table is None or table.libref.upper() in NOT_COMPARED:
            return
        found.setdefault(job_id, JobTables()).add(
            direction, table.libref.upper(), table.name.upper()
        )

    for edge in assembly.table_lineage:
        add(edge.job_id, "input", edge.source_table_id)
        add(edge.job_id, "output", edge.target_table_id)
    for hop in assembly.hops:
        for direction, column_id in (
            ("input", hop.source_column_id),
            ("output", hop.mart_column_id),
        ):
            column = assembly.columns.get(column_id)
            if column is not None:
                add(hop.job_id, direction, column.table_id)
    return found


def diff_tables(
    assembly: Assembly,
    jobs: Mapping[str, Job],
    listed: Mapping[str, JobTables],
) -> dict:
    """Inventory rows against parsed tables, for jobs with code.

    Args:
        assembly: The Provenance under construction.
        jobs: The run's jobs by id.
        listed: What `add_tables` gave.

    Returns:
        The count of matches and what only one side has.
    """
    parsed = _parsed_tables(assembly)
    diff: dict = {"matches": 0, "inventory_only": [], "parser_only": []}

    def keys(tables: JobTables | None) -> set[tuple[str, str, str]]:
        """The rows of one job that are compared.

        Args:
            tables: Its tables; None for none.

        Returns:
            (direction, libref, name) of each.
        """
        if tables is None:
            return set()
        return {
            (d, *t)
            for d, side in (
                ("input", tables.inputs),
                ("output", tables.outputs),
            )
            for t in side
            if t[0] not in NOT_COMPARED
        }

    for ident in sorted(listed):
        rows = keys(listed[ident])
        seen = keys(parsed.get(ident))
        diff["matches"] += len(rows & seen)
        for side, only in (
            ("inventory_only", rows - seen),
            ("parser_only", seen - rows),
        ):
            diff[side].extend(
                f"{jobs[ident].name}: {d} {lib}.{name}"
                for d, lib, name in sorted(only)
            )
    return diff
