"""The logic behind a contract's table, said by name.

Its reader may not have `provenance.json`, so no id stands for a table or a
column.

The trails are `sas_lineage.trace`'s, over the whole document: the hops
through temporary tables are part of the logic.
"""

from __future__ import annotations

from sas_lineage.trace import Tracer, Trail
from sas_lineage.trace_export.rows import no_statement

_NOTHING_KNOWN = {"reason": "no_statement", "context": "No Statement"}


class ContractLineage:
    """One document, indexed once; asked per column and per table."""

    def __init__(self, document: dict) -> None:
        """Loads a lineage contract document into a tracer.

        A contract is written from less than a trail needs, and the marks a
        sparse document leaves out say nothing, so defaults are filled in.

        Args:
            document: Lineage contract as a dict; a missing section counts as
                empty.
        """
        document = {
            key: document.get(key, [])
            for key in (
                "tables",
                "columns",
                "jobs",
                "table_lineage",
                "lineage_chain",
                "statements",
                "gaps",
            )
        }
        # A contract is written from less than a trail needs: the marks a
        # sparse document leaves out say nothing.
        document["tables"] = [
            {"is_intermediate": False, **t} for t in document["tables"]
        ]
        document["lineage_chain"] = [
            {"hop_id": str(n), "fed_by": [], "transformation_logic": ""} | row
            for n, row in enumerate(document["lineage_chain"])
        ]
        self._tracer = Tracer(document)
        self._written = self._tracer.written_tables()
        self._tables = {
            t["id"]: f"{t['libref']}.{t['name']}" for t in document["tables"]
        }
        self._working = {
            t["id"] for t in document["tables"] if t["is_intermediate"]
        }
        self._table_of = {c["id"]: c["table_id"] for c in document["columns"]}
        self._columns = {
            c["id"]: f"{self._tables[c['table_id']]}.{c['name']}"
            for c in document["columns"]
        }
        self._jobs = {j["id"]: j["name"] for j in document["jobs"]}
        self._statements = document["statements"]
        self._gaps = document["gaps"]

    def column(self, column_id: str) -> tuple[list, list, list]:
        """Traces where a column comes from and what is missing.

        Args:
            column_id: Identifier of the column to trace.

        Returns:
            Source columns outside working tables, sorted; hops nearest first;
            and the missing links on the trail.
        """
        trail = self._tracer.trail(column_id)
        sources = sorted(
            self._columns[c]
            for c in trail.source_column_ids
            if self._table_of[c] not in self._working
        )
        return sources, self._hops(trail), self._missing(trail)

    def table(self, table_id: str, column_ids: list) -> tuple[list, list]:
        """Lists the Statements and table-level Gaps for a table.

        A Statement that feeds no hop is still included when it writes the
        table, since it chooses or removes rows.

        Args:
            table_id: Identifier of the table.
            column_ids: Identifiers of the columns whose trails are gathered.

        Returns:
            A pair of the Statements behind the table and the Gaps that have no
            column.
        """
        tables, stated = {table_id}, set()
        for column_id in column_ids:
            trail = self._tracer.trail(column_id)
            for hop in trail.hops:
                stated.add(hop.row.get("statement_id"))
                tables.add(self._table_of[hop.source_column_id])
                tables.add(self._table_of[hop.target_column_id])
            for step in trail.table_hops:
                tables.update((step.source_table_id, step.target_table_id))
        statements = [
            self._statement(s)
            for s in self._statements
            if s["id"] in stated or tables.intersection(s.get("writes", ()))
        ]
        gaps = [
            self._gap(g)
            for g in self._gaps
            if g["column_id"] is None and g["table_id"] == table_id
        ]
        return statements, gaps

    def _hops(self, trail: Trail) -> list[dict]:
        """Lists a trail's hops and table steps, nearest first.

        Past a Gap only the tables are known, so those steps carry table names
        alone.

        Args:
            trail: Trail whose hops are listed.

        Returns:
            Hop and table-step dicts sorted by distance.
        """
        hops = [
            {
                "distance": hop.distance,
                "source": self._columns[hop.source_column_id],
                "target": self._columns[hop.target_column_id],
                "expression": hop.row["transformation_logic"],
                "sourceOnlyChooses": hop.row.get("choosing", False),
                "job": self._jobs[hop.row["job_id"]],
                "statementId": hop.row.get("statement_id"),
            }
            for hop in trail.hops
        ]
        # Past a Gap only the tables are known.
        hops += [
            {
                "distance": step.distance,
                "source": self._tables[step.source_table_id],
                "target": self._tables[step.target_table_id],
            }
            for step in trail.table_hops
        ]
        return sorted(hops, key=lambda h: h["distance"])

    def _missing(self, trail: Trail) -> list[dict]:
        """Lists what is missing from a trail.

        A hop with no Statement is reported as missing, and a Gap already
        covered by such a hop is not repeated. A written column with no trail
        at all gets a placeholder, so the reader can tell that nothing was
        known.

        Args:
            trail: Trail whose missing links are listed.

        Returns:
            Missing-link dicts, or the placeholder when nothing about the
            column is known.
        """
        unstated = {
            (hop.target_column_id, hop.row["job_id"]): {
                "distance": hop.distance,
                "target": self._columns[hop.target_column_id],
                "reason": "no_statement",
                "context": no_statement(hop.row.get("no_statement_reason")),
                "job": self._jobs[hop.row["job_id"]],
            }
            for hop in trail.hops
            if hop.row.get("statement_id") is None
        }
        gaps = [
            {"distance": on.distance, **self._gap(on.gap)}
            for on in trail.gaps
            if on.gap["reason"] != "no_statement"
            or (on.gap["column_id"], on.gap["job_id"]) not in unstated
        ]
        missing = gaps + list(unstated.values())
        unwritten = self._table_of[trail.column_id] not in self._written
        if missing or trail.hops or trail.generated_column_ids or unwritten:
            return missing
        return [_NOTHING_KNOWN]

    def _gap(self, gap: dict) -> dict:
        """Renders a Gap with readable table and job names.

        Args:
            gap: Gap record to render.

        Returns:
            The Gap's target, reason, context and job, plus sourceTables when
            the Gap names any.
        """
        column = gap["column_id"]
        said = {
            "target": self._columns.get(column)
            or self._tables[gap["table_id"]],
            "reason": gap["reason"],
            "context": gap["context"],
            "job": self._jobs[gap["job_id"]],
        }
        if sources := gap["source_table_ids"]:
            said["sourceTables"] = sorted(self._tables[t] for t in sources)
        return said

    def _statement(self, statement: dict) -> dict:
        """Renders a Statement with readable table names.

        Args:
            statement: Statement record to render.

        Returns:
            The Statement's id, text, query aliases, macro values and location.
        """
        aliases = [
            {
                "alias": a["alias"],
                "table": self._tables[a["table_id"]],
                "resolvesTo": [self._tables[t] for t in a["resolves_to"]],
            }
            for a in statement.get("query_aliases", ())
        ]
        return {
            "id": statement["id"],
            "text": statement["text"],
            "queryAliases": aliases,
            "macroValues": statement.get("macro_values", []),
            "location": statement["location"],
        }
