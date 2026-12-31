"""PROC SQL statements that change a table the program made.

The statements are `insert`, `update`, `delete` and `alter table`. The two ways
of making an empty table are `create table ... like` and `create table (...)`.
Each is one more step on the table, so the next read sees it.
"""

from __future__ import annotations

import re
import weakref

import sqlglot
from sqlglot import exp

from sas_lineage.parser.constraints import without_constraints
from sas_lineage.secrets import cut
from sas_lineage.translator import column_text, proc_sql_set, sas_rows
from sas_lineage.translator.context import Context
from sas_lineage.translator.refused import Refused, only_columns
from sas_lineage.translator.steps import (
    Flag,
    Statement,
    Step,
    Stub,
    library_of,
)
from sas_lineage.translator.tokens import lex

NAME = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?"
LIKE = re.compile(
    rf"create\s+table\s+({NAME})\s+like\s+({NAME})$", re.I | re.S
)
TYPED = re.compile(rf"create\s+table\s+({NAME})\s*\((.*)\)$", re.I | re.S)
INSERT = re.compile(
    rf"insert\s+into\s+({NAME})\s*"
    r"(\(\s*[A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*\s*\))?\s*(.*)$",
    re.I | re.S,
)
CONSTRAINT = re.compile(
    r"(?is)\s*(?:constraint\s|(?:check|distinct|unique|primary\s+key"
    r"|foreign\s+key|not\s+null)\s*\()"
)
ALTER = re.compile(
    rf"alter\s+table\s+({NAME})\s+(add|drop|modify)\s+(.*)$", re.I | re.S
)
OPTIONS = (
    r"(?:\s+(?:format|informat|label)\s*=\s*(?:'[^']*'|\"[^\"]*\"|[^\s,]+))*"
)
DEFINITION = re.compile(
    r"([A-Za-z_]\w*)\s+([A-Za-z]+)(?:\s*\(\s*(\d+)\s*\))?" + OPTIONS + r"$",
    re.I,
)
NUMBERS = {"num", "numeric", "int", "integer", "float", "double", "real"}
TEXTS = {"char", "character", "varchar"}
Schema = dict[str, tuple[str, int | None]]
SCHEMAS: weakref.WeakKeyDictionary[Context, dict] = weakref.WeakKeyDictionary()
CUT = (
    "SAS: a text value is cut to the length its column was declared "
    "with, when it is longer"
)
WORD = re.compile(r"[A-Za-z_]\w*$")
EMPTIED: weakref.WeakKeyDictionary[Context, set] = weakref.WeakKeyDictionary()
OTHER_COLUMNS = (
    "the table is deleted and loaded here, so this model has only the "
    "columns the insert lists; any other column the table has is not in it"
)


def emptied(ctx: Context) -> set[tuple[str, str]]:
    """The tables a delete emptied that no insert has loaded.

    Args:
        ctx: The translation context whose emptied tables are wanted.

    Returns:
        The set of (library, table) pairs that a delete emptied and nothing has
        loaded since.
    """
    return set(EMPTIED.get(ctx, ()))


class Emptied:
    """`delete from <table>` of a table the program never makes.

    It is not a step of its own. The insert that loads the table takes it over.
    """

    def __init__(self, key: tuple[str, str], statement: Statement) -> None:
        """Stores the emptied table key and its statement.

        Args:
            key: The library and lowercase name of the table that is emptied.
            statement: The statement that empties the table.
        """
        self.key = key
        self.statement = statement


def read(statement: Statement, ctx: Context) -> Step | Emptied | str | None:
    """A step, or the reason there is none, for a statement.

    A step, or the reason there is none, for a statement this module reads;
    None for any other.

    Args:
        statement: The statement to read, with its keyword and text.
        ctx: The translation context the statement is read in.

    Returns:
        A Step for a statement this module reads, the reason it cannot be read,
        or None for any other statement.
    """
    text = statement.text.strip().rstrip(";").strip()
    word = statement.keyword
    try:
        if word == "create":
            return _create(text, statement, ctx)
        if word == "insert":
            return _insert(text, statement, ctx)
        if word in {"update", "delete"}:
            return _update_or_delete(text, statement, ctx)
        if word == "alter":
            return _alter(text, statement, ctx)
    except Refused as why:
        return str(why)
    except sqlglot.errors.SqlglotError as error:
        return f"not valid SQL: {str(error).splitlines()[0]}"
    return None


