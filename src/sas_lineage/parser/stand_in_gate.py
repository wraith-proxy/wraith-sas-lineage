"""The one way out: nothing that holds a stand-in name is put out."""

from dataclasses import replace

from sas_lineage.flag_refs import parse_ref
from sas_lineage.models import Gap, Provenance
from sas_lineage.translator.stand_in import spelled, unknown_call


def without_stand_ins(found: Provenance) -> Provenance:
    """Returns found without names a macro function makes.

    Removing a table or column also removes what rests on it: its columns,
    lineage, table lineage, statement writes and aliases, gaps, and flags. Text
    that quotes a removed name is spelled out instead of dropped.

    Args:
        found: The provenance to clean. It is changed in place and returned.

    Returns:
        The same provenance object, with every macro-made name and what rests
        on it removed.
    """
    gone = {t.id for t in found.tables if unknown_call(f"{t.libref}.{t.name}")}
    gone |= {
        c.id
        for c in found.columns
        if c.table_id in gone or unknown_call(c.name)
    }
    found.tables = [t for t in found.tables if t.id not in gone]
    found.columns = [c for c in found.columns if c.id not in gone]
    found.lineage_chain = [
        replace(
            e,
            transformation_logic=spelled(e.transformation_logic),
            unmappable_reason=e.unmappable_reason
            and spelled(e.unmappable_reason),
        )
        for e in found.lineage_chain
        if not {e.mart_column_id, e.source_column_id} & gone
    ]
    found.table_lineage = [
        e
        for e in found.table_lineage
        if not {e.source_table_id, e.target_table_id} & gone
    ]
    for statement in found.statements:
        statement.writes = [t for t in statement.writes if t not in gone]
        statement.query_aliases = [
            a for a in statement.query_aliases if a["table_id"] not in gone
        ]
    found.gaps = spelled_gaps(found.gaps, gone)
    found.flags = [
        replace(f, context=spelled(f.context), snippet=spelled(f.snippet))
        for f in found.flags
        if parse_ref(f.ref_id).id not in gone
    ]
    return found


def spelled_gaps(gaps: list[Gap], gone: set[str]) -> list[Gap]:
    """Drops gaps on gone tables or columns, cleaning the rest.

    A gap on a removed table or column is no longer a trail the reader can
    follow, so it is dropped. Source table IDs that were removed are taken out
    of the gaps that remain.

    Args:
        gaps: The gaps to filter and clean.
        gone: IDs of the tables and columns that have been removed.

    Returns:
        The gaps that remain, with their context spelled out and removed source
        tables dropped.
    """
    return [
        replace(
            g,
            context=spelled(g.context),
            source_table_ids=[t for t in g.source_table_ids if t not in gone],
        )
        for g in gaps
        if not {g.table_id, g.column_id} & gone
    ]
