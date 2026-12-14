"""Invariants every provenance (and its OpenLineage events) must satisfy.

Pure checks over the `provenance.json` dict. The test suite runs them over
every provenance it builds; `sas-parse` runs them on its own output and
turns each violation into a Flag, never a crash. The checks are written
independently of the extractors so they can disagree with them.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from sas_lineage.flag_refs import column_ref, edge_ref, job_ref, table_ref
from sas_lineage.ids import flag_id
from sas_lineage.models import Flag, FlagReason

__all__ = [
    "Violation",
    "check_all",
    "check_openlineage",
    "check_provenance",
    "to_flags",
]

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SQL_WORDS = frozenset(
    """
    all and any as asc between by calculated case coalesce desc distinct
    else end exists from full group having in inner is join left like not
    null on or order outer right select then union when where with
    """.split()
)
# Columns DI's SCD2 loader adds to a target; no hop writes them.
_SCD2_COLUMNS = re.compile(
    r"CURRENT_IND|VALID_FROM_DTTM|VALID_TO_DTTM|[A-Z0-9_]+_VERSION_ID"
)


# Events cannot be built when ids dangle.
_STRUCTURAL = frozenset({"column_table_exists", "edge_columns_exist"})


@dataclass(frozen=True)
class Violation:
    """One broken invariant, pinned to the flag ref it is reported on."""

    invariant: str
    ref: str
    detail: str


def check_provenance(p: dict) -> list[Violation]:
    tables = {t["id"]: t for t in p["tables"]}
    columns = {c["id"]: c for c in p["columns"]}
    return [
        *_unique_flag_ids(p["flags"]),
        *_columns_have_tables(p["columns"], tables),
        *_edges_have_columns(p["lineage_chain"], columns),
        *_tables_are_named(p["tables"]),
        *_sources_are_known(p["lineage_chain"], columns, tables),
        *_hops_explain_a_missing_statement(p["lineage_chain"]),
    ]


def check_all(p: dict) -> list[Violation]:
    """Every invariant; events are built only from a consistent provenance."""
    found = check_provenance(p)
    if any(v.invariant in _STRUCTURAL for v in found):
        return found
    from sas_lineage.openlineage.events import build_job_events

    return found + check_openlineage(p, build_job_events(p))


def check_openlineage(p: dict, events: list[dict]) -> list[Violation]:
    """Each job's persistent stitched tables appear in its event."""
    tables = {t["id"]: t for t in p["tables"]}
    columns = {c["id"]: c for c in p["columns"]}
    by_job = {e["job"]["name"]: e for e in events}
    wanted: dict[str, tuple[set[str], set[str]]] = {}
    for hop in p["lineage_chain"]:
        ins, outs = wanted.setdefault(hop["job_id"], (set(), set()))
        for column_id, side in (
            (hop["source_column_id"], ins),
            (hop["mart_column_id"], outs),
        ):
            table = tables.get(columns.get(column_id, {}).get("table_id"))
            if table and _is_persistent(table):
                side.add(_dataset_name(table))
    found = []
    for job in p["jobs"]:
        event = by_job.get(job["name"], {})
        ins, outs = wanted.get(job["id"], (set(), set()))
        for side, names, label in (
            ("inputs", ins, "reads"),
            ("outputs", outs, "writes"),
        ):
            have = {d["name"] for d in event.get(side, [])}
            found += [
                Violation(
                    "event_has_stitched_tables",
                    job_ref(job["id"]),
                    f"job {label} {name} but its event {side} omit it",
                )
                for name in sorted(names - have)
            ]
    return found


def to_flags(violations: list[Violation]) -> list[Flag]:
    """One Flag per ref, as a flag id is (ref, reason)."""
    by_ref: dict[str, list[Violation]] = {}
    for v in violations:
        by_ref.setdefault(v.ref, []).append(v)
    return [
        Flag(
            ref_id=ref,
            reason=FlagReason.INVARIANT_VIOLATED,
            context="; ".join(f"{v.invariant}: {v.detail}" for v in group),
            snippet="",
        )
        for ref, group in by_ref.items()
    ]


