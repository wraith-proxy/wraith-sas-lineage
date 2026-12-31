"""For lineage: PROC TRANSPOSE columns the program itself states.

Only for lineage. The new columns are named by the values of the ID variables,
or counted by the rows of a BY group. They are listed only where the rows are
typed into the program and reach the step through steps that keep every row and
copy the values (`held`). `sas-dbt` never comes here.

`step` answers with a step whose query names every column, or with None:
it says so for any form whose names SAS's pages do not settle, and for any
the pages and a run of SAS-like software give differently.
"""

from __future__ import annotations

import datetime
import re

from sqlglot import exp

from sas_lineage.secrets import cut
from sas_lineage.translator import dataset_options, proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.dataset_options import ALIAS
from sas_lineage.translator.held import (
    Held,
    Variable,
    formats_of,
    labelled_of,
    read_by,
    written_out,
)
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Step

# what a step that keeps every row, and moves values only by copying, may
# hold; an assignment gives its column a value the query shows is no copy
_OPTIONS = frozenset("data out name prefix suffix delimiter delim".split())
_STATEMENTS = frozenset("by var id idlabel copy label format".split())
_DATE9 = re.compile(r"date9\.", re.I)
_PLAIN = re.compile(r"\$\w*\.|best\d*\.|\d+\.", re.I)
_NAME = "_name_"
_OTHER_NAMES = re.compile(r"\bvalidvarname\s*=\s*(?!v7\b)\w", re.I)
# statements that may stand in any step and name no variable
_GLOBAL = re.compile(r"goptions|symbol\d*|axis\d*|legend\d*|pattern\d*|ods")


def step(block: Block, ctx: Context) -> Step | None:
    """The step with every column of its output named, or None.

    Args:
        block: The DI step to translate.
        ctx: The translation context of the job.

    Returns:
        The step, or None where its output columns cannot be named.
    """
    proc = proc_parts.parse_proc(block)
    options = {k: v for k, v in proc.options if k != "let"}
    if set(options) - _OPTIONS - {"label"} or not (
        options.get("data") and options.get("out")
    ):
        return None
    if any(
        p.word not in _STATEMENTS and not _GLOBAL.fullmatch(p.word)
        for p in proc.parts
    ):
        return None
    data = dataset_options.parse(options["data"])
    out = dataset_options.parse(options["out"])
    writer = ctx.writer_of(data.library, data.name)
    before = read_by(ctx, writer, block.statements[0])
    if before is None or data.where is not None or out.where is not None:
        return None
    seen, stored = _seen(before, data)
    lists = _lists(proc, seen, prefixed=bool(options.get("prefix")))
    if lists is None:
        return None
    by, copied, ids, variables = lists
    for part in proc.parts:
        if part.word == "label":
            seen.labelled |= labelled_of(part.body)
        elif part.word == "format":
            formats = formats_of(part.body)
            if formats is None:
                return None
            seen.formats.update(formats)
    groups = _groups(seen, by)
    if groups is None or not variables:
        return None
    prefix = _unquoted(options.get("prefix"))
    suffix = _unquoted(options.get("suffix"))
    if ids:
        delimiter = options.get("delimiter", options.get("delim"))
        if len(ids) > 1 and delimiter is None:
            return None
        named = _by_id(
            seen,
            ids,
            groups,
            prefix,
            _unquoted(delimiter),
            suffix,
            let=proc.has("let"),
            v7=not any(
                _OTHER_NAMES.search(proc_parts.without_comments(s.text))
                for s in ctx.statements[: block.statements[0].index]
            ),
        )
    else:
        longest = max((len(g) for g in groups), default=0)
        named = [
            (f"{prefix or 'COL'}{n + 1}{suffix}", None) for n in range(longest)
        ]
    if named is None:
        return None
    return _made(
        ctx, block, data, out, options, seen, stored, lists, groups, named
    )


