"""What a reader may ask of the program it is reading."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

from sqlglot import exp

from sas_lineage.translator import refused
from sas_lineage.translator.columns import (
    needed,
    source_tables,
)
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import (
    Flag,
    Result,
    Statement,
    Step,
    Stub,
    TableRef,
    Untranslated,
    library_of,
)
from sas_lineage.translator.tables import Scan, read_first, scan

Outside = Callable[[str, str], tuple[str, ...] | None]


class Context:
    """Tracks which step last wrote each table, so reads see that version.

    A read is bound to the version of the table that existed at that point of
    the program.

    `for_lineage` asks a reader to read a step it refuses once more, only
    for its columns (`refused.for_columns`).
    """

    def __init__(
        self,
        for_lineage: bool = False,
        outside: Outside | None = None,
    ) -> None:
        """Starts an empty program reader, optionally for lineage.

        The outside lookup supplies a table's columns from the columns export
        when the program has not written that table.

        Args:
            for_lineage: whether the reader is building lineage.
            outside: lookup returning a library table's columns from the
                columns export, or None; no lookup is given by default.
        """
        self.for_lineage = for_lineage
        # the columns the columns export lists for a table
        self.outside = outside or (lambda library, name: None)
        self._latest: dict[tuple[str, str], Step | Stub] = {}
        self._orders: dict[int, tuple[tuple[str, bool], ...]] = {}
        # every statement of the program
        self.statements: tuple[Statement, ...] = ()
        # code before the block being read may have made a table that no
        # step lists, so no table is certain to be missing
        self.unseen = False
        # the blocks after the one being read
        self.later: Sequence[Block] = ()
        # (library, tables left out) of each copy whose tables are not
        # listed: it may write any other table of that library
        self.copied: set[tuple[str, frozenset[str]]] = set()
        # (library, table, column) of each name a rename in place took away
        self.renamed_away: set[tuple[str, str, str]] = set()

    def make_step(
        self,
        target: exp.Table,
        tree: exp.Select,
        statements: tuple[Statement, ...],
    ) -> Step:
        """Builds the step that writes one table from one SELECT.

        Also records the step as the latest writer of its table.

        Args:
            target: the table the step writes.
            tree: the SELECT that makes the step's rows.
            statements: the SAS statements the step is made from.

        Returns:
            the step that writes the table.
        """
        return self.make_steps([(target, tree)], statements)[0]

    def make_steps(
        self,
        made: list[tuple[exp.Table, exp.Select]],
        statements: tuple[Statement, ...],
    ) -> list[Step]:
        """Builds one step per written table, all reads bound first.

        Every read is bound before any step is registered, so a table both read
        and written by the same statements is read as it was.

        Args:
            made: pairs of target table and SELECT, one for each table the
                statements write.
            statements: the SAS statements the steps come from.

        Returns:
            one step for each pair, in the same order.
        """
        steps = [self._step(t, tree, statements) for t, tree in made]
        for step in steps:
            self._latest[(step.output.library, step.output.name)] = step
        return steps

    def _step(
        self,
        target: exp.Table,
        tree: exp.Select,
        statements: tuple[Statement, ...],
    ) -> Step:
        """Builds a step from a SELECT, its target and its inputs.

        Each table the SELECT reads is bound to the latest step that wrote it.
        Repeated reads of one table are merged, and a read of a table with
        neither known columns nor a writer is flagged.

        Args:
            target: the table the step writes.
            tree: the SELECT that makes the step's rows.
            statements: the SAS statements the step is made from.

        Returns:
            the step, carrying any flags raised on its reads.
        """
        output = TableRef(
            library_of(target.db), target.name.lower(), target.name
        )
        tables = source_tables(tree)
        inputs: dict[tuple[str, str], TableRef] = {}
        flags: list[Flag] = []
        for table in tables:
            key = (library_of(table.db), table.name.lower())
            columns, text = needed(tree, table, len(tables))
            before = inputs.get(key)
            written = table.name
            if before is not None:
                written = before.written
                columns = _union(before.columns, columns)
                text = before.text_columns | text
            inputs[key] = TableRef(
                *key,
                written=written,
                writer=self._latest.get(key),
                columns=columns,
                text_columns=text,
            )
        for ref in inputs.values():
            if ref.columns is None and ref.writer is None:
                flags.append(
                    Flag(
                        "all-columns",
                        f"reads every column of {ref.label}; staging "
                        "trims the text ones at build time",
                    )
                )
        return Step(
            output, tuple(inputs.values()), tree, statements, tuple(flags)
        )

    def record_order(
        self, step: Step, order: tuple[tuple[str, bool], ...]
    ) -> None:
        """Remembers the sort order a step left its table in.

        A later nodupkey uses this order to settle which row it keeps.

        Args:
            step: the step that wrote the table.
            order: the columns the table is sorted by, as (column, descending)
                pairs.
        """
        self._orders[id(step)] = order

    def order_of(
        self, library: str, name: str
    ) -> tuple[tuple[str, bool], ...] | None:
        """Sort order the last writer of a table left it in, or None.

        Args:
            library: the library of the table.
            name: the table's name.

        Returns:
            the (column, descending) pairs in sort order, or None if the last
            writer did not sort it.
        """
        latest = self._latest.get((library, name))
        return self._orders.get(id(latest)) if latest else None

    def writer_of(self, library: str, name: str) -> Step | Stub | None:
        """The step or stub that last wrote a table, or None.

        Only writes made earlier in this program count.

        Args:
            library: the library of the table.
            name: the table's name.

        Returns:
            the last writer in this program, or None if it has not written the
            table.
        """
        return self._latest.get((library, name))

    def columns_of(
        self, library: str, name: str, *, export: bool = True
    ) -> tuple[str, ...] | None:
        """Column names of a table as the program last left it.

        A table the program has not written gets the columns export's names
        instead, unless export is False.

        Args:
            library: the library of the table.
            name: the table's name.
            export: whether to fall back to the columns export for a table this
                program has not written.

        Returns:
            the column names, or None when they are not known.
        """
        latest = self._latest.get((library, name))
        if latest is None:
            return self.outside(library, name) if export else None
        if not isinstance(latest, Step):
            return None
        return step_columns(latest)

    def written_in(self, library: str) -> list[str]:
        """Tables this program has written in a library so far.

        Args:
            library: the library to look in.

        Returns:
            the names of the tables written there, as a list.
        """
        return [name for found, name in self._latest if found == library]

    def read_later(self, library: str) -> list[str]:
        """Tables of a library that later blocks read before writing.

        Reads only the blocks after the one being read.

        Args:
            library: the library whose tables are wanted.

        Returns:
            the names of those tables, as a list.
        """
        statements = [s for block in self.later for s in block.statements]
        return read_first(statements, library)

    def stubbed(
        self,
        statements: tuple[Statement, ...],
        reason: str,
        found: Scan | None = None,
    ) -> Result:
        """Stubs for the tables that untranslatable statements write.

        A written name that holds a macro variable is listed as untranslated
        with its text, and so are the statements when they write no table at
        all. Later reads of the stubbed tables bind to these stubs.

        Args:
            statements: the SAS statements that could not be translated.
            reason: why the statements could not be translated.
            found: a scan of the statements already made, if the caller has
                one.

        Returns:
            a Result holding the stubs as steps, and any untranslated entries.
        """
        found = found or scan(statements)
        stubs = self._stubs(statements, reason, found)
        why = [
            f"table name {u.text} depends on {u.macro}"
            for u in found.unknown_writes
        ] or ([] if stubs else [reason])
        return Result(
            steps=list(stubs),
            untranslated=[Untranslated(statements, w) for w in why],
        )

    def _stubs(
        self, statements: tuple[Statement, ...], reason: str, found: Scan
    ) -> list[Stub]:
        """Makes a Stub for each written table and tracks it as latest.

        For a lineage run, when the statements are a %IF around a sort that
        keeps every column, the table's latest writer is left unchanged so
        later readers look past the sort. sas-dbt never does this, since the
        rows depend on it.

        Args:
            statements: the SAS statements that could not be translated.
            reason: why the statements could not be translated.
            found: the scan of the statements.

        Returns:
            the stubs, one for each table found written.
        """
        inputs = tuple(
            TableRef(
                library,
                name,
                written,
                self._latest.get((library, name)),
            )
            for library, name, written in found.reads
        )
        outputs = [TableRef(*table) for table in found.writes]
        stubs = [
            Stub(
                output,
                inputs,
                reason,
                statements,
                tuple(o for o in outputs if o is not output),
                unknown_reads=tuple(found.unknown_reads),
            )
            for output in outputs
        ]
        # A later reader of the columns looks past a sort that may or may
        # not run; `sas-dbt` must not, since the rows depend on it.
        passed = (
            refused.for_lineage()
            and reason.startswith("%if")
            and _keeps_columns(statements)
        )
        for stub in stubs:
            if not passed:
                key = (stub.output.library, stub.output.name)
                self._latest[key] = stub
        return stubs


def _keeps_columns(statements: tuple[Statement, ...]) -> bool:
    """Whether a sort in place keeps every column of its table.

    A BY and a WHERE choose and order rows, and so do the _ROWS_ONLY options.

    Args:
        statements: the sort statement first, then any BY, WHERE or RUN
            statements.

    Returns:
        True for a sort in place that leaves every column, else False.
    """
    head, *rest = (s.text.strip().lower() for s in statements)
    if any("&" in text or "%" in text for text in (head, *rest)):
        return False
    options = re.sub(r"\s*=\s*", "=", head.rstrip("; ")).split()
    if options[:2] != ["proc", "sort"]:
        return False
    data = [o for o in options[2:] if o.startswith("data=")]
    return (
        len(data) == 1
        and "(" not in data[0]
        and all(o in _ROWS_ONLY or o in data for o in options[2:])
        and all(re.match(r"(by|where|run)\b", text) for text in rest)
    )


_ROWS_ONLY = frozenset(
    "nodupkey noduprecs nodup noduprec noduplicate noduplicates noequals "
    "equals force threads nothreads tagsort presorted".split()
)


def _union(a: tuple | None, b: tuple | None) -> tuple | None:
    """Joins two column tuples, or None if either is unknown.

    Args:
        a: the first column tuple, or None when its columns are unknown.
        b: the second column tuple, or None when its columns are unknown.

    Returns:
        the columns of a followed by those of b, with repeats dropped, or None.
    """
    if a is None or b is None:
        return None
    return tuple(dict.fromkeys(a + b))


def step_columns(step: Step) -> tuple[str, ...] | None:
    """Columns a step writes, or None if a star read is unknown.

    Args:
        step: the step whose written columns are wanted.

    Returns:
        the column names in order, or None when a `*` reads a table whose
        columns are not known.
    """
    return _names(step.tree, step.inputs)


def _names(
    select: exp.Select, inputs: tuple[TableRef, ...]
) -> tuple[str, ...] | None:
    """Column names a SELECT writes, with stars expanded.

    Args:
        select: the SELECT whose output columns are listed.
        inputs: the tables the enclosing step reads, each with the step that
            wrote it.

    Returns:
        the output column names in order, or None when a star's source is not
        known.
    """
    names: list[str] = []
    for item in select.expressions:
        starred = isinstance(item, exp.Star)
        if not starred and not (
            isinstance(item, exp.Column) and isinstance(item.this, exp.Star)
        ):
            names.append(item.alias_or_name)
            continue
        base = _source(select, inputs)
        if base is None:
            return None
        gone = {c.name.lower() for c in item.args.get("except_") or []}
        renamed = {
            r.this.name.lower(): r.alias for r in item.args.get("rename") or []
        }
        names += [
            renamed.get(c.lower(), c) for c in base if c.lower() not in gone
        ]
    return tuple(names)


def _source(
    select: exp.Select, inputs: tuple[TableRef, ...]
) -> tuple[str, ...] | None:
    """Columns of the single table a SELECT reads, or None.

    None when the SELECT has joins or no FROM, when its source is neither a
    table nor a subquery, or when that table has no step that wrote it.

    Args:
        select: the SELECT whose source is read.
        inputs: the tables the enclosing step reads, each with the step that
            wrote it.

    Returns:
        the columns the source provides in order, or None if they are not
        known.
    """
    start = select.args.get("from_") or select.args.get("from")
    if start is None or select.args.get("joins"):
        return None
    source = start.this
    if isinstance(source, exp.Subquery) and isinstance(
        source.this, exp.Select
    ):
        return _names(source.this, inputs)
    if not isinstance(source, exp.Table):
        return None
    for ref in inputs:
        if (ref.library, ref.name) == (
            library_of(source.db),
            source.name.lower(),
        ):
            writer = ref.writer
            return step_columns(writer) if isinstance(writer, Step) else None
    return None
