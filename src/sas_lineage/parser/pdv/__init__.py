"""One DATA step followed as SAS runs it, for column lineage.

`follow` is the whole interface: ADR 0009 says what it may settle.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sas_lineage.parser.pdv.compile import compile_step
from sas_lineage.parser.pdv.run import KEPT, run
from sas_lineage.translator.refused import (
    Refused,
    for_columns,
    lineage_reading,
)
from sas_lineage.translator.steps import Statement


@dataclass(frozen=True, order=True)
class Source:
    """A column of a table, named by its library, table and column.

    The library and table are the ones the step reads or writes, and the
    column is the name it has in that table.
    """

    library: str
    table: str
    column: str


@dataclass(frozen=True)
class Column:
    """One column that a DATA step writes, with the sources it is made from.

    `copy` is true where every value is one of a source, unchanged.
    `gap` says why there may be a source that is not listed. `choosing`
    are the sources that only choose the value: a condition or a loop
    bound reads them. `by_row` is true where the value depends on the order
    of the rows, `either` lists the groups of tables of which the rows
    decide the one that gives a value this is made from.
    """

    name: str
    sources: tuple[Source, ...]
    statements: tuple[Statement, ...]
    copy: bool
    gap: str = ""
    choosing: frozenset[Source] = frozenset()
    by_row: bool = False
    either: tuple[tuple[str, ...], ...] = ()
    # statements that only decide whether it is set
    deciding: tuple[Statement, ...] = ()


@dataclass(frozen=True)
class Table:
    """One table that a DATA step writes, with the columns it holds.

    `complete` is false where a table that was read may hold columns the
    step does not name. `rows` is false where no run of the step writes
    one. `inputs_listed` is false where the columns of a table that was read
    are neither known nor given by its `keep=`. `only_retained` names what
    is a column of the table only if an input holds it.
    """

    library: str
    name: str
    columns: tuple[Column, ...]
    complete: bool
    rows: bool = True
    inputs_listed: bool = True
    only_retained: tuple[str, ...] = ()
    # an input may hold more columns that start so, and the step changes them
    open_prefixes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Unknown:
    """A statement of a DATA step that cannot be followed.

    `why` is the reason, in words that name what the step does.
    """

    statement: Statement
    why: str


ColumnsOf = Callable[[str, str], "Sequence[str] | None"]


def follow(
    statements: Sequence[Statement],
    columns_of: ColumnsOf,
    input_from: tuple[str, str] | dict[int, tuple[str, str]] | None = None,
    members: Callable[[str, str], list[str] | None] | None = None,
    proven: Callable[[str, str], set[str]] | None = None,
) -> list[Table] | Unknown:
    """Follow one DATA step as SAS runs it, and list the tables it writes.

    The tables one DATA step writes, or the statement that cannot be
    followed. `statements` run from `data` to `run`, macro code worked out.
    INPUT reads from `input_from`, typed-in rows or a file. `members` gives
    the tables of a library with one prefix, or None where not certain.
    `proven` gives the columns a table with unlisted ones surely has.

    Args:
        statements: The statements of the step, from `data` to `run`,
            with the macro code worked out.
        columns_of: Gives the columns of a library and table in order, or
            None where they are not known.
        input_from: The (library, table) that INPUT reads, or a mapping
            from each INFILE statement's index to the table it reads, or
            None where the step has no INPUT.
        members: Gives the tables of a library with one prefix, or None
            where that is not certain.
        proven: Gives the columns that a table with unlisted columns
            surely holds.

    Returns:
        The tables the step writes, or an Unknown naming the statement
        that cannot be followed.
    """
    at = [statements[0]]
    try:
        with lineage_reading(True), for_columns():
            step = compile_step(
                statements, columns_of, at, input_from, members, proven
            )
            written = run(step, at)
            listed = all(read.known for read in step.reads)
            prefixes = step.open_prefixes
    except Refused as why:
        return Unknown(at[0], str(why))
    except RecursionError:
        return Unknown(at[0], "the step is nested too deeply")
    return [
        Table(
            table.library,
            table.name,
            tuple(
                Column(
                    name,
                    tuple(sorted(Source(*s) for s in value.sources)),
                    tuple(sorted(value.statements, key=lambda s: s.index)),
                    bool(value.copy),
                    gap,
                    frozenset(
                        Source(*s) for s in value.sources - value.direct
                    ),
                    KEPT in value.rows,
                    tuple(sorted(value.rows - {KEPT})),
                    tuple(sorted(value.deciding, key=lambda s: s.index)),
                )
                for name, value, gap in columns
            ),
            complete,
            rows,
            listed,
            loose,
            prefixes,
        )
        for table, columns, complete, rows, loose in written
    ]
