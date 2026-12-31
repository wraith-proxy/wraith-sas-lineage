"""Output tables of input-reporting procedures, read from the step.

These are the procedures that report on their input: PROC UNIVARIATE, FREQ,
TABULATE, CONTENTS, COMPARE, CORR, and ODS OUTPUT.

A column is computed from the analysis variable, or from the variables of
the table request, and the WEIGHT and FREQ columns behind it, as PROC MEANS
has it (`proc_reshape`). A step, or an output, that cannot be read for
certain gives no report, so its table keeps the Gap of a step not read.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    LineageChain,
    StepType,
    Table,
)
from sas_lineage.parser.blocks import _mask_strings
from sas_lineage.parser.extractors._factory import new_column
from sas_lineage.parser.extractors.proc_reshape import (
    Options,
    names_of,
    options_after,
    statistic_reads,
)
from sas_lineage.parser.extractors.var_lists import (
    expand_ranges,
    written_out,
)
from sas_lineage.parser.procedure_step import (
    PROC,
    Name,
    ProcStep,
    Report,
    Shape,
    first_word,
    head_options,
    option_at,
    option_names,
    output_table,
    report_of,
    stops_at_by,
    table_name,
    typed_input,
)
from sas_lineage.parser.procedure_tables import read_procedure
from sas_lineage.parser.report_columns import (
    AGREEMENT,
    COMPARE_HARMLESS,
    CONTENTS_HARMLESS,
    CONTENTS_OUT,
    CORR_BY_VARIABLE,
    CORR_CROSS,
    CORR_HARMLESS,
    CORR_MATRIX,
    CORR_ODS,
    CORR_ODS_HARMLESS,
    CORR_PAIRS,
    CROSSTAB_ADDS,
    CROSSTAB_DROPS,
    CURVES,
    EXACT_ADDS,
    FREQ_2X2,
    FREQ_COMPUTES,
    FREQ_GROUPS,
    FREQ_HARMLESS,
    FREQ_LARGER,
    FREQ_LIMITS,
    FREQ_OUTPUT,
    FREQ_SHOWN,
    FREQ_SQUARE,
    FREQ_STRATA,
    FREQ_TESTED,
    HISTOGRAM_HARMLESS,
    LIST_DROPS,
    MEANS_DEFAULT,
    MEANS_HARMLESS,
    MEANS_STATISTICS,
    MEANS_SUMMARY,
    ODS_FREQ,
    ODS_HISTOGRAM,
    ODS_ONE_WAY,
    ODS_UNIVARIATE,
    OUTKERNEL,
    TABULATE_HARMLESS,
    TABULATE_STATISTICS,
    TABULATE_UNNAMED,
    UNIVARIATE_HARMLESS,
    UNIVARIATE_LIMITS,
    UNIVARIATE_OUTTABLE,
    UNIVARIATE_STATISTICS,
)
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.secrets import cut
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.tables import ODS_QUALIFIER

_CONTENTS = re.compile(r"contents\b(?!\s*=)", re.I)
_DATA = re.compile(r"\bdata\s*=\s*([A-Za-z_][\w.]*)", re.I)
_UNFILLED = re.compile(r"[&%][A-Za-z_]")
# how PROC CORR fits, which names no column: a macro call may give it
_SOLVER = re.compile(
    r"\b(polychoric|polyserial)\s*\("
    r"(?:\s*(?:converge|maxiter|ngroups)\s*=\s*[^\s()]+)*\s*\)",
    re.I,
)


def read_reports(
    block: str, before: str = "", shape: Shape = lambda table: None
) -> dict[Name, Report]:
    """Reads the reports of the tables a step in a block writes.

    Only reports that hold columns, more text or stops are kept. Macro
    variables in the block must already be filled in.

    Args:
        block: The SAS code of the block to read, with its macro variables
            filled in.
        before: Code that comes before the step, read for label statements.
        shape: Gives the known shape of a table, or None where there is none.

    Returns:
        The reports keyed by the table each one describes, for the tables the
        step writes.
    """
    step = _step(block, before, shape)
    if step is None:
        return {}
    read = _READERS.get(step.proc, read_procedure)
    return {
        table: report
        for table, report in read(step)
        if report.columns or report.more or report.stops
    }


def hops(
    report: Report,
    target: Table,
    mint: Callable[[str, str], Table],
    job_id: str,
    step: str,
) -> tuple[list[Table], list[Column], list[LineageChain]]:
    """Builds the source tables, columns and hops of a report.

    Each column of the report gets a hop from every input column it is computed
    from.

    Args:
        report: The report whose columns are traced back to their inputs.
        target: The table that the report's columns belong to.
        mint: Makes the table for the name pair of an input.
        job_id: The ID of the job that the step belongs to.
        step: The name of the step within the job.

    Returns:
        The source tables, the columns involved and the lineage chains between
        them.
    """
    sources: dict[str, Table] = {}
    columns: list[Column] = []
    lineage: list[LineageChain] = []
    inputs = [(report.source, report.columns), *report.beside]
    for name in report.columns:
        made = new_column(target.id, name)
        columns.append(made)
        for table, column, logic in dict.fromkeys(
            (table, column, logic)
            for table, reading in inputs
            for column, logic in reading.get(name, [])
        ):
            source = mint(*table)
            sources[source.id] = source
            read = new_column(source.id, column)
            columns.append(read)
            lineage.append(
                LineageChain(
                    id=make_hop_id(job_id, made.id, read.id),
                    mart_column_id=made.id,
                    source_column_id=read.id,
                    chain_order=1,
                    job_id=job_id,
                    step_name=step,
                    step_type=StepType.OTHER,
                    transformation_logic=logic,
                    evidence=Evidence.PARSED_SQL,
                )
            )
    return list(sources.values()), columns, lineage


def _step(block: str, before: str, shape: Shape) -> ProcStep | None:
    """Makes the ProcStep for the procedure in a block, if any.

    A block that still holds unfilled macro references is skipped, except for
    procedures whose output does not depend on their input.

    Args:
        block: The SAS code of the block to read.
        before: Code that comes before the step, read for label statements.
        shape: Gives the known shape of a table, or None where there is none.

    Returns:
        The step, or None when no procedure is found or its inputs are not
        known.
    """
    statements = [
        text
        for s in split_statements("", block)
        if (
            text := blank_comments(s.text, statement_start=True)
            .strip()
            .removesuffix(";")
            .strip()
        )
    ]
    for i, statement in enumerate(statements):
        if proc := PROC.match(statement) or _CONTENTS.match(statement):
            break
    else:
        return None
    body = statements[i:]
    body[0] = _SOLVER.sub(r"\1", body[0])
    # a `contents` that comes by itself is one of PROC DATASETS
    name = proc[1].upper() if proc.re is PROC else "DATASETS"
    source, given = ("", ""), Options()
    # what these write does not depend on the input
    # nor do those of PROC PLAN and FORMAT
    if name not in ("CONTENTS", "DATASETS", "PLAN", "FORMAT"):
        if any(_UNFILLED.search(_unquoted(s)) for s in body):
            return None
        # PROC COMPARE names its two inputs itself
        if name != "COMPARE":
            data = _DATA.search(body[0])
            if data is None:
                return None
            source = table_name(data[1])
            given = options_after(body[0][data.end() :])
            if given is None:
                return None
    return ProcStep(
        name, body, source, given, *_ods(statements), before, shape
    )


_ODS = re.compile(r"ods\s+output\s+(.+)", re.I | re.S)
ODS_CANCEL = re.compile(
    r"\bods\s+(?:output\s+(?:close|clear)|_all_\s+close)\b", re.I
)
_PAIR = re.compile(
    r"\s*([A-Za-z_]\w*)\s*=\s*([A-Za-z_][\w.]*(?:\s*\((?:[^()]|\([^()]*\))*\))?)"
)


def _ods(statements: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """Maps ODS table names to their output tables and options.

    A cancel statement clears what came before it. Options go with each ODS
    table name, as in `OneWayFreqs(persist=run)=o`.

    Args:
        statements: The statements of the step, in order.

    Returns:
        Two dicts: the output table of each ODS name, and the options of each
        qualified ODS name.
    """
    sent: dict[str, str] = {}
    qualified: dict[str, str] = {}
    for statement in statements:
        if ODS_CANCEL.match(statement):
            sent.clear()
            qualified.clear()
        elif found := _ODS.match(statement):
            for name, options in re.findall(
                r"(\w+)\s*" + ODS_QUALIFIER.pattern, found[1]
            ):
                qualified[name.lower()] = options
            for name, target in _PAIR.findall(ODS_QUALIFIER.sub("", found[1])):
                sent[name.lower()] = target
    return sent, qualified


def _ods_report(
    step: ProcStep,
    name: str,
    columns: dict[str, list[tuple[str, str]]],
    known: frozenset[str],
    request: str = "",
    more: str = "",
) -> Iterator[tuple[Name, Report]]:
    """Yields the report of one ODS table's output.

    Args:
        step: The procedure step that holds the ODS statements.
        name: The ODS table name to report on.
        columns: The columns of the report, each with the columns it reads.
        known: The statistic names this report treats as known.
        request: Extra text of the ODS request, read with the options.
        more: Notes on what is not known, to add to the report.

    Yields:
        The output table name and its report, when the ODS table has an output
        table.
    """
    found = output_table(step.ods[name])
    request += f" {step.qualified.get(name, '')}"
    if found and (
        report := report_of(step, columns, found[1], known, request, more)
    ):
        yield found[0], report


def _listed(
    made: str, computed: str, reads: list[str]
) -> dict[str, list[tuple[str, str]]]:
    """Columns of one ODS table, keyed by the columns they read.

    Args:
        made: Space-separated names of columns made with no source.
        computed: Space-separated names of columns computed from the reads.
        reads: The columns that each computed column is taken from.

    Returns:
        Columns keyed by upper-case name, each with its (column, logic) reads.
    """
    columns: dict[str, list[tuple[str, str]]] = {
        name.upper(): [] for name in made.split()
    }
    for name in computed.split():
        columns[name.upper()] = [(column, name) for column in reads]
    return columns


def _unquoted(text: str) -> str:
    """Blanks out quoted strings in SAS text.

    Args:
        text: The SAS text to clean.

    Returns:
        The text with each quoted string replaced by a space.
    """
    return re.sub(r"'[^']*'|\"[^\"&%]*\"", " ", text)


def _copied(names: list[str]) -> dict[str, list[tuple[str, str]]]:
    """Maps each name to a copy of itself.

    Args:
        names: The column names to copy.

    Returns:
        Each name mapped to a single (name, name) read of itself.
    """
    return {name: [(name, name)] for name in names}


# -- PROC UNIVARIATE


class _Analysis(NamedTuple):
    """The BY, CLASS, VAR, WEIGHT and FREQ lists of a procedure.

    Fields are groups (BY then CLASS names, as written), variables, weights and
    freq. The reads method gives the (column, logic) pairs that a statistic
    reads.
    """

    groups: list[str]  # BY then CLASS: written as they are
    variables: list[str]
    weights: list[str]
    freq: list[str]

    def reads(
        self, statistic: str, variables: list[str], logic: str
    ) -> list[tuple[str, str]]:
        """Lists the columns a statistic reads from variables.

        Args:
            statistic: The statistic name.
            variables: The variables the statistic reads.
            logic: The logic text recorded for each column read.

        Returns:
            Each column the statistic reads, paired with the logic text.
        """
        return [
            (column, logic)
            for variable in variables
            for column in statistic_reads(
                statistic, variable, self.weights, self.freq
            )
        ]


def _classless(statement: str) -> str:
    """Strips options from a CLASS statement, leaving the rest.

    Strings in the statement are masked first, so a slash inside quotes does
    not count.

    Args:
        statement: The statement to clean.

    Returns:
        The statement cut before its slash, or unchanged when it is not a CLASS
        statement.
    """
    if first_word(statement) != "class":
        return statement
    return _unbracketed(_mask_strings(statement)).partition("/")[0]


def _lists(
    statements: list[str], words: tuple[str, ...]
) -> list[list[str]] | None:
    """The variable list of each statement of ``words``.

    Args:
        statements: The statements of the step.
        words: The first word of each statement asked for.

    Returns:
        A list for each word, or None where one cannot be written out.
    """
    found = [names_of(statements, word) for word in words]
    written = [names for names in found if names is not None]
    return written if len(written) == len(found) else None


def _univariate(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the reports of the tables a PROC UNIVARIATE writes.

    Args:
        step: The PROC UNIVARIATE step to read.

    Yields:
        The table name and its report, for each table the step writes.
    """
    statements = [_classless(s) for s in step.statements]
    lists = _lists(statements, ("by", "class", "var", "weight", "freq"))
    if lists is None:
        return
    by, classed, variables, weights, freq = lists
    analysis = _Analysis([*by, *classed], variables, weights, freq)
    for statement in step.statements[1:]:
        if first_word(statement) == "output":
            yield from _output(step, analysis, statement)
        elif first_word(statement) == "histogram":
            yield from _histogram(step, analysis, statement)
    yield from _univariate_ods(step, analysis)
    head = step.statements[0]
    if outtable := option_at(head, "outtable"):
        yield from _outtable(step, analysis, head[outtable.end() :])


