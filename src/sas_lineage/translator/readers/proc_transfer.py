"""PROC DOWNLOAD and PROC UPLOAD, for lineage only, make plain copies.

The table on one side is a copy of the other's. `data=` without `out=` writes a
WORK table of the same name. The `inlib=` form is read as PROC COPY reads a
library.
"""

from __future__ import annotations

from sqlglot import exp

from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.readers import proc_copy
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Result

_KINDS = {"proc download", "proc upload"}
_TABLE = {"data", "out", "connectstatus", "connectwait"}
_LIBRARY = {
    "inlib",
    "inlibrary",
    "outlib",
    "outlibrary",
    "connectstatus",
    "connectwait",
    "memtype",
    "mt",
}


def read(block: Block, ctx: Context) -> Result | None:
    """Maps a copy-type PROC step to lineage, else None.

    Only runs when lineage is wanted and the block is a known copy kind. A step
    that cannot be read is stubbed instead of guessed.

    Args:
        block: The SAS block to read, which may be a copy procedure step.
        ctx: The translation context, which says whether lineage is wanted and
            builds the result.

    Returns:
        The lineage Result, a stub when the step cannot be read, or None when
        this block is not traced.
    """
    if block.kind not in _KINDS or not ctx.for_lineage:
        return None
    try:
        proc = proc_parts.parse_proc(block)
        keys = {key for key, _ in proc.options}
        if proc.option("data"):
            return _table(proc, keys, block, ctx)
        return _library(proc, keys, block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _table(
    proc: proc_parts.Proc, keys: set[str], block: Block, ctx: Context
) -> Result:
    """Builds lineage for a copy from one dataset to another.

    A copy whose source and target are the same dataset moves nothing, so it
    yields no step.

    Args:
        proc: The parsed procedure step, with its options and parts.
        keys: The names of the options the step sets.
        block: The block the step came from, for its kind and statements.
        ctx: The context used to build the lineage step.

    Returns:
        A Result with one step, or an empty Result when source and target are
        the same dataset.

    Raises:
        UnknownOption: An option of the step is not one this reader handles.
    """
    if keys - _TABLE:
        raise UnknownOption(f"an option of {block.kind} is not read")
    proc_parts.unhandled(proc, {"where"}, block.kind)
    data = proc.option("data")
    name = data.split("(", 1)[0].strip()
    out = proc.option("out") or name.rpartition(".")[2]
    source = dataset_options.parse(data)
    target = dataset_options.parse(out)
    if (source.library, source.name) == (target.library, target.name):
        return Result()  # the same name on both sides: nothing moves
    relation = source.relation(None, proc_parts.where_of(proc))
    tree = target.shape(exp.select(exp.Star()).from_(relation))
    return Result(steps=[ctx.make_step(target.table, tree, block.statements)])


def _library(
    proc: proc_parts.Proc, keys: set[str], block: Block, ctx: Context
) -> Result:
    """Builds lineage for a library-wide copy of named tables.

    A copy that names its tables gets one step per table. A copy that names
    none, or that copies only catalogs, is not traced table by table.

    Args:
        proc: The parsed procedure step, with its options and parts.
        keys: The names of the options the step sets.
        block: The block the step came from, for its kind and statements.
        ctx: The context used to build the lineage steps.

    Returns:
        A Result with a step per named table, a whole-library result when no
        tables are named, or an empty Result for catalogs only.

    Raises:
        UnknownOption: The source or target library is missing, or an option is
            not one this reader handles.
    """
    source = proc.option("inlib") or proc.option("inlibrary")
    target = proc.option("outlib") or proc.option("outlibrary")
    if not source or not target or keys - _LIBRARY:
        raise UnknownOption(f"an option of {block.kind} is not read")
    memtype = proc.option("memtype") or proc.option("mt")
    if proc_copy.catalogs_only(memtype):
        return Result()
    chosen = proc.all("select")
    words = [w for part in chosen for w in part.body.split("/")[0].split()]
    if (
        not chosen
        or len(chosen) != len(proc.parts)
        or not all(w.isidentifier() for w in words)
    ):
        left_out = [p.body for p in proc.all("exclude")]
        return proc_copy.whole(
            block.statements,
            ctx,
            source,
            target,
            f"{block.kind} does not list the tables it copies",
            left_out,
            memtype,
        )
    made = [
        (
            exp.to_table(f"{target}.{name}"),
            exp.select(exp.Star()).from_(exp.to_table(f"{source}.{name}")),
        )
        for name in words
    ]
    return Result(steps=ctx.make_steps(made, block.statements))
