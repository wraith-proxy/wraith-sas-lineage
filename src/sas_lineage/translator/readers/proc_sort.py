"""PROC SORT: a plain sort is a copy of the same rows.

The order is kept only where a later `nodupkey` needs it. `nodupkey` keeps the
first row of each key in the input's order. SQL tables do not have that order,
so the step says when the code leaves it open.
"""

from __future__ import annotations

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import covers
from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import DataSet
from sas_lineage.translator.proc_parts import Proc
from sas_lineage.translator.refused import Refused, UnknownOption, for_lineage
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result, Step

# these name which rows stay, or their order, never a column
ROW_OPTIONS = {"noequals": "", "noduprec": "noduprecs"} | dict.fromkeys(
    ("noduplicate", "noduplicates"), "noduprecs"
)
PLAIN = {"force", "equals", "threads", "nothreads", "tagsort", "presorted"}
IGNORED_WITH_VALUE = {"sortsize", "sortseq"}
SEQUENCES_OF_ORDER = {"ascii", "ebcdic"}
ROW_IN_KEY = "sas_row_in_key"
NODUPKEY_TIE = "nodupkey-tie"

TIE_OPEN = (
    "nodupkey keeps the first row of each key in the input's order; the "
    "code does not settle which row that is, and a SQL table has no order, "
    "so any row of a key may be kept"
)


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a PROC SORT block, else returns None.

    Args:
        block: The block to check and translate; only proc sort blocks are
            handled.
        ctx: The translation context, which records steps and stubs.

    Returns:
        The translated sort step, or None if the block is not a proc sort. A
        refused sort becomes a stub.
    """
    if block.kind != "proc sort":
        return None
    try:
        return _sort(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _sort(block: Block, ctx: Context) -> Result:
    """Translates one PROC SORT into its output and DUPOUT steps.

    Args:
        block: The proc sort block to translate.
        ctx: The translation context, which records steps and stubs.

    Returns:
        The result holding the sort step, plus the DUPOUT step when one is set.

    Raises:
        Refused: When noduprecs cannot be translated with certainty.
    """
    proc = proc_parts.parse_proc(block)
    source, out, dupout, dedup = _header(proc)
    by = _by(proc)
    where = proc_parts.where_of(proc)
    proc_parts.unhandled(proc, {"by", "where"}, "proc sort")
    keys = [name for name, _ in by if name != "_all_"]
    if keys:
        source.check(keys)
    everything = any(name == "_all_" for name, _ in by)
    relation = source.relation(None, where)
    columns = source.known_columns() or ctx.columns_of(
        source.library, source.name
    )
    all_keys = everything or (
        columns is not None
        and {c.lower() for c in columns} <= {k.lower() for k in keys}
    )
    flags: list[Flag] = []
    order = ctx.order_of(source.library, source.name)
    if dedup == "nodupkey" and not all_keys:
        flags.append(Flag(NODUPKEY_TIE, _tie_text(order, by)))
    if dedup == "noduprecs" and not all_keys and not for_lineage():
        raise Refused(
            "noduprecs removes a repeated row only when it sits next to "
            "the same row; which rows sit together is not settled in SQL"
        )
    tree = _first_rows(relation, dedup, keys, by, order, all_keys)
    listed = source.known_columns()
    # only a prefix list in an output's options needs these
    if listed is None and columns is not None and for_lineage():
        listed = source.columns_after(columns)
    tree = out.shape(tree, listed)
    step = ctx.make_step(out.table, tree, block.statements)
    step.flags = (*step.flags, *flags)
    ctx.record_order(step, _order_held(by, out))
    if dedup == "nodupkey" and keys and not out.rename:
        step.key = tuple(keys)
    result = Result(steps=[step])
    if dupout is not None:
        result.steps.append(
            _dupout(
                dupout, block, relation, keys, by, order, columns, listed, ctx
            )
        )
        result.steps[-1].flags = (*result.steps[-1].flags, *flags)
    return result


def _order_held(
    by: list[tuple[str, bool]], out: DataSet
) -> tuple[tuple[str, bool], ...]:
    """The sort order that survives into the table written.

    Only the leading columns that the table written still has under their names
    are kept.

    Args:
        by: The (name, descending) pairs of the sort's by statement, in order.
        out: The output table the sort writes.

    Returns:
        The leading (name, descending) pairs that the output still holds in
        order.
    """
    gone = out.hidden()
    keep = None if out.keep is None else {k.lower() for k in out.keep}
    held = []
    for name, descending in by:
        low = name.lower()
        left_out = keep and not covers(keep, low)
        if name == "_all_" or covers(gone, low) or left_out:
            break
        held.append((name, descending))
    return tuple(held)


def _header(proc: Proc) -> tuple[DataSet, DataSet, DataSet | None, str]:
    """Reads the options of a proc sort and checks them.

    Args:
        proc: The parsed proc sort.

    Returns:
        The source, the output table, the DUPOUT= table or None, and the dedup
        option name or an empty string.

    Raises:
        Refused: When an option changes the result, or data= is missing, or
            dedup options conflict, or dupout= has no dedup option.
        UnknownOption: When the proc sort has an option that is not translated.
    """
    options = proc.options
    if for_lineage():
        options = tuple(
            (ROW_OPTIONS.get(key, key), value)
            for key, value in options
            if ROW_OPTIONS.get(key, key)
        )
    for key, value in options:
        if key in PLAIN or key in IGNORED_WITH_VALUE:
            if key == "sortseq" and (value or "").lower() not in (
                SEQUENCES_OF_ORDER
            ):
                raise Refused(
                    f"sortseq={value} may change which keys are equal"
                )
            continue
        if key not in {
            "data",
            "out",
            "dupout",
            "nodupkey",
            "noduprecs",
            "nodup",
        }:
            raise UnknownOption(
                f"the option {key} of proc sort is not translated"
            )
    data = proc.option("data")
    if not data:
        raise Refused(
            "proc sort has no data=, so it sorts the last table made"
        )
    source = dataset_options.parse(data)
    out = dataset_options.parse(
        proc.option("out") or _without_options(data), prefixes=True
    )
    dupout = proc.option("dupout")
    named = {key for key, _ in options}
    kinds = [k for k in ("nodupkey", "noduprecs", "nodup") if k in named]
    if len(kinds) > 1:
        raise Refused(f"{' and '.join(kinds)} together")
    dedup = {"nodup": "noduprecs"}.get(kinds[0], kinds[0]) if kinds else ""
    if dupout and not dedup:
        raise Refused("dupout= without nodupkey or noduprecs")
    return (
        source,
        out,
        dataset_options.parse(dupout, prefixes=True) if dupout else None,
        dedup,
    )


def _without_options(name: str) -> str:
    """Strips dataset options from a table name.

    Args:
        name: A table name, possibly followed by options in parentheses.

    Returns:
        The table name before any parenthesised options.
    """
    return name.split("(", 1)[0].strip()


def _by(proc: Proc) -> list[tuple[str, bool]]:
    """Parses the by statement of a proc sort.

    Args:
        proc: The parsed proc sort.

    Returns:
        Each by variable with whether it is descending, in order.

    Raises:
        Refused: When there is not exactly one by statement, it uses notsorted,
            or it names no variable.
    """
    parts = proc.all("by")
    if len(parts) != 1:
        raise Refused("proc sort needs one by statement")
    words = parts[0].body.split()
    by: list[tuple[str, bool]] = []
    descending = False
    for word in words:
        low = word.lower()
        if low == "descending":
            descending = True
            continue
        if low == "notsorted":
            raise Refused("notsorted in the by statement of proc sort")
        if low != "_all_":
            proc_parts.names(word, "by")
        by.append((low if low == "_all_" else word, descending))
        descending = False
    if descending or not by:
        raise Refused("the by statement of proc sort names no variable")
    return by


def _tie_text(
    order: tuple[tuple[str, bool], ...] | None, by: list[tuple[str, bool]]
) -> str:
    """Explains which tied row nodupkey keeps, for a flag.

    Args:
        order: The earlier sort's order, or None when it is not known.
        by: The by variables of this sort.

    Returns:
        The text of the flag about the tied rows nodupkey may keep.
    """
    if order is None:
        return TIE_OPEN
    shown = ", ".join(n + (" descending" if d else "") for n, d in order)
    return (
        f"nodupkey keeps the first row of each key in the order of the "
        f"earlier sort ({shown}); rows equal on all of those columns are "
        "not ordered by the code, so any of them may be kept"
    )


def _first_rows(
    relation: exp.Expression,
    dedup: str,
    keys: list[str],
    by: list[tuple[str, bool]],
    order: tuple[tuple[str, bool], ...] | None,
    all_keys: bool,
) -> exp.Select:
    """Builds the query for the rows a sort keeps.

    Args:
        relation: The table being sorted.
        dedup: The dedup option, or an empty string when there is none.
        keys: The by variables other than _all_.
        by: The by variables of the sort, with their descending flags.
        order: The earlier sort's order, or None when it is not known.
        all_keys: Whether the keys cover every column of the table.

    Returns:
        The query selecting the rows that the sort keeps.
    """
    if dedup == "nodupkey" and all_keys or dedup == "noduprecs":
        return exp.select(exp.Star()).distinct().from_(relation)
    star = exp.select(exp.Star()).from_(relation)
    if dedup != "nodupkey":
        return star
    return _ranked(relation, keys, order, "=")


def _ranked(
    relation: exp.Expression,
    keys: list[str],
    order: tuple[tuple[str, bool], ...] | None,
    comparison: str,
) -> exp.Select:
    """Keeps every column of the first or later row of each key.

    Used both for the rows kept and for the duplicates sent to DUPOUT=.

    Args:
        relation: The table whose rows are ranked.
        keys: The key columns that group the rows.
        order: The earlier sort's order, used to rank rows within a key, or
            None.
        comparison: '=' keeps the first row of each key; '>' keeps the later
            rows.

    Returns:
        The query selecting the ranked rows, without the helper column.
    """
    window = exp.Window(
        this=exp.RowNumber(),
        partition_by=[exp.column(k) for k in keys],
        order=_order(keys, order),
    )
    inner = exp.select(exp.Star(), exp.alias_(window, ROW_IN_KEY)).from_(
        relation
    )
    ranked = exp.Subquery(
        this=inner, alias=exp.TableAlias(this=exp.to_identifier("ranked"))
    )
    column = exp.column(ROW_IN_KEY)
    test = exp.EQ if comparison == "=" else exp.GT
    return (
        exp.select(exp.Star(**{"except_": [exp.column(ROW_IN_KEY)]}))
        .from_(ranked)
        .where(test(this=column, expression=exp.Literal.number(1)))
    )


def _order(
    keys: list[str], order: tuple[tuple[str, bool], ...] | None
) -> exp.Order | None:
    """ORDER BY for the earlier sort beyond the key columns.

    SAS puts a missing value first, and last when descending.

    Args:
        keys: The key columns of the sort.
        order: The earlier sort's order, or None when it is not known.

    Returns:
        The ORDER BY clause for the earlier sort's columns beyond the key, or
        None when there are none.
    """
    if not order:
        return None
    kept = {k.lower() for k in keys}
    rest = [(n, d) for n, d in order if n.lower() not in kept]
    if not rest:
        return None
    return exp.Order(
        expressions=[
            exp.Ordered(this=exp.column(n), desc=d, nulls_first=not d)
            for n, d in rest
        ]
    )


def _dupout(
    dupout: DataSet,
    block: Block,
    relation: exp.Expression,
    keys: list[str],
    by: list[tuple[str, bool]],
    order: tuple[tuple[str, bool], ...] | None,
    columns: list[str] | None,
    listed: list[str] | None,
    ctx: Context,
) -> Step:
    """Builds the step for the duplicate rows of a sort.

    Args:
        dupout: The DUPOUT= table that receives the duplicate rows.
        block: The proc sort block; its first statement is cited as the source.
        relation: The table being sorted.
        keys: The key columns of the sort.
        by: The by variables of the sort, with their descending flags.
        order: The earlier sort's order, or None when it is not known.
        columns: The columns of the table being sorted, or None when not known.
        listed: The column list of the output, or None when not known.
        ctx: The translation context, which records steps and stubs.

    Returns:
        The step that writes the duplicate rows.

    Raises:
        Refused: When by is _all_ and so there are no keys to find duplicates
            by.
    """
    if not keys:
        raise Refused("dupout= with by _all_ needs the columns of the table")
    tree = _ranked(relation, keys, order, ">")
    step = ctx.make_step(
        dupout.table, dupout.shape(tree, listed), (block.statements[0],)
    )
    return step