def _definitions(parts: list[str], ctx: Context) -> list[str]:
    """Column definitions, minus constraints for lineage reads.

    SAS refuses a row that breaks a constraint and a model would keep it, so
    only the reading for lineage passes over one.

    Args:
        parts: The column definitions, as text.
        ctx: The translation context; its for_lineage setting decides the
            reading.

    Returns:
        The definitions, with constraints removed when reading for lineage and
        empty ones dropped.
    """
    if not ctx.for_lineage:
        return parts
    return [p for p in map(without_constraints, parts) if p]


def _create(text: str, statement: Statement, ctx: Context) -> Step | None:
    """Step for a CREATE TABLE that is LIKE or typed.

    Args:
        text: The CREATE statement text, without its trailing semicolon.
        statement: The statement the step comes from.
        ctx: The translation context the step is made in.

    Returns:
        The step that creates the table, or None when the text is neither form.
    """
    if found := LIKE.match(text):
        table = exp.to_table(found.group(1))
        source = exp.to_table(found.group(2))
        tree = exp.select(exp.Star()).from_(source).limit(0)
        return _step(ctx, table, tree, statement)
    found = TYPED.match(text)
    if not found:
        return None
    items, schema = [], {}
    for part in _definitions(_commas(found.group(2)), ctx):
        name, kind, length = _definition(part)
        items.append(exp.alias_(_empty(kind), name))
        schema[name.lower()] = (kind, length)
    step = _step(
        ctx,
        exp.to_table(found.group(1)),
        exp.select(*items).limit(0),
        statement,
    )
    _remember(ctx, step, schema)
    return step


def _commas(text: str) -> list[str]:
    """Splits text at commas that are outside brackets.

    Args:
        text: The text to split, such as a column list.

    Returns:
        The non-empty parts, each stripped of surrounding whitespace.
    """
    parts, depth, start = [], 0, 0
    for token in lex(text):
        if token.kind == "LPAREN":
            depth += 1
        elif token.kind == "RPAREN":
            depth -= 1
        elif token.kind == "COMMA" and depth == 0:
            parts.append(text[start : token.start])
            start = token.stop
    parts.append(text[start:])
    return [p.strip() for p in parts if p.strip()]


def _definition(text: str) -> tuple[str, str, int | None]:
    """Name, kind and length of one column definition.

    Args:
        text: One column definition, such as `name char(8)`.

    Returns:
        The column name, "number" or "text", and the declared length or None.

    Raises:
        Refused: the column type is not a number or text type the module
            translates.
    """
    found = DEFINITION.match(text)
    kind = found.group(2).lower() if found else ""
    if kind in NUMBERS:
        return found.group(1), "number", None
    if kind in TEXTS:
        length = int(found.group(3)) if found.group(3) else None
        return (
            found.group(1),
            "text",
            length or (8 if kind != "varchar" else None),
        )
    shown = cut(" ".join(text.split()), 40)
    raise Refused(f"the type of the column `{shown}` is not translated")


def _empty(kind: str) -> exp.Expression:
    """A NULL cast to the SQL type of a column kind.

    Args:
        kind: The column kind, "number" or "text", that picks the type.

    Returns:
        A CAST of NULL to double for a number kind, otherwise to varchar.
    """
    return exp.Cast(
        this=exp.Null(),
        to=exp.DataType.build("double" if kind == "number" else "varchar"),
    )


def _remember(ctx: Context, step: Step, schema: Schema | None) -> None:
    """Records the declared types a step's table was given.

    What the declared types of the table are, for the step that last wrote it;
    any other writer makes them unknown.

    Args:
        ctx: The translation context that holds the records.
        step: The step that wrote the table.
        schema: The declared type and length of each column by lower-case name,
            or None to forget them.
    """
    kept = SCHEMAS.setdefault(ctx, {})
    key = (step.output.library, step.output.name)
    if schema is None:
        kept.pop(key, None)
    else:
        kept[key] = (step, schema)


