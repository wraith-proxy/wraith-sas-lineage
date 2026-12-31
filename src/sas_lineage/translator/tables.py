"""Which tables a statement writes and reads, from its tokens alone.

This is what a Stub knows: no query is needed, so an unknown PROC or a
DATA step no reader handles still names its tables. A name with a macro
variable in it cannot be known yet, so it is returned as an `Unknown`.
"""

import re
from collections.abc import Sequence
from typing import NamedTuple

from sas_lineage.translator.sas_sql_text import expand_table_ranges
from sas_lineage.translator.statements import split_blocks
from sas_lineage.translator.steps import Statement, Unknown, library_of
from sas_lineage.translator.tokens import lex

TOKEN = r"((?:[A-Za-z_]|&+\w|%\w)[\w&%.]*)"
TOKEN_RE = re.compile(TOKEN)
KNOWN = re.compile(r"(?:([A-Za-z_]\w*)\.)?([A-Za-z_]\w*)")
MACRO_REF = re.compile(r"&+\w+|%\w+")
OPTIONS = re.compile(r"\([^()]*\)")
# `src.a:` names every table with that prefix, and none by its name
PREFIX_LIST = re.compile(r"[\w&.]+:")
# `end=last_row`: no table's name has a `=` after it
STATEMENT_OPTION = re.compile(r"\b[A-Za-z_]\w*\s*=\s*[^\s;]*")
OUT_OPTION = re.compile(
    r"\b(?:out|outstat|outtable|outest|outmodel|outcorr\w*|outfreq|"
    r"outpct|dupout|uniqueout)\s*=\s*" + TOKEN,
    re.IGNORECASE,
)
DATA_OPTION = re.compile(r"\bdata\s*=\s*" + TOKEN, re.IGNORECASE)
BASE_OPTION = re.compile(r"\bbase\s*=\s*" + TOKEN, re.IGNORECASE)
COMPARE_OPTION = re.compile(r"\bcompare\s*=\s*" + TOKEN, re.IGNORECASE)
ODS_OUTPUT = re.compile(r"^ods\s+output\b(.*)", re.IGNORECASE | re.DOTALL)
# `OneWayFreqs(persist=run)=o`: the brackets name no table
ODS_QUALIFIER = re.compile(r"\(([^()]*)\)(?=\s*=)")
ODS_PAIR = re.compile(r"\w+\s*=\s*" + TOKEN)
CREATE = re.compile(r"\bcreate\s+(?:table|view)\s+" + TOKEN, re.IGNORECASE)
CHANGE = re.compile(
    r"^\s*(?:insert\s+into|delete\s+from|update|alter\s+table)\s+" + TOKEN,
    re.IGNORECASE,
)
PASS_THROUGH = re.compile(
    r"\bconnection\s+to\s+(\w+)\s*\((?:[^()]|\([^()]*\))*\)",
    re.IGNORECASE,
)
FROM = re.compile(
    r"\b(?:from|join)\s+([^;()]*?)"
    r"(?=\b(?:where|group|order|having|union|intersect|except|on|using|"
    r"inner|left|right|full|cross|natural|join|limit|set)\b|[;()]|$)",
    re.IGNORECASE,
)
LISTED = {"set", "merge", "update", "modify"}

Table = tuple[str, str, str]
"""`(library, name, name as written)`, the first two lower case."""


class Scan(NamedTuple):
    """Some statements' tables; a macro-variable name is never guessed.

    Such a name is in `unknown_writes` or `unknown_reads`, with its text as
    written.
    """

    writes: list[Table]
    reads: list[Table]
    unknown_writes: list[Unknown]
    unknown_reads: list[Unknown]


def clean(statement: str) -> str:
    """Strips comments and blanks literals from a statement.

    Literals are emptied so that nothing inside them is taken for a table.

    Args:
        statement: The SAS statement text to clean.

    Returns:
        The statement with comments removed and string and name literals
        emptied.
    """
    pieces = []
    for tok in lex(statement):
        if tok.kind == "WS":
            pieces.append(tok.text)
        elif tok.hidden:
            pieces.append(" ")
        elif tok.kind in {"STRING_LITERAL", "NAME_LITERAL"}:
            pieces.append("''")
        else:
            pieces.append(tok.text)
    return "".join(pieces)


def scan(statements: tuple[Statement, ...]) -> Scan:
    """Lists the tables the statements write and read.

    Each table appears once, in the order it first appears.

    Args:
        statements: The statements to scan, in code order.

    Returns:
        A Scan of the tables written and read, with unknown names kept apart.
    """
    each = scan_each([clean(s.text) for s in statements])
    return Scan(
        *(
            _unique([item for found in each for item in found[i]])
            for i in range(4)
        )
    )


def read_first(statements: Sequence[Statement], library: str) -> list[str]:
    """Lists library tables read before being written.

    A DATA step reads before it writes, so its reads count first.

    Args:
        statements: The statements to scan, in code order.
        library: The library whose tables are listed.

    Returns:
        The names of those tables, in the order they are first read.
    """
    written: set[str] = set()
    found: dict[str, None] = {}
    for block in split_blocks(statements):
        each = scan_each([clean(s.text) for s in block.statements])
        for group in [each] if block.kind == "data" else [[s] for s in each]:
            for one in group:
                for owner, name, _ in one.reads:
                    if owner == library and name not in written:
                        found[name] = None
            written.update(
                name
                for one in group
                for owner, name, _ in one.writes
                if owner == library
            )
    return list(found)


