"""`merge`, `update` and hash look-ups as joins.

Each becomes one query that the step then reads like a `set` table, so
nothing else in the step knows about joins. SAS's page for the merge
statement: within a BY group the tables are read side by side by position,
a variable read from a table is kept until it is read again, and a variable
in several tables holds the value read last. A join gives the same rows
only when at most one table repeats a key, so every other table gets a
`unique_by` test.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from sqlglot import exp

from sas_lineage.translator import sas_rows
from sas_lineage.translator.refused import Refused

# On a column: the tables whose column of this name the value also is.
SAME_KEY = "same_key"


@dataclass
class Side:
    """One table of a merge; `columns` maps lower case to as written.

    It is None when the code does not name them all.
    """

    alias: str
    relation: exp.Expression
    columns: dict[str, str] | None
    flag: str | None = None


def side_query(relation: exp.Expression, marker: str) -> exp.Select:
    """Rows of a table, each marked, so a missing row shows.

    Args:
        relation: The table or subquery whose rows are read.
        marker: Name of the column that marks each row.

    Returns:
        A select of every column of the relation plus the marker column.
    """
    flag = exp.alias_(exp.Literal.number(1), marker)
    flag.meta["marker"] = True
    items = [exp.Star(), flag]
    return exp.Select(expressions=items).from_(relation)


def _marker(side: Side) -> str:
    """Name of the marker column for a side.

    Args:
        side: The side whose marker column is named.

    Returns:
        Lowercase name made of in_ followed by the side's alias.
    """
    return f"in_{side.alias}".lower()


def merged(
    sides: list[Side],
    keys: list[str],
    many: int,
    first_of_group: list[tuple[str, bool]] | None,
    required: list[int],
    update: bool,
    stage: Callable[[exp.Subquery, str], exp.Expression],
) -> tuple[exp.Select, dict[str, str] | None]:
    """Builds the merge query and the merged column names.

    The query gives the merge's rows. Its columns are returned only when every
    table's columns are named. many is the side that may repeat a key, and
    stage marks a subquery as a CTE.

    Args:
        sides: Tables taking part in the merge, in order.
        keys: Names of the columns that match rows across the sides.
        many: Index of the side that may repeat a key.
        first_of_group: Column names and descending flags giving the order of
            that side's rows within a group, or None.
        required: Indexes of the sides whose rows an if statement keeps.
        update: Whether the merge is an update.
        stage: Callable that wraps a subquery as a named CTE and returns the
            relation.

    Returns:
        The merge query, and the merged column map or None when a side's
        columns are unknown.
    """
    builder = _Merge(sides, keys, many, first_of_group, update, 0 in required)
    marked = {i for i, s in enumerate(sides) if s.flag or builder.shares(i)}
    items = builder.items(marked)
    tables = []
    for i, side in enumerate(sides):
        relation = side.relation.copy()
        if i in marked:
            query = side_query(relation, _marker(side))
            relation = stage(
                query.subquery(side.alias), f"{side.alias}_marked"
            )
        relation = _aliased(relation, side.alias)
        tables.append(relation)
    query = exp.Select(expressions=items).from_(tables[0])
    for i in range(1, len(sides)):
        conditions, comments = [], []
        for key in keys:
            left = builder.key_value(key, range(i))
            condition, comment = sas_rows.equal_with_missing(
                left, builder.column(i, key), join_key=True
            )
            conditions.append(condition)
            comments.append(comment)
        kind = _join_kind(required, i)
        join = exp.Join(this=tables[i], on=exp.and_(*conditions), kind=kind)
        if kind != "INNER":
            join.set("side", "LEFT" if kind == "OUTER_LEFT" else "FULL")
            join.set("kind", "OUTER" if kind == "FULL" else None)
        join.add_comments(list(dict.fromkeys(comments)))
        query.append("joins", join)
    return query, builder.columns()


def _join_kind(required: list[int], i: int) -> str:
    """Join kind for side i, given which sides are required.

    Args:
        required: Indexes of the sides whose rows an if statement keeps.
        i: Index of the side being joined.

    Returns:
        INNER, OUTER_LEFT or FULL, as the join keeps rows.
    """
    if 0 in required:
        return "INNER" if i in required else "OUTER_LEFT"
    return "FULL"


def _aliased(relation: exp.Expression, alias: str) -> exp.Expression:
    """Copy of a relation named by its column alias.

    Args:
        relation: Table or subquery to rename.
        alias: Name its columns are written with.

    Returns:
        A copy of the relation under that alias, marked to keep the alias.
    """
    relation = relation.copy()
    relation.set("alias", exp.TableAlias(this=exp.to_identifier(alias)))
    relation.meta["keep_alias"] = True
    return relation


class _Merge:
    """Builds the select list and joins of a merge.

    Holds the sides of one merge and works out each output column and its
    value.
    """

    def __init__(
        self,
        sides: list[Side],
        keys: list[str],
        many: int,
        first_of_group: list[tuple[str, bool]] | None,
        update: bool,
        left: bool,
    ) -> None:
        """Stores the merge's sides, keys and order settings.

        SAS keeps every row of the first table, so its key stands for the
        merged key when left is true.

        Args:
            sides: Tables taking part in the merge, in order.
            keys: Names of the columns that match rows across the sides.
            many: Index of the side that may repeat a key.
            first_of_group: Column names and descending flags giving the order
                of that side's rows within a group, or None.
            update: Whether the merge is an update.
            left: Whether the first table's rows are always kept.
        """
        self.sides: list[Side] = sides
        self.keys: list[str] = keys
        self.many: int = many
        self.first_of_group = first_of_group
        self.update: bool = update
        # every row has the first table, so its key is the key
        self.left: bool = left

    def column(self, i: int, name: str) -> exp.Column:
        """Column reference to a name in one side's table.

        Args:
            i: Index of the side.
            name: Column name.

        Returns:
            A column qualified by that side's alias.
        """
        return exp.column(name, table=self.sides[i].alias)

    def present(self, i: int) -> exp.Expression:
        """Condition that the row from side i is present.

        Args:
            i: Index of the side.

        Returns:
            Condition that is true when the side's marker column is not null.
        """
        side = self.sides[i]
        return exp.Not(
            this=exp.Is(
                this=exp.column(_marker(side), table=side.alias),
                expression=exp.Null(),
            )
        )

    def key_value(self, key: str, among: Iterable[int]) -> exp.Expression:
        """Key value taken from the given sides' columns.

        With the first table always present, its key is used alone. Otherwise
        the key is taken from the first side that has it.

        Args:
            key: Name of the key column.
            among: Indexes of the sides to take the key from.

        Returns:
            The key column, or a Coalesce across the sides when more than one
            is given.
        """
        values = [self.column(i, key) for i in among]
        if len(values) == 1:
            return values[0]
        if self.left:
            # SAS reads the others' key too, though the query need not
            values[0].meta[SAME_KEY] = [v.table for v in values[1:]]
            return values[0]
        return exp.Coalesce(this=values[0], expressions=values[1:])

    def holders(self, name: str) -> list[int]:
        """Indexes of the sides that have a column.

        Args:
            name: Column name.

        Returns:
            Indexes of the sides whose known columns include the name.
        """
        return [
            i
            for i, side in enumerate(self.sides)
            if side.columns is not None and name in side.columns
        ]

    def shares(self, i: int) -> bool:
        """Whether a side's values depend on which sides hold the row.

        Args:
            i: Index of the side.

        Returns:
            True when the merge is not an update and a non-key column of the
            side is held by more than one side.
        """
        columns = self.sides[i].columns or {}
        return not self.update and any(
            name not in self.keys and len(self.holders(name)) > 1
            for name in columns
        )

    def value(self, name: str) -> exp.Expression:
        """Expression for a column of the merged row.

        Keys come from all sides. A column held by one side comes from that
        side. In an update a missing value in the transaction changes nothing,
        and otherwise the value is the one read last.

        Args:
            name: Column name in the merged output.

        Returns:
            Expression giving the value of the column in merged rows.
        """
        holders = self.holders(name)
        if name in self.keys:
            return self.key_value(name, range(len(self.sides)))
        if len(holders) == 1:
            return self.column(holders[0], name)
        if self.update:
            values = [self.column(i, name) for i in reversed(holders)]
            value = exp.Coalesce(this=values[0], expressions=values[1:])
            sas_rows.note(
                value,
                "SAS: a missing value in the transaction changes nothing",
            )
            return value
        return self._last_read(name, holders)

    def _last_read(self, name: str, holders: list[int]) -> exp.Expression:
        """Value SAS keeps for a shared column: the one read last.

        On the first row of a group every table is read, in order. After that
        only the one that repeats is read.

        Args:
            name: Column name.
            holders: Indexes of the sides that hold the column.

        Returns:
            A CASE expression choosing the column from the side read last.
        """
        whens = []
        first = [i for i in holders if i > self.many]
        if first and self.many in holders:
            for i in reversed(first):
                condition = exp.and_(self.present(i), self._is_first())
                whens.append((condition, self.column(i, name)))
            rest = [self.many] + [i for i in holders if i < self.many]
        else:
            rest = list(reversed(holders))
            if self.many in rest:
                rest.remove(self.many)
                rest.insert(0, self.many)
        for i in rest[:-1]:
            whens.append((self.present(i), self.column(i, name)))
        return exp.Case(
            ifs=[exp.If(this=c, true=v) for c, v in whens],
            default=self.column(rest[-1], name),
        )

    def _is_first(self) -> exp.Expression:
        """Condition true on the first row of each key group.

        Returns:
            Condition that the row numbered first within its key group.

        Raises:
            Refused: When a variable is in both tables and no sort settles
                which row of a group comes first.
        """
        if self.first_of_group is None:
            raise Refused(
                "a variable is in both tables, and which row of a group "
                "comes first is not settled by a sort"
            )
        order = [
            exp.Ordered(
                this=self.column(self.many, name),
                desc=desc,
                nulls_first=not desc,
            )
            for name, desc in self.first_of_group
        ]
        number = exp.Window(
            this=exp.RowNumber(),
            partition_by=[
                self.key_value(k, range(len(self.sides))) for k in self.keys
            ],
            order=exp.Order(expressions=order),
        )
        return exp.EQ(this=number, expression=exp.Literal.number(1))

    def items(self, marked: set[int]) -> list[exp.Expression]:
        """Select-list expressions in the order SAS meets columns.

        Args:
            marked: Indexes of the sides whose rows carry a marker column.

        Returns:
            List of select expressions, one for each column and flag.
        """
        items: list[exp.Expression] = []
        done: dict[str, None] = {}
        for i, side in enumerate(self.sides):
            if side.columns is None:
                items.append(self._star(i, done, i in marked))
                done.update(dict.fromkeys(self.keys))
                continue
            for name, shown in side.columns.items():
                if name in done:
                    continue
                done[name] = None
                value = self.value(name)
                plain = isinstance(value, exp.Column) and value.name == shown
                items.append(value if plain else exp.alias_(value, shown))
        for i, side in enumerate(self.sides):
            if side.flag:
                flag = exp.Case(
                    ifs=[
                        exp.If(
                            this=self.present(i), true=exp.Literal.number(1)
                        )
                    ],
                    default=exp.Literal.number(0),
                )
                items.append(exp.alias_(flag, side.flag))
        return items

    def _star(
        self, i: int, done: dict[str, None], marked: bool
    ) -> exp.Expression:
        """Star column for one side, minus shared or marker columns.

        Args:
            i: Index of the side.
            done: Column names already placed in the select list.
            marked: Whether the side has a marker column to leave out.

        Returns:
            A star of the side's table, excluding columns already covered and
            replacing keys.
        """
        side = self.sides[i]
        gone = [n for n in done if n not in self.keys]
        args: dict = {}
        replaced = []
        if any(k in done for k in self.keys):
            gone += [k for k in self.keys if k in done]
        elif len(self.sides) > 1:
            replaced = [
                exp.alias_(self.key_value(k, range(len(self.sides))), k)
                for k in self.keys
            ]
        if marked:
            gone.append(_marker(side))
        if gone:
            args["except_"] = [exp.to_identifier(n) for n in sorted(gone)]
        if replaced:
            args["replace"] = replaced
        return exp.Column(
            this=exp.Star(**args), table=exp.to_identifier(side.alias)
        )

    def columns(self) -> dict[str, str] | None:
        """Column map of the merge, or None if any side is unknown.

        Returns:
            Mapping of column name to shown name, or None when a side's columns
            are unknown.
        """
        if any(side.columns is None for side in self.sides):
            return None
        found: dict[str, str] = {}
        for side in self.sides:
            for name, shown in (side.columns or {}).items():
                found.setdefault(name, shown)
        return found