def _schema(ctx: Context, table: exp.Table) -> Schema | None:
    """Declared types of a table, if its last writer set them.

    Args:
        ctx: The translation context that holds the records.
        table: The table to look up.

    Returns:
        The declared schema of the table, or None when its last writer did not
        set one.
    """
    library = library_of(table.db)
    key = (library, table.name.lower())
    found = SCHEMAS.get(ctx, {}).get(key)
    if found and found[0] is ctx.writer_of(*key):
        return found[1]
    return None


def _fit(
    value: exp.Expression, column: tuple[str, int | None], name: str
) -> tuple[exp.Expression, bool]:
    """A value as its column keeps it, cut to length if text.

    The value as the column keeps it: refused where it is text for a number
    column or a number for a text one, and cut to the declared length of a text
    column. True when it is cut.

    Args:
        value: The SQL value to store.
        column: The column's kind and declared length, or None for no length.
        name: The column name, for the error message.

    Returns:
        The value as the column keeps it, and True when it was cut to the
        declared length.

    Raises:
        Refused: the value's type does not match the column's kind.
    """
    kind, length = column
    if only_columns() or isinstance(value, exp.Null):
        return value, False
    types = sas_rows.Types(value)
    if (kind == "number" and types.is_text(value)) or (
        kind == "text" and types.is_number(value)
    ):
        raise Refused(
            f"a {'text' if kind == 'number' else 'number'} value for the "
            f"{kind} column {name}; SAS refuses the type mismatch"
        )
    if kind != "text" or not length:
        return value, False
    if (
        isinstance(value, exp.Literal)
        and value.is_string
        and len(value.name) <= length
    ):
        return value, False
    cut = exp.Substring(
        this=value.copy(),
        start=exp.Literal.number(1),
        length=exp.Literal.number(length),
    )
    return cut, True


def _table(name: str) -> exp.Table:
    """Parsed table name, with its libref when given.

    Args:
        name: The table name, optionally with its libref.

    Returns:
        The parsed table expression.
    """
    return exp.to_table(name)


def _known(ctx: Context, table: exp.Table) -> tuple[str, ...] | None:
    """Columns of a table this program made, or None.

    The columns of a table this program made, or None when they are not known;
    Refused where the program did not make the table.

    Args:
        ctx: The translation context that holds the writers and columns.
        table: The table whose columns are wanted.

    Returns:
        The column names of the table in order, or None when they are not
        known.

    Raises:
        Refused: the program did not make the table, or the table is a Stub.
    """
    library = library_of(table.db)
    writer = ctx.writer_of(library, table.name.lower())
    label = f"{library}.{table.name}"
    if writer is None:
        raise Refused(
            f"{label} is not made in this program, so the rows it already "
            "holds are not known"
        )
    if isinstance(writer, Stub):
        raise Refused(f"{label} is a Stub, so what it holds is not known")
    return ctx.columns_of(library, table.name.lower())


def _step(
    ctx: Context, target: exp.Table, tree: exp.Select, statement: Statement
) -> Step:
    """Step that writes a select's rows to a target table.

    Args:
        ctx: The translation context the step is made in.
        target: The table the step writes.
        tree: The select that produces the rows.
        statement: The statement the step comes from.

    Returns:
        The step that writes the rows of the select to the target table.
    """
    return ctx.make_step(target, sas_rows.apply(tree), (statement,))


def _query(text: str) -> exp.Expression:
    """Parses one SQL query, refusing one only partly read.

    Args:
        text: The SQL text of one query.

    Returns:
        The parsed query expression with its wrapper removed.

    Raises:
        Refused: the text parses only as a command that is partly read.
    """
    tree = sqlglot.parse_one(column_text.to_sql(text))
    if isinstance(tree, exp.Command):
        shown = cut(" ".join(text.split()), 50)
        raise Refused(f"not valid SQL: `{shown}` is only partly read")
    return column_text.unwrap(tree)


