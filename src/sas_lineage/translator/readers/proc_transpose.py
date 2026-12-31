"""PROC TRANSPOSE, wide to long, from SAS's pages for it.

See
https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000063662.htm.
Also see the pages for its statements, Results and Example 4.

What is read: `by` groups with one row each and a `var` that names the
columns. SAS then writes "one observation for each variable that it
transposes" in each group ("BY Statement": PROC TRANSPOSE does not
transpose BY groups), the variables in the order the `var` statement names
them (Example 4), and:

- the BY variables, copied; then `_NAME_` "whose values are the names of
  the variables that are transposed" (`name=` renames it, "Default: _NAME_");
  then `COL1`, since "the maximum number of observations in any BY group"
  is one. `prefix=` gives `prefix1` instead ("PREFIX= ... the names of the
  variables are VAR1, VAR2"). Any other variable of the input is dropped
  without a `copy` statement.
- a missing value is kept: Example 4 shows `Eagle Lake 02JUN95 Length4 .`.
- a BY group that holds more than one row would write `COL2` and more, so
  the rows of a group must be one: the step does not run unless that is so.
  When the table was made by a `nodupkey` sort on the same key (or part of
  it) it is; otherwise a `unique_by` test is generated on the model it
  reads, or on its staging view, and a working table that is not a model yet
  becomes one so it can carry the test. A failing test stops what reads it.

A Stub: no `by` (the columns would be named by the number of rows), an `id`,
`copy`, `idlabel` or `let` option, `suffix=`, `delimiter=`, a range or
`_numeric_` in `var`, no `var` (SAS takes "all numeric variables"),
`notsorted`, a `name=`, `label=` or `prefix=` that clashes with a BY
variable ("the output data set does not contain a variable whose values are
the names or labels"), and a table that is a Stub.

Flagged, since the code cannot show it: `_LABEL_` ("a character variable
whose values are the variable labels ... if any of the variables ... have
labels") is a column of SAS's table only when a variable has a label; if
any transposed variable is text, "all transposed variables will be
character variables"; `_NAME_` holds the name as the data set spells it,
and this writes it as the `var` statement does; and an input variable
called `_NAME_` would, without `prefix=`, give the names of the new
variables.
"""

from __future__ import annotations

from typing import Any

from sqlglot import exp

from sas_lineage.translator import (
    dataset_options,
    proc_parts,
    transpose_columns,
)
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS, DataSet
from sas_lineage.translator.proc_parts import Proc
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result, Step, Stub

UNSEEN = (
    "SAS adds a _LABEL_ column when any transposed variable has a label, "
    "which the code does not show; if any of them is text, all the values "
    "become text; and _NAME_ is written as the var statement spells the "
    "variable, which SAS takes from the data set"
)
NAME_IN_INPUT = (
    "the columns of the table are not known; if it has a variable called "
    "_NAME_, SAS names the new variables from its values"
)


NAMES_ITSELF = (
    "the table has a variable _NAME_, so SAS names the new variables from "
    "its values"
)


