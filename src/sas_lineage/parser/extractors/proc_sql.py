"""PROC SQL extractor.

Handles CREATE TABLE ... AS SELECT patterns. Emits the output table, source
tables, the output columns (one per SELECT-list item), the source columns they
derive from, and a column-level lineage edge per derivation carrying the
verbatim expression as transformation_logic (passwords are blanked later).

Unresolvable items (macros in the target or an expression) are flagged, never
dropped. `SELECT *` is left to schema enrichment downstream. No columns are
invented.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    step_ref,
)
from sas_lineage.ids import column_id as make_col_id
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
    Taking,
)
from sas_lineage.parser import patterns, sql_passthrough
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    forget_columns,
    names_from_calls,
    new_column,
)
from sas_lineage.parser.extractors.sql_options import (
    NONE,
    Options,
    called,
    lift,
    read_as,
    unquoted,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    extract_scoped_tables,
    inline_views,
    scan_tokens,
    split_set_operations,
    split_top_level,
    statement_end,
    statement_spans,
    subquery_spans,
)
from sas_lineage.parser.sql_writes import (
    Write,
    parse_write,
)
from sas_lineage.secrets import cut
from sas_lineage.translator.dataset_options import DataSet
from sas_lineage.translator.refused import Refused

_INSERT_QUERY = re.compile(
    r"\binsert\s+into\s+(?:([A-Za-z]\w{0,7})\.)?(\w+)\s*"
    # data set options, which may hold one more pair of parentheses
    r"(?:\(\s*\w+\s*=(?:[^()]|\([^()]*\))*\)\s*)?"
    r"(?:\(([^)=]*)\))?\s*select\b",
    re.IGNORECASE,
)
# A database's own words, which are not columns.
_DB_WORDS = frozenset(
    "SYSDATE SYSTIMESTAMP CURRENT_DATE CURRENT_TIMESTAMP CURRENT_TIME "
    "CURRENT_USER USER ROWNUM ROWID LEVEL NULL TRUE FALSE".split()
)
_SEQUENCE = frozenset(("NEXTVAL", "CURRVAL"))

# A bare or qualified column: a value copied as it is.
_PLAIN = re.compile(r"(?:\w+\.){0,2}\w+")

_DI_MACRO = re.compile(r"&etls_\w+\.?", re.IGNORECASE)

_SET_OPERATOR = re.compile(
    r"\b(outer\s+)?(union|intersect|except)"
    r"((?:\s+(?:all|distinct|corr|corresponding))*)\s*$",
    re.IGNORECASE,
)


def _star_at(items: list[str]) -> int:
    """Find the first star item of a SELECT list.

    A `*` or `t.*` item leaves its columns unknown, so the later items are
    the ones to look at after it.

    Args:
        items: The SELECT-list items, as written.

    Returns:
        The index of the first star item; the length of items when none.
    """
    return next(
        (n for n, i in enumerate(items) if i == "*" or i.endswith(".*")),
        len(items),
    )


def _inline_view_in(from_clause: str) -> bool:
    """Tell whether the FROM clause holds an inline view.

    An inline view is a subquery in brackets before the clause's WHERE,
    GROUP BY, HAVING or ORDER BY, and its columns are not looked into.

    Args:
        from_clause: The text after FROM, up to the end of the SELECT.

    Returns:
        True when a `(` stands before those keywords at depth zero.
    """
    end = next(
        (
            t.start
            for t in scan_tokens(from_clause)
            if t.depth == 0
            and t.kind == "ident"
            and t.value in ("where", "group", "having", "order")
        ),
        len(from_clause),
    )
    return "(" in from_clause[:end]


def _first_of_each_name(items: list[str]) -> list[str]:
    """Keep the items a created table can hold, one per name.

    A table cannot have two columns of one name, so the first column of a
    name wins and later ones are dropped. Star items are always kept.

    Args:
        items: The SELECT-list items, as written.

    Returns:
        The items to keep, in their order.
    """
    named: set[str] = set()
    kept: list[str] = []
    for item in items:
        name = _item_parts(item)[0].upper()
        if name.endswith("*") or name not in named:
            named.add(name)
            kept.append(item)
    return kept


def _star_flag(step: StepRef, query: str) -> Flag:
    """Flag a step whose `*` columns are not known.

    The hops that depend on those columns cannot be traced, so the reader
    is told that rather than shown a silent gap.

    Args:
        step: The step that holds the star.
        query: The SQL text, cut to a snippet.

    Returns:
        A flag on the step.
    """
    return Flag(
        ref_id=step_ref(step),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            "`*` over columns that are not known: hops that depend on "
            "them are not traced"
        ),
        snippet=cut(query, 200),
    )


def _expanded(
    items: list[str],
    from_clause: str,
    aliases: dict[str, tuple[str, str]],
    resolver: LogResolver,
) -> list[str]:
    """Expand each `*` item into the columns it reads.

    Only a star whose tables are all certain and have a known shape is
    expanded; any other item is left as written.

    Args:
        items: The SELECT-list items, as written.
        from_clause: The text after FROM.
        aliases: Each alias mapped to its (libref, name) table.
        resolver: The log resolver that knows table shapes.

    Returns:
        The items with the expansions made.
    """
    found: list[str] = []
    refs = _outer_refs(from_clause, resolver)
    for item in items:
        item = re.sub(r"^distinct\s+(?=\S*\*)", "", item, flags=re.I)
        qualifier, star, rest = item.rpartition("*")
        if not star or rest or not (qualifier == "" or qualifier[-1] == "."):
            found.append(item)
            continue
        qualifier = qualifier.rstrip(".").strip()
        behind = _behind(qualifier.upper(), refs, aliases)
        shapes = [_shape_of(aliases[n.upper()], resolver) for n, _ in behind]
        # An inline view's columns are not looked into.
        named = shapes and all(shapes)
        # An unnamed column is recorded as its expression, which would
        # be read again as one.
        if named:
            named = all(c.isidentifier() for shape in shapes for c in shape)
        if _inline_view_in(from_clause) or not named:
            found.append(item)
            continue
        for (name, _), shape in zip(behind, shapes):
            front = "" if refs and len(refs) == 1 else f"{name}."
            found += [front + c for c in shape]
    return found


def _shape_of(
    table: tuple[str, str], resolver: LogResolver
) -> list[str] | None:
    """Give the columns of a table as a FROM reads it, where certain.

    Data set options can keep, drop or rename columns, so they are applied
    on top of the table's shape.

    Args:
        table: The (libref, name) table, possibly with options on it.
        resolver: The log resolver that knows table shapes.

    Returns:
        The columns, or None when they are not certain.
    """
    options = table.data_set if isinstance(table, _Optioned) else None
    if options and (kept := options.known_columns()) is not None:
        return [c.upper() for c in kept]
    if resolver.columns_inferred(table):
        return None
    columns = resolver.columns_of(table)
    if options is None:
        return columns
    return list(options.columns_after(tuple(columns)))


class _Optioned(tuple):
    """A table that one FROM reads with data set options on it.

    It compares as the table it is, so it keeps the (libref, name) tuple
    and carries its options beside it.
    """

    data_set: DataSet

    def __new__(cls, table: tuple[str, str], data_set: DataSet) -> _Optioned:
        """Make the tuple and attach its data set options.

        Args:
            table: The (libref, name) of the table.
            data_set: The data set options the FROM reads it with.

        Returns:
            The table with its options attached.
        """
        made = super().__new__(cls, table)
        made.data_set = data_set
        return made


def _ref(
    table: tuple[str, str], written: str, alias: str | None, options: Options
) -> tuple[str, str]:
    """Attach the data set options a FROM reads a table with, if any.

    The options are looked up by the name and alias as written, because the
    same table can be read with different options in two places.

    Args:
        table: The (libref, name) of the table.
        written: The table name as the query writes it.
        alias: The alias the FROM gives it, or None.
        options: The data set options the statement holds.

    Returns:
        The table, wrapped with its options where it has them.
    """
    data_set = options.read.get((written.lower(), (alias or "").lower()))
    return table if data_set is None else _Optioned(table, data_set)


def _read(
    table: tuple[str, str], column: str, resolver: LogResolver
) -> tuple[tuple[str, str], str] | None:
    """Find the table and column that a query's column really reads.

    A relay table passes its columns on from another table, so the column is
    followed back through it. Data set options can rename the column first.

    Args:
        table: The (libref, name) table the query reads.
        column: The column the query names in it.
        resolver: The log resolver that follows relays.

    Returns:
        The real table and column, or None when there is none.
    """
    if isinstance(table, _Optioned):
        column = read_as(table.data_set, column)
        if column is None:
            return None
    real = resolver.through_relay(table, column)
    return real and (real, column)


def _behind(
    qualifier: str,
    refs: list[tuple[str, tuple[str, str]]] | None,
    aliases: dict[str, tuple[str, str]],
) -> list[tuple[str, tuple[str, str]]]:
    """Find the tables a star item reads.

    A qualified star reads one table; a bare star reads every table in the
    FROM. When the tables cannot be told apart, nothing is returned.

    Args:
        qualifier: The upper-cased alias of a `q.*`, or empty for a bare `*`.
        refs: The FROM tables by alias, or None when they are not known.
        aliases: Each alias mapped to its (libref, name) table.

    Returns:
        A (qualifier, table) pair for each table the star reads.
    """
    if refs is None:
        return []
    if qualifier:
        named = [r for r in refs if r[0].upper() == qualifier]
        if not named and qualifier in aliases:
            named = [(qualifier, aliases[qualifier])]
    else:
        named = refs
    for name, table in named:
        shared = sum(r[0].upper() == name.upper() for r in refs) > 1
        if shared or aliases.get(name.upper()) != table:
            return []
    return named


def _outer_refs(
    from_clause: str, resolver: LogResolver
) -> list[tuple[str, tuple[str, str]]] | None:
    """List the tables the outer FROM clause reads, by alias.

    Tables inside a subquery are left out; each table is named by its alias
    where it has one, and by its own name otherwise.

    Args:
        from_clause: The text after FROM.
        resolver: The log resolver that names tables.

    Returns:
        Each (alias or name, (libref, name)) pair, or None when one of the
        tables cannot be named.
    """
    refs: list[tuple[str, tuple[str, str]]] = []
    for (libref, table, alias), outer in extract_scoped_tables(from_clause):
        if not outer:
            continue
        if libref == "__UNPARSEABLE__":
            return None
        written = f"{libref}.{table}" if libref else table
        named = _table_named(written, resolver)
        if named is None:
            return None
        lib, name = named
        refs.append((alias or name, (lib, name)))
    return refs


def _unwrap(expr: str) -> str:
    """Drop the parentheses DI wraps round a bare expression.

    Parentheses that enclose a sub-select are kept, since they are a query
    and not a wrapper.

    Args:
        expr: The expression, as written.

    Returns:
        The expression without its outer wrapping parentheses.
    """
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
    """Split a SELECT-list item into its output name and its expression.

    An item with an alias takes the alias as its name; a qualified column
    takes its bare column name; anything else is named by its own text.

    Args:
        item: The SELECT-list item, as written.

    Returns:
        The output column name and the source expression.
    """
    item = patterns.SQL_ITEM_ATTRS.sub("", item)
    if labelled := patterns.SQL_ITEM_LABEL.match(item):
        item = labelled.group(1)
    item = re.sub(r"^\s*(?:distinct|unique)\s+", "", item, flags=re.I)
    alias_match = patterns.SQL_ITEM_ALIAS.search(item)
    if alias_match:
        return (
            alias_match.group(1).upper(),
            _unwrap(item[: alias_match.start()].strip()),
        )
    qual = patterns.SQL_QUALIFIED_COL.search(item)
    return (qual.group(2) if qual else item).upper(), _unwrap(item)


def _split_select_from(rest: str) -> tuple[str, str]:
    """Split a select into its select list and its FROM clause.

    The split is at the FROM that sits at depth zero, so a subquery's FROM
    is not taken. The text stops at the statement's end.

    Args:
        rest: The text just after ``... as select``.

    Returns:
        The select list, and the FROM clause from its FROM on; the clause is
        empty when there is no FROM.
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
    """Tell whether a view's FROM reads the loader's map of the last table.

    A view that reads ``&etls_lastTable``, or that reads nothing while the
    loader's map is known, is the map itself.

    Args:
        from_clause: The text after FROM, or empty.
        resolver: The log resolver that knows the loader's map.

    Returns:
        True when the view is the loader's map.
    """
    clause = from_clause.strip()
    if not clause:
        return resolver.get("etls_lastTable") is not None
    return bool(re.fullmatch(r"from\s+&etls_lastTable\.?", clause, re.I))