def _insert(text: str, statement: Statement, ctx: Context) -> Step:
    """Step for an INSERT of values or of a query.

    Args:
        text: The INSERT statement text.
        statement: The statement the step comes from.
        ctx: The translation context the step is made in.

    Returns:
        The step that writes the inserted rows to the table.

    Raises:
        Refused: the insert form, its rows, or its columns are not translated.
    """
    found = INSERT.match(text)
    if not found:
        raise Refused("an insert that is not `into <table>` is not read")
    table = _table(found.group(1))
    key = (library_of(table.db), table.name.lower())
    if _unmade(ctx, table) and key in EMPTIED.get(ctx, set()):
        return _load(found, statement, ctx, table, key)
    columns = _known(ctx, table)
    listed = (
        [c.strip() for c in found.group(2).strip("()").split(",")]
        if found.group(2)
        else None
    )
    rows = _rows(found.group(3).strip())
    schema = _schema(ctx, table)
    if schema:
        rows = [
            _fitted(r, listed or list(columns or schema), schema) for r in rows
        ]
    if listed is not None:
        rows = [_placed(row, listed, columns) for row in rows]
    else:
        for row in rows:
            _width(row, len(columns) if columns else None)
    first = (
        exp.select(*[exp.column(c) for c in columns]).from_(table.copy())
        if columns
        else exp.select(exp.Star()).from_(table.copy())
    )
    tree = proc_sql_set.union_all([first, *rows], list(columns or []))
    step = _step(ctx, table, tree, statement)
    _remember(ctx, step, schema)
    return step


def _load(
    found: re.Match[str],
    statement: Statement,
    ctx: Context,
    table: exp.Table,
    key: tuple[str, str],
) -> Step:
    """Step for the first insert after a delete emptied a table.

    The first insert after every row of an unmade table was deleted: the table
    is those rows and nothing else.

    Args:
        found: The match of the INSERT text, holding the table, the column list
            and the rows.
        statement: The statement the step comes from.
        ctx: The translation context the step is made in.
        table: The table being loaded.
        key: The library and name pair that identifies the table.

    Returns:
        The step that loads the table with the inserted rows.

    Raises:
        Refused: the insert does not list its columns, lists one twice, or its
            values do not match the listed columns.
    """
    EMPTIED[ctx].discard(key)
    if not found.group(2):
        raise Refused(
            f"{key[0]}.{table.name} is loaded by an insert that does not "
            "list its columns, and the program never names them"
        )
    listed = [c.strip() for c in found.group(2).strip("()").split(",")]
    if len({n.lower() for n in listed}) != len(listed):
        raise Refused("a column is listed twice")
    rows = []
    for row in _rows(found.group(3).strip()):
        items = row.expressions
        if len(items) != len(listed) or any(
            isinstance(i, exp.Star) for i in items
        ):
            raise Refused(
                f"{len(items)} values or columns for {len(listed)} listed "
                "columns; SAS refuses"
            )
        named = row.copy()
        named.set(
            "expressions",
            [
                exp.alias_(i.this if isinstance(i, exp.Alias) else i, n)
                for n, i in zip(listed, items)
            ],
        )
        rows.append(named)
    tree = proc_sql_set.union_all(rows, listed)
    step = _step(ctx, table, tree, statement)
    step.flags = (*step.flags, Flag("replaced-load", OTHER_COLUMNS))
    _remember(ctx, step, None)
    return step


def _fitted(row: exp.Select, names: list[str], schema: Schema) -> exp.Select:
    """Row with each value as its column keeps it.

    The row with each value as its column keeps it.

    Args:
        row: One row as a select of its values.
        names: The column names the values fill, in order.
        schema: The declared kind and length of each column, by lower-case
            name.

    Returns:
        The row with each value fitted to its column, or the row as it was when
        it holds a star.

    Raises:
        Refused: a star hides values that would need cutting to a text column's
            length.
    """
    items = row.expressions
    if any(isinstance(i, exp.Star) for i in items):
        if any(k == "text" and n for k, n in schema.values()):
            raise Refused(
                "a `*` hides the values, so they cannot be cut to the "
                "declared length of the text columns"
            )
        return row
    row = row.copy()
    cut = False
    fitted = []
    for item, name in zip(items, names):
        column = schema.get(name.lower())
        if column is None:
            fitted.append(item)
            continue
        alias = item.alias if isinstance(item, exp.Alias) else ""
        value = item.this if isinstance(item, exp.Alias) else item
        value, was = _fit(value, column, name)
        cut = cut or was
        fitted.append(exp.alias_(value, alias) if alias else value)
    row.set("expressions", fitted + list(items[len(fitted) :]))
    if cut:
        sas_rows.note(row, CUT)
    return row