def read(block: Block, ctx: Context) -> Result | None:
    """Reads a proc transpose block as lineage steps.

    Lineage mode tries the column-family forms first. A refusal becomes a Stub
    that states its reason, so the gap stays visible.

    Args:
        block: The statement block to read.
        ctx: The translation context for the run.

    Returns:
        The steps or a stub result, or None when the block is not a proc
        transpose.
    """
    if block.kind != "proc transpose":
        return None
    try:
        if ctx.for_lineage:
            if step := transpose_columns.step(block, ctx):
                return Result(steps=[step])
            if step := transpose_columns.family(block, ctx):
                return Result(steps=[step])
        return _transpose(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _transpose(block: Block, ctx: Context) -> Result:
    """Builds the long-form table a proc transpose makes.

    Refuses any transpose whose output columns cannot be known from the code.

    Args:
        block: The proc transpose statement block.
        ctx: The translation context for the run.

    Returns:
        A result holding the one step that writes the output table.

    Raises:
        Refused: When the output columns cannot be known from the code, the
            input is a Stub, or a name clash with _NAME_ makes the output
            unsafe to read.
    """
    proc = proc_parts.parse_proc(block)
    name, prefix = _header(proc)
    source = dataset_options.parse(proc.option("data") or "")
    out = dataset_options.parse(proc.option("out") or "", prefixes=True)
    proc_parts.unhandled(proc, {"by", "var"}, "proc transpose")
    by = _by(proc)
    variables = _variables(proc)
    value = f"{prefix}1" if prefix else "COL1"
    _clashes(by, variables, name, value)
    source.check([*by, *variables])
    brought = [new for _, new in source.rename] + list(source.keep or ())
    if ctx.for_lineage and "_name_" in {n.lower() for n in brought}:
        raise Refused(NAMES_ITSELF)
    columns = source.known_columns() or ctx.columns_of(
        source.library, source.name
    )
    flags = [Flag("transpose-unseen", UNSEEN)]
    held_name = "_name_" in {c.lower() for c in columns or ()}
    dropped = "_name_" in {c.lower() for c in source.drop}
    # an input that may hold _NAME_ leaves the value column unsettled
    unnamed = ctx.for_lineage and (
        held_name or columns is None and not dropped
    )
    if not prefix:
        if columns is None:
            flags.append(Flag("transpose-name-column", NAME_IN_INPUT))
        elif held_name:
            raise Refused(NAMES_ITSELF)
    writer = ctx.writer_of(source.library, source.name)
    if isinstance(writer, Stub):
        raise Refused(
            f"reads {source.text}, a Stub, so the groups cannot be tested"
        )
    proven = _proven(writer, source, by)
    tree = out.shape(
        _long(source, by, variables, name, None if unnamed else value)
    )
    step = ctx.make_step(out.table, tree, block.statements)
    step.flags = (*step.flags, *flags)
    if not proven:
        step.unique_in = _test(step, writer, source, by)
    return Result(steps=[step])


def _header(proc: Proc) -> tuple[str, str]:
    """Checks proc transpose options and returns name and prefix.

    Args:
        proc: The parsed proc transpose statement.

    Returns:
        The name of the new column and the prefix for its names, with a default
        name when none is given.

    Raises:
        Refused: A required option is missing or empty, or the label is blank.
        UnknownOption: An option of proc transpose is not translated.
    """
    name, prefix = "_NAME_", ""
    for key, value in proc.options:
        if key in {"data", "out"}:
            if not value:
                raise Refused(f"proc transpose has no {key}=")
        elif key == "name":
            name = value or ""
        elif key == "prefix":
            prefix = value or ""
        elif key == "label":
            if not (value or "").strip():
                raise Refused("label= with no name")
        else:
            raise UnknownOption(
                f"the option {key} of proc transpose is not translated"
            )
    if not proc.option("data"):
        raise Refused(
            "proc transpose has no data=, so it reads the last table made"
        )
    if not proc.option("out"):
        raise Refused(
            "proc transpose has no out=, so it writes a table named DATAn"
        )
    return name, prefix


def _by(proc: Proc) -> list[str]:
    """Gets the by variables of a proc transpose.

    Args:
        proc: The parsed proc transpose statement.

    Returns:
        The by variables in order, without the descending keyword.

    Raises:
        Refused: There is no single by statement, or it is notsorted.
    """
    parts = proc.all("by")
    if len(parts) != 1:
        raise Refused(
            "proc transpose with no by statement: the new columns would "
            "be named by the number of rows, which the data decides"
        )
    words = parts[0].body.split()
    if any(w.lower() == "notsorted" for w in words):
        raise Refused("notsorted in the by statement of proc transpose")
    return proc_parts.names(
        " ".join(w for w in words if w.lower() != "descending"), "by"
    )


def _variables(proc: Proc) -> list[str]:
    """Gets the var names a proc transpose reads values from.

    Args:
        proc: The parsed proc transpose statement.

    Returns:
        The names listed in all var statements, in order.

    Raises:
        Refused: There is no var statement, so the values are not named.
    """
    parts = proc.all("var")
    if not parts:
        raise Refused(
            "proc transpose with no var statement takes every numeric "
            "variable, which the code does not list"
        )
    return [n for p in parts for n in proc_parts.names(p.body, "var")]


def _clashes(
    by: list[str], variables: list[str], name: str, value: str
) -> None:
    """Refuses clashing names in a proc transpose.

    SAS would drop or merge a column when two of these names collide.

    Args:
        by: The by variables of the transpose.
        variables: The var variables of the transpose.
        name: The name of the column that holds the var names.
        value: The name of the column that holds the values.

    Raises:
        Refused: A var is also a by variable, a new column is also a by
            variable, or the two new columns share a name.
    """
    taken = {b.lower() for b in by}
    if taken & {v.lower() for v in variables}:
        raise Refused("a by variable is also in the var statement")
    for new in (name, value):
        if new.lower() in taken:
            raise Refused(
                f"{new} is also a by variable, and SAS then leaves the "
                "variable out of its table"
            )
    if name.lower() == value.lower():
        raise Refused(f"{name} names two columns")


def _proven(
    writer: Step | Stub | None, source: DataSet, by: list[str]
) -> bool:
    """Tells whether the source is already one row per group.

    True when the table was made by a nodupkey sort on some of the group
    columns, so each group has one row. Renamed inputs and writers that are not
    steps never count.

    Args:
        writer: The step or stub that wrote the source table, or None.
        source: The source table the transpose reads.
        by: The by variables of the transpose.

    Returns:
        True when each by group has one row in the source.
    """
    if not isinstance(writer, Step) or not writer.key or source.rename:
        return False
    return {k.lower() for k in writer.key} <= {b.lower() for b in by}


def _long(
    source: DataSet,
    by: list[str],
    variables: list[str],
    name: str,
    value: str | None,
) -> exp.Select:
    """Builds the long-form select that stacks var columns.

    Each var becomes one branch of the stacked rows. The value column is left
    out when its name is not known.

    Args:
        source: The source table the transpose reads.
        by: The by variables of the transpose.
        variables: The var variables of the transpose.
        name: The name of the column that holds the var names.
        value: The name of the column that holds the values, or None when it is
            not known.

    Returns:
        The select that stacks each variable into the output rows.
    """
    relation = source.relation(list(dict.fromkeys([*by, *variables])))
    branches = []
    for variable in variables:
        items = [exp.column(b, table=ALIAS) for b in by]
        items.append(exp.alias_(exp.Literal.string(variable), name))
        if value:
            column = exp.column(variable, table=ALIAS)
            items.append(exp.alias_(column, value))
        branches.append(exp.select(*items).from_(relation.copy()))
    union = branches[0]
    for branch in branches[1:]:
        union = exp.Union(this=union, expression=branch, distinct=False)
    if len(branches) == 1:
        return union
    names = [*by, name, *([value] if value else [])]
    return exp.select(*[exp.column(n, table="long") for n in names]).from_(
        exp.Subquery(
            this=union, alias=exp.TableAlias(this=exp.to_identifier("long"))
        )
    )


def _test(
    step: Step, writer: Step | Stub | None, source: DataSet, by: list[str]
) -> tuple[tuple[Any, tuple[str, ...]], ...]:
    """Gives the table to test and the columns to check.

    The table to test and the columns that must be unique in it, as the table
    itself names them. When the writer is a step, it is kept as a model for the
    test.

    Args:
        step: The step that reads the source table.
        writer: The step or stub that wrote the source table, or None.
        source: The source table the transpose reads.
        by: The by variables of the transpose.

    Returns:
        The read of the source table and its by columns under the names that
        table uses.
    """
    read = next(
        r
        for r in step.inputs
        if (r.library, r.name) == (source.library, source.name)
    )
    if isinstance(writer, Step):
        proc_parts.keep_as_model(writer)
    old = {new.lower(): o for o, new in source.rename}
    return ((read, tuple(old.get(b.lower(), b) for b in by)),)
