"""The tables a step writes out to a file."""

import re
from collections.abc import Callable

from sas_lineage.parser.blocks import _split_into_blocks, _strip_comments
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.tables import scan

_PROC_EXPORT = re.compile(
    r"(?i)\bproc\s+export\b[^;]*?\bdata\s*=\s*((?:\w+\.)?\w+)"
)
# LOG and PRINT are SAS's own destinations, not files.
_FILE = re.compile(r"(?i)(?:^|;)\s*file\s+(?!(?:log|print)\b)[^\s;=(]")
_PUT = re.compile(r"(?i)(?:^|;|\bthen\b|\belse\b)\s*put\b")


def exported_tables(
    code: str, resolve: Callable[[str], tuple[str, bool]]
) -> set[tuple[str, str]]:
    """The tables a program writes out to a file.

    PROC EXPORT, or `file` with `put` in a DATA step, writes out a table.
    ODS writes reports, which are no exports.

    Args:
        code: The program's code.
        resolve: Replaces the macro references in a block's text. Returns
            the resolved text and whether it is fully resolved.

    Returns:
        The (library, name) of each table written out. A table with no
        library is in WORK.
    """
    names: list[str] = []
    for block in _split_into_blocks(code):
        text = _strip_comments(resolve(block.text)[0]).strip()
        names += _PROC_EXPORT.findall(text)
        if (
            re.match(r"(?i)data\b", text)
            and _FILE.search(text)
            and _PUT.search(text)
        ):
            reads = scan(tuple(split_statements("", text))).reads
            names += [f"{library}.{name}" for library, name, _ in reads]
    return {
        (library or "work", name)
        for library, _, name in (n.rpartition(".") for n in names)
    }
