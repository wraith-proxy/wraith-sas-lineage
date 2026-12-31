"""The rows of the two sheets, from a provenance document.

The trails are `sas_lineage.trace`'s; this only names what is on them.
"""

from __future__ import annotations

import re
from typing import Any

from sas_lineage.trace import Tracer, Trail

HOP_HEADINGS = (
    "Final column",
    "Hop",
    "Source column",
    "Target column",
    "Job",
    "Transform",
    "Expression",
    "Statement",
    "Gap",
    "Reason",
    "Macro values",
    "Confirmed by a person",
    "Gap id",
    "Statement chain",
)
FINAL_HEADINGS = (
    "Final column",
    "Length",
    "Format",
    "Ultimate sources",
    "Source lengths",
    "Source formats",
    "Hops",
    "Gaps",
    "Fully traced",
    "Table kind",
)


# The words of the viewer's `gapText` (viewer-core.js).
NO_STATEMENT = {
    "log_origin": "this hop was found only in the run log",
    "macro_unresolved": "produced inside a macro, not yet resolved",
    "no_code": "this step has no code",
}


class UnknownName(ValueError):
    """A library, table or column asked for that the estate does not have."""


class Export:
    """One document, indexed once, and the rows of any of its columns."""

    def __init__(self, document: dict) -> None:
        """Indexes a lineage document for lookup by id.

        Args:
            document: The lineage document with tables, columns, jobs and
                statements.
        """
        self._tracer = Tracer(document)
        tables = {t["id"]: t for t in document["tables"]}
        self._tables = {
            i: f"{t['libref']}.{t['name']}" for i, t in tables.items()
        }
        self._columns = {
            c["id"]: f"{self._tables[c['table_id']]}.{c['name']}"
            for c in document["columns"]
        }
        self._table_of = {c["id"]: c["table_id"] for c in document["columns"]}
        self._stated = {c["id"]: c for c in document["columns"]}
        self._kept = {i for i, t in tables.items() if not t["is_intermediate"]}
        self._libraries = {i: t["libref"] for i, t in tables.items()}
        self._jobs = {j["id"]: j["name"] for j in document["jobs"]}
        self._kinds = _table_kinds(document, self._jobs)
        self._statements = {s["id"]: s for s in document["statements"]}

    def left_out(self) -> list[str]:
        """Lists written tables the default trace does not follow.

        Returns:
            Sorted names of the written tables that the default trace leaves
            out.
        """
        left = self._tracer.written_tables() - self._tracer.final_tables()
        return sorted(self._tables[t] for t in left)

    def finals(
        self, tables: tuple, columns: tuple, libraries: tuple
    ) -> list[str]:
        """Lists the column ids to report, as asked or by default.

        With nothing asked for, every column of the final tables and the last
        temporary tables is reported.

        Args:
            tables: Table names asked for, or empty.
            columns: Column names asked for, or empty.
            libraries: Library names asked for, or empty.

        Returns:
            Column ids sorted by their full names.
        """
        if tables or columns or libraries:
            found = set()
            for library in libraries:
                found |= self._named(library, self._libraries)
            for table in tables:
                found |= self._named(table, self._tables)
            wanted = {c for c, t in self._table_of.items() if t in found}
            for column in columns:
                wanted |= self._named(column, self._columns)
        else:
            final = self._tracer.final_tables()
            final |= self._tracer.last_working_tables()
            wanted = {c for c, t in self._table_of.items() if t in final}
        return sorted(wanted, key=lambda c: (self._columns[c], c))

    @staticmethod
    def _named(name: str, names: dict) -> set:
        """Finds the ids whose name matches, ignoring case.

        Args:
            name: The name to look up, matched without regard to case.
            names: Map of ids to names to search.

        Returns:
            The set of matching ids.

        Raises:
            UnknownName: No id has a name that matches.
        """
        found = {i for i in names if names[i].upper() == name.upper()}
        if not found:
            raise UnknownName(name)
        return found

    def _final(self, column: str) -> str:
        """Gives a final column's name, noting any Column family.

        A Column family is said to be one, since its other names are not known.

        Args:
            column: The column id.

        Returns:
            The qualified name, with a note when the column is a Column family.
        """
        family = self._stated[column].get("family")
        said = " (Column family: other names not known)" if family else ""
        return self._columns[column] + said

    def hop_rows(self, column: str, trail: Trail) -> list[tuple]:
        """Builds one report row per hop and per Gap.

        Rows run nearest first, each led by the final column's name.

        Args:
            column: The final column id the trail is for.
            trail: The trail traced back from that column.

        Returns:
            Report rows, each led by the final column's name.
        """
        rows = []
        unstated = set()
        for hop in trail.hops:
            row = hop.row
            statement = self._statements.get(row["statement_id"])
            gap = reason = ""
            if statement is None:
                unstated.add((hop.target_column_id, row["job_id"]))
                gap = no_statement(row["no_statement_reason"])
                reason = "no_statement"
            source = hop.source_column_id
            rows.append(
                (
                    hop.distance,
                    self._columns[source],
                    self._columns[hop.target_column_id],
                    self._jobs[row["job_id"]],
                    row["transform_type"] or row["step_name"],
                    self._resolved(
                        row["transformation_logic"], statement, source
                    ),
                    self._resolved(statement["text"], statement, source)
                    if statement
                    else "",
                    gap,
                    reason,
                    _macro_values(statement),
                    "yes" if _by_person(row) else "",
                    "",
                    _chain(row),
                )
            )
        for on_trail in trail.gaps:
            gap = on_trail.gap
            broken = (gap["column_id"], gap["job_id"])
            # Already said on the hop's own row.
            if gap["reason"] == "no_statement" and broken in unstated:
                continue
            rows.append(self._gap_row(on_trail.distance, gap))
        for step in trail.table_hops:
            rows.append(
                (
                    step.distance,
                    self._tables[step.source_table_id],
                    self._tables[step.target_table_id],
                    "",
                    "",
                    "",
                    "",
                    "Past a Gap only the tables are known",
                    "",
                    "",
                    "",
                    "",
                    "",
                )
            )
        name = self._final(column)
        return [(name, *row) for row in sorted(rows)]

    def _gap_row(self, distance: int, gap: dict) -> tuple:
        """Builds a report row for a Gap, with its tables.

        Args:
            distance: Hops from the final column to the Gap.
            gap: The Gap record from the trail.

        Returns:
            One report row for the Gap.
        """
        sources = sorted(self._tables[t] for t in gap["source_table_ids"])
        target = self._columns.get(gap["column_id"])
        return (
            distance,
            "\n".join(sources),
            target or self._tables[gap["table_id"]],
            self._jobs[gap["job_id"]],
            gap["step_name"],
            "",
            "",
            gap["context"],
            gap["reason"],
            "",
            "",
            gap["id"],
            "",
        )

    def final_row(self, column: str, trail: Trail) -> tuple:
        # Each source with its column id; a table has none.
        """Builds the summary row for one final column.

        Args:
            column: The final column id.
            trail: The trail traced back from that column.

        Returns:
            The summary row for the column, with its sources and Gaps.
        """
        sources = sorted(
            [(self._columns[c], c) for c in trail.source_column_ids]
            + [(self._tables[t], "") for t in trail.source_table_ids]
            + [
                (f"{self._columns[c]} (made by the code{_said(c, trail)})", c)
                for c in trail.generated_column_ids
            ]
        )
        if trail.end_unknown:
            sources.append(("unknown", ""))
        gaps = sorted(
            {f"{g.gap['reason']}: {g.gap['context']}" for g in trail.gaps}
        )
        stated = self._stated[column]
        return (
            self._final(column),
            stated.get("length", ""),
            stated.get("format", ""),
            "\n".join(name for name, _ in sources),
            self._beside(sources, "length"),
            self._beside(sources, "format"),
            len(trail.hops) + len(trail.table_hops),
            "\n".join(gaps),
            "yes" if trail.complete else "no",
            self._kinds.get(self._table_of[column], ""),
        )

    def _beside(self, sources: list, fact: str) -> str:
        """Lists a fact of each source, one line per source.

        The lines run beside the Ultimate sources column, so a source with no
        such fact gets an empty line.

        Args:
            sources: The (name, column id) pairs of the sources.
            fact: The stated column attribute to read, such as length or
                format.

        Returns:
            The lines joined by newlines, or an empty string when no source has
            the fact.
        """
        stated = [
            str(self._stated.get(c, {}).get(fact, "")) for _, c in sources
        ]
        return "\n".join(stated) if any(stated) else ""

    def sheets(
        self, tables: tuple, columns: tuple, libraries: tuple
    ) -> tuple[list, list]:
        """Builds the hop and final rows for the report sheets.

        Args:
            tables: Table names asked for, or empty.
            columns: Column names asked for, or empty.
            libraries: Library names asked for, or empty.

        Returns:
            The hop rows and the final rows, as two lists.
        """
        hops, finals = [], []
        asked = self.finals(tables, columns, libraries)
        for column in asked:
            trail = self._tracer.trail(column)
            hops += self.hop_rows(column, trail)
            finals.append(self.final_row(column, trail))
        for gap in self._tracer.open_gaps(asked):
            name = f"{self._tables[gap['table_id']]} (other columns)"
            hops.append((name, *self._gap_row(1, gap)))
            said = f"{gap['reason']}: {gap['context']}"
            kind = self._kinds.get(gap["table_id"], "")
            finals.append(
                (name, "", "", "unknown", "", "", 0, said, "no", kind)
            )
        return hops, finals

    def _resolved(self, text: str, statement: dict | None, source: str) -> str:
        """Replaces alias.column with table.column in SQL text.

        Follows the viewer's resolveExpression rule in viewer-core.js.

        Args:
            text: The SAS text to resolve.
            statement: The statement the text belongs to, or None.
            source: The source column id the hop reads.

        Returns:
            The text with each alias.column given its table name.
        """
        if statement is None:
            return text
        aliases = {a["alias"].lower(): a for a in statement["query_aliases"]}

        def table_column(found: re.Match) -> str:
            """Names an alias.column match with its table.

            Args:
                found: The regex match of an alias and a column name.

            Returns:
                The matched text, with the table name in place of the alias.
            """
            alias = aliases.get(found[1].lower())
            if alias is None:
                return found[0]
            table = self._tables[alias["table_id"]]
            if alias["table_id"] not in self._kept:
                behind = alias["resolves_to"]
                read = self._tables[self._table_of[source]]
                if len(behind) == 1:
                    table = self._tables[behind[0]]
                elif behind and self._table_of[source] in self._kept:
                    table = read
            return f"{table}.{found[2]}"

        # ASCII, as `\w` is in the viewer.
        return re.sub(r"\b(\w+)\.(\w+)", table_column, text, flags=re.ASCII)


