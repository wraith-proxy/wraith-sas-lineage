"""PROC SQL set operators: `union`, `except`, `intersect`, `outer union`.

They come with and without `corr`.

Rules, from SAS: columns line up by place, or by name with `corr`, where
the columns not on both sides are dropped; `outer union corr` keeps every
column of every side and every row, and a side's missing columns are
missing. Without `all` the rows are made distinct, and missing values count
as equal, as `distinct` does in SQL.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple

from sqlglot import exp

from sas_lineage.translator import proc_sql_query, sas_rows
from sas_lineage.translator.refused import Refused, refuse
from sas_lineage.translator.steps import Flag
from sas_lineage.translator.tokens import Tok, lex

SET_WORDS = {"KW_UNION", "KW_EXCEPT", "KW_INTERSECT", "KW_OUTER"}
MODIFIERS = {"KW_ALL": "all", "KW_CORR": "corr"}
JOINERS = {
    "union": exp.Union,
    "outer union": exp.Union,
    "except": exp.Except,
    "intersect": exp.Intersect,
}
SIDE = "q"
UNKNOWN_WIDTH = (
    "a `*` hides how many columns each side of the set operator has; SAS "
    "refuses sides that differ, and the code does not show whether they do"
)
UNPROVEN_TYPES = (
    "the code does not show whether these columns are both text or both "
    "numbers; SAS refuses a mix"
)
COMBINED = "combined"
STACKED = "stacked"


class Operator(NamedTuple):
    """A set operator: its kind, and whether ALL or CORR.

    The kind is the lowercase keyword, such as union or except. The all and
    corr fields record the modifiers.
    """

    kind: str
    all: bool
    corr: bool

    @property
    def text(self) -> str:
        """The operator's text, with ALL and CORR after the kind.

        Returns:
            The kind, then all and corr where set, joined by spaces, such as
            `except all`.
        """
        return " ".join(
            [self.kind, *(["all"] if self.all else [])]
            + (["corr"] if self.corr else [])
        )


class Parts(NamedTuple):
    """A set statement cut into its head, sides and operators.

    The order field holds the trailing order by that sorts the whole result.
    """

    head: str
    sides: list[str]
    operators: list[Operator]
    order: str


def split(text: str) -> Parts | None:
    """Cuts a statement at its set operators outside brackets.

    The head is the text before the query, such as create table x as. The order
    is what follows a final order by, which sorts the whole result.

    Args:
        text: The SAS statement to cut.

    Returns:
        The head, the sides, the operators and the order, or None when there is
        no set operator.

    Raises:
        Refused: a set operator in a statement that is not `as` a query.
    """
    tokens = lex(text)
    seen = [t for t in tokens if t.kind != "WS" and not t.hidden]
    depth = 0
    head_end = None
    cuts: list[tuple[int, int, Operator]] = []
    i = 0
    while i < len(seen):
        token = seen[i]
        if token.kind == "LPAREN":
            depth += 1
        elif token.kind == "RPAREN":
            depth -= 1
        elif depth == 0 and token.kind == "KW_AS" and head_end is None:
            head_end = token.stop
        elif depth == 0 and token.kind in SET_WORDS:
            cut = _operator(seen, i)
            if cut is None:
                i += 1
                continue
            cuts.append(cut[:3])
            i = cut[3]
            continue
        i += 1
    if not cuts:
        return None
    if head_end is None or head_end > cuts[0][0]:
        raise Refused("a set operator in a statement that is not `as` a query")
    pieces, operators = [], []
    start = head_end
    for begin, stop, operator in cuts:
        pieces.append(text[start:begin])
        operators.append(operator)
        start = stop
    pieces.append(text[start:])
    last, order = _order(pieces[-1], seen, start)
    pieces[-1] = last
    return Parts(text[:head_end], pieces, operators, order)


def _operator(
    seen: list[Tok], i: int
) -> tuple[int, int, Operator, int] | None:
    """Reads a set operator and its modifiers at one token.

    An OUTER followed by UNION is read as one outer union.

    Args:
        seen: The significant tokens of the statement.
        i: Index of the token that may start an operator.

    Returns:
        The start and stop of the operator text, its Operator, and the index
        after it; None where no operator starts here.
    """
    first = seen[i]
    kind = first.text.lower()
    j = i
    if first.kind == "KW_OUTER":
        if i + 1 >= len(seen) or seen[i + 1].kind != "KW_UNION":
            return None
        kind, j = "outer union", i + 1
    flags: set[str] = set()
    while j + 1 < len(seen) and seen[j + 1].kind in MODIFIERS:
        flags.add(MODIFIERS[seen[j + 1].kind])
        j += 1
    return (
        first.start,
        seen[j].stop,
        Operator(kind, "all" in flags, "corr" in flags),
        j + 1,
    )


def _order(side: str, seen: list[Tok], offset: int) -> tuple[str, str]:
    """Splits a trailing order by off one side of a statement.

    Only an order by outside brackets, at or after the offset, counts.

    Args:
        side: One side of the statement, as text.
        seen: The significant tokens of the whole statement.
        offset: Where this side starts in the statement text.

    Returns:
        The side without its order by, and the order by expression text, empty
        when there is none.
    """
    depth = 0
    for i, token in enumerate(seen):
        if token.start < offset:
            continue
        if token.kind == "LPAREN":
            depth += 1
        elif token.kind == "RPAREN":
            depth -= 1
        elif (
            depth == 0
            and token.kind == "KW_ORDER"
            and i + 1 < len(seen)
            and seen[i + 1].kind == "KW_BY"
        ):
            cut = token.start - offset
            return side[:cut], side[seen[i + 1].stop - offset :]
    return side, ""


def combine(
    parts: Parts, parse: Callable[[str], exp.Expression]
) -> tuple[exp.Select, list[Flag]]:
    """Joins the sides of a set statement into one query.

    The one query gives the table, with what a person should check. The parse
    argument reads SAS text as a SQL tree.

    Args:
        parts: The statement cut at its set operators.
        parse: Reads SAS text as a SQL tree.

    Returns:
        The one query that gives the table, and the flags a person should
        check.

    Raises:
        Refused: the statement mixes set operators, or uses one that SAS or
            BigQuery does not run the same way.
    """
    operator = parts.operators[0]
    if any(o != operator for o in parts.operators):
        raise Refused(
            "mixed set operators in one query: "
            + ", ".join(dict.fromkeys(o.text for o in parts.operators))
        )
    if operator.kind in {"except", "intersect"} and operator.all:
        # it says which rows come out, not which columns
        refuse(
            f"`{operator.text}` is not certain in SAS and has no form "
            "that BigQuery runs"
        )
    sides = [_side(text, parse) for text in parts.sides]
    names = [_names(s) for s in sides]
    lined, out = _line_up(sides, names, operator)
    flags = _same_types(sides, lined)
    if out is None:
        flags.append(Flag("set-widths", UNKNOWN_WIDTH))
    shaped = [_shaped(s, n, c, out) for s, n, c in zip(sides, names, lined)]
    joiner = JOINERS[operator.kind]
    made: exp.Expression = shaped[0]
    for side in shaped[1:]:
        made = joiner(
            this=made,
            expression=side,
            distinct=not (operator.all or operator.kind == "outer union"),
        )
    wrapped = exp.Subquery(
        this=made, alias=exp.TableAlias(this=exp.to_identifier(COMBINED))
    )
    items = (
        [exp.column(n, table=COMBINED) for n in out]
        if out is not None
        else [exp.Star()]
    )
    query = exp.select(*items).from_(wrapped)
    if parts.order.strip():
        ordered = parse("select 1 from t order by " + parts.order)
        query.set("order", ordered.args["order"])
    return query, flags


def _side(text: str, parse: Callable[[str], exp.Expression]) -> exp.Select:
    """Parses one side of a set operator as a single select.

    Subqueries and parentheses around the side are removed, and the side's
    order by is dropped.

    Args:
        text: The side's SAS text.
        parse: Reads SAS text as a SQL tree.

    Returns:
        The side as a select, without its order by.

    Raises:
        Refused: the side is not one select.
    """
    side = parse(text.strip())
    while isinstance(side, (exp.Subquery, exp.Paren)):
        side = side.this
    if not isinstance(side, exp.Select):
        raise Refused(
            "a side of a set operator that is not one `select`: "
            f"{type(side).__name__.lower()}"
        )
    side = proc_sql_query.settle(side)
    side.set("order", None)
    return side


def _names(side: exp.Select) -> list[str] | None:
    """Lists the output column names of a select, or None.

    An output with no alias or column name gets an empty name.

    Args:
        side: The select whose output names are wanted.

    Returns:
        The name of each output column, empty where one has none; None when a
        star hides the names.
    """
    names = []
    for item in side.expressions:
        if isinstance(item, exp.Star) or (
            isinstance(item, exp.Column) and isinstance(item.this, exp.Star)
        ):
            return None
        named = isinstance(item, (exp.Alias, exp.Column))
        names.append(item.alias_or_name if named else "")
    return names


def _line_up(
    sides: list[exp.Select],
    names: list[list[str] | None],
    operator: Operator,
) -> tuple[list[list[int | None]], list[str] | None]:
    """Matches each side's columns to the result's places.

    Columns are matched by position, or by name under corr and for outer
    unions.

    Args:
        sides: The sides of the set operator, as selects.
        names: The output names of each side, or None where a star hides them.
        operator: The set operator joining the sides.

    Returns:
        For each side, the index of its column at each result place, or None
        where it has none there; and the result's column names, or None when
        they are unknown.

    Raises:
        Refused: the sides differ in column count, a name is missing or
            repeated, or no name is shared under corr.
    """
    if not operator.corr and operator.kind != "outer union":
        if any(n is None for n in names):
            return [[]] * len(sides), None
        counts = {len(n) for n in names if n is not None}
        if len(counts) > 1:
            shown = " and ".join(str(len(n)) for n in names if n is not None)
            raise Refused(
                f"the queries have {shown} columns; SAS refuses a set "
                "operator whose sides differ in the number of columns"
            )
        first = names[0] or []
        if "" in first:
            raise Refused(
                "the first query has a column with no name, which SAS "
                "names itself; give it an `as` name"
            )
        return [list(range(len(first))) for _ in sides], list(first)
    if any(n is None for n in names):
        raise Refused("columns lined up by name, and a `*` hides their names")
    known = [n for n in names if n is not None]
    for side in known:
        lowered = [n.lower() for n in side]
        if "" in lowered or len(set(lowered)) != len(lowered):
            raise Refused(
                "columns lined up by name, and a side has a column with "
                "no name or a name twice"
            )
    if operator.kind == "outer union":
        return _outer(known, operator)
    shared = [
        n
        for n in known[0]
        if all(n.lower() in {m.lower() for m in other} for other in known[1:])
    ]
    if not shared:
        raise Refused("corr, and the sides share no column name")
    return [_places(side, shared) for side in known], list(shared)


def _places(side: list[str], wanted: list[str]) -> list[int | None]:
    """Gives each wanted name's index in one side, or None.

    Names match regardless of case.

    Args:
        side: The names of one side's columns.
        wanted: The names to find, in result order.

    Returns:
        For each wanted name, its index in the side, or None where the side
        lacks it.
    """
    lowered = [n.lower() for n in side]
    return [
        lowered.index(w.lower()) if w.lower() in lowered else None
        for w in wanted
    ]


def _outer(
    known: list[list[str]], operator: Operator
) -> tuple[list[list[int | None]], list[str]]:
    """Builds the result names of an outer union.

    Names keep their first-seen order. Without corr, a name may not appear on
    more than one side.

    Args:
        known: The names of each side, with no star.
        operator: The outer union operator.

    Returns:
        For each side, the index of its column at each result place; and the
        result's column names.

    Raises:
        Refused: a name appears on more than one side without corr.
    """
    out: list[str] = []
    for side in known:
        for name in side:
            if not operator.corr and name.lower() in {o.lower() for o in out}:
                raise Refused(
                    f"outer union without corr, and the name {name} is on "
                    "more than one side"
                )
            if name.lower() not in {o.lower() for o in out}:
                out.append(name)
    return [_places(side, out) for side in known], out


def _same_types(
    sides: list[exp.Select], lined: list[list[int | None]]
) -> list[Flag]:
    """Refuses text-number clashes; flags unproven types.

    A flag is raised where some side's type is not proven, since the mix is
    then not ruled out.

    Args:
        sides: The sides of the set operator, as selects.
        lined: For each side, the index of its column at each result place, or
            None.

    Returns:
        A set-types flag where some side's type is unproven, otherwise an empty
        list.

    Raises:
        Refused: a column is text on one side and a number on another, which
            SAS refuses.
    """
    kinds = [_kinds(s) for s in sides]
    width = max((len(c) for c in lined), default=0)
    unproven = False
    for place in range(width):
        found = [
            kinds[k][c[place]]
            for k, c in enumerate(lined)
            if place < len(c) and c[place] is not None
        ]
        seen = set(found) - {None}
        if len(seen) > 1:
            refuse(
                "the types of a column differ between the queries, text "
                "and number; SAS refuses"
            )
        unproven = unproven or None in found
    return [Flag("set-types", UNPROVEN_TYPES)] if unproven else []


def _kinds(side: exp.Select) -> list[str | None]:
    """Classifies each select output as text, number or unknown.

    Args:
        side: The select whose outputs are classified.

    Returns:
        For each output, text or number, or None where its type is not proven.
    """
    types = sas_rows.Types(side)
    kinds: list[str | None] = []
    for item in side.expressions:
        value = item.this if isinstance(item, exp.Alias) else item
        if types.is_text(value):
            kinds.append("text")
        elif types.is_number(value):
            kinds.append("number")
        else:
            kinds.append(None)
    return kinds


def _shaped(
    side: exp.Select,
    names: list[str] | None,
    column: list[int | None],
    out: list[str] | None,
) -> exp.Select:
    """Reshapes one side to the result's columns and order.

    A side whose columns already match the result is returned unchanged.

    Args:
        side: The select for one side of the operator.
        names: The side's output names, or None where a star hides them.
        column: For each result place, the index of the side's column there, or
            None.
        out: The result's column names, or None when they are unknown.

    Returns:
        The side itself, or a select that gives the result's columns, with
        missing values where the side has none.
    """
    if names is None or out is None or column == list(range(len(names))):
        return side
    items: list[exp.Expression] = []
    for name, place in zip(out, column):
        if place is None:
            items.append(exp.alias_(exp.Null(), name))
            continue
        item = exp.column(names[place], table=SIDE)
        items.append(item if names[place] == name else exp.alias_(item, name))
    return exp.select(*items).from_(
        exp.Subquery(
            this=side, alias=exp.TableAlias(this=exp.to_identifier(SIDE))
        )
    )


def union_all(
    sides: list[exp.Select], columns: list[str] | None = None
) -> exp.Select:
    """Stacks the rows of several selects into one select.

    The columns argument gives the names the result takes. Where they are not
    known, a star stands in.

    Args:
        sides: The selects whose rows are stacked, in order.
        columns: The names the result gives, or None where they are not known.

    Returns:
        One select over the stacked rows.
    """
    made: exp.Expression = sides[0]
    for side in sides[1:]:
        made = exp.Union(this=made, expression=side, distinct=False)
    items = (
        [exp.column(c, table=STACKED) for c in columns]
        if columns
        else [exp.Star()]
    )
    return exp.select(*items).from_(
        exp.Subquery(
            this=made,
            alias=exp.TableAlias(this=exp.to_identifier(STACKED)),
        )
    )
