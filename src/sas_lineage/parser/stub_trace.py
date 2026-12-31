"""What a DATA step the translator could not read still says for sure.

The step is followed statement by statement on a short list of forms:
assignments, sum statements, `if ... then` and `else`, `do` and `end`
blocks, the declarations, and the `infile` and `input` of a file read. An
assignment replaces what a variable came from; after an `if` it has what
either branch left, and what the condition reads where a branch sets it.
With an `output` in the step a column has what it held at each one, else
what it holds at the end; `return` ends the trace.
What a variable keeps from row to row is found by following the step again
until nothing changes. A `%if` that was not worked out may hold the same
but the declarations: what it assigns, and what reads that, gets no
source. Any other statement ends the trace: `None` comes back and nothing
is claimed.
What an expression reads is told by the translator, as for any other step;
where it cannot tell, only the variable assigned is in doubt.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from sas_lineage.parser import patterns
from sas_lineage.parser.extractors.file_reader import input_names
from sas_lineage.parser.extractors.var_lists import expand_ranges, listed
from sas_lineage.translator.data_step_parse import columns_read
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.sas_sql_text import (
    SPECIAL_LISTS,
    expand_table_ranges,
)

Origin = tuple[tuple[str, str], str]
MANY_TABLES = (
    "the column may come from more than one input table; no source is "
    "claimed for it"
)

# a `%if` that was not worked out, as it stands in the step's text
MACRO_IF = re.compile(r"(?:%if\b.*?%then|%else)\b\s*(.*)$", re.I | re.S)
MACRO_END = re.compile(r"%end\b\s*", re.I)
IF_WORDS = re.compile(r"%if\b[^;]*?%then\b|%(?:else|do(?=\s*;)|end)\b", re.I)
UNDECIDED = "a %if that is not worked out may change it"
# the statements its branches may hold: none changes the table's shape
ASSIGNS = re.compile(
    r"(?:(?:if\b.*?\bthen|else)\s+)?(?:do|[a-z_]\w*\s*[=+].*)$|end$|$",
    re.I | re.S,
)

READS = re.compile(r"\b(?:set|merge|update)\s+(.*)$", re.I | re.S)
NEVER_READ = re.compile(
    r"if\s+\(?\s*0\s*\)?\s+then\s+set\s+(.*)$", re.I | re.S
)
KNOWN = {
    "by", "length", "format", "informat", "label", "attrib", "run",
    "where", "delete", "drop", "keep", "rename", "retain",
}  # fmt: skip
STRING = re.compile(r"('[^']*'|\"[^\"]*\")(n\b)?", re.I)
NOT_FOLLOWED = re.compile(
    r"(?:datalines|cards|array|call)\b|lines4?\s*;?\s*$", re.I
)
# a list runs to the next option: it may hold `a:` or `a -- c`
LISTS = re.compile(
    r"\b(keep|drop)\s*=\s*(.*?)(?=\s+\w+\s*=|\s*\)?\s*$)", re.I | re.S
)
# the pairs in brackets, or one pair with no brackets of its own
RENAME = re.compile(r"\brename\s*=\s*(?:\(([^)]*)\)|(\w+\s*=\s*\w+))", re.I)
FLAG = re.compile(r"\bin\s*=\s*(\w+)", re.I)
# the key under which the fields of a file read stand as its sources
FILE = ("file", "")
# options of `set` that name a variable SAS fills with no column's value
SET_FILLS = re.compile(r"\b(?:end|nobs|indsname|curobs)\s*=\s*(\w+)", re.I)
IF_THEN = re.compile(r"if\b\s*(.*?)\s*\bthen\b\s*(.*)$", re.I | re.S)
ELSE = re.compile(r"else\b\s*(.*)$", re.I | re.S)
SUM = re.compile(r"([A-Za-z_]\w*)\s*\+\s*(.*)$", re.S)
ASSIGNED = re.compile(r"([A-Za-z_]\w*)\s*=\s*(.*)$", re.S)
CARRIES = re.compile(r"\b(?:lag|dif)\d*\s*\(", re.I)
EDGE_FLAG = re.compile(r"\b(?:first|last)\s*\.\s*(?=[A-Za-z_])", re.I)
# names a step makes for itself, no column of an input: a flag or counter
# of a `set`, an array, a loop's index
OWN_NAMES = re.compile(
    r"\b(?:in|end|nobs|point|curobs|indsname)\s*=\s*(\w+)"
    r"|^array\s+(\w+)|\bdo\s+(\w+)\s*=",
    re.I,
)
CARRIED = (
    "its value is kept from row to row, and what it comes from cannot be "
    "read whole"
)
ELEMENT = "which array element it reads is not followed"
ARRAY = re.compile(r"^array\s+(\w+)", re.I)
BY_WORDS = {"descending", "notsorted", "groupformat"}


def _held(names: list[str], name: str) -> bool | None:
    """Whether a list holds the name, or None if unsaid.

    Args:
        names: The words of a keep or drop list.
        name: The column name to look for.

    Returns:
        True or False where the list says, None where the code alone does not
        say.
    """
    return listed(" ".join(names), name)


def _plain(name: str) -> bool:
    """Whether a list word names one column.

    Args:
        name: A word of a keep or drop list.

    Returns:
        True if the word is the name of one column and not a special list word.
    """
    return bool(re.fullmatch(r"\w+", name)) and name not in SPECIAL_LISTS


def data_options(head: str) -> str | None:
    """Options of the one table a DATA statement names.

    None when the statement is not a DATA statement that names one table.

    Args:
        head: The first statement of a step, as text.

    Returns:
        The text between the table's parentheses, or an empty string when it
        has none; None when the statement names no single table.
    """
    one = re.match(r"data\s+[\w.]+\s*(\(.*\))?$", head.strip(), re.I | re.S)
    return None if one is None else one[1] or ""


_TABLE = re.compile(r"\s*([\w.]+)(\s*\((?:[^()]|\([^()]*\))*\))?")
# `output` where a statement starts, with the tables it names
_OUTPUT = re.compile(
    r"((?:^|\bthen|\belse|\botherwise|\))\s*)output((?:\s+[\w.]+)*)\s*$",
    re.I,
)


def for_one_table(
    statements: list[str], output: tuple[str, str]
) -> list[str] | None:
    """The step as if it wrote only the one table.

    A step that writes several tables is read as one that writes only the
    output table. An output of another table does nothing here.

    Args:
        statements: The statements of a DATA step, the first being its DATA
            statement.
        output: The library and name of the table being read, in lower case.

    Returns:
        The statements rewritten for that one table, or None where the DATA
        statement is not a list of tables or no row is written to this one.
    """
    found = re.match(r"data\b", statements[0], re.I)
    if not found:
        return None
    head, at = statements[0].rstrip(), found.end()
    tables = []
    while at < len(head) and (one := _TABLE.match(head, at)):
        tables.append((_table(one[1].lower())[0], one.group().strip()))
        at = one.end()
    if at < len(head):
        return None
    if len(tables) < 2:
        return statements
    mine = [text for key, text in tables if key == output]
    if len(mine) != 1:
        return None
    rest, named, written = [], False, False
    for statement in statements[1:]:
        if found := _OUTPUT.search(statement):
            names = [_table(n.lower())[0] for n in found[2].split()]
            here = not names or output in names
            named, written = True, written or here
            # `format` of nothing is a statement that does nothing
            word = "output" if here else "format"
            statement = statement[: found.start()] + found[1] + word
        rest.append(statement)
    if named and not written:
        return None
    return [f"data {mine[0]}", *rest]


def list_words(statements: list[str], word: str) -> list[str]:
    """The words of a step's keep or drop statements.

    Numbered ranges are written out in full before the words are split.

    Args:
        statements: The statements of a DATA step.
        word: Either keep or drop.

    Returns:
        The lower-case words of the matching statements, in order.
    """
    return [
        name
        for s in statements
        if s.split(None, 1)[:1] and s.split(None, 1)[0].lower() == word
        for name in expand_ranges(s[len(word) :]).lower().split()
    ]


def writes_column(
    name: str,
    shown: str,
    keeps: list[str],
    drops: list[str],
    options: dict[str, list[str]],
) -> bool | None:
    """Whether a column stays in the table a step writes.

    The step's statements hold the column under its name, and the DATA
    statement options hold it under the shown name, after renames.

    Args:
        name: The column name as the step's code holds it.
        shown: The column name as the DATA statement shows it, after renames.
        keeps: The words of the step's keep statements.
        drops: The words of the step's drop statements.
        options: The keep and drop lists of the DATA statement, keyed by
            option.

    Returns:
        True if the column is written, False if it is not, and None where the
        code alone does not say.
    """
    keep = options.get("keep")
    answers = [
        True if keep is None else _held(keep, shown),
        _held(keeps, name) if keeps else True,
    ]
    for dropped in (
        _held(drops, name),
        _held(options.get("drop", []), shown),
    ):
        answers.append(None if dropped is None else not dropped)
    if False in answers:
        return False
    return None if None in answers else True


def kept_names(text: str) -> list[str] | None:
    """Columns a step's own lists keep, by name.

    None when the lists do not give the columns by name, or when a rename
    statement is present.

    Args:
        text: The full text of a DATA step.

    Returns:
        The kept column names in lower case, or None when they are not all
        named.
    """
    head, *rest = [s.strip() for s in STRING.sub("''", text).split(";")]
    options = data_options(head)
    if options is None or any(re.match(r"rename\b", s, re.I) for s in rest):
        return None
    lists, renames, _ = dataset_lists(options)
    kept = lists.get("keep") or list_words(rest, "keep")
    if renames or not kept or not all(map(_plain, kept)):
        return None
    return kept


def dataset_lists(text: str) -> tuple[dict, dict[str, str], list[str]]:
    """Keep and drop lists, renames and in= flags of options.

    Args:
        text: The dataset options written between parentheses.

    Returns:
        A tuple of the keep and drop lists keyed by option, a map of new name
        to old name, and the in= flag names, all in lower case.
    """
    renames: dict[str, str] = {}
    for body, bare in RENAME.findall(text):
        for old, new in re.findall(r"(\w+)\s*=\s*(\w+)", body or bare):
            renames[new.lower()] = old.lower()
    plain = RENAME.sub(" ", text)
    lists = {
        k.lower(): v.lower().split()
        for k, v in LISTS.findall(plain.strip("() "))
    }
    return lists, renames, [f.lower() for f in FLAG.findall(plain)]


@dataclass
class Trace:
    """Output columns, each with the input columns it came from.

    A column in `loose` may have other sources. The reasons why follow.
    """

    output: tuple[str, str]
    columns: dict[str, set[Origin]] = field(default_factory=dict)
    loose: dict[str, set[str]] = field(default_factory=dict)
    whole: bool = False  # no column of the table is missing from `columns`
    inputs: list[tuple[str, str]] = field(default_factory=list)
    # output columns no statement sets, whose input is not known: the name
    # each has on the inputs
    passed: dict[str, str] = field(default_factory=dict)


def names_read(statements: list[Any]) -> list[str]:
    """Names a DATA or PROC SORT step reads from rows.

    For a DATA step these are the names in its by statements and expressions.
    For a PROC SORT they are its by names. Any other step reads none.

    Args:
        statements: The statements of one step, each with its keyword and text.

    Returns:
        The distinct names the step reads from its rows, leaving out names the
        step itself creates.
    """
    if not statements:
        return []
    if statements[0].keyword != "data":
        if not re.match(r"proc\s+sort\b", statements[0].text.strip(), re.I):
            return []
        statements = [s for s in statements if s.keyword == "by"]
    found: list[str] = []
    own: set[str] = set()
    for statement in statements:
        text = statement.text.strip().rstrip(";").strip()
        own.update(
            n.lower() for names in OWN_NAMES.findall(text) for n in names
        )
        if statement.keyword == "by":
            words = re.sub(r"/\*.*?\*/", " ", text, flags=re.S).split()[1:]
            found += [n for n in words if n.lower() not in BY_WORDS]
            continue
        for expression in _expressions(text):
            try:
                found += columns_read(expression)[0]
            except Refused:
                continue
    return [n for n in dict.fromkeys(found) if n.lower() not in own]


def _expressions(text: str) -> Iterator[str]:
    """Expressions of one statement: a test and assignments.

    Args:
        text: The text of one statement.

    Yields:
        Each expression in order: first a test, then the value assigned.
    """
    test = re.match(
        r"(?:else\s+)?if\b(.*?)(?:\bthen\b(.*))?$", text, re.I | re.S
    )
    if test:
        yield test.group(1)
        yield from _expressions((test.group(2) or "").strip())
        return
    text = re.sub(r"^else\b", "", text, flags=re.I).strip()
    assigned = re.match(r"[A-Za-z_]\w*\s*[=+](.*)$", text, re.S)
    if assigned:
        yield assigned.group(1)


# What a `set` or `merge` fills for the step's own use: SAS writes none. An
# `in=` flag is read with the data set's options, where a `where=` is no flag.
_OWN_FILLS = re.compile(
    r"\b(?:end|point|nobs|indsname|curobs)\s*=\s*(\w+)", re.I
)
_READS = ("set", "merge", "update", "modify")


def never_written(statements: list[str]) -> tuple[set[str], set[str]]:
    """Names a step holds that SAS writes to no table.

    These are the names its input options fill, and the names only a retain
    with no first value declares. The second group may still be columns of an
    input.

    Args:
        statements: The statements of a DATA step.

    Returns:
        A tuple of the lower-case names that input options fill, and the
        lower-case names that only a retain declares.
    """
    words = [(s.split(None, 1) or [""])[0].lower() for s in statements]
    filled = {
        name.lower()
        for word, s in zip(words, statements)
        if word in _READS
        for name in _OWN_FILLS.findall(s)
    }
    declared = {
        name.lower()
        for word, s in zip(words, statements)
        # a digit of its own is a value, one in a name is not
        if word == "retain" and not re.search(r"\b\d|['\"(]", s)
        for name in re.findall(r"[A-Za-z_]\w*", s)[1:]
    }
    others = " ".join(
        s
        for word, s in zip(words, statements)
        if word not in ("retain", "keep", "drop")
    ).lower()
    used = set(re.findall(r"[a-z_]\w*", others))
    return filled, declared - used


def _retained(text: str) -> list[str]:
    """Variables a retain statement names.

    Initial values are left out, including each literal with its suffix.

    Args:
        text: The text of a retain statement.

    Returns:
        The lower-case variable names the retain statement declares.
    """
    # the initial values go, each literal with its suffix: `''d` is a date
    names = re.sub(r"\(.*?\)|''[a-z]*", " ", text, flags=re.I)
    return [
        n.lower()
        for n in re.findall(r"(?<![\w.])[A-Za-z_]\w*", expand_ranges(names))
    ]


def _table(word: str) -> tuple[tuple[str, str], str]:
    """Splits a table word into its key and options.

    A table with no library is taken to be in WORK.

    Args:
        word: A table name, optionally with a library and options in
            parentheses.

    Returns:
        A tuple of the (library, name) key in lower case, and the options text.
    """
    head, _, options = word.partition("(")
    library, _, name = head.rpartition(".")
    return (library.lower() or "work", name.lower()), options.rstrip(")")


def _keys(text: str) -> list[tuple[str, str]]:
    """Keys of the tables an input text names.

    Args:
        text: Input table names, each with its options.

    Returns:
        The (library, name) key of each input table, in order.
    """
    return [s["key"] for s in _inputs(text, lambda _: None) or ()]


def _inputs(
    text: str, known: Callable[[tuple[str, str]], list[str] | None]
) -> list[dict] | None:
    """Input tables in text, with the columns each reads.

    None is returned when a word is followed by an equals sign, since the text
    is then not a plain list of inputs.

    Args:
        text: Input table names, each with its options.
        known: Gives the known columns of a table key, or None when they are
            not known.

    Returns:
        One dict per input table holding its key, columns, renames and in=
        flags, or None when the text is not a plain list of inputs.
    """
    found = []
    text = expand_table_ranges(text)
    for m in re.finditer(rf"([\w.]+)\s*({patterns.BRACKETS})?", text):
        word = m.group(1)
        if "=" in text[m.start() : m.start() + len(word) + 1]:
            return None
        key, _ = _table(word)
        lists, renames, flags = dataset_lists(m.group(2) or "")
        keep, drop = lists.get("keep"), lists.get("drop")
        columns = known(key)
        columns = [c.lower() for c in columns] if columns else None
        doubtful = False
        if keep is not None and all(map(_plain, keep)):
            held = {c: _held(drop or [], c) for c in keep}
            columns = [c for c in keep if held[c] is False]
            doubtful = None in held.values()
        elif columns is not None and (keep is not None or drop is not None):
            chosen, wanted = (
                (keep, True) if keep is not None else (drop, False)
            )
            held = {c: _held(chosen, c) for c in columns}
            columns = [c for c in columns if held[c] is wanted]
            doubtful = None in held.values()
        # `keep=` and `drop=` name the columns as the table has them
        new_names = {old: new for new, old in renames.items()}
        if columns is not None:
            columns = [new_names.get(c, c) for c in columns]
        found.append(
            {
                "key": key,
                "dropped": drop or [],
                "columns": columns,
                "doubtful": doubtful,
                "renames": renames,
                "flags": re.findall(
                    r"\bin\s*=\s*(\w+)", m.group(2) or "", re.I
                ),
            }
        )
    return found


def without_ifs(block: str) -> str | None:
    """The block without its %if words and tests.

    None when the block has no %if. What is left says whether it holds other
    macro code.

    Args:
        block: The macro code text to strip.

    Returns:
        The text with its %if words and tests removed, or None when it has no
        %if.
    """
    if not re.search(r"%if\b", block, re.I):
        return None
    return IF_WORDS.sub(" ", block)


@dataclass
class _If:
    """An `if` with its `else if`s as one: each arm a test and what runs."""

    arms: list[tuple[str, list]]
    other: list


@dataclass
class _Unsure:
    """What stands under a `%if` that was not worked out."""

    nodes: list


class _Unfollowed(Exception):
    """Raised when a step's code cannot be followed."""

    pass


