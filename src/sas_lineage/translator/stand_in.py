"""The worked-out text for an unknown built-in macro function's result.

It stands in the text, in the reading for lineage only.

Such a function reads no column. Where its result is a value, a literal
holding the call stands for it. Where it is a table or column name, or a
part of one, a marker name stands for it. A marker is never put out:
`unknown_call` tells a reader of names which function made it, so that a
Gap is left there. A reader of the raw text of a step, which no expander
has worked out, puts the markers in itself with `mask`.
"""

import re
from collections.abc import Callable
from typing import NamedTuple

from sas_lineage.macro_words import (
    COUNTING_FUNCTIONS,
    FUNCTIONS,
)
from sas_lineage.translator.statements import MAX_LOOP

# their result is their text, so nothing is made that the code does not show
SAME_TEXT = frozenset(
    "str nrstr quote nrquote bquote nrbquote unquote upcase qupcase lowcase "
    "qlowcase trim qtrim left qleft cmpres qcmpres".split()
)
# `%sysfunc` of one of these gives a number, which is never a name.
_NUMERIC = frozenset(
    "abs ceil count countw date datetime day exist fileexist find floor "
    "index input inputn int intck intnx length libref max mdy mean min mod "
    "month qtr round sum time today weekday year".split()
)
# `zq07fn_today___`: the function, by its place here, then what `%sysfunc`
# calls, then `_` up to the length of the call it stands for.
_WORDS = sorted(FUNCTIONS)
_MARKER = re.compile(r"zq(\d\d)fn(?:_([a-z]+))?_*", re.I)
_CALL = re.compile(r"%([A-Za-z_]\w*)")
_UNREAD = re.compile(r"/\*.*?\*/|'[^']*'|\"[^\"]*\"", re.S)
# The statement so far ends where a table or column name comes next.
_NAME_NEXT = re.compile(
    r"""(?: ^\s*(?:data|set|merge|keep|drop|by|rename|var|update|modify|output
              |length|format|informat|label|attrib|array|input)
              \b[^=()'"]*
          | \b(?:data|out|base)\s*=\s*
          | \b(?:keep|drop|rename|by)\s*=\s*[\w\s]*
          | \brename\s*=\s*\([\w\s=]*
          | \b(?:from|join|into|table|update|as)\s+
          | \binto\s+[\w.&]+\s*\([^()]*
          | \bfrom\s+[\w.\s]+,\s*
        )$""",
    re.I | re.X,
)
_DROPPED = re.compile(r"(?:^\s*drop\b|\bdrop\s*=)[^=()'\"]*$", re.I)
_SELECTED = re.compile(r"\bselect(?:\s+distinct)?(?:[^;]*,)?\s*$", re.I)
# The statement so far is where an assignment can start.
_STARTS = re.compile(r"(?:^|\bthen|\belse|\bwhen\s*\([^)]*\))\s*$", re.I)


class Unknown(NamedTuple):
    """A call of a built-in macro function whose result is not known."""

    word: str  # "scan", "sysfunc"
    call: str  # as written
    inner: str  # for `%sysfunc`, the function it calls
    may_name: bool  # its result may be a name the code does not show

    @property
    def is_data(self) -> bool:
        """Whether this call is one of the estate's data functions.

        Returns:
            True when this call is one of the estate's own data functions
        """
        return self in _OWN.values()

    @property
    def marker(self) -> str:
        """The marker name that stands for this call.

        Returns:
            the marker name for this call
        """
        return _marker(self.word, self.inner)

    @property
    def doubt(self) -> str:
        """Why the value of this call is not known.

        Returns:
            a sentence saying what the value is made of and that it may name a
            column
        """
        if self.is_data:
            return f"the value is made {self.call}, and it may name a column"
        return (
            f"what {_label(self.word, self.inner)} gives is not known, and "
            "it may name a column"
        )


# not functions: what the code alone does not say. `call` ends the
# sentence "the value is made ..."
FROM_DATA = Unknown("data", "from data", "", True)
TOO_LONG = Unknown(
    "long", f"in a step that runs more than {MAX_LOOP} times", "", True
)
PADDED = Unknown("pad", "by call symput, with blanks around it", "", True)
_OWN = {"99": FROM_DATA, "98": TOO_LONG, "97": PADDED}


def unknown(word: str, call: str, args: list[str]) -> Unknown:
    """Builds the Unknown record for an unread macro call.

    Args:
        word: the name of the macro function that was called
        call: the call as written in the code
        args: those of the call, split at its commas

    Returns:
        the Unknown record, with the inner function of a sysfunc call and
        whether the value may name a column
    """
    inner = ""
    text = ",".join(args)
    if word in {"sysfunc", "qsysfunc"} and args:
        found = re.match(r"\s*(\w+)\s*\((.*)\)\s*$", args[0], re.S)
        if found:
            inner, text = found.group(1).lower(), found.group(2)
    numeric = word in COUNTING_FUNCTIONS or inner in _NUMERIC
    may_name = not numeric and bool(re.search(r"[A-Za-z_&%]", text))
    return Unknown(word, " ".join(call.split()), inner, may_name)


def ahead(text: str, end: int) -> str:
    """Text after a position, up to the end of its statement.

    Args:
        text: the code the position is in
        end: the position to read from

    Returns:
        the text from that position to the next semicolon, or to the end of the
        text when there is none
    """
    stop = text.find(";", end)
    return text[end:] if stop < 0 else text[end:stop]


