"""PROC MEANS and PROC SUMMARY, for each `output out=` they write.

What SAS writes, from its documentation (the MEANS procedure):

- A row for each level of each requested type. Without `types`, `ways` or
  `nway`, every combination of the class variables is a type; `_TYPE_` is
  the binary number of the active class variables, the first `class`
  variable the highest bit.
- `_FREQ_` counts the rows of the level, whether or not the analysis
  variable is missing there. A row whose class variable is missing is out
  of every level, also of the overall one, unless `missing` is set.
- A statistic skips missing values; `sum` of only missing values is
  missing, `n` is 0, `std` of one value is missing. `std` and `var` divide
  by `n - 1`, the default of `vardef=` (`df`).
- An `output` with no statistic named has one row per statistic, `N`,
  `MIN`, `MAX`, `MEAN` and `STD`, in `_STAT_`.

A PROC with no `output` statement only prints, so it writes no table.

For lineage only, the columns are also listed of forms that have no SQL
here: WEIGHT and FREQ, IDGROUP, more AUTONAME statistics, and fewer names
than variables. A column that SAS is not shown to name is left unread.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field, replace

from sqlglot import exp

from sas_lineage.parser.extractors.proc_reshape import statistic_reads
from sas_lineage.parser.extractors.var_lists import expand_ranges
from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS, DataSet
from sas_lineage.translator.held import Held, read_by, written_out
from sas_lineage.translator.proc_parts import Proc
from sas_lineage.translator.refused import (
    Refused,
    UnknownOption,
    for_columns,
    only_columns,
    refuse,
)
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Result, Statement

DEFAULT_STATS = ("N", "MIN", "MAX", "MEAN", "STD")
# options that change which rows are written, their order or the type of
# _TYPE_, and no column name
ROWS_ONLY = {"descending", "chartype", "completetypes", "descendtypes"}
AUTONAME = {
    "n": "N",
    "nmiss": "NMiss",
    "sum": "Sum",
    "mean": "Mean",
    "min": "Min",
    "max": "Max",
    "std": "StdDev",
    "stddev": "StdDev",
    "var": "Var",
}
# AUTONAME suffixes of statistics with no SQL here: the keyword, as SAS's
# page for the OUTPUT statement says, where a run makes that name. A run
# makes `x_StdDev` of `std=` too. `skewness`, `kurtosis` and `prt` come out
# under another word: left unread.
AUTONAME_COLUMNS = {
    w.lower(): w
    for w in "Range StdErr CV Skew Kurt Mode USS CSS LCLM UCLM t "
    "Probt SumWgt".split()
} | {"std": "StdDev", "stddev": "StdDev"}
_BRACKETS = r"(?:[^()]|\((?:[^()]|\([^()]*\))*\))*"
IDGROUP = re.compile(rf"(?i)\bid(?:group|grp)\s*\(({_BRACKETS})\)")
PICKS = re.compile(
    r"(?i)\s*(?:(?:(?:min|max)\s*\([^()]*\)|missing|obs|last)\s+)*"
    r"out\s*(?:[\[{]\s*(\d+)\s*[\]}])?\s*\(([^()]*)\)\s*=([\w\s]*)"
)
QUANTILES = re.compile(r"median|p\d{1,2}|q[13]|qrange", re.IGNORECASE)
# statistics of one analysis variable that have no SQL here
NO_SQL = {
    "range", "stderr", "cv", "skewness", "skew", "kurtosis", "kurt",
    "mode", "uss", "css", "lclm", "uclm", "t", "probt", "prt", "sumwgt",
}  # fmt: skip
PRINT_ONLY = {
    "noprint", "print", "printalltypes", "maxdec", "fw", "nonobs", "order",
    "descend", "ordered", "sumsize", "threads", "nothreads", "alpha",
    "qmethod", "qntldef", "nolabels", "labels", "exclnpwgt", "nway",
    "missing", "vardef", "data", "range", "css", "uss", "cv", "stderr",
    "skewness", "skew", "kurtosis", "kurt", "t", "prt", "probt", "lclm",
    "uclm", "clm", "mode", "sumwgt", "median", "q1", "q3", "qrange",
    "p1", "p5", "p10", "p25", "p50", "p75", "p90", "p95", "p99",
    *AUTONAME,
}  # fmt: skip
VARDEFS = {
    "df": "samp",
    "wdf": "samp",
    "n": "pop",
    "weight": "pop",
    "wgt": "pop",
}
SPEC = re.compile(
    r"([A-Za-z_]\w*)\s*(?:\(([^()]*)\))?\s*=\s*"
    r"((?:[A-Za-z_]\w*(?!\w)(?!\s*(?:\([^()]*\))?\s*=)\s*)*)"
)


@dataclass(frozen=True)
class Spec:
    """One `statistic(variables)=names` of an output statement."""

    statistic: str
    variables: tuple[str, ...]
    names: tuple[str, ...]


@dataclass(frozen=True)
class Output:
    """A PROC MEANS OUTPUT statement and what it writes.

    The picked field holds the columns IDGROUP makes, each with the variable it
    reads, or None for a column that reads no source.
    """

    out: DataSet
    specs: tuple[Spec, ...]
    autoname: bool
    statement: Statement
    counted: tuple[str, ...] = ()
    # the columns IDGROUP makes, with the variable each reads, if any
    picked: tuple[tuple[str, str | None], ...] = ()


@dataclass(frozen=True)
class Setup:
    """What the PROC statement and the other statements say."""

    source: DataSet
    by: tuple[str, ...]
    classes: tuple[str, ...]
    allow_missing: frozenset[str]
    variables: tuple[str, ...] | None
    sets: tuple[tuple[int, ...], ...]
    divisor: str
    where: exp.Expression | None
    ids: tuple[str, ...] = ()
    freq: tuple[str, ...] = ()
    # the WEIGHT variable, and by lower-cased name those of VAR / WEIGHT=
    weight: tuple[str, ...] = ()
    weights: dict[str, str] = field(default_factory=dict)

    def reads(self, statistic: str, variable: str) -> list[str]:
        """Lists the columns a statistic reads for a variable.

        A variable's own weight is used when it has one, and the shared weight
        otherwise.

        Args:
            statistic: the statistic keyword, such as mean or sum.
            variable: the variable the statistic is taken over.

        Returns:
            the column names the statistic reads, including its weight and FREQ
            columns.
        """
        own = self.weights.get(variable.lower())
        weight = [own] if own else list(self.weight)
        return statistic_reads(statistic, variable, weight, list(self.freq))


_COUNTS = ("levels", "ways")


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a PROC MEANS or SUMMARY block for lineage.

    Args:
        block: The DI block to translate.
        ctx: The translation context for this job.

    Returns:
        A Result for the block, or None if it is not a PROC MEANS or SUMMARY.
    """
    if block.kind not in {"proc means", "proc summary"}:
        return None
    if not any(s.keyword == "output" for s in block.statements):
        return proc_parts.only_prints(block)
    try:
        return _means(block, ctx)
    except Refused as why:
        reason = str(why)
    if ctx.for_lineage:
        try:
            with for_columns():
                return _means(block, ctx)
        except Refused as why:
            reason = str(why)
    return ctx.stubbed(block.statements, reason)