def scan_each(texts: list[str]) -> list[Scan]:
    """Gives the Scan of each statement in turn.

    A statement's meaning depends on the PROC or DATA step it sits in.

    Args:
        texts: The cleaned statement texts, in code order.

    Returns:
        One Scan per text, in the same order as the texts.
    """
    found = []
    proc = ""
    for text in texts:
        words = text.split(None, 2)
        word = words[0].lower() if words else ""
        if word == "proc" and len(words) > 1:
            proc = words[1].lower().rstrip(";")
        elif word in {"run", "quit"}:
            proc = ""
        elif word == "data":
            proc = "data"
            writes = _listed(text)
            found.append(_split(writes, []))
            continue
        found.append(_split(*_statement(text, word, proc)))
    return found


def unbracketed(text: str) -> str:
    """Removes bracketed text, such as data set options.

    Bracketed options such as rename=(out=c) name no table, so they are
    dropped, nested ones too.

    Args:
        text: The text to strip of its bracketed parts.

    Returns:
        The text with every bracketed part replaced by a space.
    """
    count = 1
    while count:
        text, count = OPTIONS.subn(" ", text)
    return text


def _statement(text: str, word: str, proc: str) -> tuple[list, list]:
    """Finds the tables one statement writes and reads.

    Args:
        text: The statement text.
        word: The first word of the statement, lowercased.
        proc: The PROC or DATA step the statement sits in, or an empty string.

    Returns:
        The table names the statement writes, and those it reads, as written.
    """
    if word == "proc":
        text = unbracketed(text)
    writes = OUT_OPTION.findall(text)
    reads = DATA_OPTION.findall(text)
    if (
        word == "proc"
        and proc == "sort"
        and not re.search(r"\bout\s*=", text, re.IGNORECASE)
    ):
        writes += reads
    if word == "proc" and proc == "append":
        writes += BASE_OPTION.findall(text)
    if word == "proc" and proc == "compare":
        reads += BASE_OPTION.findall(text) + COMPARE_OPTION.findall(text)
    ods = ODS_OUTPUT.match(text)
    if ods:
        pairs = unbracketed(ODS_QUALIFIER.sub(" ", ods.group(1)))
        writes += ODS_PAIR.findall(pairs)
    # the `update` of a DATA step is not the one of SQL
    changes = {"create", "insert", "update", "delete", "alter"}
    if proc == "sql" or (proc != "data" and word in changes):
        writes += CREATE.findall(text)
        change = CHANGE.match(text)
        if change:
            writes.append(change.group(1))
        for found in FROM.finditer(PASS_THROUGH.sub(" ", text)):
            reads += _from_list(found.group(1))
    if word in LISTED and proc == "data":
        tables = _listed(text)
        reads += tables
        # `modify` changes its first table in place; `update` only reads
        if word == "modify":
            writes += tables[:1]
    return writes, reads


def _listed(statement: str) -> list[str]:
    """Names the data sets listed after a statement keyword.

    Dataset names in `data a b.c(keep=x) d / view=d` and the like. The options,
    of a data set or of the statement, are no names.

    Args:
        statement: The statement text, starting with its keyword.

    Returns:
        The data set names in order, leaving out _NULL_.
    """
    rest = expand_table_ranges("".join(statement.split(None, 1)[1:]))
    rest = unbracketed(rest)
    rest = STATEMENT_OPTION.sub(" ", rest.split("/", 1)[0])
    rest = PREFIX_LIST.sub(" ", rest)
    return [n for n in TOKEN_RE.findall(rest) if n.lower() != "_null_"]


def _from_list(text: str) -> list[str]:
    """Lists the table of each comma part of a FROM list.

    The tables of `a x, b as y`: the first word of each comma part.

    Args:
        text: The text of a FROM list, after the FROM keyword.

    Returns:
        The first name of each part, leaving out select and lateral.
    """
    found = []
    for part in text.split(","):
        m = TOKEN_RE.match(part.strip())
        if m and m.group(1).lower() not in {"select", "lateral"}:
            found.append(m.group(1))
    return found


def _split(writes: list[str], reads: list[str]) -> Scan:
    """Sorts written and read names into known and unknown.

    Names as written are split into known tables and unknown ones.

    Args:
        writes: The names the statement writes, as written.
        reads: The names the statement reads, as written.

    Returns:
        A Scan holding the known and unknown writes and reads.
    """
    known_w, unknown_w = _sort(writes)
    known_r, unknown_r = _sort(reads)
    return Scan(known_w, known_r, unknown_w, unknown_r)


def _sort(names: list[str]) -> tuple[list[Table], list[Unknown]]:
    """Splits names into known tables and unknown ones.

    Args:
        names: The names as written, from a statement.

    Returns:
        The known tables and the unknown names, each without repeats.
    """
    tables: list[Table] = []
    unknown: list[Unknown] = []
    for name in names:
        known = KNOWN.fullmatch(name)
        macro = MACRO_REF.search(name)
        if known:
            library, table = known.group(1) or "", known.group(2)
            tables.append((library_of(library), table.lower(), table))
        elif macro:
            unknown.append(Unknown(name, macro.group()))
    return _unique(tables), _unique(unknown)


def _unique(items: list) -> list:
    """Drops repeated items, keeping the first of each.

    Args:
        items: The items to deduplicate, in order.

    Returns:
        The distinct items in the order they first appear.
    """
    return list(dict.fromkeys(items))