def family(block: Block, ctx: Context) -> Step | None:
    """The step whose new columns only the rows name.

    Its new columns form one Column family. None is returned where the code
    does not list what gives the values and the names.

    Args:
        block: The DI step to translate.
        ctx: The translation context of the job.

    Returns:
        The step with its Column family, or None.
    """
    proc = proc_parts.parse_proc(block)
    options = {k: v for k, v in proc.options if k != "let"}
    if set(options) - _OPTIONS - {"label"} or not (
        options.get("data") and options.get("out")
    ):
        return None
    lists: dict[str, list[str]] = {"by": [], "copy": [], "id": [], "var": []}
    for part in proc.parts:
        if part.word not in lists:
            if _GLOBAL.fullmatch(part.word):
                continue
            return None
        words = part.body.split()
        body = " ".join(
            w for w in words if w.lower() not in ("descending", "notsorted")
        )
        lists[part.word] += proc_parts.names(body, part.word)
    by, copied, ids, variables = lists.values()
    # with `by` and no `id` the columns are COL1, COL2: `_transpose`
    if not variables or (by and not ids):
        return None
    data = dataset_options.parse(options["data"])
    out = dataset_options.parse(options["out"])
    for one in (data, out):
        if one.where is not None or one.rename or one.drop or one.keep:
            return None
    naming = [n.lower() for n in ids]
    name = "one_new_column_for_each_" + (
        f"value_of_{'_and_'.join(naming)}" if naming else "row_of_input"
    )

    def column(key: str) -> exp.Column:
        """The column of the input table under its alias.

        Args:
            key: The column name.

        Returns:
            The column, qualified by the input's alias.
        """
        return exp.column(key, table=ALIAS)

    first, *rest = [column(v) for v in variables]
    value = exp.Coalesce(this=first, expressions=rest) if rest else first
    if ids:  # the naming columns only choose
        named = [exp.not_(column(k).is_(exp.null())) for k in ids]
        value = exp.case().when(exp.and_(*named), value)
    made = [(k, column(k)) for k in [*by, *copied]]
    made.append(
        (options.get("name") or "_NAME_", exp.Literal.string(variables[0]))
    )
    made.append((name, value))
    tree = exp.select(
        *[exp.alias_(e, exp.to_identifier(n)) for n, e in made]
    ).from_(
        exp.alias_(
            exp.table_(data.table.name, db=data.table.db or None), ALIAS
        )
    )
    tree.meta["unlisted"] = "the rows decide the names of some columns"
    tree.meta["family"] = (
        name,
        {
            "naming": naming,
            "prefix": _unquoted(options.get("prefix")),
            "suffix": _unquoted(options.get("suffix")),
        },
    )
    return ctx.make_step(out.table, tree, block.statements)


def _seen(
    before: Held, data: dataset_options.DataSet
) -> tuple[Held, dict[str, str]]:
    """The input as the step sees it under data= options.

    It also gives the name each variable has in the table.

    Args:
        before: The input table as the job holds it before the step.
        data: The data= dataset with its rename, keep and drop options.

    Returns:
        The input as the step sees it, and a map from lower-cased names to the
        table's own names.
    """
    renames = {old.lower(): new for old, new in data.rename}
    keep = None if data.keep is None else {n.lower() for n in data.keep}
    drop = {n.lower() for n in data.drop}
    variables, stored, new_key = {}, {}, {}
    for key, variable in before.variables.items():
        if key in drop or (keep is not None and key not in keep):
            continue
        name = renames.get(key, variable.name)
        variables[name.lower()] = Variable(
            name, variable.kind, variable.values
        )
        stored[name.lower()] = variable.name
        new_key[key] = name.lower()
    seen = Held(
        variables,
        before.rows,
        frozenset(new_key[n] for n in before.labelled if n in new_key),
        {new_key[n]: f for n, f in before.formats.items() if n in new_key},
    )
    return seen, stored


def _lists(
    proc: proc_parts.Proc, seen: Held, *, prefixed: bool
) -> tuple[list[str], list[str], list[str], list[str]] | None:
    """BY, COPY, ID and VAR as lower-cased names.

    Returns None where one cannot be written out.

    Args:
        proc: The parsed PROC step.
        seen: The input as the step sees it.
        prefixed: Whether the output names carry a prefix=.

    Returns:
        The BY, COPY, ID and VAR names in that order, or None.
    """
    found = {}
    for word in ("by", "copy", "id", "var", "idlabel"):
        body = " ".join(p.body for p in proc.all(word))
        words = body.split()
        if word == "by":
            if "notsorted" in body.lower().split():
                return None
            words = [w for w in words if w.lower() != "descending"]
        names = written_out(words, seen)
        if names is None:
            return None
        found[word] = names
    by, copied, ids = found["by"], found["copy"], found["id"]
    taken = {*by, *copied}
    if not ids and _NAME in seen.variables:
        if _NAME not in {*taken, *found["var"]}:
            # SAS's pages give the prefix the last word here, not all that
            # runs SAS code does
            if prefixed:
                return None
            ids = [_NAME]
    variables = found["var"]
    if not proc.all("var"):
        rest = [
            (key, v.kind)
            for key, v in seen.variables.items()
            if key not in {*taken, *ids, *found["idlabel"]}
        ]
        if any(kind is None for _, kind in rest):
            return None
        variables = [key for key, kind in rest if kind == "num"]
    return by, copied, ids, variables