def _means(block: Block, ctx: Context) -> Result:
    """Builds one step for each OUTPUT statement of a block.

    Args:
        block: The PROC MEANS or SUMMARY block.
        ctx: The translation context for this job.

    Returns:
        A Result holding one step for each OUTPUT statement.
    """
    proc = proc_parts.parse_proc(block)
    setup = _setup(proc, ctx)
    outputs = [_output(p.body, p.statement) for p in proc.all("output")]
    steps = []
    for index, output in enumerate(outputs):
        others = {o.statement.index for o in outputs if o is not output}
        statements = tuple(
            s for s in block.statements if s.index not in others
        )
        tree = output.out.shape(_query(setup, output))
        steps.append(ctx.make_step(output.out.table, tree, statements))
    return Result(steps=steps)


def _setup(proc: Proc, ctx: Context) -> Setup:
    """Reads the PROC MEANS options and statements into a Setup.

    Args:
        proc: The parsed PROC MEANS block.
        ctx: The translation context for this job.

    Returns:
        The Setup describing the source, groupings, statistics and filters.

    Raises:
        Refused: when data= is missing or vardef is not translated.
    """
    for key, _ in proc.options:
        if key not in PRINT_ONLY:
            report = refuse if key in ROWS_ONLY else _unknown
            report(
                f"the option {key} of proc {proc.block.kind[5:]} "
                "is not translated"
            )
    data = proc.option("data")
    if not data:
        raise Refused(
            "proc means has no data=, so it reads the last table made"
        )
    divisor = (proc.option("vardef") or "df").lower()
    if divisor not in VARDEFS:
        raise Refused(f"vardef={divisor} is not translated")
    handled = {"class", "var", "by", "types", "ways", "where", "output",
               "format", "label", "attrib"}  # fmt: skip
    for part in proc.parts:
        if part.word in {"weight", "freq"} and only_columns():
            continue
        if part.word in {"weight", "freq"}:
            raise Refused(
                f"the {part.word} statement changes every statistic, and "
                "weighted statistics are not translated"
            )
        if part.word not in handled:
            report = refuse if part.word == "id" else _stop
            report(
                f"the {part.word} statement of proc means is not translated"
            )
    source = dataset_options.parse(data)
    if only_columns():
        proc = _listed(proc, source, ctx)
    classes, allow = _classes(proc)
    for part in proc.all("format"):
        shown = {w.lower() for w in part.body.split()}
        used = shown & {c.lower() for c in classes}
        if used:
            refuse(
                f"the format statement formats the class variable "
                f"{sorted(used)[0]}, and SAS groups by the formatted value"
            )
    variables = _variables(proc)
    weight, freq = (
        tuple(
            n for p in proc.all(word) for n in proc_parts.names(p.body, word)
        )
        for word in ("weight", "freq")
    )
    weights = _own_weights(proc)
    by = tuple(_by(proc))
    ids = tuple(
        n for p in proc.all("id") for n in proc_parts.names(p.body, "id")
    )
    if variables is None and only_columns():
        variables = _numeric(
            source,
            ctx,
            proc.block.statements[0],
            {*by, *classes, *ids, *weight, *freq, *weights.values()},
        )
    return Setup(
        source,
        by,
        classes,
        allow,
        variables,
        _sets(proc, classes),
        VARDEFS[divisor],
        proc_parts.where_of(proc),
        ids,
        freq,
        weight,
        weights,
    )


