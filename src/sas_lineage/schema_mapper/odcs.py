"""ODCS contract generator: one contract per data product (table at layer).

Emits best-effort contracts even for flagged/incomplete columns. Flags are
carried into the contract so the UI and humans can see them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import yaml

from sas_lineage.flag_refs import job_ref, parse_ref
from sas_lineage.models import Kind
from sas_lineage.schema_mapper.lineage import ContractLineage
from sas_lineage.schema_mapper.servers import Server, Servers
from sas_lineage.temporary import permanent_only

# Kind -> ODCS logicalType. A column with no kind gets none, and says why in
# `unknownType`. A physicalType only for a library whose server is given: a
# reader would cast to it as written.
_LOGICAL_TYPES: dict[Kind, str] = {
    Kind.TEXT: "string",
    Kind.NUMBER: "number",
    Kind.DATE: "date",
    Kind.DATETIME: "timestamp",
    Kind.TIME: "time",
}
# By SAS type, when there is no kind. CHAR always has one.
_NO_KIND = {
    "NUM": "numeric in SAS, may be a number, date or datetime",
    "UNKNOWN": "the source gives no type",
}

# The first character of `{{`, `{%` or `{#`, which a reader that feeds dbt
# refuses anywhere in a contract: dbt would render it.
_JINJA_OPENER = re.compile(r"\{(?=[{%#])")


@dataclass(frozen=True)
class TableScope:
    """What writes one table: its jobs and its edge ids.

    Jobs: (id -> flow id). Edge ids: (id -> writing job id). Routes job, step,
    flow and edge Flags.
    """

    jobs: dict[str, str | None] = field(default_factory=dict)
    edges: dict[str, str] = field(default_factory=dict)


def table_scopes(data: dict) -> dict[str, TableScope]:
    """Maps each written table to the jobs that write it.

    The first job in a scope owns the table, so the order is the order of
    trust: column lineage, then table lineage, then the jobs' outputs.

    Args:
        data: The provenance document, as a dict, to scan for writes.

    Returns:
        The scope of each written table, keyed by table id.
    """
    col_to_table = {c["id"]: c["table_id"] for c in data.get("columns", [])}
    flow_of = {j["id"]: j.get("flow_id") for j in data.get("jobs", [])}
    scopes: dict[str, TableScope] = {}
    for hop in data.get("lineage_chain", []):
        tid = col_to_table.get(hop["mart_column_id"])
        if tid is None:
            continue
        scope = scopes.setdefault(tid, TableScope())
        scope.jobs[hop["job_id"]] = flow_of.get(hop["job_id"])
        scope.edges[hop["hop_id"]] = hop["job_id"]
    writes = [
        (edge["target_table_id"], edge["job_id"])
        for edge in data.get("table_lineage", [])
    ] + [
        (tid, job["id"])
        for job in data.get("jobs", [])
        for tid in job.get("outputs", [])
    ]
    for tid, jid in writes:
        scope = scopes.setdefault(tid, TableScope())
        scope.jobs.setdefault(jid, flow_of.get(jid))
    return scopes


def route_flag(
    flag: dict, table_id: str, column_ids: set[str], scope: TableScope
) -> dict | None:
    """Places a flag on one table's contract, or drops it.

    Job-keyed flags carry a `jobRef`.

    Args:
        flag: A flag record whose ref_id says what it is about.
        table_id: Id of the table whose contract is being built.
        column_ids: Ids of the columns of that table.
        scope: The jobs and edges that write that table.

    Returns:
        The flag, with a jobRef when it is keyed by a job, or None when it
        belongs to another table.
    """
    ref = parse_ref(flag["ref_id"])
    if ref.kind == "table" and ref.id == table_id:
        return flag
    if ref.kind == "column" and ref.id in column_ids:
        return flag
    owner: str | None = None
    if ref.kind == "job" and ref.id in scope.jobs:
        owner = ref.id
    elif ref.step is not None and ref.step.job_id in scope.jobs:
        owner = ref.step.job_id
    elif ref.kind == "flow":
        in_flow = sorted(j for j, f in scope.jobs.items() if f == ref.id)
        owner = in_flow[0] if in_flow else None
    elif ref.kind == "edge":
        owner = scope.edges.get(ref.id)
    if owner is None:
        return None
    return {**flag, "jobRef": job_ref(owner)}


class Written(NamedTuple):
    """The contracts written, and what of the input none of them carries."""

    paths: list[Path]
    unplaced_flags: list[dict]
    unplaced_rules: list[dict]
    # Libraries with a contract that the servers file gave no server
    unserved: list[str]


def write_contracts(
    data: dict, output_dir: Path, servers: Servers | None = None
) -> Written:
    """Writes an ODCS contract YAML for each table.

    Uses ODCS v3.2.0. A rule with a column goes on that column, whichever job
    it names; one without goes on every table its job writes.

    Args:
        data: The provenance document, as a dict.
        output_dir: Directory the contract files are written into.
        servers: Server definitions by libref, or None to omit servers.

    Returns:
        The paths written, plus the flags, rules and librefs that were not
        placed.
    """
    lineage = ContractLineage(data)
    data = permanent_only(data)
    columns_of: dict[str, list[dict]] = {}
    for col in data.get("columns", []):
        columns_of.setdefault(col["table_id"], []).append(col)
    jobs = {j["id"]: j for j in data.get("jobs", [])}
    rules = data.get("quality_rules", [])
    column_rules: dict[str, list[dict]] = {}
    job_rules: dict[str, list[dict]] = {}
    for rule in rules:
        if column_id := rule.get("applies_to_column_id"):
            column_rules.setdefault(column_id, []).append(rule)
        else:
            job_rules.setdefault(rule["job_id"], []).append(rule)
    flags = data.get("flags", [])
    scopes = table_scopes(data)

    paths: list[Path] = []
    # A flag's place depends on its ref_id alone. Rule ids can repeat.
    placed_refs: set[str] = set()
    placed_rules: set[int] = set()
    unserved: set[str] = set()
    for table in data.get("tables", []):
        # WORK tables die with the session: no data product to contract.
        # A flat file read by INFILE is a source, not a table to contract.
        if table.get("is_intermediate") or table["libref"] == "FILE":
            continue
        columns = columns_of.get(table["id"], [])
        # The row of a name that never settles is only a target for its Gap.
        if not columns and "*" in table["libref"] + table["name"]:
            continue
        scope = scopes.get(table["id"], TableScope())
        routed = _routed_flags(flags, table["id"], columns, scope)
        on_table = [r for j in scope.jobs for r in job_rules.get(j, [])]
        on_column = {c["id"]: column_rules.get(c["id"], []) for c in columns}
        # The first job in the scope owns the table.
        job = jobs.get(next(iter(scope.jobs), None), {})
        server = servers.of(table["libref"]) if servers else None
        if servers and not server:
            unserved.add(table["libref"])
        contract = _contract(
            table, columns, job, routed, on_table, on_column, server, lineage
        )
        paths.append(_write(contract, output_dir))
        placed_refs.update(f["ref_id"] for f in routed)
        for placed in (on_table, *on_column.values()):
            placed_rules.update(map(id, placed))

    return Written(
        paths,
        [f for f in flags if f["ref_id"] not in placed_refs],
        [r for r in rules if id(r) not in placed_rules],
        sorted(unserved),
    )


def _contract(
    table: dict,
    columns: list[dict],
    job: dict,
    flags: list[dict],
    table_rules: list[dict],
    column_rules: dict[str, list[dict]],
    server: Server | None,
    lineage: ContractLineage,
) -> dict:
    # A column's own flags sit on the column, every other one on the table.
    """Builds the ODCS contract dict for one table.

    A column's own flags sit on the column, every other one on the table.

    Args:
        table: The table record, with its libref and name.
        columns: The columns of the table.
        job: The job that owns the table; empty when no job writes it.
        flags: Flags routed to this table.
        table_rules: Quality rules that go on the table.
        column_rules: Quality rules keyed by column id.
        server: The server the table is served from, or None.
        lineage: Lineage reader used for statements, hops and gaps.

    Returns:
        The contract as a dict, with empty fields dropped.
    """
    column_flags: dict[str, list[dict]] = {}
    table_flags: list[dict] = []
    for flag in flags:
        ref = parse_ref(flag["ref_id"])
        if ref.kind == "column":
            column_flags.setdefault(ref.id, []).append(flag)
        else:
            table_flags.append(flag)

    statements, table_gaps = lineage.table(
        table["id"], [c["id"] for c in columns]
    )
    physical = f"{table['libref']}.{table['name']}"
    schema_object = _present(
        {
            "name": table["name"],
            "physicalName": physical,
            "physicalType": "table",
            "dataGranularityDescription": _granularity(table),
            "description": table.get("description"),
            "properties": [
                _property(
                    c,
                    column_flags.get(c["id"], []),
                    column_rules[c["id"]],
                    server.physical_types if server else {},
                    lineage.column(c["id"]),
                )
                for c in columns
                if not c.get("family")
            ],
            "quality": [_quality_check(r) for r in table_rules],
            "customProperties": _custom_properties(
                {
                    "layer": table["layer"],
                    "sasEngine": table["engine"],
                    "descriptionEvidence": table.get("description_evidence"),
                    "grainColumns": table.get("grain"),
                    "grainEvidence": table.get("grain_evidence"),
                    "lineageFlags": table_flags,
                    "statements": [_marked(s) for s in statements],
                    "lineageGaps": table_gaps,
                    "columnFamilies": [
                        _family(c, column_flags.get(c["id"], []), lineage)
                        for c in columns
                        if c.get("family")
                    ],
                    "inferredFrequency": _inferred_frequency(job),
                }
            ),
        }
    )
    return _present(
        {
            "apiVersion": "v3.2.0",
            "kind": "DataContract",
            "id": table["id"],
            # Two libraries can hold a table of one name, and a reader
            # names its files after the contract.
            "name": physical,
            "version": "0.0.1",
            "status": "draft",
            "domain": job.get("domain"),
            "team": _present({"name": job.get("owner")}),
            "servers": [server.entry] if server else None,
            "schema": [schema_object],
        }
    )


def _family(col: dict, flags: list[dict], lineage: ContractLineage) -> dict:
    """Builds the ODCS entry for a column family.

    The names the rows decide: ODCS has no property for them.

    Args:
        col: The column family, with its naming, prefix and suffix.
        flags: Flags attached to this column.
        lineage: Lineage reader used for the column's sources, hops and gaps.

    Returns:
        The family entry as a dict, with empty fields dropped.
    """
    sources, hops, gaps = lineage.column(col["id"])
    return _present(
        {
            "name": col["name"],
            "namingColumns": col["family"]["naming"],
            "prefix": col["family"]["prefix"],
            "suffix": col["family"]["suffix"],
            "transformSourceObjects": sources,
            "hops": hops,
            "lineageGaps": gaps,
            "lineageFlags": flags,
        }
    )


def _granularity(table: dict) -> str | None:
    """Describes a table's grain as one sentence.

    Args:
        table: The table record, with its optional grain columns.

    Returns:
        A sentence naming the grain columns, or None when the table has no
        grain.
    """
    columns = table.get("grain")
    return f"One row per {', '.join(columns)}." if columns else None


def _write(contract: dict, output_dir: Path) -> Path:
    """Writes a contract to a YAML file and returns its path.

    The file is named by the upper-cased physical two-level name, because layer
    is not identity and a dot cannot occur in a SAS name, so the name is unique
    per table.

    Args:
        contract: The contract dict to write.
        output_dir: Directory to write into, created when missing.

    Returns:
        The path of the file written.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    # The physical two-level name, upper-cased like the table id: layer is
    # not identity (two RAW-layer libraries can both hold CUSTOMERS), and
    # `.` cannot occur in a SAS name, so the name is unique per table.
    out_path = output_dir / f"{contract['name'].upper()}.yml"
    out_path.write_text(
        yaml.dump(_no_jinja(contract), sort_keys=False, allow_unicode=True)
    )
    return out_path


