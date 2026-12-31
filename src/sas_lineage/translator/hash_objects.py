"""What the `declare` and the methods of a hash object say.

The one reader of their arguments, for both readers of code. It says what a
call says, or raises `Refused` with why that is not known. A caller turns
that into a Gap: it never guesses and never stays silent.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

from sas_lineage.translator.dataset_options import (
    DataSet,
    parse,
    split_options,
)
from sas_lineage.translator.refused import Refused

_ARGS = r"""((?:'[^']*'|"[^"]*"|[^;'"])*)"""
_DECLARE = re.compile(
    r"(?:\b(?:declare|dcl)\s+hash\s+(\w+)|\b(\w+)\s*=\s*_new_\s+hash\b)"
    rf"\s*(?:\({_ARGS}\))?\s*;",
    re.I,
)
_QUOTE = r"""(?:'[^']*'|"[^"]*")"""
# up to the bracket that closes the call: it may stand inside an IF
_NESTED = rf"""((?:{_QUOTE}|\((?:{_QUOTE}|[^()'";])*\)|[^()'";])*)"""
_METHOD = re.compile(
    rf"\b(\w+)\.(definekey|definedata|output)\s*\({_NESTED}\)", re.I
)
_DATASET = re.compile(
    r"""\bdataset\s*:\s*(?:(['"])((?:(?!\1).)*)\1\s*(?=,|$))?""",
    re.I | re.S,
)
_NAME = re.compile(r"\s*(['\"])([A-Za-z_]\w*)\1\s*")
_ALL = re.compile(r"\s*all\s*:\s*(['\"])\s*(?:y|yes)\s*\1\s*", re.I)

# A name as (libref or None, table).
TableName = tuple[str | None, str]
Resolve = Callable[[str], str]
ColumnsOf = Callable[[TableName], "list[str] | None"]


class Listed(NamedTuple):
    """Columns a hash lists by name, and whether it lists all."""

    names: list[str]
    every: bool  # `all:'yes'`


def dataset_text(args: str) -> str | None:
    """The one quoted text `dataset:` gives, or None.

    Args:
        args: the arguments of a hash or output call

    Returns:
        the stripped quoted name, or None when there is none
    """
    found = _DATASET.search(args or "")
    return found[2].strip() if found and found[1] else None


# A literal, a number, a call's name with its bracket, `||`, or any other
_TOKEN = re.compile(
    r"""\s*(?:('(?:[^']|'')*'|"(?:[^"]|"")*")|(\d+)(?![\w.])"""
    r"""|([A-Za-z_]\w*)\s*\(|(\|\||!!|[(),])|(\S))"""
)
# what each function does to a constant argument
_TRIMS = {
    "cats": str.strip,
    "catt": str.rstrip,
    "cat": str,
    "strip": str.strip,
    "trim": str.rstrip,
}


def output_name(args: str) -> str | None:
    """The table an output call writes, where the code gives it.

    Taken from one quoted text, or from an expression of constants only.

    Args:
        args: the arguments of an output call

    Returns:
        the table name, or None when the code does not give it
    """
    text = dataset_text(args)
    if text is not None:
        return text
    name, known = _constant(args)
    return name.strip() or None if known else None


def _constant(args: str) -> tuple[str, bool]:
    """What the dataset: expression gives, and if it is complete.

    Gives the whole text when the expression is constant; otherwise the text it
    is known to start with.

    Args:
        args: the arguments of an output call

    Returns:
        the text, and True when the whole expression is known, else False
    """
    found = re.search(r"\bdataset\s*:", args or "", re.I)
    if not found:
        return "", False
    tokens = [m for m in _TOKEN.finditer(args, found.end())]
    text, at, known = _joined(tokens, 0)
    ended = at == len(tokens) or tokens[at][4] == ","
    return text, known and ended


def _joined(tokens: list, at: int) -> tuple[str, int, bool]:
    """Joins the terms of a `||` chain, from a given token.

    Args:
        tokens: the tokens of the argument text
        at: index of the first token to read

    Returns:
        the joined text, the next token index, and whether all is known
    """
    text = ""
    while True:
        one, at, known = _term(tokens, at)
        text += one
        if not known or at == len(tokens) or tokens[at][4] not in ("||", "!!"):
            return text, at, known
        at += 1


def _term(tokens: list, at: int) -> tuple[str, int, bool]:
    """Reads one term: a quoted literal or a trim function.

    Args:
        tokens: the tokens of the argument text
        at: index of the term to read

    Returns:
        the text read, the next token index, and whether all is known
    """
    if at == len(tokens):
        return "", at, False
    literal, _, function = tokens[at].groups()[:3]
    if literal:
        text = literal[1:-1].replace(literal[0] * 2, literal[0])
        if literal[0] == '"' and (macro := re.search("[&%]", text)):
            return text[: macro.start()], at, False
        return text, at + 1, True
    trim = _TRIMS.get((function or "").lower())
    if not trim:
        return "", at, False
    text, at = "", at + 1
    while True:
        number = at < len(tokens) and tokens[at][2]
        if number and function.lower().startswith("cat"):
            one, at, known = number, at + 1, True
        else:
            one, at, known = _joined(tokens, at)
        text += trim(one)
        if not known or at == len(tokens):
            return text, at, False
        if tokens[at][4] == ")":
            return text, at + 1, True
        if tokens[at][4] != ",":
            return text, at, False
        at += 1


def made_names(code: str) -> list[tuple[str, bool]]:
    """Finds outputs of a step whose table is named at run time.

    Each entry gives the lower-case text the name is known to start with, and
    whether that is the whole name before its options.

    Args:
        code: the SAS code of one step

    Returns:
        for each such output, its lower-case leading text and whether that is
        the whole name
    """
    hashes = read(code)
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    found = []
    for name, args in _outputs(code):
        if name in hashes and output_name(args) is None:
            start = _constant(args)[0].lower().lstrip()
            table, bracket, _ = start.partition("(")
            found.append((table.rstrip(), bool(bracket)))
    return found


def _outputs(code: str) -> list[tuple[str, str]]:
    """Finds each output call and its arguments in the code.

    Quoted text is masked first, so brackets inside strings do not end a call.

    Args:
        code: the SAS code to search

    Returns:
        pairs of lower-case hash name and raw arguments of each call
    """
    masked = re.sub(_QUOTE, lambda m: "_" * len(m.group()), code)
    found = []
    for call in re.finditer(r"\b(\w+)\.output\s*\(", masked, re.I):
        end, depth = call.end(), 1
        while end < len(masked) and depth:
            depth += (masked[end] == "(") - (masked[end] == ")")
            end += 1
        found.append((call[1].lower(), code[call.end() : end - 1]))
    return found


def listed(args: str) -> Listed:
    """Reads the columns one definekey or definedata names.

    Args:
        args: the arguments of one definekey or definedata call

    Returns:
        the names listed, and whether all columns are listed

    Raises:
        Refused: an argument is neither a column name nor all:'yes'
    """
    names, every = [], False
    for arg in args.split(","):
        if found := _NAME.fullmatch(arg):
            names.append(found[2])
        elif _ALL.fullmatch(arg):
            every = True
        else:
            raise Refused("its columns are not listed by name")
    return Listed(names, every)


def loaded_columns(ds: DataSet, known: list[str] | None) -> list[str]:
    """Lists every column a hash loads, after its own options.

    Args:
        ds: the data set the hash loads from
        known: the table's known columns, or None when not known

    Returns:
        the columns the hash loads, after its dataset options

    Raises:
        Refused: the columns of the data set are not known
    """
    if known:
        return list(ds.columns_after(tuple(known)))
    kept = ds.known_columns()
    if kept is None:
        raise Refused(f"the columns of {ds.text} are not known")
    return list(kept)


@dataclass
class HashObject:
    """A hash object in a step, with what its calls say."""

    name: str
    args: str = ""
    keys: list[str] = field(default_factory=list)  # each call's arguments
    data: list[str] = field(default_factory=list)
    adds: bool = False
    found: bool = False

    def loaded(self, resolve: Resolve) -> tuple[TableName, DataSet]:
        """The table a hash loads from, as a data set.

        Args:
            resolve: function that expands macro references in text

        Returns:
            the table name and its data set

        Raises:
            Refused: the hash is not loaded from a table named outright
        """
        text = dataset_text(self.args)
        if text is None:
            raise Refused(
                f"hash {self.name} is not loaded from a table named outright"
            )
        return _data_set(text, resolve)

    def pairs(
        self,
        calls: list[str],
        resolve: Resolve,
        columns_of: ColumnsOf,
    ) -> tuple[TableName, list[tuple[str, str]]]:
        """Pairs each named column with its column in the loaded table.

        Refusals name the hash, so a reader sees which one could not be
        checked.

        Args:
            calls: arguments of each definekey or definedata call
            resolve: function that expands macro references in text
            columns_of: function giving a table's known columns, or None

        Returns:
            the loaded table, and each name with the column of that table it
            holds

        Raises:
            Refused: the listed columns cannot be checked against the table
        """
        table, ds = self.loaded(resolve)
        try:
            said = [listed(args) for args in calls]
            names = [n for one in said for n in one.names]
            if any(one.every for one in said):
                names = loaded_columns(ds, columns_of(table))
            else:
                ds.check(names)
        except Refused as why:
            raise Refused(f"hash {self.name}: {why}") from None
        old = {new.lower(): was for was, new in ds.rename}
        return table, [(n, old.get(n.lower(), n)) for n in names]


def read(code: str) -> dict[str, HashObject]:
    """The hash objects of one step, by lower-case name.

    Args:
        code: the SAS code of one step

    Returns:
        the hash objects keyed by lower-case name
    """
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    hashes = {}
    for declared, made, args in _DECLARE.findall(code):
        name = declared or made
        hashes[name.lower()] = HashObject(name, args)
    for name, method, args in _METHOD.findall(code):
        one = hashes.get(name.lower())
        if one and method.lower() != "output":
            (one.keys if method.lower() == "definekey" else one.data).append(
                args
            )
    for name, one in hashes.items():
        one.adds = bool(
            re.search(rf"\b{name}\.(add|replace|ref)\s*\(", code, re.I)
        )
        one.found = bool(re.search(rf"\b{name}\.find\s*\(", code, re.I))
    return hashes


class HashOutput(NamedTuple):
    """One `.output()`: a table holding what the hash was loaded with.

    `columns` are (written, read). With `why` set, where they come from cannot
    be said. `table` is None when not even that is known.
    """

    table: TableName | None
    source: TableName | None
    columns: list[tuple[str, str]]
    why: str


def outputs(
    code: str, resolve: Resolve, columns_of: ColumnsOf
) -> list[HashOutput]:
    """Lists what each hash output in a step writes, or why not.

    Args:
        code: the SAS code of one step
        resolve: function that expands macro references in text
        columns_of: function giving a table's known columns, or None

    Returns:
        one output per output call, with its table and columns or a reason
    """
    hashes = read(code)
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    found = []
    for name, args in _outputs(code):
        if one := hashes.get(name):
            found.append(_output(one, args, resolve, columns_of))
    return found


def _output(
    one: HashObject, args: str, resolve: Resolve, columns_of: ColumnsOf
) -> HashOutput:
    """Works out what one hash output writes, or why it cannot.

    A hash output is refused, with the reason, when its table is not named
    outright or the code adds rows to the hash. The refusal is returned rather
    than raised.

    Args:
        one: the hash object the output belongs to
        args: the arguments of the output call
        resolve: function that expands macro references in text
        columns_of: function giving a table's known columns, or None

    Returns:
        the output's table, source, and columns, or the reason none are known
    """
    table = source = None
    try:
        text = output_name(args)
        try:
            if text is None:
                raise Refused("no name the code gives")
            text = _resolved(text, resolve)
            table, _ = _data_set(text.partition("(")[0], resolve)
        except Refused:
            raise Refused(
                f"the table that hash {one.name} writes is not named outright"
            ) from None
        source, _ = one.loaded(resolve)
        if one.adds:
            raise Refused(f"the code adds rows to hash {one.name}")
        _, pairs = one.pairs(one.data or one.keys, resolve, columns_of)
        if not pairs:
            raise Refused(f"the columns of hash {one.name} are not listed")
        try:
            _, ds = _data_set(text, resolve)
            ds.columns_after(tuple(n for n, _ in pairs))  # refuses a clash
        except Refused as why:
            raise Refused(f"hash {one.name} writes: {why}") from None
        columns = [
            (new, read)
            for name, read in pairs
            for new in ds.columns_after((name,))
        ]
    except Refused as why:
        return HashOutput(table, source, [], str(why))
    return HashOutput(table, source, columns, "")


def _resolved(text: str, resolve: Resolve) -> str:
    """Expands macro references in a name, if it has any.

    Args:
        text: a table name or data set text
        resolve: function that expands macro references in text

    Returns:
        the text with its macro references expanded, or unchanged
    """
    return resolve(text) if "&" in text else text


def _data_set(text: str, resolve: Resolve) -> tuple[TableName, DataSet]:
    """Reads a data set, dropping options that only choose rows.

    Options that only pick rows, such as where, change no column and are
    dropped.

    Args:
        text: a data set name with any options
        resolve: function that expands macro references in text

    Returns:
        the table name and the parsed data set

    Raises:
        Refused: the name holds an unknown macro, or its options are not read
    """
    text = _resolved(text, resolve).strip()
    name, bracket, options = text.partition("(")
    if "&" in name:
        raise Refused(f"the data set name {name} holds an unknown macro")
    if bracket:
        if not options.endswith(")"):
            raise Refused(f"the data set options of {name} are not read")
        kept = " ".join(
            f"{option}={value}"
            for option, value in split_options(options[:-1])
            if option.lower() not in {"where", "obs", "firstobs"}
        )
        text = f"{name}({kept})" if kept else name
    ds = parse(text)
    return (ds.table.db or None, ds.table.name), ds


# for `parser/pdv`
data_set = _data_set
