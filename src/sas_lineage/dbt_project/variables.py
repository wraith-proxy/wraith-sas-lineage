"""The dbt variables that macro code makes.

The number that stands for a variable in a model is replaced by its
`{{ var(...) }}`.
"""

import re

from sas_lineage.dbt_project.fold import Plan

SENTINEL = re.compile(r"(-?)\b(5\d{15})\b")
FOLDERS = ("models/marts/", "models/staging/")


def substitute(files: dict[str, str], plan: Plan) -> dict[str, str]:
    """Replace each sentinel number with its dbt variable, file by file.

    A model gets the dbt variable; a Stub's comment and the report, which
    a person reads, get the name the SAS wrote.

    Args:
        files: The project files, as a mapping from path to text, before
            the variables are put in.
        plan: The folded plan whose programs declare the variables.

    Returns:
        The same mapping, with each sentinel replaced in the text where it
        stands. Files are returned as they were when no variable exists.
    """
    found = {
        v.sentinel: v for program in plan.programs for v in program.variables
    }
    if not found:
        return files

    def model(match: re.Match) -> str:
        """Return the dbt variable call for a sentinel in a model.

        Args:
            match: The match of a sentinel number and its optional minus.

        Returns:
            The `{{ var(...) }}` expression, wrapped in brackets when it
            was negated, or the match unchanged when no variable is known.
        """
        minus, number = match.groups()
        if not (v := found.get(int(number))):
            return match.group()
        # the value may be negative, and `--` starts a comment
        value = f"{{{{ {v.expression} }}}}"
        return f"-({value})" if minus else value

    def named(match: re.Match) -> str:
        """Return the SAS name of a sentinel, for a file a person reads.

        Args:
            match: The match of a sentinel number and its optional minus.

        Returns:
            The variable's name, prefixed with `&` when it has a default,
            or the match unchanged when no variable is known.
        """
        minus, number = match.groups()
        if not (v := found.get(int(number))):
            return match.group()
        return minus + (v.name if v.default is None else "&" + v.name)

    return {
        path: SENTINEL.sub(
            model
            if path.startswith(FOLDERS) and path.endswith(".sql")
            else named,
            text,
        )
        for path, text in files.items()
    }