def _fills_a_loader_map(
    names: list[str],
    sources: Iterable[tuple[str, str]],
    resolver: LogResolver,
) -> bool:
    """Tell whether an INSERT lists every column of a loader map it reads.

    DI's Table Loader writes the table's whole shape that way; a
    hand-written INSERT list may name only some of its columns.

    Args:
        names: The columns the INSERT lists.
        sources: The (libref, name) tables the INSERT reads.
        resolver: The log resolver that knows the loader's maps.

    Returns:
        True when one source is a loader map whose columns are all listed.
    """
    for source in sources:
        relay = resolver.relay_map(source)
        if relay and set(relay[1]) <= set(names):
            return True
    return False


_AS_SELECT = re.compile(r"\bas\s+select\b", re.IGNORECASE)
_SELECT = re.compile(r"\bselect\b", re.IGNORECASE)
_CALCULATED = re.compile(r"\bcalculated\s+(\w+)", re.IGNORECASE)


class _Read(list):
    """The source columns a query reads, and the names it cannot place.

    Each unplaced name maps to the tables it may be a column of.
    """

    def __init__(self) -> None:
        """Start with no columns and no unplaced names.

        The unplaced names are filled in as the columns are read.
        """
        super().__init__()
        self.unplaced: dict[str, list[tuple[str, str]]] = {}

    def extend(self, more: Iterable[object]) -> None:
        """Add more columns, and take over their unplaced names.

        Args:
            more: The columns to add; a _Read also brings its unplaced names.
        """
        super().extend(more)
        self.unplaced.update(getattr(more, "unplaced", {}))


class View(NamedTuple):
    """A query's output and the candidate sources its star items expand to.

    The sources are tables and views; their columns are not named here.
    """

    columns: dict[str, list[Column]]
    tables: list[tuple[str, str]]
    views: list[View]


class Views(dict[str, View]):
    """The inline views of one FROM clause, by alias.

    The real tables that the clause names beside them are kept too.
    """

    tables: list[tuple[str, str]]

    def __init__(self, tables: list[tuple[str, str]]) -> None:
        """Start with no views and the FROM clause's real tables.

        Args:
            tables: The real tables the FROM clause names.
        """
        super().__init__()
        self.tables = tables


