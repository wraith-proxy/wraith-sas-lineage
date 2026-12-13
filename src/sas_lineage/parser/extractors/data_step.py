"""
DATA step extractor.

Identifies output dataset, source datasets (SET/MERGE/MODIFY/UPDATE),
and captures assignment/CASE expressions as transformation logic.

Hard cases flagged (not dropped):
  - Unresolved macros in dataset names -> macro_unresolved
  - Dynamic column names (&var-based output) -> dynamic_column_name
  - Hand-written logic with no clear attribution -> hand_written_code
"""

from __future__ import annotations

import re

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    step_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StepType,
    Table,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    new_column,
)
from sas_lineage.parser.extractors.skg import keyed_pass
from sas_lineage.parser.log_resolver import LogResolver

# First tokens that mean a line is a statement, not a column assignment.
_NON_ASSIGN = {
    "if",
    "then",
    "else",
    "do",
    "end",
    "by",
    "set",
    "merge",
    "modify",
    "update",
    "where",
    "retain",
    "format",
    "length",
    "label",
    "keep",
    "drop",
    "rename",
    "array",
    "call",
    "put",
    "output",
    "run",
    "data",
    "attrib",
    "informat",
    "when",
    "select",
    "otherwise",
    "stop",
    "return",
}

# SAS functions/keywords that BARE_IDENT leaks as if they were source
# columns. Filtered out before building lineage edges (F4).
_NON_REF = frozenset(
    {
        "dt",
        "case",
        "when",
        "then",
        "else",
        "end",
        "and",
        "or",
        "not",
        "in",
        "like",
        "intnx",
        "intck",
        "input",
        "put",
        "today",
        "datepart",
        "mdy",
        "year",
        "month",
        "day",
        "sum",
        "mean",
        "min",
        "max",
        "coalesce",
    }
)

# Strip string literals ('...'/"...") so words inside them aren't read as
# columns; then strip format/informat refs (BEST12., $CHAR10.).
# Doubled-quote escapes inside strings ('it''s', "he""said") are valid SAS;
# the inner '' / "" must not end the match early (F-str-escape).
_STR_LITERAL = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
_FORMAT_REF = re.compile(r"\$?[A-Za-z]\w*\d*\.\d*")

# SET/MERGE clause parsing (F9): drop dataset options, then read each
# whitespace-separated `[libref.]dataset` token so all sources are captured.
# One-level nesting supports where=(x>0) style dataset options.
_DS_OPTION = re.compile(r"\((?:[^()]*|\([^()]*\))*\)")
# libref capped at 8 chars (SAS limit); dataset name unbounded (&macro ok).
_DS_REF = re.compile(r"(?:([A-Za-z]\w{0,7})\.)?(&?\w+)")
# One dataset on a DATA/SET/MERGE statement with its option list; a
# statement option (`end = eof`) is matched first so it is skipped.
_DS_TOKEN = re.compile(
    r"\b\w+\s*=\s*[\w&.]+(?P<skip>)"
    r"|(?P<ref>(?:[A-Za-z]\w{0,7}\.)?&?\w+)\s*"
    r"(?P<opt>\((?:[^()]*|\([^()]*\))*\))?"
)
_KEEP_OPT = re.compile(r"\bkeep\s*=\s*([^=]*?)(?=\s+\w+\s*=|$)", re.I)
_KEEP_STMT = re.compile(r"(?:^|;)\s*keep\s+([^;]+);", re.I | re.M)
# `if cond then X = ...;` / `else X = ...;`: an assignment DATA_ASSIGN
# cannot see because it does not start the statement.
_COND_ASSIGN = re.compile(
    r"\b(?:then|else)\s+([A-Za-z_]\w*)\s*=\s*([^;]+)", re.I
)
# A retained column is an accumulator: its own previous value is not read
# from the input table.
_RETAIN_STMT = re.compile(r"\bretain\b([^;]*);", re.I)
_OUTPUT_STMT = re.compile(r"\boutput\b\s*([\w.&]*)\s*;", re.I)
# Hash lookups: `declare hash h(dataset: "LIB.DS(...)")` + `h.defineData(..)`
_HASH_DECL = re.compile(
    r"declare\s+hash\s+(\w+)\s*\(\s*dataset\s*:\s*[\"']([^\"'(]+)",
    re.I,
)
_HASH_DATA = re.compile(r"\b(\w+)\.defineData\s*\(([^)]*)\)", re.I)
_QUOTED = re.compile(r"[\"']([^\"']+)[\"']")