def _table_kinds(document: dict, jobs: dict) -> dict[str, str]:
    """Labels temporary and exported tables with their jobs.

    Two jobs may each have a temporary table of the same name, so each one is
    tagged with the jobs that use it.

    Args:
        document: The lineage document holding tables, columns, jobs and
            lineage edges.
        jobs: Job names keyed by job id.

    Returns:
        Map of table id to its label, such as temporary with job names, or
        exported.
    """
    users: dict[str, set[str]] = {}
    table_of = {c["id"]: c["table_id"] for c in document["columns"]}
    for row in document["lineage_chain"]:
        for column in (row["source_column_id"], row["mart_column_id"]):
            users.setdefault(table_of[column], set()).add(row["job_id"])
    for job in document["jobs"]:
        for table in (*job.get("inputs", ()), *job.get("outputs", ())):
            users.setdefault(table, set()).add(job["id"])
    for edge in document["table_lineage"]:
        for end in ("source_table_id", "target_table_id"):
            users.setdefault(edge[end], set()).add(edge["job_id"])
    kinds = {}
    for table in document["tables"]:
        if table["is_intermediate"]:
            names = sorted(jobs[j] for j in users.get(table["id"], ()))
            said = f" ({', '.join(names)})" if names else ""
            kinds[table["id"]] = "temporary" + said
        if table.get("is_exported"):
            said = kinds.get(table["id"])
            kinds[table["id"]] = f"{said}, exported" if said else "exported"
    return kinds