def _is_persistent(table: dict) -> bool:
    """A flat file is no table edge, so FILE never reaches an event."""
    return not table["is_intermediate"] and table["libref"] != "FILE"


def _dataset_name(table: dict) -> str:
    return f"{table['libref']}.{table['name']}"


def _unique_flag_ids(flags: list[dict]) -> list[Violation]:
    ids = Counter(flag_id(f["ref_id"], _value(f["reason"])) for f in flags)
    return [
        Violation(
            "flag_ids_unique",
            f["ref_id"],
            f"{n} flags share the id of ({f['ref_id']}, "
            f"{_value(f['reason'])})",
        )
        for f in flags
        if (n := ids[flag_id(f["ref_id"], _value(f["reason"]))]) > 1
    ]


def _value(reason) -> str:
    return getattr(reason, "value", reason)


def _columns_have_tables(columns: list[dict], tables: dict) -> list[Violation]:
    return [
        Violation(
            "column_table_exists",
            column_ref(c["id"]),
            f"column {c['name']} belongs to unknown table {c['table_id']}",
        )
        for c in columns
        if c["table_id"] not in tables
    ]


def _edges_have_columns(chain: list[dict], columns: dict) -> list[Violation]:
    return [
        Violation(
            "edge_columns_exist",
            edge_ref(hop["hop_id"] or hop["id"]),
            f"{role} column {hop[key]} does not exist",
        )
        for hop in chain
        for role, key in (
            ("source", "source_column_id"),
            ("target", "mart_column_id"),
        )
        if hop[key] not in columns
    ]


def _unnamed(part: str, resolvable: bool = True) -> bool:
    """Empty, or a table name still holding a macro nothing resolved.

    A file path may keep its macro text: only a log can resolve it.
    """
    return not part.strip() or (resolvable and ("&" in part or "%" in part))


def _tables_are_named(tables: list[dict]) -> list[Violation]:
    return [
        Violation(
            "table_has_libref_and_name",
            table_ref(t["id"]),
            f"table has libref {t['libref']!r} and name {t['name']!r}",
        )
        for t in tables
        if _unnamed(t["libref"]) or _unnamed(t["name"], t["libref"] != "FILE")
    ]


def _sources_are_known(
    chain: list[dict], columns: dict, tables: dict
) -> list[Violation]:
    """A source column is a real identifier of a table that holds it.

    Where hops build the source table, its columns are exactly the ones
    they write (plus SCD2 housekeeping); a column read from it that no hop
    writes is a phantom.
    """
    written: dict[str, set[str]] = {}
    for hop in chain:
        target = columns.get(hop["mart_column_id"])
        if target:
            written.setdefault(target["table_id"], set()).add(
                target["name"].upper()
            )
    found = []
    for hop in chain:
        source = columns.get(hop["source_column_id"])
        if source is None or source["table_id"] not in tables:
            continue
        name = source["name"].upper()
        problem = None
        if not _IDENT.fullmatch(name) or name.lower() in _SQL_WORDS:
            problem = "is not a column name"
        elif (
            source["table_id"] in written
            and name not in written[source["table_id"]]
            and not _SCD2_COLUMNS.fullmatch(name)
        ):
            problem = "is written by no hop into its table"
        if problem:
            found.append(
                Violation(
                    "edge_source_is_known_column",
                    edge_ref(hop["hop_id"] or hop["id"]),
                    f"source column {source['name']} {problem}",
                )
            )
    return found


def _hops_explain_a_missing_statement(chain: list[dict]) -> list[Violation]:
    """Each hop has a Statement or a reason for none: exactly one, never
    an empty string."""
    return [
        Violation(
            "hop_has_statement_or_reason",
            edge_ref(hop["hop_id"] or hop["id"]),
            f"statement_id {hop['statement_id']!r} with "
            f"no_statement_reason {hop['no_statement_reason']!r}",
        )
        for hop in chain
        if bool(hop["statement_id"]) == bool(hop["no_statement_reason"])
        or "" in (hop["statement_id"], hop["no_statement_reason"])
    ]
