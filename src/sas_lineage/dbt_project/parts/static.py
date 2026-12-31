"""Files that do not depend on the programs.

They are copied from `templates/static/`, so a new macro or setting is a
new file there.
"""

from importlib.resources import files as resource_files

from sas_lineage.dbt_project.fold import Plan

ROOT = resource_files("sas_lineage.dbt_project") / "templates" / "static"


def files(plan: Plan) -> dict[str, str]:
    """Return every file under the static templates folder, with its path.

    The plan is not read: these files are the same for every project. It
    is in the signature so that each part has the same shape.

    Args:
        plan: The folded plan, unused here.

    Returns:
        A mapping from project path, with folders as slashes, to the text
        of each template file.
    """
    found: dict[str, str] = {}
    pending = [(ROOT, "")]
    while pending:
        folder, prefix = pending.pop()
        for item in folder.iterdir():
            path = f"{prefix}{item.name}"
            if item.is_dir():
                pending.append((item, f"{path}/"))
            else:
                found[path] = item.read_text()
    return found
