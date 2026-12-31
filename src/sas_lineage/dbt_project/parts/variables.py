"""The variables that macro code sets by hand, with their defaults.

The defaults go in `dbt_project.yml`. The run clock has none: its default
is today.
"""

import yaml

from sas_lineage.dbt_project.fold import Plan


def files(plan: Plan) -> dict[str, str]:
    """Return the `dbt_project.yml` vars that the programs fix by default.

    A variable is written only when every program that sets it gives the
    same default, so one file never holds two values for one name.

    Args:
        plan: The folded plan whose programs declare the variables.

    Returns:
        A mapping holding `dbt_project.yml` with the chosen vars, or an
        empty mapping when no variable has one default.
    """
    found: dict[str, list[str]] = {}
    for program in plan.programs:
        for v in program.variables:
            if v.default is not None:
                found.setdefault(v.name, []).append(v.default)
    chosen = {
        name: _typed(defaults[0])
        for name, defaults in found.items()
        if len(set(defaults)) == 1
    }
    if not chosen:
        return {}
    return {"dbt_project.yml": yaml.safe_dump({"vars": chosen})}


def _typed(text: str) -> int | float | str:
    """Return a default as a number when it reads as one, else as text.

    YAML should hold a number as a number, so the dbt variable keeps the
    type the SAS default had.

    Args:
        text: The default as written in the SAS code.

    Returns:
        An int, a float, or the text itself, in that order of preference.
    """
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return text
