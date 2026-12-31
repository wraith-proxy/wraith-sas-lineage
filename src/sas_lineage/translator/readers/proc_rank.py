"""PROC RANK, from SAS's pages for the RANK procedure.

See
https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000146840.htm.
Also see its pages for the RANKS, VAR and BY statements and for Results.

- Values are ranked from smallest to largest; `descending` "reverses the
  direction of the ranks. With DESCENDING, the largest value receives a rank
  of 1".
- `ties=`: "Default: MEAN (unless the FRACTION option or PERCENT option is in
  effect)". `high` is the largest of the tied ranks, `low` the smallest,
  `mean` their mean, `dense` treats tied values as one value, so ranks
  are consecutive integers.
- "Missing values are not ranked and are left missing when ranks or rank
  scores replace the original values in the output data set."
- `groups=k`: "assigns group values ranging from 0 to number-of-groups minus
  1", by FLOOR(rank * k / (n + 1)), "n is the number of observations that
  have nonmissing values of the ranking variable" (the formula is a picture
  on the page; the page's text for NPLUS1 and NORMAL= says the same n).
  Tied values are in one group because the rank used is the one `ties=`
  gives. With `ties=dense` n is the number of unique values, which a window
  cannot count on BigQuery, so that pair is a Stub.
- `by`: "Produces a separate set of ranks for each BY group"; a missing BY
  value is a group like another.
- `ranks`: "If you omit the RANKS statement, the rank values replace the
  original variable values in the output data set." The output holds "all
  the variables from the input data set plus the variables named in the
  RANKS statement".

`fraction`, `percent`, `nplus1`, `normal=`, `savage` and a missing `out=`
are Stubs. A rank variable that must be text is a SAS error, not read here.

Lineage is read of those scores all the same, and of the other forms that
change only values or rows, never columns: the RANKS variables hold "the
ranks for the variable(s) listed in the VAR statement", and without VAR
every numeric variable is ranked in place. No formula is shown for a value
that is not translated, only a call that names it, such as PERCENT(x). The
tree of such a step is never run.
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS
from sas_lineage.translator.proc_parts import Proc
from sas_lineage.translator.refused import (
    Refused,
    UnknownOption,
    for_lineage,
)
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result

TIES = {"mean", "low", "high", "dense"}
# option: what it gives, and the call that stands for it in lineage
OTHER_METHODS = {
    "fraction": ("fractional ranks", "FRACTION"),
    "f": ("fractional ranks", "FRACTION"),
    "nplus1": ("fractional ranks", "NPLUS1"),
    "fn1": ("fractional ranks", "NPLUS1"),
    "n1": ("fractional ranks", "NPLUS1"),
    "percent": ("percentages", "PERCENT"),
    "p": ("percentages", "PERCENT"),
    "savage": ("Savage scores", "SAVAGE"),
    "normal": ("normal scores", "NORMAL"),
}
NORMAL_SCORES = {"blom", "tukey", "vw"}
SYNONYMS = {"condense": "dense"}
# statements that name, show or size a column and change none
ATTRIBUTES = {"attrib", "format", "informat", "label"}


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a proc rank block, or returns None for others.

    A block that cannot be translated is kept as a stub.

    Args:
        block: the block of code to read
        ctx: the translation context

    Returns:
        the translated result, a stub when it cannot be translated, or None
        when the block is not proc rank
    """
    if block.kind != "proc rank":
        return None
    try:
        return _rank(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _rank(block: Block, ctx: Context) -> Result:
    """Translates one proc rank into a select over its table.

    A Refused from any option or statement reaches read, which keeps the block
    as a stub.

    Args:
        block: the proc rank block to translate
        ctx: the translation context, which supplies columns and makes the step

    Returns:
        the step that holds the select and its flags

    Raises:
        Refused: the block uses an option or statement that cannot be
            translated
    """
    proc = proc_parts.parse_proc(block)
    ties, groups, descending, call = _header(proc)
    source = dataset_options.parse(proc.option("data") or "")
    out = dataset_options.parse(proc.option("out") or "", prefixes=True)
    handled = {"var", "ranks", "by", "where"}
    if for_lineage():
        handled |= ATTRIBUTES
    proc_parts.unhandled(proc, handled, "proc rank")
    variables = _list(proc, "var")
    # with no var statement each column is its own source, but the ranks
    # statement needs one
    if not variables and (proc.all("ranks") or not for_lineage()):
        raise Refused(
            "proc rank with no var statement ranks every numeric variable"
        )
    ranks = _list(proc, "ranks")
    if ranks and len(ranks) != len(variables):
        raise Refused("the ranks statement names a different number of names")
    by, notsorted = _by(proc)
    if notsorted:
        # a BY group is then a run of rows, which no partition says
        call = call or "RANK"
    source.check([*variables, *by])
    relation = source.relation(None, proc_parts.where_of(proc))
    columns = source.known_columns() or ctx.columns_of(
        source.library, source.name
    )
    if not variables and columns is not None:
        grouped = {b.lower() for b in by}
        variables = [c for c in columns if c.lower() not in grouped]
        # which of them are numeric is not known
        call = f"{call or 'RANK'}_IF_NUMERIC"
    items = [
        exp.Anonymous(this=call, expressions=[exp.column(v, table=ALIAS)])
        if call
        else _rank_expression(v, by, ties, groups, descending)
        for v in variables
    ]
    flags: list[Flag] = []
    star: dict = {}
    targets = ranks or variables
    known = {c.lower() for c in columns} if columns is not None else None
    if ranks and known is None:
        placed = [False] * len(ranks)
        flags.append(
            Flag(
                "rank-name",
                "the columns of the table are not known; if it already has a "
                "column named in the ranks statement, SAS keeps that one "
                "in its place, and this writes a second one",
            )
        )
    elif not ranks:
        placed = [True] * len(variables)
    else:
        placed = [n.lower() in known for n in targets]
    here = [(n, e) for n, e, p in zip(targets, items, placed) if p]
    if here:
        star["replace"] = [exp.alias_(e, n) for n, e in here]
    extra = [
        exp.alias_(e, n) for n, e, p in zip(targets, items, placed) if not p
    ]
    tree = exp.select(exp.Star(**star), *extra).from_(relation)
    tree = out.shape(tree)
    step = ctx.make_step(out.table, tree, block.statements)
    step.flags = (*step.flags, *flags)
    return Result(steps=[step])


def _header(proc: Proc) -> tuple[str, int | None, bool, str | None]:
    """Reads the proc rank options and checks each one.

    The last item is the call shown in place of a rank that is not translated;
    only lineage gets one.

    Args:
        proc: the parsed proc rank

    Returns:
        the ties method, the groups count or None, whether descending applies,
        and the call for a rank not translated, or None

    Raises:
        Refused: an option is missing its value, has an unsupported value, or
            is not translated outside lineage
        UnknownOption: the option is not one this translator knows
    """
    ties, groups, descending, call = "mean", None, False, None
    for key, value in proc.options:
        if key in {"data", "out"}:
            if not value:
                raise Refused(f"proc rank has no {key}=")
        elif key == "descending":
            descending = True
        elif key == "ties":
            ties = SYNONYMS.get((value or "").lower(), (value or "").lower())
            if ties not in TIES:
                raise Refused(f"ties={value} is not translated")
        elif key == "groups":
            if (value or "").isdigit() and int(value) >= 1:
                groups = int(value)
            elif for_lineage() and "&" in (value or ""):
                call = call or "GROUPS"
            else:
                raise Refused(f"groups={value} is not a whole number")
        elif key in OTHER_METHODS:
            gives, call = OTHER_METHODS[key]
            kind = (value or "").lower()
            if key == "normal" and kind in NORMAL_SCORES:
                call = f"{call}_{kind.upper()}"
                rejected = False
            else:
                rejected = key == "normal" and "&" not in kind
            if rejected or not for_lineage():
                raise Refused(
                    f"the option {key} of proc rank gives "
                    f"{gives}, which is not translated"
                )
        else:
            raise UnknownOption(
                f"the option {key} of proc rank is not translated"
            )
    if not proc.option("data"):
        raise Refused(
            "proc rank has no data=, so it reads the last table made"
        )
    if not proc.option("out"):
        raise Refused(
            "proc rank has no out=, so it writes a table named DATAn"
        )
    if groups is not None and ties == "dense":
        if not for_lineage():
            raise Refused(
                "groups= with ties=dense counts the unique values, which a "
                "window function cannot do on every warehouse"
            )
        call = call or "GROUPS"
    return ties, groups, descending, call


def _list(proc: Proc, word: str) -> list[str]:
    """Collects the names given by every statement of one kind.

    Args:
        proc: the parsed proc rank
        word: the statement keyword to collect, such as var

    Returns:
        the names from all statements with that keyword, in order
    """
    return [n for p in proc.all(word) for n in proc_parts.names(p.body, word)]


def _by(proc: Proc) -> tuple[list[str], bool]:
    """Reads the BY variables and whether notsorted is given.

    Args:
        proc: the parsed proc rank

    Returns:
        the BY variable names, and whether any BY statement says notsorted

    Raises:
        Refused: notsorted is given where lineage is not being extracted
    """
    found: list[str] = []
    unsorted = False
    for part in proc.all("by"):
        words = part.body.split()
        notsorted = any(w.lower() == "notsorted" for w in words)
        unsorted = unsorted or notsorted
        if notsorted and not for_lineage():
            raise Refused("notsorted in the by statement of proc rank")
        order = {"descending", "notsorted"}
        found += proc_parts.names(
            " ".join(w for w in words if w.lower() not in order), "by"
        )
    return found, unsorted


def _rank_expression(
    variable: str,
    by: list[str],
    ties: str,
    groups: int | None,
    descending: bool,
) -> exp.Expression:
    """Builds the rank of one variable within its BY group.

    A missing value is in a partition of its own, so it takes no place among
    the others and the result for it is NULL.

    Args:
        variable: the name of the column to rank
        by: the BY variable names, empty when there are none
        ties: the ties method, such as mean, low, high or dense
        groups: the number of groups, or None when not grouping
        descending: whether larger values get the lower rank

    Returns:
        the expression giving the rank, NULL for a missing value
    """
    value = _sql(exp.column(variable, table=ALIAS))
    keys = [_sql(exp.column(b, table=ALIAS)) for b in by]
    order = f"{value} desc" if descending else value
    split = ", ".join([*keys, f"({value} is null)"])
    group = f"partition by {', '.join(keys)}" if keys else ""
    low = f"rank() over (partition by {split} order by {order})"
    high = (
        f"count({value}) over ({group} order by {order} "
        "range between unbounded preceding and current row)"
    )
    rank = {
        "low": low,
        "high": high,
        "mean": f"(({low} + {high}) / 2.0)",
        "dense": f"dense_rank() over (partition by {split} order by {order})",
    }[ties]
    if groups is not None:
        n = f"count({value}) over ({group})"
        rank = f"floor({rank} * {groups} / ({n} + 1.0))"
    text = f"case when {value} is null then null else {rank} end"
    return sqlglot.parse_one(text)


def _sql(column: exp.Expression) -> str:
    """Renders a column expression as SQL text.

    Args:
        column: the column expression to render

    Returns:
        the SQL text of the column
    """
    return column.sql()