def _marked(statement: dict) -> dict:
    """Marks a statement when the Jinja escape changes its text.

    Says so where `_no_jinja` will change the Statement's facts.

    Args:
        statement: A statement record from the lineage.

    Returns:
        The statement, with textChanged set when its text would change.
    """
    if _no_jinja(statement) == statement:
        return statement
    return {**statement, "textChanged": True}


def _no_jinja(node: object) -> object:
    """Spaces out Jinja openers in every string of a value.

    Raw SAS such as `amt{%eval(&i+1)}` reaches a contract in a flag's snippet.

    Args:
        node: Any nested dicts, lists and strings to rewrite.

    Returns:
        A copy of node with a space after each Jinja opener; other values
        unchanged.
    """
    if isinstance(node, dict):
        return {key: _no_jinja(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_no_jinja(item) for item in node]
    if isinstance(node, str):
        return _JINJA_OPENER.sub("{ ", node)
    return node


def _present(fields: dict) -> dict:
    """Drops empty fields, since ODCS takes no nulls.

    Args:
        fields: The field names and values of one object.

    Returns:
        A new dict with the fields that are None, empty text, or empty
        collections left out.
    """
    return {k: v for k, v in fields.items() if v not in (None, "", [], {})}


def _custom_properties(values: dict) -> list[dict]:
    """Turns named values into ODCS custom property entries.

    One entry per name: a reader may keep only the last of a repeat.

    Args:
        values: Property names mapped to their values.

    Returns:
        A list of property and value entries, with empty values left out.
    """
    return [
        {"property": name, "value": value}
        for name, value in _present(values).items()
    ]


def _inferred_frequency(job: dict) -> dict:
    """Gives the job's inferred run frequency as a hint.

    A guess, so a hint only: never a service level.

    Args:
        job: The job record, with an optional frequency and its evidence.

    Returns:
        The frequency and its evidence, or an empty dict when there is no
        frequency.
    """
    if not job.get("frequency"):
        return {}
    return {
        "frequency": job["frequency"],
        "evidence": job.get("frequency_evidence", []),
    }


def _property(
    col: dict,
    flags: list[dict],
    rules: list[dict],
    physical_types: dict[Kind, str],
    lineage: tuple[list, list, list],
) -> dict:
    """Builds the ODCS property for one column.

    Max length is an upper bound, since SAS counts bytes. Required is set only
    when the column is not nullable; nullable is the parser's default, not a
    thing SAS said.

    Args:
        col: The column record.
        flags: Flags attached to this column.
        rules: Quality rules attached to this column.
        physical_types: Map from Kind to the physical type name the server
            uses.
        lineage: The column's sources, hops and gaps, as a tuple.

    Returns:
        The property as a dict, with empty fields dropped.
    """
    sources, hops, gaps = lineage
    kind = col.get("kind")
    why_none = None if kind else _NO_KIND.get(col["data_type"])
    sas_type = col["data_type"] if col["data_type"] != "UNKNOWN" else None
    # SAS counts bytes, so this is an upper bound on characters.
    max_length = col.get("length") if kind == Kind.TEXT else None
    return _present(
        {
            "name": col["name"],
            "description": col.get("label"),
            "logicalType": _LOGICAL_TYPES.get(kind),
            "logicalTypeOptions": _present({"maxLength": max_length}),
            "physicalType": physical_types.get(kind),
            # True is the parser's default, not a thing SAS said.
            "required": None if col["nullable"] else True,
            "primaryKey": True if col.get("primary_key_position") else None,
            "primaryKeyPosition": col.get("primary_key_position"),
            "quality": [_quality_check(r) for r in rules],
            "transformSourceObjects": sources,
            "customProperties": _custom_properties(
                {
                    "sasType": sas_type,
                    "sasFormat": col.get("format"),
                    "kindEvidence": col.get("kind_evidence"),
                    "labelEvidence": col.get("label_evidence"),
                    "unknownType": why_none,
                    "lineageFlags": flags,
                    "hops": hops,
                    "lineageGaps": gaps,
                }
            ),
        }
    )


def _quality_check(rule: dict) -> dict:
    """Turns a quality rule into an ODCS quality check.

    Args:
        rule: A quality rule record with a name and a definition.

    Returns:
        The check as a dict, with empty fields dropped.
    """
    return _present(
        {
            "name": rule["rule_name"],
            "type": "text",
            "description": rule["rule_definition"],
        }
    )


def _routed_flags(
    flags: list[dict],
    table_id: str,
    columns: list[dict],
    scope: TableScope,
) -> list[dict]:
    """Keeps the flags that belong on one table's contract.

    Args:
        flags: All flags of the document.
        table_id: Id of the table being built.
        columns: The columns of that table.
        scope: The jobs and edges that write that table.

    Returns:
        The flags that route to this table, with jobRef set where needed.
    """
    column_ids = {c["id"] for c in columns}
    routed = (route_flag(f, table_id, column_ids, scope) for f in flags)
    return [f for f in routed if f is not None]
