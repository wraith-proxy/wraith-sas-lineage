"""A table of versions, written as an `incremental` merge.

The rows the model makes are the versions SAS closes, with their end and
flag as SAS sets them, and the versions it adds, with keys that continue
from the highest the table holds, in the order the code gives. A merge on
the surrogate key changes the first and adds the second, and nothing else in
the table moves: a row whose source row is not there, or is not changed, is
not in the model's rows at all. The table is read as `{{ this }}`, so it is
the model's own columns that are written, never a `*`.
"""

from __future__ import annotations

from collections.abc import Callable

from sqlglot import exp

from sas_lineage.dbt_project.fold import Model
from sas_lineage.dbt_project.incremental import Incremental, _config
from sas_lineage.dbt_project.names import jinja_str, needs_quotes

THIS = "sas_this"
HELD, CHANGED, SURVIVORS = "sas_held", "sas_changed", "sas_survivors"
ADDED, NUMBERED, CLOSED = "sas_added", "sas_numbered", "sas_closed"


def _col(name: str, table: str) -> exp.Column:
    """Make a column reference with its table.

    Args:
        name: The column name.
        table: The table the column is read from.

    Returns:
        The column, qualified by the table.
    """
    return exp.column(name, table=table)


def _exists(inner: str, key: str, outer: str, want: bool) -> exp.Expression:
    """Make a test that a row of one table has its key in another.

    Args:
        inner: The table searched for a matching key.
        key: The key column, in both tables.
        outer: The table whose rows are tested.
        want: True for `exists`, False for `not exists`.

    Returns:
        The `exists` or `not exists` test.
    """
    probe = (
        exp.select("1")
        .from_(inner)
        .where(exp.EQ(this=_col(key, inner), expression=_col(key, outer)))
    )
    found = exp.Exists(this=probe)
    return found if want else exp.Not(this=found)


def _digest(node: exp.Anonymous) -> exp.Var:
    """Make the digest of the columns of a `history_digest` call.

    The digest is written for each warehouse, DuckDB or BigQuery, with a
    Jinja test choosing between them.

    Args:
        node: The `history_digest` call, its first argument the separator.

    Returns:
        The digest expression, for both warehouses.
    """
    separator, *columns = node.expressions
    text = separator.name
    one = [f"cast({c.sql()} as varchar)" for c in columns]
    two = [f"cast({c.sql()} as string)" for c in columns]
    duck = f"upper(md5(concat_ws('{text}', {', '.join(one)})))"
    google = (
        f"upper(to_hex(md5(array_to_string([{', '.join(two)}], '{text}'))))"
    )
    return exp.Var(
        this=(f"{{% if on_duckdb() %}}{duck}{{% else %}}{google}{{% endif %}}")
    )


def _date_step(node: exp.Add | exp.Sub) -> exp.Var | None:
    """A date plus or minus a number of days: BigQuery has no `date - 1`.

    Args:
        node: The addition or subtraction to rewrite.

    Returns:
        The rewritten step for each warehouse, or None when the node is not
        a date step.
    """
    days = node.expression
    if not (
        isinstance(node.this, (exp.Cast, exp.CurrentDate))
        and isinstance(days, exp.Literal)
        and not days.is_string
    ):
        return None
    if isinstance(node.this, exp.Cast) and not node.this.to.is_type("date"):
        return None
    word = "add" if isinstance(node, exp.Add) else "sub"
    sign = "+" if isinstance(node, exp.Add) else "-"
    start, count = node.this.sql(), days.name
    return exp.Var(
        this=(
            f"{{% if on_duckdb() %}}{start} {sign} {count}"
            f"{{% else %}}date_{word}({start}, interval {count} day)"
            "{% endif %}"
        )
    )


def _value(expression: exp.Expression) -> exp.Expression:
    """Rewrite a value for both warehouses.

    Args:
        expression: The value as the code writes it.

    Returns:
        A copy of the value that runs on either warehouse.
    """
    expression = expression.copy()
    for node in list(expression.find_all(exp.Add, exp.Sub)):
        if (var := _date_step(node)) is not None:
            if node is expression:
                return var
            node.replace(var)
    if isinstance(expression, exp.Anonymous) and (
        expression.name == "history_digest"
    ):
        return _digest(expression)
    return expression


def _padded(tree: exp.Expression) -> exp.Expression:
    """Trim the text columns of a condition, when they are text.

    Each column of the table and of the source is trimmed when it is text:
    SAS ignores trailing blanks, and the table's column types are only known
    when the model runs.

    Args:
        tree: The condition as the code writes it.

    Returns:
        A copy of the condition, with each column trimmed when it is text.
    """
    tree = tree.copy()
    for column in list(tree.find_all(exp.Column)):
        name = column.name.lower()
        side = column.table
        call = f"{side}.{column.name}"
        column.replace(
            exp.Var(
                this=(
                    f"{{{{ 'rtrim({call})' if '{name}' in "
                    f"sas_text_columns else '{call}' }}}}"
                )
            )
        )
    return tree