class ProcSqlExtractor:
    """Extract column-level lineage from PROC SQL statements.

    Reads CREATE TABLE ... AS SELECT and the pass-through SQL that goes to a
    database, one step at a time.
    """

    # the data set options of the statement being read
    _options: Options = NONE

    def can_extract(self, code_block: str) -> bool:
        """Tell whether a code block holds a PROC SQL step.

        Args:
            code_block: The code to look at.

        Returns:
            True when the block has a PROC SQL step.
        """
        return bool(patterns.PROC_SQL.search(code_block))

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Extract the lineage of one PROC SQL step.

        Pass-through statements are read on their own, and any logic that
        cannot be traced is flagged rather than dropped.

        Args:
            code_block: The step's code.
            resolver: The log resolver for names and table shapes.
            step: The step the code belongs to.
            step_name: The step's name, as the log gives it.

        Returns:
            The tables, columns, lineage, flags and statements found.
        """
        mint = resolver.mint
        native, passed = sql_passthrough.split(
            code_block,
            mint.database_librefs,
            mint.database_of,
            lambda text: resolver.resolve(text)[0],
        )
        found = self._extract_sql(native, resolver, step, step_name)
        for statement in passed:
            self._extract_passed(
                statement,
                resolver,
                step,
                step_name,
                found,
                _line(code_block, statement.span[0]),
            )
        _flag_unkept_logic(code_block, found)
        return found

    def _extract_passed(
        self,
        passed: sql_passthrough.Passed,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        found: ExtractResult,
        line: int,
    ) -> None:
        """Read one pass-through statement as PROC SQL into the findings.

        The statement is recorded as a Statement of its whole text as written,
        so the lineage of a database write can be shown beside its SQL.

        Args:
            passed: The pass-through statement and its span.
            resolver: The log resolver for names and table shapes.
            step: The step the statement belongs to.
            step_name: The step's name, as the log gives it.
            found: The findings to add to.
            line: The line where the statement starts in the code.
        """
        tables, columns, lineage, flags = found
        if passed.sql is None:
            self._flag_unread(passed, resolver, step, found)
            return
        sql = self._extract_sql(
            passed.sql + ";", resolver, step, step_name, line
        )
        by_id = {c.id: c.name for c in sql.columns}
        pseudo = {
            h.source_column_id
            for h in sql.lineage
            if by_id[h.source_column_id] in _SEQUENCE
            or (
                by_id[h.source_column_id] in _DB_WORDS
                and not re.search(
                    rf"\.{by_id[h.source_column_id]}\b",
                    h.transformation_logic,
                    re.IGNORECASE,
                )
            )
        }
        hops = [h for h in sql.lineage if h.source_column_id not in pseudo]
        tables.extend(sql.tables)
        columns.extend(c for c in sql.columns if c.id not in pseudo)
        lineage.extend(hops)
        flags.extend(sql.flags)
        found.outputs.extend(sql.outputs)
        for draft in sql.statements:
            edges = [e for e in draft.edges if e in hops]
            if edges:
                found.statements.append(
                    StatementDraft(
                        Span(*passed.span),
                        edges,
                        draft.query_aliases,
                        reads=draft.reads,
                    )
                )

    def _flag_unread(
        self,
        passed: sql_passthrough.Passed,
        resolver: LogResolver,
        step: StepRef,
        found: ExtractResult,
    ) -> None:
        """Flag a pass-through statement that cannot be read.

        The flag names the table and columns the statement writes, so the
        reader knows what is not traced.

        Args:
            passed: The pass-through statement that could not be read.
            resolver: The log resolver for the table names.
            step: The step the statement belongs to.
            found: The findings to add the flag and any table to.
        """
        written = parse_write(passed.inner)
        named = written.target if written else "its target"
        columns = [a.column for a in written.assignments] if written else []
        columns = list(dict.fromkeys(c for c in columns if c))
        if columns:
            named += f" ({', '.join(columns)})"
        # A SAS table made from the database is still known by name.
        made = patterns.SQL_CREATE_TABLE.match(passed.text)
        if made:
            table = resolver.mint.table(
                (made[1] or "WORK").upper(), made[2].upper()
            )
            found.tables.append(table)
            found.outputs.append(table)
            named = f"{table.libref}.{table.name}"
        found.flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    f"pass-through SQL for {named} is not traced: {passed.why}"
                ),
                snippet=cut(passed.text, 200),
            )
        )

    def _extract_sql(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        line: int | None = None,
    ) -> ExtractResult:
        """Extract the lineage of one block of SQL.

        Args:
            code_block: The SQL to read.
            resolver: The log resolver for names and table shapes.
            step: The step the SQL belongs to.
            step_name: The step's name, as the log gives it.
            line: Where the block starts in the code, when it is a fragment;
                None when it is the whole step.

        Returns:
            The tables, columns, lineage, flags and statements found.
        """
        tables: list[Table] = []
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        flags: list[Flag] = []
        drafts: list[StatementDraft] = []
        outputs: list[Table] = []
        code_block, as_written = _targets_filled(code_block, resolver)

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
            resolver.place(code_block[: stmt.start()])
            first_read = len(tables)
            out_libref = (stmt.group(1) or "WORK").upper()
            out_dsn = stmt.group(2).upper()
            out_table = resolver.mint.table(out_libref, out_dsn)
            tables.append(out_table)
            outputs.append(out_table)
            body = code_block[stmt.end() :]
            statement = stmt.group() + body[: statement_end(body)]
            text, readable = self._lifted(resolver, statement)
            query = text[_AS_SELECT.search(unquoted(text)).end() :]
            first = split_set_operations(query)[0]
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
            if not readable:  # `step_writes` says why, as the Gap
                forget_columns(resolver, (out_libref, out_dsn))
                continue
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
                    split_top_level(select_list),
                    aliases,
                    resolver,
                )
                continue
            if (
                _is_loader_map(from_clause, resolver)
                and not self._options.made
            ):
                # The Table Loader's own column map: DI draws one hop
                # from the loader's input to the target, not two.
                source = self._loader_input(from_clause, aliases, resolver)
                if source:
                    computed = {
                        name
                        for name, expr in map(
                            _item_parts, split_top_level(select_list)
                        )
                        if not expr.isidentifier()
                    }
                    mapping = {}
                    for item in split_top_level(select_list):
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
            written = split_top_level(select_list)
            items = _expanded(written, from_clause, aliases, resolver)
            hidden = _star_at(items) < len(items)
            if hidden and len(split_set_operations(query)) == 1:
                flags.append(_star_flag(step, query))
            self._extract_select(
                _first_of_each_name(items)
                if _star_at(written) < len(written)
                else items,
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
                # Behind a `*` left as written the shape is not known.
                partial=hidden,
                views=views,
            )
            self._extract_later_branches(
                query,
                items,
                None,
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
                tables[first_read:],
            )

        for stmt in _INSERT_QUERY.finditer(code_block):
            resolver.place(code_block[: stmt.start()])
            first_read = len(tables)
            target = resolver.mint.table(
                (stmt.group(1) or "WORK").upper(), stmt.group(2).upper()
            )
            tables.append(target)
            outputs.append(target)
            body = code_block[stmt.end() :]
            statement = stmt.group() + body[: statement_end(body)]
            text, readable = self._lifted(resolver, statement)
            query = text[_SELECT.search(unquoted(text)).end() :]
            first = split_set_operations(query)[0]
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
            if not readable:
                continue
            first_edge = len(lineage)
            if stmt.group(3) is None:
                held = self._shape((target.libref, target.name), resolver)
                out_names = [
                    n for n in held or () if called(self._options.made, n)
                ]
                if not out_names:
                    flags.append(_unlisted_flag(step, target, query))
                    continue
            else:
                out_names = [
                    c.strip().upper() for c in stmt.group(3).split(",")
                ]
            views = self._inline_views(
                from_clause,
                resolver,
                step_ref(step),
                tables,
                columns,
                flags,
            )
            items = _expanded(
                split_top_level(select_list), from_clause, aliases, resolver
            )
            star = _star_at(items)
            if star < len(items) and len(split_set_operations(query)) == 1:
                flags.append(_star_flag(step, query))
            self._extract_select(
                # Past a `*` not expanded, an INSERT's positions are lost.
                items[:star],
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
                carries=False,
            )
            self._extract_later_branches(
                query,
                items,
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
                tables[first_read:],
            )

        found = ExtractResult(tables, columns, lineage, flags, drafts, outputs)
        for start, end in statement_spans(code_block):
            text = blank_comments(code_block[start:end], statement_start=True)
            text = text.rstrip().removesuffix(";").rstrip()
            write = parse_write(text)
            if write:
                resolver.place(code_block[:start])
                text, readable = self._lifted(resolver, text)
                write = parse_write(text) if readable else None
            if write:
                self._extract_write(
                    write,
                    text,
                    Span(start, end),
                    resolver,
                    step,
                    step_name,
                    found,
                    line or _line(code_block, start),
                )
        self._options = NONE
        for draft in drafts:
            draft.span = Span(
                as_written(draft.span.start), as_written(draft.span.end)
            )
        return found

    def _lifted(
        self, resolver: LogResolver, statement: str
    ) -> tuple[str, bool]:
        """Lift the data set options out of a statement.

        The options are read from the log, so the statement can be parsed
        without them. A statement whose options cannot be known is kept as it
        is and reported as unreadable.

        Args:
            resolver: The log resolver that knows the options' values.
            statement: The statement, as written.

        Returns:
            The statement without its options, and whether all its options
            are known.
        """
        statement = resolver.two_part(statement)

        def held(options: str) -> tuple[str, bool]:
            """Resolve one set of data set options from the log.

            Args:
                options: The options text, as written.

            Returns:
                The options as resolved, and whether they are known.

            Raises:
                Refused: The statement is inside a macro whose call changes
                    the options.
            """
            if resolver.in_macro():
                raise Refused("the options depend on the call of the macro")
            return resolver.resolve(options)

        try:
            text, self._options = lift(statement, held)
        except Refused:
            self._options = NONE
            return statement, False
        return text, True

    @staticmethod
    def _draft(
        drafts: list[StatementDraft],
        code_block: str,
        head: re.Match,
        edges: list[LineageChain],
        query_aliases: dict[str, str],
        read: list[Table],
    ) -> None:
        """Record one Statement from its head to its `;`, if it has hops.

        A statement that produced no hops is not recorded.

        Args:
            drafts: The statements found so far, to add to.
            code_block: The code the statement is in.
            head: The match where the statement's head starts.
            edges: The hops the statement produced.
            query_aliases: The aliases the statement gives its tables.
            read: The tables the statement reads.
        """
        if not edges:
            return
        end = head.end() + statement_end(code_block[head.end() :])
        end = min(end + 1, len(code_block))
        drafts.append(
            StatementDraft(
                Span(head.start(), end),
                edges,
                query_aliases,
                reads=[t.id for t in read],
            )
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
        """Emit the source tables, and map each name and alias to a table.

        ``query_aliases`` gains each alias the statement gives a table,
        as alias -> table id, in the case written. An alias bound to two
        tables keeps its first (outermost) table and is flagged.

        A macro-named source resolves via the log; unresolved ones are
        flagged and contribute no table (F6, flag-never-drop).

        Args:
            buffer: The select list and FROM clause, where sources are named.
            resolver: The log resolver for names.
            ref_id: The step's reference, for flags.
            tables: The tables found so far, to add the sources to.
            flags: The flags found so far, to add to.
            query_aliases: The aliases the statement gives, to add to.

        Returns:
            Each table name and alias mapped to its (libref, name).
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
            written = f"{libref}.{table}" if libref else table
            named = _table_named(written, resolver)
            if named is None:
                flag_macro(table, resolver, ref_id, flags)
                had_unresolved = True
                continue
            lib, name = named
            table_id = resolver.mint.table(lib, name).id
            tables.append(resolver.mint.table(lib, name))
            ref = _ref(
                (lib, name),
                f"{libref}.{table}" if libref else table,
                alias,
                self._options,
            )
            aliases[name] = ref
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
                            snippet=cut(buffer, 200),
                        )
                    )
                if outer or key not in outer_keys:
                    aliases[key] = ref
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
                    snippet=cut(buffer, 200),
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
        """Resolve each inline view of a FROM clause as its own query.

        Args:
            from_clause: The text after FROM.
            resolver: The log resolver for names and table shapes.
            ref_id: The step's reference, for flags.
            tables: The tables found so far, to add the views' sources to.
            columns: The columns found so far, to add to.
            flags: The flags found so far, to add to.

        Returns:
            The views by alias, with the real tables the FROM names.
        """
        views = Views(_outer_tables(from_clause, resolver, self._options))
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
        """Find the source columns behind one column read from a view.

        A named column wins. Otherwise each ``*`` source is a candidate:
        a real table may have it; a view may, unless it names its
        columns and lacks this one. Exactly one view known to have it
        wins; several candidates are ambiguous.

        Args:
            view: The view or scope the column is read from.
            name: The column's name.
            resolver: The log resolver for names and table shapes.
            tables: The tables found so far, to add to.
            columns: The columns found so far, to add to.
            flags: The flags found so far, to add to.
            ref_id: The step's reference, for flags.

        Returns:
            The source columns the name reads.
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
        read = _read(view.tables[0], name, resolver)
        if read is None:
            return []
        real, name = read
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
        """Find a query's output columns and the source columns behind each.

        Set-operation branches after the first map by position to the
        first branch's names.

        Args:
            query: The query, which may hold set operations.
            resolver: The log resolver for names and table shapes.
            ref_id: The step's reference, for flags.
            tables: The tables found so far, to add to.
            columns: The columns found so far, to add to.
            flags: The flags found so far, to add to.

        Returns:
            The view of the query: its named columns and its star sources.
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
            for pos, item in enumerate(split_top_level(select_list)):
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
                out.setdefault(name, _Read()).extend(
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
        """Record the Surrogate Key Generator's key join with the resolver.

        No edges here: the generator's DATA step turns this work table into
        the step's output (see ``skg``), as DI's own map does.

        Args:
            table: The (libref, name) of the work table the join fills.
            items: The SELECT-list items, as written.
            aliases: Each table name and alias mapped to its (libref, name).
            resolver: The log resolver that keeps the join.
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
        """Find the one table a Table Loader map reads.

        Args:
            from_clause: The text after FROM, or empty.
            aliases: Each table name and alias mapped to its (libref, name).
            resolver: The log resolver that knows the last table loaded.

        Returns:
            The (libref, name) of the input, or None when it cannot be named.
        """
        if from_clause.strip():
            sources = set(aliases.values())
        else:
            last, ok = resolver.resolve("&etls_lastTable")
            lib, _, name = last.upper().partition(".")
            sources = {(lib, name)} if ok and name else set()
        return sources.pop() if len(sources) == 1 else None

    def _extract_later_branches(
        self,
        query: str,
        first_items: list[str],
        out_names: list[str] | None,
        out_table: Table,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        tables: list[Table],
        columns: list[Column],
        lineage: list[LineageChain],
        flags: list[Flag],
    ) -> None:
        """Add the hops for each set-operation branch after the first.

        Each branch has its own aliases. Columns match by position, or by name
        with CORR; OUTER UNION adds the columns only the later branch has.
        CORR without OUTER keeps only the common ones. EXCEPT only removes
        rows, so its branch gives no hops. A `*` left unexpanded hides names
        and positions: only what is certain without them is traced, and the
        statement is flagged.

        Args:
            query: The query, which holds the set operations.
            first_items: The SELECT-list items of the first branch.
            out_names: The column list of an INSERT, or None.
            out_table: The table the statement writes.
            resolver: The log resolver for names and table shapes.
            step: The step the statement belongs to.
            step_name: The step's name, as the log gives it.
            tables: The tables found so far, to add to.
            columns: The columns found so far, to add to.
            lineage: The hops found so far, to add to.
            flags: The flags found so far, to add to.
        """
        first, *later = split_set_operations(query)
        if not later:
            return
        selected = [_item_parts(i)[0].upper() for i in first_items]
        first_star = _star_at(first_items)
        hidden = first_star < len(first_items)
        unexpanded = hidden
        # Each result column in order: its name in the queries, and in
        # the table. Names can repeat, so positions are what count.
        if out_names is None:
            names = [n for n in selected if not n.endswith("*")]
            # A table keeps the first column of a name; the others hold
            # their position and feed nothing.
            result = [
                (n, None if n in names[:i] else n) for i, n in enumerate(names)
            ]
        else:
            result = list(zip(selected[:first_star], out_names, strict=False))
        dropped: set[str] = set()
        at = len(first)
        for branch in later:
            start = query.index(branch, at)
            found = _SET_OPERATOR.search(query[at:start])
            outer, op, modifiers = found.groups()
            at = start + len(branch)
            modifiers = modifiers.lower().split()
            corr = "corr" in modifiers or "corresponding" in modifiers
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
            items = _expanded(
                split_top_level(select_list), from_clause, aliases, resolver
            )
            names = [_item_parts(i)[0].upper() for i in items]
            star = _star_at(items)
            unexpanded |= star < len(items)
            if corr and not outer and not hidden and star == len(items):
                dropped |= {t for n, t in result if n not in names}
                result = [(n, t) for n, t in result if n in names]
            if op.lower() == "except":
                continue
            by_name = dict(reversed(result))
            if outer:
                new = {
                    n: n
                    for n in names
                    if n not in by_name and not n.endswith("*")
                }
                # Without CORR nothing overlays, and a table holds one
                # column of a name: only the new names get values, and
                # behind a `*` no name is known to be new.
                if not corr and hidden:
                    new = {}
                by_name = (by_name if corr else {}) | new
                targets = [by_name.get(n) for n in names]
                result += list(new.items())
            elif corr:
                targets = [by_name.get(n) for n in names]
            else:
                targets = [t for _, t in result]
                if hidden or star < len(items):
                    sure = min(star, first_star, len(targets))
                    items, targets = items[:sure], targets[:sure]
            if outer or corr or out_names is None:
                kept = [(i, t) for i, t in zip(items, targets) if t]
                items = [i for i, _ in kept]
                targets = [t for _, t in kept]
            views = self._inline_views(
                from_clause,
                resolver,
                step_ref(step),
                tables,
                columns,
                flags,
            )
            self._extract_select(
                items,
                targets,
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
                carries=False,
            )
        if unexpanded:
            flags.append(_star_flag(step, query))
        gone_ids = {make_col_id(out_table.id, n) for n in dropped if n}
        lineage[:] = [h for h in lineage if h.mart_column_id not in gone_ids]
        columns[:] = [c for c in columns if c.id not in gone_ids]
        if out_names is None:
            if unexpanded:
                forget_columns(resolver, (out_table.libref, out_table.name))
            resolver.note_columns(
                (out_table.libref, out_table.name),
                [t for _, t in result if t],
                inferred=unexpanded,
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
        carries: bool = True,
    ) -> None:
        """Add the hops for one SELECT into the output table.

        Star items are skipped here; they were expanded or flagged already.

        Args:
            items: The SELECT-list items, as written.
            out_names: The column list of an INSERT, or None.
            out_table: The table the SELECT writes.
            aliases: Each table name and alias mapped to its (libref, name).
            resolver: The log resolver for names and table shapes.
            step: The step the SELECT belongs to.
            step_name: The step's name, as the log gives it.
            tables: The tables found so far, to add to.
            columns: The columns found so far, to add to.
            lineage: The hops found so far, to add to.
            flags: The flags found so far, to add to.
            partial: True when the statement fills some of the table's
                columns (a hand-written INSERT list), so they only infer its
                shape.
            views: The inline views of the FROM clause, if any.
            carries: True when the columns take what their sources have, as
                those of the first query that makes a table do.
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
                            snippet=cut(item, 200),
                        )
                    )
                    break
                out_name = out_names[pos]

            kept = called(self._options.made, out_name)
            if kept is None:  # a later item may still say `calculated`
                derived[out_name.upper()] = self._source_columns(
                    expr,
                    aliases,
                    resolver,
                    tables,
                    columns,
                    flags,
                    step_ref(step),
                    derived,
                    views=views,
                )
                continue
            out_col = new_column(out_table.id, kept)
            names.append(kept.upper())
            columns.append(out_col)

            if "&" in expr or "%" in expr:
                flag_macro(
                    expr,
                    resolver,
                    column_ref(out_col.id),
                    flags,
                    resolver.read_text(expr)[1],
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
            if getattr(sources, "unplaced", None):
                resolver.unplaced[(step.job_id, out_col.id)] = (
                    ", ".join(sorted(sources.unplaced)),
                    sorted({t for v in sources.unplaced.values() for t in v}),
                )
            # Behind an inline view a bare name can stand for a computed
            # value.
            plain = carries and not views and _PLAIN.fullmatch(expr)
            named = expr.rsplit(".", 1)[-1].upper()
            lineage.extend(
                _hop(
                    step,
                    step_name,
                    out_col,
                    src_col,
                    expr,
                    Taking.COPY
                    if plain and named == src_col.name.upper()
                    else None,
                )
                for src_col in sources
            )
        if partial:
            forget_columns(resolver, (out_table.libref, out_table.name))
        resolver.note_columns(
            (out_table.libref, out_table.name),
            names,
            inferred=partial,
        )

    @staticmethod
    def _shape(table: tuple[str, str], resolver: LogResolver) -> list[str]:
        """Give the table's columns in order, where they are certain.

        Args:
            table: The (libref, name) of the table.
            resolver: The log resolver that knows the table's shape.

        Returns:
            The column names in upper case; empty when they are inferred.
        """
        names = resolver.columns_of(table)
        if resolver.columns_inferred(table):
            return []
        return [n.upper() for n in names]

    def _extract_write(
        self,
        write: Write,
        text: str,
        span: Span,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        found: ExtractResult,
        line: int,
    ) -> None:
        """Trace an INSERT of values, an UPDATE, a MERGE or a CREATE TABLE.

        These writes take their values from expressions rather than a
        query, so each assigned column is traced on its own. A column
        whose value no longer comes from its old value is flagged.

        Args:
            write: The parsed write statement.
            text: The SAS text of the statement.
            span: Where the statement sits in the program.
            resolver: The log resolver for tables and columns.
            step: The step the statement belongs to.
            step_name: The step's name, used on each hop.
            found: The results collected so far, updated in place.
            line: The line number of the statement, for flags.
        """
        tables, columns, lineage, flags = found
        first_read = len(tables)
        target = _table_named(write.target, resolver)
        if target is None:
            flag_macro(write.target, resolver, step_ref(step), flags)
            return
        table = resolver.mint.table(*target)
        tables.append(table)
        found.outputs.append(table)
        if write.kind in ("define", "like"):
            names = list(write.columns)
            if write.like:
                like = _table_named(write.like, resolver)
                names = self._shape(like, resolver) if like else []
            names = [n for c in names if (n := called(self._options.made, c))]
            if names:
                resolver.note_columns(target, names)
            else:
                forget_columns(resolver, target)
            return

        query_aliases: dict[str, str] = {}
        # For the Statement's aliases and the tables read; each
        # expression is resolved in its own scope below.
        self._build_sources(
            text, resolver, step_ref(step), tables, flags, query_aliases
        )
        aliases = {target[1]: target}
        if write.alias:
            aliases[write.alias.upper()] = target
            query_aliases[write.alias] = table.id
        views = Views([])
        source = None
        using = write.using
        if using and using.query is not None:
            views = self._inline_views(
                f"from ({using.query}) {using.alias}",
                resolver,
                step_ref(step),
                tables,
                columns,
                flags,
            )
            source = views.get(using.alias.upper())
        elif using:
            source = _table_named(using.table, resolver)
            if source:
                read = resolver.mint.table(*source)
                tables.append(read)
                aliases[using.alias.upper()] = source
                if using.alias.upper() != source[1]:
                    query_aliases[using.alias] = read.id

        drawn = {
            (h.mart_column_id, h.source_column_id): h.transformation_logic
            for h in lineage
        }
        first_edge = len(lineage)
        names = []
        for item in write.assignments:
            name = item.column
            if name is None:
                shape = self._shape(target, resolver)
                if item.position >= len(shape):
                    flags.append(_unlisted_flag(step, table, text))
                    break
                name = shape[item.position]
            out_col = new_column(table.id, name)
            columns.append(out_col)
            names.append(name)
            expr = _unwrap(item.expr)
            # DI's own run variables (`&etls_*`) name no column.
            if "&" in (own := _DI_MACRO.sub("", expr)) or "%" in own:
                flag_macro(
                    expr,
                    resolver,
                    column_ref(out_col.id),
                    flags,
                    resolver.read_text(own)[1],
                )
            # A name with no qualifier: the row being updated, or for a
            # new row of a MERGE the source; in a MERGE's update it
            # could be either.
            if write.kind == "update":
                bare = target
            elif write.kind == "merge" and item.inserted:
                bare = source
            else:
                bare = None
            sources = self._value_sources(
                resolver.read_text(expr)[0],
                aliases,
                views,
                bare,
                resolver,
                tables,
                columns,
                flags,
                column_ref(out_col.id),
            )
            # A column that keeps its own value draws no hop, and there
            # is one hop for each pair of columns. A value that changes
            # it and so draws nothing is flagged.
            lost = not sources
            added = False
            for src_col in sources:
                pair = (out_col.id, src_col.id)
                if src_col.id == out_col.id:
                    lost = True
                elif pair not in drawn:
                    drawn[pair] = expr
                    added = True
                    lineage.append(
                        _hop(step, step_name, out_col, src_col, expr)
                    )
                elif not _same(expr, drawn[pair]):
                    lost = True
            if write.kind == "update" and not sources:
                found.if_loaded.append(
                    (
                        out_col.id,
                        _unkept_flag(
                            out_col.id,
                            f"{table.libref}.{table.name}.{out_col.name}",
                            write.kind,
                            line,
                            expr,
                        ),
                    )
                )
            elif sources and lost and not added and not _is_copy(expr):
                flags.append(
                    _unkept_flag(
                        out_col.id,
                        f"{table.libref}.{table.name}.{out_col.name}",
                        write.kind,
                        line,
                        expr,
                    )
                )
        for part in write.unread:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=(
                        f"part of a {write.kind} of {table.libref}."
                        f"{table.name} is not read; its columns are not "
                        "traced"
                    ),
                    snippet=cut(part, 200),
                )
            )
        # An UPDATE or MERGE adds no column to its table.
        if write.kind == "insert":
            resolver.note_columns(target, names, inferred=True)
        if len(lineage) > first_edge:
            found.statements.append(
                StatementDraft(
                    span,
                    lineage[first_edge:],
                    query_aliases,
                    reads=[t.id for t in tables[first_read:]],
                )
            )

    def _value_sources(
        self,
        expr: str,
        aliases: dict[str, tuple[str, str]],
        views: Views,
        bare: tuple[str, str] | View | None,
        resolver: LogResolver,
        tables: list[Table],
        columns: list[Column],
        flags: list[Flag],
        ref_id: str,
    ) -> list[Column]:
        """Find the source columns of a value written by a DML statement.

        Subqueries are traced on their own. Qualified names resolve through
        their alias, and names with no qualifier resolve in ``bare``, the
        row being updated or the MERGE source. A name that cannot be
        placed is flagged rather than guessed.

        Args:
            expr: The SQL expression that gives the value.
            aliases: The alias names in scope mapped to their tables.
            views: The inline views in scope.
            bare: Where an unqualified name is read, or None when there
                is no such place.
            resolver: The log resolver for tables and columns.
            tables: The tables read so far, extended in place.
            columns: The columns seen so far, extended in place.
            flags: The flags raised so far, extended in place.
            ref_id: The reference of the statement, for flags.

        Returns:
            The distinct source columns the value reads.
        """
        found: list[Column] = []
        rest = list(expr)
        for start, end in subquery_spans(expr):
            found += self._source_columns(
                f"({expr[start:end]})",
                aliases,
                resolver,
                tables,
                columns,
                flags,
                ref_id,
                {},
                aliases,
                views,
            )
            rest[start:end] = " " * (end - start)
        _flag_name_literals("".join(rest), ref_id, flags)
        outer = _LITERAL.sub(" ", "".join(rest))

        def read(table: tuple[str, str], name: str) -> None:
            """Add the column a table name reaches through any relay.

            Args:
                table: The (libref, name) the column is read from.
                name: The column name in upper case.
            """
            real = resolver.through_relay(table, name)
            if real:
                tbl = resolver.mint.table(*real)
                tables.append(tbl)
                col = new_column(tbl.id, name)
                columns.append(col)
                found.append(col)

        def of_view(view: View, name: str) -> None:
            """Add the columns an inline view gives for a name.

            Args:
                view: The inline view the name is read from.
                name: The column name in upper case.
            """
            got = self._view_column(
                view, name, resolver, tables, columns, flags, ref_id
            )
            if not got and name not in view.columns:
                unknown(name)
            found.extend(got)

        def unknown(name: str) -> None:
            """Flag a name whose source table cannot be known.

            Args:
                name: The column name, as written, that is not placed.
            """
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=(
                        f"the table column {name} comes from is not known"
                    ),
                    snippet=cut(expr, 200),
                )
            )

        for alias, name in patterns.SQL_QUALIFIED_COL.findall(outer):
            if alias.upper() in views:
                of_view(views[alias.upper()], name.upper())
            elif alias.upper() in aliases:
                read(aliases[alias.upper()], name.upper())
            elif name.upper() not in _SEQUENCE:  # `seq.nextval`
                unknown(f"{alias}.{name}".upper())
        for name in _bare_refs(patterns.SQL_QUALIFIED_COL.sub(" ", outer)):
            if isinstance(bare, View):
                of_view(bare, name)
            elif bare:
                read(bare, name)
            else:
                unknown(name)
        return list({c.id: c for c in found}.values())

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
        """Find the source columns an expression reads.

        A scalar subquery resolves its unqualified names in its own FROM,
        while the outer aliases stay visible to it, so both scopes are
        passed in.

        Args:
            expr: The SQL expression to read.
            aliases: The alias names in scope mapped to their tables.
            resolver: The log resolver for tables and columns.
            tables: The tables read so far, extended in place.
            columns: The columns seen so far, extended in place.
            flags: The flags raised so far, extended in place.
            ref_id: The reference of the statement, for flags.
            derived: Columns of derived tables, keyed by alias.
            local: The scope unqualified names resolve in, or None to
                resolve them in the outer scope.
            views: The inline views in scope, or None when there are none.

        Returns:
            The source columns the expression reads.
        """
        if "&" in expr or "%" in expr:
            expr = resolver.read_text(expr)[0].strip()
        spans = subquery_spans(expr)
        if not spans:
            _flag_name_literals(expr, ref_id, flags)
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
        if local is None:
            # A table only a subquery of the WHERE names gives no bare name.
            outer = views.tables if views is not None else []
            local = {".".join(t): t for t in outer} or aliases
        views = views or {}
        found = _Read()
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
                read = _read(
                    aliases.get(alias.upper(), ("WORK", alias.upper())),
                    col,
                    resolver,
                )
                if read is None:
                    continue
                real, col = read
                tbl = resolver.mint.table(*real)
                tables.append(tbl)
                src_col = new_column(tbl.id, col.upper())
                columns.append(src_col)
                found.append(src_col)
            # A bare name beside them is of the only input, if there is one.
            bare = [] if views else _bare_beside(expr, derived)
            inputs = sorted(set(local.values()))
            if len(inputs) == 1:
                for ident in bare:
                    read = _read(inputs[0], ident, resolver)
                    if read is None:
                        continue
                    real, ident = read
                    tbl = resolver.mint.table(*real)
                    tables.append(tbl)
                    src_col = new_column(tbl.id, ident)
                    columns.append(src_col)
                    found.append(src_col)
            elif inputs:
                found.unplaced.update({ident: inputs for ident in bare})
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
            (table,) = set(local.values())
            for ident in _bare_refs(expr):
                read = _read(table, ident, resolver)
                if read is None:
                    continue
                real, ident = read
                tbl = resolver.mint.table(*real)
                tables.append(tbl)
                src_col = new_column(tbl.id, ident)
                columns.append(src_col)
                found.append(src_col)
        elif len(set(local.values())) > 1 and not expr.isidentifier():
            inputs = sorted(set(local.values()))
            bare = _bare_beside(expr, derived)
            found.unplaced.update({ident: inputs for ident in bare})
        elif len(set(local.values())) > 1:
            found.unplaced[expr.upper()] = sorted(set(local.values()))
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
        """Find the columns an expression reads, with its subqueries scoped.

        Each subquery reads its own FROM; outer aliases stay visible
        where it does not rebind them.

        Args:
            expr: The SQL expression that holds the subqueries.
            spans: The (start, end) position of each subquery in ``expr``.
            aliases: The alias names in scope mapped to their tables.
            resolver: The log resolver for tables and columns.
            tables: The tables read so far, extended in place.
            columns: The columns seen so far, extended in place.
            flags: The flags raised so far, extended in place.
            ref_id: The reference of the statement, for flags.
            derived: Columns of derived tables, keyed by alias.
            local: The scope unqualified names resolve in, or None.
            views: The inline views in scope, or None when there are none.

        Returns:
            The source columns the expression reads.
        """
        found = _Read()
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
                for item in split_top_level(select_list):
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


