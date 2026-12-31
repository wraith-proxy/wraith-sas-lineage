"""Changes to an expression tree where SAS gives other rows than SQL.

Nothing here knows PROC SQL: it takes any `sqlglot` tree, so the DATA step
reader and `proc sort`'s `where` call `apply` too. SAS's rules:

- A missing number is lower than every number and equal to another missing
  one, and a comparison is always true or false, never unknown.
- A blank text is missing, and a missing text is NULL everywhere: staging
  writes it so, and a text a query makes follows the same rule. Trailing
  blanks do not count in a comparison.
- Dividing by zero gives a missing value, not infinity.
- `sum`, `max` and `min` over several columns skip missing values.
- Missing values sort first.

Each rule is one entry of `RULES`. Where a rewrite changes the rows, a short
comment says so, above the clause it sits in. Where SQL already gives
SAS's rows, nothing is added.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

from sqlglot import exp

from sas_lineage.translator import sas_functions
from sas_lineage.translator.columns import proves_text
from sas_lineage.translator.refused import Refused, only_columns

COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)
MIRROR = {
    exp.EQ: exp.EQ,
    exp.NEQ: exp.NEQ,
    exp.LT: exp.GT,
    exp.LTE: exp.GTE,
    exp.GT: exp.LT,
    exp.GTE: exp.LTE,
}
ARITHMETIC = (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.Pow, exp.Neg)
NUMBER_RESULTS = (
    exp.Sum,
    exp.Avg,
    exp.Count,
    exp.Abs,
    exp.Sqrt,
    exp.Pow,
)
ALLOWED = (
    exp.Sum,
    exp.Count,
    exp.Avg,
    exp.Min,
    exp.Max,
    exp.Coalesce,
    exp.Upper,
    exp.Lower,
    exp.Abs,
    exp.Sqrt,
    exp.Extract,
    exp.CurrentDate,
    exp.Array,
    exp.Cast,
    exp.Case,
    exp.If,
    exp.Pow,
    exp.Nullif,
    exp.Exists,
    exp.Trim,
)
BOOLEANS = (exp.Connector, exp.Not, exp.Predicate, exp.Escape)
NOT_CALLS = (exp.Connector, exp.Binary, exp.Unary, exp.Predicate)
TYPED_CALLS = {
    exp.Substring: "substr",
    exp.Year: "year",
    exp.Month: "month",
    exp.Day: "day",
    exp.Quarter: "qtr",
    exp.Round: "round",
    exp.Ceil: "ceil",
    exp.Floor: "floor",
    exp.Length: "length",
    exp.Mod: "mod",
    exp.Exp: "exp",
}

NOT_PLAIN = re.compile(r"[^a-z0-9_]+")
IN_VALUE = "sas_in_value"
IN_TABLE = "sas_in"
IN_CTE = "sas_in"
LOWER_THAN_ANY = "SAS: a missing value is lower than any value"


def apply(tree: exp.Expression) -> exp.Expression:
    """Returns a copy of the query that keeps SAS's row meaning.

    Raises Refused for a function with no certain SQL form, naming it. Where
    only the columns are asked for, the rows do not matter, so the copy is
    returned as it is.

    Args:
        tree: The query to copy. It is not changed.

    Returns:
        A copy of the query, rewritten to give SAS's rows.
    """
    tree = tree.copy()
    if only_columns():
        return tree
    types = Types(tree)
    for rule in RULES.values():
        rule(tree, types)
    return tree


class Types:
    """What the tree proves about its columns, and what it leaves unknown.

    A column compared with a number or added up is a number. It also knows
    every name the query uses, since this is the one place where the whole
    query is in view, so that a name a rule makes never hides one of them.
    """

    def __init__(self, tree: exp.Expression) -> None:
        """Records what the query proves about its names and types.

        Collects the column names the query uses, and those it proves to be
        numbers, text or dates, so later rewrites can rely on them.

        Args:
            tree: The parsed query whose columns and comparisons are read.
        """
        self.used = _names_used(tree)
        self._made: dict[str, str] = {}
        self.number: set[str] = {
            column.name.lower()
            for column in tree.find_all(exp.Column)
            if _proves_number(column)
        }
        self.text: set[str] = {
            column.name.lower()
            for column in tree.find_all(exp.Column)
            if proves_text(column) and not isinstance(column.parent, exp.DPipe)
        }

        self.date: set[str] = {
            column.name.lower()
            for column in tree.find_all(exp.Column)
            if column.meta.get(sas_functions.IS_DATE)
        }
        for node in tree.find_all(*COMPARISONS, exp.Between, exp.In, exp.Sub):
            sides = _sides(node)
            if any(_time_kind(side) == "date" for side in sides):
                self.date.update(
                    side.name.lower()
                    for side in map(_unwrap, sides)
                    if isinstance(side, exp.Column)
                )

    def is_date(self, node: exp.Expression) -> bool:
        """Whether a node is a date by its column or its kind.

        Args:
            node: The expression to check.

        Returns:
            True where the node is known to be a date.
        """
        node = _unwrap(node)
        if isinstance(node, exp.Column):
            return node.name.lower() in self.date
        return _time_kind(node) == "date" or (
            node.meta.get(sas_functions.KIND) == sas_functions.DATE
        )

    def made(self, base: str, *, each_time: bool = False) -> str:
        """Picks a name for a rule's addition the query does not use.

        A name for something a rule adds: base, or base_2, base_3 and so on
        where the query uses it. The same name each time it is asked for, or
        with each_time a new one, base_1 first.

        Args:
            base: The name to start from.
            each_time: When true, a new name on every call, starting at base_1.

        Returns:
            A name the query does not use, kept the same for repeat requests
            unless each_time is set.
        """
        if not each_time and base in self._made:
            return self._made[base]
        name = f"{base}_1" if each_time else base
        number = 2
        while name in self.used:
            name = f"{base}_{number}"
            number += 1
        self.used.add(name)
        if not each_time:
            self._made[base] = name
        return name

    def is_number(self, node: exp.Expression) -> bool:
        """Whether a node is known to be a number.

        Args:
            node: The expression to check.

        Returns:
            True where the node is known to be numeric.
        """
        node = _unwrap(node)
        if isinstance(node, exp.Literal):
            return not node.is_string
        if isinstance(node, exp.Column):
            return node.name.lower() in self.number
        if _is_number_missing(node):
            return True
        if node.meta.get(sas_functions.KIND) == sas_functions.NUMBER:
            return True
        return isinstance(node, ARITHMETIC + NUMBER_RESULTS)

    def is_text(self, node: exp.Expression) -> bool:
        """Whether the query proves a node is text.

        Args:
            node: The expression to check.

        Returns:
            True where the query proves node is text: a text typed in, a column
            compared with one, or what a text function gives.
        """
        node = _unwrap(node)
        if isinstance(node, exp.Literal):
            return node.is_string
        if isinstance(node, exp.Column):
            return node.name.lower() in self.text
        if node.meta.get(sas_functions.KIND) == sas_functions.TEXT:
            return True
        return isinstance(node, (exp.Upper, exp.Lower, exp.DPipe, exp.Trim))

    def not_null(self, node: exp.Expression) -> bool:
        """Whether a node is never missing.

        A blank text is missing, so a coalesce that ends in one can still be.

        Args:
            node: The expression to check.

        Returns:
            True where the node is never missing.
        """
        node = _unwrap(node)
        if _is_blank_text(node):
            return False
        if isinstance(node, (exp.Neg, exp.Cast)):
            return self.not_null(node.this)
        if isinstance(node, exp.Coalesce):
            return any(self.not_null(e) for e in _args(node))
        return isinstance(
            node, (exp.Literal, exp.Boolean, exp.Count, exp.CurrentDate)
        )


class _Know:
    """What a builder in `sas_functions` may ask: the query's types.

    It also has a place to say where SAS differs, at the call.
    """

    def __init__(self, types: Types, call: exp.Expression) -> None:
        """Holds the type knowledge and the call being translated.

        Args:
            types: What the query proves about its columns.
            call: The function call being translated, which notes are attached
                to.
        """
        self._types = types
        self._call = call

    def is_number(self, node: exp.Expression) -> bool:
        """Whether the type knowledge takes a node as a number.

        Args:
            node: The expression to check.

        Returns:
            True where the query proves the node is a number.
        """
        return self._types.is_number(node)

    def is_text(self, node: exp.Expression) -> bool:
        """Whether the type knowledge takes a node as text.

        Args:
            node: The expression to check.

        Returns:
            True where the query proves the node is text.
        """
        return self._types.is_text(node)

    def is_date(self, node: exp.Expression) -> bool:
        """Whether the type knowledge takes a node as a date.

        Args:
            node: The expression to check.

        Returns:
            True where the node is known to be a date.
        """
        return self._types.is_date(node)

    def not_null(self, node: exp.Expression) -> bool:
        """Whether the type knowledge takes a node as never missing.

        Args:
            node: The expression to check.

        Returns:
            True where the node is never missing.
        """
        return self._types.not_null(node)

    def note(self, text: str) -> None:
        """Attaches a note to the call being translated.

        Args:
            text: The note to attach.
        """
        note(self._call, text)


def _names_used(tree: exp.Expression) -> set[str]:
    """Lists the lower-case names a query uses, CTE forms included.

    A source table is a CTE named for it, with its library in front where two
    share a name, so both forms are names too.

    Args:
        tree: The query whose names are collected.

    Returns:
        Every table, alias, CTE and column name in the query, in lower case.
    """
    used = {i.name.lower() for i in tree.find_all(exp.Identifier)}
    for table in tree.find_all(exp.Table):
        if table.db:
            used.add(f"{table.db}_{table.name}".lower())
    return used | {NOT_PLAIN.sub("_", name) for name in used}


def _unwrap(node: exp.Expression) -> exp.Expression:
    """Strips parentheses from around an expression.

    Args:
        node: The expression that may sit inside brackets.

    Returns:
        The expression with its outer brackets removed.
    """
    while isinstance(node, exp.Paren):
        node = node.this
    return node


def _args(node: exp.Expression) -> list[exp.Expression]:
    """Lists a node's operands, skipping any that are missing.

    Args:
        node: The expression whose operands are wanted.

    Returns:
        The node's own operand and its expressions, without None.
    """
    return [e for e in (node.this, *node.expressions) if e is not None]


def _is_number_missing(node: exp.Expression) -> bool:
    """Tells whether a node is SAS's missing number.

    SAS writes a missing number as `.`, which stage one writes as `cast(null as
    double)`.

    Args:
        node: The expression to test.

    Returns:
        True where the node is a NULL cast to a double.
    """
    return (
        isinstance(node, exp.Cast)
        and isinstance(node.this, exp.Null)
        and node.to.this == exp.DataType.Type.DOUBLE
    )


def _is_missing_literal(node: exp.Expression) -> bool:
    """Tells whether an expression is a missing literal.

    Args:
        node: The expression to test, with brackets ignored.

    Returns:
        True for NULL or a missing number, outside any brackets.
    """
    node = _unwrap(node)
    return isinstance(node, exp.Null) or _is_number_missing(node)


def _proves_number(column: exp.Column) -> bool:
    """Tells whether a column's context shows it holds a number.

    The column's parent compares it with a number, tests it against a list of
    numbers or bounds, or does arithmetic on it.

    Args:
        column: The column whose parent node is checked.

    Returns:
        True where the context shows the column holds a number.
    """
    parent = column.parent
    if isinstance(parent, COMPARISONS):
        other = parent.right if parent.left is column else parent.left
        return (
            isinstance(other, exp.Literal) and not other.is_string
        ) or _is_number_missing(other)
    if isinstance(parent, exp.In):
        return bool(parent.expressions) and all(
            (isinstance(e, exp.Literal) and not e.is_string)
            or _is_number_missing(e)
            for e in parent.expressions
        )
    if isinstance(parent, exp.Between):
        bounds = (parent.args["low"], parent.args["high"])
        return all(
            isinstance(b, exp.Literal) and not b.is_string for b in bounds
        )
    return isinstance(parent, ARITHMETIC + (exp.Sum, exp.Avg))


PADDED_TEXT = (
    "`||` joins text that SAS may pad with blanks to the length of its "
    "column, which the code does not give: a blank may sit in the middle of "
    "the answer that this SQL leaves out. Use trim() on the text to be "
    "certain"
)


def joins_padded_text(tree: exp.Expression) -> bool:
    """Tells whether a join adds text after unsettled padding.

    True where `||` is followed by more text after a value whose padding the
    code does not settle: a column, or `upcase`, `substr`, `coalesce` and the
    like of one. A written-out text and `trim` are certain, and the last
    value's padding is trailing, which does not count.

    Args:
        tree: The query to check.

    Returns:
        True where unsettled padding is followed by more joined text.
    """
    types = Types(tree)
    for chain in tree.find_all(exp.DPipe):
        if isinstance(_unwrap_up(chain), exp.DPipe):
            continue
        for value in _joined(chain)[:-1]:
            if not (
                isinstance(value, (exp.Literal, exp.Trim, exp.Null))
                or types.is_number(value)
            ):
                return True
    return False


DATE_AND_DATETIME = (
    "a date is a number of days and a datetime a number of seconds; SAS "
    "compares days with seconds here, as two plain numbers, so the rows "
    "are not those of a date beside a time. Use datepart() on the datetime "
    "to compare days"
)
DATES = ("today", "datepart")
DATETIMES = ("datetime", "dhms")


def mixes_dates_and_datetimes(tree: exp.Expression) -> bool:
    """Tells whether the code compares dates with datetimes.

    True where the code itself shows a date beside a datetime: in one
    comparison, `between` or `in`, or against one column. A date is a date
    literal, `today()` or `datepart()`; a datetime is a datetime literal,
    `datetime()` or `dhms()`. A column that is only said to be a date, or a
    datetime, elsewhere is not known to be either.

    Args:
        tree: The query to check.

    Returns:
        True where the code shows a date beside a datetime.
    """
    seen: dict[str, set[str]] = {}
    for node in tree.find_all(*COMPARISONS, exp.Between, exp.In):
        if isinstance(node, exp.Between):
            sides = [node.this, node.args["low"], node.args["high"]]
        elif isinstance(node, exp.In):
            sides = [node.this, *node.expressions]
        else:
            sides = [node.this, node.expression]
        kinds = {k for k in map(_time_kind, sides) if k}
        if len(kinds) > 1:
            return True
        for side in sides:
            side = _unwrap(side)
            if isinstance(side, exp.Column):
                seen.setdefault(side.sql().lower(), set()).update(kinds)
    return any(len(kinds) > 1 for kinds in seen.values())


def _time_kind(node: exp.Expression) -> str | None:
    """Names whether a node is a date or a datetime.

    A date or datetime literal, or a SAS function that yields one, counts.

    Args:
        node: The expression to classify.

    Returns:
        The kind, "date" or "datetime", or None where the node shows neither.
    """
    node = _unwrap(node)
    if isinstance(node, exp.Cast) and isinstance(node.this, exp.Literal):
        kind = node.to.this
        if kind == exp.DataType.Type.DATE:
            return "date"
        if kind in (exp.DataType.Type.TIMESTAMP, exp.DataType.Type.DATETIME):
            return "datetime"
    if isinstance(node, exp.Anonymous):
        name = node.name.lower().removeprefix("sas_")
        if name in DATES:
            return "date"
        if name in DATETIMES:
            return "datetime"
    if isinstance(node, exp.Datetime):
        return "datetime"
    return None


def _unwrap_up(node: exp.Expression) -> exp.Expression | None:
    """Finds the node above an expression, past any brackets.

    The `||` that node is one side of, through brackets, or None.

    Args:
        node: The expression that may be one side of a `||`.

    Returns:
        The node above it, past any brackets, or None.
    """
    while isinstance(node.parent, exp.Paren):
        node = node.parent
    return node.parent


def _joined(node: exp.Expression) -> list[exp.Expression]:
    """Flattens a `||` chain into its joined values in order.

    Args:
        node: The expression, possibly a `||` chain.

    Returns:
        The joined values, from left to right.
    """
    node = _unwrap(node)
    if isinstance(node, exp.DPipe):
        return [*_joined(node.this), *_joined(node.expression)]
    return [node]


def note(node: exp.Expression, text: str) -> None:
    """Adds a comment once above the clause a node sits in.

    The comment goes on the enclosing where, having or join clause, or on the
    query when the node is a select. The same text is never added twice.

    Args:
        node: The expression or select the comment is about.
        text: The comment text to add.
    """
    host = (
        node
        if isinstance(node, exp.Select)
        else node.find_ancestor(exp.Where, exp.Having, exp.Join, exp.Select)
    )
    if host is not None and text not in (host.comments or []):
        host.add_comments([text])


def _rtrim(node: exp.Expression) -> exp.Expression:
    """Wraps an expression in a trailing trim.

    Args:
        node: The expression to trim at the end.

    Returns:
        A TRIM node that removes trailing characters from the value.
    """
    return exp.Trim(this=node, position="TRAILING")


def _string_literal(value: str) -> exp.Literal:
    """Builds a SQL string literal from a Python string.

    Args:
        value: The text the literal holds.

    Returns:
        A string literal node holding the value.
    """
    return exp.Literal.string(value)


def _grouped(condition: exp.Expression) -> exp.Expression:
    """Brackets a condition and marks the brackets as ours.

    Every `and` and `or` this module makes comes from `_both` and `_either`, so
    none is ever printed where a bracket changes the rows. `_brackets` takes
    out the ones the place in the tree shows are not needed.

    Args:
        condition: The condition to bracket.

    Returns:
        The condition inside a marked pair of brackets.
    """
    bracket = exp.Paren(this=condition)
    bracket.meta["sas_bracket"] = True
    return bracket


def _chain(kind: type, parts: tuple[exp.Expression, ...]) -> exp.Expression:
    """Joins parts left to right with one binary node kind.

    Args:
        kind: The binary node class to join the parts with.
        parts: The operands, in order, at least one.

    Returns:
        The parts joined left to right into one node.
    """
    node = parts[0]
    for part in parts[1:]:
        node = kind(this=node, expression=part)
    return node


def _both(*parts: exp.Expression) -> exp.Expression:
    """Joins conditions with `and`, bracketing any `or` part.

    Each `or` among the parts is bracketed so it keeps its meaning.

    Args:
        *parts: The conditions to join.

    Returns:
        The conditions as one bracketed `and` expression.
    """
    return _grouped(
        _chain(
            exp.And,
            tuple(_grouped(p) if type(p) is exp.Or else p for p in parts),
        )
    )


def _either(*parts: exp.Expression) -> exp.Expression:
    """Joins conditions with `or`, inside one bracket.

    Args:
        *parts: The conditions to join.

    Returns:
        The conditions as one bracketed `or` expression.
    """
    return _grouped(_chain(exp.Or, parts))


def _no_value(node: exp.Expression) -> exp.Expression:
    """Tells whether SAS calls an expression missing.

    A missing text is NULL, like a missing number, so one test serves both.

    Args:
        node: The expression to test.

    Returns:
        An expression that is true where the node is missing.
    """
    return _is_null(node)


def _a_value(node: exp.Expression) -> exp.Expression:
    """Tests that an expression is not missing, as SAS reads it.

    Args:
        node: The expression to test for a missing value.

    Returns:
        True where SAS would call node not missing.
    """
    return exp.Not(this=_is_null(node))


def _two_valued(node: exp.Expression) -> exp.Expression:
    """Turns a NULL answer into false, keeping it two-valued.

    SAS comparisons give true or false, never unknown, so a NULL answer here is
    read as false.

    Args:
        node: The answer expression whose NULL result is replaced.

    Returns:
        The answer, with a NULL result replaced by false.
    """
    return exp.Coalesce(this=node, expressions=[exp.false()])


def _where_kind(node: exp.Expression) -> bool:
    """Tells whether a NULL answer for a node counts as false.

    A NULL answer counts as false, and nothing turns it round, where node sits,
    through and, or and brackets only, in a where, having, on or when, or is a
    value, which is then written as case when ... then 1 else 0 end.

    Args:
        node: The condition or value to check.

    Returns:
        True when a NULL answer for node counts as false.
    """
    current = node
    while isinstance(current.parent, (exp.Paren, exp.Escape, exp.Connector)):
        current = current.parent
    return not isinstance(current.parent, exp.Not)


def _simple_case(tree: exp.Expression, types: Types) -> None:
    """Rewrites simple CASE branches as subject comparisons.

    A CASE with a subject, such as case x when 1 then, compares x = 1. As a
    search, its result follows the same rules as every other comparison.

    Args:
        tree: The expression tree to rewrite in place.
        types: Type information for the tree, which this rewrite does not read.
    """
    for case in list(tree.find_all(exp.Case)):
        subject = case.this
        if subject is None:
            continue
        for branch in case.args.get("ifs", []):
            branch.set(
                "this", exp.EQ(this=subject.copy(), expression=branch.this)
            )
        case.set("this", None)


def _trailing_blanks(tree: exp.Expression, types: Types) -> None:
    """Strips trailing blanks from text literals in comparisons.

    Text is equal when it differs only by trailing blanks, so the text of a
    comparison loses them: the literal here, a column in staging, and a text a
    query makes where it makes it.

    Args:
        tree: The expression tree to change in place.
        types: Type information for the tree, which this pass does not read.
    """
    for node in list(tree.find_all(exp.EQ, exp.NEQ, exp.In)):
        sides = (
            [node.this, *node.expressions]
            if isinstance(node, exp.In)
            else [node.this, node.expression]
        )
        for side in sides:
            if isinstance(side, exp.Literal) and side.is_string:
                trimmed = side.name.rstrip(" ")
                if trimmed != side.name:
                    side.replace(_string_literal(trimmed))
                    note(node, "SAS: trailing blanks do not count in a text")


def _comparisons(tree: exp.Expression, types: Types) -> None:
    """Rewrites comparison operators in a tree to SAS semantics.

    Comparison, BETWEEN, IN and LIKE nodes are rewritten in place, with a note
    where SAS differs from SQL.

    Args:
        tree: The expression tree to rewrite in place.
        types: Type information used to tell text from numbers and set values
            from missing ones.
    """
    for node in reversed(list(tree.find_all(*COMPARISONS))):
        positive = _where_kind(node)
        new, said = _compare(node, positive, types)
        node.replace(new)
        if said:
            note(new, said)
    for node in reversed(list(tree.find_all(exp.Between))):
        _between(node, _where_kind(node), types)
    for node in reversed(list(tree.find_all(exp.In))):
        if node.args.get("query") is not None:
            _in_query(node, _where_kind(node), types)
        else:
            _in_list(node, _where_kind(node), types)
    for node in reversed(list(tree.find_all(exp.Like, exp.ILike))):
        _like(node, _where_kind(node) and not node.args.get("negate"))


def _compare(
    node: exp.Expression, positive: bool, types: Types
) -> tuple[exp.Expression, str]:
    """Gives SAS's answer for one comparison, with a comment.

    The answer is only right where positive says NULL counts as false;
    otherwise it is always true or false.

    Args:
        node: The comparison node to answer.
        positive: True where a NULL answer counts as false.
        types: Type information used to check operand types and whether values
            are set.

    Returns:
        The SAS answer as an expression, and a comment, which is empty when
        none is needed.

    Raises:
        Refused: Raised when text is compared with a number, which SQL would
            convert and SAS does not.
    """
    a, b = node.this, node.expression
    kind = type(node)
    if (types.is_number(a) and types.is_text(b)) or (
        types.is_text(a) and types.is_number(b)
    ):
        raise Refused(
            f"text compared with a number: {a.sql()} {b.sql()}; SQL would "
            "convert one to the other, SAS does not"
        )
    blank = _is_blank_text(a) or _is_blank_text(b)
    if _is_blank_text(a):
        a = exp.Null()
    if _is_blank_text(b):
        b = exp.Null()
    if _is_missing_literal(a) and _is_missing_literal(b):
        return (
            exp.true() if kind in (exp.EQ, exp.LTE, exp.GTE) else exp.false()
        ), ""
    if _is_missing_literal(a) or _is_missing_literal(b):
        if _is_missing_literal(a):
            other, kind = b, MIRROR[kind]
        else:
            other = a
        if kind in (exp.LT, exp.GTE):
            said = "SAS: nothing is lower than a missing value"
        elif blank:
            said = "SAS: a blank text is missing"
        else:
            said = "SAS: . is a missing value, so this tests for one"
        return _against_missing(kind, other, types), said
    a, b = a.copy(), b.copy()
    a_set, b_set = types.not_null(a), types.not_null(b)
    if kind is exp.EQ:
        if positive and (a_set or b_set):
            return exp.EQ(this=a, expression=b), ""
        if not (a_set or b_set):
            return equal_with_missing(a, b, join_key=_joins_tables(node))
        return exp.NullSafeEQ(this=a, expression=b), (
            "SAS: a comparison is true or false"
        )
    if kind is exp.NEQ:
        return exp.NullSafeNEQ(this=a, expression=b), (
            "SAS: ne is true when one side is missing"
        )
    if kind in (exp.LT, exp.LTE):
        return _lower(kind, a, b, a_set, b_set, positive)
    return _higher(kind, a, b, a_set, b_set, positive)


MISSING_KEY = "SAS: a missing key matches a missing key"
MISSING_EQUAL = "SAS: two missing values are equal"


def equal_with_missing(
    a: exp.Expression, b: exp.Expression, *, join_key: bool
) -> tuple[exp.Expression, str]:
    """Compares values so two missing values count as equal.

    join_key says the condition is a top-level and part of a join's on, of a
    where over a comma join, or of a subquery's where that matches its own
    table with the outer query's: the places where NULL and false both drop the
    row. There it is (a = b or (a is null and b is null)), which BigQuery runs
    as a hash join, where is not distinct from compares every pair of rows and
    a full join is refused; however long the keys are, and whether or not their
    columns say a table. Only two columns known to be of one table keep is not
    distinct from. Anywhere else the first form gives NULL instead of false for
    a missing side, so it is a is not distinct from b. Merge and hash look-ups
    call this with join_key=True for each key of their join.

    Args:
        a: The left-hand value.
        b: The right-hand value.
        join_key: True where the condition is a join key, with NULL and false
            both dropping the row.

    Returns:
        The comparison expression and a comment on how SAS treats its missing
        values.
    """
    if join_key and not _of_one_table(a, b):
        return (
            _either(
                exp.EQ(this=a.copy(), expression=b.copy()),
                exp.Paren(
                    this=exp.And(this=_is_null(a), expression=_is_null(b))
                ),
            ),
            MISSING_KEY,
        )
    return exp.NullSafeEQ(this=a, expression=b), MISSING_EQUAL


def _of_one_table(a: exp.Expression, b: exp.Expression) -> bool:
    """Tells whether both sides read columns of one table.

    Args:
        a: The first side of a comparison.
        b: The second side of a comparison.

    Returns:
        True where a and b have columns and every one is written with the same
        table.
    """
    columns = [*a.find_all(exp.Column), *b.find_all(exp.Column)]
    return bool(columns) and (
        all(c.table for c in columns)
        and len({c.table.lower() for c in columns}) == 1
    )


def _joins_tables(node: exp.Expression) -> bool:
    """Tells whether a comparison is part of a join's matching.

    Args:
        node: The comparison to check.

    Returns:
        True where node is a top-level and part of a join's on, or of the where
        of a select with a comma join, or of a subquery's where that matches a
        column of the outer query with one of its own.
    """
    current = node
    while isinstance(current.parent, (exp.Paren, exp.And)):
        current = current.parent
    parent = current.parent
    if isinstance(parent, exp.Join):
        return current.arg_key == "on"
    if isinstance(parent, exp.Where) and isinstance(parent.parent, exp.Select):
        select = parent.parent
        return any(
            not join.args.get("on") and not join.args.get("using")
            for join in select.args.get("joins") or []
        ) or _matches_outer_query(node, select)
    return False


def _sources(select: exp.Select) -> set[str]:
    """Lists the names a select gives the tables it reads.

    Args:
        select: The select whose table names are wanted.

    Returns:
        The lowercased names that the from and join clauses give its tables.
    """
    clauses = [
        select.args.get("from_") or select.args.get("from"),
        *(select.args.get("joins") or []),
    ]
    return {
        clause.this.alias_or_name.lower()
        for clause in clauses
        if clause is not None
        and isinstance(clause.this, (exp.Table, exp.Subquery))
    }


def _matches_outer_query(node: exp.Expression, select: exp.Select) -> bool:
    """Tells whether a comparison links to an enclosing query.

    Args:
        node: The comparison in the where clause of select.
        select: The select whose where clause holds node.

    Returns:
        True where the two sides are a column of an enclosing query and one of
        select's own columns.
    """
    own = _sources(select)
    outer: set[str] = set()
    enclosing = select.find_ancestor(exp.Select)
    while enclosing is not None:
        outer |= _sources(enclosing)
        enclosing = enclosing.find_ancestor(exp.Select)
    outer -= own

    def kinds(side: exp.Expression) -> set[str]:
        """Labels each column in an expression as own or outer.

        A column with no qualifier, or one qualified by a name in own or outer,
        is counted. Qualifiers in outer give 'outer'; all others give 'own'.

        Args:
            side: The expression whose columns are classified.

        Returns:
            The set of 'own' and 'outer' labels, one for each matching column.
        """
        return {
            "outer" if column.table.lower() in outer else "own"
            for column in side.find_all(exp.Column)
            if not column.table or column.table.lower() in own | outer
        }

    left, right = kinds(node.this), kinds(node.expression)
    return ("outer" in left and "own" in right) or (
        "own" in left and "outer" in right
    )


def _is_null(node: exp.Expression) -> exp.Expression:
    """Builds a test that an expression is NULL.

    Args:
        node: The expression to test.

    Returns:
        An IS NULL test on a copy of node.
    """
    return exp.Is(this=node.copy(), expression=exp.Null())


def _lower(
    kind: type[exp.Expression],
    a: exp.Expression,
    b: exp.Expression,
    a_set: bool,
    b_set: bool,
    positive: bool,
) -> tuple[exp.Expression, str]:
    """Builds SAS's less-than test, where missing is lowest.

    A missing a is lower than any b.

    Args:
        kind: The comparison class, LT or LTE.
        a: The left-hand expression.
        b: The right-hand expression.
        a_set: True where a is never missing.
        b_set: True where b is never missing.
        positive: True where a NULL answer counts as false.

    Returns:
        The answer expression and a comment saying a missing value is lower
        than any other.
    """
    base = kind(this=a, expression=b)
    if a_set:
        return _settle(base, b_set, positive)
    extra = _is_null(a)
    if kind is exp.LT and not b_set:
        extra = _both(extra, exp.Not(this=_is_null(b)))
    answer = _either(base, extra)
    if not (positive or b_set):
        answer = _two_valued(answer)
    return answer, LOWER_THAN_ANY


def _higher(
    kind: type[exp.Expression],
    a: exp.Expression,
    b: exp.Expression,
    a_set: bool,
    b_set: bool,
    positive: bool,
) -> tuple[exp.Expression, str]:
    """Builds SAS's greater-than test, where missing is lowest.

    A missing b is lower than any a.

    Args:
        kind: The comparison class, GT or GTE.
        a: The left-hand expression.
        b: The right-hand expression.
        a_set: True where a is never missing.
        b_set: True where b is never missing.
        positive: True where a NULL answer counts as false.

    Returns:
        The answer expression and a comment saying a missing value is lower
        than any other.
    """
    base = kind(this=a, expression=b)
    if b_set:
        return _settle(base, a_set, positive)
    extra = _is_null(b)
    if kind is exp.GT and not a_set:
        extra = _both(extra, exp.Not(this=_is_null(a)))
    answer = _either(base, extra)
    if not (positive or a_set):
        answer = _two_valued(answer)
    return answer, LOWER_THAN_ANY


def _settle(
    base: exp.Expression, other_set: bool, positive: bool
) -> tuple[exp.Expression, str]:
    """Builds a comparison where one side is never missing.

    Args:
        base: The comparison expression already built.
        other_set: True where the other side is never missing.
        positive: True where a NULL answer counts as false.

    Returns:
        The comparison, made two-valued where needed, and its comment, which is
        empty when none is needed.
    """
    if positive or other_set:
        return base, ""
    return _two_valued(base), "SAS: a comparison is true or false"


def _against_missing(
    kind: type[exp.Expression], other: exp.Expression, types: Types
) -> exp.Expression:
    """Gives SAS's answer for a comparison with a missing value.

    Where the answer is a constant TRUE or FALSE, it records the columns the
    other side read, so the trail is kept.

    Args:
        kind: The comparison class of the node.
        other: The expression compared with the missing value.
        types: Type information, which this function does not use.

    Returns:
        The answer for the comparison against a missing value.
    """
    if kind is exp.EQ or kind is exp.LTE:
        return _no_value(other)
    if kind is exp.NEQ or kind is exp.GT:
        return _a_value(other)
    answer = exp.false() if kind is exp.LT else exp.true()
    answer.meta[READ] = [c.copy() for _, c in all_columns(other)]
    return answer


# the columns a test read whose answer SQL gives as TRUE or FALSE
READ = "sas_read"


def all_columns(
    tree: exp.Expression,
) -> Iterator[tuple[exp.Expression, exp.Column]]:
    """Yields each column a tree reads, even where SQL hides it.

    A column that a rewrite replaced with TRUE or FALSE is still reported, with
    the constant that replaced it as its place.

    Args:
        tree: The expression tree to read.

    Yields:
        Pairs of (place, column), where place is the node the column sits at,
        or the TRUE or FALSE that replaced it.
    """
    for node in tree.find_all(exp.Column, exp.Boolean):
        if isinstance(node, exp.Column):
            yield node, node
        else:
            yield from ((node, c) for c in node.meta.get(READ, ()))


def _is_blank_text(node: exp.Expression) -> bool:
    """Tells whether a node is a text literal of only blanks.

    Args:
        node: The expression to check.

    Returns:
        True where node is a string literal holding nothing but spaces.
    """
    return (
        isinstance(node, exp.Literal)
        and node.is_string
        and not node.name.strip(" ")
    )


def _between(node: exp.Between, positive: bool, types: Types) -> None:
    """Rewrites BETWEEN as two comparisons that follow SAS.

    A bound that may be missing is compared on its own, so SAS's missing-value
    rules apply to each side.

    Args:
        node: The BETWEEN node to rewrite in place.
        positive: True where a NULL answer counts as false.
        types: Type information used to tell which bounds are never missing.
    """
    low, high = node.args["low"], node.args["high"]
    if types.not_null(low) and types.not_null(high):
        if not positive:
            new = _two_valued(node.copy())
            node.replace(new)
            note(new, "SAS: a comparison is true or false")
        return
    value = node.this
    both = _both(
        exp.GTE(this=value.copy(), expression=low.copy()),
        exp.LTE(this=value.copy(), expression=high.copy()),
    )
    node.replace(both)
    for part in both.find_all(exp.GTE, exp.LTE):
        new, said = _compare(part, _where_kind(part), types)
        part.replace(new)
        if said:
            note(new, said)


def _in_query(node: exp.In, positive: bool, types: Types) -> None:
    """Rewrites an `in (select ...)` to SAS missing-value rules.

    SAS matches a missing value to a missing value, where SQL's in is unknown.
    A guard for a missing value is added only where the test can be missing. A
    list that can move to a CTE is moved there. Otherwise it is written again
    where it stands, and any outer reference the SAS made is kept in both
    copies.

    Args:
        node: The `in` expression to rewrite, changed in place.
        positive: True for `in`, False for `not in`.
        types: Type knowledge of the query, used to see what cannot be missing.

    Raises:
        Refused: The select has other than one column, or selects `*`.
    """
    subquery = node.args["query"]
    inner = subquery.this if isinstance(subquery, exp.Subquery) else subquery
    columns = inner.selects
    if len(columns) != 1 or isinstance(columns[0].unnest(), exp.Star):
        raise Refused("in (select ...) with other than one column")
    left = node.this
    if types.not_null(left) or types.not_null(columns[0].unalias()):
        if not positive:
            new = _two_valued(node.copy())
            node.replace(new)
            note(new, "SAS: a comparison is true or false")
        return
    value = types.made(IN_VALUE)
    if _can_be_a_cte(node, inner):
        name = _add_cte(node, inner, types)
        member = exp.In(
            this=left.copy(), query=exp.select(value).from_(name).subquery()
        )
        missing = exp.Exists(
            this=exp.select("1").from_(name).where(_is_null(exp.column(value)))
        )
    else:
        member = exp.In(
            this=left.copy(),
            query=exp.select(value).from_(_listed(inner, types)).subquery(),
        )
        missing = exp.Exists(
            this=exp.select("1")
            .from_(_listed(inner, types))
            .where(_is_null(exp.column(value)))
        )
    new = _either(
        member if positive else _two_valued(member),
        exp.Paren(this=exp.And(this=_is_null(left), expression=missing)),
    )
    node.replace(new)
    note(new, IN_MISSING)


IN_MISSING = "SAS: a missing value in the list matches a missing value"


def _named(inner: exp.Expression, types: Types) -> exp.Expression:
    """Copies a list, naming its one column with a made name.

    Args:
        inner: The select whose one column is to be named.
        types: Type knowledge of the query, used to make the name.

    Returns:
        A copy of the select whose one column carries the made alias.
    """
    value = types.made(IN_VALUE)
    named = inner.copy()
    item = named.selects[0]
    if isinstance(item, exp.Alias):
        item.set("alias", exp.to_identifier(value))
    else:
        item.replace(exp.alias_(item.copy(), value))
    return named


def _listed(inner: exp.Expression, types: Types) -> exp.Expression:
    """Wraps a list as a derived table with a made alias.

    Both reads of the list become one, since SQLFluff takes a table named in
    the query and in a plain subquery of it for a duplicate.

    Args:
        inner: The select that forms the list.
        types: Type knowledge of the query, used to make the alias.

    Returns:
        A subquery holding the named list, under a made alias.
    """
    return exp.Subquery(this=_named(inner, types), alias=types.made(IN_TABLE))


def _can_be_a_cte(node: exp.In, inner: exp.Expression) -> bool:
    """True where a list can move to a CTE without change.

    Checks that the query is a select, the node is not inside a CTE, no table
    name is shared between the list and the query, and each column is qualified
    by a table the list reads or is one the list selects.

    Args:
        node: The `in` expression being rewritten.
        inner: The select that forms the list.

    Returns:
        True where the list can move to the top of the query unchanged.
    """
    root = node.root()
    if not isinstance(root, exp.Select) or node.find_ancestor(exp.CTE):
        return False
    if inner.find(exp.With):
        return False
    inside = {id(t) for t in inner.find_all(exp.Table)}
    outside = {
        t.alias_or_name.lower()
        for t in root.find_all(exp.Table)
        if id(t) not in inside
    }
    own = {
        t.alias_or_name.lower()
        for t in inner.find_all(exp.Table, exp.Subquery)
    }
    if own & outside:
        return False
    selected = {
        c.name.lower()
        for item in inner.selects
        for c in item.find_all(exp.Column)
    }
    return all(
        c.table.lower() in own if c.table else c.name.lower() in selected
        for c in inner.find_all(exp.Column)
        if not isinstance(c.this, exp.Star)
    )


def _add_cte(node: exp.In, inner: exp.Expression, types: Types) -> str:
    """Moves a list into a CTE of the query and returns its name.

    Args:
        node: The `in` expression whose list is being moved.
        inner: The select that forms the list.
        types: Type knowledge of the query, used to make the CTE name.

    Returns:
        The name given to the new CTE.
    """
    name = types.made(IN_CTE, each_time=True)
    node.root().with_(name, as_=_named(inner, types), copy=False)
    return name


def _in_list(node: exp.In, positive: bool, types: Types) -> None:
    """Rewrites a literal `in` list to SAS missing-value rules.

    A missing or blank item is kept out of the `in` and matches a missing value
    instead. A `not in` with no such item is made two-valued.

    Args:
        node: The `in` expression to rewrite, changed in place.
        positive: True for `in`, False for `not in`.
        types: Type knowledge of the query; unused here.
    """
    items = node.expressions
    if not items:
        return
    missing = [i for i in items if _is_missing_literal(i) or _is_blank_text(i)]
    kept = [i.copy() for i in items if i not in missing]
    value = node.this
    if not kept:
        node.replace(_no_value(value))
        return
    answer: exp.Expression = exp.In(this=value.copy(), expressions=kept)
    if missing:
        answer = _either(answer, _no_value(value))
        said = "SAS: a missing value in the list matches a missing value"
    elif not positive:
        answer = _two_valued(answer)
        said = "SAS: a comparison is true or false"
    else:
        said = ""
    node.replace(answer)
    if said:
        note(answer, said)


def _like(node: exp.Expression, positive: bool) -> None:
    """Makes `not like` keep a missing text, as SAS does.

    A missing text matches no pattern, and `not like` is the opposite, so `not
    like` keeps it. A positive `like` needs no change.

    Args:
        node: The LIKE expression, possibly inside an ESCAPE.
        positive: True for `like`, False for `not like`.
    """
    target = node.parent if isinstance(node.parent, exp.Escape) else node
    if positive:
        return
    plain = target.copy()
    like = plain.this if isinstance(plain, exp.Escape) else plain
    negated = bool(like.args.get("negate"))
    like.set("negate", False)
    new = _two_valued(plain)
    if negated:
        new = exp.Not(this=new)
    target.replace(new)
    note(new, "SAS: a comparison is true or false")


def _number_of(node: exp.Expression) -> float | None:
    """Returns the value of a written number, or None.

    Args:
        node: The expression to read, possibly wrapped or negated.

    Returns:
        The number with its sign, or None if it is not a written number.
    """
    node = _unwrap(node)
    if isinstance(node, exp.Neg):
        value = _number_of(node.this)
        return None if value is None else -value
    if isinstance(node, exp.Literal) and not node.is_string:
        return float(node.name)
    return None


def _missing_number() -> exp.Expression:
    """Returns a NULL of type double, standing for SAS missing.

    Returns:
        A NULL cast to double.
    """
    return exp.cast(exp.Null(), "double")


def _division(tree: exp.Expression, types: Types) -> None:
    """Makes division and mod by zero missing, as SAS does.

    DuckDB gives inf or NaN and BigQuery an error where SAS gives a missing
    value for a division by zero, `mod` included.

    Args:
        tree: The expression tree to rewrite, changed in place.
        types: Type knowledge of the query; unused here.
    """
    for node in list(tree.find_all(exp.Div, exp.Mod)):
        divisor = _number_of(node.expression)
        if divisor is not None and divisor != 0:
            continue
        if divisor == 0:
            missing = _missing_number()
            node.replace(missing)
            note(missing, "SAS: dividing by zero gives a missing value")
            continue
        node.set(
            "expression",
            exp.Nullif(
                this=node.expression.copy(), expression=exp.Literal.number(0)
            ),
        )
        note(node, "SAS: dividing by zero gives a missing value")


def _undefined_results(tree: exp.Expression, types: Types) -> None:
    """Makes sqrt and power with no real answer missing.

    A negative sqrt, a negative base to a non-whole power, and zero to a
    negative power give NaN, inf or an error where SAS gives a missing value. A
    guard is written only where the numbers written out leave the case
    possible.

    Args:
        tree: The expression tree to rewrite, changed in place.
        types: Type knowledge of the query; unused here.
    """
    for node in list(tree.find_all(exp.Sqrt, exp.Pow)):
        if isinstance(node, exp.Sqrt):
            bad = _lower_than(node.this, 0)
        else:
            bad = _power_is_undefined(node.this, node.expression)
        if bad is None:
            continue
        if isinstance(bad, exp.Boolean):
            new = _missing_number()
        else:
            new = exp.Case(
                ifs=[exp.If(this=bad, true=_missing_number())],
                default=node.copy(),
            )
        node.replace(new)
        note(new, "SAS: where there is no real answer the value is missing")


def _lower_than(node: exp.Expression, limit: int) -> exp.Expression | None:
    """Tests if node is below limit, or None if it never is.

    Args:
        node: The expression to compare.
        limit: The number to compare against.

    Returns:
        A true literal or a less-than test, or None where a written number is
        not below limit.
    """
    value = _number_of(node)
    if value is not None:
        return exp.true() if value < limit else None
    return exp.LT(this=node.copy(), expression=exp.Literal.number(limit))


def _power_is_undefined(
    base: exp.Expression, exponent: exp.Expression
) -> exp.Expression | None:
    """Tests when base ** exponent has no real answer.

    Args:
        base: The base of the power.
        exponent: The exponent of the power.

    Returns:
        A test that the power has no answer, or None where it always has one.
    """
    low, power = _number_of(base), _number_of(exponent)
    if low is not None and low > 0:
        return None
    if low is not None and power is not None:
        undefined = (low < 0 and power != int(power)) or (
            low == 0 and power < 0
        )
        return exp.true() if undefined else None
    cases = []
    if power is None or power != int(power):
        negative = exp.LT(this=base.copy(), expression=exp.Literal.number(0))
        if power is None:
            negative = _both(
                negative,
                exp.NEQ(
                    this=exponent.copy(),
                    expression=exp.Floor(this=exponent.copy()),
                ),
            )
        cases.append(negative)
    if power is None or power < 0:
        zero = exp.EQ(this=base.copy(), expression=exp.Literal.number(0))
        if power is None:
            zero = _both(
                zero,
                exp.LT(this=exponent.copy(), expression=exp.Literal.number(0)),
            )
        cases.append(zero)
    if not cases:
        return None
    return cases[0] if len(cases) == 1 else _either(*cases)


def _concatenation(tree: exp.Expression, types: Types) -> None:
    """Makes a missing text join as blank, as SAS does.

    SQL gives NULL where SAS joins a missing text as a blank. `trim` of a
    missing text is one blank, not none.

    Args:
        tree: The expression tree to rewrite, changed in place.
        types: Type knowledge of the query, used to skip numbers and sides that
            are never null.
    """
    for node in list(tree.find_all(exp.DPipe)):
        for key in ("this", "expression"):
            side = node.args[key]
            if (
                isinstance(side, (exp.Literal, exp.DPipe))
                or types.is_number(side)
                or types.not_null(side)
            ):
                continue
            blank = " " if isinstance(side, exp.Trim) else ""
            node.set(
                key,
                exp.Coalesce(
                    this=side.copy(), expressions=[_string_literal(blank)]
                ),
            )
            note(node, "SAS: a missing text joins as a blank")


def _made_text(node: exp.Expression) -> exp.Expression:
    """Trims made text and makes blank text NULL, as staging does.

    Text a query makes has no trailing blanks, and is NULL where blank, the
    same as text read in staging.

    Args:
        node: The text expression the query makes.

    Returns:
        The trimmed text, NULL where it is blank.
    """
    return exp.Nullif(this=_rtrim(node), expression=_string_literal(""))


def _text_values(tree: exp.Expression, types: Types) -> None:
    """Applies staging's rule to text a query makes.

    A missing text is NULL, so text a query makes follows staging's rule. A
    blank text used as a value is NULL. `substr` and `||` can give a blank, so
    their answer is trimmed and NULL when blank. Other texts come from columns
    that already follow the rule.

    Args:
        tree: The expression tree to rewrite, changed in place.
        types: Type knowledge of the query; unused here.
    """
    for node in list(tree.find_all(exp.Literal)):
        if node.is_string and _gives_value(node):
            trimmed = node.name.rstrip(" ")
            if not trimmed:
                _drop_blank(node)
            elif trimmed != node.name:
                node.replace(_string_literal(trimmed))
    for node in list(tree.find_all(exp.Substring, exp.DPipe)):
        if not isinstance(node.parent, exp.DPipe):
            node.replace(_made_text(node.copy()))


def _drop_blank(node: exp.Literal) -> None:
    """Makes a blank text NULL, or drops it from a coalesce.

    A blank text used as a value is NULL. Inside `coalesce` it is no value, so
    it is removed.

    Args:
        node: The blank string literal to replace or remove.
    """
    parent = node.parent
    if isinstance(parent, exp.Coalesce):
        rest = [e for e in (parent.this, *parent.expressions) if e is not node]
        if len(rest) == 1:
            parent.replace(rest[0].copy())
        else:
            parent.set("this", rest[0].copy())
            parent.set("expressions", [e.copy() for e in rest[1:]])
    else:
        node.replace(exp.cast(exp.Null(), "varchar"))


def _gives_value(node: exp.Expression) -> bool:
    """True where node is a value the query hands on.

    Args:
        node: The expression to check.

    Returns:
        True where the node is a select column, a case branch, or a coalesce
        argument.
    """
    parent = node.parent
    return (
        isinstance(parent, (exp.Alias, exp.Select, exp.Coalesce))
        or (isinstance(parent, exp.If) and node.arg_key == "true")
        or (isinstance(parent, exp.Case) and node.arg_key == "default")
    )


def _sort_order(tree: exp.Expression, types: Types) -> None:
    """Makes missing values sort lowest, as SAS does.

    Missing values sort first going up and last going down.

    Args:
        tree: The expression tree whose ordering is changed, in place.
        types: Type knowledge of the query; unused here.
    """
    for node in tree.find_all(exp.Ordered):
        node.set("nulls_first", not node.args.get("desc"))


def _boolean_values(tree: exp.Expression, types: Types) -> None:
    """Makes a comparison used as a value 1 or 0, as SAS does.

    A comparison used as a value is 1 or 0 in SAS. Comparisons that are already
    inside an ESCAPE or are not values are left as they are.

    Args:
        tree: The expression tree to rewrite, changed in place.
        types: Type knowledge of the query; unused here.
    """
    for node in reversed(list(tree.find_all(*BOOLEANS))):
        if isinstance(node.parent, exp.Escape) or not _is_value(node):
            continue
        case = exp.Case(
            ifs=[exp.If(this=node.copy(), true=exp.Literal.number(1))],
            default=exp.Literal.number(0),
        )
        node.replace(case)
        note(case, "SAS: a comparison is 1 or 0")


def _is_value(node: exp.Expression) -> bool:
    """Whether a boolean node is used as a value.

    Args:
        node: The expression to check, which may sit inside brackets or an
            escape.

    Returns:
        True where the node stands as a value on its own, not as a condition or
        as part of a larger expression.
    """
    current = node
    while isinstance(current.parent, (exp.Paren, exp.Escape)):
        current = current.parent
    parent = current.parent
    if parent is None or isinstance(
        parent, (exp.Connector, exp.Not, exp.Where, exp.Having)
    ):
        return False
    if isinstance(parent, exp.Coalesce):
        return not isinstance(parent.expressions[-1], exp.Boolean)
    if isinstance(parent, exp.Join):
        return current.arg_key != "on"
    if isinstance(parent, exp.If):
        return current.arg_key != "this"
    return True


def _functions(tree: exp.Expression, types: Types) -> None:
    """Rewrites SAS function calls to their SQL forms in place.

    Args:
        tree: The expression tree whose function calls are rewritten.
        types: What the query proves about its columns, used to choose each SQL
            form.

    Raises:
        Refused: A function has no certain SQL form yet.
    """
    for node in reversed(list(tree.find_all(exp.Func))):
        if node.meta.get(sas_functions.BUILT):
            continue
        know = _Know(types, node)
        if isinstance(node, exp.Anonymous) and node.name == "sas_cutlength":
            new = sas_functions.cut_length(list(node.expressions), know)
        elif isinstance(node, exp.Anonymous):
            new = sas_functions.translate(
                node.name, list(node.expressions), know
            )
        elif type(node) in TYPED_CALLS:
            new = sas_functions.translate(
                TYPED_CALLS[type(node)], _typed_args(node), know
            )
        elif isinstance(node, exp.Trim) and not node.args.get("position"):
            new = _rtrim(node.this.copy())
        elif isinstance(node, ALLOWED) or isinstance(node, NOT_CALLS):
            continue
        else:
            raise Refused(
                f"the function {node.sql_name().lower()} has no certain SQL "
                "form yet"
            )
        node.replace(new)


def _is_date_value(node: exp.Expression) -> bool:
    """Whether a node is a date whatever the columns are.

    Args:
        node: The expression to check.

    Returns:
        True where the node is a date literal, a date function or the current
        date.
    """
    node = _unwrap(node)
    return (
        isinstance(node, exp.CurrentDate)
        or node.meta.get(sas_functions.KIND) == sas_functions.DATE
        or (
            isinstance(node, exp.Cast)
            and node.to.this == exp.DataType.Type.DATE
        )
    )


def _dates(tree: exp.Expression, types: Types) -> None:
    """Marks date columns and rewrites date subtraction in days.

    A column the code uses as a date is one that a date function takes, or that
    sits in a comparison, between, in or subtraction beside a date value; every
    use of the name is marked, for the report. A date minus a date is written
    as sas_datediff in days: DuckDB gives a number and BigQuery an INTERVAL.
    Where a side is not known to be a date the subtraction stays as it is. A
    date beside a datetime in a subtraction or an addition is refused: days and
    seconds are not one unit.

    Args:
        tree: The expression tree whose date columns and subtractions are
            found.
        types: What the query proves about its columns, used to decide which
            sides are dates.

    Raises:
        Refused: A date and a datetime are combined in one subtraction or
            addition.
    """
    for node in tree.find_all(exp.Sub, exp.Add):
        if {_time_kind(node.this), _time_kind(node.expression)} == {
            "date",
            "datetime",
        }:
            raise Refused(
                "a date and a datetime in one sum: a date is a number of "
                "days and a datetime of seconds, which SAS adds or "
                "subtracts as two plain numbers"
            )
    names = {
        c.name.lower()
        for c in tree.find_all(exp.Column)
        if c.meta.get(sas_functions.IS_DATE)
    }
    for node in tree.find_all(*COMPARISONS, exp.Between, exp.In, exp.Sub):
        sides = _sides(node)
        if any(_is_date_value(side) for side in sides):
            names.update(
                side.name.lower()
                for side in map(_unwrap, sides)
                if isinstance(side, exp.Column)
            )
    for column in tree.find_all(exp.Column):
        if column.name.lower() in names:
            column.meta[sas_functions.IS_DATE] = True

    def known(node: exp.Expression) -> bool:
        """True if a node is a named column or a date value.

        The node is unwrapped first. A column counts when its name is in names,
        which comes from the enclosing scope. Any other node counts only as a
        date value.

        Args:
            node: The expression to test.

        Returns:
            True when the node is a column whose name is in names, or a date
            value.
        """
        node = _unwrap(node)
        if isinstance(node, exp.Column):
            return node.name.lower() in names
        return _is_date_value(node)

    for node in reversed(list(tree.find_all(exp.Sub))):
        if known(node.this) and known(node.expression):
            node.replace(
                sas_functions.days_between(node.expression, node.this)
            )


def _sides(node: exp.Expression) -> list[exp.Expression]:
    """Lists the operands of a comparison, between or in.

    Args:
        node: The comparison, between or in expression.

    Returns:
        The operands of the node, with the tested value first.
    """
    if isinstance(node, exp.Between):
        return [node.this, node.args["low"], node.args["high"]]
    if isinstance(node, exp.In):
        return [node.this, *node.expressions]
    return [node.this, node.expression]


def _typed_args(node: exp.Expression) -> list[exp.Expression]:
    """Collects a call's arguments in sqlglot's own order.

    The arguments of a call sqlglot read as one of its own, in order.

    Args:
        node: The call expression whose arguments are gathered.

    Returns:
        The arguments found under the argument keys the call type declares, in
        order.
    """
    found = []
    for key in node.arg_types:
        value = node.args.get(key)
        if isinstance(value, list):
            found.extend(value)
        elif isinstance(value, exp.Expression):
            found.append(value)
    return found


def _brackets(tree: exp.Expression, types: Types) -> None:
    """Removes brackets the tree's place shows are not needed.

    Takes out the brackets that _grouped put where the place in the tree shows
    they are not needed: beside a comma, where, having, on, when, another
    bracket, or an and or or that binds no tighter.

    Args:
        tree: The expression tree whose added brackets are removed.
        types: What the query proves about its columns; part of the shared pass
            signature and not used here.
    """
    for bracket in list(tree.find_all(exp.Paren)):
        if not bracket.meta.get("sas_bracket"):
            continue
        parent, inner = bracket.parent, bracket.this
        if isinstance(parent, exp.Connector):
            drop = not (
                isinstance(parent, exp.And) and isinstance(inner, exp.Or)
            )
        else:
            drop = isinstance(
                parent, (exp.Where, exp.Having, exp.Coalesce, exp.Paren)
            ) or (
                isinstance(parent, (exp.If, exp.Join))
                and bracket.arg_key in ("this", "on")
            )
        if drop:
            bracket.replace(inner)


def _is_not_null(tree: exp.Expression, types: Types) -> None:
    """Rewrites `not x is null` into `x is not null`.

    sqlglot would otherwise print `x is not null` as `not x is null`.

    Args:
        tree: The expression tree whose negated null tests are rewritten.
        types: What the query proves about its columns; part of the shared pass
            signature and not used here.
    """
    for node in list(tree.find_all(exp.Not)):
        test = node.this
        if isinstance(test, exp.Is) and isinstance(test.expression, exp.Null):
            node.replace(
                exp.Is(
                    this=test.this.copy(),
                    expression=exp.Not(this=exp.Null()),
                )
            )


RULES: dict[str, Callable[[exp.Expression, Types], None]] = {
    "functions": _functions,
    "dates": _dates,
    "simple case": _simple_case,
    "trailing blanks": _trailing_blanks,
    "comparisons": _comparisons,
    "division": _division,
    "undefined results": _undefined_results,
    "text values": _text_values,
    "concatenation": _concatenation,
    "boolean values": _boolean_values,
    "sort order": _sort_order,
    "brackets": _brackets,
    "is not null": _is_not_null,
}
