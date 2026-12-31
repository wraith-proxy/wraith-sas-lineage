"""One query text for both warehouses.

A tree is printed for DuckDB and for BigQuery. Where the two differ the text
cannot be one, so what differs has to be a macro of the project, which each
warehouse fills in itself: a call of one is written as Jinja, and the types
are dbt's own. What still differs after that is reported, so that it is
flagged and never left to fail on the warehouse that was not run.
"""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.secrets import cut
from sas_lineage.translator.sas_functions import MACRO

if TYPE_CHECKING:
    from sas_lineage.dbt_project.fold import Plan

JINJA_CALL = re.compile(r"\{\{\s*(.*?)\s*\}\}", re.S)
JINJA_OPEN = re.compile(r"\{[{%#]")
COMMENT = re.compile(r"/\*.*?\*/", re.S)
ANY_TEXT = re.compile(r"'(?:[^'\\]|\\.|'')*'")
LITERAL = re.compile(r"'(?:[^']|'')*'")
# `sqlglot` prints a set operation's side in upper case, which a Jinja call
# cannot take, so the macro is written in where the text is printed
BY_NAME_SIDE = "SAS_BY_NAME_SIDE"
TYPE_MACROS = {
    exp.DataType.Type.DOUBLE: "sas_float",
    exp.DataType.Type.FLOAT: "sas_float",
    exp.DataType.Type.TEXT: "sas_string",
    exp.DataType.Type.VARCHAR: "sas_string",
    exp.DataType.Type.INT: "sas_int",
    exp.DataType.Type.BIGINT: "sas_int",
    exp.DataType.Type.TIMESTAMP: "sas_timestamp",
    exp.DataType.Type.DATETIME: "sas_timestamp",
}


def files(plan: Plan) -> dict[str, str]:
    """Return no files, as this part only shapes query text.

    The writer asks every part for its files, and this part has none.

    Args:
        plan: The folded plan, which this part does not need.

    Returns:
        An empty mapping.
    """
    return {}


def _say_open(found: re.Match[str]) -> str:
    """Write a text that holds Jinja openers so that dbt gives it back.

    A text that holds `{{`, `{%` or `{#` is written so that dbt gives the
    text back, not what it would run.

    Args:
        found: The match of the opener inside the text.

    Returns:
        The opener wrapped in a Jinja string literal.
    """
    return '{{ "' + found.group() + '" }}'


def to_macros(tree: exp.Expression) -> exp.Expression:
    """Return a copy with SAS functions and types written as Jinja.

    A copy with the types and the macro calls of the SAS functions
    written as Jinja, so that it prints the same on both warehouses.

    Args:
        tree: The expression tree to copy; it is not changed.

    Returns:
        The copy, with its types, macro calls, set sides and stars written as
        Jinja or macro calls.
    """
    tree = tree.copy()
    for text in tree.find_all(exp.Literal):
        if text.is_string and JINJA_OPEN.search(text.this):
            text.set("this", JINJA_OPEN.sub(_say_open, text.this))
    for union in tree.find_all(exp.SetOperation):
        if (
            union.args.get("by_name")
            and not union.args.get("side")
            and not union.args.get("kind")
        ):
            union.set("side", BY_NAME_SIDE)
    for cast in list(tree.find_all(exp.Cast)):
        macro = TYPE_MACROS.get(cast.to.this)
        if macro is not None and not cast.to.expressions:
            cast.set("to", exp.Var(this=f"{{{{ {macro}() }}}}"))
    for node in reversed(list(tree.find_all(exp.Anonymous))):
        if node.meta.get(MACRO):
            arguments = ", ".join(_argument(a) for a in node.expressions)
            node.replace(exp.Var(this=f"{{{{ {node.name}({arguments}) }}}}"))
    # last, as a star's `replace` is printed into the text of the call
    for star in list(tree.find_all(exp.Star)):
        _star_macro(star)
    return tree


def _star_macro(star: exp.Star) -> None:
    """Replace a star's exclude or rename with a macro call, in place.

    `* exclude (a)` and `* rename (a as b)` as a call of a macro that
    writes each warehouse's own form. Both together stay as they are, and
    `differences` reports them.

    Args:
        star: The star to rewrite. It is changed in place.
    """
    dropped, renamed = star.args.get("except_"), star.args.get("rename")
    if bool(dropped) == bool(renamed):
        return
    if dropped:
        call = (
            "sas_exclude("
            + _argument(
                exp.Var(this=", ".join(_sql(c, "duckdb") for c in dropped))
            )
            + ")"
        )
    else:
        pairs = ", ".join(
            f"[{_argument(a.this)}, {_argument(a.args['alias'])}]"
            for a in renamed
            if isinstance(a, exp.Alias)
        )
        qualifier = ""
        if isinstance(star.parent, exp.Column) and star.parent.table:
            qualifier = f", {_argument(star.parent.args['table'])}"
        call = f"sas_rename([{pairs}]{qualifier})"
    replaced = star.args.get("replace")
    tail = ""
    if replaced:
        items = ", ".join(_sql(r, "duckdb") for r in replaced)
        tail = f" replace ({items})"
    star.set("except_", None)
    star.set("rename", None)
    star.set("replace", None)
    star.replace(exp.Var(this=f"* {{{{ {call} }}}}{tail}"))


def moved(tree: exp.Expression) -> list[str]:
    """List the renamed columns that BigQuery puts in another place.

    Where BigQuery gives the columns in another order than DuckDB: a
    `* rename` puts the renamed columns last, as BigQuery has no rename and
    the macro leaves them out of the star and adds them again.

    Args:
        tree: The expression tree to search for stars.

    Returns:
        One note for each star with a rename, naming the renamed columns.
    """
    found = []
    for star in tree.find_all(exp.Star):
        pairs = [a for a in star.args.get("rename") or [] if a.alias]
        if pairs:
            names = ", ".join(a.alias for a in pairs)
            found.append(
                f"`* rename` of {names} puts it after the other columns "
                "on BigQuery, where DuckDB keeps its place"
            )
    return found


