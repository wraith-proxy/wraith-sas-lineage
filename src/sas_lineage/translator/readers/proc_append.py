"""PROC APPEND adds the rows of `data=` to `base=`.

SAS matches columns by name, so the step lists the columns of `base=` and reads
each from both.

- A base the program made earlier: the step is the whole table, the base's
  rows and the added ones. `keep=`, `drop=` and `rename=` on `data=` apply
  before the names are matched. Both column lists must be known and the same.
- A base the program never makes: the step is only the added rows, named
  column by column, and says `appends`; the rows already in the base are
  not in the model, so it is flagged. A second append to such a table
  stacks the new rows on the first step's, and is marked the same way.
- `force`, a column in one table only, or columns not known is a Stub,
  since SAS then fills, cuts or refuses.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS
from sas_lineage.translator.proc_parts import Proc
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result, Step

if TYPE_CHECKING:
    from sas_lineage.translator.steps import Statement

IGNORED = {"nowarn", "appendver"}
BASE = "base"
ONLY_ADDED = (
    "appends to a table this program does not make: the model holds only "
    "the rows added here, and the rows already in the table are not in it"
)
CUT = (
    "proc append with force: SAS drops a column the base table lacks, and "
    "which ones it has is not known"
)


def read(block: Block, ctx: Context) -> Result | None:
    """Step for a PROC APPEND block, or None for others.

    Args:
        block: the block to read, of any kind
        ctx: the translation context

    Returns:
        The append's step, a stub if it is refused, or None when the block is
        not a PROC APPEND.
    """
    if block.kind != "proc append":
        return None
    try:
        return _append(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _append(block: Block, ctx: Context) -> Result:
    """Step for a PROC APPEND block, from its options.

    Args:
        block: the PROC APPEND block to translate
        ctx: the translation context

    Returns:
        The step made from the block's PROC APPEND options.
    """
    return append_from(proc_parts.parse_proc(block), block.statements, ctx)


def append_from(
    proc: Proc, statements: tuple[Statement, ...], ctx: Context
) -> Result:
    """Step for an append from PROC APPEND or DATASETS.

    Used for a PROC APPEND and for an APPEND statement of PROC DATASETS, so the
    options are those of either.

    Args:
        proc: the parsed options of the append
        statements: the statements the step is made from
        ctx: the translation context

    Returns:
        The step for the append, as a result.

    Raises:
        Refused: when the append cannot be translated with certainty
        UnknownOption: when the append has an option that is not translated
    """
    force = False
    for key, _ in proc.options:
        if key == "force" and ctx.for_lineage:
            force = True
        elif key == "force":
            raise Refused(
                "force: SAS then appends tables whose columns differ, "
                "cutting or filling them"
            )
        elif key not in {"base", "data", *IGNORED}:
            raise UnknownOption(
                f"the option {key} of proc append is not translated"
            )
    # FORMAT and LABEL statements add no column
    shown = {"format", "label"} if ctx.for_lineage else set()
    proc_parts.unhandled(proc, shown, "proc append")
    if not proc.option("base") or not proc.option("data"):
        raise Refused("proc append needs base= and data=")
    base = dataset_options.parse(proc.option("base"))
    data = dataset_options.parse(proc.option("data"))
    if base.keep is not None or base.drop or base.rename or base.where:
        raise Refused(f"options on base={base.text} are not translated")
    if (base.library, base.name) == (data.library, data.name):
        raise Refused("base= and data= are the same table")
    named = (*(data.keep or ()), *(data.drop or ()))
    if any(n.lower() in SPECIAL_LISTS for n in named):
        raise Refused(f"a list by type on data={data.text} is not translated")
    have = ctx.columns_of(data.library, data.name)
    if have is None:
        raise Refused(f"the columns of data={data.text} are not known")
    have = data.columns_after(have)
    made = ctx.writer_of(base.library, base.name)
    if made is None:
        return _to_outside(ctx, base, data, have, force, statements)
    wanted = ctx.columns_of(base.library, base.name)
    if wanted is None:
        raise Refused(f"the columns of base={base.text} are not known")
    held = None
    if force:
        held = {c.lower() for c in have}
    else:
        _same(wanted, have, base, data)
    tree = _stack(base, data, wanted, held)
    if getattr(made, "appends", False):
        return Result(steps=[_outside(ctx, base, tree, statements)])
    return Result(steps=[ctx.make_step(base.table, tree, statements)])


def _to_outside(
    ctx: Context,
    base: dataset_options.DataSet,
    data: dataset_options.DataSet,
    have: Sequence[str],
    force: bool,
    statements: tuple[Statement, ...],
) -> Result:
    """Step for rows added to a base the program does not make.

    Where the columns of the base are listed, a column it lacks is dropped with
    force and refused without, as for a base the program made.

    Args:
        ctx: the translation context
        base: the parsed base= option
        data: the parsed data= option
        have: the columns of data that are appended
        force: whether the append uses the force option
        statements: the statements the step is made from

    Returns:
        The step for the added rows alone, as a result.

    Raises:
        Refused: when the base lacks columns of data and force is off, or no
            column is left
    """
    listed = ctx.columns_of(base.library, base.name)
    cut = CUT if force else ""
    if listed is not None:
        held = {c.lower() for c in listed}
        lacked = ", ".join(c for c in have if c.lower() not in held)
        have = [c for c in have if c.lower() in held]
        if lacked and not force or not have:
            raise Refused(
                f"base={base.text} lacks columns of data={data.text} "
                f"({lacked}); SAS refuses them"
            )
        cut = lacked and (
            "proc append with force: SAS drops the columns the base table "
            f"lacks ({lacked})"
        )
    step = _outside(ctx, base, _added(data, have), statements)
    if cut:
        step.flags = (*step.flags, Flag("append-force", cut))
    return Result(steps=[step])


def _outside(
    ctx: Context,
    base: dataset_options.DataSet,
    tree: exp.Select,
    statements: tuple[Statement, ...],
) -> Step:
    """Step for a table the program never makes.

    When the table was appended to before, tree already holds that step's rows
    too.

    Args:
        ctx: the translation context
        base: the parsed base= option
        tree: the select of the rows the step writes
        statements: the statements the step is made from

    Returns:
        The step, marked as an append to a table made outside the program.
    """
    step = ctx.make_step(base.table, tree, statements)
    step.appends = True
    step.existing = "append"
    step.flags = (*step.flags, Flag("append-to-outside", ONLY_ADDED))
    return step


def _same(
    wanted: Sequence[str],
    have: Sequence[str],
    base: dataset_options.DataSet,
    data: dataset_options.DataSet,
) -> None:
    """Refuses unless both tables have the same columns.

    The comparison ignores case in column names.

    Args:
        wanted: the columns of the base table
        have: the columns of the data table
        base: the parsed base= option
        data: the parsed data= option

    Raises:
        Refused: when either table has a column name the other lacks
    """
    a = {c.lower() for c in wanted}
    b = {c.lower() for c in have}
    only_data = sorted(c for c in have if c.lower() not in a)
    only_base = sorted(c for c in wanted if c.lower() not in b)
    if only_data or only_base:
        shown = ", ".join([*only_data, *only_base])
        raise Refused(
            f"the columns of base={base.text} and data={data.text} differ "
            f"({shown}); SAS fills or refuses them"
        )


def _added(
    data: dataset_options.DataSet,
    columns: Sequence[str],
    held: set[str] | None = None,
) -> exp.Select:
    """Select of the rows of data under the given columns.

    With held, the names data has, a column it lacks is missing in those rows.

    Args:
        data: the parsed data= option
        columns: the columns to select, in order
        held: the column names data has, or None to treat all as held

    Returns:
        A select of the rows of data, with null for a column data lacks.
    """
    there = [c for c in columns if held is None or c.lower() in held]
    relation = data.relation(there)
    return exp.select(
        *[
            exp.column(c, table=ALIAS)
            if c in there
            else exp.alias_(exp.Null(), c)
            for c in columns
        ]
    ).from_(relation)


def _stack(
    base: dataset_options.DataSet,
    data: dataset_options.DataSet,
    columns: Sequence[str],
    held: set[str] | None = None,
) -> exp.Select:
    """Select stacking base rows with added rows of data.

    Args:
        base: the parsed base= option
        data: the parsed data= option
        columns: the columns to select, in order
        held: the column names data has, or None to treat all as held

    Returns:
        A select of the base rows followed by the added rows, under the given
        columns.
    """
    table = base.table.copy()
    table.set("alias", exp.TableAlias(this=exp.to_identifier(BASE)))
    first = exp.select(*[exp.column(c, table=BASE) for c in columns]).from_(
        table
    )
    union = exp.Union(
        this=first, expression=_added(data, columns, held), distinct=False
    )
    return exp.select(
        *[exp.column(c, table="stacked") for c in columns]
    ).from_(
        exp.Subquery(
            this=union,
            alias=exp.TableAlias(this=exp.to_identifier("stacked")),
        )
    )
