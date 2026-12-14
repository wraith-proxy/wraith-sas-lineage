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
from collections.abc import Iterable
from typing import NamedTuple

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
    Span,
    StatementDraft,
    StepType,
    Table,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    new_column,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import (
    extract_scoped_tables,
    inline_views,
    scan_tokens,
    split_set_operations,
    statement_end,
    subquery_spans,
)


def _unwrap(expr: str) -> str:
    """Drop the redundant parentheses DI wraps round a bare expression."""
    while expr.startswith("(") and expr.endswith(")"):
        depth = 0
        for i, ch in enumerate(expr):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(expr) - 1:
                return expr
        inner = expr[1:-1].strip()
        if re.match(r"select\b", inner, re.I):
            return expr
        expr = inner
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
    end = statement_end(rest)
    from_pos = None
    for t in scan_tokens(rest[:end]):
        if (
            t.depth == 0
            and t.kind == "ident"
            and t.value == "from"
            and from_pos is None
        ):
            from_pos = t.start
            break
    if from_pos is None:
        return rest[:end], ""
    return rest[:from_pos], rest[from_pos:end]


def _is_loader_map(from_clause: str, resolver: LogResolver) -> bool:
    """A view reading ``&etls_lastTable`` (or nothing) is the loader's map."""
    clause = from_clause.strip()
    if not clause:
        return resolver.get("etls_lastTable") is not None
    return bool(re.fullmatch(r"from\s+&etls_lastTable\.?", clause, re.I))


def _fills_a_loader_map(
    names: list[str],
    sources: Iterable[tuple[str, str]],
    resolver: LogResolver,
) -> bool:
    """An INSERT listing every column of the loader map it reads.

    DI's Table Loader writes the table's whole shape that way; a
    hand-written INSERT list may name only some of its columns.
    """
    for source in sources:
        relay = resolver.relay_map(source)
        if relay and set(relay[1]) <= set(names):
            return True
    return False


_CALCULATED = re.compile(r"\bcalculated\s+(\w+)", re.IGNORECASE)


class View(NamedTuple):
    """A query's output: its named columns, and the candidate sources its
    ``*`` items expand to (tables and views; their columns are unnamed)."""

    columns: dict[str, list[Column]]
    tables: list[tuple[str, str]]
    views: list[View]