def _univariate_ods(
    step: ProcStep, analysis: _Analysis
) -> Iterator[tuple[Name, Report]]:
    """Yields the ODS reports of a PROC UNIVARIATE step.

    Args:
        step: The PROC UNIVARIATE step to read.
        analysis: The BY, CLASS, VAR, WEIGHT and FREQ lists of the step.

    Yields:
        The table name and report for each ODS table the step sends output to.
    """
    identified = names_of(step.statements, "id")
    histograms = [
        s for s in step.statements[1:] if first_word(s) == "histogram"
    ]
    # with no VAR statement, HISTOGRAM names what it analyses
    variables = analysis.variables or names_of(histograms, "histogram")
    if identified is None or not variables:
        return
    reads = [*variables, *analysis.weights, *analysis.freq]
    request = " ".join(_body(s).partition("/")[2] for s in histograms)
    drawn = set(option_names(request))
    tables = dict(ODS_HISTOGRAM)
    if analysis.variables:
        tables |= ODS_UNIVARIATE
    for name in step.ods.keys() & tables.keys():
        fitted = name != "histogrambins"
        if name in ODS_HISTOGRAM and not (
            histograms and fitted == bool(drawn & CURVES)
        ):
            continue
        columns = _copied(analysis.groups)
        columns["VARNAME"] = [(v, v) for v in variables]
        columns |= _listed(*tables[name], reads)
        known = UNIVARIATE_HARMLESS
        if name in ODS_HISTOGRAM:
            known |= HISTOGRAM_HARMLESS
        if name in ("bins", "histogrambins"):
            point = "MidPoint"
            if "endpoints" in drawn:
                point = "MaxPoint" if "rtinclude" in drawn else "MinPoint"
            columns |= _listed("", point, reads)
        if name == "frequencies" and analysis.weights:
            columns |= _listed("", "WgtCount", reads)
        if name != "quantiles":
            known |= UNIVARIATE_LIMITS
        if name == "basicintervals":
            side = re.search(
                r"cibasic\s*\([^)]*\btype\s*=\s*(lower|upper)",
                step.statements[0],
                re.I,
            )
            if side:
                other = "UPPER" if side[1].lower() == "lower" else "LOWER"
                del columns[f"{other}CL"]
        if name == "extremeobs":
            for column in identified:
                for end in ("LOW", "HIGH"):
                    columns[f"{column}_{end}"] = [(column, column)]
            if analysis.freq:
                columns |= _listed("", "LowFreq HighFreq", analysis.freq)
        asked = request if name in ODS_HISTOGRAM else ""
        yield from _ods_report(step, name, columns, known, asked)


_KEY = re.compile(r"\b([A-Za-z_]\w*)\s*=")
_NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)"
# confidence limits of percentiles, on an `output` statement
_LIMITS = re.compile(
    r"\b(cipctldf|cipctlnormal|ciquantdf|ciquantnormal)\b"
    r"(?:\s*=?\s*\(([^()]*)\))?",
    re.I,
)
_POINTS = re.compile(
    rf"({_NUMBER})(?:\s+to\s+({_NUMBER})(?:\s+by\s+({_NUMBER}))?)?|[\s,]+",
    re.I,
)