def _is_copy(expr: str) -> bool:
    """Tell whether an expression is a plain copy of one column.

    A bare or qualified column counts, and so does a subquery that
    selects just one, as DI's Update lookup does.

    Args:
        expr: The SQL expression to test.

    Returns:
        True when the expression only copies one column.
    """
    spans = subquery_spans(expr)
    inner = expr[1:-1]
    if spans == [(1, len(expr) - 1)] and len(split_set_operations(inner)) == 1:
        query = inner.strip()[len("select") :]
        expr = _item_parts(_split_select_from(query)[0].strip())[1]
    return bool(_PLAIN.fullmatch(expr))


def _line(code_block: str, start: int) -> int:
    """Find the line on which the code at a position begins.

    Blank lines and spaces before the code are skipped, so the line
    reported is the one a reader sees the statement on.

    Args:
        code_block: The whole SAS text.
        start: The position to look from.

    Returns:
        The 1-based line number of the first code at or after ``start``.
    """
    code = code_block[start:].lstrip()
    return code_block.count("\n", 0, len(code_block) - len(code)) + 1


def _same(one: str, other: str) -> bool:
    """Tell whether two SQL texts match once whitespace is collapsed.

    Args:
        one: The first SQL text.
        other: The second SQL text.

    Returns:
        True when both texts have the same words in the same order.
    """
    return " ".join(one.split()) == " ".join(other.split())


