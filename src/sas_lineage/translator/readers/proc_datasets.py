"""PROC DATASETS: housekeeping on a library, so most of it writes nothing.

- `delete` is skipped: dbt builds a model whether or not SAS removed the
  table at the end, and what was deleted is not read again.
- `change old=new` renames a table, so it is a step that copies `old` to
  `new`; later reads of `new` follow it. The old name is still built when
  it is a model of its own, which the step says. A lineage reading drops
  the pair when NOWARN is set, the statement is the step's first and `old` is
  certain to be missing from WORK.
- `append base= data=` is read exactly like PROC APPEND (the same code),
  in the library the procedure names.
- `modify` with `rename` renames columns where the table stands. A lineage
  reading follows it as a step that copies the table onto itself; a new
  name that the table has, or had before an earlier rename, is not followed.
- A statement that cannot be translated makes a Stub of each table it
  would write or change, so what reads them waits: `append base=`, a
  `modify` that renames, `exchange` (both), `age` (all), a refused `change`
  (the new name), `copy out=` with a `select` (the selected tables). A
  `modify` with only `label`, `format`, `informat` or `index` changes no
  rows or names. A statement that changes tables it does not name (`copy`
  with no `select`, `kill`, `save`, `repair`) is listed as not translated.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sas_lineage.translator.statements import Statement

import re

from sqlglot import exp

from sas_lineage.secrets import cut
from sas_lineage.translator import proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.proc_parts import Part, Proc
from sas_lineage.translator.readers import proc_append, proc_copy
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import (
    WORKING_LIBRARIES,
    Flag,
    Result,
    Step,
    Untranslated,
    library_of,
)
from sas_lineage.translator.tables import Scan, scan

HEADER = {"lib", "library", "nolist", "nodetails", "details", "nowarn"}
NAME = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?")
PAIR = re.compile(r"([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*=\s*([A-Za-z_]\w*)")
COLUMN_PAIR = re.compile(r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)")
DELETED = (
    "proc datasets delete: dbt builds the model whether or not SAS removed "
    "the table afterwards"
)
HOUSEKEEPING = "proc datasets statement with nothing to translate"
# a `kill` falls under HOUSEKEEPING too: it takes tables away
WRITES_NOTHING = {DELETED, HOUSEKEEPING}


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a PROC DATASETS block into lineage steps.

    Returns None for any other block, so the caller can try another reader. A
    block that is refused becomes Stubs with the reason.

    Args:
        block: The block of SAS statements to translate.
        ctx: The translator context that holds the state of the run.

    Returns:
        The steps and untranslated statements of the block, or None if it is
        not PROC DATASETS.
    """
    if block.kind != "proc datasets":
        return None
    try:
        return _datasets(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


SUBSTATEMENTS = {
    "modify": {
        "rename",
        "format",
        "informat",
        "label",
        "index",
        "attrib",
        "length",
    },
    "copy": {"select", "exclude"},
}
HARMLESS = {"format", "informat", "label", "index", "ic"}
NO_TABLE = (
    "the {word} statement of proc datasets writes no table it names, so "
    "there is no table to make a Stub of"
)


def _datasets(block: Block, ctx: Context) -> Result:
    """Translates each statement group of a PROC DATASETS step.

    Statements that no group places are kept as untranslated housekeeping. For
    lineage, a global LIBNAME or FILENAME between RUN groups is not part of the
    step and is skipped.

    Args:
        block: The PROC DATASETS block to translate.
        ctx: The translator context that holds the state of the run.

    Returns:
        The steps and untranslated statements found in the block.
    """
    proc = proc_parts.parse_proc(block)
    library, doubt = _library(proc, ctx.for_lineage)
    result = Result()
    parts = proc.parts
    i = 0
    while i < len(parts):
        part = parts[i]
        i += 1
        # a global statement between two RUN groups is no part of the step
        if ctx.for_lineage and part.word in {"libname", "filename"}:
            continue
        tail: list[Part] = []
        known = SUBSTATEMENTS.get(part.word, set())
        if ctx.for_lineage and part.word == "modify":
            known = known | {"ic"}
        while i < len(parts) and parts[i].word in known:
            tail.append(parts[i])
            i += 1
        got = _statement(part, tail, library, doubt, block, ctx)
        result.steps += got.steps
        result.untranslated += got.untranslated
    placed = {
        s.index
        for g in (*result.steps, *result.untranslated)
        for s in g.statements
    }
    rest = tuple(s for s in block.statements if s.index not in placed)
    if rest:
        result.untranslated.append(Untranslated(rest, HOUSEKEEPING))
    return result


def _statement(
    part: Part,
    tail: list[Part],
    library: str | None,
    doubt: str,
    block: Block,
    ctx: Context,
) -> Result:
    """Translates one PROC DATASETS statement into steps or stubs.

    A DELETE is recorded as untranslated rather than translated. Anything
    refused becomes a Stub with the reason.

    Args:
        part: The statement to translate, with its own word and text.
        tail: The substatements that belong to the statement, in order.
        library: The library the statement's tables default to.
        doubt: Why the step's options are not understood, or empty.
        block: The block the statement belongs to.
        ctx: The translator context that holds the state of the run.

    Returns:
        The steps and untranslated statements for this statement.
    """
    word = part.word
    statements = (part.statement, *(t.statement for t in tail))
    if word == "delete":
        return Result(untranslated=[Untranslated(statements, DELETED)])
    try:
        if doubt:
            raise UnknownOption(doubt)
        if word == "change":
            return Result(steps=_change(part, library, block, ctx))
        if word == "append":
            return Result(steps=_append(part, library, block, ctx))
        if word == "modify":
            return _modify(part, tail, library, ctx)
        if word == "copy":
            return _copy(part, tail, library, ctx)
        if word == "exchange":
            raise Refused("exchange swaps the names of two tables")
        if word == "age":
            raise Refused("age renames a chain of tables")
        raise Refused(
            f"the {word} statement of proc datasets is not translated"
        )
    except Refused as why:
        return _refused(ctx, statements, str(why), library, part)


def _refused(
    ctx: Context,
    statements: tuple[Statement, ...],
    why: str,
    library: str | None,
    part: Part,
) -> Result:
    """Builds the Stubs for a refused PROC DATASETS statement.

    Each written table gets a Stub that names the table its rows come from. A
    CHANGE with several pairs gets one Stub per pair.

    Args:
        ctx: The translator context that holds the state of the run.
        statements: The statements that make up the refused statement.
        why: The reason the statement is refused.
        library: The library the statement's tables default to.
        part: The parsed statement that was refused.

    Returns:
        The Stub results for the tables the statement writes.
    """
    main = part.body.partition("/")[0]
    if part.word == "change" and PAIR.search(main):
        result = Result()
        for old, new in PAIR.findall(main):
            got = _stub(
                ctx,
                statements,
                why,
                [_qualified(new, library)],
                part,
                [_qualified(old, library)],
            )
            result.steps += got.steps
        return result
    names = _written(part, library)
    reads = []
    if part.word == "append":
        data = NAME.match(dict(_safe_options(main)).get("data") or "")
        reads = [_qualified(data[0], library)] if data else []
    return _stub(ctx, statements, why, names, part, reads)


def _written(part: Part, library: str | None) -> list[str]:
    """Names tables a PROC DATASETS statement writes or changes.

    Names are as written in the code, with the library added when the name has
    none.

    Args:
        part: The parsed statement to read.
        library: The library the statement's tables default to.

    Returns:
        The table names written, or an empty list when there are none.
    """
    main = part.body.partition("/")[0]
    if part.word == "append":
        base = dict(_safe_options(main)).get("base")
        # a table's name stops where its data set options start
        name = NAME.match(base or "")
        return [_qualified(name[0], library)] if name else []
    if part.word == "exchange":
        return [
            _qualified(n, library) for pair in PAIR.findall(main) for n in pair
        ]
    if part.word == "age":
        return [_qualified(n, library) for n in NAME.findall(main)]
    if part.word == "contents":
        return [
            f"{t[0]}.{t[2]}" if t[0] else t[2]
            for t in scan((part.statement,)).writes
        ]
    return []


def _safe_options(text: str) -> tuple[tuple[str, str], ...]:
    """Reads a statement's options; none when they are unreadable.

    A refusal while reading is caught here, so the caller gets no options
    rather than an error.

    Args:
        text: The statement text whose options are read.

    Returns:
        The option names and values, or an empty tuple when they cannot be
        read.
    """
    try:
        return proc_parts.options_of(text)
    except Refused:
        return ()


def _stub(
    ctx: Context,
    statements: tuple[Statement, ...],
    why: str,
    names: Sequence[str],
    part: Part,
    reads: Sequence[str] = (),
) -> Result:
    """Builds the Stub for a statement that cannot be translated.

    With no tables named, the statement is recorded as untranslated instead,
    since there is no table to stub.

    Args:
        ctx: The translator context that holds the state of the run.
        statements: The statements the Stub holds as its original code.
        why: The reason the statement cannot be translated.
        names: The tables the statement writes.
        part: The parsed statement the Stub is for.
        reads: The tables the rows come from, empty when none are known.

    Returns:
        The Stub result, or untranslated statements when no table is named.
    """
    if not names:
        return Result(
            untranslated=[
                Untranslated(statements, NO_TABLE.format(word=part.word))
            ]
        )
    found = Scan(
        [_table(n) for n in names], [_table(n) for n in reads], [], []
    )
    return ctx.stubbed(statements, why, found)


def _table(name: str) -> tuple[str, str, str]:
    """Splits a table name into its library and name forms.

    SAS names are case-insensitive, so the lower-case form is kept for
    matching.

    Args:
        name: A table name, optionally qualified with a library.

    Returns:
        The library key, the lower-case table name, and the name as written.
    """
    library, _, table = name.rpartition(".")
    return library_of(library), table.lower(), table


def _modify(
    part: Part, tail: list[Part], library: str | None, ctx: Context
) -> Result:
    """Reads a MODIFY statement's renames, stubbing other changes.

    For lineage, a MODIFY whose only change is a RENAME is followed as a copy
    of the table under the new names. Any other change to the columns,
    including an inline rename, becomes a Stub. A MODIFY that changes nothing
    gives no result.

    Args:
        part: The MODIFY statement to translate.
        tail: The substatements that follow the MODIFY.
        library: The library the statement's table defaults to.
        ctx: The translator context that holds the state of the run.

    Returns:
        The step or Stub for the table, or an empty result when nothing
        changes.
    """
    table = _qualified(NAME.search(part.body).group(), library)
    inline = re.search(r"\brename\s*=", part.body, re.IGNORECASE)
    renames = [t for t in tail if t.word == "rename"]
    others = [t for t in tail if t.word not in HARMLESS | {"rename"}]
    if not inline and not renames and not others:
        return Result()
    why = (
        f"the modify statement renames or reshapes columns of {table}, "
        "which is not translated"
    )
    if ctx.for_lineage and not inline and not others:
        try:
            return Result(steps=[_renamed(table, part, renames, ctx)])
        except Refused as refusal:
            why = f"the modify statement is not followed: {refusal}"
    statements = (part.statement, *(t.statement for t in tail))
    return _stub(ctx, statements, why, [table], part)


def _renamed(
    table: str, part: Part, renames: list[Part], ctx: Context
) -> Step:
    """Builds the step that copies a table onto itself, renamed.

    A column is one name over every version of a table, so a new name may not
    be a column the table holds or held before. Columns are not taken from a
    columns export, which may show the table after the rename, or not at all. A
    refused rename still takes its old name away.

    Args:
        table: The qualified name of the table to rename.
        part: The MODIFY statement that holds the renames.
        renames: The RENAME substatements, in order.
        ctx: The translator context that holds the state of the run.

    Returns:
        The step that copies the table onto itself under the new names.

    Raises:
        Refused: A rename cannot be read, a column is named twice, or a new
            name clashes with a column the table has or had.
    """
    pairs = []
    for rename in renames:
        found = COLUMN_PAIR.findall(rename.body)
        if not found or COLUMN_PAIR.sub("", rename.body).strip():
            raise Refused(f"`rename {cut(rename.body, 50)}` is not read")
        pairs += [(old.lower(), new) for old, new in found]
    source = exp.to_table(table)
    key = (library_of(source.db), source.name.lower())
    olds = {old for old, _ in pairs}
    news = {new.lower() for _, new in pairs}
    if len(olds) < len(pairs) or len(news) < len(pairs):
        raise Refused("a column is named twice in the renames")
    # "new-name cannot be the name of a variable that already exists". A
    # column is one name over every version of a table, so a name handed
    # on would also lead to what it held before
    # an export shows the table after the rename, if at all
    columns = ctx.columns_of(*key, export=False)
    held = None if columns is None else {c.lower() for c in columns}
    before = set(ctx.renamed_away)
    # a refused rename took the name away too, as far as SAS goes
    ctx.renamed_away |= {(*key, old) for old in olds}
    for old, new in pairs:
        if held is not None and old not in held:
            raise Refused(f"{table} has no column {old}")
        if (
            new.lower() in olds
            or new.lower() in (held or ())
            or (*key, new.lower()) in before
        ):
            raise Refused(f"the name {new} is or was a column of {table}")
    star = exp.Star(
        rename=[exp.alias_(exp.column(old), new) for old, new in pairs]
    )
    return ctx.make_step(
        source.copy(),
        exp.select(star).from_(source),
        (part.statement, *(r.statement for r in renames)),
    )


def _copy(
    part: Part, tail: list[Part], library: str | None, ctx: Context
) -> Result:
    """Translates a COPY statement into lineage or a Stub.

    A copy of catalogs only writes no tables and gives no result. A copy of
    named tables becomes a Stub. A copy of a whole library is followed for
    lineage when its output library is named.

    Args:
        part: The COPY statement to translate.
        tail: The substatements that follow the COPY.
        library: The library the statement's tables default to.
        ctx: The translator context that holds the state of the run.

    Returns:
        The result for the copy, or an empty result for catalogs only.

    Raises:
        Refused: The copy is not followed for lineage, or it names no output
            library.
    """
    statements = (part.statement, *(t.statement for t in tail))
    options = dict(_safe_options(part.body.partition("/")[0]))
    chosen = [t for t in tail if t.word == "select"]
    memtype = options.get("memtype") or options.get("mt")
    if proc_copy.catalogs_only(memtype):
        return Result()
    if not chosen or len(chosen) != len(tail) or not options.get("out"):
        why = (
            "copy writes every table of the library or all but some, and "
            "none of them is named"
        )
        if not ctx.for_lineage or not options.get("out"):
            raise Refused(why)
        return proc_copy.whole(
            statements,
            ctx,
            options.get("in") or library or "work",
            options["out"],
            why,
            [t.body for t in tail if t.word == "exclude"],
            memtype,
        )
    source = options.get("in") or library
    out = options["out"]
    names = [n for t in chosen for n in NAME.findall(t.body.partition("/")[0])]
    return _stub(
        ctx,
        statements,
        "the copy statement of proc datasets is not translated",
        [f"{out}.{n}" for n in names],
        part,
        [_qualified(n, source) for n in names],
    )


def _library(proc: Proc, for_lineage: bool) -> tuple[str | None, str]:
    """The library of a PROC DATASETS header.

    Args:
        proc: The procedure.
        for_lineage: Whether DD= and DDNAME= are read too.

    Returns:
        The library named, and why its statements are refused when it
        has an option that is not known.

    Raises:
        Refused: MEMTYPE= is other than DATA.
    """
    library = None
    doubt = ""
    for key, value in proc.options:
        if key in {"lib", "library"} or (
            for_lineage and key in {"dd", "ddname"}
        ):
            library = value
        elif key == "memtype" or key == "mt":
            if (value or "").lower() != "data":
                raise Refused(f"memtype={value} is not translated")
        elif key not in HEADER:
            doubt = f"the option {key} of proc datasets is not read"
    return library, doubt


def _only_data(body: str) -> str:
    """Returns statement text, refusing options it does not read.

    Only the options memtype, mt, data and nolist are accepted.

    Args:
        body: The statement text, with any options after a slash.

    Returns:
        The statement text before its options.

    Raises:
        UnknownOption: An option is not one of the accepted options.
    """
    main, _, options = body.partition("/")
    for word in options.lower().replace("=", " ").split():
        if word not in {"memtype", "mt", "data", "nolist"}:
            raise UnknownOption(f"the option {word} is not translated")
    return main


def _qualified(name: str, library: str | None) -> str:
    """Adds the library to a table name that has none.

    A name that already has a library, or with no library to add, is returned
    as it is.

    Args:
        name: A table name, possibly qualified with a library.
        library: The library the name defaults to, or none.

    Returns:
        The name qualified with the library where one is needed.
    """
    return name if "." in name or not library else f"{library}.{name}"


def _change(
    part: Part, library: str | None, block: Block, ctx: Context
) -> list[Step]:
    """Turns each CHANGE pair into a copy of the old table.

    With NOWARN set, a pair whose old table is certainly missing is skipped,
    since SAS then goes on past it. A renamed pair where neither table is in a
    working library is flagged, since the model of the old name is still built.

    Args:
        part: The CHANGE statement to translate.
        library: The library the statement's tables default to.
        block: The block the statement belongs to.
        ctx: The translator context that holds the state of the run.

    Returns:
        One step for each renamed pair that is not skipped.

    Raises:
        Refused: The statement holds no pairs, or holds text besides them.
    """
    body = _only_data(part.body)
    pairs = PAIR.findall(body)
    if not pairs or PAIR.sub("", body).strip():
        raise Refused(
            f"the change statement `{cut(part.body, 50)}` is not read"
        )
    # "To override this behavior, use the NOWARN option": SAS then goes on
    # past a member that does not exist. A statement before this one in the
    # step, a copy say, may have made it
    skips = (
        "nowarn" in dict(proc_parts.parse_proc(block).options)
        and part.statement in block.statements[:2]
    )
    steps = []
    for old, new in pairs:
        before = _qualified(old, library)
        source = exp.to_table(before)
        if skips and _is_missing(source, ctx):
            continue
        target = exp.to_table(_qualified(new, library))
        tree = exp.select(exp.Star()).from_(source)
        step = ctx.make_step(target, tree, (part.statement,))
        if not step.output.working and not _is_working(source):
            step.flags = (
                *step.flags,
                Flag(
                    "renamed-table",
                    f"{before} was renamed to {new}; the model of the old "
                    "name is still built",
                ),
            )
        steps.append(step)
    return steps


def _is_missing(table: exp.Table, ctx: Context) -> bool:
    """Tells whether a WORK table is certainly not yet written.

    Only for lineage. True only when no earlier step wrote the table and
    nothing earlier could have been unseen.

    Args:
        table: The table the statement refers to.
        ctx: The translator context that holds the state of the run.

    Returns:
        True when the program is certain it has not made the table.
    """
    library = library_of(table.db)
    return (
        ctx.for_lineage
        and library == "work"
        and not ctx.unseen
        and ctx.writer_of(library, table.name.lower()) is None
    )


def _is_working(table: exp.Table) -> bool:
    """Tells whether a table is in a working library.

    Args:
        table: The table whose library is checked.

    Returns:
        True when the table's library is one of the working libraries.
    """
    return library_of(table.db) in WORKING_LIBRARIES


def _append(
    part: Part, library: str | None, block: Block, ctx: Context
) -> list[Step]:
    """Translates an APPEND statement into lineage steps.

    Its BASE and DATA names are qualified with the library before the append
    reader reads it. An APPEND that the reader leaves wholly untranslated is
    refused.

    Args:
        part: The APPEND statement to translate.
        library: The library the statement's tables default to.
        block: The block the statement belongs to.
        ctx: The translator context that holds the state of the run.

    Returns:
        The steps the APPEND makes.

    Raises:
        Refused: The append reader leaves the statement wholly untranslated.
    """
    options = []
    for key, value in proc_parts.options_of(_only_data(part.body)):
        if key in {"base", "data"} and value:
            value = _qualified(value, library)
        options.append((key, value))
    proc = Proc(block, tuple(options), ())
    result = proc_append.append_from(proc, (part.statement,), ctx)
    if not result.steps and result.untranslated:
        raise Refused("append statement not read")
    return result.steps
