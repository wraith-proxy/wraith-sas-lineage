"""The shared macros that were kept as dbt macros, one file each."""

from sas_lineage.dbt_project.fold import Plan
from sas_lineage.translator.shared import macro_files


def files(plan: Plan) -> dict[str, str]:
    """Return the dbt macro file for each shared macro the programs use.

    The macros are kept as dbt macros, so a reader finds the same code
    the SAS programs call, one file for each macro.

    Args:
        plan: The folded plan whose programs draw on the shared macros.

    Returns:
        A mapping from project path to the text of that macro file.
    """
    return macro_files(plan.programs)
