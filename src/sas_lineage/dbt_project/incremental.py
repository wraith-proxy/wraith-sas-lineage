"""Models that carry on from the rows their table already holds.

- `append`: the rows are added to the table. When a column of them is set
  from the run date, a run first removes the rows of that date, so a rerun
  gives the same table (`delete+insert` on DuckDB, `insert_overwrite` on
  BigQuery, which has neither `append` nor `delete+insert`). A column that
  holds the run date as a SAS day number cannot be overwritten by on
  BigQuery, so there a rerun adds the rows again, and the model is flagged.
  Without such a column the rows are added on every run, and it is flagged.
- `merge`: the rows with the same key are changed and the others added. A
  value the transaction leaves missing keeps the one the table holds, as
  SAS's `update` does.
- `history`: written by `history`, which owns the whole of it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from sqlglot import exp

from sas_lineage.dbt_project.fold import Model
from sas_lineage.dbt_project.names import jinja_str, needs_quotes
from sas_lineage.translator.steps import Flag

SENTINEL = re.compile(r"5\d{15}")
HELD = "sas_held"
DUCK = "on_duckdb()"
MACRO = """\
{# True on DuckDB. Where `target` does not exist (SQLFluff's templater) it
   is false. #}
{% macro on_duckdb() -%}
    {{- 'yes' if target is defined and target.type == 'duckdb' else '' -}}
{%- endmacro %}
"""


@dataclass(frozen=True)
class Incremental:
    """The config block and the ending of an incremental model.

    `config` is the `{{ config(...) }}` block; `ending` the last lines of the
    model.
    """

    config: str
    ending: str = "select * from final\n"


def build(
    model: Model, cte: Callable[[str, exp.Select], str]
) -> Incremental | None:
    """Write the carry-on part of a model, when it carries on.

    Args:
        model: The model, whose step may carry on from its table.
        cte: Writes a working query as a CTE of the model, and returns the
            CTE's text.

    Returns:
        The config and ending of the model, or None when it does not carry
        on.
    """
    step = model.step
    if step.existing:
        _flag(
            model,
            "full-refresh",
            "the rows the table held before the SAS run cannot be rebuilt, "
            "so the model is set `full_refresh=false`: `dbt run "
            "--full-refresh` leaves it as it is",
        )
    if step.existing == "append":
        return _append(model)
    if step.existing == "merge":
        return _merge(model)
    if step.existing == "history":
        from sas_lineage.dbt_project import history

        return history.build(model, cte)
    return None


def _flag(model: Model, code: str, text: str) -> None:
    """Add a flag to the model's step, once.

    Args:
        model: The model whose step is flagged.
        code: The flag's code.
        text: What the flag says.
    """
    flag = Flag(code, text)
    if flag not in model.step.flags:
        model.step.flags = (*model.step.flags, flag)


def _config(**items: str) -> str:
    """Write a `config(...)` block for a model.

    Args:
        **items: The config items, each a Jinja expression. `full_refresh`
            is false unless given.

    Returns:
        The `{{ config(...) }}` block.
    """
    items = {"full_refresh": "false", **items}
    lines = "".join(f"        {k}={v},\n" for k, v in items.items())
    return "{{\n    config(\n        materialized='incremental',\n" + (
        lines + "    )\n}}\n\n"
    )


def _append(model: Model) -> Incremental:
    """Write the config of an `append` model.

    Args:
        model: The model whose rows are added to the table.

    Returns:
        The config of the model, which is flagged when a rerun adds rows
        again.
    """
    found = _period(model)
    if found is None:
        _flag(
            model,
            "append-no-period",
            "the rows are added to the table on every run, so a rerun adds "
            "them again: no column of them is set from the run date to "
            "replace the rows of a rerun by",
        )
        return Incremental(
            _config(incremental_strategy=f"'append' if {DUCK} else 'merge'")
        )
    column, kind = found
    name = jinja_str(column)
    if kind == "date":
        return Incremental(
            _config(
                incremental_strategy=(
                    f"'delete+insert' if {DUCK} else 'insert_overwrite'"
                ),
                unique_key=name,
                partition_by=(
                    f"none if {DUCK} else "
                    f"{{'field': {name}, 'data_type': 'date'}}"
                ),
            )
        )
    _flag(
        model,
        "warehouses",
        f"{column} holds the run date as a SAS day number: a rerun replaces "
        "its rows on DuckDB, but BigQuery cannot overwrite by a number, so "
        "there a rerun adds them again",
    )
    return Incremental(
        _config(
            incremental_strategy=f"'delete+insert' if {DUCK} else 'merge'",
            unique_key=f"{name} if {DUCK} else none",
        )
    )


def _period(model: Model) -> tuple[str, str] | None:
    """Find the run-date column of the rows.

    It is the first column that is the run date in every row, and whether it
    is a date or a SAS day number.

    Args:
        model: The model whose final query is searched.

    Returns:
        The column name and its kind, `date` or `number`; or None when no
        column is the run date.
    """
    for name in model.final.named_selects:
        if needs_quotes(name):
            continue
        kind = _constant(model, model.final, name, 0)
        if kind:
            return name, kind
    return None


def _constant(
    model: Model, tree: exp.Select, name: str, depth: int
) -> str | None:
    """Find whether a column holds the run date in every row.

    The search follows the column back through the CTEs it reads, to depth
    20 at most.

    Args:
        model: The model the query is part of.
        tree: The query the column is searched in.
        name: The column name.
        depth: How many CTEs the search has followed so far.

    Returns:
        `date` or `number` when the column is the run date, else None.
    """
    if depth > 20 or tree.args.get("joins"):
        return None
    item = next(
        (
            i
            for i in tree.expressions
            if i.alias_or_name.lower() == name.lower()
        ),
        None,
    )
    if item is None:
        return None
    value = item.this if isinstance(item, exp.Alias) else item
    if isinstance(value, exp.CurrentDate):
        return "date"
    if (
        isinstance(value, exp.Literal)
        and not value.is_string
        and SENTINEL.fullmatch(value.name)
        and int(value.name) in model.run_dates
    ):
        return "number"
    source = tree.args.get("from_")
    if not isinstance(value, exp.Column) or source is None:
        return None
    table = source.this
    cte = next(
        (
            c
            for c in model.ctes
            if isinstance(table, exp.Table) and c.name == table.name
        ),
        None,
    )
    if cte is None:
        return None
    return _constant(model, cte.tree, value.name, depth + 1)


def _merge(model: Model) -> Incremental:
    """Write the config and ending of a `merge` model.

    Args:
        model: The model whose rows are merged on the key.

    Returns:
        The config and ending of the model.

    Raises:
        ValueError: The key is not a column the model makes, or a column name
            needs quotes.
    """
    names = model.final.named_selects
    by = {n.lower(): n for n in names}
    keys = [by.get(k.lower()) for k in model.step.key]
    if None in keys or not model.step.key:
        raise ValueError("the key of an update is not a column it makes")
    if any(needs_quotes(n) for n in names):
        raise ValueError(
            "an update of a table whose column names need quotes is not "
            "written"
        )
    others = [n for n in names if n not in keys]
    key_list = "[" + ", ".join(jinja_str(k) for k in keys) + "]"  # ty: ignore[invalid-argument-type]
    update = "[" + ", ".join(jinja_str(n) for n in others) + "]"
    config = _config(
        incremental_strategy="'merge'",
        unique_key=key_list,
        merge_update_columns=update,
        on_schema_change="'fail'",
    )
    on = " and ".join(f"final.{k} = {HELD}.{k}" for k in keys)
    items = ",\n        ".join(
        f"final.{n}"
        if n in keys
        else f"coalesce(final.{n}, {HELD}.{n}) as {n}"
        for n in names
    )
    ending = (
        "{% if is_incremental() %}\n"
        f"select\n    {items}\n"
        "from final\n"
        f"left join {{{{ this }}}} as {HELD} on {on}\n"
        "{% else %}\n"
        "select * from final\n"
        "{% endif %}\n"
    )
    return Incremental(config, ending)
