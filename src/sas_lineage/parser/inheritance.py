"""What a column gets from the column it is copied from, unchanged.

`RULES` holds what each kind of step carries: working rules from general
knowledge of SAS, not proven in SAS. A hop says which row it is (`how`);
one that says none carries nothing. What is carried has the evidence
`copy`, the weakest, so any stated value replaces it.
"""

import re
from collections import ChainMap
from collections.abc import Callable, Container, Iterable, Iterator, Mapping
from typing import NamedTuple

from sqlglot import exp

from sas_lineage.models import Column, Kind, LineageChain, Taking
from sas_lineage.parser.column_kinds import kind_of
from sas_lineage.parser.column_types import FACTS, Source, saw, stated
from sas_lineage.translator.steps import Step, library_of


class Rule(NamedTuple):
    """How one kind of hop carries facts to the column it copies into.

    The facts are the ones it passes on. A rule that is only creating
    passes them only into a table that is not there yet, and a shown-only
    rule passes a format that is only shown, with no kind.
    """

    facts: tuple[str, ...]
    only_creating: bool = False  # nothing into a table that is there
    shown_only: bool = False  # the format is shown and gives no kind


# Where a step has several inputs, the first that states a fact gives it.
RULES = {
    # PROC SORT, SET, MERGE, UPDATE, a rename, `select x as y`, and the
    # first query of UNION and the other set operators
    Taking.COPY: Rule(FACTS),
    # A later query of a set operator: it only counts for the length
    Taking.LATER: Rule(("length",)),
    # PROC APPEND: those of the base table
    Taking.APPEND: Rule(FACTS, only_creating=True),
    # A DATA step with `format _all_;`
    Taking.UNFORMATTED: Rule(("data_type", "length", "label")),
    # `y = x` in a DATA step
    Taking.ASSIGNMENT: Rule(("data_type", "length")),
    # PROC MEANS or SUMMARY max=, min=, mean=, sum=
    Taking.SUMMARY: Rule(("format",), shown_only=True),
    # A plain mapping that does not say which step it is: what every row
    # that copies a value agrees on
    Taking.UNTOLD: Rule(("data_type", "length")),
}


class _Held(NamedTuple):
    """One settled or stated value of a column fact, with its evidence.

    A value of None means the fact is stated but is not one value, so it
    stays unsettled. The shown flag marks a format that is only shown.
    """

    value: str | int | None  # None: stated, but not one value
    shown_only: bool = False


_UNSETTLED = _Held(None)
_Values = dict[tuple[str, str], _Held]  # (column id, fact)
_Groups = dict[str, list[list[LineageChain]]]


def carry(
    hops: Iterable[LineageChain],
    columns: Mapping[str, Column],
    writers: Iterable[tuple[str, str]],
) -> set[str]:
    """Settle what each column gets through plain copies.

    See on each column what reaches it through plain copies, over every
    hop to a fixed point, so that no order of files matters.

    Args:
        hops: The lineage hops of every job in scope.
        columns: The columns, by column id.
        writers: Pairs of a job id and the table it writes.

    Returns:
        The ids of the columns whose format was only shown to them.
    """
    groups = _groups(hops, columns)
    held = _own_statements(columns, writers)
    own = frozenset(held)
    for circle in _circles(groups):
        _settle(circle, groups, own, held)
    shown = set()
    for (column_id, fact), (value, shown_only) in held.items():
        if value is None or (column_id, fact) in own:
            continue
        saw(columns[column_id], Source.COPY, **{fact: value})
        if shown_only:
            shown.add(column_id)
    return shown


def _circles(groups: _Groups) -> list[list[str]]:
    """Group the copied-into columns into circles, sources first.

    The columns that are copied into, sources before what they feed. Each
    is alone in its list, unless copies lead round from it to itself: such
    a circle is one list (Tarjan's strongly connected components).

    Args:
        groups: The hops of each copied-into column, as from ``_groups``.

    Returns:
        One list per circle, in an order where sources come first.
    """
    found: list[list[str]] = []
    reached: dict[str, int] = {}
    low: dict[str, int] = {}
    path: list[str] = []
    on_path: set[str] = set()

    def sources(column: str) -> Iterator[str]:
        """The columns that feed one column, among those copied into.

        Args:
            column: The column whose sources to list.

        Returns:
            An iterator over the ids of those source columns.
        """
        return iter(
            [
                hop.source_column_id
                for step in groups[column]
                for hop in step
                if hop.source_column_id in groups
            ]
        )

    for start in groups:
        if start in reached:
            continue
        work = [(start, sources(start))]
        while work:
            column, ahead = work[-1]
            if column not in reached:
                reached[column] = low[column] = len(reached)
                path.append(column)
                on_path.add(column)
            for source in ahead:
                if source not in reached:
                    work.append((source, sources(source)))
                    break
                if source in on_path:
                    low[column] = min(low[column], reached[source])
            else:
                work.pop()
                if work:
                    below = work[-1][0]
                    low[below] = min(low[below], low[column])
                if low[column] == reached[column]:
                    circle = []
                    while not circle or circle[-1] != column:
                        circle.append(path.pop())
                    on_path.difference_update(circle)
                    found.append(circle)
    return found


