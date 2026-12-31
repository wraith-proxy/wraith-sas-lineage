"""PROC FREQ, for each `tables` statement with `out=`.

What SAS writes, from its documentation (the FREQ procedure):

- One row per combination of the tabled variables that occurs, with the
  variables, `COUNT` and `PERCENT`: the percentage of the table's total.
- A row with a missing value of a tabled variable is still written, with
  its `COUNT` ("The TABLES statement OUT= data set includes an observation
  that contains the missing value frequency", the Missing Values page,
  statug_freq_sect016), but its `PERCENT` is missing and it is not in the
  total the others are a percentage of. With `missing`, missing is a level
  like any other.
- A `weight` statement makes `COUNT` the sum of the weights. A row with a
  missing or zero weight is left out. With a negative weight SAS shows the
  frequencies but computes no percentages, so `PERCENT` is missing.
- A `by` statement makes one table, and one total, for each by group.

A PROC with no `out=` only prints, so it writes no table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlglot import exp

from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.column_text import NOT_READ
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS, DataSet
from sas_lineage.translator.proc_parts import Part, Proc
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result

HEADER = {
    "data",
    "order",
    "noprint",
    "compress",
    "page",
    "nlevels",
    "formchar",
}
PRINT_ONLY = {
    "nocum", "nopercent", "norow", "nocol", "nofreq", "list", "crosslist",
    "chisq", "fisher", "measures", "cmh", "agree", "all", "expected",
    "deviation", "cellchi2", "totpct", "nowarn", "plots", "missprint",
    "noprint", "alpha", "maxlevels", "nocum", "binomial", "cl", "relrisk",
    "riskdiff", "trend", "jt", "exact",
}  # fmt: skip
OUT_WORDS = {"outpct", "outcum", "outexpect", "outexact", "outfreq", "sparse"}
NEGATIVE = (
    "a negative weight makes SAS leave PERCENT missing; here PERCENT is "
    "missing when the table has one"
)


@dataclass(frozen=True)
class Table:
    """One TABLES request that writes an output dataset.

    Built by _table from a tables statement that has out=.
    """

    variables: tuple[str, ...]
    out: DataSet
    missing: bool
    part: Part


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a proc freq block to lineage steps.

    A block that writes no output dataset is only printed. A block that cannot
    be translated becomes a stub.

    Args:
        block: The proc freq block to translate.
        ctx: The translation context.

    Returns:
        The steps made from the output tables, the printed result of a block
        that writes nothing, or None when the block is not proc freq.
    """
    if block.kind != "proc freq":
        return None
    if not _writes(block):
        return proc_parts.only_prints(block)
    try:
        return _freq(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _writes(block: Block) -> bool:
    """Tells whether a proc freq block writes an output dataset.

    A proc freq block writes a dataset when a TABLES or TABLE statement in it
    carries an OUT= option.

    Args:
        block: The proc freq block to check.

    Returns:
        True if a TABLES or TABLE statement in the block sets OUT=, otherwise
        False.
    """
    return any(
        s.keyword in {"tables", "table"}
        and re.search(r"\bout\s*=", s.text, re.IGNORECASE)
        for s in block.statements
    )


def _freq(block: Block, ctx: Context) -> Result:
    """Builds the lineage steps for a proc freq block.

    Each output table becomes one step. For lineage, a later table of the same
    name replaces an earlier one.

    Args:
        block: The proc freq block to translate.
        ctx: The translation context.

    Returns:
        The steps made from the output tables.

    Raises:
        UnknownOption: An option of proc freq is not translated.
        Refused: There is no data=, or a statement or format cannot be
            translated.
    """
    proc = proc_parts.parse_proc(block)
    for key, _ in proc.options:
        if key not in HEADER:
            raise UnknownOption(
                f"the option {key} of proc freq is not translated"
            )
    data = proc.option("data")
    if not data:
        raise Refused(
            "proc freq has no data=, so it reads the last table made"
        )
    source = dataset_options.parse(data)
    for part in proc.parts:
        if part.word not in {
            "tables",
            "table",
            "by",
            "where",
            "weight",
            "format",
            "label",
        }:
            raise Refused(
                f"the {part.word} statement of proc freq is not translated"
            )
    by = _by(proc)
    weight = _weight(proc)
    where = proc_parts.where_of(proc)
    tables = [t for t in (_table(p) for p in _tables(proc)) if t]
    _check_formats(proc, [by, *(t.variables for t in tables)])
    # For lineage a later table of the same name replaces the earlier one.
    # sas-dbt reads both, and reports the earlier as written again later.
    if ctx.for_lineage:
        last = {(t.out.library, t.out.name.lower()): t for t in tables}
        tables = list(last.values())
    steps = []
    for table in tables:
        names = [*by, *table.variables]
        if weight:
            names.append(weight)
        relation = source.relation(list(dict.fromkeys(names)), where)
        tree = table.out.shape(_query(relation, by, table, weight))
        others = {t.part.statement.index for t in tables if t is not table}
        statements = tuple(
            s for s in block.statements if s.index not in others
        )
        step = ctx.make_step(table.out.table, tree, statements)
        if weight:
            step.flags = (*step.flags, Flag("negative-weight", NEGATIVE))
        steps.append(step)
    return Result(steps=steps)


def _tables(proc: Proc) -> list[Part]:
    """Lists the tables and table statements of a proc.

    Args:
        proc: The parsed proc freq block.

    Returns:
        The tables statements, then the table statements, in that order.
    """
    return [*proc.all("tables"), *proc.all("table")]


def _by(proc: Proc) -> list[str]:
    """Lists the by variables of a proc freq block.

    Args:
        proc: The parsed proc freq block.

    Returns:
        The names of the by variables, in order.

    Raises:
        Refused: A by statement is descending or notsorted.
    """
    found: list[str] = []
    for part in proc.all("by"):
        words = part.body.split()
        if any(w.lower() in {"notsorted", "descending"} for w in words):
            raise Refused("descending or notsorted in the by statement")
        found += proc_parts.names(part.body, "by")
    return found


def _weight(proc: Proc) -> str:
    """Returns the weight variable, or empty if none.

    Args:
        proc: The parsed proc freq block.

    Returns:
        The weight variable name, or an empty string when there is no weight
        statement.

    Raises:
        Refused: There is more than one weight statement, or a weight option is
            given.
    """
    parts = proc.all("weight")
    if not parts:
        return ""
    if len(parts) > 1:
        raise Refused("more than one weight statement")
    listed, _, options = parts[0].body.partition("/")
    if options.strip():
        raise Refused(
            f"weight option {options.strip().lower()}: zero weights are "
            "kept by zeros, and are not translated"
        )
    return proc_parts.names(listed, "weight")[0]


def _table(part: Part) -> Table | None:
    """The table a tables statement writes, or None.

    Returns None when the statement only prints.

    Args:
        part: The tables statement to read.

    Returns:
        The table the statement writes, or None when it only prints.

    Raises:
        Refused: The out= option has several table requests, or a request is
            not read.
        UnknownOption: A tables option is not translated.
    """
    requests, _, options = part.body.partition("/")
    out = None
    missing = False
    for key, value in _option_pairs(options):
        if key == "out":
            out = dataset_options.parse(value, prefixes=True)
        elif key == "missing":
            missing = True
        elif key in OUT_WORDS:
            raise Refused(
                f"the tables option {key} writes more than COUNT and PERCENT"
            )
        elif key not in PRINT_ONLY:
            raise UnknownOption(f"the tables option {key} is not translated")
    if out is None:
        return None
    # SAS allows blanks and line breaks beside the `*`
    found = re.sub(r"\s*\*\s*", "*", requests).split()
    if len(found) != 1:
        raise Refused(
            "out= with several table requests: SAS writes only the last "
            "of them"
        )
    variables = tuple(
        proc_parts.names(v, "tables")[0] if v.strip() else ""
        for v in found[0].split("*")
    )
    if not all(variables):
        raise Refused(f"the table request {found[0]} is not read")
    return Table(variables, out, missing, part)


def _option_pairs(options: str) -> list[tuple[str, str]]:
    """Splits the options of a tables statement into pairs.

    Args:
        options: The text after the slash in a tables statement.

    Returns:
        Each option name in lower case, with its value or an empty string.

    Raises:
        Refused: The options text cannot be read.
    """
    pairs = []
    pos = 0
    pattern = re.compile(r"\s*([A-Za-z_]\w*)\s*(=)?")
    while pos < len(options) and options[pos:].strip():
        found = pattern.match(options, pos)
        if not found:
            raise Refused("the tables options are not read")
        key = found.group(1).lower()
        pos = found.end()
        if found.group(2):
            if key == "out":
                value, pos = dataset_options.take_dataset(options, pos)
            else:
                value, pos = _value(options, pos)
            pairs.append((key, value))
        else:
            pairs.append((key, ""))
    return pairs


def _value(text: str, pos: int) -> tuple[str, int]:
    """Reads one option value, in parentheses or not.

    Args:
        text: The text being read.
        pos: Where the value starts in the text.

    Returns:
        The value and the position after it. The value is empty when none
        matches.
    """
    found = re.compile(r"\s*(\([^)]*\)|[^\s]+)").match(text, pos)
    if not found:
        return "", pos
    return found.group(1), found.end()


def _col(name: str) -> exp.Column:
    """Makes a column reference to the query alias.

    Args:
        name: The column name.

    Returns:
        A column reference to the query alias.
    """
    return exp.column(name, table=ALIAS)


def _query(
    relation: exp.Expression, by: list[str], table: Table, weight: str
) -> exp.Select:
    """Builds the counting query for one table request.

    Args:
        relation: The source the query reads from.
        by: The by variables, which split the counts into groups.
        table: The table request being counted.
        weight: The weight variable, or empty for plain counts.

    Returns:
        The select that counts each combination and its percentage.
    """
    heads = [_col(c) for c in (*by, *table.variables)]
    if weight:
        count: exp.Expression = exp.Sum(this=_col(weight))
    else:
        count = exp.Count(this=exp.Star())
    partition = [_col(b) for b in by]
    complete = exp.and_(
        *[
            exp.Not(this=exp.Is(this=_col(v), expression=exp.Null()))
            for v in table.variables
        ]
    )
    counted = count.copy()
    if not table.missing:
        counted = exp.Case(
            ifs=[exp.If(this=complete.copy(), true=count.copy())]
        )
    total = exp.Window(this=exp.Sum(this=counted), partition_by=partition)
    share = exp.Mul(
        this=exp.Literal.number("100.0"),
        expression=exp.Div(
            this=count.copy(),
            expression=exp.Anonymous(
                this="nullif", expressions=[total, exp.Literal.number(0)]
            ),
        ),
    )
    if weight:
        lowest = exp.Window(
            this=exp.Min(this=exp.Min(this=_col(weight))),
            partition_by=[p.copy() for p in partition],
        )
        share = exp.Case(
            ifs=[
                exp.If(
                    this=exp.LT(this=lowest, expression=exp.Literal.number(0)),
                    true=exp.Null(),
                )
            ],
            default=share,
        )
    if not table.missing:
        share = exp.Case(
            ifs=[exp.If(this=complete.copy(), true=share)],
        )
    for node in share.find_all(exp.Column):
        if node.name.lower() != weight.lower():
            node.meta[NOT_READ] = True
    query = exp.select(
        *heads,
        exp.alias_(count, "COUNT"),
        exp.alias_(share, "PERCENT"),
    ).from_(relation)
    wanted: list[exp.Expression] = []
    if weight:
        wanted += [
            exp.Not(this=exp.Is(this=_col(weight), expression=exp.Null())),
            exp.NEQ(this=_col(weight), expression=exp.Literal.number(0)),
        ]
    if wanted:
        query = query.where(exp.and_(*wanted))
    return query.group_by(*[h.copy() for h in heads])


def _check_formats(proc: Proc, listed: list) -> None:
    """Refuses formats on the variables this block counts.

    SAS tables the formatted value of a variable, which is not worked out here.

    Args:
        proc: The parsed proc freq block.
        listed: The name lists of the by and table variables.

    Raises:
        Refused: A format statement formats a listed variable.
    """
    used = {v.lower() for names in listed for v in names}
    for part in proc.all("format"):
        for word in part.body.split():
            if word.lower() in used:
                raise Refused(
                    f"the format statement formats {word}, and SAS tables "
                    "the formatted value"
                )
