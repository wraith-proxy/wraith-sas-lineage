"""The tests a step needs on a table it reads.

`unique_by` is used when its rows must not repeat some columns and the code
does not prove it (PROC TRANSPOSE, merge, hash look-up), and
`shares_no_column` when a merge does not name the table's columns. A test
sits on the model the step reads, or on the staging view of a table read
from outside, so a failure stops everything that reads it.
"""

import yaml

from sas_lineage.dbt_project.fold import Plan
from sas_lineage.dbt_project.join import Note
from sas_lineage.translator.steps import Step, TableRef

MACRO = """\
{# Fails for every combination of `columns` that has more than one row. A
   missing value is a value like another, as it is in a SAS BY group. #}
{% test unique_by(model, columns) %}
    select
        {% for column in columns -%}
            {{ quote_name(column) }}{{ "," if not loop.last }}
        {% endfor %}
    from {{ model }}
    group by
        {% for column in columns -%}
            {{ quote_name(column) }}{{ "," if not loop.last }}
        {% endfor %}
    having count(*) > 1
{% endtest %}
"""


MISSING = """\
{# Fails for each row whose key is missing. SAS matches a missing key like
   any value, and a warehouse merge does not, so such a row would be added
   again on every run. #}
{% test no_missing_key(model, column) %}
    select {{ quote_name(column) }}
    from {{ model }}
    where {{ quote_name(column) }} is null
{% endtest %}
"""


APART = """\
{# Fails for each column the model has that it must not: one of `columns`,
   or, with `other`, any column both have that is not one of `columns`. #}
{% test shares_no_column(model, columns, other=none) %}
    {% set bad = [] %}
    {% if execute %}
        {% set named = columns | map('lower') | list %}
        {% set theirs = [] %}
        {% if other %}
            {% for c in adapter.get_columns_in_relation(other) %}
                {% do theirs.append(c.name | lower) %}
            {% endfor %}
        {% endif %}
        {% for c in adapter.get_columns_in_relation(model) %}
            {% set name = c.name | lower %}
            {% if (other and name in theirs and name not in named)
                  or (not other and name in named) %}
                {% do bad.append(name) %}
            {% endif %}
        {% endfor %}
    {% endif %}
    select shared_column
    from (select '{{ bad | join(", ") }}' as shared_column) as found
    where shared_column <> ''
{% endtest %}
"""


def files(plan: Plan) -> dict[str, str]:
    """Return the test macros and the YAML that places each test.

    A step's unique and apart tests are placed on the model it reads, and
    each macro file is written only when a test uses it.

    Args:
        plan: The folded plan whose steps name the tables they need tested.

    Returns:
        A mapping from project path to the text of each macro file and each
        model file that holds tests. It is empty when no test is needed.
    """
    tests: dict[str, dict[str, dict[str, dict]]] = {}
    for program in plan.programs:
        for step in program.steps:
            if not isinstance(step, Step):
                continue
            for table, columns in step.unique_in:
                placed = _where(plan, table)
                if placed:
                    path, name = placed
                    test = _test(name, columns)
                    tests.setdefault(path, {}).setdefault(name, {})[
                        test["unique_by"]["name"]
                    ] = test
                elif table.writer is not None:
                    plan.notes.append(
                        Note(
                            "unique_by",
                            step.output.label,
                            f"the groups of {table.label} are not tested: "
                            "that version is written again later and has "
                            "no model of its own, so a repeated group "
                            "would give wrong rows with no failing test",
                        )
                    )
    _no_missing_keys(plan, tests)
    apart = _apart(plan, tests)
    if not tests:
        return {}
    out = {"macros/unique_by.sql": MACRO}
    if any(
        "no_missing_key" in test
        for models in tests.values()
        for found in models.values()
        for test in found.values()
    ):
        out["macros/no_missing_key.sql"] = MISSING
    if apart:
        out["macros/shares_no_column.sql"] = APART
    for path, models in tests.items():
        listed = [
            {"name": name, "data_tests": list(found.values())}
            for name, found in models.items()
        ]
        out[path] = yaml.safe_dump(
            {"version": 2, "models": listed}, sort_keys=False
        )
    return out