class Views(dict[str, View]):
    """The inline views of one FROM clause, by alias, and the real
    tables that clause names beside them."""

    tables: list[tuple[str, str]]

    def __init__(self, tables: list[tuple[str, str]]) -> None:
        super().__init__()
        self.tables = tables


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
    ) -> ExtractResult:
        tables: list[Table] = []
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        flags: list[Flag] = []
        drafts: list[StatementDraft] = []
        outputs: list[Table] = []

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
            outputs.append(out_table)

            body = code_block[stmt.end() :]
            first, *later = split_set_operations(body[: statement_end(body)])
            select_list, from_clause = _split_select_from(first)
            query_aliases: dict[str, str] = {}
            aliases = self._build_sources(
                select_list + from_clause,
                resolver,
                step_ref(step),
                tables,
                flags,
                query_aliases,
            )
            first_edge = len(lineage)
            views = self._inline_views(
                from_clause,
                resolver,
                step_ref(step),
                tables,
                columns,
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
                views=views,
            )
            self._extract_later_branches(
                later,
                [_item_parts(i)[0] for i in _split_top_level(select_list)],
                out_table,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
            )
            self._draft(
                drafts,
                code_block,
                stmt,
                lineage[first_edge:],
                query_aliases,
            )

        for stmt in patterns.SQL_INSERT_SELECT.finditer(code_block):
            target = resolver.mint.table(
                (stmt.group(1) or "WORK").upper(), stmt.group(2).upper()
            )
            tables.append(target)
            outputs.append(target)
            body = code_block[stmt.end() :]
            first, *later = split_set_operations(body[: statement_end(body)])
            select_list, from_clause = _split_select_from(first)
            query_aliases = {}
            aliases = self._build_sources(
                select_list + from_clause,
                resolver,
                step_ref(step),
                tables,
                flags,
                query_aliases,
            )
            first_edge = len(lineage)
            out_names = [c.strip().upper() for c in stmt.group(3).split(",")]
            views = self._inline_views(
                from_clause,
                resolver,
                step_ref(step),
                tables,
                columns,
                flags,
            )
            self._extract_select(
                _split_top_level(select_list),
                out_names,
                target,
                aliases,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
                partial=not _fills_a_loader_map(
                    out_names, aliases.values(), resolver
                ),
                views=views,
            )
            self._extract_later_branches(
                later,
                out_names,
                target,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
            )
            self._draft(
                drafts,
                code_block,
                stmt,
                lineage[first_edge:],
                query_aliases,
            )

        return ExtractResult(tables, columns, lineage, flags, drafts, outputs)

    @staticmethod
    def _draft(
        drafts: list[StatementDraft],
        code_block: str,
        head: re.Match,
        edges: list[LineageChain],
        query_aliases: dict[str, str],
    ) -> None:
        """One Statement from its head to its `;`, if it produced hops."""
        if not edges:
            return
        end = head.end() + statement_end(code_block[head.end() :])
        end = min(end + 1, len(code_block))
        drafts.append(
            StatementDraft(Span(head.start(), end), edges, query_aliases)
        )

    def _build_sources(
        self,
        buffer: str,
        resolver: LogResolver,
        ref_id: str,
        tables: list[Table],
        flags: list[Flag],
        query_aliases: dict[str, str],
    ) -> dict[str, tuple[str, str]]:
        """Emit source tables; map each table name + alias to (libref, name).

        ``query_aliases`` gains each alias the statement gives a table,
        as alias -> table id, in the case written. An alias bound to two
        tables keeps its first (outermost) table and is flagged.

        A macro-named source resolves via the log; unresolved ones are
        flagged and contribute no table (F6, flag-never-drop).
        """
        aliases: dict[str, tuple[str, str]] = {}
        outer_keys: set[str] = set()
        had_unresolved = False
        for (libref, table, alias), outer in extract_scoped_tables(buffer):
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
            table_id = resolver.mint.table(lib, name).id
            tables.append(resolver.mint.table(lib, name))
            aliases[name] = (lib, name)
            if alias:
                key = alias.upper()
                held = next(
                    (a for a in query_aliases if a.upper() == key), None
                )
                if held is not None and query_aliases[held] != table_id:
                    flags.append(
                        Flag(
                            ref_id=ref_id,
                            reason=FlagReason.QUERY_ALIAS_REBOUND,
                            context=(
                                f"Query alias {alias} names two tables in one"
                                " statement; its columns are ambiguous"
                            ),
                            snippet=buffer[:200],
                        )
                    )
                if outer or key not in outer_keys:
                    aliases[key] = (lib, name)
                if outer:
                    outer_keys.add(key)
                if held is None:
                    query_aliases[alias] = table_id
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

    def _inline_views(
        self,
        from_clause: str,
        resolver: LogResolver,
        ref_id: str,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
    ) -> Views:
        """Each inline view of a FROM clause, resolved as its own query."""
        views = Views(_outer_tables(from_clause, resolver))
        for start, end, alias in inline_views(from_clause):
            views[alias.upper()] = self._query_columns(
                from_clause[start:end],
                resolver,
                ref_id,
                tables,
                columns,
                flags,
            )
        return views

    def _view_column(
        self,
        view: View,
        name: str,
        resolver: LogResolver,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
        ref_id: str,
    ) -> list[Column]:
        """Source columns behind one column read from a view or scope.

        A named column wins. Otherwise each ``*`` source is a candidate:
        a real table may have it; a view may, unless it names its
        columns and lacks this one. Exactly one view known to have it
        wins; several candidates are ambiguous.
        """
        if name in view.columns:
            return view.columns[name]
        known = [v for v in view.views if name in v.columns]
        if len(known) == 1:
            return known[0].columns[name]
        open_views = [
            v for v in view.views if name in v.columns or v.tables or v.views
        ]
        candidates = len(view.tables) + len(open_views)
        if candidates > 1:
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=(
                        f"column {name} read through a * over "
                        f"{candidates} sources"
                    ),
                    snippet=name,
                )
            )
            return []
        if open_views:
            return self._view_column(
                open_views[0],
                name,
                resolver,
                tables,
                columns,
                flags,
                ref_id,
            )
        if not view.tables:
            return []
        real = resolver.through_relay(view.tables[0], name)
        if real is None:
            return []
        tbl = resolver.mint.table(*real)
        tables.append(tbl)
        col = new_column(tbl.id, name)
        columns.append(col)
        return [col]

    def _query_columns(
        self,
        query: str,
        resolver: LogResolver,
        ref_id: str,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
    ) -> View:
        """A query's output columns and the source columns behind each.

        Set-operation branches after the first map by position to the
        first branch's names.
        """
        out: dict[str, list[Column]] = {}
        star_tables: list[tuple[str, str]] = []
        star_views: list[View] = []
        names: list[str] = []
        for n, branch in enumerate(split_set_operations(query)):
            rest = re.sub(r"^select\s+(distinct\s+)?", "", branch, flags=re.I)
            select_list, from_clause = _split_select_from(rest)
            aliases = self._build_sources(
                select_list + from_clause, resolver, ref_id, tables, flags, {}
            )
            views = self._inline_views(
                from_clause, resolver, ref_id, tables, columns, flags
            )
            for pos, item in enumerate(_split_top_level(select_list)):
                if item == "*" or item.endswith(".*"):
                    qual = item[:-2].strip().upper()
                    if not qual:
                        star_tables.extend(views.tables)
                        star_views.extend(views.values())
                    elif qual in views:
                        star_views.append(views[qual])
                    elif qual in aliases:
                        star_tables.append(aliases[qual])
                    continue
                name, expr = _item_parts(item)
                if n:
                    if pos >= len(names):
                        break
                    name = names[pos]
                else:
                    names.append(name)
                out.setdefault(name, []).extend(
                    self._source_columns(
                        expr,
                        aliases,
                        resolver,
                        tables,
                        columns,
                        flags,
                        ref_id,
                        {},
                        views=views,
                    )
                )
        return View(out, star_tables, star_views)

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

    def _extract_later_branches(
        self,
        branches: list[str],
        out_names: list[str],
        out_table: Table,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        tables: list[Table],
        columns: list[Column],
        lineage: list[LineageChain],
        flags: list[Flag],
    ) -> None:
        """Hops for each UNION/INTERSECT/EXCEPT branch after the first.

        Columns map by position to the first branch's output names, each
        branch with its own aliases.
        """
        for branch in branches:
            rest = re.sub(r"^select\s+(distinct\s+)?", "", branch, flags=re.I)
            select_list, from_clause = _split_select_from(rest)
            aliases = self._build_sources(
                select_list + from_clause,
                resolver,
                step_ref(step),
                tables,
                flags,
                {},
            )
            views = self._inline_views(
                from_clause,
                resolver,
                step_ref(step),
                tables,
                columns,
                flags,
            )
            self._extract_select(
                _split_top_level(select_list),
                out_names,
                out_table,
                aliases,
                resolver,
                step,
                step_name,
                tables,
                columns,
                lineage,
                flags,
                views=views,
            )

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
        *,
        partial: bool = False,
        views: Views | None = None,
    ) -> None:
        """Hops for one SELECT into ``out_table``.

        ``partial``: the statement fills some of the table's columns (a
        hand-written INSERT list), so they only infer its shape.
        """
        derived: dict[str, list[Column]] = {}
        names: list[str] = []
        for pos, item in enumerate(items):
            if item == "*" or item.endswith(".*"):
                continue

            out_name, expr = _item_parts(item)
            if out_names is not None:
                if pos >= len(out_names):
                    flags.append(
                        Flag(
                            ref_id=step_ref(step),
                            reason=FlagReason.HAND_WRITTEN_CODE,
                            context=(
                                "INSERT column list is shorter than the "
                                "SELECT list; extra items not mapped"
                            ),
                            snippet=item[:200],
                        )
                    )
                    break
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
                views=views,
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
        resolver.note_columns(
            (out_table.libref, out_table.name),
            names,
            inferred=partial,
        )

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
        local: dict[str, tuple[str, str]] | None = None,
        views: Views | None = None,
    ) -> list[Column]:
        """Source columns an expression reads.

        ``local`` is the scope unqualified names resolve in; a scalar
        subquery passes its own FROM there while ``aliases`` also holds
        the outer aliases it does not rebind.
        """
        spans = subquery_spans(expr)
        if spans:
            return self._subquery_columns(
                expr,
                spans,
                aliases,
                resolver,
                tables,
                columns,
                flags,
                ref_id,
                derived,
                local,
                views,
            )
        views = views or {}
        if local is None:
            local = aliases
        found: list[Column] = []
        for name in dict.fromkeys(_CALCULATED.findall(expr)):
            found.extend(derived.get(name.upper(), []))
        qualified = list(
            dict.fromkeys(patterns.SQL_QUALIFIED_COL.findall(expr))
        )
        if qualified:
            for alias, col in qualified:
                if alias.upper() in views:
                    found.extend(
                        self._view_column(
                            views[alias.upper()],
                            col.upper(),
                            resolver,
                            tables,
                            columns,
                            flags,
                            ref_id,
                        )
                    )
                    continue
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
        elif views:
            scope = View({}, views.tables, list(views.values()))
            for ident in _bare_refs(expr):
                found.extend(
                    self._view_column(
                        scope,
                        ident,
                        resolver,
                        tables,
                        columns,
                        flags,
                        ref_id,
                    )
                )
        elif len(set(local.values())) == 1:
            ((libref, name),) = set(local.values())
            for ident in _bare_refs(expr):
                real = resolver.through_relay((libref, name), ident)
                if real is None:
                    continue
                tbl = resolver.mint.table(*real)
                tables.append(tbl)
                src_col = new_column(tbl.id, ident)
                columns.append(src_col)
                found.append(src_col)
        elif expr.isidentifier() and len(set(local.values())) > 1:
            n = len(set(local.values()))
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=f"unqualified column {expr} in {n}-table join",
                    snippet=expr,
                )
            )
        return found

    def _subquery_columns(
        self,
        expr: str,
        spans: list[tuple[int, int]],
        aliases: dict[str, tuple[str, str]],
        resolver: LogResolver,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
        ref_id: str,
        derived: dict[str, list[Column]],
        local: dict[str, tuple[str, str]] | None,
        views: Views | None,
    ) -> list[Column]:
        """Columns read by ``expr`` with its scalar subqueries scoped.

        Each subquery reads its own FROM; outer aliases stay visible
        where it does not rebind them.
        """
        found: list[Column] = []
        rest = list(expr)
        for start, end in spans:
            for branch in split_set_operations(expr[start:end]):
                inner_aliases = self._build_sources(
                    branch, resolver, ref_id, tables, flags, {}
                )
                select_list, from_clause = _split_select_from(
                    branch[len("select") :]
                )
                inner_views = self._inline_views(
                    from_clause, resolver, ref_id, tables, columns, flags
                )
                for item in _split_top_level(select_list):
                    found.extend(
                        self._source_columns(
                            _item_parts(item)[1],
                            {**(local or aliases), **inner_aliases},
                            resolver,
                            tables,
                            columns,
                            flags,
                            ref_id,
                            {},
                            inner_aliases,
                            {**(views or {}), **inner_views},
                        )
                    )
            rest[start:end] = " " * (end - start)
        found.extend(
            self._source_columns(
                "".join(rest),
                aliases,
                resolver,
                tables,
                columns,
                flags,
                ref_id,
                derived,
                local,
                views,
            )
        )
        return found


def _outer_tables(
    from_clause: str, resolver: LogResolver
) -> list[tuple[str, str]]:
    """The tables a FROM clause itself names, not those inside its views."""
    found: dict[tuple[str, str], None] = {}
    for (libref, table, _), outer in extract_scoped_tables(from_clause):
        if not outer or libref == "__UNPARSEABLE__":
            continue
        if table.startswith("&"):
            resolved, ok = resolver.resolve(table)
            if not ok:
                continue
            lib, _, name = resolved.upper().partition(".")
            if not name:
                lib, name = "WORK", lib
        else:
            lib, name = (libref or "WORK").upper(), table.upper()
        found[(lib, name)] = None
    return list(found)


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