def _output(
    step: ProcStep, analysis: _Analysis, statement: str
) -> Iterator[tuple[Name, Report]]:
    """Yields the report of an OUTPUT statement's table.

    Percentile and limit columns are named from PCTLPRE and PCTLNAME. Names
    that are not known are noted in the report.

    Args:
        step: The PROC UNIVARIATE step to read.
        analysis: The BY, CLASS, VAR, WEIGHT and FREQ lists of the step.
        statement: The OUTPUT statement to read.

    Yields:
        The output table name and its report, when the statement names a table.
    """
    out = option_at(statement, "out")
    if out is None or (found := output_table(statement[out.end() :])) is None:
        return
    table, options, rest = found
    rest = statement[6 : out.start()] + " " + rest
    limits = list(_LIMITS.finditer(rest))
    rest = _LIMITS.sub(" ", rest)
    keys = list(_KEY.finditer(rest))
    if rest[: keys[0].start() if keys else len(rest)].strip():
        return
    columns = _copied(analysis.groups)
    if re.search(r"\bidout\b", step.statements[0], re.I):
        columns |= _copied(names_of(step.statements, "id") or [])
    percentiles: dict[str, str] = {}
    unsourced: list[str] = []
    for key, following in zip(keys, [*keys[1:], None]):
        word = key[1].lower()
        value = rest[key.end() : following and following.start()].strip()
        if word.startswith("pctl"):
            percentiles[word] = value
            continue
        if word not in UNIVARIATE_STATISTICS:
            return
        names = expand_ranges(value).upper().split()
        if not analysis.variables:  # SAS analyses every numeric variable
            columns |= {name: [] for name in names}
            unsourced += names
        # SAS ignores the names beyond the VAR list
        for name, variable in zip(names, analysis.variables):
            columns[name] = analysis.reads(
                word, [variable], f"{word}({variable})"
            )
    notes = []
    if unsourced:
        notes.append(
            "without a VAR statement the source of "
            f"{' '.join(unsourced)} is not known"
        )
    if percentiles:
        named = _percentiles(percentiles, analysis.variables)
        if named is None:
            return
        for limit in limits:
            if analysis.weights:
                notes.append(
                    f"{limit[1].upper()} does not apply with WEIGHT, and "
                    "whether SAS writes its columns then is not stated"
                )
                continue
            asked, missed = _limits(percentiles, limit, analysis.variables)
            named += asked
            notes += missed
        for name, variable, point in named:
            if name is None:
                notes.append(
                    f"how SAS names the percentile {point} is not known"
                )
                continue
            columns[name] = analysis.reads(
                "p50", [variable], f"p{point}({variable})"
            )
    more = "; ".join(dict.fromkeys(notes))
    known = UNIVARIATE_HARMLESS | UNIVARIATE_LIMITS
    if report := report_of(step, columns, options, known, more=more):
        yield table, report


def _points(text: str) -> list[str] | None:
    """Expands a PCTLPTS= list into the percentile points.

    Ranges such as `10 to 30 by 10` are written out in full.

    Args:
        text: The text of the PCTLPTS= option.

    Returns:
        The points as strings, or None where the list cannot be read or is too
        long.
    """
    points: list[float] = []
    at = 0
    while at < len(text):
        found = _POINTS.match(text, at)
        if found is None:
            return None
        at = found.end()
        if not found[1]:
            continue
        first, last = float(found[1]), float(found[2] or found[1])
        gap = float(found[3] or 1)
        if not gap or (last - first) / gap > 1000:
            return None
        count = int((last - first) / gap + 1e-9) + 1
        points += [first + i * gap for i in range(count)]
    return [f"{round(p, 6):g}" for p in points]


def _percentiles(
    asked: dict[str, str], variables: list[str]
) -> list[tuple[str | None, str, str]] | None:
    """Names each percentile column from the PCTL options.

    Each variable gets a PCTLPRE prefix, and each point gets its PCTLNAME
    suffix or its number.

    Args:
        asked: The PCTL options of the statement, by option name.
        variables: The variables of the VAR statement.

    Returns:
        A (column, variable, point) tuple for each percentile, or None when the
        prefixes or points are not usable.
    """
    points = _points(asked.get("pctlpts", ""))
    prefixes = asked.get("pctlpre", "").upper().split()
    if not points or not prefixes or len(prefixes) > len(variables):
        return None
    suffixes = asked.get("pctlname", "").upper().split()
    return _point_names(prefixes, suffixes, variables, points, _places(asked))


def _places(asked: dict[str, str]) -> int:
    """Decimal places of a percentile name, from PCTLNDEC=.

    Args:
        asked: The PCTL options of the statement, by option name.

    Returns:
        The decimal places from PCTLNDEC=, or 2 when it is not a whole number.
    """
    given = asked.get("pctlndec", "").strip()
    return int(given) if given.isdigit() else 2


def _point_names(
    prefixes: list[str],
    suffixes: list[str],
    variables: list[str],
    points: list[str],
    places: int,
) -> list[tuple[str | None, str, str]]:
    """Pairs each percentile point with its column name.

    A column is None where its name is not known: how SAS rounds a point with
    more decimals than places into a name is not stated. A name longer than 32
    characters is also None.

    Args:
        prefixes: The name prefixes, one for each variable.
        suffixes: The explicit name suffixes, one for each point.
        variables: The variables the percentiles are taken from.
        points: The percentile points, as strings.
        places: The most decimal places a point can have in a name.

    Returns:
        A (column, variable, point) tuple for each variable and point, with
        column None where unknown.
    """
    found = []
    for prefix, variable in zip(prefixes, variables):
        for i, point in enumerate(points):
            if i < len(suffixes):
                name = prefix + suffixes[i]
                # which part SAS shortens is stated for points only
                name = name if len(name) <= 32 else None
            elif len(point.partition(".")[2]) > places:
                name = None
            else:
                tail = point.replace(".", "_")
                name = cut(prefix, 32 - len(tail)) + tail
            found.append((name, variable, point))
    return found


def _limits(
    asked: dict[str, str], limit: re.Match, variables: list[str]
) -> tuple[list[tuple[str | None, str, str]], list[str]]:
    """Names the confidence limits of PCTLPTS= percentiles.

    Limits may be missing where the TYPE option or the names are not known, and
    the reasons are given as notes.

    Args:
        asked: The PCTL options of the statement, by option name.
        limit: The match of one limit option, giving its word and its options.
        variables: The variables of the VAR statement.

    Returns:
        The named limit columns, and notes on why some are missing.
    """
    word = limit[1].upper()
    given = {
        key.lower(): value.upper().split()
        for key, value in re.findall(
            r"(\w+)\s*=\s*((?:(?!\w+\s*=)[\w.]+\s*)+)", limit[2] or ""
        )
    }
    points = _points(asked.get("pctlpts", "")) or []
    side = "".join(given.get("type", []))
    named, notes = [], []
    for end in ("lower", "upper"):
        prefixes = given.get(f"{end}pre")
        if side in ("LOWER", "UPPER") and side != end.upper():
            if prefixes:
                notes.append(
                    f"whether {word} writes {' '.join(prefixes)} with "
                    f"TYPE={side} is not known"
                )
        elif not prefixes or len(prefixes) > len(variables):
            notes.append(f"the names of the {end} limits of {word}")
        else:
            suffixes = given.get(f"{end}name", [])
            named += _point_names(
                prefixes, suffixes, variables, points, _places(asked)
            )
    return named, [
        f"{n} are not known" if n.startswith("the names") else n for n in notes
    ]


def _outtable(
    step: ProcStep, analysis: _Analysis, text: str
) -> Iterator[tuple[Name, Report]]:
    """Yields the report of an OUTTABLE= data set.

    _LABEL_ is added only where a label or attrib statement names a variable.

    Args:
        step: The PROC UNIVARIATE step to read.
        analysis: The BY, CLASS, VAR, WEIGHT and FREQ lists of the step.
        text: The text after OUTTABLE=, naming the output table.

    Yields:
        The output table name and its report, when the output table is named.
    """
    found = output_table(text)
    if found is None or not analysis.variables:
        return
    table, options, _ = found
    columns = _copied(analysis.groups)
    columns["_VAR_"] = [(v, v) for v in analysis.variables]
    # SAS adds the labels where there are some
    more = ""
    if _labelled(analysis.variables, [*step.statements, step.before]):
        columns["_LABEL_"] = [(v, v) for v in analysis.variables]
    else:
        more = (
            "PROC UNIVARIATE may also write _LABEL_: that depends on "
            "whether the data has labels"
        )
    for name, statistic in UNIVARIATE_OUTTABLE:
        columns[name] = analysis.reads(statistic, analysis.variables, name)
    known = UNIVARIATE_HARMLESS | UNIVARIATE_LIMITS
    if report := report_of(step, columns, options, known, more=more):
        yield table, report