def _no_missing_keys(
    plan: Plan, tests: dict[str, dict[str, dict[str, dict]]]
) -> None:
    """Add a `no_missing_key` test for each key of a merge or history step.

    A merge matches rows on `=`, which never matches a missing key, while
    SAS's BY group does: a missing key in the transaction would be added
    again on every run. The build fails on it, naming the problem.

    Args:
        plan: The folded plan whose merge and history steps are read.
        tests: The tests found so far, by model file and model name. The new
            tests are added to it in place.
    """
    for program in plan.programs:
        for step in program.steps:
            if not isinstance(step, Step) or step.existing not in {
                "merge",
                "history",
            }:
                continue
            for table, columns in step.unique_in:
                placed = _where(plan, table)
                if not placed:
                    plan.notes.append(
                        Note(
                            "no_missing_key",
                            step.output.label,
                            f"the keys of {table.label} are not tested for "
                            "missing values: it has no model of its own",
                        )
                    )
                    continue
                path, name = placed
                for column in columns:
                    key = f"no_missing_key_{name}_{column}"
                    tests.setdefault(path, {}).setdefault(name, {})[key] = {
                        "no_missing_key": {
                            "name": key,
                            "arguments": {"column": column},
                        }
                    }


def _apart(plan: Plan, tests: dict[str, dict[str, dict[str, dict]]]) -> bool:
    """Add each `shares_no_column` test to `tests`.

    Args:
        plan: The folded plan whose steps name the columns they must not
            share.
        tests: The tests found so far, by model file and model name. The new
            tests are added to it in place.

    Returns:
        True when at least one `shares_no_column` test was added.
    """
    found = False
    for program in plan.programs:
        for step in program.steps:
            if not isinstance(step, Step):
                continue
            for table, other, columns in step.apart_in:
                placed = _where(plan, table)
                against = _where(plan, other) if other else None
                if not placed or (other and not against):
                    plan.notes.append(
                        Note(
                            "shares_no_column",
                            step.output.label,
                            f"the columns of {table.label} are not tested: it "
                            "has no model of its own, so a column shared with "
                            "another table would be lost with no failing test",
                        )
                    )
                    continue
                path, name = placed
                arguments: dict = {"columns": list(columns)}
                key = f"shares_no_column_{name}"
                if against:
                    arguments["other"] = f"ref('{against[1]}')"
                    key = f"{key}_{against[1]}"
                of_model = tests.setdefault(path, {}).setdefault(name, {})
                if key in of_model:  # one test for every column named
                    was = of_model[key]["shares_no_column"]["arguments"]
                    arguments["columns"] = list(
                        dict.fromkeys([*was["columns"], *columns])
                    )
                of_model[key] = {
                    "shares_no_column": {"name": key, "arguments": arguments}
                }
                found = True
    return found


def _where(plan: Plan, table: TableRef) -> tuple[str, str] | None:
    """Return the YAML file and model name that a table is read from.

    Args:
        plan: The folded plan that holds the models and staging views.
        table: The table that a step reads.

    Returns:
        The path of the YAML file and the model name, or None when the table
        has no model of its own.
    """
    writer = table.writer
    if writer is None:
        staging = plan.staging.get((table.library, table.name))
        if staging is None or not staging.viewed:
            return None
        library = staging.library
        return (
            f"models/staging/{library}/_{library}__models.yml",
            staging.name,
        )
    if any(m.step is writer for m in plan.models):
        return "models/marts/_marts__models.yml", plan.names[writer]
    return None


def _test(name: str, columns: tuple[str, ...]) -> dict:
    """Return the `unique_by` test of a model over some of its columns.

    Args:
        name: The name of the model that the test sits on.
        columns: The columns whose groups must not repeat.

    Returns:
        The test as a mapping from `unique_by` to its name and arguments.
    """
    return {
        "unique_by": {
            "name": "_".join(["unique_by", name, *columns]),
            "arguments": {"columns": list(columns)},
        }
    }
