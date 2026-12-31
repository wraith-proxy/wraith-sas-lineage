"""Run SQLFluff's fix over the generated models.

It uses the project's own `.sqlfluff` and macros, so `sqlfluff lint` on the
project finds nothing.
"""

import tempfile
from pathlib import Path

from sqlfluff.core import FluffConfig, Linter

LONG_LINE = "LT05"

UNFIXABLE = {"PRS": "cannot parse", "TMP": "cannot template"}


def format_models(
    files: dict[str, str],
) -> tuple[dict[str, str], dict[str, str]]:
    """Fix every `.sql` model with SQLFluff.

    Each model SQLFluff could not format is returned as written: SQLFluff
    gives it back unchanged without saying so, so the reason is recorded here.

    Args:
        files: The project's files, by path in the project.

    Returns:
        The files with every `.sql` model fixed, and `{path: why}` for each
        model SQLFluff could not format.
    """
    failed: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for path, text in files.items():
            if path == ".sqlfluff" or path.startswith("macros/"):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
        linters = (
            Linter(config=FluffConfig.from_path(str(root))),
            Linter(
                config=FluffConfig.from_path(
                    str(root), overrides={"rules": LONG_LINE}
                )
            ),
        )
        formatted: dict[str, str] = {}
        for path, text in files.items():
            stub = path.startswith("models/stubs/")
            if (
                path.startswith("models/")
                and path.endswith(".sql")
                and not stub
            ):
                text, why = _fix(*linters, text)
                if why:
                    failed[path] = why
            formatted[path] = text
    return formatted, failed


def _fix(
    linter: Linter, long_lines: Linter, text: str
) -> tuple[str, str | None]:
    """Fix one model, or say why it cannot be fixed.

    Args:
        linter: The linter that applies the fixes.
        long_lines: The linter that finds the lines still too long.
        text: The model as written.

    Returns:
        The fixed model, and None; or the model as written, and the reason
        SQLFluff could not fix it.
    """
    try:
        linted = linter.lint_string_wrapped(text, fix=True)
        file = linted.paths[0].files[0]
        for violation in file.get_violations():
            if violation.rule_code() in UNFIXABLE:
                kind = UNFIXABLE[violation.rule_code()]
                return text, f"SQLFluff {kind}: {violation.desc()}"
        return _mark_long_lines(file.fix_string()[0], long_lines), None
    except Exception as error:
        return text, f"{type(error).__name__}: {error}"


def _mark_long_lines(text: str, long_lines: Linter) -> str:
    """Mark the lines that are too long and cannot be split.

    A name or a text that does not fit in 80 characters cannot be split.
    Its line is marked `-- noqa: LT05`, so every other long line is still
    found.

    Args:
        text: The fixed model.
        long_lines: The linter that finds the lines still too long.

    Returns:
        The model, with a `-- noqa: LT05` marker on each line that cannot be
        split.
    """
    lines = text.split("\n")
    limit = long_lines.config.get("max_line_length")
    if all(len(line) <= limit for line in lines):
        return text
    open_at_end = _open_quotes(lines)
    for violation in long_lines.lint_string(text).violations:
        index = violation.line_no - 1
        if violation.rule_code() == LONG_LINE and not open_at_end[index]:
            lines[index] += f"  -- noqa: {LONG_LINE}"
    return "\n".join(lines)


def _open_quotes(lines: list[str]) -> list[bool]:
    """Find the lines that end inside a quoted text or name.

    A marker on such a line would become part of the value.

    Args:
        lines: The lines of the model.

    Returns:
        Whether each line ends inside a quoted text or name.
    """
    quote = ""
    ends = []
    for line in lines:
        for i, char in enumerate(line):
            if quote:
                quote = "" if char == quote else quote
            elif char in "'\"":
                quote = char
            elif line.startswith("--", i):
                break
        ends.append(bool(quote))
    return ends