def _settle(
    circle: list[str],
    groups: _Groups,
    own: Container[tuple[str, str]],
    held: _Values,
) -> None:
    """Settle the values of one circle of columns from settled sources.

    Take the values of ``circle`` from sources that are settled. In a
    true circle a value needs a round per column; what still moves after
    that goes round and satisfies no answer, so it stays unsettled.

    Args:
        circle: The ids of the columns in the circle.
        groups: The hops of each copied-into column.
        own: The (column id, fact) keys that a statement states, which no
            copy replaces.
        held: The values settled so far; the settled ones are added to it.
    """
    frozen: set[tuple[str, str]] = set()
    now: _Values = {}
    feeds: dict[str, set[str]] = {}
    for column in circle:
        for hop in (h for step in groups[column] for h in step):
            feeds.setdefault(hop.source_column_id, set()).add(column)
    # Only a column whose source moved can move.
    todo = set(circle)
    while True:
        for _ in range(len(circle) + 2):
            after = _round(todo, groups, own, ChainMap(now, held))
            after |= {k: _UNSETTLED for k in frozen if k[0] in todo}
            keys = [(column, fact) for column in todo for fact in FACTS]
            moved = {k for k in keys if now.get(k) != after.get(k)}
            for key in moved:
                if key in after:
                    now[key] = after[key]
                else:
                    del now[key]
            todo = {c for column, _ in moved for c in feeds.get(column, ())}
            if (
                not moved
                or len(circle) == 1
                and not _feeds_itself(circle[0], groups)
            ):
                held.update(now)
                return
        frozen |= moved
        todo |= {column for column, _ in moved}


def _feeds_itself(column: str, groups: _Groups) -> bool:
    """Whether a column is copied from itself.

    Args:
        column: The id of the column to check.
        groups: The hops of each copied-into column.

    Returns:
        True when one of the column's hops names the column as its source.
    """
    return any(
        hop.source_column_id == column
        for step in groups[column]
        for hop in step
    )


def _groups(
    hops: Iterable[LineageChain], columns: Mapping[str, Column]
) -> _Groups:
    """Group the copying hops of each column by the step that copies.

    Column id -> the hops of each step that copies into it, in the
    order of the step's inputs.

    Args:
        hops: The lineage hops of every job in scope.
        columns: The columns, by column id.

    Returns:
        The kept steps of each column, keyed by column id. A step with no
        copy among its hops is dropped.
    """
    hops = list(hops)
    there = {
        columns[h.mart_column_id].table_id
        for h in hops
        if h.how is not Taking.APPEND
    }
    there |= {c.table_id for c in columns.values() if c.seen or c.generated_in}
    # A step that also reaches the column by something else than a copy
    # does not make it by its assignment.
    other = {
        (h.mart_column_id, h.job_id, h.step_name)
        for h in hops
        if h.how is None
    }
    found: dict[str, dict[tuple[str, str], list[LineageChain]]] = {}
    for hop in hops:
        if hop.how is Taking.GONE:
            continue
        if hop.how is Taking.ASSIGNMENT and (
            (hop.mart_column_id, hop.job_id, hop.step_name) in other
        ):
            continue
        table = columns[hop.mart_column_id].table_id
        if hop.how and RULES[hop.how].only_creating and table in there:
            continue
        steps = found.setdefault(hop.mart_column_id, {})
        steps.setdefault((hop.job_id, hop.step_name), []).append(hop)
    return {
        column: kept
        for column, steps in found.items()
        if (
            kept := [
                s
                for s in steps.values()
                if any(h.how not in (None, Taking.LATER) for h in s)
            ]
        )
    }


