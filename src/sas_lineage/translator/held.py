"""For lineage only: what a table holds, as the program itself says.

The columns of PROC TRANSPOSE and the variable lists that pick by type rest on
this. Rows are known where typed into the program and reach the table through
steps that keep every row and copy the values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import expand_ranges
from sas_lineage.parser.typed_values import ROWS_LEFT_OUT, only_read
from sas_lineage.translator import proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.steps import Statement, Step

_QUOTED = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
_ASSIGNS = re.compile(r"([A-Za-z_]\w*)\s*=(?!=)")
# The statements that are followed in full: they keep every row, and move a
# value only by copying. A statement of any other form, and any other option,
# leaves the table unknown.
_ANY = frozenset(
    "keep drop rename retain label format informat length by input datalines "
    "cards lines datalines4 cards4 lines4 infile run quit title footnote "
    "options".split()
)
_NAME = r"[\w.]+"
_OPTIONS = r"(?:\s*\((?:[^()]|\([^()]*\))*\))?"
_ITEM = r"(?:\w+\.)?(?:\*|\w+(?:\s+as\s+\w+)?)"
_FORMS = tuple(
    re.compile(form, re.I)
    for form in (
        rf"(?:data|set)\s+{_NAME}{_OPTIONS}",
        rf"create\s+table\s+{_NAME}{_OPTIONS}\s+as\s+select\s+"
        rf"{_ITEM}(?:\s*,\s*{_ITEM})*\s+from\s+{_NAME}{_OPTIONS}"
        r"(?:\s+(?:as\s+)?\w+)?",
        rf"proc\s+sort(?:\s+(?:(?:data|out)\s*=\s*{_NAME}{_OPTIONS}"
        r"|force|equals|threads|nothreads|tagsort|presorted))*",
    )
)
_FOLLOWED_OPTION = re.compile(
    r"\brename\s*=\s*\([^()]*\)|\blabel\s*=\s*''"
    r"|\b(?:keep|drop)\s*=(?:\s*(?![A-Za-z_]\w*\s*=)[\w:\-]+)+",
    re.I,
)
_SQL = re.compile(
    r"proc\s+sql(?:\s+(?:noprint|print|feedback|nofeedback|number|nonumber"
    r"|stimer|nostimer))*",
    re.I,
)
_LENGTHS = re.compile(r"((?:[A-Za-z_]\w*\s+)+)(\$\s*)?(\d+)\.?\s*")


@dataclass(frozen=True)
class Variable:
    """`kind` is "num" or "text", and `values` has one entry per row.

    `values` is None where the program does not say.
    """

    name: str
    kind: str | None = None
    values: tuple | None = None


@dataclass
class Held:
    """A table as the program fixes it: variables, rows, labels, formats.

    Variables are lower-cased names, in order. Labels and formats are those the
    program states.
    """

    variables: dict[str, Variable]
    rows: int
    labelled: frozenset = frozenset()
    formats: dict[str, str] = field(default_factory=dict)


def read_by(ctx: Context, writer: Step | None, at: Statement) -> Held | None:
    """What a step's output still holds at a later statement.

    Gives None when a statement in between may change the table, or when an
    earlier statement may drop rows, since the held state is then not known.

    Args:
        ctx: the translation context holding every statement of the job
        writer: the step that wrote the table, or another value if none
        at: the statement that reads the table

    Returns:
        What the table holds at that statement, or None when it is not known.
    """
    if not isinstance(writer, Step):
        return None
    between = ctx.statements[writer.statements[-1].index + 1 : at.index]
    if not only_read(map(_bare, between), writer.output.name):
        return None
    if any(ROWS_LEFT_OUT.search(_bare(s)) for s in ctx.statements[: at.index]):
        return None
    meta = writer.tree.meta
    if "held" not in meta:
        meta["held"] = _held(writer, ctx)
    return meta["held"]


def _bare(statement: Statement) -> str:
    """Statement words with no comment, quotes or semicolon.

    Args:
        statement: the statement whose words are wanted

    Returns:
        The statement's code as plain words, with quoted text emptied.
    """
    text = proc_parts.without_comments(statement.text)
    return _QUOTED.sub("''", text).strip(" \t\r\n;")


def _held(step: Step, ctx: Context) -> Held | None:
    """The variables a step leaves in its output table.

    Uses rows already read from the log when they are there; otherwise works
    through a plain SELECT. None where the step cannot be followed with
    certainty.

    Args:
        step: the step whose output table is described
        ctx: the translation context holding every statement of the job

    Returns:
        The held table after the step, or None when it cannot be known.
    """
    typed = step.tree.meta.get("typed_rows")
    if typed:
        names, kinds, rows = typed
        variables = {
            n.lower(): Variable(n, k, tuple(r[i] for r in rows))
            for i, (n, k) in enumerate(zip(names, kinds))
        }
        return _described(Held(variables, len(rows)), step)
    parts = {k for k, v in step.tree.args.items() if v}
    if not isinstance(step.tree, exp.Select) or parts - {
        "expressions",
        "from_",
        "from",
    }:
        return None
    if not all(_followed(s) for s in step.statements):
        return None
    if not _plain_sql(step, ctx):
        return None
    source = step.tree.find(exp.From)
    if source is None or not isinstance(source.this, exp.Table):
        return None
    writer = next(
        (
            ref.writer
            for ref in step.inputs
            if ref.name == source.this.name.lower()
        ),
        None,
    )
    before = read_by(ctx, writer, step.statements[0])
    if before is not None and _bare(step.statements[0]).lower().startswith(
        "proc"
    ):
        before = _sorted(before, step)
    if before is None:
        return None
    assigned = {
        m[1].lower()
        for s in step.statements
        if s.keyword not in _ANY and (m := _ASSIGNS.match(_bare(s)))
    }
    variables, renamed = {}, {}
    for item in step.tree.expressions:
        if isinstance(item, exp.Star):
            variables.update(before.variables)
            renamed.update({k: k for k in before.variables})
            continue
        name = item.alias_or_name
        value = item.unalias()
        old = value.name.lower() if isinstance(value, exp.Column) else ""
        # an assignment over a variable keeps that variable's length
        over = name.lower() in assigned and name.lower() in before.variables
        if over and old != name.lower():
            variables[name.lower()] = Variable(name)
        elif old in before.variables:
            was = before.variables[old]
            variables[name.lower()] = Variable(name, was.kind, was.values)
            renamed[old] = name.lower()
        else:
            variables[name.lower()] = Variable(name)
    after = Held(
        variables,
        before.rows,
        frozenset(renamed[n] for n in before.labelled if n in renamed),
        {renamed[n]: f for n, f in before.formats.items() if n in renamed},
    )
    return _described(after, step)


def _followed(statement: Statement) -> bool:
    """Whether a statement's effect on variables can be followed.

    Options in parentheses count as followed only when they just name or pick
    variables.

    Args:
        statement: the statement to check

    Returns:
        True when the statement can be followed, otherwise False.
    """
    text = _bare(statement)
    if not text or statement.keyword in _ANY:
        return True
    if _ASSIGNS.match(text):
        return True
    if not any(form.fullmatch(text) for form in _FORMS):
        return False
    # every option in parentheses is one that only names or picks variables
    return all(
        not _FOLLOWED_OPTION.sub("", options).strip()
        for options in re.findall(r"\(((?:[^()]|\([^()]*\))*)\)", text)
    )


def _plain_sql(step: Step, ctx: Context) -> bool:
    """Whether the PROC SQL around a step drops no rows.

    Args:
        step: the step whose enclosing PROC SQL is checked
        ctx: the translation context holding every statement of the job

    Returns:
        True when no option of the enclosing PROC SQL leaves rows out.
    """
    first = step.statements[0]
    if first.keyword != "create":
        return True
    for statement in reversed(ctx.statements[: first.index]):
        text = _bare(statement)
        if statement.keyword == "reset":
            return False
        if statement.keyword == "proc":
            return bool(_SQL.fullmatch(text))
    return False


def _sorted(before: Held, step: Step) -> Held | None:
    """The held table re-ordered as a PROC SORT would order it.

    Missing numbers sort first. Text that is not plain ASCII is not sorted,
    since its order cannot be given with certainty.

    Args:
        before: the held table before the sort
        step: the PROC SORT step whose BY statements give the order

    Returns:
        The table in BY order, or None when a key cannot be sorted with
        certainty.
    """
    words = [
        w
        for s in step.statements
        if s.keyword == "by"
        for w in _bare(s).split()[1:]
    ]
    keys, descending = [], False
    for word in words:
        if word.lower() == "descending":
            descending = True
            continue
        variable = before.variables.get(word.lower())
        if variable is None or variable.values is None:
            return None
        if variable.kind == "num":
            # a missing value sorts first
            key = [
                float("-inf") if v is None else float(v)
                for v in variable.values
            ]
        elif variable.kind == "text":
            key = [v or "" for v in variable.values]
            if not all(v.isascii() for v in key):
                return None
        else:
            return None
        keys.append((key, descending))
        descending = False
    order = list(range(before.rows))
    for key, reverse in reversed(keys):
        order.sort(key=key.__getitem__, reverse=reverse)
    variables = {
        name: Variable(
            v.name,
            v.kind,
            None if v.values is None else tuple(v.values[i] for i in order),
        )
        for name, v in before.variables.items()
    }
    return Held(variables, before.rows, before.labelled, before.formats)


def _described(table: Held, step: Step) -> Held | None:
    """Labels, formats and lengths that a step's statements set.

    A blank label takes the label away. A statement that is not followed makes
    the result None.

    Args:
        table: the held table to add the labels, formats and lengths to
        step: the step whose statements are read

    Returns:
        The table with those labels, formats and lengths applied, or None where
        a statement is not followed.
    """
    for statement in step.statements:
        text = proc_parts.without_comments(statement.text).strip(" \t\r\n;")
        word, _, body = text.partition(" ")
        if word.lower() == "label":
            # a blank label takes the label away
            if re.search(r"=\s*(?:' *'|\" *\"|$)", body):
                return None
            table.labelled |= labelled_of(body)
        elif word.lower() == "format":
            formats = formats_of(body)
            if formats is None:
                return None
            table.formats.update(formats)
        elif word.lower() == "length" and not _cut(table, body):
            return None
    return table


def _cut(table: Held, body: str) -> bool:
    """Drops text values that a LENGTH statement may have cut.

    Values longer than the new width are removed from the held table, since the
    length may have cut them.

    Args:
        table: the held table to change
        body: the words of the LENGTH statement without its keyword

    Returns:
        True when the LENGTH statement is followed, otherwise False.
    """
    if not re.fullmatch(rf"(?:{_LENGTHS.pattern})+", body):
        return False
    for names, text, width in _LENGTHS.findall(body):
        for name in names.lower().split() if text else ():
            was = table.variables.get(name)
            if was and any(
                len(v or "") > int(width) for v in was.values or ()
            ):
                table.variables[name] = Variable(was.name, was.kind)
    return True


def labelled_of(body: str) -> set[str]:
    """Lowercase names of variables a LABEL body gives labels.

    Args:
        body: the words of a LABEL statement without its keyword

    Returns:
        The lowercase names of the variables that have a label.
    """
    return {
        n.lower() for n in re.findall(r"(\w+)\s*=", _QUOTED.sub("''", body))
    }


def formats_of(body: str) -> dict[str, str] | None:
    """Formats each variable a FORMAT body names, or None.

    A format is a word with a period in it. Names with no format after them
    have their format taken away, recorded as an empty string. A body that
    picks variables by a list, or does more, is not followed.

    Args:
        body: the words of a FORMAT statement without its keyword

    Returns:
        A mapping from lowercase variable name to format, with an empty string
        where a format is taken away, or None when not followed.
    """
    if any(
        "=" in w or "." not in w and re.search(r"[-:]|^_\w+_$", w)
        for w in body.split()
    ):
        return None
    found, waiting = {}, []
    for word in body.split():
        if "." in word:
            found.update(dict.fromkeys(waiting, word))
            waiting = []
        else:
            waiting.append(word.lower())
    found.update(dict.fromkeys(waiting, ""))
    return found


def written_out(words: list[str], seen: Held) -> list[str] | None:
    """A variable list with special names expanded from the input.

    Returns None when a name is not in the input or a kind of variable cannot
    be told, since the list then cannot be written out with certainty.

    Args:
        words: the words of the variable list as written in the code
        seen: the table whose variables the list names

    Returns:
        The expanded variable names without repeats, or None when a name is not
        in the input.
    """
    names: list[str] = []
    kinds = {"_numeric_": "num", "_character_": "text", "_char_": "text"}
    for word in expand_ranges(" ".join(words)).lower().split():
        if word in kinds or word == "_all_":
            if any(v.kind is None for v in seen.variables.values()):
                return None
            names += [
                k
                for k, v in seen.variables.items()
                if word == "_all_" or v.kind == kinds[word]
            ]
        elif word.endswith(":"):
            names += [k for k in seen.variables if k.startswith(word[:-1])]
        else:
            names.append(word)
    if any(n not in seen.variables for n in names):
        return None
    return list(dict.fromkeys(names))