def _unkept_flag(
    column: str, name: str, verb: str, line: int, expr: str
) -> Flag:
    """Flag a column that a statement sets by logic the hops do not show.

    Args:
        column: The id of the column that is set.
        name: The table and column name, for the message.
        verb: The statement verb that sets the column, such as UPDATE.
        line: The line of the statement that sets the column.
        expr: The expression that sets the column.

    Returns:
        A hand-written-code flag for the column.
    """
    return Flag(
        ref_id=column_ref(column),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            f"{name} is also set by the {verb.upper()} at line {line} "
            "of its step; the hops do not show that logic"
        ),
        snippet=cut(expr, 200),
    )


def _flag_unkept_logic(code_block: str, found: ExtractResult) -> None:
    """Flag each earlier hop whose logic differs from the kept one.

    The builder keeps the last hop of a pair of columns. An earlier hop
    with different logic is flagged, unless both are plain copies.

    Args:
        code_block: The whole SAS text, for the lines of the statements.
        found: The results of the extraction, flags appended in place.
    """
    spans = {id(e): d.span for d in found.statements for e in d.edges}
    tables = {t.id: f"{t.libref}.{t.name}" for t in found.tables}
    columns = {c.id: f"{tables[c.table_id]}.{c.name}" for c in found.columns}
    kept: dict[tuple[str, str], str] = {}
    for hop in reversed(found.lineage):
        logic = hop.transformation_logic
        last = kept.setdefault(
            (hop.mart_column_id, hop.source_column_id), logic
        )
        if _same(last, logic) or (_is_copy(last) and _is_copy(logic)):
            continue
        span = spans[id(hop)]
        start = _line(code_block, span.start)
        verb = code_block[span.start :].split(None, 1)[0]
        found.flags.append(
            _unkept_flag(
                hop.mart_column_id,
                columns[hop.mart_column_id],
                verb,
                start,
                logic,
            )
        )


