"""What a step does, in words a CTE can be named with.

A name is read off the query: a grouping by columns, a join with a table, a
calculated column, a filter, a choice of columns. Candidates come from the
plainest to the most specific; the caller takes the first not yet in use.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from sqlglot import exp

from sas_lineage.dbt_project.names import plain

LISTED = 3
KEPT = 2
WORD = 24


def candidates(
    subject: str,
    tree: exp.Select,
    library: str = "",
    earlier: bool = False,
) -> list[str]:
    """Names for the step that makes `subject` from `tree`, plainest first.

    The last is the most specific. `library` is put before the subject to
    tell two tables of one name apart; `earlier` marks a version of a
    target that is written again later.

    Args:
        subject: The table the step makes.
        tree: The query the step runs.
        library: The library of the table, or "" when none is needed.
        earlier: Whether the step makes an earlier version of a target.

    Returns:
        The candidate names, plainest first; the caller takes the first
        one not yet in use.
    """
    base = _fit(_word(subject))
    if library:
        base = f"{_fit(_word(library))}_{base}"
    if earlier:
        base = f"earlier_{base}"
    grouped = _grouping(tree)
    found: dict[str, tuple[str, str]] = {}
    if grouped is not None:
        found["group"] = _same(
            _phrase("by", _trimmed(grouped), "summarised")
            if grouped
            else "summarised"
        )
    if joins := _joined_tables(tree):
        found["join"] = _same(_phrase("with", joins, "joined"))
    if grouped is None and (made := _calculated(tree)):
        found["calc"] = _same(_phrase("with", made, "calculated"))
    if tree.args.get("distinct"):
        found["distinct"] = _same("distinct")
    if tree.args.get("where"):
        found["where"] = _filtered(tree)
    if tree.args.get("limit"):
        found["limit"] = _same("limited")
    if not found:
        found["rest"] = _same(_plain_choice(tree))
    ordered = list(found.values())
    first_short, first_long = ordered[0]
    names = [f"{base}_{first_short}", f"{base}_{first_long}"]
    tail = first_long
    for short, _long in ordered[1:]:
        tail = f"{tail}_and_{short}"
        names.append(f"{base}_{tail}")
    return list(dict.fromkeys(names))


def _same(phrase: str) -> tuple[str, str]:
    """Pair a phrase with itself, for a part that has one name form.

    Args:
        phrase: The words for the part of the name.

    Returns:
        The phrase twice, as the short and the long form.
    """
    return phrase, phrase


def _filtered(tree: exp.Select) -> tuple[str, str]:
    """Name a filter by the columns its condition reads.

    Args:
        tree: The query with a WHERE clause.

    Returns:
        `filtered` as the short form, and the columns the condition reads
        in the long form when there are any.
    """
    where = tree.args["where"]
    columns = _unique(
        _word(c.name) for c in where.find_all(exp.Column) if c.name
    )
    detail = _phrase("filtered_by", columns, "filtered") if columns else ""
    return "filtered", detail or "filtered"


def _grouping(tree: exp.Select) -> list[str] | None:
    """Find what the query groups by.

    The columns the query groups by; `[]` when it totals without a
    GROUP BY; None when it does neither.

    Args:
        tree: The query to read.

    Returns:
        The grouping columns, `[]` for a total, or None for neither.
    """
    group = tree.args.get("group")
    if group:
        names = []
        for item in group.expressions:
            if isinstance(item, exp.Column):
                names.append(_word(item.name))
            elif isinstance(item, exp.Literal) and item.is_int:
                index = int(item.name) - 1
                if 0 <= index < len(tree.expressions):
                    names.append(_word(tree.expressions[index].alias_or_name))
        return _unique(n for n in names if n)
    for item in tree.expressions:
        for agg in item.find_all(exp.AggFunc):
            if agg.find_ancestor(exp.Window) is None:
                return []
    return None


def _joined_tables(tree: exp.Select) -> list[str]:
    """Name the tables the query joins, by their name or alias.

    Args:
        tree: The query to read.

    Returns:
        Each joined table's word, once each, in the order joined.
    """
    names = []
    for join in tree.args.get("joins") or []:
        source = join.this
        if isinstance(source, exp.Table):
            names.append(_word(source.name))
        elif source is not None and source.alias:
            names.append(_word(source.alias))
    return _unique(n for n in names if n)


def _calculated(tree: exp.Select) -> list[str]:
    """Name the calculated columns the query adds.

    Args:
        tree: The query to read.

    Returns:
        The alias of each calculated column, word-cleaned, in order.
    """
    return _unique(
        _word(item.alias)
        for item in tree.expressions
        if isinstance(item, exp.Alias)
        and not isinstance(item.this, exp.Column)
        and item.alias
    )


def _plain_choice(tree: exp.Select) -> str:
    """Name a query that only chooses columns.

    `copied` for a star; `keeping_<a>` or `keeping_<a>_and_<b>` for a
    choice of one or two columns, renamed or not; `selected_columns` for
    more, or when an item is not a column.

    Args:
        tree: The query to read.

    Returns:
        The name part for the choice of columns.
    """
    if _is_star(tree):
        return "copied"
    kept = []
    for item in tree.expressions:
        column = item.this if isinstance(item, exp.Alias) else item
        if not isinstance(column, exp.Column) or isinstance(
            column.this, exp.Star
        ):
            return "selected_columns"
        kept.append(_word(item.alias_or_name))
    kept = _unique(kept)
    if not 1 <= len(kept) <= KEPT:
        return "selected_columns"
    return _phrase("keeping", kept, "selected_columns")


def _is_star(tree: exp.Select) -> bool:
    """Say whether the query selects every column with a star.

    Args:
        tree: The query to read.

    Returns:
        True when every item of the query is a star.
    """
    return all(isinstance(e, exp.Star) for e in tree.expressions)


def _word(text: str) -> str:
    """Make a SAS name plain and lower-case for use in a model name.

    Args:
        text: The name as the SAS code gives it.

    Returns:
        The name in lower case, without leading or trailing `_`.
    """
    return plain(text).lower().strip("_")


def _fit(word: str) -> str:
    """Shorten a name to whole `_` parts that fit.

    The table a step makes is cut back to whole parts; a name with no part
    that fits stays whole.

    Args:
        word: The name to shorten.

    Returns:
        The shortened name, or the name itself when it already fits.
    """
    if len(word) <= WORD:
        return word
    parts = word.split("_")
    while len(parts) > 1 and len("_".join(parts)) > WORD:
        parts.pop()
    return "_".join(parts)


def _unique(words: Iterable[str]) -> list[str]:
    """Keep the non-empty words once each, in their first order.

    Args:
        words: The words, possibly empty or repeated.

    Returns:
        The distinct non-empty words, in the order first seen.
    """
    return list(dict.fromkeys(w for w in words if w))


def _trimmed(words: list[str]) -> list[str]:
    """Drop a `_id` or `_name` suffix when that keeps the words apart.

    `depot_name` and `route_id` become `depot` and `route`, unless that
    makes two of them the same.

    Args:
        words: The words to trim.

    Returns:
        The trimmed words, or the words as given when trimming would merge
        two of them.
    """
    short = [re.sub(r"(?<=.)_(id|name)$", "", w) for w in words]
    return short if len(set(short)) == len(short) else words


def _phrase(lead: str, words: list[str], fallback: str) -> str:
    """Make `lead_a_and_b`, or `fallback` when a word is too long.

    A name to be listed is never cut; it is given up for `fallback`
    instead.

    Args:
        lead: The word that starts the phrase, such as `by`.
        words: The names to list after the lead.
        fallback: The phrase to use when a listed name is too long.

    Returns:
        The phrase for the name part.
    """
    shown = words[: LISTED - 1] if len(words) > LISTED else words
    if any(len(w) > WORD for w in shown):
        return fallback
    return f"{lead}_{_listing(words)}"


def _listing(words: list[str]) -> str:
    """Join words for a name, with `and` before the last one.

    `a`, `a_and_b`, `a_b_and_c`, then `a_b_and_more`.

    Args:
        words: The words to join; at least one.

    Returns:
        The joined words for the name.
    """
    if len(words) > LISTED:
        return f"{'_'.join(words[: LISTED - 1])}_and_more"
    if len(words) > 1:
        return f"{'_'.join(words[:-1])}_and_{words[-1]}"
    return words[0]
