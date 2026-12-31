"""Maps places between a rewritten program and the text as it was written.

The readers get a program with table names written into it, so that
each of them sees the same ones. A Statement is still cut from the text as
it was written: these map a place in the one to its place in the other.
"""

# `(start, stop, new)`: `new` stands where `start:stop` stood. In order, and
# none overlapping.
Edits = list[tuple[int, int, str]]


def edited(code: str, edits: Edits) -> str:
    """Applies the edits to a program.

    The last edit is made first, so that the places of the earlier ones
    still hold.

    Args:
        code: The program as it was written.
        edits: The replacements, in order and none overlapping.

    Returns:
        The program with each replacement made.
    """
    for start, stop, new in reversed(edits):
        code = code[:start] + new + code[stop:]
    return code


def place_before(at: int, edits: Edits) -> int:
    """Maps a place in the edited text back to the text before the edits.

    A place inside what was put in is the end of what it stands for.

    Args:
        at: A place in the text after the edits.
        edits: The replacements, in order and none overlapping.

    Returns:
        The place in the text before the edits that `at` stands for.
    """
    grown = 0
    for start, stop, new in edits:
        if at <= start + grown:
            break
        if at < start + grown + len(new):
            return stop
        grown += len(new) - (stop - start)
    return at - grown