class DataStepExtractor:
    """Extracts column-level lineage from a DATA step block."""

    def can_extract(self, code_block: str) -> bool:
        return bool(
            patterns.DATA_STMT.search(code_block)
            and not patterns.DATA_INFILE.search(code_block)
        )

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> tuple[list[Table], list[Column], list[LineageChain], list[Flag]]:
        tables: list[Table] = []
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        flags: list[Flag] = []

        if keyed_pass(code_block, resolver):
            return tables, columns, lineage, flags

        # DATA _null_ produces no dataset: nothing to attribute.
        if patterns.DATA_NULL.search(code_block):
            return tables, columns, lineage, flags

        output_libref, output_dsn = _parse_data_target(
            code_block, resolver, flags, step
        )
        if not output_dsn:
            return tables, columns, lineage, flags

        out_table = resolver.mint.table(output_libref or "WORK", output_dsn)
        outputs = _outputs(code_block, resolver)
        sources = _parse_sources(code_block, resolver, flags, step)
        source_tables = [
            resolver.mint.table(lib or "WORK", dsn) for lib, dsn, _ in sources
        ]
        tables.append(out_table)
        tables.extend(source_tables)

        scd_target = resolver.scd2_target()
        if scd_target and resolver.is_scd2_scratch(
            out_table.libref, out_table.name
        ):
            # DI's hand-written SCD2 loader stages work through scratch
            # tables; the key draws one hop, source -> loader target.
            if any(
                resolver.is_scd2_scratch(t.libref, t.name)
                for t in source_tables
            ):
                return tables, columns, lineage, flags
            out_table = resolver.mint.table(*scd_target)
            tables.append(out_table)
            outputs = [(scd_target[0], scd_target[1], None)]

        targets = [(out_table, outputs[0][2] if outputs else None)]
        for lib, dsn, keep in outputs[1:]:
            extra = resolver.mint.table(lib or "WORK", dsn)
            tables.append(extra)
            targets.append((extra, keep))
        stmt_keep = _KEEP_STMT.search(code_block)
        if stmt_keep:
            targets = [
                (t, keep or stmt_keep.group(1).upper().split())
                for t, keep in targets
            ]

        if not sources:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=(
                        f"DATA step {output_dsn} has no SET/MERGE/MODIFY"
                    ),
                    snippet=code_block[:200],
                )
            )
        elif len(source_tables) > 1 and not any(k for *_, k in sources):
            n = len(source_tables)
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.MULTI_SOURCE,
                    context=(
                        f"DATA step {output_dsn} MERGEs {n} sources; "
                        "per-column upstream unresolved"
                    ),
                    snippet=code_block[:200],
                )
            )

        lookups = {}
        for col, (lib, dsn) in _hash_columns(code_block, resolver).items():
            lookup = resolver.mint.table(lib or "WORK", dsn)
            tables.append(lookup)
            lookups[col] = lookup.id
        origin = _Origin(
            [(t.id, keep) for t, (_, _, keep) in zip(source_tables, sources)],
            lookups,
        )
        _extract_columns(
            code_block,
            targets,
            origin,
            resolver,
            step,
            step_name,
            columns,
            lineage,
            flags,
        )

        return tables, columns, lineage, flags


class _Origin:
    """Which input table a column read in the step comes from."""

    def __init__(
        self,
        sources: list[tuple[str, list[str] | None]],
        lookups: dict[str, str],
    ) -> None:
        self._sources = sources
        self._lookups = lookups

    def of(self, column: str) -> list[str]:
        if column in self._lookups:
            return [self._lookups[column]]
        holders = [t for t, keep in self._sources if keep and column in keep]
        if holders:
            return holders
        if len(self._sources) == 1:
            return [self._sources[0][0]]
        return []

    def holds(self, column: str) -> bool:
        """A source's KEEP list names the column: it exists on the input."""
        return any(keep and column in keep for _, keep in self._sources)

    def passthrough(self) -> list[str]:
        """Columns a target without its own KEEP takes from its source."""
        if len(self._sources) == 1 and self._sources[0][1]:
            return self._sources[0][1]
        return []


