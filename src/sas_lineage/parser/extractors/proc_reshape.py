"""PROC MEANS/SUMMARY and PROC TRANSPOSE: the procedures that reshape.

Both are traced where their statements name the columns. Where they do
not, `GenericProcExtractor` keeps the step's table edges and flag.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StepType,
    Table,
    Taking,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import new_column, whole_block
from sas_lineage.parser.extractors.var_lists import (
    expand_ranges,
    has_prefix,
    written_out,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.stub_trace import dataset_lists
from sas_lineage.secrets import cut

# (output column, input column, what the step does to it)
_Hop = tuple[str, str, str]

# Data set options that can be read for certain. WHERE is taken out first.
_OPTIONS = re.compile(
    r"(?:\s*(?:(?:keep|drop)\s*=\s*(?:\w+\b(?!\s*=)\s*)+"
    r"|rename\s*=\s*\((?:\s*\w+\s*=\s*\w+)+\s*\)"
    r"|(?!(?:keep|drop|rename)\b)\w+\s*=\s*\w+))*\s*",
    re.IGNORECASE,
)
_WHERE = re.compile(rf"\bwhere\s*=\s*{patterns.BRACKETS}", re.I)
# Statistics a WEIGHT, or a FREQ, plays no part in.
_UNWEIGHTED = frozenset(("n", "nmiss", "min", "max", "range", "mode"))
_UNCOUNTED = frozenset(("min", "max", "range"))
_STATISTICS = frozenset(
    "n nmiss mean sum min max range std stddev stderr var cv median mode "
    "p1 p5 p10 p25 q1 p50 p75 q3 p90 p95 p99 qrange uss css skew kurt t "
    "probt lclm uclm sumwgt".split()
)


def trace_reshape(
    procedure: str,
    code_block: str,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
) -> ExtractResult | None:
    """Column edges for one PROC step.

    Only MEANS, SUMMARY and TRANSPOSE are traced, and only where the
    step's statements name the columns. Other steps are left to the
    generic extractor, which keeps the table edges.

    Args:
        procedure: The PROC name, upper-cased.
        code_block: The source text of the whole step.
        resolver: Resolves macro references and the log's column lists.
        step: The reference the step's hops and flags point at.
        step_name: The step name recorded on each hop.

    Returns:
        The traced result, or None where the step cannot be traced.
    """
    if procedure not in ("MEANS", "SUMMARY", "TRANSPOSE"):
        return None
    statements = [s.strip() for s in code_block.split(";") if s.strip()]
    start = next(
        i for i, s in enumerate(statements) if re.match(r"proc\s", s, re.I)
    )
    statements = statements[start:]
    data = re.search(r"\bdata\s*=\s*([&\w.]+)", statements[0], re.I)
    if data is None:
        return None
    text, resolved = resolver.resolve(data.group(1))
    if not resolved:
        return None
    source = _table(resolver, text)
    given = options_after(statements[0][data.end() :])
    if given is None:
        return None
    if procedure == "TRANSPOSE":
        traced = _trace_transpose(
            statements, resolver, step, code_block, given
        )
    else:
        traced = _trace_means(statements, resolver, step, code_block, given)
    if traced is None:
        return None
    result = _traced(code_block, resolver, step, step_name, source, *traced)
    if procedure == "TRANSPOSE":
        _mark_family(result, statements, source)
    return result


def _mark_family(
    result: ExtractResult, statements: list[str], source: Table
) -> None:
    """Mark the output columns of a TRANSPOSE that form a Column family.

    Where only the data holds the names of the new columns, one Column
    family stands for them. The hops from the ID columns choose which
    of those names each value takes.

    Args:
        result: The traced result, changed in place.
        statements: The step's statements, starting at the PROC.
        source: The input table of the step.
    """
    naming = [n.lower() for n in names_of(statements, "id") or []]
    named = "one_new_column_for_each_" + (
        f"value_of_{'_and_'.join(naming)}" if naming else "row_of_input"
    )
    affixes = {
        k: found.group(1) if found else ""
        for k in ("prefix", "suffix")
        for found in [re.search(rf"\b{k}\s*=\s*(\w+)", statements[0], re.I)]
    }
    ids = set()
    for column in result.columns:
        if column.name.lower() == named:
            column.family = {"naming": naming, **affixes}
            ids.add(column.id)
    choosing = {new_column(source.id, n).id.lower() for n in naming}
    for hop in result.lineage:
        if (
            hop.mart_column_id in ids
            and hop.source_column_id.lower() in choosing
        ):
            hop.choosing = True


class Options:
    """One data set's KEEP, DROP and RENAME options.

    Names are upper-cased. A column the options leave out is not read
    or written by the step, so `read` and `written` return None for it.
    """

    def __init__(self, text: str = "") -> None:
        """Read the options from the text inside their brackets.

        Args:
            text: The options as written, without the brackets. Empty
                when the data set has none.
        """
        lists, renames, _ = dataset_lists(text)
        self.keep = {n.upper() for n in lists.get("keep", [])}
        self.drop = {n.upper() for n in lists.get("drop", [])}
        self.new = {o.upper(): n.upper() for n, o in renames.items()}
        self.old = {n: o for o, n in self.new.items()}

    def read(self, name: str) -> str | None:
        """Find the input column that the step calls ``name``.

        Args:
            name: The column name as the step uses it.

        Returns:
            The input column name, or None if the options leave no such
            column.
        """
        old = self.old.get(name, name)
        if name in self.new and name not in self.old:
            return None
        if old in self.drop or (self.keep and old not in self.keep):
            return None
        return old

    def written(self, name: str) -> str | None:
        """Find the output column name for the column ``name``.

        Args:
            name: The column name as the step uses it.

        Returns:
            The name the output gives the column, or None if the options
            leave it out.
        """
        if name in self.drop or (self.keep and name not in self.keep):
            return None
        return self.new.get(name, name)


# the data set option that names the table, not its columns
_SET_LABEL = re.compile(r"(?i)\blabel\s*=\s*(?:'[^'()]*'|\"[^\"()]*\")")


def options_after(text: str) -> Options | None:
    """Read the data set options in brackets at the start of ``text``.

    Args:
        text: The text after the data set name, which may begin with the
            bracketed options.

    Returns:
        The options, empty when there are no brackets, or None where they
        cannot be read for certain.
    """
    text = text.lstrip()
    if not text.startswith("("):
        return Options()
    depth = 0
    for i, c in enumerate(text):
        depth += (c == "(") - (c == ")")
        if not depth:
            body = _SET_LABEL.sub(" ", _WHERE.sub(" ", text[1:i]))
            body = expand_ranges(body)
            return Options(body) if _OPTIONS.fullmatch(body) else None
    return None


def _table(resolver: LogResolver, ref: str) -> Table:
    """Mint the table that a data set reference names.

    Args:
        resolver: Mints the table's identity.
        ref: The data set reference, as written or resolved, with an
            optional libref. A missing libref means WORK.

    Returns:
        The table the reference names.
    """
    lib, _, name = ref.upper().rstrip(".").rpartition(".")
    return resolver.mint.table(lib or "WORK", name)


_KEEPS_FORMAT = re.compile(r"(max|min|mean|sum)\(", re.IGNORECASE)


def _traced(
    code_block: str,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    source: Table,
    outputs: list[tuple[Table, list[_Hop]]],
    flags: list[Flag],
    unsourced: Sequence[tuple[Table, str | None]] = (),
) -> ExtractResult:
    """Build the result for a traced PROC step.

    Each hop becomes a lineage chain from an input column to an output
    column. Output columns with no source column are added without one.

    Args:
        code_block: The source text of the step.
        resolver: Notes the output columns for later steps.
        step: The step the hops belong to.
        step_name: The step name recorded on each hop.
        source: The input table of the step.
        outputs: Each output table with its hops, as
            (output column, input column, logic).
        flags: Flags raised while tracing the step.
        unsourced: Output tables with columns that have no source, as
            (table, column name). Empty names are skipped.

    Returns:
        The columns, lineage chains and flags of the step.
    """
    columns: list[Column] = []
    lineage: list[LineageChain] = []
    for target, hops in outputs:
        for out_name, in_name, logic in hops:
            out_col = new_column(target.id, out_name)
            src_col = new_column(source.id, in_name)
            columns += [out_col, src_col]
            lineage.append(
                LineageChain(
                    id=make_hop_id(step.job_id, out_col.id, src_col.id),
                    mart_column_id=out_col.id,
                    source_column_id=src_col.id,
                    chain_order=1,
                    job_id=step.job_id,
                    step_name=step_name,
                    step_type=StepType.OTHER,
                    transformation_logic=logic,
                    evidence=Evidence.PARSED_SQL,
                    how=Taking.SUMMARY if _KEEPS_FORMAT.match(logic) else None,
                )
            )
        resolver.note_columns(
            (target.libref, target.name),
            list(dict.fromkeys(h[0] for h in hops)),
        )
    columns += [new_column(t.id, name) for t, name in unsourced if name]
    targets = [t for t, _ in outputs]
    return whole_block(
        code_block,
        [source, *targets],
        columns,
        lineage,
        flags,
        targets,
    )


def names_of(statements: list[str], keyword: str) -> list[str] | None:
    """Collect the variable lists of the statements that start with a keyword.

    Args:
        statements: The step's statements.
        keyword: The statement keyword to match, such as ``var``.

    Returns:
        The variable names, upper-cased, or None when the list cannot be
        written out.
    """
    names: list[str] = []
    for s in statements:
        m = re.match(rf"{keyword}\s+([^/]*)", s, re.IGNORECASE)
        if m:
            found = written_out(m.group(1))
            # Which columns a prefix names is not looked up here.
            if found is None or has_prefix(found):
                return None
            names += [
                n.upper()
                for n in found
                if n.lower() not in ("descending", "notsorted")
            ]
    return names


# outputs, flags and, for TRANSPOSE, columns that read none
_Traced = tuple


def _trace_means(
    statements: list[str],
    resolver: LogResolver,
    step: StepRef,
    code_block: str,
    given: Options,
) -> _Traced | None:
    """Trace the columns of a MEANS or SUMMARY step.

    Class, BY and ID columns pass through. Each output statistic reads
    the variable it names, and the WEIGHT and FREQ columns behind it.

    Args:
        statements: The step's statements, starting at the PROC.
        resolver: Resolves macro references in the output names.
        step: The step the flags point at.
        code_block: The source text of the step, for flag snippets.
        given: The options on the input data set.

    Returns:
        The outputs with their hops and any flags, or None where the
        statements do not name the columns.
    """
    kept = [names_of(statements, k) for k in ("class", "by", "id")]
    variables = names_of(statements, "var")
    freq = names_of(statements, "freq")
    every = names_of(statements, "weight")
    if variables is None or freq is None or every is None or None in kept:
        return None
    weights = dict.fromkeys(variables, every)
    for s in statements:
        own = re.match(
            r"var\s+([^/]*)/.*?\bweight\s*=\s*(\w+)", s, re.I | re.S
        )
        if own:
            for name in own.group(1).upper().split():
                weights[name] = [own.group(2).upper()]
    passed = [(n, n, n) for names in kept for n in names]
    outputs = []
    generated: list[str] = []
    for s in statements:
        if not re.match(r"output\b", s, re.IGNORECASE):
            continue
        out = re.search(r"\bout\s*=\s*([&\w.]+)", s, re.IGNORECASE)
        if out is None:
            return None
        text, resolved = resolver.resolve(out.group(1))
        rest = s[out.end() :]
        options = options_after(rest)
        # The options sit in brackets straight after the name.
        rest = re.sub(rf"^\s*{patterns.BRACKETS}", "", rest)
        statistics = _statistics(rest, variables)
        if not resolved or options is None or statistics is None:
            return None
        hops = list(passed)
        for name, variable, logic in statistics:
            read = statistic_reads(
                logic.split("(")[0],
                variable,
                weights.get(variable, []),
                freq,
            )
            hops += [(name, column, logic) for column in read]
        hops += [("_FREQ_", f, f) for f in freq]
        made = ["_TYPE_"] if freq else ["_TYPE_", "_FREQ_"]
        generated += [n for n in made if options.written(n)]
        sourced = []
        for name, variable, logic in hops:
            column = given.read(variable)
            if column is None:
                return None
            if options.written(name):
                sourced.append((options.written(name), column, logic))
        outputs.append((_table(resolver, text), sourced))
    if not outputs:
        return None
    flags = []
    if generated:
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    f"PROC MEANS output {outputs[0][0].name}: "
                    f"{' '.join(dict.fromkeys(generated))} are generated; "
                    "they have no source column"
                ),
                snippet=cut(code_block, 200),
            )
        )
    return outputs, flags


def statistic_reads(
    statistic: str, variable: str, weights: list[str], freq: list[str]
) -> list[str]:
    """List the columns that a statistic of a variable is computed from.

    Args:
        statistic: The statistic keyword, such as ``mean``.
        variable: The variable the statistic is computed for.
        weights: The WEIGHT columns that apply to the variable.
        freq: The FREQ columns of the step.

    Returns:
        The variable, then the weight and frequency columns the statistic
        uses.
    """
    read = [variable]
    if statistic not in _UNWEIGHTED:
        read += weights
    if statistic not in _UNCOUNTED:
        read += freq
    return read


def _statistics(specs: str, variables: list[str]) -> list[_Hop] | None:
    """Read the `stat(vars)=names` requests of an OUTPUT statement as hops.

    Args:
        specs: The text of the OUTPUT statement after its OUT= option.
        variables: The VAR columns, used where a request lists none.

    Returns:
        One hop per requested output name, or None if any part of the
        statement is not of that form or names no variable.
    """
    spec = re.compile(
        r"\s*(\w+)\s*(?:\(([\w\s]*)\))?\s*="
        r"((?:\s*\b\w+\b(?!\s*[(=]))*)"
    )
    hops: list[_Hop] = []
    at = 0
    specs = specs.rstrip()
    while at < len(specs):
        m = spec.match(specs, at)
        if m is None or m.group(1).lower() not in _STATISTICS:
            return None
        statistic = m.group(1).lower()
        listed = m.group(2)
        read = listed.upper().split() if listed is not None else variables
        named = m.group(3).upper().split() or read
        if not read or len(named) > len(read):
            return None
        hops += [
            (out, var, f"{statistic}({var})") for out, var in zip(named, read)
        ]
        at = m.end()
    return hops or None


def _trace_transpose(
    statements: list[str],
    resolver: LogResolver,
    step: StepRef,
    code_block: str,
    given: Options,
) -> _Traced | None:
    """Trace the columns of a TRANSPOSE step.

    BY and COPY columns pass through. `_NAME_` holds the names of the
    VAR columns, text SAS writes, so it has no source; `_LABEL_` is drawn
    from their labels. The other output columns hold their values, and are
    named by the values of the ID column. Those names are not in the code:
    DI's column macros for the output table give them.

    Args:
        statements: The step's statements, starting at the PROC.
        resolver: Resolves macro references and the output table.
        step: The step the flags point at.
        code_block: The source text of the step, for flag snippets.
        given: The options on the input data set.

    Returns:
        The output with its hops, the flags, and the output names that
        have no source, or None where the statements do not name the
        columns.
    """
    head = statements[0]
    out = re.search(r"\bout\s*=\s*([&\w.]+)", head, re.IGNORECASE)
    lists = [names_of(statements, k) for k in ("by", "copy", "id", "var")]
    if out is None or None in lists:
        return None
    text, resolved = resolver.resolve(out.group(1))
    options = options_after(head[out.end() :])
    by, copied, ids, variables = lists
    every_number = not any(re.match(r"var\b", s, re.I) for s in statements)
    if not resolved or options is None or not (variables or every_number):
        return None
    read = {n: given.read(n) for n in [*by, *copied, *ids, *variables]}
    if None in read.values():
        return None
    target = _table(resolver, text)
    declared = _declared(resolver, target)
    renamed = re.search(r"\bname\s*=\s*(\w+)", head, re.IGNORECASE)
    name_column = renamed.group(1).upper() if renamed else "_NAME_"
    label = re.search(r"\blabel\s*=\s*(\w+)", head, re.IGNORECASE)
    label_column = label.group(1).upper() if label else "_LABEL_"
    passed = [(options.written(n), read[n], n) for n in by + copied]
    about = [name_column]
    if label or "_LABEL_" in declared:
        about.append(label_column)
    described = [options.written(n) for n in about]
    apart = {*(p[0] for p in passed), *described}
    apart |= {options.written("_NAME_"), options.written("_LABEL_")}
    values = [n for n in declared if n not in apart]
    hops = [p for p in passed if p[0]]
    written = options.written(name_column)
    named = [(target, written)] if written else []
    if every_number:
        # which columns the data transposes is not written; `_NAME_` is
        # there whatever they are
        flag = Flag(
            ref_id=step_ref(step),
            reason=FlagReason.HAND_WRITTEN_CODE,
            context=f"PROC TRANSPOSE output {target.name} not column-traced",
            snippet=cut(code_block, 200),
        )
        return [(target, hops)], [flag], named
    hops += [
        (column, read[v], v)
        for column in described[1:]  # not `_NAME_`
        if column
        for v in variables
    ]
    for column in values:
        hops += [(column, read[v], v) for v in variables]
        hops += [(column, read[i], i) for i in ids]
    if not values:  # the values go to a Column family
        family = "one_new_column_for_each_" + (
            f"value_of_{'_and_'.join(ids)}" if ids else "row_of_input"
        )
        hops += [(family.lower(), read[v], v) for v in [*variables, *ids]]
    context = f"PROC TRANSPOSE output {target.name}: columns named by "
    context += f"the values of {' '.join(ids)}" if ids else "the data"
    if values:
        context += (
            f"; {' '.join(values)} are the names in the step's column macros"
        )
    else:
        context += "; the values in them are not traced"
    flags = [
        Flag(
            ref_id=step_ref(step),
            reason=FlagReason.DYNAMIC_COLUMN_NAME,
            context=context,
            snippet=cut(code_block, 200),
        )
    ]
    return [(target, hops)], flags, named


def _declared(resolver: LogResolver, target: Table) -> list[str]:
    """List the columns that DI's `_OUTPUTn_col` macros give ``target``.

    Args:
        resolver: Holds the column macros the DI code defines.
        target: The output table whose columns are wanted.

    Returns:
        The column names, upper-cased, in the order the macros list them.
    """
    names: list[str] = []
    for n in range(1, int(resolver.get("_OUTPUT_count") or 1) + 1):
        count = resolver.get(f"_OUTPUT{n}_col_count") or "0"
        for i in range(int(count) if count.isdigit() else 0):
            prefix = f"_OUTPUT{n}_col{i}"
            table, _ = resolver.resolve(resolver.get(f"{prefix}_table") or "")
            lib, _, name = table.upper().rpartition(".")
            if (lib or "WORK", name) == (target.libref, target.name):
                column = resolver.get(f"{prefix}_name")
                if column:
                    names.append(column.upper())
    return names