def _rows(text: str) -> list[exp.Select]:
    """One select per values list, or the one query.

    One `select` for each `values` list, or the one query.

    Args:
        text: The rows part of an INSERT: values lists or a query.

    Returns:
        The selects that give the rows the insert adds.

    Raises:
        Refused: a values list is not in brackets, the query is a set
            operation, or the form is not values or select.
    """
    if re.match(r"values\b", text, re.I):
        tuples = [text[a:b] for a, b in _value_lists(text)]
        rows = []
        for one in tuples:
            one = one.strip()
            if not (one.startswith("(") and one.endswith(")")):
                raise Refused("a values list that is not in brackets")
            rows.append(_query("select " + one[1:-1]))
        return rows
    if re.match(r"select\b", text, re.I):
        query = _query(text)
        if not isinstance(query, exp.Select):
            raise Refused("an insert of a set operation is not translated")
        return [query]
    raise Refused(
        "an insert with `set`, or any form but `values` or a `select`, is "
        "not translated"
    )


def _value_lists(text: str) -> list[tuple[int, int]]:
    """Start and end of each list after a VALUES keyword.

    Args:
        text: The rows text, beginning with the VALUES keyword.

    Returns:
        The start and end offsets of each values list in the text.
    """
    marks = [t for t in lex(text) if t.kind == "KW_VALUES"]
    ends = [m.start for m in marks[1:]] + [len(text)]
    return [(m.stop, end) for m, end in zip(marks, ends)]


def _width(row: exp.Select, columns: int | None) -> None:
    """Refuses a row whose width differs from the table.

    Args:
        row: One row as a select of its values.
        columns: The table's column count, or None when it is not known.

    Raises:
        Refused: the row has a different number of values than the table has
            columns.
    """
    items = row.expressions
    if any(isinstance(i, exp.Star) for i in items) or columns is None:
        return
    if len(items) != columns:
        raise Refused(
            f"{len(items)} values or columns for a table of {columns} "
            "columns; SAS refuses"
        )


def _placed(
    row: exp.Select, listed: list[str], columns: tuple[str, ...] | None
) -> exp.Select:
    """Lays an insert's values out under the table's columns.

    Columns the insert does not list are set to missing, so each value sits
    under the column it is for.

    Args:
        row: The SELECT holding the values of the insert.
        listed: The column names the insert gives, in the order of its values.
        columns: The table's columns in their order, or None when they are not
            known.

    Returns:
        The row with each value under its table column, and missing for the
        columns not listed.

    Raises:
        Refused: The columns are not known, a listed name is not a column of
            the table, the value count does not match the listed columns, a
            star is used, or a column is listed twice.
    """
    if columns is None:
        raise Refused(
            "the columns of the table are not known, so an insert that "
            "lists columns cannot say which stay missing"
        )
    lowered = {c.lower(): c for c in columns}
    for name in listed:
        if name.lower() not in lowered:
            raise Refused(f"the table has no column {name}")
    items = row.expressions
    if len(items) != len(listed) or any(
        isinstance(i, exp.Star) for i in items
    ):
        raise Refused(
            f"{len(items)} values or columns for {len(listed)} listed "
            "columns; SAS refuses"
        )
    by = {n.lower(): i for n, i in zip(listed, items)}
    if len(by) != len(listed):
        raise Refused("a column is listed twice")
    if row.args.get("from_") is None and row.args.get("from") is None:
        values = [
            (
                by[c.lower()].this
                if isinstance(by[c.lower()], exp.Alias)
                else by[c.lower()]
            ).copy()
            if c.lower() in by
            else exp.Null()
            for c in columns
        ]
        return exp.select(*values)
    named = row.copy()
    named.set(
        "expressions",
        [
            exp.alias_(i.this if isinstance(i, exp.Alias) else i, n)
            for n, i in zip(listed, items)
        ],
    )
    side = exp.Subquery(
        this=named, alias=exp.TableAlias(this=exp.to_identifier("q"))
    )
    return exp.select(
        *[
            exp.column(c, table="q") if c.lower() in by else exp.Null()
            for c in columns
        ]
    ).from_(side)