def _parse_data_target(
    code: str,
    resolver: LogResolver,
    flags: list[Flag],
    step: StepRef,
) -> tuple[str | None, str | None]:
    m = patterns.DATA_TARGET.search(code)
    if not m:
        return None, None

    if m.group(1) and m.group(2):
        libref, dsn = m.group(1), m.group(2)
    elif m.group(3):
        libref, dsn = None, m.group(3)
    else:
        return None, None

    raw_dsn = dsn
    if "&" in raw_dsn:
        dsn, ok = resolver.resolve(raw_dsn)
        if not ok:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.MACRO_UNRESOLVED,
                    context=f"DATA target has unresolved macro: {raw_dsn}",
                    snippet=raw_dsn,
                )
            )
    if not dsn:
        return libref, None
    return _split_resolved(libref, dsn.upper())


def _outputs(
    code: str, resolver: LogResolver
) -> list[tuple[str | None, str, list[str] | None]]:
    """Every dataset on the DATA statement, with its KEEP list if any."""
    m = re.match(r"\s*data\s+([^;]*);", code, re.IGNORECASE)
    if not m:
        return []
    return [
        (*_split_resolved(lib, dsn.upper()), keep)
        for lib, dsn, keep in _ds_tokens(m.group(1), resolver)
    ]


def _ds_tokens(
    text: str, resolver: LogResolver
) -> list[tuple[str | None, str, list[str] | None]]:
    tokens = []
    for m in _DS_TOKEN.finditer(text):
        if m.group("ref") is None:
            continue
        ref = _DS_REF.fullmatch(m.group("ref"))
        if not ref:
            continue
        keep = None
        if m.group("opt"):
            inner = _DS_OPTION.sub(" ", m.group("opt")[1:-1])
            kept = _KEEP_OPT.search(inner)
            if kept:
                keep = kept.group(1).upper().split()
        tokens.append((ref.group(1), ref.group(2), keep))
    return tokens


def _hash_columns(
    code: str, resolver: LogResolver
) -> dict[str, tuple[str | None, str]]:
    """Columns a hash lookup supplies -> the table the hash is built from."""
    built = {}
    for name, ds in _HASH_DECL.findall(code):
        ref = _DS_REF.fullmatch(ds.strip())
        if ref:
            dsn, _ = resolver.resolve(ref.group(2))
            built[name.lower()] = _split_resolved(ref.group(1), dsn.upper())
    cols = {}
    for name, args in _HASH_DATA.findall(code):
        if name.lower() in built:
            for col in _QUOTED.findall(args):
                cols[col.upper()] = built[name.lower()]
    return cols


def _split_resolved(libref: str | None, dsn: str) -> tuple[str | None, str]:
    """A macro can resolve to a two-level name: &SYSLAST -> STG.ORDERS."""
    if libref is None and "." in dsn:
        lib, name = dsn.split(".", 1)
        return lib, name
    return libref, dsn


def _parse_sources(
    code: str,
    resolver: LogResolver,
    flags: list[Flag],
    step: StepRef,
) -> list[tuple[str | None, str, list[str] | None]]:
    sources: list[tuple[str | None, str, list[str] | None]] = []
    for m in patterns.SET_STMT.finditer(code):
        for libref, dsn, keep in _ds_tokens(m.group(2), resolver):
            if "&" in dsn:
                resolved, ok = resolver.resolve(dsn)
                if not ok:
                    flags.append(
                        Flag(
                            ref_id=step_ref(step),
                            reason=FlagReason.MACRO_UNRESOLVED,
                            context=f"SET source unresolved: {dsn}",
                            snippet=dsn,
                        )
                    )
                    continue
                dsn = resolved
            sources.append((*_split_resolved(libref, dsn.upper()), keep))
    return sources