def _own_weights(proc: Proc) -> dict[str, str]:
    """Maps each var column to its weight= variable.

    Only the columns of the var statement are read.

    Args:
        proc: The parsed PROC MEANS block.

    Returns:
        The weight variable of each var column, keyed by lowercase column name.

    Raises:
        Refused: for a var statement option that is not weight=.
    """
    found: dict[str, str] = {}
    for part in proc.all("var"):
        listed, slash, options = part.body.partition("/")
        if not slash:
            continue
        weight = re.fullmatch(
            r"(?i)\s*weight\s*=\s*([A-Za-z_]\w*)\s*", options
        )
        if not weight:
            raise Refused("a var statement option that is not weight=")
        for name in proc_parts.names(listed, "var"):
            found[name.lower()] = weight[1]
    return found


def _unknown(reason: str) -> None:
    """Raises UnknownOption for an option not translated.

    Args:
        reason: Why the option is not translated.

    Raises:
        UnknownOption: always, with the reason given.
    """
    raise UnknownOption(reason)


def _stop(reason: str) -> None:
    """Raises Refused for a statement not translated.

    Args:
        reason: Why the statement is not translated.

    Raises:
        Refused: always, with the reason given.
    """
    raise Refused(reason)


def _held(source: DataSet, ctx: Context, at: Statement) -> Held | None:
    """The held state of a plain source read at a statement.

    Args:
        source: The dataset the statement reads.
        ctx: The translation context for this job.
        at: The statement that reads the source.

    Returns:
        What the source holds when read plainly at this statement, or None.
    """
    writer = ctx.writer_of(source.library, source.name)
    plain = source.keep is None and not source.drop and not source.rename
    return read_by(ctx, writer, at) if plain else None