def _unmade(ctx: Context, table: exp.Table) -> bool:
    """Tells whether no step has written the table yet.

    Args:
        ctx: The translation context that records which steps write each table.
        table: The table to check, from the statement that names it.

    Returns:
        True when no earlier step writes the table.
    """
    return ctx.writer_of(library_of(table.db), table.name.lower()) is None


def _update_or_delete(
    text: str, statement: Statement, ctx: Context
) -> Step | Emptied:
    """Rewrites a plain UPDATE or DELETE as a replacing step.

    A DELETE with no WHERE on a table that no step has written yet is recorded
    as emptied instead of replaced.

    Args:
        text: The SAS UPDATE or DELETE statement text.
        statement: The statement the step comes from, kept for the lineage
            trail.
        ctx: The translation context holding the writers and known columns of
            the tables.

    Returns:
        A step that replaces the table with its rows after the change, or an
        Emptied marker for a DELETE that empties an unmade table.

    Raises:
        Refused: The text is not a plain UPDATE or DELETE of one table, or it
            has a from clause.
    """
    tree = _query(text)
    if not isinstance(tree, (exp.Update, exp.Delete)) or not isinstance(
        tree.this, exp.Table
    ):
        raise Refused("not a plain update or delete of one table")
    if tree.args.get("from_") or tree.args.get("from"):
        raise Refused("an update or delete with a `from` is not translated")
    table = tree.this
    if (
        isinstance(tree, exp.Delete)
        and tree.args.get("where") is None
        and _unmade(ctx, table)
    ):
        key = (library_of(table.db), table.name.lower())
        EMPTIED.setdefault(ctx, set()).add(key)
        return Emptied(key, statement)
    columns = _known(ctx, table)
    target = exp.Table(this=table.this.copy(), db=_copy(table.args.get("db")))
    schema = _schema(ctx, table)
    where = tree.args.get("where")
    condition = where.this if where is not None else None
    if isinstance(tree, exp.Delete):
        keep = (
            exp.false()
            if condition is None
            else exp.Not(
                this=exp.Coalesce(
                    this=exp.Paren(this=condition.copy()),
                    expressions=[exp.false()],
                )
            )
        )
        query = exp.select(exp.Star()).from_(table.copy()).where(keep)
        step = _step(ctx, target, query, statement)
        _remember(ctx, step, schema)
        return step
    star, cut = _replaced(tree, condition, columns, schema)
    query = exp.select(star).from_(table.copy())
    if cut:
        sas_rows.note(query, CUT)
    step = _step(ctx, target, query, statement)
    _remember(ctx, step, schema)
    return step


def _copy(node: exp.Expression | None) -> exp.Expression | None:
    """Copies an expression, passing None through unchanged.

    The copy keeps later changes to the tree from reaching the caller's
    expression.

    Args:
        node: The expression to copy, or None.

    Returns:
        A copy of the expression, or None when there is no expression.
    """
    return node.copy() if node is not None else None


