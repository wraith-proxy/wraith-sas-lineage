"""PROC SQL: `create table <target> as <select>`."""

import logging
import re
from collections.abc import Callable

import sqlglot
from sqlglot import exp

from sas_lineage.parser.constraints import only_constrains
from sas_lineage.secrets import cut
from sas_lineage.translator import (
    column_text,
    dataset_options,
    proc_sql_change,
    proc_sql_query,
    proc_sql_set,
    sas_rows,
)
from sas_lineage.translator.context import Context, step_columns
from sas_lineage.translator.refused import Refused, for_columns, for_lineage
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import (
    Flag,
    Result,
    Statement,
    Step,
    Untranslated,
)
from sas_lineage.translator.tables import PASS_THROUGH

CREATE = re.compile(r"create\s+(?:table|view)\b", re.IGNORECASE)
VIEW = re.compile(r"create\s+view\b", re.IGNORECASE)
VIEW_IS_LAZY = (
    "SAS reads a view's tables when the view is read; this reads them as "
    "they were when the view was made"
)


ONLY_CONSTRAINS = (
    "adds or drops a `not null` or primary key constraint, which changes no "
    "column"
)


def read(block: Block, ctx: Context) -> Result | None:
    """Turns a PROC SQL block into steps and untranslated code.

    Statements that only set constraints are set aside. A table emptied by a
    delete and never loaded again is stubbed.

    Args:
        block: The block to read, which must be a PROC SQL block.
        ctx: The translation context for the program being read.

    Returns:
        The steps and untranslated parts found, or None when the block is not
        PROC SQL.
    """
    if block.kind != "proc sql":
        return None
    header, *body = block.statements
    closing = body.pop() if body and body[-1].keyword == "quit" else None
    result = Result()
    emptied: dict = {}
    aside: list[Statement] = []
    for statement in body:
        if ctx.for_lineage and only_constrains(statement.text):
            aside.append(statement)
            continue
        held = proc_sql_change.emptied(ctx)
        loose = ctx.for_lineage and column_text.uses_an_sql_name(
            statement.text
        )
        outcome = "" if loose else _outcome(statement, ctx)
        if isinstance(outcome, str) and ctx.for_lineage:
            proc_sql_change.EMPTIED[ctx] = held
            with for_columns():
                outcome = _outcome(statement, ctx)
        if isinstance(outcome, proc_sql_change.Emptied):
            emptied[outcome.key] = outcome
            continue
        if isinstance(outcome, Step):
            stale = sorted(
                f"{i.library}.{i.name}"
                for i in outcome.inputs
                if (i.library, i.name) in emptied
            )
            if stale:
                outcome = (
                    f"reads {stale[0]}, which an earlier delete emptied "
                    "and nothing has loaded again, so SAS reads no rows "
                    "from it"
                )
        if isinstance(outcome, Step):
            gone = emptied.pop(
                (outcome.output.library, outcome.output.name), None
            )
            if gone:
                outcome.statements = (gone.statement, *outcome.statements)
            result.steps.append(outcome)
            continue
        made = ctx.stubbed((statement,), outcome)
        result.steps.extend(made.steps)
        result.untranslated.extend(made.untranslated)
    for gone in emptied.values():
        proc_sql_change.EMPTIED[ctx].discard(gone.key)
        made = ctx.stubbed(
            (gone.statement,),
            "deletes every row of a table the program never makes, and "
            "nothing in this PROC SQL loads it again",
        )
        result.steps.extend(made.steps)
        result.untranslated.extend(made.untranslated)
    wrappers = (header, *([closing] if closing else []))
    if result.steps:
        first, last = result.steps[0], result.steps[-1]
        first.statements = (header, *first.statements)
        if closing:
            last.statements = (*last.statements, closing)
        if aside:
            result.untranslated.append(
                Untranslated(tuple(aside), ONLY_CONSTRAINS)
            )
    else:
        only = aside and len(aside) == len(body)
        result.untranslated.append(
            Untranslated(
                (header, *aside, *wrappers[1:]),
                ONLY_CONSTRAINS if only else "no query",
            )
        )
    return result


