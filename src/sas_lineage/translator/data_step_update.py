"""An `update` of a table the program never makes, with rows already held.

Example: `data t; update t trans; by key; run;`, where the program never makes
`t`. The table already holds rows. SAS changes the rows whose key is in the
transaction and adds the others. The step is only the transaction's rows, with
`existing` set to `merge`. The model keeps the rest of the table.
"""

from __future__ import annotations

from sqlglot import exp

from sas_lineage.translator import data_step_parse as p
from sas_lineage.translator import proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.data_step_sql import table_node
from sas_lineage.translator.dataset_options import ALIAS
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.steps import Statement, Step, Stub, library_of


def read(
    parsed: p.DataStep, statements: tuple[Statement, ...], ctx: Context
) -> Step | None:
    """Translates an in-place DATA step that updates a table.

    Returns None when the step is not an in-place update of one table. Raises
    Refused when it is one but cannot be translated with certainty, since the
    rows the table already holds or the columns of the transaction are not
    known.

    Args:
        parsed: The parsed DATA step to inspect.
        statements: The SAS statements that make up the step, kept as its
            Statement.
        ctx: The translation context, for the writers and column lists of
            tables read so far.

    Returns:
        The translated step, or None when the step is not an in-place update.

    Raises:
        Refused: when the step is an in-place update that cannot be translated,
            such as one with unsupported options, an unknown key or a Stub
            transaction.
    """
    body = [i for i in parsed.body if not isinstance(i, p.Ignored)]
    if (
        len(parsed.outputs) != 1
        or len(body) != 2
        or not isinstance(body[0], p.Merge)
        or not body[0].update
        or not isinstance(body[1], p.By)
    ):
        return None
    update, by = body
    master, trans = update.sources
    out = parsed.outputs[0]
    same = (library_of(master.table.library), master.table.name) == (
        library_of(out.table.library),
        out.table.name,
    )
    if not same or ctx.writer_of(*_key(master)) is not None:
        return None
    if any(update.flags):
        raise Refused("in= on a table of an update is not translated")
    for table in (master, out):
        data = table.data
        if data.keep is not None or data.drop or data.rename or data.where:
            raise Refused(
                f"options on {table.table.written} are not translated: the "
                "rows it already holds are not known"
            )
    columns = _columns(trans, ctx)
    named = {c.lower(): c for c in columns}
    keys = [named.get(k.lower()) for k in by.names]
    if None in keys:
        raise Refused("a by variable is not a column of the transaction")
    if len(columns) == len(keys):
        raise Refused("the transaction has no column but the key")
    writer = ctx.writer_of(*_key(trans))
    if isinstance(writer, Stub):
        raise Refused(
            f"reads {trans.table.written}, a Stub, so its rows cannot be "
            "tested"
        )
    relation = trans.data.relation(list(columns), data_step=True)
    tree = exp.select(*[exp.column(c, table=ALIAS) for c in columns]).from_(
        relation
    )
    step = ctx.make_step(table_node(master.table), tree, statements)
    step.existing = "merge"
    step.appends = True
    step.key = tuple(keys)
    found = next(r for r in step.inputs if (r.library, r.name) == _key(trans))
    if found.writer is not None:
        proc_parts.keep_as_model(found.writer)
    step.unique_in = ((found, tuple(keys)),)
    return step


def _key(target: p.Target) -> tuple[str, str]:
    """Returns the library and name that identify a target.

    Args:
        target: The table target whose identity is wanted.

    Returns:
        The library and table name of the target, as a pair.
    """
    return library_of(target.table.library), target.table.name


def _columns(trans: p.Target, ctx: Context) -> tuple[str, ...]:
    """Lists the columns of a transaction table, in order.

    Uses the columns the step declares when it declares them all, and otherwise
    the columns the context holds for the table.

    Args:
        trans: The transaction table whose columns are wanted.
        ctx: The translation context, for the columns it already holds for
            tables.

    Returns:
        The column names of the transaction table, in order.

    Raises:
        Refused: when the columns of the transaction table are not known.
    """
    data = trans.data
    known = data.known_columns()
    if known is None:
        have = ctx.columns_of(*_key(trans))
        if have is None:
            raise Refused(
                f"the columns of {trans.table.written} are not known; "
                "name them with keep= or make the table in the program"
            )
        known = data.columns_after(have)
    return known