def _listed(proc: Proc, source: DataSet, ctx: Context) -> Proc:
    """Replaces _numeric_ and similar keywords with column names.

    Only where the program states which variables the input has.

    Args:
        proc: The parsed PROC MEANS block.
        source: The dataset the proc reads.
        ctx: The translation context for this job.

    Returns:
        The PROC with those keywords written out, or unchanged if the input is
        unknown.
    """
    seen = _held(source, ctx, proc.block.statements[0])
    if seen is None:
        return proc
    parts = []
    for part in proc.parts:
        main, slash, options = part.body.partition("/")
        if part.word in {"class", "var", "by", "id"} and "_" in main:
            found = written_out(main.split(), seen)
            if found is not None:
                named = [seen.variables[k].name for k in found]
                part = replace(part, body=" ".join(named) + slash + options)
        parts.append(part)
    return replace(proc, parts=tuple(parts))


def _numeric(
    source: DataSet, ctx: Context, at: Statement, taken: set[str]
) -> tuple[str, ...] | None:
    """Lists the numeric variables that no other statement names.

    This is what SAS analyses when there is no var statement.

    Args:
        source: The dataset the proc reads.
        ctx: The translation context for this job.
        at: The statement that reads the source.
        taken: The names that other statements of the proc name, in any case.

    Returns:
        The names of the numeric columns, or None if the input's kinds are not
        all known.
    """
    seen = _held(source, ctx, at)
    if seen is None or any(v.kind is None for v in seen.variables.values()):
        return None
    taken = {n.lower() for n in taken}
    return tuple(
        v.name
        for key, v in seen.variables.items()
        if v.kind == "num" and key not in taken
    )


def _classes(proc: Proc) -> tuple[tuple[str, ...], frozenset[str]]:
    """Reads class variables and those that allow missing values.

    Args:
        proc: The parsed PROC MEANS block.

    Returns:
        The class variable names, and the lowercase names that allow missing
        values.

    Raises:
        Refused: for a class option that is not translated.
    """
    names: list[str] = []
    allow: set[str] = set()
    everyone = proc.has("missing")
    for part in proc.all("class"):
        listed, _, options = part.body.partition("/")
        found = proc_parts.names(listed, "class")
        words = options.lower().split()
        for word in words:
            if word not in {"missing", "ascending", "descending"} and not (
                word.startswith("order=")
            ):
                raise Refused(f"class option {word} is not translated")
        names += found
        if "missing" in words or everyone:
            allow |= {n.lower() for n in found}
    if everyone:
        allow |= {n.lower() for n in names}
    return tuple(names), frozenset(allow)


def _variables(proc: Proc) -> tuple[str, ...] | None:
    """Reads the names of the var statement's columns.

    Args:
        proc: The parsed PROC MEANS block.

    Returns:
        The var column names, or None when there is no var statement.

    Raises:
        Refused: when a var statement has options such as weight=.
    """
    parts = proc.all("var")
    if not parts:
        return None
    if any("/" in p.body for p in parts):
        refuse("a var statement with options (weight=) is not translated")
    return tuple(
        n
        for p in parts
        for n in proc_parts.names(p.body.partition("/")[0], "var")
    )


def _by(proc: Proc) -> list[str]:
    """Reads the BY variable names and refuses notsorted order.

    Args:
        proc: The parsed PROC MEANS block.

    Returns:
        The BY variable names, in the order written.

    Raises:
        Refused: for notsorted in the by statement.
    """
    found: list[str] = []
    for part in proc.all("by"):
        words = part.body.split()
        if any(w.lower() == "notsorted" for w in words):
            raise Refused("notsorted in the by statement")
        found += proc_parts.names(
            " ".join(w for w in words if w.lower() != "descending"), "by"
        )
    return found


def _sets(proc: Proc, classes: tuple[str, ...]) -> tuple[tuple[int, ...], ...]:
    """Lists the class-variable groups PROC MEANS writes.

    Each group is a tuple of class positions; the empty tuple is the grand
    total.

    Args:
        proc: The parsed PROC MEANS block.
        classes: The class variable names, in order.

    Returns:
        One tuple of class positions for each type or combination to write.

    Raises:
        Refused: for types or ways with no class statement, a ways statement
            with no number, or nway with no class statement.
    """
    n = len(classes)
    types, ways = proc.all("types"), proc.all("ways")
    if (types or ways) and not classes:
        raise Refused("types or ways with no class statement")
    if proc.has("nway") and not classes:
        # it picks rows and adds no column
        refuse("nway with no class statement")
    if types:
        wanted = []
        for word in (
            " ".join(p.body for p in types).replace("( )", "()").split()
        ):
            if word == "()":
                wanted.append(())
                continue
            wanted.append(
                tuple(_position(w, classes) for w in word.split("*"))
            )
        return tuple(tuple(sorted(set(w))) for w in wanted)
    if ways:
        counts = [int(w) for p in ways for w in re.findall(r"\d+", p.body)]
        if not counts:
            raise Refused("a ways statement with no number")
        return tuple(
            c for k in counts for c in itertools.combinations(range(n), k)
        )
    if proc.has("nway"):
        return (tuple(range(n)),)
    return tuple(
        c for k in range(n + 1) for c in itertools.combinations(range(n), k)
    )


