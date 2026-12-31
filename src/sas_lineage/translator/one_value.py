"""Where an unknown macro value can only be one value of an expression.

It is for the lineage reading.

The value is text and may hold anything: a list of names, a whole clause, a
table. It is taken as one value only inside the quotes of an expression, or
between an operator and what can end a term.
"""

import re

# how the doubt it leaves begins, before the name
UNKNOWN = "the value of &"
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
# a statement, or an option, that holds an expression
_EXPRESSION = re.compile(
    r"^\s*(?:(?:where|if|else|when|select|create|insert|update|delete)\b"
    r"(?!\s*=)"
    r"|[a-z_]\w*\s*(?:\{[^}]*\}|\[[^\]]*\])?\s*[=+])"
    r"|\bwhere\s*=\s*\(",
    re.I,
)
_OPERATOR = re.compile(
    r"(?:[=<>+\-*/^~\u00ac]|\b(?:eq|ne|lt|le|gt|ge))\s*$", re.I
)
# an `=` that sets an option, whose value is a name or a list of them
_OPTION = re.compile(
    r"(?:\b(?:format|informat|label|length|keep|drop|rename|obs|firstobs|in"
    r"|end|data|out|base|key|index|point|nobs|curobs|indsname)\s*="
    r"|\brename\s*=\s*\([^)]*=)\s*$",
    re.I,
)
_ENDS = re.compile(
    r"\s*(?:$|[=<>+\-*/^~\u00ac|!),]"
    r"|(?:and|or|as|then|eq|ne|lt|le|gt|ge"
    r"|from|group|order|having|union|except|intersect)\b)",
    re.I,
)
# `in (&list)`: one value or several, each a constant
_IN_LIST = re.compile(r"\bin\s*\(\s*$", re.I)
# a quoted string that names a table or a file
_NAMES = re.compile(
    r"(?:\b(?:set|merge|data|from|join|into|table|update|file|infile)\s+"
    r"|\b(?:data|out|base|filevar)\s*=\s*"
    r"|\b(?:dataset)\s*:\s*"
    r"|\b(?:execute|dosubl|open|libname|filename)\s*\([^;]*)$",
    re.I,
)
# what a quoted date or time may hold, by the letters after its quote
_TYPED = {"d": "01JAN2000", "dt": "01JAN2000:00:00:00", "t": "00:00"}


def stand_for(name: str, head: str, tail: str, quoted: bool) -> str | None:
    """Text a macro variable reference stands for, or None.

    A macro variable's value at a step comes from the code, not the log. This
    works out the text the code gives a reference and gives up when the code
    leaves its value open.

    Args:
        name: The macro variable name, without the ampersand.
        head: The code before the reference, as worked out so far.
        tail: The source after the reference.
        quoted: Whether the reference sits inside double quotes.

    Returns:
        The text to substitute for the reference, or None where it may take
        more than one value.
    """
    head = _QUOTED.sub("_", _COMMENT.sub(" ", head))
    if quoted:
        head, quote, _ = head.rpartition('"')
        closing = re.match(r'[^"]*"([a-z]*)', tail, re.I)
        if not quote or not closing or _NAMES.search(head):
            return None
    statement = head.rsplit(";", 1)[-1]
    if not _EXPRESSION.search(statement):
        return None
    if quoted:
        kind = closing[1].lower()
        return None if kind == "n" else _TYPED.get(kind, name)
    if _IN_LIST.search(statement) and re.match(r"\s*\)", tail):
        return f"'&{name}'"
    if not _OPERATOR.search(statement) or _OPTION.search(statement):
        return None
    if re.match(r"\w|\.\w", tail) or not _ENDS.match(tail):
        return None
    return f"'&{name}'"