def is_name(head: str, tail: str) -> bool:
    """Whether the gap between two parts is part of a name.

    Args:
        head: the worked-out text so far
        tail: the source after it

    Returns:
        True when the text between head and tail is a name or a part of one
    """
    if re.search(r"[\w.&]$", head) or re.match(r"\w|\.\w", tail):
        return True
    statement = head.rsplit(";", 1)[-1]
    if _NAME_NEXT.search(statement):
        return True
    # a whole item of a select list, with no alias, names its own column
    if _SELECTED.search(statement) and re.match(
        r"\s*(?:,|from\b)", tail, re.I
    ):
        return True
    return bool(_STARTS.search(statement) and re.match(r"\s*=(?!=)", tail))


def _label(word: str, inner: str) -> str:
    """Formats a macro function and its inner text as a label.

    Args:
        word: the name of the macro function
        inner: the text inside its call, possibly empty

    Returns:
        the label, such as %word(inner), or %word when there is no inner text
    """
    return f"%{word}({inner})" if inner else f"%{word}"


def is_dropped(head: str) -> bool:
    """Whether the name after a point is in a drop list.

    Args:
        head: the worked-out text so far

    Returns:
        True when the name that comes next is in a drop list
    """
    return bool(_DROPPED.search(head.rsplit(";", 1)[-1]))


def unknown_call(name: str) -> str | None:
    """Why a name is unknown, and the function that makes it.

    Args:
        name: a table or column name

    Returns:
        why the name is not known, or None for a name the code shows
    """
    found = _MARKER.search(name)
    if not found:
        return None
    if found[1] in _OWN:
        return f"the name is made {_OWN[found[1]].call}"
    return f"the name is made by {_named(found)}, whose result is not known"


def spelled(text: str) -> str:
    """Describes a text's markers in words, with none left.

    Args:
        text: text that may quote a name

    Returns:
        the text with each marker replaced by a plain description of the name
        it makes
    """
    return re.sub(
        rf"[\w.]*?{_MARKER.pattern}\w*",
        lambda m: _spelled(_MARKER.search(m[0])),
        text,
        flags=re.I,
    )


def _spelled(found: re.Match) -> str:
    """Describes one name marker in words.

    Args:
        found: the match of a marker, with its function number and inner text

    Returns:
        the description of the name that the marker makes
    """
    if found[1] in _OWN:
        return f"a name made {_OWN[found[1]].call}"
    return f"a name made by {_named(found)}"


def mask(
    code: str, supplied: Callable[[str], bool] = lambda name: False
) -> str:
    """Replaces name-making macro calls with markers in code.

    Lines and places stay where they were.

    Args:
        code: the SAS code, as written
        supplied: whether a macro of the given name is one of the estate's own

    Returns:
        the code with each name-making call replaced by its marker, or by its
        text where it only keeps the name
    """
    blank = _UNREAD.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), code)
    out, done = "", 0
    for found in _CALL.finditer(blank):
        word = found[1].lower()
        if found.start() < done or word not in FUNCTIONS:
            continue
        if word in SAME_TEXT:
            end, args = _arguments(blank, found.end())
            head = out + blank[done : found.start()]
            if (
                len(args) == 1
                and not supplied(word)
                and is_name(head, ahead(code, end))
            ):
                # `%upcase(ods.k)` is the table ods.k: only the call goes.
                opened = blank.index("(", found.end()) + 1
                out += code[done : found.start()]
                out += " " * (opened - found.start())
                code = f"{code[: end - 1]} {code[end:]}"
                blank = f"{blank[: end - 1]} {blank[end:]}"
                done = opened
            continue
        end, args = _arguments(blank, found.end())
        if not is_name(out + blank[done : found.start()], ahead(code, end)):
            continue
        call = unknown(word, code[found.start() : end], args)
        lines = code.count("\n", found.start(), end)
        width = end - found.start() - lines
        name = _marker(call.word, call.inner, width).ljust(width)
        out += code[done : found.start()] + name + "\n" * lines
        done = end
    return out + code[done:]


def _arguments(text: str, after: int) -> tuple[int, list[str]]:
    """Finds where a call ends and splits its arguments.

    Args:
        text: the code the call is in
        after: the position where the call's name ends

    Returns:
        where the call ends and its arguments, split at the commas outside
        brackets; with no call, the position given and no arguments
    """
    opened = re.compile(r"\s*\(").match(text, after)
    if not opened:
        return after, []
    depth, start, args = 0, opened.end(), []
    for at in range(opened.end(), len(text)):
        if text[at] == "(":
            depth += 1
        elif text[at] == ")" and depth:
            depth -= 1
        elif text[at] in ",)" and not depth:
            args.append(text[start:at])
            if text[at] == ")":
                return at + 1, args
            start = at + 1
    return after, []


def _marker(word: str, inner: str, width: int = 0) -> str:
    """Builds the marker name that stands for a macro call.

    Args:
        word: the name of the macro function
        inner: the text inside its call, possibly empty
        width: the width to pad the marker to, or 0 for no padding

    Returns:
        the marker name, padded with underscores to width when a width is given
    """
    own = [place for place, known in _OWN.items() if known.word == word]
    place = own[0] if own else f"{_WORDS.index(word):02d}"
    name = f"zq{place}fn"
    if inner and (not width or len(name) + len(inner) < width):
        name += f"_{inner}"
    return name + "_" * (width - len(name))


def _named(found: re.Match) -> str:
    """Labels the macro call that a marker stands for.

    Args:
        found: the match of a marker, with its function number and inner text

    Returns:
        the label of the macro call the marker stands for
    """
    return _label(_WORDS[int(found[1])], (found[2] or "").lower())
