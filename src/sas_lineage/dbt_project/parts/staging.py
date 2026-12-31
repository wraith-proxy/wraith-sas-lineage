"""Sources and their staging views.

There is one view per source table, with the columns the programs name.
"""

import yaml

from sas_lineage.dbt_project.fold import Plan, Staging
from sas_lineage.dbt_project.names import jinja_str, needs_quotes
from sas_lineage.dbt_project.text import origin


def files(plan: Plan) -> dict[str, str]:
    """Return the source and staging files for every library in the plan.

    Each library gets a sources file. Its tables that have a view get a
    models file and one SQL file for each view.

    Args:
        plan: The folded plan whose staging tables are written.

    Returns:
        A mapping from project path to the text of that file.
    """
    found: dict[str, str] = {}
    libraries = sorted({lib for lib, _ in plan.staging})
    for library in libraries:
        tables = [s for (lib, _), s in plan.staging.items() if lib == library]
        folder = f"models/staging/{library}"
        found[f"{folder}/_{library}__sources.yml"] = _sources(library, tables)
        viewed = [s for s in tables if s.viewed]
        if not viewed:
            continue
        found[f"{folder}/_{library}__models.yml"] = _models(viewed)
        for staging in viewed:
            found[f"{folder}/{staging.name}.sql"] = _sql(staging)
    return found


def _read_by(staging: Staging) -> str:
    """Return the places that read a staged table, for its description.

    Args:
        staging: The staged table whose readers are wanted.

    Returns:
        The place of each step that reads the table, each named once, joined
        by semicolons.
    """
    return "; ".join(dict.fromkeys(origin(s) for s in staging.steps))


def _sources(library: str, tables: list[Staging]) -> str:
    """Return the YAML sources file for one library.

    Args:
        library: The name of the library the tables come from.
        tables: The staged tables that the library holds.

    Returns:
        The sources file, as YAML text.
    """
    source = {
        "name": library,
        "schema": (
            f"{{{{ 'main' if target.type == 'duckdb' else '{library}' }}}}"
        ),
        "config": {
            "meta": {
                "external_location": f"sas_check/input/{library}.{{name}}.csv"
            }
        },
        "tables": [
            {
                "name": s.source_name,
                **({"identifier": s.identifier} if s.identifier else {}),
                "description": f"Read by {_read_by(s)}.",
                **_as_text(library, s),
            }
            for s in tables
        ],
    }
    return yaml.safe_dump({"version": 2, "sources": [source]}, sort_keys=False)


def _as_text(
    library: str, staging: Staging
) -> dict[str, dict[str, dict[str, str]]]:
    """Return the source config that reads a table's text columns as text.

    DuckDB guesses a CSV column's type, so `007` would become 7. A column
    the code proves is text is read as text. The `template` formatter, since
    the types are a `{...}` dict that the default one would read as a
    field. A subquery, because `get_columns_in_relation` runs `describe` on the
    location, which takes a file or a query but not a bare function.

    Args:
        library: The name of the library the table comes from.
        staging: The staged table whose columns are typed.

    Returns:
        An empty mapping when the table has no text column, otherwise the
        `config` that holds its external location.
    """
    if not staging.text_columns:
        return {}
    types = ", ".join(
        f"'{c.replace(chr(39), chr(39) * 2).replace('$', '$$')}': 'VARCHAR'"
        for c in sorted(staging.text_columns)
    )
    location = (
        f"(select * from read_csv('sas_check/input/{library}.$name.csv', "
        f"types={{{types}}}))"
    )
    meta = {"external_location": location, "formatter": "template"}
    return {"config": {"meta": meta}}


def _models(tables: list[Staging]) -> str:
    """Return the YAML models file that describes the staging views.

    Args:
        tables: The staged tables that have a view.

    Returns:
        The models file, as YAML text.
    """
    models = [
        {
            "name": s.name,
            "description": f"Staging view of {s.library}.{s.written}, "
            f"read by {_read_by(s)}.",
        }
        for s in tables
    ]
    return yaml.safe_dump({"version": 2, "models": models}, sort_keys=False)


def _sql(staging: Staging) -> str:
    """Return the SQL of one staging view.

    The view selects each column the programs name from its source. A table
    with no known columns selects them all through a macro that trims text.

    Args:
        staging: The staged table that the view is for.

    Returns:
        The model's SQL text.
    """
    source = f"source({jinja_str(staging.library)}, "
    source += f"{jinja_str(staging.source_name)})"
    if staging.columns is None:
        columns = "{{ trim_text_columns(relation) }}"
    else:
        columns = ",\n".join(_column(staging, c) for c in staging.columns)
    return f"""\
{{% set relation = {source} %}}

with source as (

    select * from {{{{ relation }}}}

),

renamed as (

    select {columns}
    from source

)

select * from renamed
"""


def _column(staging: Staging, column: str) -> str:
    """Return the SELECT expression for one column of a staging view.

    A text column has its trailing spaces removed and an empty value made
    null. Any other column goes through the trim macro.

    Args:
        staging: The staged table the column belongs to.
        column: The name of the column, as the programs write it.

    Returns:
        The SQL expression that selects the column, with its alias.
    """
    quoted = needs_quotes(column)
    name = f"{{{{ quote_name({jinja_str(column)}) }}}}" if quoted else column
    if column in staging.text_columns:
        return f"nullif(rtrim({name}), '') as {name}"
    arguments = f"relation, {jinja_str(column)}"
    if quoted:
        arguments += ", quoted=true"
    return f"{{{{ trim_if_text({arguments}) }}}}"