def _blocks(statements: list[str]) -> list:
    """Statements as a tree of blocks and branches.

    A do block is a list, an if then holds its branches, and a %if holds what
    it may or may not run.

    Args:
        statements: The statements of a step, in code order.

    Returns:
        The tree of nodes: plain statement strings, lists for do blocks, and
        branch nodes.

    Raises:
        _Unfollowed: When the statements cannot be followed as a tree.
    """
    rest = list(reversed(statements))

    def one(text: str, unsure: bool) -> _If | _Unsure | list | str:
        """Parses one statement or macro %if into a node.

        A statement the trace cannot follow stops the parse, so a partial trace
        is never passed off as a whole one.

        Args:
            text: one statement or macro text, without its semicolon
            unsure: whether the text sits under a macro %if, so its effect is
                uncertain

        Returns:
            an IF node or an unsure node for a macro %if, a list for a do
            block, or the text itself

        Raises:
            _Unfollowed: the text is a statement the trace cannot follow
        """
        if macro := MACRO_IF.match(text):
            return under_if(macro[1])
        # macro code inside a statement would be read as SAS names
        if patterns.MACRO_CODE.search(text):
            raise _Unfollowed
        if unsure and not ASSIGNS.match(text):
            raise _Unfollowed
        if test := IF_THEN.match(text):
            node = _If([(test[1], [one(test[2].strip(), unsure)])], [])
            while rest and (last := ELSE.match(rest[-1])):
                rest.pop()
                if not (test := IF_THEN.match(last[1].strip())):
                    node.other = [one(last[1].strip(), unsure)]
                    break
                node.arms.append((test[1], [one(test[2].strip(), unsure)]))
            return node
        word = text.split(None, 1)[0].lower() if text else ""
        if word == "do" and text.lower() == "do":
            return block("end", unsure)
        # `do i = ...`, or an `end` or `else` that closes nothing
        assigned = re.match(r"end\s*=", text, re.I)
        if word in ("do", "end", "else") and not assigned:
            raise _Unfollowed
        return text

    def under_if(body: str) -> _Unsure:
        """Parses the body of a macro %if into an unsure node.

        Args:
            body: text after the macro %if, such as %do or one statement

        Returns:
            an unsure node holding the parsed body

        Raises:
            _Unfollowed: the body is a bare do, which would leave half a block
                under the %if
        """
        if body.lower() == "%do":
            return _Unsure(block("%end", True))
        # a `do` alone would leave half of a block under the `%if`
        if body.split()[-1:] and body.split()[-1].lower() == "do":
            raise _Unfollowed
        return _Unsure([one(body, True)])

    def block(closer: str | None, unsure: bool) -> list:
        """Parses statements up to the closing end or %end.

        Args:
            closer: the word that closes the block, or None for the top level
            unsure: whether the statements sit under a macro %if

        Returns:
            the parsed nodes of the block, in order

        Raises:
            _Unfollowed: the closing word is never found
        """
        nodes = []
        while rest:
            text = rest.pop()
            if closer == "%end" and (end := MACRO_END.match(text)):
                if text[end.end() :]:
                    rest.append(text[end.end() :])
                return nodes
            if closer == "end" and text.lower() == "end":
                return nodes
            nodes.append(one(text, unsure))
        if closer:
            raise _Unfollowed
        return nodes

    return block(None, False)


