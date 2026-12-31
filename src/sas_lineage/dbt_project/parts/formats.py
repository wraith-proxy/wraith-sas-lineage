"""The seed `sas_formats`, when a program uses a format it never defines.

It has headers only, in the layout `proc format cntlout=` exports, for the
user to drop their export into. A test names every format the project uses
that the seed lacks.
"""

import yaml
from sqlglot import exp

from sas_lineage.dbt_project.fold import Plan
from sas_lineage.translator.formats import MACRO
from sas_lineage.translator.steps import Step

SEED = "sas_formats"
LAYOUT = (
    "FMTNAME START END LABEL MIN MAX DEFAULT LENGTH FUZZ PREFIX MULT FILL "
    "NOEDIT TYPE SEXCL EEXCL HLO DECSEP DIG3SEP DATATYPE LANGUAGE"
).split()
TEXT = ("FMTNAME START END LABEL TYPE SEXCL EEXCL HLO").split()


def files(plan: Plan) -> dict[str, str]:
    """Write the `sas_formats` seed and its test.

    Args:
        plan: The plan with the programs.

    Returns:
        The seed CSV and its YAML, or no files when no format is used.
    """
    used = _used(plan)
    if not used:
        return {}
    text = "{{ 'string' if target.type == 'bigquery' else 'varchar' }}"
    seed = {
        "name": SEED,
        "description": "The formats a program uses and never defines, in "
        "the layout `proc format cntlout=` exports. Replace this file with "
        "that export.",
        "config": {
            "quote_columns": True,
            "column_types": {name: text for name in TEXT},
        },
        "data_tests": [
            {"sas_formats_no_overlap": {"name": "sas_formats_no_overlap"}},
            {
                "sas_formats_known": {
                    "name": "sas_formats_known",
                    "arguments": {"used": sorted(used)},
                }
            },
        ],
    }
    return {
        f"seeds/{SEED}.csv": ",".join(LAYOUT) + "\n",
        f"seeds/_{SEED}.yml": yaml.safe_dump(
            {"version": 2, "seeds": [seed]}, sort_keys=False
        ),
    }


def _used(plan: Plan) -> set[str]:
    """`$NAME` or `NAME` for each format looked up in the seed.

    Args:
        plan: The plan with the programs.

    Returns:
        Each format the steps look up, with `$` for a character format.
    """
    found: set[str] = set()
    for program in plan.programs:
        for step in program.steps:
            if not isinstance(step, Step):
                continue
            for call in step.tree.find_all(exp.Anonymous):
                if call.name == f"sas_{MACRO}" and len(call.expressions) == 3:
                    _, name, kind = call.expressions
                    found.add(("$" if kind.name == "C" else "") + name.name)
    return found