def build(model: Model, cte: Callable[[str, exp.Select], str]) -> Incremental:
    """Write the history load of a model.

    The model's rows are the versions SAS closes and the versions it adds,
    merged on the surrogate key into the table as it stands.

    Args:
        model: The model, whose step is a history table.
        cte: Writes a working query as a CTE of the model, and returns the
            CTE's text.

    Returns:
        The merge configuration and the ending of the model.

    Raises:
        ValueError: A column name needs quotes, or the source does not give
            the key or a column the table holds.
    """
    h = model.step.history
    surrogate, key, flag = h.surrogate, h.key, h.flag  # ty: ignore[unresolved-attribute]
    new = dict(h.new)  # ty: ignore[unresolved-attribute]
    closed = dict(h.closed)  # ty: ignore[unresolved-attribute]
    columns = [surrogate, *h.columns, *new]  # ty: ignore[unresolved-attribute]
    if any(needs_quotes(n) for n in columns):
        raise ValueError(
            "a history load of a table whose column names need quotes is "
            "not written"
        )
    have = {c.lower() for c in model.final.named_selects}
    missing = [c for c in (key, *h.columns) if c.lower() not in have]  # ty: ignore[unresolved-attribute]
    if missing:
        raise ValueError(f"the source does not give {missing[0]}")

    held = exp.select(*[exp.column(c) for c in columns]).from_(THIS)
    changed = (
        exp.select(exp.alias_(_col(key, "held"), key))
        .distinct()
        .from_("final")
        .join(
            exp.to_table(HELD).as_("held"),
            on=exp.EQ(this=_col(key, "final"), expression=_col(key, "held")),
        )
        .where(exp.EQ(this=_col(flag, "held"), expression=h.current.copy()))  # ty: ignore[unresolved-attribute]
        .where(exp.Paren(this=_padded(h.changed)))  # ty: ignore[unresolved-attribute]
    )
    survivors = (
        exp.select(_col(key, HELD))
        .from_(HELD)
        .where(exp.EQ(this=_col(flag, HELD), expression=h.current.copy()))  # ty: ignore[unresolved-attribute]
        .where(_exists(CHANGED, key, HELD, False))
    )
    everything = exp.select(*[_col(c, "final") for c in h.columns]).from_(  # ty: ignore[unresolved-attribute]
        "final"
    )
    added = everything.copy().where(_exists(SURVIVORS, key, "final", False))
    order = exp.Order(
        expressions=[
            exp.Ordered(this=_col(c, ADDED), desc=down, nulls_first=not down)
            for c, down in h.order  # ty: ignore[unresolved-attribute]
        ]
    )
    rank = exp.Window(this=exp.RowNumber(), order=order)
    top = exp.select(
        exp.Coalesce(
            this=exp.Max(this=exp.column(surrogate)),
            expressions=[exp.Literal.number(0)],
        )
    ).from_(HELD)

    def numbered(first: exp.Expression) -> exp.Select:
        """Number the added rows from the given first key.

        Args:
            first: The key of the first added row, as an expression.

        Returns:
            The added rows, each with its surrogate key and new columns.
        """
        return exp.select(
            exp.alias_(first, surrogate),
            *[_col(c, ADDED) for c in h.columns],  # ty: ignore[unresolved-attribute]
            *[exp.alias_(_value(v), n) for n, v in new.items()],
        ).from_(ADDED)

    shut = (
        exp.select(
            *[
                exp.alias_(_value(closed[c]), c)
                if c in closed
                else _col(c, HELD)
                for c in columns
            ]
        )
        .from_(HELD)
        .where(exp.EQ(this=_col(flag, HELD), expression=h.current.copy()))  # ty: ignore[unresolved-attribute]
        .where(_exists(CHANGED, key, HELD, True))
    )
    later = [
        (HELD, held),
        (CHANGED, changed),
        (SURVIVORS, survivors),
        (ADDED, added),
        (
            NUMBERED,
            numbered(exp.Add(this=exp.Subquery(this=top), expression=rank)),
        ),
        (CLOSED, shut),
    ]
    first = [(ADDED, everything.copy()), (NUMBERED, numbered(rank.copy()))]
    ending = (
        "{% if is_incremental() %}\n"
        "{% set sas_text_columns = [] %}\n"
        "{% for c in adapter.get_columns_in_relation(this) %}"
        "{% if c.is_string() %}"
        "{% do sas_text_columns.append(c.name | lower) %}"
        "{% endif %}{% endfor %}\n"
        + "".join(f",\n\n{cte(n, t)}" for n, t in later)
        + f"\n\nselect * from {CLOSED}\nunion all\n"
        f"select * from {NUMBERED}\n"
        "{% else %}\n"
        + "".join(f",\n\n{cte(n, t)}" for n, t in first)
        + f"\n\nselect * from {NUMBERED}\n"
        "{% endif %}\n"
    ).replace(THIS, "{{ this }}")
    return Incremental(
        _config(
            incremental_strategy="'merge'",
            unique_key=f"[{jinja_str(surrogate)}]",
            merge_update_columns="["
            + ", ".join(jinja_str(c) for c in closed)
            + "]",
            on_schema_change="'fail'",
        ),
        ending,
    )