def _outcome(
    statement: Statement, ctx: Context
) -> Step | proc_sql_change.Emptied | str:
    """Reads one PROC SQL statement as a step or a refusal.

    For lineage, table options that change no column are left out first, and a
    table's column list is read separately.

    Args:
        statement: The PROC SQL statement to read.
        ctx: The translation context for the program being read.

    Returns:
        A Step, an Emptied record for a delete, or the reason the statement is
        not translated.
    """
    if for_lineage():
        text = _without_harmless(statement.text)
    else:
        text = _STORAGE_OPTIONS.sub(r"\1", statement.text)
    # Lineage asks only which columns the new table holds.
    if for_lineage() and (found := _LIST_OPTIONS.match(text)):
        query = found[1] + text[found.end() :]
        step = _create(statement, ctx, query, found[0])
        if isinstance(step, Step):
            step.flags = (*step.flags, Flag("table-options", _OPTIONS_READ))
        return step
    if text != statement.text:
        return _create(statement, ctx, text)
    changed = proc_sql_change.read(statement, ctx)
    return _create(statement, ctx) if changed is None else changed


_NEW_TABLE = re.compile(r"\s*create\s+(?:table|view)\s+(?=[\w.]+\s*\()", re.I)


def _without_harmless(text: str) -> str:
    """Drops new-table options that change no column or source.

    `text` without the options of the new table that change no column and no
    source; as written if its options cannot be read. The text is also kept as
    written when the brackets may hold column definitions.

    Args:
        text: The statement text to trim.

    Returns:
        The text with the harmless options removed, or the text as written.
    """
    found = _NEW_TABLE.match(text)
    if not found:
        return text
    try:
        written, end = dataset_options.take_dataset(text, found.end())
        name, options = written.split("(", 1)
        options = options.removesuffix(")")
        items = dataset_options.telling_options(options)
    except Refused:
        return text
    # without `as` the bracket may hold column definitions
    if not re.match(r"\s*as\b", text[end:], re.I):
        return text
    if len(items) == len(dataset_options.split_options(options)):
        return text
    kept = " ".join(f"{option}={value}" for option, value in items)
    return f"{found[0]}{name.strip()}{f'({kept})' if kept else ''}{text[end:]}"


# For `sas-dbt`: options that say how the table is stored, not what it
# holds.
_STORAGE_OPTIONS = re.compile(
    r"\s*(create\s+(?:table|view)\s+[\w.]+)\s*"
    r"\((?:\s*(?:compress|label|index|reuse|bufsize|bufno|replace|sortedby)"
    r"\s*=\s*(?:'[^']*'|\"[^\"]*\"|\((?:[^()]|\([^()]*\))*\)|\w+))+\s*\)"
    r"(?=\s*as\b)",
    re.I,
)


_OPTIONS_READ = (
    "could not be translated with keep=, drop= or rename= on the new table; "
    "only which columns it holds is read"
)

# Options of the new table that say which of its columns it holds.
_LIST_OPTIONS = re.compile(
    r"\s*(create\s+(?:table|view)\s+[\w.]+)\s*"
    r"\((?:\s*(?:(?:keep|drop)\s*=(?:\s*(?!(?:keep|drop|rename)\b)\w+)+"
    r"|rename\s*=\s*\([^()]*\)))+\s*\)"
    r"(?=\s*as\b)",
    re.I,
)


def _renames_a_star(query: exp.Expression, options: str) -> bool:
    """Tells whether rename= applies to a star query.

    Args:
        query: The query that makes the new table.
        options: The dataset options of the new table.

    Returns:
        True when the options contain rename= and the query has a star in its
        select list.

    Raises:
        Refused: When rename= is used on a table made from something other than
            a plain select.
    """
    if "rename" not in options.lower():
        return False
    if not isinstance(query, exp.Select):
        raise Refused("rename= on a table made with `*`")
    return any(e.is_star for e in query.expressions)


