"""README.md: the sections in `templates/readme/`, in name order."""

from importlib.resources import files as resource_files

from sas_lineage.dbt_project.fold import Plan

ROOT = resource_files("sas_lineage.dbt_project") / "templates" / "readme"


def files(plan: Plan) -> dict[str, str]:
    """Write the README from its sections.

    Args:
        plan: The plan, which gives the project name.

    Returns:
        The README, with `{project}` replaced by the project name.
    """
    sections = sorted(ROOT.iterdir(), key=lambda item: item.name)
    text = "\n".join(s.read_text() for s in sections)
    return {"README.md": text.replace("{project}", plan.name)}