def _own_statements(
    columns: Mapping[str, Column], writers: Iterable[tuple[str, str]]
) -> _Values:
    """Gather the values that the sources state for each column and fact.

    What the sources state, which no copy replaces.

    Args:
        columns: The columns, by column id.
        writers: Pairs of a job id and the table it writes.

    Returns:
        The stated value of each (column id, fact); unsettled where a
        value holds a macro reference, which only a label may keep.
    """
    wrote: dict[str, set[str]] = {}
    for job, table in writers:
        wrote.setdefault(table, set()).add(job)
    own: _Values = {}
    for column in columns.values():
        jobs = frozenset(wrote.get(column.table_id, ()))
        for fact in FACTS:
            if answer := stated(column, fact, jobs):
                value = answer.value
                unknown = fact != "label" and "&" in str(value)
                own[column.id, fact] = _Held(None if unknown else value)
    return own


def _round(
    circle: Iterable[str],
    groups: _Groups,
    own: Container[tuple[str, str]],
    now: Mapping[tuple[str, str], _Held],
) -> _Values:
    """Work out the copied facts of each column of a circle in one round.

    Args:
        circle: The ids of the columns to work out.
        groups: The hops of each copied-into column.
        own: The (column id, fact) keys that a statement states.
        now: The values as they stand before this round.

    Returns:
        The copied value of each (column id, fact) that has one this round.
    """
    after: _Values = {}
    for column_id in circle:
        copied = {
            fact: value
            for fact in FACTS
            if (column_id, fact) not in own
            and (value := _agreed(groups[column_id], fact, now))
        }
        said = {
            fact: now[column_id, fact]
            for fact in ("data_type", "format")
            if (column_id, fact) in own
        }
        _drop_contradictions(copied, said)
        for fact, value in copied.items():
            after[column_id, fact] = value
    return after


def _agreed(
    steps: list[list[LineageChain]],
    fact: str,
    now: Mapping[tuple[str, str], _Held],
) -> _Held | None:
    """What the steps into one column give for a fact.

    Each step gives the value of its first input that states the fact.
    The steps give one value, or unsettled where they differ.

    Args:
        steps: The kept steps into the column, from ``_groups``.
        fact: The fact to work out, such as ``data_type``.
        now: The values as they stand so far.

    Returns:
        The value that the steps agree on, unsettled where they differ, or
        None when no step gives one.
    """
    given = []
    for inputs in steps:
        if fact == "length":
            if length := _length(inputs, now):
                given.append(_Held(length))
            continue
        for hop in sorted(inputs, key=lambda h: h.place):
            if hop.how is None:
                continue
            rule = RULES[hop.how]
            said = now.get((hop.source_column_id, fact))
            # "" is a listing's "this column has none".
            if fact in rule.facts and said and said.value != "":
                shown = said.shown_only or (
                    fact == "format" and rule.shown_only
                )
                given.append(_Held(said.value, shown))
                break
    if not given:
        return None
    # SAS takes no notice of the case of a format.
    spellings = {
        str(v).upper() if fact == "format" and v else v: v
        for v in sorted((g.value for g in given), key=str, reverse=True)
    }
    if len(spellings) > 1:
        return _UNSETTLED
    return _Held(
        next(iter(spellings.values())), all(g.shown_only for g in given)
    )


def _first(inputs: list[LineageChain]) -> list[LineageChain]:
    """The copies among the inputs of a step.

    The copies, without what a later query of a set operator gives.

    Args:
        inputs: The hops that feed one column from one step.

    Returns:
        The hops that copy, leaving out the later queries of a set operator.
    """
    return [h for h in inputs if h.how not in (None, Taking.LATER)]


def _length(
    inputs: list[LineageChain],
    now: Mapping[tuple[str, str], _Held],
) -> str | int | None:
    """The length a column gets from its inputs.

    SET and MERGE take the length of the first input that has the column,
    whether it is known or not. A set operator takes the longest.

    Args:
        inputs: The hops that feed one column from one step.
        now: The values as they stand so far.

    Returns:
        The length, or None when it is not known.
    """

    def said(hop: LineageChain) -> str | int | None:
        """The length that the hop's source holds, if any.

        Args:
            hop: The hop whose source column to read.

        Returns:
            The length of the source column, or None when none is known.
        """
        found = now.get((hop.source_column_id, "length"))
        return found.value if found else None

    copies = _first(inputs)
    if "length" not in RULES[copies[0].how].facts:
        return None
    if not any(h.how in (None, Taking.LATER) for h in inputs):
        return said(min(copies, key=lambda h: h.place))
    lengths = [said(h) if h.how else None for h in inputs]
    return max(lengths) if all(lengths) else None


