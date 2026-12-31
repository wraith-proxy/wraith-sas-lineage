"""One mart per target.

Refs are in CTEs at the top, and the last line is `select * from final`.
"""

import re
import textwrap

import yaml
from sqlglot import exp

from sas_lineage.dbt_project import incremental
from sas_lineage.dbt_project.fold import Model, Plan
from sas_lineage.dbt_project.names import jinja_str, needs_quotes
from sas_lineage.dbt_project.parts import warehouses
from sas_lineage.dbt_project.text import fault, origin
from sas_lineage.secrets import cut
from sas_lineage.translator.steps import Flag


def files(plan: Plan) -> dict[str, str]:
    """Write the SQL of every mart, and the YAML that describes them.

    A mart that cannot be written becomes a model that fails a build, so the
    fault is recorded in the plan.

    Args:
        plan: The plan with the models.

    Returns:
        The model files and the marts' YAML, or no files when there are no
        models.
    """
    if not plan.models:
        return {}
    found = {}
    models = []
    run_dates = frozenset(
        v.sentinel
        for program in plan.programs
        for v in program.variables
        if v.name == "run_date"
    )
    for m in plan.models:
        path = f"models/marts/{m.name}.sql"
        try:
            m.run_dates = run_dates
            found[path] = _sql(m)
            description = f"{m.step.output.label}, built by {origin(m.step)}."
        except Exception as error:
            plan.faults[path] = f"{m.step.file}: {fault(error)}"
            found[path] = _failed_sql(m.step.file, error)
            description = "Not written; it fails a build. See report.md."
        models.append(
            {
                "name": m.name,
                "description": description,
                **({"config": {"alias": m.alias}} if m.alias else {}),
                **(
                    {
                        "columns": [
                            {
                                "name": m.step.history.surrogate,
                                "data_tests": ["unique"],
                            }
                        ]
                    }
                    if m.step.history
                    else {}
                ),
            }
        )
    found["models/marts/_marts__models.yml"] = yaml.safe_dump(
        {"version": 2, "models": models}, sort_keys=False
    )
    return found


def _failed_sql(file: str, error: Exception) -> str:
    """Write a model that selects the reason it could not be written.

    Args:
        file: The SAS file the mart comes from.
        error: The error that stopped the mart being written.

    Returns:
        A query that raises the reason as an error when it runs.
    """
    text = " ".join(
        f"Model could not be written ({file}; {fault(error)})".split()
    )
    # Blanked before the quotes that show a password are taken out.
    text = cut(text, None)
    message = cut(re.sub(r"[^\x20-\x7e]|['\"\\`{}]", "", text), 300)
    return f"select error('{message}') as model\n"


def _sql(model: Model) -> str:
    """Write the SQL of one mart.

    Args:
        model: The mart to write.

    Returns:
        The model's SQL: its config, its CTEs and its ending.
    """
    for name, tree in [(c.name, c.tree) for c in model.ctes] + [
        ("final", model.final)
    ]:
        _flag_differences(model, name, tree)
    ctes = [
        f"{i.cte} as (\n\n    select * from {{{{ ref('{i.ref}') }}}}\n\n)"
        for i in model.imports
    ]
    for cte in model.ctes:
        ctes.append(_cte(cte.name, cte.tree, cte.comment))
    ctes.append(_cte("final", model.final, model.comment))
    carried = incremental.build(
        model, lambda name, tree: _checked_cte(model, name, tree)
    )
    head = carried.config if carried else ""
    ending = carried.ending if carried else "select * from final\n"
    return head + "with " + ",\n\n".join(ctes) + "\n\n" + ending


def _checked_cte(model: Model, name: str, tree: exp.Select) -> str:
    """Flag the differences in a working query, then write it as a CTE.

    Args:
        model: The model the query is part of.
        name: The CTE's name.
        tree: The working query.

    Returns:
        The CTE's SQL, without a SAS comment.
    """
    _flag_differences(model, name, tree)
    return _cte(name, tree, "")


def _cte(name: str, tree: exp.Select, comment: str) -> str:
    """Write one working query as a CTE.

    Args:
        name: The CTE's name.
        tree: The query the CTE holds.
        comment: The SAS comment written above the CTE, or "".

    Returns:
        The CTE's SQL, with its comment.
    """
    sql = _indent_leading_comments(_printed(_quote_in_jinja(tree)))
    return f"{_note(comment)}{name} as (\n\n{sql}\n\n)"


def _indent_leading_comments(sql: str) -> str:
    """Indent the comments above a query with the query.

    The printer writes a comment above the whole query at the margin; it
    belongs with the query's indent. Comments elsewhere are indented by the
    printer.

    Args:
        sql: The query as the printer wrote it.

    Returns:
        The query, with its leading comments indented.
    """
    head = re.match(r"(?:/\*.*?\*/\n)+", sql, re.S)
    if head is None:
        return sql
    return textwrap.indent(head.group(0), "    ") + sql[head.end() :]


def _note(comment: str) -> str:
    """Write a SAS comment as SQL line comments, safe from Jinja.

    Args:
        comment: The SAS comment.

    Returns:
        The comment as `-- ` lines, each ending in a newline, or "".
    """
    # Blanked whole: a wrapped line could end inside a password.
    blanked = cut(comment, None)
    text = " ".join(re.sub(r"[\x00-\x1f\x7f{}]", " ", blanked).split())
    return "".join(f"-- {line}\n" for line in textwrap.wrap(text, 70))


def _flag_differences(model: Model, name: str, tree: exp.Select) -> None:
    """Flag the text that prints differently on BigQuery and has no macro.

    Only DuckDB is run here, so BigQuery would be the one to fail.

    Args:
        model: The model whose step is flagged.
        name: The name of the query the text is in.
        tree: The query to check.
    """
    for found in warehouses.moved(tree):
        flag = Flag("warehouses", f"in {name}: {found}")
        if flag not in model.step.flags:
            model.step.flags = (*model.step.flags, flag)
    for found in warehouses.differences(_quote_in_jinja(tree)):
        flag = Flag(
            "warehouses",
            f"in {name}: {found}; this is written for DuckDB, so BigQuery "
            "may refuse it",
        )
        if flag not in model.step.flags:
            model.step.flags = (*model.step.flags, flag)


def _printed(tree: exp.Select) -> str:
    """Print a query as SQL for both warehouses.

    No warning from the library reaches the user.

    Args:
        tree: The query to print.

    Returns:
        The query as SQL.
    """
    return warehouses.printed(tree)


def _quote_in_jinja(tree: exp.Select) -> exp.Select:
    """Quote the names that need quotes, with the warehouse's own rules.

    The quote is `"` on DuckDB, and a backtick on BigQuery.

    Args:
        tree: The query whose names are quoted.

    Returns:
        A copy of the query, with each name that needs quotes quoted through
        a Jinja call.
    """
    tree = tree.copy()
    for name in list(tree.find_all(exp.Identifier)):
        if name.quoted or needs_quotes(name.name):
            call = f"{{{{ quote_name({jinja_str(name.name)}) }}}}"
            name.replace(exp.Identifier(this=call, quoted=False))
    return tree
