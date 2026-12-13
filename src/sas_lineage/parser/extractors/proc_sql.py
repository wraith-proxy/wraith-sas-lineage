"""
PROC SQL extractor.

Handles CREATE TABLE ... AS SELECT patterns. Emits the output table, source
tables, the output columns (one per SELECT-list item), the source columns they
derive from, and a column-level lineage edge per derivation carrying the
verbatim expression as transformation_logic.

Unresolvable items (macros in the target or an expression) are flagged, never
dropped. `SELECT *` is left to schema enrichment downstream. No columns are
invented.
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
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import extract_sql_tables, scan_tokens


def _unwrap(expr: str) -> str:
    """Drop the redundant parentheses DI wraps round a bare expression."""
    while expr.startswith("(") and expr.endswith(")"):
        depth = 0
        for i, ch in enumerate(expr):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(expr) - 1:
                return expr
        expr = expr[1:-1].strip()
    return expr


def _item_parts(item: str) -> tuple[str, str]:
    """A SELECT-list item as (output column name, source expression)."""
    item = patterns.SQL_ITEM_ATTRS.sub("", item)
    alias_match = patterns.SQL_ITEM_ALIAS.search(item)
    if alias_match:
        return (
            alias_match.group(1).upper(),
            _unwrap(item[: alias_match.start()].strip()),
        )
    qual = patterns.SQL_QUALIFIED_COL.search(item)
    return (qual.group(2) if qual else item).upper(), _unwrap(item)


def _split_top_level(select_list: str) -> list[str]:
    """Split a SELECT list on depth-0 commas, ignoring those in strings."""
    items: list[str] = []
    last = 0
    for t in scan_tokens(select_list):
        if t.kind == "comma" and t.depth == 0:
            items.append(select_list[last : t.start])
            last = t.end
    items.append(select_list[last:])
    return [i.strip() for i in items if i.strip()]


def _split_select_from(rest: str) -> tuple[str, str]:
    """Split ``<select-list> from <from-clause>`` at the depth-0 FROM.

    ``rest`` begins just after ``... as select``. Stops at the depth-0 ``;``
    that ends the statement. A select with no FROM yields an empty clause.
    """
    end = len(rest)
    from_pos = None
    for t in scan_tokens(rest):
        if t.depth == 0 and t.kind == "semi":
            end = t.start
            break
        if (
            t.depth == 0
            and t.kind == "ident"
            and t.value == "from"
            and from_pos is None
        ):
            from_pos = t.start
    if from_pos is None:
        return rest[:end], ""
    return rest[:from_pos], rest[from_pos:end]


def _is_loader_map(from_clause: str, resolver: LogResolver) -> bool:
    """A view reading ``&etls_lastTable`` (or nothing) is the loader's map."""
    clause = from_clause.strip()
    if not clause:
        return resolver.get("etls_lastTable") is not None
    return bool(re.fullmatch(r"from\s+&etls_lastTable\.?", clause, re.I))


_CALCULATED = re.compile(r"\bcalculated\s+(\w+)", re.IGNORECASE)