def _renamed_star(query: exp.Select, options: str) -> exp.Select:
    """Moves dataset options onto each star of a query.

    `rename=` goes on each `*`: which columns it holds, only its tables say.
    Refused when rename= changes a column written beside a star, or when keep=
    appears with other columns.

    Args:
        query: The select query that makes the new table.
        options: The dataset options of the new table, including any CREATE
            keyword.

    Returns:
        The query with the options set on each of its stars.

    Raises:
        Refused: When rename= changes a column written beside a star, or when
            keep= appears with other columns on a star.
    """
    written = CREATE.sub("", options.lstrip(), count=1)
    data_set = dataset_options.parse(written)
    named = [e for e in query.expressions if not e.is_star]
    # SAS keeps the first column of a name, so whether an option means the
    # one written here or the one a `*` holds is not known
    changed = {n.lower() for pair in data_set.rename for n in pair}
    if changed & {e.alias_or_name.lower() for e in named}:
        raise Refused("rename= of a column written beside a `*`")
    if data_set.keep is not None:
        if named:
            raise Refused("keep= and rename= on a `*` with other columns")
        return data_set.shape(exp.select("*").from_(query.subquery()))
    _listed(query, options)
    for item in query.expressions:
        if item.is_star:
            star = item if isinstance(item, exp.Star) else item.this
            star.set("except_", [exp.column(n) for n in data_set.drop])
            star.set(
                "rename",
                [exp.alias_(exp.column(o), n) for o, n in data_set.rename],
            )
    return query


def _listed(query: exp.Expression, options: str) -> None:
    """Trims a query's columns to those its options keep.

    Stars are left as they are; what a star holds is for _off_the_star.

    Args:
        query: The query whose select list is trimmed in place.
        options: The dataset options that keep, drop or rename columns.
    """
    if not options:
        return
    if not isinstance(query, exp.Select):
        return
    stays = _stays(options)
    renamed = dict(re.findall(r"(\w+)\s*=\s*(\w+)", options.lower()))
    left = []
    for item in query.expressions:
        name = item.alias_or_name.lower()
        if not item.is_star and not stays(name):
            continue
        if name in renamed:
            item = exp.alias_(item.unalias(), renamed[name])
        left.append(item)
    query.set("expressions", left)


def _off_the_star(step: Step, options: str) -> None:
    """Removes from each star the columns the options drop.

    Take out of each `*` what the options of the new table leave out.

    Args:
        step: The step whose query stars are changed in place.
        options: The dataset options of the new table.
    """
    names = step_columns(step) if options else None
    stays = _stays(options)
    gone = [exp.column(n) for n in names or () if not stays(n.lower())]
    for item in step.tree.expressions if gone else ():
        if item.find(exp.Star):
            star = item if isinstance(item, exp.Star) else item.this
            star.set("except_", [c.copy() for c in gone])


def _stays(options: str) -> Callable[[str], bool]:
    """Builds a test for which names keep= and drop= let through.

    Args:
        options: The dataset options of the new table.

    Returns:
        A function that takes a column name and says whether the name stays,
        given the name is lowercase.
    """
    words = {
        word.lower(): set(found.lower().split())
        for word, found in re.findall(
            r"\b(keep|drop)\s*=((?:\s*(?!(?:keep|drop|rename)\b)\w+)+)",
            options,
            re.I,
        )
    }
    return lambda name: (
        name not in words.get("drop", ())
        and ("keep" not in words or name in words["keep"])
    )


