"""The parts' files, merged into one project."""

import importlib
import pkgutil

import yaml

from sas_lineage.dbt_project import parts, variables
from sas_lineage.dbt_project.fold import Plan


def write_project(plan: Plan) -> dict[str, str]:
    """`{path: text}` for the whole project, before formatting.

    Every module in the parts package is asked for its files, in name
    order, and the answers are merged before the variables are put in.

    Args:
        plan: The folded plan that every part reads.

    Returns:
        A mapping from project path to file text.
    """
    names = sorted(m.name for m in pkgutil.iter_modules(parts.__path__))
    contributions = [
        importlib.import_module(f"{parts.__name__}.{name}").files(plan)
        for name in names
    ]
    return variables.substitute(merge_files(contributions), plan)


def merge_files(contributions: list[dict[str, str]]) -> dict[str, str]:
    """Merge the files that the parts write, YAML files by their content.

    Two parts may write the same YAML file, and their content is merged. Any
    other file may be written only once.

    Args:
        contributions: One mapping from path to text for each part.

    Returns:
        The merged mapping from path to text.

    Raises:
        ValueError: If two parts write the same file that is not YAML.
    """
    merged: dict[str, str] = {}
    for contribution in contributions:
        for path, text in contribution.items():
            if path not in merged:
                merged[path] = text
            elif path.endswith(".yml"):
                merged[path] = yaml.safe_dump(
                    _merge(yaml.safe_load(merged[path]), yaml.safe_load(text)),
                    sort_keys=False,
                )
            else:
                raise ValueError(f"two parts write {path}")
    return merged


def _merge(
    a: dict | list | str | int | float | bool | None,
    b: dict | list | str | int | float | bool | None,
) -> dict | list | str | int | float | bool | None:
    """Merge two loaded YAML values, the second winning where they clash.

    Dicts merge by key; lists of named items merge by name; other lists
    join.

    Args:
        a: The value already in the merged file.
        b: The value that a later part adds to it.

    Returns:
        The merged value.
    """
    if isinstance(a, dict) and isinstance(b, dict):
        return {
            k: _merge(a[k], b[k]) if k in a and k in b else v
            for k, v in {**a, **b}.items()
        }
    if isinstance(a, list) and isinstance(b, list):
        if all(isinstance(i, dict) and "name" in i for i in a + b):
            by_name = {i["name"]: i for i in a}
            for item in b:
                name = item["name"]
                by_name[name] = (
                    _merge(by_name[name], item) if name in by_name else item
                )
            return list(by_name.values())
        return a + b
    return b