def _labelled(variables: list[str], texts: list[str]) -> bool:
    """Tells if a label or attrib statement names a variable.

    Args:
        variables: The variables to look for.
        texts: The statements of the step, and the code before it.

    Returns:
        True when one of the texts gives a label to one of the variables.
    """
    names = "|".join(variables)
    given = re.compile(
        rf"\blabel\b[^;]*\b(?:{names})\s*=|\battrib\s+(?:{names})\b[^;]*"
        r"\blabel\s*=",
        re.I,
    )
    return any(given.search(text) for text in texts)


def _histogram(
    step: ProcStep, analysis: _Analysis, statement: str
) -> Iterator[tuple[Name, Report]]:
    """Yields the HISTOGRAM output tables of one PROC UNIVARIATE.

    A variable list the statement omits falls back to the step's variables.
    Nothing is yielded where the statement has no usable variables or output.

    Args:
        step: The PROC UNIVARIATE step being read.
        analysis: The variables, weights and groups the step analyses.
        statement: The HISTOGRAM statement, starting with its keyword.

    Yields:
        The output table name and its report.
    """
    listed, _, text = statement[len("histogram") :].partition("/")
    variables = listed.upper().split() or analysis.variables
    if not variables or not all(re.fullmatch(r"\w+", v) for v in variables):
        return
    # an option's values in brackets are no options of HISTOGRAM
    words = text
    while words != (words := re.sub(r"\([^()]*\)", " ", words)):
        pass
    asked = {w.lower() for w in re.findall(r"[A-Za-z_]\w*", words)}

    def columns(names: list[str]) -> dict[str, list[tuple[str, str]]]:
        """Builds the output columns for the given names.

        Each name reads the analysed variables. The group columns and the _VAR_
        column are added as well.

        Args:
            names: The output column names to build.

        Returns:
            A mapping from column name to its reads, including the group
            columns and _VAR_.
        """
        reads = analysis._replace(weights=[])
        found = _copied(analysis.groups)
        found["_VAR_"] = [(v, v) for v in variables]
        for name in names:
            found[name] = reads.reads("n", variables, name)
        return found

    middle = "_MIDPT_"
    if "endpoints" in asked:
        middle = "_MAXPT_" if "rtinclude" in asked else "_MINPT_"
    scale = re.search(r"\bvscale\s*=\s*(\w+)", words, re.I)
    scale = f"_{scale[1].upper()}_" if scale else "_PERCENT_"
    kernel = [scale if n == "_PERCENT_" else n for n in OUTKERNEL]
    bins = [middle, "_OBSPCT_", "_COUNT_"]
    if asked & CURVES:
        bins += ["_CURVE_", "_EXPPCT_"]
    for option, names in (
        ("outhistogram", bins),
        ("outkernel", kernel if "kernel" in asked else []),
    ):
        out = option_at(text, option)
        if not out or not names:
            continue
        found = output_table(text[out.end() :])
        known = UNIVARIATE_HARMLESS | UNIVARIATE_LIMITS | HISTOGRAM_HARMLESS
        if found and (
            report := report_of(step, columns(names), found[1], known, text)
        ):
            yield found[0], report


# -- PROC FREQ


class _Tables(NamedTuple):
    """The variables and options of one TABLES request.

    The request holds the variables of the statement's last request. The
    options are the text after its slash.
    """

    request: list[str]  # the variables of the statement's last request
    options: str  # after the `/`


