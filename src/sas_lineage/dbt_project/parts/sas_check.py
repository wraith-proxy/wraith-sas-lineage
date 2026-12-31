"""The `matches_sas` test on every mart, switched on for DuckDB only."""

from collections import Counter

import yaml

from sas_lineage.dbt_project.fold import Model, Plan


def _sas_name(model: Model) -> str:
    """Find the name a model had in SAS.

    Args:
        model: The model to name.

    Returns:
        The written SAS name of the model's table, or its plain name.
    """
    return model.step.output.written or model.step.output.name


def sas_name(plan: Plan, model: Model) -> str:
    """The name a model's file has in `sas_check/expected` and `before`.

    A SAS name shared by two models is replaced by the model's dbt name.

    Args:
        plan: The plan with the models.
        model: The model whose file name is wanted.

    Returns:
        The name the model's file is known by.
    """
    shared = Counter(_sas_name(m).lower() for m in plan.models)
    return (
        model.name
        if shared[_sas_name(model).lower()] > 1
        else _sas_name(model)
    )


def files(plan: Plan) -> dict[str, str]:
    """Write the `matches_sas` test for every mart.

    Args:
        plan: The plan with the models.

    Returns:
        The marts' YAML, or no files when there are no models.
    """
    if not plan.models:
        return {}
    shared = Counter(_sas_name(m).lower() for m in plan.models)
    models = [
        {
            "name": m.name,
            "data_tests": [
                {
                    "matches_sas": {
                        "name": f"matches_sas_{m.name}",
                        "arguments": {
                            "sas_name": m.name
                            if shared[_sas_name(m).lower()] > 1
                            else _sas_name(m)
                        },
                        "config": {"enabled": "{{ target.type == 'duckdb' }}"},
                    }
                }
            ],
        }
        for m in plan.models
    ]
    return {
        "models/marts/_marts__models.yml": yaml.safe_dump(
            {"version": 2, "models": models}, sort_keys=False
        )
    }