def _hop(
    step: StepRef,
    step_name: str,
    out_col: Column,
    src_col: Column,
    expr: str,
    how: Taking | None = None,
) -> LineageChain:
    """Build the hop that carries a value from a source column to a column.

    Args:
        step: The step the hop belongs to.
        step_name: The name of that step, as the output shows it.
        out_col: The column that receives the value.
        src_col: The column the value comes from.
        expr: The SQL expression that carries the value.
        how: How the value is taken, or None when it is not stated.

    Returns:
        The lineage hop, with PROC SQL as its step type.
    """
    return LineageChain(
        id=make_hop_id(step.job_id, out_col.id, src_col.id),
        mart_column_id=out_col.id,
        source_column_id=src_col.id,
        chain_order=1,
        job_id=step.job_id,
        step_name=step_name,
        step_type=StepType.PROC_SQL,
        transformation_logic=expr,
        evidence=Evidence.PARSED_SQL,
        how=how,
    )


# The table a statement writes, when a macro variable is part of its name.
_TARGET_REF = re.compile(
    r"(\b(?:create\s+(?:table|view)|insert\s+into|update)\s+)"
    r"([\w.]*&[\w&.]*)",
    re.IGNORECASE,
)


def _targets_filled(
    code: str, resolver: LogResolver
) -> tuple[str, Callable[[int], int]]:
    """Fill the macro names of written tables, and map places back to code.

    The filled text has names of other lengths than the original, so the
    returned function gives the place in the original for a place in the
    filled text.

    Args:
        code: The SAS text with written table names that may hold macros.
        resolver: The log resolver that knows the macro values.

    Returns:
        The filled text, and a function from a position in it to the
        matching position in ``code``.
    """
    ends: list[tuple[int, int]] = [(0, 0)]

    def fill(found: re.Match) -> str:
        """Replace one written table name with its resolved value.

        Args:
            found: The match of the write keyword and the table name.

        Returns:
            The filled text for the match, or the match when it does not
            resolve.
        """
        resolver.place(code[: found.start()])
        value, ok = resolver.resolve(found.group(2))
        if not ok:
            return found.group()
        filled = found.group(1) + value
        before, written = ends[-1]
        at = before + found.end() - written
        ends.append((at + len(filled) - len(found.group()), found.end()))
        return filled

    def as_written(at: int) -> int:
        """Map a position in the filled text back to the original text.

        Args:
            at: The position in the filled text.

        Returns:
            The matching position in the original text.
        """
        filled, written = max(end for end in ends if end[0] <= at)
        return at - filled + written

    return _TARGET_REF.sub(fill, code), as_written