def _drop_contradictions(
    copied: dict[str, _Held], said: dict[str, _Held]
) -> None:
    """Drop a copied type or format that clashes with the other one.

    A type and a format of two kinds: a stated one replaces the copy,
    and two copies state nothing.

    Args:
        copied: The facts copied into the column; a clash marks them
            unsettled in place.
        said: The facts that the column states itself.
    """
    types = copied.get("data_type") or said.get("data_type")
    formats = copied.get("format") or said.get("format")
    if not (types and formats and types.value and formats.value):
        return
    kind = kind_of("UNKNOWN", formats.value)
    if formats.shown_only or kind is None:
        return
    if (types.value == "CHAR") != (kind is Kind.TEXT):
        for fact in ("data_type", "format"):
            if fact in copied:
                copied[fact] = _UNSETTLED


_AGGREGATES = (exp.Max, exp.Min, exp.Sum, exp.Avg)


_Origin = tuple[str, str, str]  # library, table, column


def step_copies(
    step: Step, held: Container[str] = ()
) -> Callable[[str], dict[_Origin, tuple[Taking, int]]]:
    """Map each column of a hand-written step to the columns it copies.

    For a column of a step of hand-written code: each column that its
    value is taken from unchanged, with the row of `RULES` and the input's
    place. ``held``: the columns the inputs are known to have, in lower
    case.

    Args:
        step: The step of hand-written code to read.
        held: The columns the inputs are known to have, in lower case.

    Returns:
        A function from a column name to its origins: each (library, table,
        column) it is taken from, with the row of `RULES` and the place of
        the input.
    """
    first = step.statements[0]
    words = [w.lower().rstrip(";") for w in first.text.split()[:2]]
    procedure = words[1] if words[0] == "proc" and len(words) > 1 else ""
    summary = procedure in ("means", "summary")
    if procedure == "transpose":
        return lambda name: {}
    data = first.keyword == "data"
    assigned = _assigned(step) if data else set()
    places = [(r.library.lower(), r.name.lower()) for r in step.inputs]
    every, copied = _Copied(True, summary, {}), _Copied(data, summary, {})

    def how(column: str, name: str) -> Taking:
        """The row of `RULES` that a copy of one column takes.

        Args:
            column: The column the value lands in, from the origin.
            name: The column of the step that is read.

        Returns:
            The row of `RULES` that the copy takes.
        """
        if summary:
            return Taking.SUMMARY
        if procedure == "append":
            return Taking.APPEND
        if data and (
            name in assigned
            or (column != name and not _renames(step, column, name))
        ):
            return Taking.ASSIGNMENT
        return Taking.COPY

    def of(name: str) -> dict[_Origin, tuple[Taking, int]]:
        """The origins of one column of the step, with their rows.

        Args:
            name: The column of the step to read.

        Returns:
            Each origin with its row of `RULES` and the place of its input.
        """
        name = name.lower()
        # An assignment leaves a column that was read as it was.
        if name in assigned and name in held:
            return {}
        taken = {}
        if not data:  # every query of a set operator
            found = every.of(step.tree, name)
            taken = dict.fromkeys(found, Taking.LATER)
        # then the first, which says more
        for origin in copied.of(step.tree, name):
            taken[origin] = how(origin[2], name)
        return {
            origin: (row, places.index(origin[:2]))
            for origin, row in taken.items()
            if origin[:2] in places
        }

    return of


_ASSIGNED = re.compile(
    r"(?:^|\bthen\b|\belse\b)\s*('[^']*'n|\"[^\"]*\"n|[^\s=]+)\s*=", re.I
)


def _assigned(step: Step) -> set[str]:
    """The names that a DATA step assigns.

    The `name` of each `name = ...`; a rename says the same to the
    tree.

    Args:
        step: The step whose statements to read.

    Returns:
        The lower-case name of each column that is assigned in the step.
    """
    return {
        name.lower()
        for s in step.statements
        for name in _ASSIGNED.findall(s.text)
    }


def _renames(step: Step, old: str, new: str) -> bool:
    """Whether a rename in the step maps the old column to the new one.

    Args:
        step: The step whose statements to read.
        old: The column name before the rename.
        new: The column name after the rename.

    Returns:
        True when a statement that renames says ``old = new``.
    """
    pair = re.compile(
        rf"\b{re.escape(old)}\s*=\s*{re.escape(new)}\b", re.IGNORECASE
    )
    return any(
        "rename" in s.text.lower() and pair.search(s.text)
        for s in step.statements
    )


_Items = dict[str, exp.Expression]  # by the name each gives its column


class _Star(NamedTuple):
    """The parts of a star select item.

    It has a qualifier, the columns it replaces with an expression, and the
    columns it leaves out.
    """

    qualifier: str
    replaced: _Items
    gone: set[str]