def _replaced(
    tree: exp.Update,
    condition: exp.Expression | None,
    columns: tuple[str, ...] | None,
    schema: Schema | None,
) -> tuple[exp.Star, bool]:
    """Builds the star projection that applies an UPDATE's SET.

    Each set column takes its new value only where the update's condition
    holds, so other rows keep their values.

    Args:
        tree: The UPDATE statement whose SET clauses are applied.
        condition: The WHERE condition of the update, or None when it updates
            every row.
        columns: The table's known columns, or None when they are not known.
        schema: The table's known kinds and sizes, used to fit each value to
            its stored width, or None when they are not known.

    Returns:
        The star projection with each set column replaced, and whether any
        value was cut to fit its column.

    Raises:
        Refused: A SET item is not column = value, a column is set twice, the
            table has no such column, a SET holds a subquery, or a SET reads a
            column another SET changes.
    """
    pairs = []
    for item in tree.expressions:
        if not isinstance(item, exp.EQ) or not isinstance(
            item.this, exp.Column
        ):
            raise Refused("a `set` that is not `column = value`")
        pairs.append((item.this, item.expression))
    names = [c.name.lower() for c, _ in pairs]
    if len(set(names)) != len(names):
        raise Refused("a column is set twice in one update")
    known = {c.lower() for c in columns} if columns else None
    replaced = []
    cut = False
    for column, value in pairs:
        if known is not None and column.name.lower() not in known:
            raise Refused(f"the table has no column {column.name}")
        if value.find(exp.Select):
            raise Refused("a subquery in a `set` is not translated")
        reads = {c.name.lower() for c in value.find_all(exp.Column)}
        if reads & (set(names) - {column.name.lower()}):
            raise Refused(
                "a `set` reads a column that another `set` of the same "
                "update changes; SAS's order is not certain"
            )
        new = value.copy()
        kept = (schema or {}).get(column.name.lower())
        if kept:
            new, was = _fit(new, kept, column.name)
            cut = cut or was
        if condition is not None:
            new = exp.Case(
                ifs=[exp.If(this=condition.copy(), true=new)],
                default=exp.column(column.name),
            )
        replaced.append(exp.alias_(new, exp.to_identifier(column.name)))
    return exp.Star(replace=replaced), cut


def _alter(text: str, statement: Statement, ctx: Context) -> Step:
    """Translates an ALTER TABLE add or drop into a table step.

    For lineage, a constraint in an add clause is left out, since it is not a
    column.

    Args:
        text: The SAS ALTER TABLE statement text.
        statement: The statement the step comes from, kept for the lineage
            trail.
        ctx: The translation context holding the writers and known columns of
            the tables.

    Returns:
        The step that carries the table's columns after the change.

    Raises:
        Refused: The statement is not an add or drop, it is a modify, a column
            to add already exists, a column to drop is not in the table, or a
            name to drop is not a plain word.
    """
    found = ALTER.match(text)
    if not found:
        raise Refused("an alter table that is not add, drop or modify")
    table = _table(found.group(1))
    columns = _known(ctx, table)
    clause = found.group(2).lower()
    parts = _commas(found.group(3))
    if clause == "modify":
        raise Refused("alter table modify is not translated")
    lowered = {c.lower() for c in columns} if columns else None
    schema = _schema(ctx, table)
    if clause == "add":
        # a constraint is no column; sas-dbt cannot keep it, so refuses
        if ctx.for_lineage:
            parts = [p for p in parts if not CONSTRAINT.match(p)]
        added = [_definition(p) for p in _definitions(parts, ctx)]
        names = [n.lower() for n, _, _ in added]
        if len(set(names)) != len(names) or (
            lowered is not None and lowered & set(names)
        ):
            raise Refused("a column to add is already in the table")
        extra = [exp.alias_(_empty(k), n) for n, k, _ in added]
        query = exp.select(exp.Star(), *extra).from_(table.copy())
        if schema is not None:
            schema = {
                **schema,
                **{n.lower(): (k, size) for n, k, size in added},
            }
    else:
        for part in parts:
            if not WORD.match(part):
                raise Refused(f"`{part}` is not a column name")
        if lowered is not None and any(
            p.lower() not in lowered for p in parts
        ):
            raise Refused("a column to drop is not in the table")
        if schema is not None:
            gone = {p.lower() for p in parts}
            schema = {k: v for k, v in schema.items() if k not in gone}
        query = exp.select(
            exp.Star(except_=[exp.to_identifier(p) for p in parts])
        ).from_(table.copy())
    step = _step(ctx, table, query, statement)
    _remember(ctx, step, schema)
    return step