def _table_named(
    written: str, resolver: LogResolver
) -> tuple[str, str] | None:
    """Find the (libref, name) of a table as a statement writes it.

    A name with no libref is in WORK. A macro in the name is resolved
    first, and a name that does not resolve gives None.

    Args:
        written: The table name as written, possibly with a libref.
        resolver: The log resolver that knows the macro values.

    Returns:
        The upper-case (libref, name), or None when a macro is unknown.
    """
    if "&" in written:
        written, ok = resolver.resolve(written)
        if not ok:
            return None
    lib, _, name = written.upper().partition(".")
    return (lib, name) if name else ("WORK", lib)


def _unlisted_flag(step: StepRef, table: Table, query: str) -> Flag:
    """Flag an INSERT whose columns are not known, so none are traced.

    Args:
        step: The step the INSERT belongs to.
        table: The table the INSERT writes.
        query: The SQL text of the INSERT, for the snippet.

    Returns:
        A hand-written-code flag for the step.
    """
    return Flag(
        ref_id=step_ref(step),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            f"INSERT into {table.libref}.{table.name} has no column list "
            "and its columns are not known: not traced"
        ),
        snippet=cut(query, 200),
    )


def _outer_tables(
    from_clause: str, resolver: LogResolver, options: Options
) -> list[tuple[str, str]]:
    """Find the tables a FROM clause names itself.

    Tables inside its inline views are left out, since those views are
    traced on their own.

    Args:
        from_clause: The FROM clause of a query.
        resolver: The log resolver that knows the macro values.
        options: The PROC SQL options, which decide the reference ids.

    Returns:
        The (libref, name) of each outer table, in first-seen order.
    """
    found: dict[tuple[str, str], None] = {}
    for (libref, table, alias), outer in extract_scoped_tables(from_clause):
        if not outer or libref == "__UNPARSEABLE__":
            continue
        written = f"{libref}.{table}" if libref else table
        named = _table_named(written, resolver)
        if named is None:
            continue
        found[_ref(named, written, alias, options)] = None
    return list(found)


