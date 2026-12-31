"""The Modules table of the architecture page matches the parser package."""

import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_PACKAGE = _ROOT / "src" / "sas_lineage" / "parser"


def _named() -> set[str]:
    """The paths under `parser/` that the first column of the table names.

    Returns:
        File and package names, a bare name taken to be in `parser/`.
    """
    page = (_ROOT / "docs" / "architecture.md").read_text()
    table = page.split("## Modules")[1].split("\n---")[0]
    cells = [
        line.split("|")[1]
        for line in table.splitlines()
        if line.startswith("| `parser/")
    ]
    words = [w for c in cells for w in re.findall(r"`([^`]+)`", c)]
    return {w.removeprefix("parser/") for w in words}


def test_every_parser_module_has_a_row() -> None:
    """Each module and package of `parser/` is named in a row."""
    entries = [
        p.name + "/" if p.is_dir() else p.name
        for p in _PACKAGE.iterdir()
        if p.name not in ("__init__.py", "__pycache__")
    ]
    assert sorted(set(entries) - _named()) == []


def test_no_row_names_a_parser_module_that_is_gone() -> None:
    """Each path in a row is a file or folder that exists."""
    page = (_ROOT / "docs" / "architecture.md").read_text()
    table = page.split("## Modules")[1].split("\n---")[0]
    for line in table.splitlines():
        if not line.startswith("| `"):
            continue
        cell = line.split("|")[1]
        words = re.findall(r"`([^`]+)`", cell)
        in_parser = words[0].startswith("parser/")
        for word in words:
            base = _PACKAGE if in_parser else _PACKAGE.parent
            assert (base / word.removeprefix("parser/")).exists(), word
