"""dbt_project.yml and profiles.yml."""

import yaml

from sas_lineage.dbt_project.fold import Plan


def files(plan: Plan) -> dict[str, str]:
    """Write the dbt project file and the profiles file.

    Args:
        plan: The plan, which gives the project name.

    Returns:
        The text of `dbt_project.yml` and of `profiles.yml`.
    """
    project = {
        "name": plan.name,
        "version": "1.0",
        "profile": plan.name,
        "models": {
            plan.name: {
                "staging": {"+materialized": "view"},
                "marts": {"+materialized": "table"},
            }
        },
    }
    profiles = {
        plan.name: {
            "target": "dev",
            "outputs": {
                "dev": {"type": "duckdb", "path": "dev.duckdb"},
                "bigquery": {
                    "type": "bigquery",
                    "method": "oauth",
                    "project": "{{ env_var('GCP_PROJECT') }}",
                    "dataset": "{{ env_var('BQ_DATASET', 'sas_mi') }}",
                    "threads": 4,
                },
            },
        }
    }
    return {
        "dbt_project.yml": yaml.safe_dump(project, sort_keys=False),
        "profiles.yml": yaml.safe_dump(profiles, sort_keys=False),
    }
