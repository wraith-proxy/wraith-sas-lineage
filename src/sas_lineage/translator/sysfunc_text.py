"""Character functions of `%sysfunc` that text loops use, on known text.

They are worked out. None is returned wherever what SAS gives is not sure.
"""

import re

from sas_lineage.translator.statements import without_comments

# the default delimiters of `countw` and `scan` on ASCII
DELIMITERS = " !$%&()*+,-./;<^|"
# a delimiter only on a machine with no `^`, or on EBCDIC
UNSURE = "~\u00ac\u00a2"
# how many arguments of each are worked out
ARITY = {
    "countw": (1, 2),
    "scan": (2, 3),
    "substr": (2, 3),
    "upcase": (1,),
    "lowcase": (1,),
    "strip": (1,),
    "trim": (1,),
    "compress": (1, 2),
    "tranwrd": (3,),
    "cats": tuple(range(1, 100)),
    "length": (1,),
}
# the argument that is a list of delimiters
DELIMITED_BY = {"countw": 1, "scan": 2}
# would be read as SAS or macro syntax, or would make one more argument
SYNTAX = re.compile("[&%'\",;]")
# what `compress` cannot take as characters of an argument
NOT_TEXT = re.compile("[&%;]")
UNRESOLVED = re.compile(r"'[^']*[&%][A-Za-z_][^']*'")
# taken to be a blank of the value. Inferred: no SAS page found says so
LINE_END = re.compile(r"\r\n?|\n")


def worked(name: str, args: list[str]) -> str | None:
    """Value of string function `name` on worked-out args.

    Each argument is already worked out as text, so the result is one text, or
    None where the call is not supported or not certain.

    Args:
        name: the string function to apply, such as `upcase` or `tranwrd`.
        args: the arguments of the call, each already worked out as text.

    Returns:
        The resulting text, or None where it cannot be worked out with
        certainty.
    """
    if len(args) not in ARITY[name]:
        return None
    listed = DELIMITED_BY.get(name)
    for place, arg in enumerate(args):
        if place != listed and SYNTAX.search(arg):
            return None
    first = args[0]
    if name in DELIMITED_BY:
        return _by_word(name, args)
    if name == "cats":
        return "".join(a.strip() for a in args)
    if not first.strip():
        return None
    if name == "tranwrd":
        # blanks around the words to swap would be swapped too
        if any(not a or a != a.strip() for a in args[1:]):
            return None
        return _unpadded(first.replace(args[1], args[2]))
    if name == "substr":
        if not all(a.strip().isdigit() for a in args[1:]):
            return None
        start = int(args[1]) - 1
        stop = start + int(args[2]) if len(args) == 3 else len(first)
        if not 0 <= start < stop <= len(first):
            return None
        return _unpadded(first[start:stop])
    if name == "length":
        return str(len(first.rstrip()))
    return {
        "upcase": first.upper(),
        "lowcase": first.lower(),
        "strip": first.strip(),
        "trim": first.rstrip(),
    }[name]


# the one reading no SAS page confirms that is drawn, so it is always said
BLANKS_LEFT_OUT = (
    "read with the blanks round an argument of %sysfunc(compress()) left "
    "out; no SAS page confirms it"
)
TABLE_MAY_EXIST = (
    "the download runs only where %sysfunc(exist()) finds no table, so the "
    "table may have been there before"
)
# said beside the hops, not instead of them
BESIDE_HOPS = (BLANKS_LEFT_OUT, TABLE_MAY_EXIST)