def printed(tree: exp.Expression, dialect: str = "duckdb") -> str:
    """Print a tree as query text, with the macros written in.

    Args:
        tree: The expression tree to print. It is not changed.
        dialect: The `sqlglot` dialect to print in.

    Returns:
        The pretty-printed query text, with the set side macro written in.
    """
    logger = logging.getLogger("sqlglot")
    level, logger.level = logger.level, logging.CRITICAL
    try:
        text = to_macros(tree).sql(dialect=dialect, pretty=True)
        return text.replace(BY_NAME_SIDE, "{{ sas_by_name_side() }}")
    finally:
        logger.level = level


def differences(tree: exp.Expression) -> list[str]:
    """List the smallest parts that print differently on the two warehouses.

    What prints differently on BigQuery than on DuckDB, once the macros
    are written: the smallest parts that differ, as DuckDB and BigQuery
    print them.

    Args:
        tree: The expression tree to compare. It is not changed.

    Returns:
        One note per differing part, showing its DuckDB and BigQuery text.
    """
    tree = to_macros(tree)
    found: list[str] = []
    for node in tree.walk():
        if not _differs(node):
            continue
        if any(_differs(child) for child in _children(node)):
            continue
        found.append(
            f"`{_shown(node, 'duckdb')}` for DuckDB, "
            f"`{_shown(node, 'bigquery')}` for BigQuery"
        )
    return list(dict.fromkeys(found))


def _children(node: exp.Expression) -> list[exp.Expression]:
    """Return the direct sub-expressions of a node.

    Args:
        node: The expression whose children are wanted.

    Returns:
        The child expressions, in order.
    """
    return [c for c in node.iter_expressions()]


def _sql(node: exp.Expression, dialect: str) -> str:
    """Print a node in one dialect, or a placeholder when it cannot print.

    Args:
        node: The expression to print.
        dialect: The `sqlglot` dialect to print in.

    Returns:
        The SQL text, or the name of the error in brackets when printing fails.
    """
    logger = logging.getLogger("sqlglot")
    level, logger.level = logger.level, logging.CRITICAL
    try:
        return node.sql(dialect=dialect)
    except Exception as error:
        return f"({type(error).__name__})"
    finally:
        logger.level = level


def _shown(node: exp.Expression, dialect: str) -> str:
    """Return a short one-line text of a node for the report.

    The text for the report, with every text in it left out: a text may
    be a secret, and the report is read by more people than the model.

    Args:
        node: The expression to show.
        dialect: The `sqlglot` dialect to print in.

    Returns:
        The text with quoted values replaced and comments removed, cut to
        at most 120 characters.
    """
    text = ANY_TEXT.sub("'...'", COMMENT.sub("", _sql(node, dialect)))
    text = " ".join(text.split())
    return text if len(text) <= 120 else cut(text, 117) + "..."


def _differs(node: exp.Expression) -> bool:
    """Return whether a node prints differently on the two warehouses.

    What prints differently. A form that `sqlglot` prints unchanged for
    BigQuery though BigQuery has none of it differs too, which comparing
    the two texts cannot see: a `rename` or a `by name` the macros did not
    take.

    Args:
        node: The expression to check.

    Returns:
        True when the node is a form that differs, or its two texts differ.
    """
    if isinstance(node, exp.Star) and node.args.get("rename"):
        return True
    if (
        isinstance(node, exp.SetOperation)
        and node.args.get("by_name")
        and not node.args.get("side")
    ):
        return True
    if isinstance(node, exp.If) and isinstance(node.parent, exp.Case):
        return False
    return _same(_sql(node, "duckdb")) != _same(_sql(node, "bigquery"))


def _same(text: str) -> str:
    """Return the text with its words in lower case, outside quotes.

    The two spell a keyword in the case they like.

    Args:
        text: The query text to normalise.

    Returns:
        The text with comments removed and its words lower-cased, quoted
        strings left as they are.
    """
    text = COMMENT.sub("", text)
    out, last = [], 0
    for found in LITERAL.finditer(text):
        out.append(text[last : found.start()].lower())
        out.append(found.group(0))
        last = found.end()
    out.append(text[last:].lower())
    return "".join(out)


def _argument(node: exp.Expression) -> str:
    """Return one macro argument as a Jinja expression.

    The SQL of one macro argument, as a Jinja expression: its own
    `{{ ... }}` parts are joined on, the rest is one string.

    Args:
        node: The expression passed as the argument.

    Returns:
        The argument as Jinja, with its pieces joined by `~`, or an empty
        string literal when it has no text.
    """
    text = _sql(node, "duckdb")
    pieces: list[str] = []
    last = 0
    for found in JINJA_CALL.finditer(text):
        if found.start() > last:
            pieces.append(_string(text[last : found.start()]))
        pieces.append(found.group(1))
        last = found.end()
    if last < len(text):
        pieces.append(_string(text[last:]))
    return " ~ ".join(pieces) if pieces else '""'


def _string(text: str) -> str:
    """Return the text as a quoted Jinja string literal.

    Args:
        text: The text to quote. Its quotes and backslashes are escaped.

    Returns:
        The text in single or double quotes, whichever it does not contain.
    """
    quote = "'" if '"' in text and "'" not in text else '"'
    escaped = text.replace("\\", "\\\\").replace(quote, "\\" + quote)
    return f"{quote}{escaped}{quote}"
