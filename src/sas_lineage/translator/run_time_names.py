"""Tables that a hash object writes under a name made at run time (#289).

No reading can name them. What is read later under a name the text can match is
not to be taken for a source.
"""

from sas_lineage.translator import hash_objects
from sas_lineage.translator.statements import Statement, split_blocks
from sas_lineage.translator.tables import scan


def may_be_hashed(
    statements: tuple[Statement, ...],
) -> frozenset[tuple[str, str]]:
    """Tables read after a hash step that may have written them.

    Only reads after a DATA block whose hash objects may have made the table
    are reported. Whether the code writes the table some other way is for the
    caller.

    Args:
        statements: The statements of the code to scan, in their original
            order.

    Returns:
        The (library, table) pairs that are read after a hash may have written
        them.
    """
    started: set[tuple[str, bool]] = set()
    found = set()
    for block in split_blocks(statements):
        if started:
            for library, name, _ in scan(block.statements).reads:
                names = [f"{library}.{name}"]
                if library == "work":
                    names.append(name)
                if any(
                    n == start if whole else n.startswith(start)
                    for start, whole in started
                    for n in names
                ):
                    found.add((library, name))
        if block.kind == "data":
            code = "".join(f"{s.text};" for s in block.statements)
            started.update(hash_objects.made_names(code))
    return frozenset(found)