def _groups(seen: Held, by: list[str]) -> list[list[int]] | None:
    """The rows of each BY group, in order.

    Args:
        seen: The input as the step sees it.
        by: The BY variables, lower-cased; empty when there is no BY.

    Returns:
        The row indexes of each BY group, in order; None where a BY key has no
        values.
    """
    if not by:
        return [list(range(seen.rows))]
    values = [seen.variables[n].values for n in by]
    if any(v is None for v in values):
        return None
    groups: dict[tuple, list[int]] = {}
    for row, key in enumerate(zip(*values)):
        groups.setdefault(key, []).append(row)
    return list(groups.values())


def _by_id(
    seen: Held,
    ids: list[str],
    groups: list[list[int]],
    prefix: str,
    delimiter: str | None,
    suffix: str,
    *,
    let: bool,
    v7: bool,
) -> list[tuple[str, dict[str, str]]] | None:
    """Each new column in first-use order, with its ID values.

    Args:
        seen: The input as the step sees it.
        ids: The ID variables that name the new columns.
        groups: The row indexes of each BY group.
        prefix: The text put before each name.
        delimiter: The text between ID values, or None for one ID.
        suffix: The text put after each name.
        let: Whether the PROC has the LET option, which allows duplicate names.
        v7: Whether validvarname=v7 is in force, so names are made as the text
            gives them.

    Returns:
        The new columns as (name, ID values), or None where not certain.
    """
    variables = [seen.variables[n] for n in ids]
    if any(v.values is None for v in variables):
        return None
    named: dict[str, tuple[str, dict[str, str]]] = {}
    for group in groups:
        used = set()
        for row in group:
            values = [v.values[row] for v in variables]
            # SAS leaves the row out, which not all that runs SAS code does
            if any(v is None for v in values):
                return None
            parts = [
                _formatted(value, variable, seen.formats.get(key))
                for value, variable, key in zip(values, variables, ids)
            ]
            if None in parts:
                return None
            text = prefix + delimiter.join(parts) + suffix
            name = _as_name(text)
            # only v7 is sure to change what is not valid in a name
            if name is None or not v7 and name != text:
                return None
            where = dict(zip(ids, values))
            first = named.setdefault(name.lower(), (name, where))
            # two values make one name, or SAS stops at a second row
            if first[1] != where or (name in used and not let):
                return None
            used.add(name)
    return list(named.values())


def _formatted(value: str, variable: Variable, form: str | None) -> str | None:
    """The formatted value of an ID, or None if uncertain.

    Args:
        value: The raw value of the ID.
        variable: The variable the ID comes from.
        form: The format of the ID, if any.

    Returns:
        The value as SAS would print it, or None.
    """
    if variable.kind == "text":
        if form and not re.fullmatch(r"\$\d*\.", form):
            return None
        width = form[1:-1] if form else ""
        value = value[: int(width)] if width else value
        # SAS writes P, N and D for these in a text that reads as a number
        return None if re.fullmatch(r"[+-]?\d*\.?\d+", value) and (
            not value.isdigit()
        ) else value  # fmt: skip
    if variable.kind != "num" or not value.isdigit() or len(value) > 12:
        return None
    if form and _DATE9.fullmatch(form):
        day = datetime.date(1960, 1, 1) + datetime.timedelta(int(value))
        return day.strftime("%d%b%Y").upper()
    if form and not _PLAIN.fullmatch(form):
        return None
    return str(int(value))


def _as_name(text: str) -> str | None:
    """The variable name SAS makes of a text.

    This applies the validvarname=v7 rules.

    Args:
        text: The text to make a name of.

    Returns:
        The name, cut to 32 characters, or None if the text is not ASCII or is
        blank.
    """
    if not text.isascii() or not text.strip():
        return None
    name = re.sub(r"\W", "_", text)
    return cut("_" + name if name[0].isdigit() else name, 32)


def _unquoted(value: str | None) -> str:
    """The value without its surrounding quotes.

    Args:
        value: The option value, or None if absent.

    Returns:
        The value stripped of quotes, or an empty string.
    """
    return (value or "").strip("'\"")