# With the letters of a date, time, name or hex literal.
_LITERAL = re.compile(
    r"(?:'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")(?:(?:dt|d|t|n|x)\b)?",
    re.IGNORECASE,
)


def _flag_name_literals(expr: str, ref_id: str, flags: list[Flag]) -> None:
    """Flag each column written as a name literal, since it is not traced.

    Args:
        expr: The SQL expression to scan.
        ref_id: The reference of the statement, for the flags.
        flags: The flags raised so far, extended in place.
    """
    for found in _LITERAL.finditer(expr):
        if found[0][-1] in "nN":
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.MULTI_SOURCE,
                    context=f"column {found[0]} is not traced",
                    snippet=cut(expr, 200),
                )
            )


_SQL_WORDS = frozenset(
    "as case when then else end is null not and or in like between "
    "distinct all exists missing contains calculated".split()
)
_CALCULATED_REF = re.compile(r"\bcalculated\s+\w+", re.I)


# A format or informat named in PUT or INPUT: a name that ends in its dot.
_FORMAT = re.compile(r"\b[A-Za-z_]\w*\.\d*(?![\w*])")


def _bare_beside(expr: str, derived: dict[str, list[Column]]) -> list[str]:
    """Find the unqualified columns of an expression with other parts.

    A qualified name, a format or a macro variable is not a column, so
    none of those is returned.

    Args:
        expr: The SQL expression to scan.
        derived: Columns of derived tables, keyed by alias; their names
            are left out.

    Returns:
        The unqualified column names, in upper case.
    """
    text = patterns.without_literals(expr)
    text = patterns.SQL_QUALIFIED_COL.sub(" ", text)
    text = re.sub(r"[&%]\w+\.?|\$?\w+\.(?!\w)", " ", text)
    return [r for r in _bare_refs(text) if r not in derived]


def _bare_refs(expr: str) -> list[str]:
    """Find the unqualified columns an expression reads.

    Function calls, formats, keywords and macro words are not columns.

    Args:
        expr: The SQL expression to scan.

    Returns:
        The unique column names, in upper case, in first-seen order.
    """
    text = _CALCULATED_REF.sub(" ", patterns.without_literals(expr))
    text = _FORMAT.sub(" ", text)
    text = re.sub(r"%\w+", " ", text)  # a macro word is no column
    return [
        r.upper()
        for r in dict.fromkeys(patterns.BARE_IDENT.findall(text))
        if r.lower() not in _SQL_WORDS
    ]