def _freq(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the reports of one PROC FREQ step.

    Reports come from each TABLES statement, its ODS tables and its OUTPUT
    statements. Nothing is yielded where the BY or WEIGHT lists cannot be read.

    Args:
        step: The PROC FREQ step being read.

    Yields:
        The output table name and its report.
    """
    by = names_of(step.statements, "by")
    weight = names_of(step.statements, "weight")
    if by is None or weight is None:
        return
    tables = []
    for statement in step.statements[1:]:
        if first_word(statement) in ("table", "tables"):
            requests, _, options = _body(statement).partition("/")
            request = _last_request(requests, _listable(step, requests))
            tables.append(_Tables(request, options))
    for found in tables:
        yield from _tables_out(step, by, weight, found)
    yield from _freq_ods(step, by, weight)
    if not tables or not tables[-1].request:
        return
    for statement in step.statements[1:]:
        if first_word(statement) == "output":
            yield from _freq_output(step, by, weight, tables, statement)


def _listable(step: ProcStep, requests: str) -> list[str] | None:
    """The input's columns, for a list by position or prefix.

    They are asked for only then, as the run notes each table it is asked
    about.

    Args:
        step: The PROC FREQ step being read.
        requests: The text of a TABLES statement's requests.

    Returns:
        The input's columns, or None where the list is not by position or
        prefix.
    """
    if not re.search(r"-\s*-|:", requests):
        return None
    return _seen(step, (step.source, step.given, ""))


def _body(statement: str) -> str:
    """The statement text after its first word.

    Args:
        statement: A statement whose first word is its keyword.

    Returns:
        The statement after its first word.
    """
    return "".join(statement.split(None, 1)[1:])


_ITEM = r"(?:\([^()]*\)|[^\s()]+)+"


def _items(text: str) -> list[str] | None:
    """Splits a TABLES statement's requests as written.

    Args:
        text: The requests of a TABLES statement.

    Returns:
        The requests, each without blanks but those inside brackets, or None
        where brackets nest.
    """
    text = re.sub(r"(?<=[*(-])\s+|\s+(?=[*):-])", "", text)
    if re.sub(_ITEM, "", text).strip():
        return None
    return re.findall(_ITEM, text)


def _factor(
    text: str, alone: bool, columns: list[str] | None
) -> list[str] | None:
    """The variables one factor of a request stands for.

    A list of several variables needs brackets unless the factor stands alone.

    Args:
        text: One factor of a request, such as `a`, `a--c` or `(b c)`.
        alone: Whether the factor is not crossed with any other.
        columns: The input's columns, or None where they are not all known.

    Returns:
        The variables the factor stands for, or None where they cannot be
        written out.
    """
    grouped = re.fullmatch(r"\(([^()]*)\)", text)
    names: list[str] = []
    for word in (grouped[1] if grouped else text).upper().split():
        first, ranged, last = word.partition("--")
        if ranged:
            if not columns or not {first, last} <= set(columns):
                return None
            found = columns[columns.index(first) : columns.index(last) + 1]
        elif word.endswith(":"):
            found = [c for c in columns or () if c.startswith(word[:-1])]
        else:
            found = written_out(word)
        if not found:
            return None
        names += found
    # no page says what a list of several does in a crossing without brackets
    if len(names) > 1 and not (grouped or alone):
        return None
    return names or None


def _crossed(item: str, columns: list[str] | None) -> list[list[str]] | None:
    """The requests one crossed item stands for.

    For example, `(a b)*c` is `a*c` and `b*c`.

    Args:
        item: One item of a TABLES statement, such as `(a b)*c`.
        columns: The input's columns, or None where they are not all known.

    Returns:
        Each request the item stands for, or None where one cannot be written
        out.
    """
    texts = item.split("*")
    factors = [_factor(t, len(texts) == 1, columns) for t in texts]
    written = [factor for factor in factors if factor]
    if len(written) != len(factors):
        return None
    return [list(request) for request in itertools.product(*written)]


def _last_request(text: str, columns: list[str] | None) -> list[str]:
    """The variables of the last table request in a statement.

    For example, of `a*(b c)` the variables are `a` and `c`.

    Args:
        text: The requests of a TABLES statement.
        columns: The input's columns, or None where they are not all known.

    Returns:
        The variables of the last request, or an empty list where none can be
        written out.
    """
    items = _items(text)
    found = _crossed(items[-1], columns) if items else None
    return found[-1] if found else []


def _requests(text: str, columns: list[str] | None) -> list[list[str]] | None:
    """Every table request of a TABLES statement.

    Args:
        text: The requests of a TABLES statement.
        columns: The input's columns, or None where they are not all known.

    Returns:
        All requests, or None where one cannot be written out.
    """
    if (items := _items(text)) is None:
        return None
    found: list[list[str]] = []
    for item in items:
        if (requests := _crossed(item, columns)) is None:
            return None
        found += requests
    return found


_UNWRITTEN = (
    "the last table request of out= cannot be written out, so no column of "
    "the table is listed: brackets inside brackets, or a list of variables "
    "whose members are not known, are not read"
)
_OUTLEVEL = (
    "BINOMIAL(OUTLEVEL) of PROC FREQ adds LevelNumber and LevelValue, which "
    "are not listed"
)


def _outlevel(options: str) -> bool:
    """Tells whether a BINOMIAL option asks for OUTLEVEL.

    Args:
        options: The options of a TABLES statement.

    Returns:
        True where a BINOMIAL option of the request includes OUTLEVEL.
    """
    return bool(re.search(r"\bbinomial\s*\([^;]*\boutlevel\b", options, re.I))


def _freq_ods(
    step: ProcStep, by: list[str], weight: list[str]
) -> Iterator[tuple[Name, Report]]:
    """Yields the ODS reports of one PROC FREQ step.

    One-way and multi-way requests go to different ODS tables, so each report
    lists only its own.

    Args:
        step: The PROC FREQ step being read.
        by: The variables of the step's BY statement.
        weight: The variables of the step's WEIGHT statement.

    Yields:
        The ODS table name and its report.
    """
    wanted = step.ods.keys() & ODS_FREQ.keys()
    if not wanted:
        return
    requests: list[list[str]] = []
    options = ""
    for statement in step.statements[1:]:
        if first_word(statement) in ("table", "tables"):
            text, _, given = _body(statement).partition("/")
            options += f" {given}"
            found = _requests(text, _listable(step, text))
            if found is None:
                return
            requests += found
    asked = set(option_names(options))
    exact = any(first_word(s) == "exact" for s in step.statements[1:])
    agreement = " ".join(re.findall(r"\bagree\s*\(([^)]*)\)", options, re.I))
    for name in wanted:
        # the one-way tables and the others go to different ODS tables
        shown = [
            request
            for request in requests
            if name not in ODS_ONE_WAY
            and (len(request) > 1 or name == "list")
            or len(request) == 1
            and name in ODS_ONE_WAY
        ]
        used = list(dict.fromkeys(v for request in shown for v in request))
        if not used or (
            name in AGREEMENT
            and re.search(r"\btables\s*=\s*restore", agreement, re.I)
        ):
            continue
        more = ""
        if exact and name in EXACT_ADDS:
            more = (
                "the EXACT statement of PROC FREQ adds columns that are not "
                "listed"
            )
        elif name == "mcnemarstest" and re.search(
            r"\bm?nullratio\b", agreement, re.I
        ):
            more = "a null ratio adds a column that is not listed"
        if _outlevel(options):
            more = f"{more}; {_OUTLEVEL}" if more else _OUTLEVEL
        columns = _copied(by)
        columns |= _listed(*ODS_FREQ[name], [*used, *weight])
        if name in ("onewayfreqs", "list", "crosstabfreqs"):
            for variable in used:
                columns[variable] = [(variable, variable)]
                if name != "crosstabfreqs":
                    columns[f"F_{variable}"] = [(variable, variable)]
        if name in ("onewayfreqs", "list"):
            for option in LIST_DROPS.keys() & asked:
                for column in LIST_DROPS[option]:
                    columns.pop(column, None)
        known = FREQ_HARMLESS | FREQ_TESTED
        if name == "onewayfreqs":
            known = FREQ_HARMLESS | FREQ_SHOWN
        elif name == "list":
            known = FREQ_HARMLESS
        elif name == "crosstabfreqs":
            known |= CROSSTAB_ADDS.keys() | CROSSTAB_DROPS.keys()
            # TOTPCT shows a percentage of its own in three ways or more
            if all(len(request) < 3 for request in shown):
                known |= {"totpct"}
            for option, column in CROSSTAB_ADDS.items():
                if option in asked:
                    columns |= _listed("", column, [*used, *weight])
            for option, column in CROSSTAB_DROPS.items():
                if option in asked:
                    del columns[column]
        else:
            known |= FREQ_SHOWN
        yield from _ods_report(step, name, columns, known, options, more)


def _unbracketed(text: str) -> str:
    """The text with every bracketed group removed.

    Args:
        text: The text, possibly with nested brackets.

    Returns:
        The text with all bracketed groups, nested or not, replaced by blanks.
    """
    while text != (text := re.sub(r"\([^()]*\)", " ", text)):
        pass
    return text


def _computed(
    names: list[str], request: list[str], weight: list[str]
) -> dict[str, list[tuple[str, str]]]:
    """Maps each computed column name to its source variables.

    Args:
        names: The names of the computed columns.
        request: The variables of the table request.
        weight: The WEIGHT variables of the step.

    Returns:
        Each name paired with the request and weight variables it draws on.
    """
    return {
        name: [(column, name) for column in [*request, *weight]]
        for name in names
    }


def _tables_out(
    step: ProcStep, by: list[str], weight: list[str], tables: _Tables
) -> Iterator[tuple[Name, Report]]:
    """Yields the OUT= reports of one TABLES statement.

    With no request, the table still gets a report that replaces an earlier one
    of the same name.

    Args:
        step: The PROC FREQ step being read.
        by: The variables of the step's BY statement.
        weight: The variables of the step's WEIGHT statement.
        tables: The TABLES statement being read.

    Yields:
        The table name and its report, where OUT= is given.
    """
    out = option_at(tables.options, "out")
    if out is None:
        return
    found = output_table(tables.options[out.end() :])
    if found is None:
        return
    table, options, _ = found
    if not tables.request:
        # the report still replaces that of an earlier table of the name
        yield table, Report(step.source, more=_UNWRITTEN)
        return
    asked = set(option_names(tables.options))
    ways = len(tables.request)
    names = ["COUNT"]
    if "outexpect" in asked and ways > 1:
        names.append("EXPECTED")
    names.append("PERCENT")
    if "outpct" in asked and ways > 2:
        names.append("PCT_TABL")
    if "outpct" in asked and ways > 1:
        names += ["PCT_ROW", "PCT_COL"]
    if "outcum" in asked and ways == 1:
        names += ["CUM_FREQ", "CUM_PCT"]
    columns = _copied([*by, *tables.request])
    columns |= _computed(names, tables.request, weight)
    # TESTP= and TESTF= give the test its null values: no column of OUT=
    known = FREQ_HARMLESS | FREQ_SHOWN | FREQ_TESTED
    if report := report_of(step, columns, options, known, tables.options):
        yield table, report


def _freq_output(
    step: ProcStep,
    by: list[str],
    weight: list[str],
    tables: list[_Tables],
    statement: str,
) -> Iterator[tuple[Name, Report]]:
    """Yields the OUTPUT= reports of one PROC FREQ statement.

    Args:
        step: The PROC FREQ step being read.
        by: The variables of the step's BY statement.
        weight: The variables of the step's WEIGHT statement.
        tables: The step's TABLES statements, in order.
        statement: The OUTPUT statement being read.

    Yields:
        The table name and its report, where OUT= names a table.
    """
    out = option_at(statement, "out")
    if out is None or (found := output_table(statement[out.end() :])) is None:
        return
    table, options, rest = found
    keywords = _unbracketed(statement[6 : out.start()] + " " + rest).upper()
    keywords = keywords.split()
    if not keywords or any(k not in FREQ_OUTPUT for k in keywords):
        return
    request = tables[-1].request
    ways = len(request)
    computed = _computed_keywords(step, tables[-1])
    every: list[str] = []
    some: list[str] = []
    wanted = []
    for keyword in keywords:
        if keyword == "ALL" and "ALL" not in computed:
            # what was asked for, of the three it stands for
            wanted += ["CHISQ", "MEASURES", "CMH", "CMH1", "CMH2"]
        else:
            wanted.append(keyword)
    for keyword in (k for k in wanted if k in computed):
        one, two, shaped = FREQ_OUTPUT[keyword]
        if ways == 1:
            every += one.split()
            # CHISQ(LRCHI) adds the test a one-way table lacks by itself
            if keyword in ("ALL", "CHISQ", "LRCHI") and any(
                re.search(r"chisq\s*\([^)]*\blrchi", s, re.I)
                for s in step.statements[1:]
            ):
                every.append("LRCHI")
            continue
        every += two.split()
        some += shaped.split()
        if ways > 2:
            always, sometimes = FREQ_STRATA.get(keyword, ("", ""))
            every += always.split()
            some += sometimes.split()
    if some and (shape := _typed_shape(step, by, weight, tables[-1])):
        rows, cols = shape
        has = (
            (FREQ_2X2, rows == cols == 2),
            (FREQ_SQUARE, rows == cols),
            (FREQ_LARGER, rows == cols > 2),
        )
        every += [g for g in some for groups, ok in has if ok and g in groups]
        some = []
    limits = any(
        re.search(r"\bcl\b|\bmeasures\b.*\(\s*cl\b", t.options, re.I)
        for t in tables
    )
    listed: list[str] = []
    for group in every:
        listed += FREQ_GROUPS[group].split()
        if limits:
            listed += FREQ_LIMITS.get(group, "").split()
    maybe = [c for group in some for c in FREQ_GROUPS[group].split()]
    if not limits:
        maybe += [
            c
            for group in [*every, *some]
            for c in FREQ_LIMITS.get(group, "").split()
        ]
    # limits or tests asked inside an option's brackets
    named = any(
        re.search(r"\([^)]*\b(?:cl\s*=|equiv|noninf|sup\b)", s, re.I)
        for s in step.statements[1:]
        if first_word(s) in ("table", "tables")
    )
    if named:
        own = {
            c
            for group in FREQ_GROUPS
            for c in FREQ_GROUPS[group].split()
            if c.startswith(("L_", "U_", "XL_", "XU_"))
        }
        listed = [c for c in listed if c not in own]
    maybe = [c for c in dict.fromkeys(maybe) if c not in listed]
    if re.search(
        r"chisq\s*\([^)]*\bwarn\s*=[^;]*\boutput\b", tables[-1].options, re.I
    ):
        for found in (listed, maybe):
            if "P_PCHI" in found:
                found.insert(found.index("P_PCHI") + 1, "WARN_PCHI")
    more = []
    if any(_outlevel(t.options) for t in tables):
        more.append(_OUTLEVEL)
    if named:
        more.append(
            "an option in brackets (CL=, EQUIV, NONINF, SUP) names other "
            "columns of PROC FREQ than are listed"
        )
    if maybe:
        more.append(
            f"PROC FREQ may also write {' '.join(maybe)}: that depends on "
            "the shape of the table (2x2 or square) or on CL"
        )
    for word in ("test", "exact"):
        if any(first_word(s) == word for s in step.statements[1:]):
            more.append(
                f"the {word.upper()} statement of PROC FREQ adds columns "
                "that are not listed"
            )
    columns = _copied([*by, *request[:-2]])
    columns |= _computed(listed, request, weight)
    if not listed and not maybe:
        columns = {}
        more.append(
            "OUTPUT names no statistic that TABLES, EXACT or TEST asked "
            "for, so no column of the table can be named"
        )
    known = FREQ_HARMLESS | FREQ_SHOWN | FREQ_TESTED
    if report := report_of(
        step, columns, options, known, tables[-1].options, "; ".join(more)
    ):
        yield table, report


def _typed_shape(
    step: ProcStep, by: list[str], weight: list[str], tables: _Tables
) -> tuple[int, int] | None:
    """The rows and columns of a two-variable table, if known.

    Known only where the program types in the values and no statement in the
    step leaves any out or joins them.

    Args:
        step: The PROC FREQ step being read.
        by: The variables of the step's BY statement.
        weight: The variables of the step's WEIGHT statement.
        tables: The TABLES request being shaped.

    Returns:
        The rows and columns, or None where the shape is not certain.
    """
    words = {first_word(s) for s in step.statements[1:]}
    if (
        by
        or len(tables.request) != 2
        or words & {"format", "exact", "test"}
        or {"missing", "missprint"}
        & {*head_options(step), *option_names(tables.options)}
    ):
        return None
    if (typed := typed_input(step)) is None:
        return None
    rows = typed.rows
    if weight:
        zeros = any(
            re.search(r"/.*\bzeros\b", s, re.I | re.S)
            for s in step.statements
            if first_word(s) == "weight"
        )
        counted = weight[0]
        if any(counted not in row for row in rows):
            return None
        rows = [
            row
            for row in rows
            if isinstance(n := row[counted], float)
            and (n > 0 or zeros and n == 0)
        ]
    first, second = tables.request
    if any(first not in row or second not in row for row in rows):
        return None
    pairs = [
        (row[first], row[second])
        for row in rows
        if None not in (row[first], row[second])
    ]
    shape = tuple(len(set(values)) for values in zip(*pairs))
    return shape if len(shape) == 2 and min(shape) > 1 else None


def _computed_keywords(step: ProcStep, tables: _Tables) -> set[str]:
    """The OUTPUT keywords whose statistic SAS computes.

    N and NMISS come with any statistic, and alone make no table.

    Args:
        step: The PROC FREQ step being read.
        tables: The last TABLES statement of the step.

    Returns:
        The keywords of OUTPUT that the last TABLES, EXACT or TEST statement
        asks for.
    """
    words = option_names(tables.options)
    for statement in step.statements[1:]:
        if first_word(statement) in ("exact", "test"):
            words += option_names(_body(statement).partition("/")[0])
    asked: set[str] = set()
    for word in (w.upper() for w in words):
        if word in FREQ_COMPUTES:
            asked |= FREQ_COMPUTES[word]
        elif word in FREQ_OUTPUT and word not in ("N", "NMISS"):
            asked.add(word)
    # N and NMISS come with any statistic, and alone make no table
    return asked | {"N", "NMISS"} if asked else asked


# -- PROC MEANS and SUMMARY, `ods output Summary=`


def _means(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the OUT= summary report of one PROC MEANS.

    The statistics asked for are the default set when none is named. Nothing is
    yielded where the step has no summary output or variables.

    Args:
        step: The PROC MEANS step being read.

    Yields:
        The table name and its report.
    """
    lists = _lists(step.statements, ("by", "class", "var", "weight", "freq"))
    if "summary" not in step.ods or lists is None or not lists[2]:
        return
    by, classed, variables, weights, freq = lists
    words = head_options(step)
    if "stackodsoutput" in words or "stackods" in words:  # another shape
        return
    asked = [w for w in words if w in MEANS_SUMMARY]
    # a statistic with no column name is left to the check of the options
    if not MEANS_STATISTICS.intersection(words):
        asked = list(MEANS_DEFAULT)
    analysis = _Analysis([], variables, weights, freq)
    columns = _copied([*by, *classed])
    if classed:
        columns["NOBS"] = [(c, "NObs") for c in classed]
    for variable in variables:
        columns[f"VNAME_{variable}"] = [(variable, variable)]
        for keyword in asked:
            name = f"{variable}_{MEANS_SUMMARY[keyword].upper()}"
            columns[name] = analysis.reads(
                keyword, [variable], f"{keyword}({variable})"
            )
    more = "PROC MEANS also writes a Label_ column for a variable with a label"
    known = MEANS_HARMLESS | MEANS_SUMMARY.keys()
    yield from _ods_report(step, "summary", columns, known, more=more)


# -- PROC TABULATE


_TERM = re.compile(r"\s*(\(|\)|\*|[A-Za-z_]\w*)")


def _crossings(text: str) -> list[list[str]] | None:
    """The crossings of one dimension of a TABLE statement.

    For example, `a*(b c)` is a with b, and a with c.

    Args:
        text: One dimension of a TABLE statement, such as `a*(b c)`.

    Returns:
        Each crossing as a list of variables, or None where the text is not a
        valid expression.
    """
    tokens: list[str] = []
    at = 0
    text = text.rstrip()
    while at < len(text):
        found = _TERM.match(text, at)
        if found is None:
            return None
        tokens.append(found[1].lower())
        at = found.end()

    def factor() -> list[list[str]] | None:
        """Reads one factor of a crossing expression from the tokens.

        A factor is a name or a parenthesised expression.

        Returns:
            The factor as lists of column names, or None when the tokens do not
            form one.
        """
        if not tokens or tokens[0] in (")", "*"):
            return None
        token = tokens.pop(0)
        if token != "(":
            return [[token]]
        inside = expression()
        if not tokens or tokens.pop(0) != ")":
            return None
        return inside

    def term() -> list[list[str]] | None:
        """Reads one term: factors crossed with asterisks.

        Returns:
            The crossed column lists of the term, or None on bad syntax.
        """
        found = factor()
        while found is not None and tokens[:1] == ["*"]:
            tokens.pop(0)
            more = factor()
            found = more and [a + b for a in found for b in more]
        return found

    def expression() -> list[list[str]] | None:
        """Reads a run of terms up to a closing parenthesis.

        Returns:
            The concatenated term lists, or None when a term is malformed.
        """
        found: list[list[str]] = []
        while tokens and tokens[0] != ")":
            more = term()
            if more is None:
                return None
            found += more
        return found

    found = expression()
    return None if tokens else found


def _tabulate(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the PROC TABULATE output tables and their columns.

    Args:
        step: The PROC TABULATE step whose output tables are read.

    Yields:
        The output table name and its report, for each table whose columns can
        be read.
    """
    head = step.statements[0]
    out = option_at(head, "out")
    lists = _lists(step.statements, ("by", "class", "var", "weight", "freq"))
    if out is None or lists is None:
        return
    by, classed, variables, weights, freq = lists
    if (found := output_table(head[out.end() :])) is None:
        return
    analysed = {v.lower() for v in variables}
    classes = {c.lower() for c in classed} | {"all"}
    analysis = _Analysis([], variables, weights, freq)
    columns = _copied([*by, *classed])
    columns |= _listed("_TYPE_ _PAGE_ _TABLE_", "", [])
    unnamed: list[str] = []
    for statement in step.statements[1:]:
        # SAS reads TABLES as TABLE, with a note
        if first_word(statement) not in ("table", "tables"):
            continue
        text = _body(statement).partition("/")[0]
        # labels and formats name no column
        text = re.sub(r"\*?\s*f(?:ormat)?\s*=\s*\$?\w*\.\d*", " ", text)
        text = re.sub(r"=\s*('[^']*'|\"[^\"]*\")", " ", text)
        crossings = [_crossings(d) for d in text.split(",")]
        dimensions = [d for d in crossings if d is not None]
        if len(dimensions) != len(crossings):
            return
        whole = [[]]
        for dimension in dimensions:
            whole = [a + b for a in whole for b in dimension]
        for crossing in whole:
            used = [w for w in crossing if w in analysed]
            asked = [w for w in crossing if w in TABULATE_STATISTICS]
            other = [w for w in crossing if w in TABULATE_UNNAMED]
            known = analysed | classes | set(asked) | set(other)
            if set(crossing) - known or len(used) > 1:
                return
            unnamed += other
            if other:
                continue
            if not used:
                columns["N"] = [(c, "n") for c in classed]
                continue
            for keyword in asked or ["sum"]:
                variable = used[0].upper()
                name = f"{variable}_{TABULATE_STATISTICS[keyword].upper()}"
                columns[name] = analysis.reads(
                    keyword, [variable], f"{keyword}({variable})"
                )
    more = []
    if unnamed:
        more.append(
            f"PROC TABULATE also writes columns for "
            f"{' '.join(dict.fromkeys(unnamed))}, whose names are not "
            "confirmed"
        )
    if report := report_of(
        step, columns, found[1], TABULATE_HARMLESS, more="; ".join(more)
    ):
        yield found[0], report


# -- PROC CONTENTS, and the `contents` of PROC DATASETS


def _contents(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the PROC CONTENTS output table and its columns.

    `out=` describes a table and its columns and holds no value of them, so no
    column of it has a source. A column that KEEP= or RENAME= names keeps the
    name as written there.

    Args:
        step: The PROC CONTENTS step whose output tables are read.

    Yields:
        The output table name and its report, including a report for OUT2= when
        it is set.
    """
    head = step.statements[0]
    if of_variables := option_at(head, "out2"):
        if found := output_table(head[of_variables.end() :]):
            why = (
                "the columns that OUT2= of PROC CONTENTS writes are not known"
            )
            yield found[0], Report(step.source, {}, why)
    out = option_at(head, "out")
    if out is None or (found := output_table(head[out.end() :])) is None:
        return
    columns = _listed(CONTENTS_OUT, "", [])
    if report := report_of(step, columns, found[1], CONTENTS_HARMLESS):
        # a column that keep= or rename= names is called as written there
        given = head[out.end() : len(head) - len(found[2])]
        written = {w.upper(): w for w in re.findall(r"\w+", given)}
        report.columns = {written.get(n, n): [] for n in report.columns}
        yield found[0], report


def _datasets(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields reports for the PROC DATASETS CONTENTS statements.

    Args:
        step: The PROC DATASETS step whose CONTENTS statements are read.

    Yields:
        The output table name and report from each CONTENTS statement, as
        _contents gives them.
    """
    for statement in step.statements:
        if first_word(statement) == "contents":
            alone = f"proc contents {_body(statement)}"
            yield from _contents(
                step._replace(proc="CONTENTS", statements=[alone])
            )


# -- PROC COMPARE


def _compare(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields PROC COMPARE output tables and their columns.

    The OUT= data set has the ID variables and the compared ones, each from
    both tables. A compared column is named after its VAR variable.

    Args:
        step: The PROC COMPARE step whose output table is read.

    Yields:
        The output table name and the report for the base table, with the
        compare table's columns beside it.
    """
    head = step.statements[0]
    out = option_at(head, "out")
    lists = _lists(step.statements, ("by", "id", "var", "with"))
    if out is None or lists is None:
        return
    by, ids, variables, paired = lists
    base = _named(head, "base|data")
    other = _named(head, "compare|comp|c")
    # without compare=, `with` pairs the variables of the one table
    if other is None and paired and not option_at(head, r"c(?:omp\w*)?"):
        other = base
    found = output_table(head[out.end() :])
    if base is None or other is None or found is None:
        return
    keys = [*by, *ids]
    pairs = list(zip(variables, [*paired, *variables[len(paired) :]]))
    more = ""
    if not variables:
        first, second = (_seen(step, table) for table in (base, other))
        if first is None or second is None:
            more = (
                "without a VAR statement PROC COMPARE takes the variables "
                "both tables have, and the columns of both tables are not "
                "known"
            )
        else:
            pairs = [(n, n) for n in first if n in second]
    pairs = [(n, m) for n, m in pairs if n not in keys]
    reports = []
    for data, side in ((base, 0), (other, 1)):
        table, given, _ = data
        columns = _listed("_TYPE_ _OBS_", "", [])
        # SAS compares each BY group with all of a table that lacks BY
        held = _seen(step, data)
        absent = [] if held is None else [k for k in by if k not in held]
        if absent and len(absent) < len(by):
            lacking = "BASE=" if side == 0 else "COMPARE="
            yield (
                found[0],
                Report(table, stops=stops_at_by("COMPARE", lacking)),
            )
            return
        for name, column in [
            *((k, k) for k in keys),
            *((pair[0], pair[side]) for pair in pairs),
        ]:
            if (read := given.read(column)) is None:
                return
            columns[name] = [] if name in absent else [(read, name)]
        report = report_of(
            step, columns, found[1], COMPARE_HARMLESS, more=more
        )
        # COMPARE's step has no options of its own to drop a column
        assert report
        report.source = table
        reports.append(report)
    left, right = reports
    left.beside = [(right.source, right.columns)]
    yield found[0], left


def _named(head: str, option: str) -> tuple[Name, Options, str] | None:
    """Returns the data set that a PROC statement option names.

    Args:
        head: The PROC statement text.
        option: The option name or pattern to look for.

    Returns:
        The named data set as output_table gives it, or None when the option is
        absent or names no table.
    """
    found = option_at(head, option)
    return found and output_table(head[found.end() :])


def _seen(step: ProcStep, data: tuple[Name, Options, str]) -> list[str] | None:
    """Lists the columns an input has as the step sees them.

    Args:
        step: The step that reads the input.
        data: The input data set with its options.

    Returns:
        The column names after the data set's renames, or None when its columns
        are not known.
    """
    table, options, _ = data
    if (names := step.shape(table)) is None:
        return None
    return [n for name in names if (n := options.written(name.upper()))]


# -- PROC CORR


class _Variables(NamedTuple):
    """Holds the column lists a correlation step reads from.

    Fields: by holds the BY columns. analysed holds the VAR columns, which form
    a matrix. rows holds the WITH columns, or the VAR columns when there is no
    WITH. every holds the VAR and WITH columns. behind holds the PARTIAL,
    WEIGHT and FREQ columns.
    """

    by: list[str]
    analysed: list[str]  # VAR: the columns of a matrix
    rows: list[str]  # WITH, else VAR: its rows
    every: list[str]  # VAR and WITH
    behind: list[str]  # PARTIAL, WEIGHT and FREQ

    def reads(self, variables: list[str], logic: str) -> list[tuple[str, str]]:
        """Pairs the variables and behind variables with logic.

        The behind variables are those of PARTIAL, WEIGHT and FREQ, and each
        one is added to the columns read.

        Args:
            variables: The variables read directly.
            logic: The logic text recorded for each column read.

        Returns:
            Each column read, paired with the logic text, including the behind
            variables.
        """
        return [
            (column, logic)
            for column in dict.fromkeys([*variables, *self.behind])
        ]


def _corr(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Yields the PROC CORR output tables and their columns.

    Args:
        step: The PROC CORR step whose output tables are read.

    Yields:
        The output table name and its report, for the data set and ODS outputs
        of the step.
    """
    lists = _lists(
        step.statements, ("by", "var", "with", "partial", "weight", "freq")
    )
    if lists is None:
        return
    by, analysed, paired, partial, weight, freq = lists
    found = _Variables(
        by,
        analysed,
        paired or analysed,
        list(dict.fromkeys([*analysed, *paired])),
        [*partial, *weight, *freq],
    )
    yield from _corr_data(step, found)
    if analysed:
        # with these its columns are others, or there is no table
        unlike = {"spearman", "kendall", "hoeffding", "nosimple"}
        if unlike & set(head_options(step)):
            step.ods.pop("simplestats", None)
        for name in step.ods.keys() & CORR_ODS:
            yield from _corr_ods(step, found, name, bool(partial))


def _corr_data(
    step: ProcStep, found: _Variables
) -> Iterator[tuple[Name, Report]]:
    """Yields the PROC CORR data set outputs and their columns.

    The OUTP= and similar options write a row for each statistic and each
    variable of WITH or VAR, and a column for each variable of VAR.

    Args:
        step: The PROC CORR step whose data set outputs are read.
        found: The variable lists of the step.

    Yields:
        The output table name and its report, for each data set option the step
        sets.
    """
    head = step.statements[0]
    columns = _copied(found.by)
    columns["_TYPE_"] = []
    columns["_NAME_"] = [(v, v) for v in found.rows]
    for variable in found.analysed:
        columns[variable] = found.reads(
            [variable, *found.rows], f"corr({variable})"
        )
    more = ""
    if not found.analysed:
        more = (
            "without a VAR statement PROC CORR takes every numeric "
            "variable, and which those are is not known"
        )
    for option in (
        "outp",
        "outs",
        "outk",
        "outh",
        "outplc",
        "outpls",
        "out",
    ):
        out = option_at(head, option)
        if not out or (table := output_table(head[out.end() :])) is None:
            continue
        # the ordinal variables of a polyserial correlation need WITH
        if option == "outpls" and not names_of(step.statements, "with"):
            continue
        written, note = columns, more
        # SSCP adds the sums to the Pearson data set, as a variable
        if "sscp" in head_options(step):
            if option in ("outp", "out"):
                reads = found.reads(found.rows, "sscp")
                written = columns | {"INTERCEPT": reads}
            else:
                extra = f"SSCP may also add Intercept to {option.upper()}="
                note = f"{more}; {extra}" if more else extra
        report = report_of(step, written, table[1], CORR_HARMLESS, more=note)
        if report:
            yield table[0], report


def _pair_counts(step: ProcStep, found: _Variables) -> list[str] | None:
    """Gives the VAR variables that get a column of pair counts.

    A column of counts is needed only where some pair lacks a row. The result
    is None where the typed rows do not settle it.

    Args:
        step: The PROC CORR step whose input is read.
        found: The variable lists of the step.

    Returns:
        The VAR variables that get a count column, an empty list when none do,
        or None when the typed rows do not settle it.
    """
    typed = typed_input(step)
    every = [*found.every, *found.behind]
    if (
        typed is None
        or not found.analysed
        or any(v not in row for row in typed.rows for v in every)
    ):
        return None
    if all(row[v] is not None for row in typed.rows for v in every):
        return []
    # which pairs lack a row is not counted group by group
    if found.by or found.behind:
        return None
    counts = {
        sum(row[v] is not None and row[w] is not None for row in typed.rows)
        for v in found.analysed
        for w in found.rows
    }
    # where every pair lacks the same rows SAS may show one number for all
    return found.analysed if len(counts) > 1 else None


def _corr_ods(
    step: ProcStep, found: _Variables, name: str, partial: bool
) -> Iterator[tuple[Name, Report]]:
    """Yields the ODS tables of PROC CORR named by one option.

    Args:
        step: The PROC CORR step that writes the table.
        found: The variable lists of the step.
        name: The ODS table name, such as simplestats.
        partial: Whether the step has a PARTIAL statement.

    Yields:
        The output table name and its report for the named ODS table, with its
        columns.
    """
    columns = _copied(found.by)
    more: list[str] = []
    known = CORR_ODS_HARMLESS
    head = step.statements[0]
    # an option's own options name other columns
    if shaped := re.findall(
        r"\b(fisher|polychoric|polyserial)\s*\(", head, re.I
    ):
        known -= {word.lower() for word in shaped}
    rows = found.rows
    if name == "simplestats":
        # these show medians for sums, and PARTIAL adds statistics
        if partial:
            return
        known -= {"spearman", "kendall", "hoeffding"}
        rows = found.every
    elif name in CORR_BY_VARIABLE:
        rows = found.analysed
    labelled = False
    if name in CORR_MATRIX | CORR_CROSS | CORR_BY_VARIABLE.keys():
        columns["VARIABLE"] = [(v, v) for v in rows]
        # the step that typed the rows in has every label the table has
        typed = typed_input(step)
        texts = typed.labelled if typed else step.before
        labelled = _labelled(rows, [*step.statements, texts])
        if labelled:
            columns["LABEL"] = columns["VARIABLE"]
        elif typed is None:
            more.append(
                "PROC CORR may also write a Label column: that depends on "
                "whether the data has labels"
            )
    if name in CORR_BY_VARIABLE:
        for column in CORR_BY_VARIABLE[name].upper().split():
            columns[column] = found.reads(rows, column)
        if labelled and name == "simplestats":
            columns["LABEL"] = columns.pop("LABEL")
    elif name in CORR_MATRIX or name in CORR_CROSS:
        for variable in found.analysed:
            columns[variable] = found.reads([variable, *rows], name)
        if name in CORR_MATRIX:
            long = []
            for variable in found.analysed:
                if len(variable) < 32:
                    columns[f"P{variable}"] = columns[variable]
                else:
                    long.append(variable)
            if long:
                more.append(
                    "how SAS cuts the name of the p-value column of "
                    f"{' '.join(long)} to 32 characters is not known"
                )
        if "nomiss" not in head_options(step):
            counted = _pair_counts(step, found)
            # which columns of counts the other tables get is not measured
            if counted is not None and (not counted or name in CORR_MATRIX):
                for variable in counted:
                    if len(variable) < 32:
                        columns[f"N{variable}"] = columns[variable]
            else:
                more.append(
                    "PROC CORR may also write the number of observations of "
                    "each pair: that depends on missing values"
                )
    elif name in CORR_PAIRS:
        # which of the two names comes from WITH is not measured
        names, computed = CORR_PAIRS[name]
        for column in names.upper().split():
            columns[column] = [(v, v) for v in found.every]
        for column in computed.upper().split():
            columns[column] = found.reads(found.every, column)
    elif name == "cronbachalpha":
        columns["VARIABLES"] = []
        columns["ALPHA"] = found.reads(found.analysed, "alpha")
    else:  # VarInformation
        columns["NVARS"] = columns["VARIABLES"] = []
        columns["VARNAMES"] = [(v, v) for v in found.every]
    yield from _ods_report(step, name, columns, known, more="; ".join(more))


_STATISTICS = {
    "CORR": _corr,
    "FREQ": _freq,
    "MEANS": _means,
    "SUMMARY": _means,
    "TABULATE": _tabulate,
    "UNIVARIATE": _univariate,
}
# the statistics procedures read here; `lineage_reports` stubs their steps
STATISTICS = frozenset(_STATISTICS)
_READERS = {
    "COMPARE": _compare,
    "CONTENTS": _contents,
    "DATASETS": _datasets,
    **_STATISTICS,
}
