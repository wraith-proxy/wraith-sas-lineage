"""DATA steps that work row by row.

They use `set`, `where`, assignments, `if`/`else`, `output`,
`keep`/`drop`/`rename`, fixed arrays and loops.

The statements are read by `data_step_parse` and run by `data_step_sql`;
this module only joins them to the program. Whatever they refuse makes the
step a Stub that names it.
"""

from sqlglot import exp

from sas_lineage.translator import (
    data_step_input,
    data_step_parse,
    data_step_sql,
    data_step_update,
    hash_objects,
    proc_parts,
)
from sas_lineage.translator.column_text import uses_an_sql_name
from sas_lineage.translator.context import Context
from sas_lineage.translator.refused import Refused, for_columns, only_columns
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import (
    Result,
    Step,
    Stub,
    TableRef,
    library_of,
)
from sas_lineage.translator.tables import Scan


def _not_a_stub(ctx: Context, table: data_step_parse.Name) -> None:
    """Refuses to test a table that a Stub wrote.

    Args:
        ctx: The translation context that knows which object wrote each table.
        table: The table to check, as the data step names it.

    Raises:
        Refused: when the table's writer is a Stub, so its rows cannot be
            tested.
    """
    writer = ctx.writer_of(library_of(table.library), table.name)
    if isinstance(writer, Stub):
        raise Refused(
            f"reads {table.written}, a Stub, so its rows cannot be tested"
        )


def _input(step: Step, table: data_step_parse.Name) -> TableRef:
    """Finds the step input for a table and keeps it as a model.

    What it reads is kept as a model of its own, so a test can sit on it.

    Args:
        step: The step whose inputs are searched.
        table: The table to find among the step's inputs.

    Returns:
        The input of `step` that is `table`.
    """
    key = library_of(table.library), table.name
    found = next(r for r in step.inputs if (r.library, r.name) == key)
    if found.writer is not None:
        proc_parts.keep_as_model(found.writer)
    return found


def read(block: Block, ctx: Context) -> Result | None:
    """Reads a data step, adding hashed output tables for lineage.

    Args:
        block: The code block to read, which may be a data step.
        ctx: The translation context, which says whether lineage is wanted.

    Returns:
        The steps and untranslated parts read, or None if the block is not a
        data step.
    """
    if block.kind != "data":
        return None
    result = _read(block, ctx)
    if not ctx.for_lineage:
        return result
    written = _hash_outputs(block, ctx)
    if written is None:
        return result
    if result is not None:
        written.steps[:0] = result.steps
        written.untranslated[:0] = result.untranslated
    return written


def _hash_outputs(block: Block, ctx: Context) -> Result | None:
    """Turns hash output calls into steps for their columns.

    Only the columns are modelled, not the rows.

    Args:
        block: The data step block that may call hash object output.
        ctx: The translation context that knows the columns of each table.

    Returns:
        The steps and untranslated parts found, or None if there is no hash
        output.
    """
    code = "".join(f"{s.text};" for s in block.statements)

    def known(table: tuple[str | None, str]) -> list[str] | None:
        """Gives a table's known column names, or None if unlisted.

        Args:
            table: The table as a (library, name) pair, as hash objects report
                it.

        Returns:
            The column names in order, or None when the table is unlisted.
        """
        return ctx.columns_of(*_triple(table)[:2])

    found = hash_objects.outputs(code, str, known)
    if not found:
        return None
    done = Result()
    for one in found:
        if one.why:
            writes = [_triple(one.table)] if one.table else []
            reads = [_triple(one.source)] if one.source else []
            stubbed = ctx.stubbed(
                block.statements, one.why, Scan(writes, reads, [], [])
            )
            done.steps.extend(stubbed.steps)
            done.untranslated.extend(stubbed.untranslated)
            continue
        table, source = (
            data_step_parse.Name(lib and lib.lower(), name.lower(), name)
            for lib, name in (one.table, one.source)
        )
        columns = [
            exp.column(read)
            if read.lower() == name.lower()
            else exp.alias_(exp.column(read), name)
            for name, read in one.columns
        ]
        tree = exp.select(*columns).from_(data_step_sql.table_node(source))
        done.steps.append(
            ctx.make_step(
                data_step_sql.table_node(table), tree, block.statements
            )
        )
    return done


def _triple(name: tuple[str | None, str]) -> tuple[str, str, str]:
    """Expands a library and table name into three forms.

    Args:
        name: A (library, table name) pair; the library may be missing.

    Returns:
        The library of the table, the lowercase table name, and the name as
        written.
    """
    return library_of(name[0] or ""), name[1].lower(), name[1]


def _read(block: Block, ctx: Context) -> Result | None:
    """Reads a data step, falling back to a Stub when it cannot.

    Under lineage it retries with columns only, then row by row, before giving
    up.

    Args:
        block: The data step block to read.
        ctx: The translation context, which says whether lineage is wanted.

    Returns:
        The steps read, a Stub of the block, or None when there are no steps.
    """
    reason = ""
    loose = ctx.for_lineage and any(
        uses_an_sql_name(s.text) for s in block.statements
    )
    if not loose:
        try:
            return _steps(block, ctx)
        except Refused as why:
            reason = str(why)
    if ctx.for_lineage:
        try:
            with for_columns():
                return _steps(block, ctx)
        except Refused as why:
            reason = str(why)
        try:
            with for_columns():
                return _steps(block, ctx, by_row=True)
        except Refused:
            pass  # the reason the Stub gives is the one before
    return ctx.stubbed(block.statements, reason)


def _steps(block: Block, ctx: Context, by_row: bool = False) -> Result | None:
    """Translates a data step into steps for its outputs.

    Args:
        block: The data step block to translate.
        ctx: The translation context that records the steps and their order.
        by_row: Whether to translate the step row by row, not as one set.

    Returns:
        The output steps, preceded by the hidden input step if any, or None
        when there are no outputs.
    """
    parsed = data_step_parse.parse(block.statements)
    if not parsed.outputs:
        return None
    updated = data_step_update.read(parsed, block.statements, ctx)
    if updated is not None:
        return Result(steps=[updated])
    rows = data_step_input.lift(parsed)
    hidden = None
    if rows is not None:
        hidden = ctx.make_step(
            data_step_sql.table_node(rows.table),
            rows.tree,
            block.statements,
        )
        hidden.flags = (*hidden.flags, *rows.flags)
        hidden.holds_input = True
    run = data_step_sql.Run(parsed, ctx, by_row)
    made = run.run()
    if only_columns():
        run.unique.clear()  # a claim about rows, which no lineage rests on
        for one in made:
            one.unique = ()
    for table, _ in run.unique:
        _not_a_stub(ctx, table)
    steps = ctx.make_steps(
        [(data_step_sql.table_node(m.table), m.tree) for m in made],
        block.statements,
    )
    for step, one in zip(steps, made, strict=True):
        step.flags = (*step.flags, *one.flags)
        if any(f.code == data_step_sql.ROWS_PAIRED for f in step.flags):
            step.key = tuple(run.by)
        step.unique_in = tuple(
            (_input(step, table), columns) for table, columns in one.unique
        )
        step.apart_in = tuple(
            (
                _input(step, table),
                _input(step, other) if other else None,
                columns,
            )
            for table, other, columns in one.apart
        )
        if one.order:
            ctx.record_order(step, tuple(one.order))
    return Result(steps=[*([hidden] if hidden else []), *steps])
