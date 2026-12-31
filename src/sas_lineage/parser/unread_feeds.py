"""Which columns of a step a table of no known name may feed."""

from collections.abc import Callable, ValuesView

from sqlglot import exp

from sas_lineage.parser.user_lineage import _joined
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.steps import Step, library_of


def may_feed(step: Step, in_sql: bool) -> Callable[[str | None], bool]:
    """Whether an input table may give a column of the step's table.

    A table that only chooses rows gives none. Passing None asks whether one
    may add columns the code does not name. A set or merge step lets every
    input give each column.

    Args:
        step: The step whose table's columns are asked about.
        in_sql: Whether the step's code is SQL rather than a set or merge.

    Returns:
        A function that takes a column name, or None, and returns whether an
        input may feed it.
    """
    if not in_sql:  # every table a `set` or `merge` reads gives each column
        return lambda name: True
    unknown = {
        (r.library, r.name) for r in step.inputs if unknown_call(r.label)
    }

    def read(
        node: exp.Expression, name: str | None, ctes: dict[str, exp.Expression]
    ) -> bool:
        """Whether a table node may feed the column being traced.

        Args:
            node: The table, subquery or other node that a query reads from.
            name: The column being traced, or None for any column.
            ctes: Common table expressions visible here, keyed by lowercase
                name.

        Returns:
            True when the node may feed the column.
        """
        if isinstance(node, exp.Subquery):
            return query(node.this, name, ctes)
        if not isinstance(node, exp.Table):
            return False
        if not node.db and node.name.lower() in ctes:
            return query(ctes[node.name.lower()], name, ctes)
        return (library_of(node.db), node.name.lower()) in unknown

    def query(
        q: exp.Select | exp.SetOperation,
        name: str | None,
        ctes: dict[str, exp.Expression],
    ) -> bool:
        """Whether a query may feed the column being traced.

        Args:
            q: The select or set operation to search.
            name: The column being traced, or None for any column.
            ctes: Common table expressions visible here, keyed by lowercase
                name.

        Returns:
            True when the query may feed the column.
        """
        ctes = ctes | {c.alias_or_name.lower(): c.this for c in q.ctes}
        if isinstance(q, exp.SetOperation):
            # its columns are paired by place, so each may be fed
            return any(query(s, None, ctes) for s in (q.this, q.expression))
        start = q.args.get("from_") or q.args.get("from")
        nodes = [start.this] if start is not None else []
        nodes += [j.this for j in q.args.get("joins") or ()]
        sources = {}
        for node in (flat for n in nodes for flat in _joined(n)):
            sources[node.alias_or_name.lower()] = node

        def chosen(
            alias: str,
        ) -> list[exp.Expression] | ValuesView[exp.Expression]:
            """Returns the source an alias names, or all sources.

            Args:
                alias: The table alias written against a column or star.

            Returns:
                The one source with that alias, or every source when none has
                it.
            """
            alias = alias.lower()
            return [sources[alias]] if alias in sources else sources.values()

        if name is None:
            return any(read(n, None, ctes) for n in sources.values())
        items = [i for i in q.expressions if i.alias_or_name.lower() == name]
        if not items:  # a `*` copies it
            return any(
                read(source, name, ctes)
                for item in q.expressions
                if isinstance(item, exp.Star)
                or isinstance(item.this, exp.Star)
                for source in chosen(getattr(item, "table", ""))
            )
        return any(
            query(sub, None, ctes)
            for item in items
            for sub in item.find_all(exp.Select)
        ) or any(
            read(source, column.name.lower(), ctes)
            for item in items
            for column in item.find_all(exp.Column)
            if column.find_ancestor(exp.Select) is q
            for source in chosen(column.table)
        )

    return lambda name: query(step.tree, name and name.lower(), {})