def _position(name: str, classes: tuple[str, ...]) -> int:
    """Finds the position of a class variable by name.

    Args:
        name: The variable name as written in the types statement.
        classes: The class variable names, in order.

    Returns:
        The index of the class variable named name.

    Raises:
        Refused: when name is not a class variable.
    """
    for i, c in enumerate(classes):
        if c.lower() == name.strip().lower():
            return i
    raise Refused(f"{name} in the types statement is not a class variable")


def _output(body: str, statement: Statement) -> Output:
    """Reads one OUTPUT statement into an Output.

    Args:
        body: The text of the OUTPUT statement after its keyword.
        statement: The source statement the OUTPUT belongs to.

    Returns:
        The Output for the statement, with its dataset, statistics and options.

    Raises:
        Refused: for an output statement with no out=, or an option or part
            that is not read.
    """
    main, _, options = body.partition("/")
    found = re.search(r"\bout\s*=\s*", main, re.IGNORECASE)
    if not found:
        raise Refused(
            "an output statement with no out=, so a table named DATAn"
        )
    text, end = dataset_options.take_dataset(main, found.end())
    out = dataset_options.parse(text, prefixes=True)
    rest = main[: found.start()] + " " + main[end:]
    picked: list[tuple[str, str | None]] = []
    if only_columns():
        for group in IDGROUP.finditer(rest):
            picked += _picked(group[1])
        rest = expand_ranges(IDGROUP.sub(" ", rest))
    specs = []
    for match in SPEC.finditer(rest):
        kind, variables, names = match.groups()
        specs.append(
            Spec(
                _statistic(kind),
                tuple(proc_parts.names(variables or "", "output variables")),
                tuple(names.split()),
            )
        )
    left = " ".join(SPEC.sub(" ", rest).split())
    if left:
        raise Refused(f"the output statement part `{left}` is not read")
    words = options.lower().split()
    for word in words:
        if word in {"levels", "ways"}:
            refuse(f"the output option {word} is not translated")
        elif word not in {
            "autoname",
            "autolabel",
            "inherit",
            "noinherit",
            "keeplen",
        }:
            raise Refused(f"the output option {word} is not translated")
    more = tuple(f"_{w[:-1].upper()}_" for w in words if w in _COUNTS)
    return Output(
        out,
        tuple(specs),
        "autoname" in words,
        statement,
        more,
        tuple(picked),
    )


def _picked(body: str) -> list[tuple[str, str | None]]:
    """Lists the columns one IDGROUP makes, with their variables.

    Each variable of out(...) gives a column under the name given or its own,
    with _1 to _n for out[n]. The condition that picks the row is not a source.

    Args:
        body: The text of one IDGROUP statement.

    Returns:
        Pairs of column name and the variable it reads, with None for the _OBS_
        columns.

    Raises:
        Refused: for an idgroup form that is not read, or whose names do not
            match the variables.
    """
    found = PICKS.fullmatch(body)
    if not found:
        raise Refused("a form of idgroup that is not read")
    count, listed, given = found.groups()
    variables = proc_parts.names(expand_ranges(listed), "idgroup")
    names = given.split()
    if names and len(names) != len(variables):
        raise Refused("idgroup names more or fewer columns than it picks")
    # whether SAS puts `_1` on the one name of `out[1]` is not stated
    if count and int(count) < 2:
        raise Refused("idgroup with out[1], whose names are not stated")
    suffixes = [f"_{i + 1}" for i in range(int(count))] if count else [""]
    columns: list[tuple[str, str | None]] = [
        (name + suffix, variable)
        for name, variable in zip(names or variables, variables)
        for suffix in suffixes
    ]
    if re.search(r"(?i)\bobs\b", body):
        # `_OBS_`, or `_OBS_1` and so on, as a run of SAS code shows
        obs = [f"_OBS_{s[1:]}" for s in suffixes] if count else ["_OBS_"]
        columns += [(name, None) for name in obs]
    return columns