def _by_person(row: dict) -> bool:
    """Tells whether a person confirmed the row.

    Args:
        row: A hop or gap row with its evidence and any confirmations.

    Returns:
        True when a person confirmed the row.
    """
    said = [row.get("evidence"), *row.get("confirmed_by", ())]
    return "person_confirmed" in said


def _said(column: str, trail: Trail) -> str:
    """Suffix noting a column was confirmed by a person.

    Args:
        column: The column id to check.
        trail: The trail whose confirmed column ids are read.

    Returns:
        The suffix when a person confirmed the column, otherwise an empty
        string.
    """
    by_person = column in trail.confirmed_column_ids
    return ", confirmed by a person" if by_person else ""


def _chain(row: dict[str, Any]) -> str:
    """The cell that says a hop's Statement chain.

    Args:
        row: A hop as the provenance has it.

    Returns:
        One SAS statement per line with its lines, and its file where that
        is given; "" where the hop has no chain.
    """
    said = []
    for link in row.get("statement_chain", []):
        at = link["location"]
        first, last = at["start_line"], at["end_line"]
        lines = f"line {first}" if first == last else f"lines {first}-{last}"
        path = f"{at['path']}, " if at.get("path") else ""
        said.append(f"{path}{lines}: {link['text']}")
    return "\n".join(said)


def _macro_values(statement: dict | None) -> str:
    """Macro value lines for a statement, as the viewer shows.

    Matches the viewer's aliasLines in viewer-core.js.

    Args:
        statement: The statement with its macro values, or None.

    Returns:
        One line per macro value as &name = value, joined by newlines.
    """
    found = (statement or {}).get("macro_values", ())
    return "\n".join(f"&{m['name']} = {m['value']}" for m in found)


def no_statement(reason: str | None) -> str:
    """Explains in words why a hop has no Statement.

    Args:
        reason: The reason code recorded for the hop, or None.

    Returns:
        The reason in words, or No Statement alone when no reason is given.
    """
    if not reason:
        return "No Statement"
    words = NO_STATEMENT.get(reason, reason.replace("_", " "))
    return f"No Statement: {words}"