def _star(item: exp.Expression) -> _Star:
    """Read the parts of a star select item.

    Args:
        item: A select item that is a star, or a qualified one.

    Returns:
        The qualifier, the REPLACE expressions and the EXCEPT names.
    """
    qualified = isinstance(item, exp.Column)
    star = item.this if qualified else item
    return _Star(
        item.table.lower() if qualified else "",
        {r.alias.lower(): r for r in star.args.get("replace") or ()},
        {c.name.lower() for c in star.args.get("except_") or ()},
    )


class _Copied(NamedTuple):
    """Which table columns a column of a query is taken from unchanged.

    A stacked query (a DATA step) counts every branch of its UNION ALL, and
    a summary counts the column under a maximum or a sum.
    """

    stacked: bool  # a DATA step: its UNION ALL is one SET of every branch
    summary: bool  # a maximum or a sum counts as the column it is made of
    listed: dict[int, tuple[_Items, list[_Star]]]  # of each query

    def of(
        self,
        query: exp.Expression,
        name: str,
        ctes: dict[str, exp.Expression] | None = None,
    ) -> list[tuple[str, str, str]]:
        """The table columns that a query takes a column from unchanged.

        Args:
            query: The query, or a part of one, to read.
            name: The column of the query to read.
            ctes: The common table expressions in scope, by lower-case name.

        Returns:
            Each (library, table, column) the column is taken from.
        """
        while isinstance(query, exp.Subquery):
            query = query.this
        ctes = (ctes or {}) | {
            c.alias.lower(): c.this for c in getattr(query, "ctes", ())
        }
        if isinstance(query, exp.SetOperation):
            found = self.of(query.this, name, ctes)
            if self.stacked:
                found += self.of(query.expression, name, ctes)
            return found
        if not isinstance(query, exp.Select):
            return []
        start = query.args.get("from_") or query.args.get("from")
        sources = [start.this] if start else []
        sources += [join.this for join in query.args.get("joins") or ()]

        if id(query) not in self.listed:
            named = {
                item.alias_or_name.lower(): item
                for item in reversed(query.expressions)
                if not item.is_star
            }
            stars = [_star(i) for i in query.expressions if i.is_star]
            self.listed[id(query)] = named, stars
        named, stars = self.listed[id(query)]
        if item := named.get(name):
            return self._value(item, sources, ctes)
        found = []
        for qualifier, replaced, gone in stars:
            if name in replaced:
                return self._value(replaced[name], sources, ctes)
            if name not in gone:
                found += self._read(name, qualifier, sources, ctes)
        return found

    def _read(
        self,
        column: str,
        qualifier: str,
        sources: list[exp.Expression],
        ctes: dict[str, exp.Expression],
    ) -> list[tuple[str, str, str]]:
        """The table columns that a column is read from among the sources.

        Args:
            column: The column name to read.
            qualifier: The source alias the column is qualified with, or
                an empty string when it is not qualified.
            sources: The FROM and JOIN sources of the query.
            ctes: The common table expressions in scope, by lower-case name.

        Returns:
            Each (library, table, column) the column is read from.
        """
        found = []
        for source in sources:
            if qualifier and source.alias_or_name.lower() != qualifier:
                continue
            if not isinstance(source, exp.Table):
                found += self.of(source, column, ctes)
            elif not source.db and source.name.lower() in ctes:
                found += self.of(ctes[source.name.lower()], column, ctes)
            else:
                library = library_of(source.db)
                found.append((library, source.name.lower(), column))
        return found

    def _value(
        self,
        node: exp.Expression,
        sources: list[exp.Expression],
        ctes: dict[str, exp.Expression],
    ) -> list[tuple[str, str, str]]:
        """The table columns that one select expression takes its value from.

        Args:
            node: The select expression, such as a column or an aggregate.
            sources: The FROM and JOIN sources of the query.
            ctes: The common table expressions in scope, by lower-case name.

        Returns:
            Each (library, table, column) the value is taken from; empty
            when the value is computed.
        """
        while isinstance(node, (exp.Alias, exp.Paren)):
            node = node.this
        if isinstance(node, exp.Column):
            name, qualifier = node.name.lower(), node.table.lower()
            return self._read(name, qualifier, sources, ctes)
        if self.summary and isinstance(node, _AGGREGATES):
            return self._value(node.this, sources, ctes)
        # How a match-merge or an UPDATE reads one column of its inputs. In
        # PROC SQL a person wrote it, so the value is computed.
        if self.stacked and isinstance(node, exp.Coalesce):
            parts = [node.this, *node.expressions]
            if all(isinstance(p, exp.Column) for p in parts) and (
                len({p.name.lower() for p in parts}) == 1
            ):
                return [
                    origin
                    for part in parts
                    for origin in self._value(part, sources, ctes)
                ]
        return []