def _statistic(word: str) -> str:
    """Checks a statistic keyword, refusing those not translated.

    Args:
        word: The statistic keyword as written.

    Returns:
        The lowercase keyword, when it is read.

    Raises:
        Refused: for a statistic or output form that is not translated.
    """
    low = word.lower()
    if low in AUTONAME:
        return low
    if QUANTILES.fullmatch(low):
        refuse(
            f"{low} is not translated: SAS's default quantile method "
            "(qntldef=5) differs from SQL's percentiles"
        )
        return low
    unread = f"the statistic or output form {low} is not translated"
    if low not in NO_SQL:
        raise Refused(unread)
    refuse(unread)
    return low


def _col(name: str) -> exp.Column:
    """Builds a column reference qualified by the query alias.

    Args:
        name: The column name.

    Returns:
        A column expression for name under the shared query alias.
    """
    return exp.column(name, table=ALIAS)


def _measure(statistic: str, variable: str, divisor: str) -> exp.Expression:
    """Builds the SQL expression for one PROC MEANS statistic.

    The divisor picks the sample or population form of the variance and
    deviation.

    Args:
        statistic: The lowercase statistic keyword.
        variable: The column the statistic is computed over.
        divisor: The vardef divisor, either samp or pop.

    Returns:
        The SQL expression that computes the statistic over the column.
    """
    column = _col(variable)
    if statistic == "n":
        return exp.Count(this=column)
    if statistic == "nmiss":
        return exp.Sub(
            this=exp.Count(this=exp.Star()), expression=exp.Count(this=column)
        )
    if statistic in {"std", "stddev"}:
        return (exp.StddevSamp if divisor == "samp" else exp.StddevPop)(
            this=column
        )
    if statistic == "var":
        return (exp.Variance if divisor == "samp" else exp.VariancePop)(
            this=column
        )
    kinds = {"sum": exp.Sum, "mean": exp.Avg, "min": exp.Min, "max": exp.Max}
    if statistic in kinds:
        return kinds[statistic](this=column)
    # only a reading for columns comes here, so the name is never run
    return exp.Anonymous(this=statistic, expressions=[column])


def _columns(setup: Setup, output: Output) -> list[tuple[str, str, str]]:
    """Lists the name, statistic and variable of each column.

    Args:
        setup: the PROC setup, which holds the default variables.
        output: the OUTPUT statement whose statistic columns are listed.

    Returns:
        a list of (name, statistic, variable) tuples, one for each statistic
        column.

    Raises:
        Refused: when no variables are named, or a statistic's names do not
            match its variables in number.
    """
    found: list[tuple[str, str, str]] = []
    for spec in output.specs:
        variables = spec.variables or setup.variables
        if variables is None:
            raise Refused(
                "the output statement needs a var statement, or variables "
                "after each statistic"
            )
        # SAS writes only the columns named; what AUTONAME does with the
        # rest is not shown
        if only_columns() and not output.autoname and spec.names:
            variables = variables[: len(spec.names)]
        if spec.names and len(spec.names) != len(variables):
            raise Refused(
                f"{spec.statistic}= names {len(spec.names)} variables for "
                f"{len(variables)}"
            )
        for i, variable in enumerate(variables):
            if spec.names:
                name = spec.names[i]
            elif output.autoname:
                name = f"{variable}_{_auto_suffix(spec.statistic)}"
            else:
                name = variable
            found.append((name, spec.statistic, variable))
    return found


def _auto_suffix(statistic: str) -> str:
    """Gives the AUTONAME suffix for a statistic keyword.

    SAS's OUTPUT statement page says AUTONAME appends the statistic keyword to
    the input variable name, so min(x)= with AUTONAME gives x_Min. The page
    does not say whether std and stddev give _Std or _StdDev, so those are
    refused, as is any statistic whose suffix is not known. A quantile's
    keyword is its suffix.

    Args:
        statistic: the statistic keyword, such as min or p50.

    Returns:
        the suffix to append to the variable name.

    Raises:
        Refused: for std, stddev, or a statistic with no SQL form, whose suffix
            is not known.
    """
    if QUANTILES.fullmatch(statistic):
        return statistic.capitalize()
    if only_columns() and statistic in AUTONAME_COLUMNS:
        return AUTONAME_COLUMNS[statistic]
    if statistic in {"std", "stddev"} or statistic in NO_SQL:
        raise Refused(
            f"autoname with {statistic}=: SAS's page for the OUTPUT "
            "statement does not give the name it makes for it"
        )
    return AUTONAME[statistic]