def _made(
    ctx: Context,
    block: Block,
    data: dataset_options.DataSet,
    out: dataset_options.DataSet,
    options: dict[str, str | None],
    seen: Held,
    stored: dict[str, str],
    lists: tuple[list[str], list[str], list[str], list[str]],
    groups: list[list[int]],
    named: list[tuple[str, dict[str, str] | None]],
) -> Step | None:
    """The output step with its named columns, or None.

    Args:
        ctx: The translation context of the job.
        block: The DI step being translated.
        data: The input dataset with its options.
        out: The output dataset with its options.
        options: The PROC options, without LET.
        seen: The input as the step sees it.
        stored: Each lower-cased name mapped to the name it has in the table.
        lists: The BY, COPY, ID and VAR names.
        groups: The row indexes of each BY group.
        named: The new columns, each with the ID values that fill it.

    Returns:
        The step, or None where output names collide or no column is left.
    """
    by, copied, ids, variables = lists
    name_column = options.get("name") or "_NAME_"
    label_column = options.get("label") or "_LABEL_"
    kinds = {seen.variables[v].kind for v in variables}
    kind = kinds.pop() if len(kinds) == 1 else None

    def column(key: str) -> exp.Column:
        """The column of the input under its name in the table.

        Args:
            key: The lower-cased variable name.

        Returns:
            The column with the name it has in the table.
        """
        return exp.column(stored.get(key, key), table=ALIAS)

    def value_of() -> exp.Expression:
        """The first non-missing VAR column of the input.

        Returns:
            The COALESCE of the VAR columns, or the single VAR column.
        """
        first, *rest = [column(v) for v in variables]
        return exp.Coalesce(this=first, expressions=rest) if rest else first

    made = [(seen.variables[k].name, column(k)) for k in [*by, *copied]]
    made.append(
        (name_column, exp.Literal.string(seen.variables[variables[0]].name))
    )
    if seen.labelled & set(variables):
        made.append((label_column, exp.Literal.string(label_column)))
    for name, where in named:
        value = value_of()
        if where:
            test = exp.and_(
                *[
                    exp.EQ(this=column(k), expression=exp.Literal.string(v))
                    for k, v in where.items()
                ]
            )
            value = exp.case().when(test, value)
        made.append((name, value))
    keys = [n.lower() for n, _ in made]
    if len(set(keys)) != len(keys):
        return None
    tree = exp.select(
        *[exp.alias_(e, exp.to_identifier(n)) for n, e in made]
    ).from_(
        exp.alias_(
            exp.table_(data.table.name, db=data.table.db or None), ALIAS
        )
    )
    table = None
    if not copied:
        table = _transposed(
            seen, by, variables, ids, groups, named, name_column, kind
        )
    renames = {old.lower(): new for old, new in out.rename}
    keep = None if out.keep is None else {n.lower() for n in out.keep}
    drop = {n.lower() for n in out.drop}
    left = [
        exp.alias_(e.unalias(), renames.get(e.alias.lower(), e.alias))
        for e in tree.expressions
        if e.alias.lower() not in drop
        and (keep is None or e.alias.lower() in keep)
    ]
    if not left:
        return None
    tree.set("expressions", left)
    if table is not None:
        kept = {
            renames.get(k, v.name).lower(): Variable(
                renames.get(k, v.name), v.kind, v.values
            )
            for k, v in table.variables.items()
            if k not in drop and (keep is None or k in keep)
        }
        table = Held(kept, table.rows)
    tree.meta["listed"] = True
    tree.meta["held"] = table
    return ctx.make_step(out.table, tree, block.statements)


def _transposed(
    seen: Held,
    by: list[str],
    variables: list[str],
    ids: list[str],
    groups: list[list[int]],
    named: list[tuple[str, dict[str, str] | None]],
    name_column: str,
    kind: str | None,
) -> Held:
    """The rows of the output, one per BY group and VAR variable.

    Args:
        seen: The input as the step sees it.
        by: The BY variables.
        variables: The VAR variables.
        ids: The ID variables that named the new columns.
        groups: The row indexes of each BY group.
        named: The new columns, each with the ID values that fill it.
        name_column: The name of the column that holds each VAR variable's
            name.
        kind: The kind shared by the VAR variables, or None if they differ.

    Returns:
        The transposed table, with one row per group and variable.
    """
    rows = [(group, v) for group in groups if group for v in variables]
    columns = {}
    for key in by:
        was = seen.variables[key]
        values = tuple(was.values[group[0]] for group, _ in rows)
        columns[key] = Variable(was.name, was.kind, values)
    columns[name_column.lower()] = Variable(
        name_column,
        "text",
        tuple(seen.variables[v].name for _, v in rows),
    )
    for n, (name, where) in enumerate(named):
        cells = []
        for group, variable in rows:
            values = seen.variables[variable].values
            if where:
                at = [
                    r
                    for r in group
                    if all(
                        seen.variables[k].values[r] == v
                        for k, v in where.items()
                    )
                ]
            else:
                at = group[n : n + 1]
            cells.append(values[at[-1]] if values and at else None)
        known = kind and all(seen.variables[v].values for v in variables)
        columns[name.lower()] = Variable(
            name, kind, tuple(cells) if known else None
        )
    return Held(columns, len(rows))