def _leaves(nodes: list) -> Iterator[str]:
    """Each statement in a tree, in order, flattened.

    Args:
        nodes: A tree from _blocks, or part of one.

    Yields:
        Each statement text in order, with the contents of branches included.
    """
    for node in nodes:
        if isinstance(node, str):
            yield node
        elif isinstance(node, list):
            yield from _leaves(node)
        elif isinstance(node, _Unsure):
            yield from _leaves(node.nodes)
        else:
            for _, then in node.arms:
                yield from _leaves(then)
            yield from _leaves(node.other)


def _set_in_every_block(nodes: list) -> dict[int, set[str]]:
    """Names each block sets before every output.

    For each block, where every output stands in its own top-level if then do,
    this gives the names the block sets before its output and that nothing
    reads earlier. The tests of those blocks choose no value of them.

    Args:
        nodes: The top-level nodes of a tree from _blocks.

    Returns:
        A dict keyed by block id giving the names each block sets, or an empty
        dict when the shape does not hold.
    """
    blocks = {}
    for node in nodes:
        if isinstance(node, _If) and len(node.arms) == 1 and not node.other:
            then = node.arms[0][1]
            if len(then) == 1 and isinstance(then[0], list):
                if "output" in map(_word, then[0]):
                    blocks[id(node)] = then[0]
    leaves = list(_leaves(nodes))
    written = sum(_word(s) == "output" for s in leaves)
    inside = [s for then in blocks.values() for s in then]
    if written < 2 or written != list(map(_word, inside)).count("output"):
        return {}
    jumps = {"return", "continue", "leave", "stop"}
    if any(_word(s) in jumps or CARRIES.search(str(s)) for s in leaves):
        return {}
    names: set[str] | None = None
    for then in blocks.values():
        first = list(map(_word, then)).index("output")
        here = {
            m[1].lower()
            for s in then[:first]
            if isinstance(s, str) and (m := ASSIGNED.match(s))
        }
        names = here if names is None else names & here
    ids = {id(s) for s in inside}
    for s in [*(s for s in leaves if id(s) not in ids), *_tests(nodes)]:
        names -= _words_read(s)
    for then in blocks.values():
        unset = set(names)
        for s in then:
            texts = [*_leaves([s]), *_tests([s])]
            names -= unset & set().union(*map(_words_read, texts))
            if isinstance(s, str) and (m := ASSIGNED.match(s)):
                unset.discard(m[1].lower())
    return dict.fromkeys(blocks, names)