def _query(setup: Setup, output: Output) -> exp.Select:
    """Builds the SELECT for one OUTPUT statement.

    Args:
        setup: the PROC setup that holds the variables and groupings.
        output: the OUTPUT statement to turn into a query.

    Returns:
        a SELECT for the output, with each counted column added as the literal
        1.
    """
    if not output.specs and not output.picked:
        query = _default_rows(setup, output)
    else:
        measures = _columns(setup, output)
        query = _select(setup, output, measures, None)
    # `_LEVEL_` and `_WAY_` read no column
    for name in output.counted:
        query = query.select(exp.alias_(exp.Literal.number(1), name))
    return query


def _default_rows(setup: Setup, output: Output) -> exp.Select:
    """Builds the output rows when no statistic is named.

    Args:
        setup: the PROC setup that holds the variables and groupings.
        output: the OUTPUT statement that has no statistics.

    Returns:
        a SELECT over the default statistics, each labelled in _STAT_.

    Raises:
        Refused: when no var statement is given, or a column name is used
            twice.
    """
    if setup.variables is None:
        raise Refused(
            "an output statement with no statistics needs a var statement"
        )
    stat = "_STAT_"
    queries = []
    for label in DEFAULT_STATS:
        measures = [(v, label.lower(), v) for v in setup.variables]
        queries.append(_select(setup, output, measures, label))
    union = queries[0]
    for query in queries[1:]:
        union = exp.Union(this=union, expression=query, distinct=False)
    names = _head(setup) + ["_TYPE_", "_FREQ_", stat, *setup.variables]
    clash = _clashes(names)
    if clash:
        raise Refused(f"the name {clash} is used twice in the output data set")
    outer = exp.select(*[exp.column(n, table="stats") for n in names]).from_(
        exp.Subquery(
            this=union, alias=exp.TableAlias(this=exp.to_identifier("stats"))
        )
    )
    return outer


def _head(setup: Setup) -> list[str]:
    """Lists the BY, CLASS and ID variables in order.

    Args:
        setup: the PROC setup that holds the BY, CLASS and ID variables.

    Returns:
        the BY, CLASS and ID variable names, in that order.
    """
    return [*setup.by, *setup.classes, *setup.ids]


def _clashes(names: list[str]) -> str:
    """Finds the first repeated name, ignoring case.

    Args:
        names: the output column names, in the order they are written.

    Returns:
        the first name that repeats an earlier one, or an empty string when
        none does.
    """
    seen: set[str] = set()
    for name in names:
        if name.lower() in seen:
            return name
        seen.add(name.lower())
    return ""


