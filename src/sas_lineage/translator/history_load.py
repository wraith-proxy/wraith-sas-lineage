"""A history load (SCD2) written in SAS: a table of versions.

A changed row closes its current version and adds a new one. The new surrogate
keys continue from the highest one held.

The program is five parts, found by the statement that reads the highest key
into a macro variable:

1. `select max(sk) into :m from t`
2. `update t set <end> = ..., <flag> = 'N' where <flag> = 'Y' and key in
   (select s.key from src as s inner join t on s.key = t.key where
   t.<flag> = 'Y' and (s.a ne t.a or ...))`: the closing, and which
   columns are tracked
3. `create table w as select s.key, ... from src as s where s.key not in
   (select key from t where <flag> = 'Y') order by ...`: the new versions
   and the order their keys are given in
4. `data v; set w; retain n &m; n + 1; sk = n; <col> = <value>; drop n;`
5. `proc append base=t data=v;`

All of it becomes one step on `t` that is `incremental`, and says how
(`Step.history`). Anything that departs from this, or a part that is missing,
makes a Stub that says which. Reading it as something else would give rows
that are wrong with no word about it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from sas_lineage.secrets import cut
from sas_lineage.translator import (
    dataset_options,
    proc_parts,
    sas_rows,
    sas_sql_text,
)
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import (
    Flag,
    History,
    Result,
    Statement,
    Step,
    Stub,
    library_of,
)
from sas_lineage.translator.tables import scan

NAME = r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?"
MAX = re.compile(
    r"select\s+(?:coalesce\s*\(\s*max\s*\(\s*(?P<a>\w+)\s*\)\s*,\s*0\s*\)"
    r"|max\s*\(\s*(?P<b>\w+)\s*\))\s+into\s*:\s*(?P<var>\w+)\s+"
    rf"from\s+(?P<table>{NAME})\s*$",
    re.I,
)
DIGEST = re.compile(
    r"put\s*\(\s*md5\s*\(\s*catx\s*\(\s*'(?P<sep>[^']{1,3})'\s*,\s*"
    r"(?P<columns>\w+(?:\s*,\s*\w+)*)\s*\)\s*\)\s*,\s*\$hex32\.\s*\)$",
    re.I,
)
DIGEST_FLAG = Flag(
    "history-digest",
    "a digest kept in the table is built from the columns it names, as "
    "upper-case hex of an MD5; its text form may differ from SAS's, whose "
    "digest turns a number into text its own way, so a digest SAS made "
    "before is not equal to this one",
)
CLOSES_ONLY = (
    "closes the current versions of {t} but never adds the new ones: no "
    "step of the program appends them"
)
ADDS_ONLY = (
    "adds versions to {t} but never closes the old ones: no update sets "
    "their end and flag"
)


@dataclass
class Group:
    """The blocks of one history load, by index, and their statements.

    `problem` gives the reason it cannot be read, when a part is missing.
    """

    table: str
    variable: str
    anchor: int
    parts: dict[str, tuple[int, ...]]
    blocks: tuple[int, ...]
    problem: str = ""

    @property
    def last(self) -> int:
        """Index of the last block in the group.

        Returns:
            The index of the last block.
        """
        return self.blocks[-1]


def _inner(block: Block) -> list[Statement]:
    """The statements of a PROC SQL, without its quit.

    Args:
        block: The PROC SQL block to read.

    Returns:
        The statements after `proc sql`, with a final `quit` left out.
    """
    body = list(block.statements[1:])
    if body and body[-1].keyword == "quit":
        body.pop()
    return body


def _text(statement: Statement) -> str:
    """The statement's SQL on one line, without comments.

    Lets patterns match the SQL regardless of its layout.

    Args:
        statement: The statement whose text is read.

    Returns:
        The SQL text with comments removed, whitespace collapsed and a trailing
        semicolon dropped.
    """
    plain = proc_parts.without_comments(statement.text)
    return " ".join(plain.strip().rstrip(";").split())


def find(blocks: list[Block]) -> list[Group]:
    """Finds every history load in a program's blocks.

    One load is found for each statement that reads the highest key of a table
    into a macro variable. Blocks already in a load are skipped.

    Args:
        blocks: The blocks of the program, in order.

    Returns:
        One group for each history load found, in program order.
    """
    found: list[Group] = []
    taken: set[int] = set()
    for i, block in enumerate(blocks):
        if block.kind != "proc sql" or i in taken:
            continue
        for statement in _inner(block):
            match = MAX.match(_text(statement))
            if match is None:
                continue
            group = _gather(blocks, i, match, taken)
            if group is not None:
                taken.update(group.blocks)
                found.append(group)
            break
    return found


def _gather(
    blocks: list[Block], anchor: int, head: re.Match, taken: set[int]
) -> Group | None:
    """Collects the blocks that make up one history load.

    Gathers the closing, added, append and numbering blocks after the anchor. A
    group that does not fit the pattern is kept with a problem message set
    rather than raised.

    Args:
        blocks: All blocks of the program.
        anchor: Index of the PROC SQL block that reads the highest key.
        head: The match of that statement's highest-key read.
        taken: Indexes of blocks already in another load.

    Returns:
        The group of the load's blocks, or None when no block after the anchor
        takes part.
    """
    table = head["table"].lower()
    variable = head["var"].lower()
    roles: dict[str, list[int]] = {"close": [], "added": [], "number": []}
    roles["append"] = []
    for i in range(anchor + 1, len(blocks)):
        if i in taken:
            continue
        kind = _role(blocks[i], table)
        if kind:
            roles[kind].append(i)
    for i in range(anchor + 1, len(blocks)):
        if i not in taken and _makes(blocks[i], roles["append"], blocks):
            roles["number"].append(i)
    parts = {k: tuple(v) for k, v in roles.items()}
    if not any(parts.values()):
        return None
    chosen = sorted({anchor, *(i for v in parts.values() for i in v)})
    problem = ""
    if parts["close"] and not (parts["number"] or parts["append"]):
        problem = CLOSES_ONLY.format(t=head["table"])
    elif (parts["number"] or parts["append"]) and not parts["close"]:
        problem = ADDS_ONLY.format(t=head["table"])
    return Group(
        table, variable, anchor, parts, tuple(chosen), problem=problem
    )


def _role(block: Block, table: str) -> str:
    """Says which part of a history load a block plays.

    A PROC SQL that updates the table closes versions, one that creates it adds
    rows, and a PROC APPEND onto it appends.

    Args:
        block: The block to classify.
        table: The lower-case name of the history table.

    Returns:
        The part name close, added or append, or an empty string when the block
        plays none.
    """
    if block.kind == "proc sql":
        for statement in _inner(block):
            words = _text(statement).lower()
            if re.match(rf"update\s+{re.escape(table)}\b", words):
                return "close"
            if words.startswith("create table") and re.search(
                rf"\b{re.escape(table)}\b", words
            ):
                return "added"
    text = " ".join(s.text for s in block.statements).lower()
    if block.kind == "proc append" and re.search(
        rf"\bbase\s*=\s*{re.escape(table)}\b", text
    ):
        return "append"
    return ""


def _makes(block: Block, appends: list[int], blocks: list[Block]) -> bool:
    """Whether a DATA step makes a table an append of a load.

    Whether the block is a DATA step that makes a table an append of the load
    adds.

    Args:
        block: The block to test.
        appends: Indexes of the load's append blocks.
        blocks: All blocks of the program.

    Returns:
        True when the DATA step writes a table that one of the appends adds.
    """
    if block.kind != "data":
        return False
    head = _text(block.statements[0]).lower()
    for i in appends:
        text = " ".join(s.text for s in blocks[i].statements).lower()
        found = re.search(rf"\bdata\s*=\s*({NAME})", text)
        if found and re.fullmatch(
            rf"data\s+{re.escape(found.group(1))}", head
        ):
            return True
    return False


def read(group: Group, blocks: list[Block], ctx: Context) -> Result:
    """Reads one history load into a step or Stubs.

    The step for the whole load, or a Stub for each table it writes. When the
    load cannot be read with certainty, its statements are stubbed instead.

    Args:
        group: The load to read.
        blocks: All blocks of the program.
        ctx: The translation context.

    Returns:
        A result holding the load's step, or the Stubs for its statements.
    """
    statements = tuple(s for i in group.blocks for s in blocks[i].statements)
    try:
        if group.problem:
            raise Refused(group.problem)
        step = _read(group, blocks, statements, ctx)
    except Refused as why:
        return ctx.stubbed(statements, str(why))
    except Exception as error:
        reason = f"reader failed: {type(error).__name__}"
        return ctx.stubbed(statements, reason)
    return Result(steps=[step])


@dataclass
class Closing:
    """The closing update of a history load and what it closes.

    Holds the query that gives the changed rows, the key and flag columns, the
    current-row test and the columns the closing sets.
    """

    source: exp.Table
    key: str
    flag: str
    current: exp.Expression
    tracked: exp.Expression
    sets: tuple[tuple[str, exp.Expression], ...]


@dataclass
class Added:
    """The table a history load creates, with its columns."""

    name: str
    columns: tuple[str, ...]
    order: tuple[tuple[str, bool], ...]


def _read(
    group: Group,
    blocks: list[Block],
    statements: tuple[Statement, ...],
    ctx: Context,
) -> Step:
    """Reads a history load's parts into one step.

    Each part kind must occur exactly once. The parts are then read and checked
    for statements between them that touch the load's tables.

    Args:
        group: The load's group of blocks.
        blocks: All blocks of the program.
        statements: The statements of the load's blocks.
        ctx: The translation context.

    Returns:
        The step that reads the whole load.

    Raises:
        Refused: a part kind does not occur exactly once, or the load does not
            fit the pattern.
    """
    for kind in ("close", "added", "number", "append"):
        if len(group.parts[kind]) != 1:
            raise Refused(
                f"the load of {group.table} has "
                f"{len(group.parts[kind])} {_PARTS[kind]}: one is read"
            )
    table = exp.to_table(group.table)
    anchor = blocks[group.anchor]
    _only(anchor, ("select",), "reads the highest key")
    head = MAX.match(_text(_inner(anchor)[0]))
    surrogate = head["a"] or head["b"]
    closing = _closing(blocks[group.parts["close"][0]], table)
    added = _added(blocks[group.parts["added"][0]], closing, table)
    new = _numbering(blocks[group.parts["number"][0]], added, group, surrogate)
    _appended(blocks[group.parts["append"][0]], table, new[0])
    _nothing_else(group, blocks)
    return _step(ctx, group, statements, closing, added, new, surrogate)


def _nothing_else(group: Group, blocks: list[Block]) -> None:
    """Checks no statement between the parts touches the load.

    No statement between the parts touches a table of the load: it could change
    the rows the parts read or write, and the load would be read as if it had
    not.

    Args:
        group: The load's group of blocks.
        blocks: All blocks of the program.

    Raises:
        Refused: a statement between the parts touches a table of the load.
    """
    mine = scan(tuple(s for i in group.blocks for s in blocks[i].statements))
    names = {
        (library_of(lib), name) for lib, name, _ in (*mine.writes, *mine.reads)
    }
    for i in range(group.anchor, group.last):
        if i in group.blocks:
            continue
        found = scan(blocks[i].statements)
        for lib, name, _ in (*found.writes, *found.reads):
            if (library_of(lib), name) in names:
                first = blocks[i].statements[0]
                raise Refused(
                    f"{first.file}, line {first.line} touches "
                    f"{library_of(lib)}.{name}, a "
                    "table of the history load, between its parts: it is "
                    "not part of the pattern, so the load is not read"
                )


_PARTS = {
    "close": "updates that close versions",
    "added": "queries that make the new versions",
    "number": "steps that number them",
    "append": "appends",
}


def _only(block: Block, words: tuple[str, ...], what: str) -> None:
    """Checks a PROC SQL holds only the allowed statement kinds.

    Only the listed statement kinds are read with the load, so any other kind
    is refused.

    Args:
        block: The block to check.
        words: The statement keywords that are allowed.
        what: What the block does, for the error message.

    Raises:
        Refused: the block holds a statement whose keyword is not allowed.
    """
    for statement in _inner(block):
        if statement.keyword not in words:
            raise Refused(
                f"the PROC SQL that {what} also holds a "
                f"{statement.keyword} statement, which is not read with it"
            )


def _tree(text: str) -> exp.Expression:
    """Parses one SQL statement, refusing what cannot be read.

    SQL that is not valid, and SQL that sqlglot reads only in part, are both
    refused.

    Args:
        text: The SQL text of one statement.

    Returns:
        The parsed syntax tree of the statement.

    Raises:
        Refused: the text is not valid SQL, or is only partly read.
    """
    try:
        tree = sqlglot.parse_one(sas_sql_text.to_sql(text))
    except sqlglot.errors.SqlglotError as error:
        raise Refused(f"not valid SQL: {str(error).splitlines()[0]}")
    if isinstance(tree, exp.Command):
        raise Refused(f"not valid SQL: `{cut(text, 50)}` is only partly read")
    return tree


def _same_table(node: exp.Expression, table: exp.Table) -> bool:
    """Whether a node names the given table in the same library.

    Args:
        node: The syntax node to compare.
        table: The table to compare with.

    Returns:
        True when the node is a table with the same name and library.
    """
    return (
        isinstance(node, exp.Table)
        and node.name.lower() == table.name.lower()
        and library_of(node.db) == library_of(table.db)
    )


def _constant(value: exp.Expression, what: str) -> exp.Expression:
    """The value as SAS gives it, if it reads no column.

    `value` as SAS gives it; it must not read a column.

    Args:
        value: The SQL expression to evaluate.
        what: What the value is, for the error message.

    Returns:
        The value's expression, without its alias.

    Raises:
        Refused: the value reads a column, so it differs between rows.
    """
    select = sas_rows.apply(exp.select(value.copy()))
    item = select.expressions[0]
    if any(True for _ in item.find_all(exp.Column)):
        raise Refused(f"{what} is not a value that is the same for every row")
    return item.unalias() if isinstance(item, exp.Alias) else item


def _closing(block: Block, table: exp.Table) -> Closing:
    """Reads the closing update of a history load.

    The update must set the flag and not the key, and take its rows from a
    query of the changed rows.

    Args:
        block: The block that holds the closing update.
        table: The history table being closed.

    Returns:
        The closing, with its source, key, flag, current test and sets.

    Raises:
        Refused: the closing update is not one the load pattern can read.
    """
    _only(block, ("update",), "closes the versions")
    (statement,) = _inner(block)
    tree = _tree(_text(statement))
    if not isinstance(tree, exp.Update) or not _same_table(tree.this, table):
        raise Refused("the closing is not an update of the table")
    where = tree.args.get("where")
    if where is None or tree.args.get("from_") or tree.args.get("joins"):
        raise Refused("the closing update has no where it can be read by")
    flag, current, key, query = _closing_where(where.this)
    sets = []
    for item in tree.expressions:
        if not isinstance(item, exp.EQ) or not isinstance(
            item.this, exp.Column
        ):
            raise Refused("the closing sets something that is not a column")
        sets.append(
            (item.this.name, _constant(item.expression, "what it is set to"))
        )
    if flag.lower() not in {n.lower() for n, _ in sets}:
        raise Refused(
            f"the closing does not set {flag}, the flag it looks for"
        )
    if key.lower() in {n.lower() for n, _ in sets}:
        raise Refused("the closing changes the key")
    source, tracked = _changed(query, table, key, flag, current)
    return Closing(source, key, flag, current, tracked, tuple(sets))


def _and_parts(node: exp.Expression) -> list[exp.Expression]:
    """Splits an AND expression into its conjuncts.

    Args:
        node: The expression to split.

    Returns:
        The conjuncts of the expression, in order, with parentheses removed.
    """
    while isinstance(node, exp.Paren):
        node = node.this
    if isinstance(node, exp.And):
        return _and_parts(node.this) + _and_parts(node.expression)
    return [node]


def _flag_test(node: exp.Expression) -> tuple[str, exp.Literal] | None:
    """Gives `(column, literal)` of a `column = 'Y'` test, or None.

    Args:
        node: The expression to test.

    Returns:
        The column name and literal, or None if node is not an equality of a
        column with a literal.
    """
    if (
        isinstance(node, exp.EQ)
        and isinstance(node.this, exp.Column)
        and isinstance(node.expression, exp.Literal)
    ):
        return node.this.name, node.expression
    return None


def _closing_where(
    node: exp.Expression,
) -> tuple[str, exp.Literal, str, exp.Expression]:
    """Splits a closing update's where into flag, key and query.

    The where must be a flag test together with an IN over a query of the
    changed rows.

    Args:
        node: The condition of the closing update's where.

    Returns:
        The flag column name, its literal, the key column name, and the query's
        inner expression.

    Raises:
        Refused: the where is not `<flag> = 'Y' and <key> in (<query>)`.
    """
    parts = _and_parts(node)
    flags = [p for p in map(_flag_test, parts) if p]
    ins = [p for p in parts if isinstance(p, exp.In)]
    if len(parts) != 2 or len(flags) != 1 or len(ins) != 1:
        raise Refused(
            "the closing update is not `where <flag> = 'Y' and <key> in "
            "(<the changed rows>)`"
        )
    (flag, current), found = flags[0], ins[0]
    query = found.args.get("query")
    if not isinstance(found.this, exp.Column) or query is None:
        raise Refused("the closing update does not take its keys from a query")
    return flag, current, found.this.name, query.this


def _alias(node: exp.Expression) -> str:
    """Gives a node's alias or name, lower-cased.

    Args:
        node: The syntax node to name.

    Returns:
        Its alias, or its name when it has none, in lower case.
    """
    return node.alias_or_name.lower()


def _changed(
    query: exp.Expression,
    table: exp.Table,
    key: str,
    flag: str,
    current: exp.Expression,
) -> tuple[exp.Table, exp.Expression]:
    """Source and change condition over `final` and `held`.

    Args:
        query: The query that finds the changed rows.
        table: The table the source is compared with.
        key: The key column the source and the table join on.
        flag: The flag column that marks current versions.
        current: The flag value that marks current versions.

    Returns:
        The source table, and the test of the tracked columns over `final` and
        `held`.

    Raises:
        Refused: When the query is not one inner join of the source with the
            table on the key, or does not find the changed rows by the flag.
    """
    plain = (
        isinstance(query, exp.Select)
        and len(query.expressions) == 1
        and not any(
            query.args.get(k)
            for k in ("group", "having", "order", "limit", "distinct")
        )
        and len(query.args.get("joins") or []) == 1
    )
    if not plain:
        raise Refused(
            "the query that finds the changed rows is not one join of the "
            "source with the table"
        )
    first = query.args["from_"].this
    join = query.args["joins"][0]
    other = join.this
    side = (join.args.get("side") or "").lower()
    if (
        not isinstance(first, exp.Table)
        or not _same_table(other, table)
        or side not in {"", "inner"}
        or join.args.get("kind", "").lower() not in {"", "inner"}
    ):
        raise Refused(
            "the changed rows are not the source inner joined to the table"
        )
    s, t = _alias(first), _alias(other)
    wanted = f"{s}.{key}".lower()
    chosen = query.expressions[0]
    if not isinstance(chosen, exp.Column) or (
        f"{chosen.table}.{chosen.name}".lower() != wanted
    ):
        raise Refused(f"the changed rows do not give {key} of the source")
    on = join.args.get("on")
    if on is None or not _is_key_join(on, s, t, key):
        raise Refused(
            f"the source and the table are not joined on {key} alone"
        )
    parts = (
        _and_parts(query.args["where"].this) if query.args.get("where") else []
    )
    held = [
        p
        for p in parts
        if (found := _flag_test(p))
        and found[0].lower() == flag.lower()
        and found[1] == current
        and p.this.table.lower() == t
    ]
    rest = [p for p in parts if p not in held]
    if len(held) != 1 or len(rest) != 1:
        raise Refused(
            "the changed rows are not the ones whose current version "
            "differs in the tracked columns"
        )
    tracked = _tracked(rest[0], s, t)
    return first, tracked


def _is_key_join(on: exp.Expression, s: str, t: str, key: str) -> bool:
    """Tells whether a join matches two tables on the key alone.

    Args:
        on: The join condition to check.
        s: Alias of the source table.
        t: Alias of the table.
        key: The key column name.

    Returns:
        Whether the join condition is one equality on the key between the two
        tables.
    """
    parts = _and_parts(on)
    if len(parts) != 1 or not isinstance(parts[0], exp.EQ):
        return False
    pair = {
        (c.table.lower(), c.name.lower())
        for c in (parts[0].this, parts[0].expression)
        if isinstance(c, exp.Column)
    }
    return pair == {(s, key.lower()), (t, key.lower())}


def _tracked(node: exp.Expression, s: str, t: str) -> exp.Expression:
    """Builds the changed-columns test over `final` and `held`.

    The test is `s.a ne t.a or ...`, as SAS reads it, over `final` and `held`.
    Every comparison must set a column of the source against the same column of
    the table.

    Args:
        node: The test expression to read.
        s: Alias of the source table.
        t: Alias of the table.

    Returns:
        The test over `final` and `held`, as a where clause expression.

    Raises:
        Refused: When a comparison is not a `ne` of the same column from the
            source and the table, joined by `or`.
    """
    while isinstance(node, exp.Paren):
        node = node.this
    parts: list[exp.Expression] = []

    def collect(n: exp.Expression) -> None:
        """Adds each part of an OR chain to parts.

        Args:
            n: The expression to collect parts from.
        """
        while isinstance(n, exp.Paren):
            n = n.this
        if isinstance(n, exp.Or):
            collect(n.this)
            collect(n.expression)
        else:
            parts.append(n)

    collect(node)
    for part in parts:
        ok = isinstance(part, exp.NEQ) and all(
            isinstance(c, exp.Column) for c in (part.this, part.expression)
        )
        if ok:
            left, right = part.this, part.expression
            ok = {left.table.lower(), right.table.lower()} == {s, t} and (
                left.name.lower() == right.name.lower()
            )
        if not ok:
            raise Refused(
                "the change is not found by comparing a column of the "
                "source with the same column of the table with `ne`, "
                "joined by `or`"
            )
    tree = node.copy()
    for column in tree.find_all(exp.Column):
        column.set(
            "table",
            exp.to_identifier(
                "final" if column.table.lower() == s else "held"
            ),
        )
    shell = sas_rows.apply(exp.select("1").from_("x").where(tree))
    return shell.args["where"].this


def _added(block: Block, closing: Closing, table: exp.Table) -> Added:
    """Reads the step that makes new versions of changed rows.

    Args:
        block: The create step's block.
        closing: The closing of the changed rows.
        table: The table the new versions are added to.

    Returns:
        The Added record of the new table's name, its columns and its order.

    Raises:
        Refused: When the new versions are not a plain create table as select
            from the source of the changed rows, with no join or grouping, or
            do not hold the key.
    """
    _only(block, ("create",), "makes the new versions")
    (statement,) = _inner(block)
    tree = _tree(_text(statement))
    query = tree.expression if isinstance(tree, exp.Create) else None
    if not isinstance(query, exp.Select) or not isinstance(
        tree.this, exp.Table
    ):
        raise Refused("the new versions are not `create table ... as select`")
    name = tree.this.name
    source = query.args["from_"].this if query.args.get("from_") else None
    if (
        not isinstance(source, exp.Table)
        or not _same_table(source, closing.source)
        or query.args.get("joins")
        or any(query.args.get(k) for k in ("group", "having", "distinct"))
    ):
        raise Refused(
            "the new versions do not come from the same source as the "
            "changed rows, with no join or grouping"
        )
    s = _alias(source)
    columns = []
    for item in query.expressions:
        if (
            not isinstance(item, exp.Column)
            or item.table.lower() not in {"", s}
            or item.alias_or_name != item.name
        ):
            raise Refused(
                "the new versions are not plain columns of the source"
            )
        columns.append(item.name)
    _added_where(query, s, closing, table)
    order = _order(query, s, closing.key, name)
    if closing.key.lower() not in {c.lower() for c in columns}:
        raise Refused(f"the new versions do not hold the key {closing.key}")
    return Added(name, tuple(columns), order)


def _added_where(
    query: exp.Select, s: str, closing: Closing, table: exp.Table
) -> None:
    """Checks that new versions are rows whose key is not current.

    Args:
        query: The create query of the new versions.
        s: Alias of the source table.
        closing: The closing of the changed rows.
        table: The table of current versions.

    Raises:
        Refused: When the new versions do not select source rows whose key is
            not among the current versions of the table.
    """
    where = query.args.get("where")
    node = where.this if where is not None else None
    ok = isinstance(node, exp.Not) and isinstance(node.this, exp.In)
    inside = node.this if ok else None
    sub = inside.args.get("query") if ok else None
    if (
        not ok
        or not isinstance(inside.this, exp.Column)
        or inside.this.name.lower() != closing.key.lower()
        or inside.this.table.lower() not in {"", s}
        or sub is None
        or not isinstance(sub.this, exp.Select)
    ):
        raise Refused(
            f"the new versions are not the source rows whose {closing.key} "
            "is not among the current versions of the table"
        )
    inner = sub.this
    start = inner.args.get("from_")
    flags = (
        [p for p in map(_flag_test, _and_parts(inner.args["where"].this))]
        if inner.args.get("where")
        else []
    )
    if (
        start is None
        or not _same_table(start.this, table)
        or inner.args.get("joins")
        or len(inner.expressions) != 1
        or inner.expressions[0].name.lower() != closing.key.lower()
        or len(flags) != 1
        or flags[0] is None
        or flags[0][0].lower() != closing.flag.lower()
        or flags[0][1] != closing.current
    ):
        raise Refused(
            "the new versions look for a current version of the table by "
            f"something other than {closing.key} and {closing.flag} = "
            f"{closing.current.sql()}"
        )


def _order(
    query: exp.Select, s: str, key: str, name: str
) -> tuple[tuple[str, bool], ...]:
    """Reads the sort order that numbers the new keys.

    Args:
        query: The query that creates the new versions.
        s: Alias of the source table.
        key: The key column the order must include.
        name: The name of the new table.

    Returns:
        The sort columns, each with whether it is descending, in order.

    Raises:
        Refused: When the query has no order, sorts by something other than the
            source, or its order does not include the key.
    """
    order = query.args.get("order")
    if order is None:
        raise Refused(
            f"no order for the new keys: {name} is not sorted, so the rows "
            "SAS numbers first are not known"
        )
    found = []
    for item in order.expressions:
        column = item.this
        if not isinstance(column, exp.Column) or column.table.lower() not in {
            "",
            s,
        }:
            raise Refused(
                "the new versions are sorted by something other than "
                "columns of the source"
            )
        found.append((column.name, bool(item.args.get("desc"))))
    if key.lower() not in {c.lower() for c, _ in found}:
        raise Refused(
            f"the order of the new keys does not include {key}, so rows "
            "equal in the columns it names would be numbered in an order "
            "that is not known"
        )
    return tuple(found)


SET = re.compile(r"set\s+(?P<name>" + NAME + r")$", re.I)
RETAIN = re.compile(r"retain\s+(?P<n>\w+)\s+(?P<start>.+)$", re.I)
SUM = re.compile(r"(?P<n>\w+)\s*\+\s*(?P<by>[^=]+)$", re.I)
ASSIGN = re.compile(r"(?P<column>\w+)\s*=\s*(?P<value>.+)$", re.I | re.S)
DROP = re.compile(r"drop\s+(?P<n>\w+)$", re.I)
KEY_RULE = (
    "the new keys are not the highest key held plus one for each row, in "
    "the order of the rows: {why}"
)


def _numbering(
    block: Block, added: Added, group: Group, surrogate: str
) -> tuple[str, tuple[tuple[str, exp.Expression], ...], bool, str]:
    """Reads the step that gives new versions their keys.

    Args:
        block: The numbering step's block.
        added: The new versions and their columns.
        group: The load being read.
        surrogate: The key column that is numbered.

    Returns:
        The name of the table, the new columns in order, whether a digest is
        used, and the surrogate key.

    Raises:
        Refused: When the step does not make one table, or it has a statement
            that is not read or numbers rows in a way that is not known.
    """
    head, *body = block.statements
    made = re.match(rf"data\s+({NAME})\s*$", _text(head), re.I)
    if made is None:
        raise Refused("the numbering step does not make one table")
    statements = [_text(s) for s in body if s.keyword != "run"]
    if not statements or not SET.match(statements[0]):
        raise Refused(KEY_RULE.format(why="it does not start from `set`"))
    if SET.match(statements[0])["name"].lower() != added.name.lower() and (
        SET.match(statements[0])["name"].lower().split(".")[-1]
        != added.name.lower()
    ):
        raise Refused(
            f"the numbering step reads a table other than {added.name}"
        )
    counter = ""
    numbered = ""
    new: list[tuple[str, exp.Expression]] = []
    dropped = False
    has = {c.lower() for c in added.columns}
    digest = False
    summed = False
    for text in statements[1:]:
        if found := RETAIN.match(text):
            if counter or found["start"].strip().lower() not in {
                f"&{group.variable}",
                f"&{group.variable}.",
            }:
                raise Refused(
                    KEY_RULE.format(
                        why=f"it starts from {found['start'].strip()}, not "
                        "the highest key held"
                    )
                )
            counter = found["n"].lower()
        elif found := SUM.match(text):
            if found["n"].lower() != counter or not counter:
                raise Refused(KEY_RULE.format(why="the counter is not set"))
            if found["by"].strip() != "1":
                raise Refused(
                    KEY_RULE.format(
                        why=f"it adds {found['by'].strip()}, not one"
                    )
                )
            summed = True
        elif found := DROP.match(text):
            if found["n"].lower() != counter:
                raise Refused(
                    "the numbering step drops a column other than its counter"
                )
            dropped = True
        elif found := ASSIGN.match(text):
            column, value = found["column"], found["value"].strip()
            if value.lower() == counter and counter:
                if not summed:
                    raise Refused(
                        KEY_RULE.format(
                            why="the counter is read before it is added to"
                        )
                    )
                if numbered:
                    raise Refused(
                        KEY_RULE.format(why="two columns are numbered")
                    )
                numbered = column
                continue
            if column.lower() in has or column.lower() == counter:
                raise Refused(
                    f"the numbering step changes {column}, a column of the "
                    "new versions"
                )
            made_digest = DIGEST.match(value)
            if made_digest:
                columns = [
                    c.strip() for c in made_digest["columns"].split(",")
                ]
                lost = [c for c in columns if c.lower() not in has]
                if lost:
                    raise Refused(
                        f"the digest reads {lost[0]}, not a column of the "
                        "new versions"
                    )
                new.append(
                    (
                        column,
                        exp.Anonymous(
                            this="history_digest",
                            expressions=[
                                exp.Literal.string(made_digest["sep"]),
                                *[exp.column(c) for c in columns],
                            ],
                        ),
                    )
                )
                digest = True
            else:
                new.append((column, _constant(_value(value), f"{column}")))
        else:
            raise Refused(
                "the numbering step has a statement that is not read: "
                f"`{cut(text, 40)}`"
            )
    if not (counter and numbered):
        raise Refused(KEY_RULE.format(why="no counter gives the key"))
    if not dropped:
        raise Refused(
            "the numbering step keeps its counter as a column, which the "
            "table does not have"
        )
    if numbered.lower() != surrogate.lower():
        raise Refused(
            f"the key it numbers, {numbered}, is not the one whose highest "
            f"value is read, {surrogate}"
        )
    names = [c.lower() for c, _ in new]
    if len(set(names)) != len(names) or surrogate.lower() in names:
        raise Refused("the numbering step sets a column twice")
    return made[1].split(".")[-1], tuple(new), digest, surrogate


def _value(text: str) -> exp.Expression:
    """Parses a SAS expression into a SQL expression.

    Args:
        text: The SAS expression text.

    Returns:
        The parsed expression.
    """
    return _tree(f"select {text}").expressions[0]


def _appended(block: Block, table: exp.Table, made: str) -> None:
    """Checks that the append adds the table the numbering makes.

    Args:
        block: The append step's block.
        table: The table being appended to.
        made: The name of the table the numbering step makes.

    Raises:
        Refused: When the append has an option that is not read, data set
            options, or adds a table other than the one made.
    """
    proc = proc_parts.parse_proc(block)
    for key, _ in proc.options:
        if key not in {"base", "data", "nowarn"}:
            raise Refused(f"the option {key} of the append is not read")
    base = dataset_options.parse(proc.option("base") or "")
    data = dataset_options.parse(proc.option("data") or "")
    if (
        base.keep is not None
        or base.drop
        or base.rename
        or base.where
        or data.keep is not None
        or data.drop
        or data.rename
        or data.where
    ):
        raise Refused("the append has data set options")
    if data.name.lower() != made.lower():
        raise Refused(
            f"the append adds {data.text}, not the table the numbering "
            "step makes"
        )


def _step(
    ctx: Context,
    group: Group,
    statements: tuple[Statement, ...],
    closing: Closing,
    added: Added,
    numbered: tuple[str, tuple[tuple[str, exp.Expression], ...], bool, str],
    surrogate: str,
) -> Step:
    """Builds the history step for one load.

    Args:
        ctx: The translation context.
        group: The load being read.
        statements: The statements of the load.
        closing: The closing of the changed rows.
        added: The new versions.
        numbered: The result of the numbering step.
        surrogate: The key column that is numbered.

    Returns:
        The step that appends the new rows to the history table.

    Raises:
        Refused: When the source cannot be tested, the closing sets a column
            the new versions do not set, or the source is a Stub.
    """
    _, new, digest, _ = numbered
    table = exp.to_table(group.table)
    source = dataset_options.parse(
        f"{closing.source.db}.{closing.source.name}"
        if closing.source.db
        else closing.source.name
    )
    target = {
        c.lower() for c in (surrogate, *added.columns, *(n for n, _ in new))
    }
    for name, _ in closing.sets:
        if name.lower() not in target:
            raise Refused(
                f"the closing sets {name}, which the new versions do not "
                "set, so the rows it closes and the ones added would not "
                "have the same columns"
            )
    columns = list(added.columns)
    for item in closing.tracked.find_all(exp.Column):
        if item.table == "final" and item.name.lower() not in {
            c.lower() for c in columns
        }:
            columns.append(item.name)
    ref = ctx.writer_of(library_of(source.library), source.name)
    if isinstance(ref, Stub):
        raise Refused(
            f"reads {source.text}, a Stub, so its rows cannot be tested"
        )
    relation = source.relation(columns)
    tree = exp.select(*[exp.column(c, table=ALIAS) for c in columns]).from_(
        relation
    )
    step = ctx.make_step(table, tree, statements)
    step.existing = "history"
    step.appends = True
    step.key = (closing.key,)
    step.history = History(
        key=closing.key,
        surrogate=surrogate,
        flag=closing.flag,
        current=closing.current,
        columns=added.columns,
        changed=closing.tracked,
        closed=closing.sets,
        new=new,
        order=added.order,
    )
    if digest:
        step.flags = (*step.flags, DIGEST_FLAG)
    found = next(
        r
        for r in step.inputs
        if (r.library, r.name) == (library_of(source.library), source.name)
    )
    if found.writer is not None:
        proc_parts.keep_as_model(found.writer)
    step.unique_in = ((found, (closing.key,)),)
    return step