def _word(node: object) -> str:
    """The first word of a string, lowercased; empty if none.

    Args:
        node: text to take the first word from; any other value gives no word

    Returns:
        the first word in lower case, or an empty string
    """
    words = node.lower().split()[:1] if isinstance(node, str) else []
    return words[0] if words else ""


def _words_read(text: str) -> set[str]:
    """The names a statement or a test may read.

    The name an assignment sets is not read, so only its expression counts.
    Keyword statements such as keep or drop read no names.

    Args:
        text: one statement or test, as SAS text

    Returns:
        the lower-case names found in the text, as a set
    """
    if m := SUM.match(text) or ASSIGNED.match(text):
        text = m[2]
    elif _word(text) in ("keep", "drop", "set", "output", "length", "format"):
        return set()
    return set(re.findall(r"[a-z_]\w*", text.lower()))


def _tests(nodes: list) -> Iterator[str]:
    """Yields every test expression in a list of nodes.

    Walks nested lists, unsure blocks and IF nodes, so each test is seen
    wherever it sits in the step.

    Args:
        nodes: parsed nodes to search for tests

    Yields:
        each IF test expression, as text, in the order it is met
    """
    for node in nodes:
        if isinstance(node, list):
            yield from _tests(node)
        elif isinstance(node, _Unsure):
            yield from _tests(node.nodes)
        elif isinstance(node, _If):
            for test, then in node.arms:
                yield test
                yield from _tests(then)
            yield from _tests(node.other)


