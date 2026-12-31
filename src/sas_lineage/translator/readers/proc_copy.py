"""PROC COPY, for lineage only: each table `select` names is a plain copy.

Its source is the one in the `in=` library. Without that list, the tables the
program has written there, or reads there later, are Stubs of the `out=`
library.
"""

from __future__ import annotations

import re

from sqlglot import exp

from sas_lineage.translator import proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block, Statement
from sas_lineage.translator.steps import Result, Untranslated, library_of
from sas_lineage.translator.tables import Scan

_WHOLE = "proc copy copies every table of a library, or all but some"
_OPTIONS = {"in", "out", "move", "memtype", "mt"}
_CATALOGS = re.compile(r"\(?\s*(?:cat|catalog)\s*\)?", re.I)
_VIEWS = re.compile(r"\(?\s*view\s*\)?", re.I)
# a call that no reading could work out, which may have made any table
_UNSEEN = re.compile(
    r"%(?!(?:let|put|global|local)\b)[a-z_]|\bcall\s+execute\b|\bdosubl\b",
    re.I,
)


def read(block: Block, ctx: Context) -> Result | None:
    """Turns a PROC COPY block into lineage steps.

    Only a proc copy in a lineage run is read. A copy that is not fully
    understood becomes a Stub or an untranslated result, so the trail does not
    look complete.

    Args:
        block: The block holding the proc copy and its statements.
        ctx: Shared translation state, including whether lineage is wanted.

    Returns:
        Lineage steps for the selected tables, a Stub or untranslated result,
        an empty result for a catalogs-only copy, or None when the block is not
        read here.
    """
    if block.kind != "proc copy" or not ctx.for_lineage:
        return None
    try:
        proc = proc_parts.parse_proc(block)
    except Refused as why:
        return Result(untranslated=[Untranslated(block.statements, str(why))])
    source, target = proc.option("in"), proc.option("out")
    if not source or not target:
        return None
    memtype = proc.option("memtype") or proc.option("mt")
    if catalogs_only(memtype):
        return Result()
    try:
        if any(key not in _OPTIONS for key, _ in proc.options):
            raise UnknownOption("an option of proc copy is not read")
        chosen = proc.all("select")
        if not chosen or len(chosen) != len(proc.parts):
            left_out = [p.body for p in proc.all("exclude")]
            return whole(
                block.statements,
                ctx,
                source,
                target,
                _WHOLE,
                left_out,
                memtype,
            )
        names = [
            name
            for part in chosen
            for name in proc_parts.names(
                part.body.partition("/")[0], "the select list"
            )
        ]
    except Refused as why:
        return whole(
            block.statements, ctx, source, target, str(why), memtype=memtype
        )
    if _quoted(source):
        written = Scan([(target, n, n) for n in names], [], [], [])
        return ctx.stubbed(block.statements, "in= is a path", written)
    made = [
        (
            exp.to_table(f"{target}.{name}"),
            exp.select(exp.Star()).from_(exp.to_table(f"{source}.{name}")),
        )
        for name in names
    ]
    return Result(steps=ctx.make_steps(made, block.statements))


def catalogs_only(memtype: str | None) -> bool:
    """True when a proc copy moves catalogs alone.

    Whether the copy moves catalogs alone, and so no table.

    Args:
        memtype: The memtype= value of the copy, or None when not given.

    Returns:
        True when memtype names only catalogs, so the copy writes no table.
    """
    return bool(memtype and _CATALOGS.fullmatch(memtype.strip()))


def _quoted(library: str) -> bool:
    """True when a library reference is a quoted path.

    Args:
        library: The library text as written, a libref or a quoted path.

    Returns:
        True when the text starts with a single or double quote.
    """
    return library.startswith(("'", '"'))


def whole(
    statements: tuple[Statement, ...],
    ctx: Context,
    source: str,
    target: str,
    why: str,
    left_out: list[str] = (),
    memtype: str | None = None,
) -> Result:
    """Stubs each table an unlisted copy may replace.

    A copy of tables that are not listed may replace any table of the out=
    library, so each one the program has written there, or reads there later
    on, is a Stub, unless exclude names it. WORK holds what the program wrote,
    so its tables are listed, unless code not seen ran before the copy.

    Args:
        statements: The statements of the copy block, which the Stub covers.
        ctx: Shared translation state holding the statements and the tables
            seen.
        source: The in= library of the copy, as written.
        target: The out= library of the copy, as written.
        why: The reason the copy cannot be read, given to the Stub or result.
        left_out: Bodies of the exclude statements, naming tables the copy
            skips.
        memtype: The memtype= value of the copy, or None when not given.

    Returns:
        A Stub over the tables found, or an untranslated result when none are
        found.
    """
    source, target = library_of(source), library_of(target)
    names = ctx.written_in(source)
    if source != "work":
        others = [*ctx.written_in(target), *ctx.read_later(target)]
        names = list(dict.fromkeys([*names, *others]))
    skipped = {w.lower() for body in left_out for w in body.split()}
    names = [n for n in names if n not in skipped]
    # WORK holds what the program wrote, so its tables are listed, unless
    # code not seen ran before the copy
    listed = source == "work" and not any(
        _UNSEEN.search(s.text)
        for s in ctx.statements
        if s.index < statements[0].index
    )
    views = bool(memtype and _VIEWS.fullmatch(memtype.strip()))
    if target != "work" and not (_quoted(target) or listed or views):
        ctx.copied.add((target, frozenset(skipped)))
    if not names:
        return Result(untranslated=[Untranslated(statements, why)])
    found = Scan(
        [(target, name, name) for name in names],
        [] if _quoted(source) else [(source, name, name) for name in names],
        [],
        [],
    )
    return ctx.stubbed(statements, why, found)
