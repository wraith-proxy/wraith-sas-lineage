"""What a DATA step takes from other rows, as window functions.

`first.`, `last.`, `end=`, `lag`, `dif`, running totals, carried values and
a group's total, highest or lowest each become one column of a stage that
reads the step's input, in the order a sort left it. The step itself then
reads them as plain columns.
"""

from __future__ import annotations

from sqlglot import exp

from sas_lineage.translator import sas_functions, sas_rows, value_chain

Order = list[tuple[str, bool]]
RUNNING = "sas_running_"


class Rows:
    """The helper columns of one step, and the order they rest on."""

    def __init__(self, order: Order, keys: list[str]) -> None:
        """Starts an empty set of helper columns.

        The sort order and BY keys are kept so that every helper column is
        built over the same groups.

        Args:
            order: The sort order, as (column name, descending) pairs.
            keys: The BY variables, outermost first.
        """
        self.order = order
        self.keys = keys
        # name -> the window expression, in the order they were asked for
        self.columns: dict[str, exp.Expression] = {}

    def add(self, name: str, value: exp.Expression, why: str) -> exp.Column:
        """Adds a helper column and returns a reference to it.

        A repeated name gets a numeric suffix. The reason is noted on the
        value, and the new column is stamped with the chain of the value it
        stands for.

        Args:
            name: The wanted name of the helper column.
            value: The expression the helper column holds.
            why: The SAS reason for the column, kept as a note on the value.

        Returns:
            A column reference to the added helper column.
        """
        shown, n = name, 1
        while shown in self.columns:
            n += 1
            shown = f"{name}_{n}"
        sas_rows.note(value, f"SAS: {why}")
        self.columns[shown] = value
        column = exp.column(shown)
        # a use of the window reads this column, not the tree it stands for
        value_chain.stamp(column, *value_chain.chain_of(value))
        return column

    def edge(self, key: str, last: bool) -> exp.Column:
        """Returns the `first.` or `last.` flag of a BY key.

        The flag is 1 on the first or last row of the group of this key and its
        outer keys, otherwise 0.

        Args:
            key: The BY variable whose group edge is flagged.
            last: True for the `last.` flag, False for the `first.` flag.

        Returns:
            A column reference that is 1 on the group edge, otherwise 0.
        """
        word = "last" if last else "first"
        name = f"sas_{word}_{key}"
        if name in self.columns:
            return exp.column(name)
        upto = self.keys[: self.keys.index(key) + 1]
        return self._flag(name, upto, last, f"{word}.{key}")

    def last_row(self, variable: str) -> exp.Column:
        """Returns the `end=` flag, 1 on the last row.

        Args:
            variable: The variable named in the `end=` option.

        Returns:
            A column reference that is 1 on the last row of the table,
            otherwise 0.
        """
        return self._flag("sas_last_row", [], True, f"end={variable}")

    def _flag(
        self, name: str, upto: list[str], last: bool, why: str
    ) -> exp.Column:
        """Builds a 1 or 0 flag from row position in a group.

        Numbers the rows of each group in order, from the end when last is set,
        and flags the first one.

        Args:
            name: The name of the helper column.
            upto: The BY keys that define the group, outermost first.
            last: True to number the rows from the end.
            why: The SAS reason for the column, kept as a note on it.

        Returns:
            A column reference that is 1 on the flagged row, otherwise 0.
        """
        number = self._window(exp.RowNumber(), upto, reverse=last)
        value = exp.Case(
            ifs=[
                exp.If(
                    this=exp.EQ(this=number, expression=_number(1)),
                    true=_number(1),
                )
            ],
            default=_number(0),
        )
        return self.add(name, value, why)

    def group_sum(
        self,
        value: exp.Expression,
        start: exp.Expression,
        key: str | None,
        name: str,
        skips: bool,
    ) -> exp.Column:
        """Returns a helper column with the group's total.

        The total is held by the last row of the group, or of the table when
        there is no key. A missing value either adds nothing or leaves the
        total missing.

        Args:
            value: The expression to total.
            start: The starting value the total is added to.
            key: The BY variable whose groups are totalled, or None for the
                whole table.
            name: The name of the SAS variable the total is for.
            skips: True if a missing value adds nothing; False if it leaves the
                total missing.

        Returns:
            A column reference to the total helper column.
        """
        total: exp.Expression = self._over(exp.Sum(this=value.copy()), key)
        if skips:
            total = exp.Coalesce(this=total, expressions=[_number(0)])
        if not (isinstance(start, exp.Literal) and start.name == "0"):
            total = exp.Add(this=start, expression=total)
        if not skips:
            total = self._unless_missing(total, value, key)
        return self.add(
            f"sas_total_{name}", total, f"{name} is the total on the last row"
        )

    def group_extreme(
        self,
        value: exp.Expression,
        key: str | None,
        name: str,
        lowest: bool,
        skips: bool = False,
        start: exp.Expression | None = None,
    ) -> exp.Column:
        """Returns a helper with the group's max or min.

        A missing value is below every number: it never becomes the highest,
        and once it is the lowest nothing replaces it.

        Args:
            value: The expression whose highest or lowest value is kept.
            key: The BY variable whose groups are compared, or None for the
                whole table.
            name: The name of the SAS variable the extreme is for.
            lowest: True for the lowest value, False for the highest.
            skips: True to pass over missing values, as SAS max and min do.
            start: One more value to compare with, or None for none.

        Returns:
            A column reference to the extreme helper column.
        """
        function = exp.Min if lowest else exp.Max
        held: exp.Expression = self._over(function(this=value.copy()), key)
        if lowest and not skips:
            held = self._unless_missing(held, value, key)
        if start is not None:
            # BigQuery's GREATEST is missing if any argument is
            pick = "least" if lowest else "greatest"
            filled = exp.Coalesce(this=held, expressions=[start.copy()])
            held = exp.Anonymous(this=pick, expressions=[start, filled])
            held.meta[sas_functions.BUILT] = True
        word = "lowest" if lowest else "highest"
        return self.add(
            f"sas_{word}_{name}", held, f"{name} holds the {word} value"
        )

    def _unless_missing(
        self, result: exp.Expression, value: exp.Expression, key: str | None
    ) -> exp.Expression:
        """Keeps a result only when no value is missing.

        The result is given when every row of the group has a value. Otherwise
        the helper is missing.

        Args:
            result: The expression kept when no value is missing.
            value: The expression that may be missing.
            key: The BY variable whose groups are checked, or None for the
                whole table.

        Returns:
            A CASE expression that gives the result, or a missing value.
        """
        present = self._over(exp.Count(this=value.copy()), key)
        rows = self._over(exp.Count(this=exp.Star()), key)
        missing = exp.Sub(this=rows, expression=present)
        given = exp.EQ(this=missing, expression=_number(0))
        return exp.Case(ifs=[exp.If(this=given, true=result)])

    def _over(self, function: exp.Expression, key: str | None) -> exp.Window:
        """Builds an aggregate over the whole group.

        The window covers every row of the group, whatever the row order, so
        the aggregate is the same on every row.

        Args:
            function: The aggregate function to apply over the group.
            key: The BY variable whose group is aggregated, or None for the
                whole table.

        Returns:
            A window expression of the aggregate over the group.
        """
        function.meta[sas_functions.BUILT] = True
        upto = self.keys[: self.keys.index(key) + 1] if key else []
        return exp.Window(
            this=function, partition_by=[exp.column(k) for k in upto]
        )

    def lag(self, value: exp.Expression, back: int, name: str) -> exp.Column:
        """Returns a helper with the value from earlier rows.

        Args:
            value: The expression whose earlier value is kept.
            back: How many rows back to look.
            name: The name of the SAS variable that is lagged.

        Returns:
            A column reference to the lagged helper column.
        """
        window = self._window(exp.Lag(this=value, offset=_number(back)), [])
        return self.add(
            f"sas_lag_{name}", window, f"lag over every row, {name}"
        )

    def total(
        self,
        value: exp.Expression,
        start: exp.Expression,
        key: str | None,
        name: str,
    ) -> exp.Column:
        """Returns a running-total helper for a sum statement.

        The total restarts for each group of the key. A missing value adds
        nothing.

        Args:
            value: The expression added to the running total.
            start: The starting value the running total is added to.
            key: The BY variable whose groups restart the total, or None for
                the whole table.
            name: The name of the SAS variable the total is for.

        Returns:
            A column reference to the running-total helper column.
        """
        upto = self.keys[: self.keys.index(key) + 1] if key else []
        added = value
        if not isinstance(value, exp.Literal):
            added = exp.Coalesce(this=value, expressions=[_number(0)])
        window = self._window(exp.Sum(this=added), upto, running=True)
        if not (isinstance(start, exp.Literal) and start.name == "0"):
            window = exp.Add(this=start, expression=window)
        return self.add(
            f"{RUNNING}{name}", window, f"{name} keeps its running total"
        )

    def carried(
        self, value: exp.Expression, key: str, name: str
    ) -> exp.Column:
        """Returns a helper keeping a group's first value.

        The value set on the first row of the group is kept on every row of
        that group.

        Args:
            value: The expression whose first-row value is kept.
            key: The BY variable whose group keeps the value.
            name: The name of the SAS variable that is kept.

        Returns:
            A column reference to the kept-value helper column.
        """
        upto = self.keys[: self.keys.index(key) + 1]
        window = self._window(exp.FirstValue(this=value), upto)
        return self.add(
            f"sas_kept_{name}",
            window,
            f"{name} keeps the value from the first row of the group",
        )

    def stage(self, source: exp.Expression, where: list) -> exp.Select:
        """Selects the source with helper columns beside it.

        Args:
            source: The table or query the helper columns are added to.
            where: Conditions joined with AND for the WHERE clause, or an empty
                list for none.

        Returns:
            A SELECT over the source with the helper columns added.
        """
        items = [exp.Star()]
        items += [
            exp.alias_(value.copy(), name)
            for name, value in self.columns.items()
        ]
        query = exp.Select(expressions=items).from_(source)
        if where:
            query.set("where", exp.Where(this=exp.and_(*where)))
        return query

    def _window(
        self,
        function: exp.Expression,
        partition: list[str],
        reverse: bool = False,
        running: bool = False,
    ) -> exp.Window:
        # our own function: the SAS function rules leave it as it is
        """Builds a window over the sort order.

        The window is ordered by the sort order, reversed when reverse is set.
        The function is marked as built here, so the SAS function rules leave
        it alone. A running window uses RANGE, so the last row of a group holds
        the whole total, whichever tied row is last.

        Args:
            function: The window function, such as a row number, lag or sum.
            partition: The BY keys that group the window, outermost first.
            reverse: True to sort in the opposite direction from the order.
            running: True for a running total from the group start to the
                current row.

        Returns:
            A window expression over the sort order.
        """
        function.meta[sas_functions.BUILT] = True
        ordered = []
        for name, desc in self.order:
            down = desc != reverse
            # a missing value is the lowest
            ordered.append(
                exp.Ordered(
                    this=exp.column(name), desc=down, nulls_first=not down
                )
            )
        window = exp.Window(
            this=function,
            partition_by=[exp.column(k) for k in partition],
            order=exp.Order(expressions=ordered) if ordered else None,
        )
        if running:
            # RANGE: the last row of a group holds the whole total whichever
            # of the rows that tie it is. Rows that tie fail the step's test
            # wherever another row's value is written.
            window.set(
                "spec",
                exp.WindowSpec(
                    kind="RANGE",
                    start="UNBOUNDED",
                    start_side="PRECEDING",
                    end="CURRENT ROW",
                ),
            )
        return window


def _number(value: int) -> exp.Literal:
    """Wraps a Python int as a SQL number literal.

    Args:
        value: The integer to wrap as a SQL number.

    Returns:
        The number as a SQL literal.
    """
    return exp.Literal.number(value)