def _create(
    statement: Statement,
    ctx: Context,
    given: str | None = None,
    options: str = "",
) -> Step | str:
    """Makes a step from a CREATE statement, or says why not.

    A step, or the reason there is none.

    Args:
        statement: The PROC SQL statement to read.
        ctx: The translation context for the program being read.
        given: Text to use in place of the statement text, or None to use the
            statement as written.
        options: The dataset options of the new table, such as keep= or
            rename=, to apply.

    Returns:
        A Step, or the reason it cannot be made as a string.
    """
    if not CREATE.match(statement.text):
        return "PROC SQL statement other than create table or view"
    if found := PASS_THROUGH.search(statement.text):
        return f"pass-through query to {found.group(1)}, another database"
    set_flags: list[Flag] = []
    try:
        text = (given or statement.text).rstrip().rstrip(";")
        parts = proc_sql_set.split(text)
        if parts is None:
            tree = _parse(column_text.to_sql(text))
            query = tree.expression
            if not isinstance(tree, exp.Create) or not isinstance(
                query, exp.Select
            ):
                return f"create table that is not `as select`: {_what(tree)}"
            target = tree.this
        else:
            target = _target(parts.head)
            query, set_flags = proc_sql_set.combine(
                parts, lambda part: _parse(column_text.to_sql(part))
            )
        settled = proc_sql_query.settle(query)
        padded = sas_rows.joins_padded_text(settled)
        mixed = sas_rows.mixes_dates_and_datetimes(settled)
        query = sas_rows.apply(settled)
        if _renames_a_star(query, options):
            query, options = _renamed_star(query, options), ""
        else:
            _listed(query, options)
    except Refused as why:
        return str(why)
    except sqlglot.errors.SqlglotError as error:
        return f"not valid SQL: {_why(error)}"
    step = ctx.make_step(target, query, (statement,))
    _off_the_star(step, options)
    step.flags = (*step.flags, *set_flags)
    if VIEW.match(statement.text):
        step.flags = (*step.flags, Flag("view", VIEW_IS_LAZY))
    if padded:
        step.flags = (*step.flags, Flag("padded-text", sas_rows.PADDED_TEXT))
    if mixed:
        step.flags = (
            *step.flags,
            Flag("date-and-datetime", sas_rows.DATE_AND_DATETIME),
        )
    return step


def _target(head: str) -> exp.Table:
    """Reads the name of the table a CREATE statement makes.

    Args:
        head: The text before the AS of a CREATE statement.

    Returns:
        The table the statement creates.

    Raises:
        Refused: When the name is not a plain table name.
    """
    found = re.match(
        r"create\s+(?:table|view)\s+([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s+as$",
        head.strip(),
        re.IGNORECASE,
    )
    if not found:
        raise Refused("the name of the table to make is not a plain name")
    return exp.to_table(found.group(1))


def _parse(text: str) -> exp.Expression:
    """Parses SQL quietly, refusing a statement only partly read.

    The tree is returned with no warning from the library reaching the user. A
    statement it only half reads, as a `Command`, is not read.

    Args:
        text: The SQL text to parse.

    Returns:
        The syntax tree of the SQL text, unwrapped.

    Raises:
        Refused: When sqlglot reads the text only as a Command.
    """
    logger = logging.getLogger("sqlglot")
    level, logger.level = logger.level, logging.CRITICAL
    try:
        tree = sqlglot.parse_one(text)
    finally:
        logger.level = level
    if isinstance(tree, exp.Command):
        shown = cut(" ".join(text.split()), 50)
        raise Refused(f"not valid SQL: `{shown}` is only partly read")
    return column_text.unwrap(tree)


def _what(tree: exp.Expression) -> str:
    """Describes what a CREATE query is, for a refusal message.

    Args:
        tree: The parsed tree of a CREATE statement.

    Returns:
        A short phrase naming the query kind, or saying that no query follows.
    """
    query = tree.expression if isinstance(tree, exp.Create) else None
    if query is None:
        return "no query follows"
    word = type(query).__name__.lower()
    if isinstance(query, (exp.Union, exp.Except, exp.Intersect)):
        return f"a {word} of queries is not translated yet"
    return f"it is a {word}"


def _why(error: sqlglot.errors.SqlglotError) -> str:
    """Gives sqlglot's error description, without its token dump.

    sqlglot's own description, without its token dump.

    Args:
        error: The sqlglot error to describe.

    Returns:
        The error's description as text, without token detail.
    """
    errors = getattr(error, "errors", None)
    if errors and errors[0].get("description"):
        text = errors[0]["description"]
    else:
        text = str(error).splitlines()[0]
    return re.sub(
        r"<Token token_type: \S+, text: (.*?), line:.*?>", r"\1", text
    )