def _select(
    setup: Setup,
    output: Output,
    measures: list[tuple[str, str, str]],
    stat_label: str | None,
) -> exp.Select:
    """Builds the SELECT for one set of statistic columns.

    Args:
        setup: the PROC setup that holds the variables, groupings and source.
        output: the OUTPUT statement whose picked variables are added.
        measures: the (name, statistic, variable) tuples of the statistic
            columns.
        stat_label: the label written to _STAT_, or None when there is no
            _STAT_ column.

    Returns:
        a SELECT grouped by the chosen class combinations.

    Raises:
        Refused: when a column name is used twice in the output data set.
    """
    names = [*_head(setup), "_TYPE_", "_FREQ_"]
    if stat_label:
        names.append("_STAT_")
    names += [name for name, _, _ in measures]
    names += [name for name, _ in output.picked]
    clash = _clashes(names)
    if clash:
        raise Refused(f"the name {clash} is used twice in the output data set")
    used = [
        *setup.by,
        *setup.classes,
        *setup.ids,
        *(c for _, s, v in measures for c in setup.reads(s, v)),
        *(v for _, v in output.picked if v),
        *setup.freq,
    ]
    relation = setup.source.relation(list(dict.fromkeys(used)), setup.where)
    sets = setup.sets
    active = {i for s in sets for i in s}
    items: list[exp.Expression] = [_col(b) for b in setup.by]
    for i, name in enumerate(setup.classes):
        items.append(
            _col(name) if i in active else exp.alias_(exp.Null(), name)
        )
    # which row of the group an ID value comes from is not certain
    items += [exp.alias_(exp.Max(this=_col(n)), n) for n in setup.ids]
    items.append(exp.alias_(_type(setup, sets), "_TYPE_"))
    items.append(exp.alias_(_counted(setup), "_FREQ_"))
    if stat_label:
        items.append(exp.alias_(exp.Literal.string(stat_label), "_STAT_"))
    for name, statistic, variable in measures:
        reads = setup.reads(statistic, variable)
        value = (
            _unrun(statistic, reads)
            if len(reads) > 1
            else _measure(statistic, variable, setup.divisor)
        )
        items.append(exp.alias_(value, name))
    for name, variable in output.picked:
        value = _unrun("idgroup", [variable]) if variable else exp.Null()
        items.append(exp.alias_(value, name))
    query = exp.select(*items).from_(relation)
    wanted = [
        exp.Not(this=exp.Is(this=_col(c), expression=exp.Null()))
        for c in setup.classes
        if c.lower() not in setup.allow_missing
    ]
    if wanted:
        query = query.where(exp.and_(*wanted))
    return _grouped(query, setup, sets)


def _unrun(word: str, columns: list[str]) -> exp.Expression:
    """Builds a placeholder call that is never evaluated.

    It records what a reading of the given columns holds, so the trail can name
    the columns without running the reading.

    Args:
        word: the name of the reading, such as sum or idgroup.
        columns: the columns the reading takes its values from.

    Returns:
        an anonymous function call over the columns.
    """
    return exp.Anonymous(this=word, expressions=[_col(c) for c in columns])


def _counted(setup: Setup) -> exp.Expression:
    """Builds the expression for the _FREQ_ column.

    Args:
        setup: the PROC setup that holds the FREQ variables, if any.

    Returns:
        the sum of the FREQ variables when there are any, or COUNT(*)
        otherwise.
    """
    if setup.freq:
        return _unrun("sum", list(setup.freq))
    return exp.Count(this=exp.Star())


def _type(setup: Setup, sets: list[tuple[int, ...]]) -> exp.Expression:
    """Builds the expression for the _TYPE_ column.

    It encodes which class variables each grouping set uses, so one value
    identifies the grouping.

    Args:
        setup: the PROC setup that holds the CLASS variables.
        sets: the grouping sets, each a tuple of CLASS variable positions.

    Returns:
        an expression that gives the _TYPE_ value for the grouping.
    """
    n = len(setup.classes)
    if len(sets) == 1:
        return exp.Literal.number(sum(2 ** (n - 1 - i) for i in sets[0]))
    parts = [
        exp.Mul(
            this=exp.Paren(
                this=exp.Sub(
                    this=exp.Literal.number(1),
                    expression=exp.Grouping(expressions=[_col(c)]),
                )
            ),
            expression=exp.Literal.number(2 ** (n - 1 - i)),
        )
        for i, c in enumerate(setup.classes)
    ]
    total = parts[0]
    for part in parts[1:]:
        total = exp.Add(this=total, expression=part)
    return exp.Paren(this=total)


def _grouped(
    query: exp.Select, setup: Setup, sets: list[tuple[int, ...]]
) -> exp.Select:
    """Adds the GROUP BY for the class combinations.

    Args:
        query: the SELECT to group.
        setup: the PROC setup that holds the BY and CLASS variables.
        sets: the grouping sets, each a tuple of CLASS variable positions.

    Returns:
        the query with its GROUP BY added, as a plain group or as grouping
        sets.
    """
    by = [_col(b) for b in setup.by]
    if len(sets) == 1:
        columns = by + [_col(setup.classes[i]) for i in sets[0]]
        if columns:
            query = query.group_by(*columns)
        return query
    tuples = [
        exp.Tuple(
            expressions=[*(c.copy() for c in by)]
            + [_col(setup.classes[i]) for i in s]
        )
        for s in sets
    ]
    group = exp.Group(expressions=[exp.GroupingSets(expressions=tuples)])
    query.set("group", group)
    return query
