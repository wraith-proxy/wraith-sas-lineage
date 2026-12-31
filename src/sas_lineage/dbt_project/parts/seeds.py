"""Typed-in rows that several models read, as one seed each.

Each seed is a CSV of the rows and a YAML that types its columns.
"""

import csv
import io

import yaml

from sas_lineage.dbt_project.fold import Plan
from sas_lineage.dbt_project.text import origin

TYPES = {
    "num": "{{ 'double' if target.type == 'duckdb' else 'float64' }}",
    "text": "{{ 'varchar' if target.type == 'duckdb' else 'string' }}",
}


def files(plan: Plan) -> dict[str, str]:
    """Write one seed CSV per typed-in table, and the YAML that types them.

    Args:
        plan: The plan with the seeds.

    Returns:
        The seed CSVs, and the seeds' YAML when there is any seed.
    """
    found: dict[str, str] = {}
    seeds = []
    for step, name in plan.seeds.items():
        names, kinds, rows = step.tree.meta["typed_rows"]
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(names)
        writer.writerows([["" if v is None else v for v in r] for r in rows])
        found[f"seeds/{name}.csv"] = out.getvalue()
        seeds.append(
            {
                "name": name,
                "description": f"Rows typed into {origin(step)}, read by "
                "more than one model.",
                "config": {
                    "column_types": {n: TYPES[k] for n, k in zip(names, kinds)}
                },
            }
        )
    if seeds:
        found["seeds/_seeds.yml"] = yaml.safe_dump(
            {"version": 2, "seeds": seeds}, sort_keys=False
        )
    return found