def _extract_columns(
    code: str,
    targets: list[tuple[Table, list[str] | None]],
    origin: _Origin,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    columns: list[Column],
    lineage: list[LineageChain],
    flags: list[Flag],
) -> None:
    """Edges into each target: its assignments, then its other kept columns.

    An assignment lands on a target only if the target keeps that column and
    the assignment runs before one of the target's OUTPUT statements.
    """
    outputs = _output_positions(code, targets, resolver)
    assignments = sorted(
        (
            m
            for m in (
                *patterns.DATA_ASSIGN.finditer(code),
                *_COND_ASSIGN.finditer(code),
            )
            if m.group(1).lower() not in _NON_ASSIGN
        ),
        key=lambda m: m.start(),
    )
    retained = {
        w.upper()
        for m in _RETAIN_STMT.finditer(code)
        for w in re.findall(r"[A-Za-z_]\w*", m.group(1))
    }
    for table, keep in targets:
        seen: set[tuple[str, str]] = set()
        assigned: set[str] = set()
        for m in assignments:
            out_name = m.group(1).upper()
            if keep is not None and out_name not in keep:
                continue
            if not _runs_before_output(m.start(), outputs[table.id]):
                continue
            assigned.add(out_name)
            rhs = m.group(2).strip()
            out_col = new_column(table.id, out_name)
            columns.append(out_col)
            if "&" in rhs:
                flag_macro(rhs, resolver, column_ref(out_col.id), flags)
            cleaned = _STR_LITERAL.sub(" ", rhs)
            cleaned = _FORMAT_REF.sub(" ", cleaned)
            refs = dict.fromkeys(
                r.upper()
                for r in patterns.BARE_IDENT.findall(cleaned)
                if r.lower() not in _NON_REF
            )
            for ref in refs:
                if (
                    ref == out_name
                    and ref in retained
                    and not origin.holds(ref)
                ):
                    continue
                for src_tid in origin.of(ref):
                    _edge(
                        out_col,
                        src_tid,
                        ref,
                        rhs,
                        step,
                        step_name,
                        columns,
                        lineage,
                        seen,
                    )
        for name in keep if keep is not None else origin.passthrough():
            if name in assigned:
                continue
            out_col = new_column(table.id, name)
            columns.append(out_col)
            for src_tid in origin.of(name):
                _edge(
                    out_col,
                    src_tid,
                    name,
                    name,
                    step,
                    step_name,
                    columns,
                    lineage,
                    seen,
                )


def _edge(
    out_col: Column,
    src_tid: str,
    src_name: str,
    logic: str,
    step: StepRef,
    step_name: str,
    columns: list[Column],
    lineage: list[LineageChain],
    seen: set[tuple[str, str]],
) -> None:
    src_col = new_column(src_tid, src_name)
    if (out_col.id, src_col.id) in seen:
        return
    seen.add((out_col.id, src_col.id))
    columns.append(src_col)
    lineage.append(
        LineageChain(
            id=make_hop_id(step.job_id, out_col.id, src_col.id),
            mart_column_id=out_col.id,
            source_column_id=src_col.id,
            chain_order=1,
            job_id=step.job_id,
            step_name=step_name,
            step_type=StepType.DATA,
            transformation_logic=logic,
            evidence=Evidence.PARSED_SQL,
        )
    )


def _output_positions(
    code: str,
    targets: list[tuple[Table, list[str] | None]],
    resolver: LogResolver,
) -> dict[str, list[int]]:
    """Per target table id, where the step OUTPUTs to it.

    A step with no OUTPUT statement outputs every target at its end; an
    OUTPUT naming nothing outputs them all.
    """
    by_name = {f"{t.libref}.{t.name}": t.id for t, _ in targets}
    positions: dict[str, list[int]] = {t.id: [] for t, _ in targets}
    explicit = False
    for m in _OUTPUT_STMT.finditer(code):
        explicit = True
        name = m.group(1)
        if not name:
            for tid in positions:
                positions[tid].append(m.start())
            continue
        resolved, _ = resolver.resolve(name)
        lib, dsn = _split_resolved(None, resolved.upper())
        tid = by_name.get(f"{lib or 'WORK'}.{dsn}")
        if tid:
            positions[tid].append(m.start())
    if not explicit:
        return {tid: [len(code)] for tid in positions}
    return {tid: pos or [len(code)] for tid, pos in positions.items()}


def _runs_before_output(at: int, positions: list[int]) -> bool:
    return any(p > at for p in positions)