@dataclass
class _State:
    """What each variable set so far in the row came from."""

    assigned: dict[str, set[Origin]] = field(default_factory=dict)
    loose: dict[str, set[str]] = field(default_factory=dict)
    set_here: set[str] = field(default_factory=set)
    # the row as it stood at each `output`
    written: list[_State] = field(default_factory=list)

    def copy(self) -> _State:
        """Returns a copy of this state with its own dicts.

        A branch can change its own state without changing the state it started
        from.

        Returns:
            a new state holding copies of the assigned and loose maps
        """
        return _State(dict(self.assigned), dict(self.loose))


def trace_data_step(
    text: str,
    output: tuple[str, str],
    known: Callable[[tuple[str, str]], list[str] | None],
    asked: frozenset[str] = frozenset(),
) -> Trace | None:
    """Traces where a DATA step's output columns come from.

    For a step that reads a file, known(FILE) gives the variables of its table
    in the order SAS lists them, and its sources are under FILE. Returns None
    when a statement is not one the trace follows.

    Args:
        text: source text of the DATA step, including its statements
        output: the table the step writes, as a library and member name pair
        known: gives the variable list of a table, or None when it is not known
        asked: columns that later steps read from the output table

    Returns:
        the trace of the step, or None when a statement is not one the trace
        follows
    """
    masked = STRING.sub(lambda m: m.group() if m.group(2) else "''", text)
    statements = [s.strip() for s in masked.split(";")]
    statements = [s for s in statements if s]
    statements = for_one_table(statements, output)
    if statements is None:
        return None
    head = statements[0]
    text_of_options = data_options(head)
    if text_of_options is None:
        return None
    options, out_names_of, _ = dataset_lists(text_of_options)
    fields = known(FILE)
    inputs: list[dict] = []
    merge = False
    order: list[str] = []
    referenced: list[str] = []
    drops: list[str] = []
    keeps: list[str] = []
    renames: dict[str, str] = {}
    by: list[str] = []
    declared: list[str] = []
    own: set[str] = set()
    state = _State()
    # the step is followed until nothing changes, and SQL parsing is slow
    read = cache(columns_read)
    try:
        nodes = _blocks(statements[1:])
    except _Unfollowed:
        return None
    arrays = [m[1] for m in map(ARRAY.match, statements) if m]
    named = "|".join(map(re.escape, arrays))
    element = re.compile(rf"\b(?:{named})\s*[{{\[(]", re.I) if arrays else None

    # tables only `if 0 then set` names: they give columns, and no value
    never = [m[1] for m in map(NEVER_READ.match, statements) if m]
    others = [m[1] for m in map(READS.search, statements) if m]
    silent = {k for s in never for k in _keys(s)}
    silent -= {k for s in others if s not in never for k in _keys(s)}

    def owner(col: str) -> list[tuple[str, str]] | None:
        """Finds which input tables give a column, or None if unsure.

        Args:
            col: column name to trace

        Returns:
            the keys of the input tables that give col, an empty list when none
            does, or None when not certain
        """
        unread = [s for s in inputs if s["key"] in silent]
        if not unread:
            return owner_among(inputs, col)
        giving = [s for s in inputs if s["key"] not in silent]
        if any(
            col in s["renames"] or s["columns"] and col in s["columns"]
            for s in giving
        ):
            return owner_among(giving, col)
        if all(s["columns"] is not None for s in giving):
            return []
        if any(
            s["columns"] is None or col in s["columns"] or s["doubtful"]
            for s in unread
        ):
            return None
        return owner_among(giving, col)

    def owner_among(
        inputs: list[dict], col: str
    ) -> list[tuple[str, str]] | None:
        """Finds which of the given inputs give a column.

        Args:
            inputs: input tables to search, as parsed sources
            col: column name to find

        Returns:
            the keys of the inputs that give col, an empty list when none needs
            one, or None when unsure
        """
        for source in inputs:
            for new, old in source["renames"].items():
                if new == col:
                    return [source["key"]]
        if col in by and merge:
            return [s["key"] for s in inputs]
        have = [s for s in inputs if s["columns"] and col in s["columns"]]
        if have:
            if merge and col not in by and len(have) > 1:
                return None
            return [s["key"] for s in have]
        if col not in by and all(
            s["columns"] is not None and not s["doubtful"] for s in inputs
        ):
            return []
        if len(inputs) == 1:
            return [inputs[0]["key"]]
        unknown = [s for s in inputs if s["columns"] is None]
        if col in by:
            return [s["key"] for s in inputs]
        if len(unknown) == 1:
            return [unknown[0]["key"]]
        return None

    def held_by_input(col: str) -> bool:
        """Tells whether an input holds a column by rename or list.

        Args:
            col: column name to look for

        Returns:
            True when an input renames to col or lists it, False otherwise
        """
        return any(
            col in s["renames"] or s["columns"] and col in s["columns"]
            for s in inputs
        )

    def origin(col: str) -> tuple[set[Origin], set[str]]:
        # a file step has no table behind a name no statement has set
        """Gives the table columns a name traces back to.

        A file step has no table behind a name no statement sets, so none is
        given for it.

        Args:
            col: column name to trace back

        Returns:
            the origins of col as (input key, old name) pairs, and a set of
            doubts that holds MANY_TABLES when unsure
        """
        if col in own or fields is not None:
            return set(), set()
        for source in inputs:
            if col in source["flags"]:
                return set(), set()
        old = col
        for source in inputs:
            old = source["renames"].get(col, old)
        referenced.append(col)
        keys = owner(col)
        if keys is None:
            return set(), {MANY_TABLES}
        return {(k, old) for k in keys}, set()

    def value(of: _State, name: str) -> tuple[set[Origin], set[str]]:
        """Gives the origins of a name as of one state.

        Args:
            of: state to read the name from
            name: variable name to look up

        Returns:
            the origins and doubts the state holds for name, or those of its
            input when the state has not set it
        """
        if name in of.assigned:
            return of.assigned[name], of.loose.get(name, set())
        return origin(name)

    def deps(expr: str) -> tuple[set[Origin], set[str]]:
        """Gives the origins and doubts of an expression's inputs.

        A name the expression reads is looked up in the current state. A column
        of an input that a retain could change is doubtful.

        Args:
            expr: SAS expression text to read

        Returns:
            the origins the expression takes its value from, and a set of
            reasons it may be wrong
        """
        got: set[Origin] = set()
        doubtful: set[str] = set()
        # `first.k` and `last.k` count as k
        expr = EDGE_FLAG.sub("", expr)
        if element and element.search(expr):
            return got, {ELEMENT}
        try:
            names, doubt = read(expr)
        except Refused as why:
            names, doubt = [], str(why)
        if doubt:
            doubtful.add(f"it is not certain what it reads: {doubt}")
        for name in names:
            # it may be a column of an input, which no `retain` changes
            if name in unset and any(s["columns"] is None for s in inputs):
                doubtful.add(CARRIED)
            found, bad = value(state, name)
            got |= found
            doubtful |= bad
        return got, doubtful

    def assign(name: str, got: set[Origin], doubtful: set[str]) -> None:
        """Records a name's origins and doubts in the current state.

        Args:
            name: variable name being set
            got: origins the name takes its value from
            doubtful: reasons the origins may be wrong
        """
        if name not in order:
            order.append(name)
        state.assigned[name] = got
        state.loose[name] = doubtful
        state.set_here.add(name)

    def branches(node: _If) -> bool:
        """Walks each arm of an IF and merges what each sets.

        A variable takes the origins of the tests passed on the way to its arm.
        An arm that only outputs decides the rows, not the values.

        Args:
            node: IF node to walk

        Returns:
            True when every arm was followed, False otherwise
        """
        nonlocal state
        before = state
        ran: list[_State] = []
        # what each variable takes from the tests passed on the way to it
        chosen: dict[str, tuple[set[Origin], set[str]]] = {}
        got: set[Origin] = set()
        doubtful: set[str] = set()

        def run(branch: list) -> bool:
            """Runs one arm of an IF, recording what its tests chose.

            A branch that fails to walk is dropped, so its state is never kept.
            When an arm's only action is an output, the tests choose which rows
            are written, not their values.

            Args:
                branch: The statements that make up one arm of the conditional.

            Returns:
                True if the arm walked without failing, False otherwise.
            """
            nonlocal state
            state = before.copy()
            if not walk(branch):
                return False
            ran.append(state)
            for name in state.set_here:
                sources, why = chosen.get(name, (set(), set()))
                chosen[name] = sources | got, why | doubtful
            # The tests also chose what an `output` in the arm wrote. Of an
            # only `output` they chose the rows, and no value.
            for row in state.written:
                free = apart.get(id(node), set())
                for name in set() if one_output else row.set_here - free:
                    row.assigned[name] = row.assigned[name] | got
                    row.loose[name] = row.loose[name] | doubtful
                row.set_here |= before.set_here
                before.written.append(row)
            return True

        for test, then in node.arms:
            # `delete` chooses the rows, and no value
            if then == ["delete"]:
                continue
            state = before
            sources, why = deps(test)
            got, doubtful = got | sources, doubtful | why
            if not run(then):
                return False
        # a row that reaches an `else delete` keeps no value
        if node.other != ["delete"] and not run(node.other):
            return False
        state = before
        # only what an arm set: a walk over every variable, at every `if`,
        # would grow with the cube of a long step
        for name, (sources, why) in chosen.items():
            for of in ran:
                held, bad = value(of, name)
                sources, why = sources | held, why | bad
            assign(name, sources, why)
        return True

    def may_assign(node: _Unsure) -> bool:
        """Records names an unsure macro block may set as undecided.

        Args:
            node: unsure block whose statements may run

        Returns:
            always True, since the block is handled rather than refused
        """
        for text in _leaves(node.nodes):
            if m := SUM.match(text) or ASSIGNED.match(text):
                assign(m[1].lower(), set(), {UNDECIDED})
        return True

    def walk(nodes: list) -> bool:
        """Walks parsed nodes, recording what each statement sets.

        Args:
            nodes: parsed nodes to walk, in order

        Returns:
            True when every node was followed, False when one was not
        """
        for node in nodes:
            if isinstance(node, _If):
                ok = branches(node)
            elif isinstance(node, list):
                ok = walk(node)
            elif isinstance(node, _Unsure):
                ok = may_assign(node)
            else:
                ok = not NOT_FOLLOWED.match(node) and statement(node)
            if not ok:
                return False
        return True

    def statement(s: str) -> bool:
        """Applies one SAS statement to the trace state.

        Args:
            s: one statement, without its semicolon

        Returns:
            True when the statement was followed, False when the trace does not
            follow it
        """
        nonlocal merge, inputs, by
        word = s.split(None, 1)[0].lower() if s else ""
        rest = s[len(word) :].strip()
        if word in ("set", "merge", "update"):
            own.update(n.lower() for n in SET_FILLS.findall(rest))
            found = _inputs(SET_FILLS.sub(" ", rest), known)
            if found is None or fields is not None:
                return False
            inputs += found
            merge = merge or word != "set"
            return True
        if word in ("infile", "input"):
            if fields is None:
                return False
            if word == "input":
                for name in input_names(rest):
                    name = name.lower()
                    assign(name, {(FILE, name.upper())}, set())
            return True
        if word == "by":
            by += (
                re.sub(r"\bdescending\b|\bnotsorted\b", " ", rest, flags=re.I)
                .lower()
                .split()
            )
            return True
        if word == "length":
            declared.extend(
                re.findall(r"(?<![\w$.])[a-z_]\w*(?![\w.])", rest.lower())
            )
            return True
        if word == "retain":
            order.extend(n for n in _retained(rest) if n in retained)
            return True
        if word in ("keep", "drop"):
            (keeps if word == "keep" else drops).extend(
                expand_ranges(rest).lower().split()
            )
            return True
        if word == "rename":
            renames.update(
                {
                    o.lower(): n.lower()
                    for o, n in re.findall(r"(\w+)\s*=\s*(\w+)", rest)
                }
            )
            return True
        if word == "output":
            state.written.append(
                _State(
                    dict(state.assigned),
                    dict(state.loose),
                    set(state.set_here),
                )
            )
            return True
        if word in KNOWN or re.match(r"if\b", s, re.I):
            return True
        if m := SUM.match(s):
            name = m[1].lower()
            got, doubtful = deps(m[2])
            before, bad = value(state, name)
            assign(name, got | before, doubtful | bad)
            return True
        m = ASSIGNED.match(s)
        if m and not s.lower().startswith("length"):
            assign(m[1].lower(), *deps(m[2]))
            return True
        return False

    # The inputs are read first: what a `retain` or a sum statement keeps
    # from row to row is told apart from a column of an input.
    for s in _leaves(nodes):
        if s.split(None, 1)[:1] and s.split(None, 1)[0].lower() in (
            "set",
            "merge",
            "update",
            "by",
        ):
            if not statement(s):
                return None
    if not inputs and fields is None:
        return None
    retained: set[str] = set()
    targets: set[str] = set()
    for s in _leaves(nodes):
        if s.lower().startswith("retain "):
            retained.update(_retained(s[6:]))
        elif m := SUM.match(s):
            retained.add(m[1].lower())
            targets.add(m[1].lower())
        elif m := ASSIGNED.match(s):
            targets.add(m[1].lower())
    # what an earlier row left behind hangs on more than this `output`
    one_output = (
        sum(s.lower().split()[:1] == ["output"] for s in _leaves(nodes)) == 1
        and not (retained or merge)
        and not any(CARRIES.search(s) for s in _leaves(nodes))
    )
    apart = {} if retained or merge else _set_in_every_block(nodes)
    # with a table of unknown columns, a name no statement sets may be one
    # of them: the `retain` then only orders it
    listed = all(s["columns"] is not None for s in inputs)
    ordered = set() if listed else never_written(statements)[1]
    retained = {
        n for n in retained if not held_by_input(n) and n not in ordered
    }
    unset = retained - targets
    seeds = _State({n: set() for n in retained}, {n: set() for n in retained})
    while True:
        inputs, by, merge = [], [], False
        for said in (order, referenced, drops, keeps, declared):
            said.clear()
        state = seeds.copy()
        if not walk(nodes):
            return None
        ends = _State(
            {n: state.assigned[n] | seeds.assigned[n] for n in retained},
            {n: state.loose[n] | seeds.loose[n] for n in retained},
        )
        if ends == seeds:
            break
        seeds = ends

    def said(found: set[Origin], why: set[str]) -> tuple[set, set]:
        # a hop would guess which way the `%if` went
        """Decides what a hop reports and what doubts it keeps.

        Args:
            found: origins a column was found to take
            why: reasons the origins may be wrong

        Returns:
            a pair of origins and doubts to report, with no origins when a
            macro %if is undecided
        """
        if UNDECIDED in why:
            return set(), why
        # with a source, the hop and the flag of the step say enough
        return found, why - ({CARRIED} if found else set())

    trace = Trace(output, inputs=[s["key"] for s in inputs])
    # SAS takes the statements first, then the options of the output:
    # its keep= and drop= name the columns as `rename` has left them.
    keep = options.get("keep")
    before = {new: old for old, new in renames.items()}
    after = {old: new for new, old in out_names_of.items()}
    # a prefix or a range in `keep=` does not say the names by itself
    listed_keep = [before.get(n, n) for n in keep or [] if _plain(n)]
    named = list(keeps) or (
        listed_keep if len(listed_keep) == len(keep or []) else []
    )
    every = not named and fields is None
    if fields is not None:
        named = fields
    elif every:
        for source in inputs:
            named += source["columns"] or []
        named += by + referenced + order
    seen: dict[str, str] = {}
    filled, only_retained = never_written(statements)
    # a list by type or by position may drop a column or not
    doubtful = any(source["doubtful"] for source in inputs)
    for name in named:
        key = name.lower()
        shown = renames.get(name, name)
        # `a:` and `a--c` are lists of names, not expanded here
        if not _plain(name):
            continue
        # for any other step the `keep` statement is what `named` is
        limits = keeps if fields is not None else []
        written = writes_column(key, shown, limits, drops, options)
        if written is None:
            doubtful = True
        if key in filled or (
            key in only_retained
            and all(
                s["columns"] is not None and key not in s["columns"]
                for s in inputs
            )
        ):
            continue
        if written and not any(name in s["flags"] for s in inputs):
            seen[key] = after.get(shown, shown)
    # names only a later step knows: they pass the same lists and renames
    unnamed: set[str] = set()
    for column in sorted(asked if fields is None else ()):
        shown = out_names_of.get(column, column)
        name = before.get(shown, shown)
        renamed_away = (column in after and column not in out_names_of) or (
            shown in renames and shown not in before
        )
        if (
            renamed_away
            or name in seen
            or name in filled
            or name in only_retained
            or any(name in s["flags"] for s in inputs)
            or not writes_column(name, shown, keeps, drops, options)
        ):
            continue
        seen[name] = column
        unnamed.add(name)
    # with an `output` in the step the end of the row writes nothing
    explicit = any(s.lower().split()[:1] == ["output"] for s in _leaves(nodes))
    rows = state.written if explicit else [state]
    for name, shown in seen.items():
        found: set[Origin] = set()
        why: set[str] = set()
        for row in rows:
            sources, doubts = value(row, name)
            found, why = found | sources, why | doubts
        if (
            not silent
            and not found
            and why == {MANY_TABLES}
            and not any(name in row.assigned for row in rows)
        ):
            trace.passed[shown] = name
        if name in unnamed:
            # no column is made up; an input's own drop= and rename= hold
            found = {
                (key, old)
                for key, old in found
                if not any(
                    s["key"] == key
                    and (
                        _held(s["dropped"], old) is not False
                        or name not in s["renames"]
                        and name in s["renames"].values()
                    )
                    for s in inputs
                )
            }
            if not found and MANY_TABLES not in why:
                continue
        trace.columns[shown], why = said(found, why)
        if why:
            trace.loose[shown] = why
    plain = all(map(_plain, named))
    plain = plain and not doubtful
    # a `length` makes a variable that no other statement need name
    trace.whole = plain and (
        not every
        or all(s["columns"] is not None for s in inputs)
        and set(declared) <= set(named)
    )
    return trace