def compressed(
    args: list[str], written: list[str], trimmed: bool
) -> tuple[str | None, bool]:
    """Result of `compress` on arguments, with its doubt flag.

    The second value is set when the result depends on whether blanks written
    round the characters to remove are kept. Only lineage uses it, and it is
    marked with BLANKS_LEFT_OUT.

    Args:
        args: the arguments of the call, each already worked out as text.
        written: the same arguments as written in the source, where a quote
            mark is an ordinary character inside %sysfunc.
        trimmed: whether blanks at the ends of the result do not count.

    Returns:
        The text left, or None where it cannot be worked out, and whether the
        result is unsure.
    """
    if len(args) not in ARITY["compress"]:
        return None, False
    for arg, raw in zip(args, written):
        # a comma that only a value holds would make one more argument,
        # and nothing is resolved between single quotes
        if (
            NOT_TEXT.search(arg)
            or arg.count(",") > raw.count(",")
            or UNRESOLVED.search(raw)
        ):
            return None, False
    # the blank left for a comment is not one of the characters
    if len(args) == 2 and "/*" in written[1]:
        return None, False
    args = [LINE_END.sub(" ", a) for a in args]
    if not args[0].strip():
        return None, False
    gone = [args[1] if len(args) == 2 else " "]
    if len(args) == 2:
        # the blanks written round them may be characters to remove
        head = written[1][: -len(written[1].lstrip())]
        tail = written[1][len(written[1].rstrip()) :]
        gone.append(LINE_END.sub(" ", head + args[1] + tail))
    found = ["".join(c for c in args[0] if c not in g) for g in gone]
    if trimmed:
        found = [f.strip() for f in found]
    unsure = len(set(found)) > 1
    if unsure and not gone[0]:
        return None, False
    # the first reading is the one without the blanks
    return _unpadded(found[0]), unsure


def _by_word(name: str, args: list[str]) -> str | None:
    """Result of a word function, cut at its delimiters.

    The function returns None where the delimiter or word position is not
    usable, so that no wrong word is reported.

    Args:
        name: the word function, such as `countw`.
        args: the arguments of the call, each already worked out as text.

    Returns:
        The word count or the word as text, or None where that is not certain.
    """
    listed = DELIMITED_BY[name]
    given = args[listed] if len(args) > listed else None
    if given == "":
        return None
    if name == "countw":
        readings = _readings(args[0], given)
        counts = {len(words) for words in readings or ()}
        return str(counts.pop()) if len(counts) == 1 else None
    place = args[1].strip()
    if not re.fullmatch(r"-?\d+", place) or not int(place):
        return None
    word = nth_word(args[0], given, int(place))
    return None if word is None else _unpadded(word)


def nth_word(
    text: str,
    given: str | None,
    k: int,
    trimmed: bool = False,
    lineage: bool = True,
) -> str | None:
    """Word `k` of `text`, or None where it is not certain.

    `trimmed` drops the blanks at the ends of the word, as %let does.

    Args:
        text: the text to cut into words.
        given: the delimiters to cut at, or None for the default delimiters.
        k: the word position, counted from the end when negative.
        trimmed: whether to drop blanks at the ends of the word, as %let does.
        lineage: whether to read the text as lineage code, where comments and
            line ends are not characters. False reads the text as it stands.

    Returns:
        The word, an empty string where there is no such word, or None where
        the readings disagree.
    """
    found = set()
    for words in _readings(text, given, lineage) or ():
        word = words[k - 1 if k > 0 else k] if abs(k) <= len(words) else ""
        found.add(word.strip() if trimmed else word)
    return found.pop() if len(found) == 1 else None


def _readings(
    text: str, given: str | None, lineage: bool = True
) -> list[list[str]] | None:
    """Words of text cut at delimiters, under each blank reading.

    Blanks written round the text and the delimiters may be kept or dropped, as
    SAS does, so each reading is returned. None is returned where the default
    delimiters are not certain. Without lineage, a line end is an ordinary
    character.

    Args:
        text: the text to cut into words.
        given: the delimiters to cut at, or None for the default delimiters.
        lineage: whether to read the text as lineage code, where comments and
            line ends are not characters. False reads the text as it stands.

    Returns:
        One list of words for each reading, or None where the default
        delimiters are not certain.
    """
    if lineage:
        # a comment held in a value is none of its words
        text = LINE_END.sub(" ", without_comments(text))
        given = None if given is None else LINE_END.sub(" ", given)
    if given is None:
        if set(text) & set(UNSURE):
            return None
        read = [(text, DELIMITERS)]
    else:
        bare = text.strip() if lineage else text
        read = [(text, given), (bare, given.strip() or " ")]
    return [
        [w for w in re.split(f"[{re.escape(ends)}]+", text) if w]
        for text, ends in read
    ]


def _unpadded(text: str) -> str | None:
    """Text itself, or None where a blank at its end is unsure.

    Args:
        text: the text to check.

    Returns:
        The text when it has no blank at either end, otherwise None.
    """
    return text if text == text.strip() else None