class ProcSqlExtractor:
    """Extracts column-level lineage from PROC SQL CREATE TABLE statements."""

    def can_extract(self, code_block: str) -> bool:
        return bool(patterns.PROC_SQL.search(code_block))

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

        for m in patterns.SQL_CREATE_TABLE.finditer(code_block):
            libref = (m.group(1) or "WORK").upper()
            tables.append(resolver.mint.table(libref, m.group(2).upper()))

        for mm in re.finditer(
            r"\bcreate\s+table\s+(&\w+)", code_block, re.IGNORECASE
        ):
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.MACRO_UNRESOLVED,
                    context=f"CREATE TABLE target is macro {mm.group(1)}",
                    snippet=mm.group(0),
                )
            )

        for stmt in patterns.SQL_CREATE_AS_SELECT.finditer(code_block):
            out_libref = (stmt.group(1) or "WORK").upper()
            out_dsn = stmt.group(2).upper()
            out_table = resolver.mint.table(out_libref, out_dsn)
            tables.append(out_table)

            select_list, from_clause = _split_select_from(
                code_block[stmt.end() :]
            )
            aliases = self._build_sources(
                select_list + from_clause,
                resolver,
                step_ref(step),
                tables,
                flags,
            )
            if out_dsn == "ETLS_KEYED":
                self._define_keyed(
                    (out_libref, out_dsn),
                    _split_top_level(select_list),
                    aliases,
                    resolver,
                )
                continue
            if _is_loader_map(from_clause, resolver):
                # The Table Loader's own column map: DI draws one hop
                # from the loader's input to the target, not two.
                source = self._loader_input(from_clause, aliases, resolver)
                if source:
                    computed = {
                        name
                        for name, expr in map(
                            _item_parts, _split_top_level(select_list)
                        )
                        if not expr.isidentifier()
                    }
                    mapping = {}
                    for item in _split_top_level(select_list):
                        name, expr = _item_parts(item)
                        read = self._source_columns(
                            expr, aliases, resolver, [], [], [], "", {}
                        )
                        names = [c.name for c in read]
                        if not names and not expr.isidentifier():
                            names = _bare_refs(expr)
                        mapping[name.upper()] = names
                    resolver.define_relay(
                        (out_libref, out_dsn), source, computed, mapping
                    )
                continue
            self._extract_select(
                _split_top_level(select_list),
                None,
                out_table,
                aliases,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
            )

        for stmt in patterns.SQL_INSERT_SELECT.finditer(code_block):
            target = resolver.mint.table(
                (stmt.group(1) or "WORK").upper(), stmt.group(2).upper()
            )
            tables.append(target)
            select_list, from_clause = _split_select_from(
                code_block[stmt.end() :]
            )
            aliases = self._build_sources(
                select_list + from_clause,
                resolver,
                step_ref(step),
                tables,
                flags,
            )
            self._extract_select(
                _split_top_level(select_list),
                [c.strip().upper() for c in stmt.group(3).split(",")],
                target,
                aliases,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
            )

        return tables, columns, lineage, flags

    def _build_sources(
        self,
        buffer: str,
        resolver: LogResolver,
        ref_id: str,
        tables: list[Table],
        flags: list[Flag],
    ) -> dict[str, tuple[str, str]]:
        """Emit source tables; map each table name + alias to (libref, name).

        A macro-named source resolves via the log; unresolved ones are
        flagged and contribute no table (F6, flag-never-drop).
        """
        aliases: dict[str, tuple[str, str]] = {}
        had_unresolved = False
        for libref, table, alias in extract_sql_tables(buffer):
            # Three-part dotted ref (e.g. A.B.C) is unparseable; flag it.
            if libref == "__UNPARSEABLE__":
                flags.append(
                    Flag(
                        ref_id=ref_id,
                        reason=FlagReason.MACRO_UNRESOLVED,
                        context=(
                            f"Unparseable three-part table ref: {table!r}"
                        ),
                        snippet=table,
                    )
                )
                continue
            if table.startswith("&"):
                resolved, ok = resolver.resolve(table)
                if not ok:
                    flag_macro(table, resolver, ref_id, flags)
                    had_unresolved = True
                    continue
                lib, _, name = resolved.upper().partition(".")
                if not name:
                    lib, name = "WORK", lib
            else:
                lib = (libref or "WORK").upper()
                name = table.upper()
            tables.append(resolver.mint.table(lib, name))
            aliases[name] = (lib, name)
            if alias:
                aliases[alias.upper()] = (lib, name)
        # An unresolved macro source alongside resolved ones means column
        # attribution via aliases is partial; flag it so nothing is silently
        # mis-attributed (flag-never-drop).
        if had_unresolved and aliases:
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=(
                        "Unresolved macro source alongside resolved sources;"
                        " column attribution is partial/suspect"
                    ),
                    snippet=buffer[:200],
                )
            )
        return aliases

    def _define_keyed(
        self,
        table: tuple[str, str],
        items: list[str],
        aliases: dict[str, tuple[str, str]],
        resolver: LogResolver,
    ) -> None:
        """The Surrogate Key Generator's key join: ``s.*`` plus key columns.

        No edges here: the generator's DATA step turns this work table into
        the step's output (see ``skg``), as DI's own map does.
        """
        source = None
        keys: dict[str, tuple[str, str]] = {}
        for item in items:
            if item.endswith(".*"):
                source = aliases.get(item[:-2].strip().upper())
                continue
            name, expr = _item_parts(item)
            alias, _, _ = expr.partition(".")
            if alias.upper() in aliases and "." in expr:
                keys[name] = aliases[alias.upper()]
        if source:
            resolver.define_keyed(table, source, keys)

    def _loader_input(
        self,
        from_clause: str,
        aliases: dict[str, tuple[str, str]],
        resolver: LogResolver,
    ) -> tuple[str, str] | None:
        """The one table a Table Loader map reads, if it can be named."""
        if from_clause.strip():
            sources = set(aliases.values())
        else:
            last, ok = resolver.resolve("&etls_lastTable")
            lib, _, name = last.upper().partition(".")
            sources = {(lib, name)} if ok and name else set()
        return sources.pop() if len(sources) == 1 else None

    def _extract_select(
        self,
        items: list[str],
        out_names: list[str] | None,
        out_table: Table,
        aliases: dict[str, tuple[str, str]],
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        tables: list[Table],
        columns: list[Column],
        lineage: list[LineageChain],
        flags: list[Flag],
    ) -> None:
        derived: dict[str, list[Column]] = {}
        names: list[str] = []
        for pos, item in enumerate(items):
            if item == "*" or item.endswith(".*"):
                continue

            out_name, expr = _item_parts(item)
            if out_names is not None:
                out_name = out_names[pos]

            out_col = new_column(out_table.id, out_name)
            names.append(out_name.upper())
            columns.append(out_col)

            if "&" in expr:
                flag_macro(
                    expr,
                    resolver,
                    column_ref(out_col.id),
                    flags,
                )

            sources = self._source_columns(
                expr,
                aliases,
                resolver,
                tables,
                columns,
                flags,
                column_ref(out_col.id),
                derived,
            )
            derived[out_name.upper()] = sources
            for src_col in sources:
                lineage.append(
                    LineageChain(
                        id=make_hop_id(step.job_id, out_col.id, src_col.id),
                        mart_column_id=out_col.id,
                        source_column_id=src_col.id,
                        chain_order=1,
                        job_id=step.job_id,
                        step_name=step_name,
                        step_type=StepType.PROC_SQL,
                        transformation_logic=expr,
                        evidence=Evidence.PARSED_SQL,
                    )
                )
        resolver.note_columns((out_table.libref, out_table.name), names)

    def _source_columns(
        self,
        expr: str,
        aliases: dict[str, tuple[str, str]],
        resolver: LogResolver,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
        ref_id: str,
        derived: dict[str, list[Column]],
    ) -> list[Column]:
        found: list[Column] = []
        for name in dict.fromkeys(_CALCULATED.findall(expr)):
            found.extend(derived.get(name.upper(), []))
        qualified = list(
            dict.fromkeys(patterns.SQL_QUALIFIED_COL.findall(expr))
        )
        if qualified:
            for alias, col in qualified:
                libref, name = aliases.get(
                    alias.upper(), ("WORK", alias.upper())
                )
                real = resolver.through_relay((libref, name), col)
                if real is None:
                    continue
                libref, name = real
                tbl = resolver.mint.table(libref, name)
                tables.append(tbl)
                src_col = new_column(tbl.id, col.upper())
                columns.append(src_col)
                found.append(src_col)
        elif len(aliases) == 1:
            ((libref, name),) = set(aliases.values())
            for ident in _bare_refs(expr):
                real = resolver.through_relay((libref, name), ident)
                if real is None:
                    continue
                tbl = resolver.mint.table(*real)
                tables.append(tbl)
                src_col = new_column(tbl.id, ident)
                columns.append(src_col)
                found.append(src_col)
        elif expr.isidentifier() and len(set(aliases.values())) > 1:
            n = len(set(aliases.values()))
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=f"unqualified column {expr} in {n}-table join",
                    snippet=expr,
                )
            )
        return found


_LITERAL = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")


_SQL_WORDS = frozenset(
    "as case when then else end is null not and or in like between "
    "distinct all exists missing contains calculated".split()
)
_CALCULATED_REF = re.compile(r"\bcalculated\s+\w+", re.I)


def _bare_refs(expr: str) -> list[str]:
    """Unqualified columns an expression reads (not function calls)."""
    text = _CALCULATED_REF.sub(" ", _LITERAL.sub(" ", expr))
    return [
        r.upper()
        for r in dict.fromkeys(patterns.BARE_IDENT.findall(text))
        if r.lower() not in _SQL_WORDS
    ]
