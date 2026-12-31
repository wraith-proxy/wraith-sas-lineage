"""The macros the models that carry on from rows their table already holds use.

These are `on_duckdb`, and `load_before`, which puts `sas_check/before/*.csv`
into the tables as they stood before the run.
"""

from sas_lineage.dbt_project import incremental
from sas_lineage.dbt_project.fold import Plan
from sas_lineage.dbt_project.names import jinja_str
from sas_lineage.dbt_project.parts.sas_check import sas_name

LOAD = """\
{# DuckDB only: each table of a model that carries on from rows its table
   already holds is made from `sas_check/before/<name>.csv`, the table as it
   stood before the SAS run, so the next `dbt build` adds to it. A table with
   no file is left alone. #}
{% macro load_before() %}
    {% if target.type != 'duckdb' %}
        {{ exceptions.raise_compiler_error(
            'load_before reads CSV files, which only DuckDB can'
        ) }}
    {% endif %}
    {% set found = run_query(
        "select file from glob('sas_check/before/*.csv')"
    ).columns[0].values() | select('string') | list %}
    {% for pair in [__PAIRS__] %}
        {% for file in found %}
            {% if file.split('/')[-1] | lower == pair[1] | lower ~ '.csv' %}
                {% do run_query(
                    'create or replace table ' ~ ref(pair[0])
                    ~ " as select * from read_csv('" ~ file ~ "')"
                ) %}
                {{ log('load_before: ' ~ pair[0] ~ ' from ' ~ file,
                       info=true) }}
            {% endif %}
        {% endfor %}
    {% endfor %}
{% endmacro %}
"""


def files(plan: Plan) -> dict[str, str]:
    """Write the macros for the carried models.

    Args:
        plan: The plan with the models.

    Returns:
        The two macro files, or no files when no model carries on.
    """
    carried = [m for m in plan.models if m.step.existing]
    if not carried:
        return {}
    pairs = ", ".join(
        f"[{jinja_str(m.name)}, {jinja_str(sas_name(plan, m))}]"
        for m in carried
    )
    return {
        "macros/on_duckdb.sql": incremental.MACRO,
        "macros/load_before.sql": LOAD.replace("__PAIRS__", pairs),
    }
