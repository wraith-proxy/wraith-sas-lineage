"""`proc import` of an Excel or CSV file is read from the source `manual`.

The file has to be loaded by hand (see `data_step_input`). SAS reads all the
file's own columns, so the step selects them all. The types SAS guessed from
the first rows are left for the loader to guess, and the step says so.

For lineage only, a CSV file that the program itself exported holds the
columns of the table exported.
"""

from __future__ import annotations

import re

from sqlglot import exp

from sas_lineage.parser.typed_values import only_read
from sas_lineage.secrets import cut
from sas_lineage.translator import (
    data_step_input,
    dataset_options,
    proc_parts,
)
from sas_lineage.translator.context import Context
from sas_lineage.translator.refused import Refused, UnknownOption
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Flag, Result, Statement

KINDS = {"xlsx", "xls", "excel", "csv"}
OWN = {"datafile", "file", "out", "dbms", "replace"}
SHEET = re.compile(r"(?is)^\s*sheet\s*=\s*(['\"])(.*?)\1\s*$")
HARMLESS = re.compile(
    r"(?is)^\s*(getnames\s*=\s*yes|guessingrows\s*=\s*\d+)\s*$"
)
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
DATA = re.compile(
    r"\bdata\s*=\s*((?:\w+\.)?\w+(?:\s*\((?:[^()]|\([^()]*\))*\))?)", re.I
)
OUTFILE = re.compile(r"(?i)\b(?:outfile|file)\s*=\s*(['\"])(.*?)\1")
ENDS = re.compile(r"(?i)(?:run|quit)\b|(?:data|proc)\s")
OTHER_LAYOUT = re.compile(r"(?i)(?:putnames\s*=\s*no|delimiter\b|dlm\b)")
# a FILE statement, `x`, ODS, a call out, or macro code that is not known
WRITER = re.compile(
    r"(?i)(?:\A|\bthen\s+|\belse\s+)file\b"
    r"|\A(?:x(?!\s*=)|ods|rsubmit|endrsubmit)\b"
    r"|\A(?:sys|%sys)|\bcall\s+(?:system|execute)\b|\bdosubl\b"
    r"|%(?!(?:let|put|global|local)\b)[a-z_]"
)
# procedures that write no file but through ODS or a FILE statement
WRITES_NO_FILE = frozenset(
    "append compare contents datasets delete format freq means print sort "
    "sql summary transpose univariate".split()
)
TABLE = re.compile(r"\s*(?:([A-Za-z_]\w*)\s*\.\s*)?([A-Za-z_]\w*)\s*(?:\(|$)")


def read(block: Block, ctx: Context) -> Result | None:
    """Lineage for a PROC IMPORT, or None if it is not one.

    A refusal becomes a stub that keeps the block's statements.

    Args:
        block: The DI block to check and translate.
        ctx: The translation context, which holds the job's statements and
            settings.

    Returns:
        A Result for the import, or None when the block is not a PROC IMPORT.
    """
    if block.kind != "proc import":
        return None
    try:
        return _read(block, ctx)
    except Refused as why:
        return ctx.stubbed(block.statements, str(why))


def _read(block: Block, ctx: Context) -> Result:
    """Builds the lineage step for a PROC IMPORT block.

    A CSV import that matches an earlier PROC EXPORT of the same file reads
    back that table's columns. Any other import names a manual table, since the
    file's columns are not read, and flags its types as guessed by proc import.

    Args:
        block: The PROC IMPORT block to translate.
        ctx: The translation context, which holds the job's statements and
            settings.

    Returns:
        A Result holding the step that loads the imported table.

    Raises:
        UnknownOption: An option of the PROC IMPORT that this reader does not
            know.
        Refused: The file, DBMS or OUT= is missing or unusable, or a statement
            in the proc is not supported.
    """
    proc = proc_parts.parse_proc(block)
    for key, _ in proc.options:
        if key not in OWN:
            raise UnknownOption(f"the proc import option {key}")
    path = (proc.option("datafile") or proc.option("file") or "").strip("'\"")
    kind = (proc.option("dbms") or "").lower()
    out = TABLE.match(proc.option("out") or "")
    if not path or "&" in path or kind not in KINDS or not out:
        raise Refused("a proc import that does not name a file, dbms and out=")
    sheet = ""
    for part in proc.parts:
        text = f"{part.word} {part.body}".strip()
        found = SHEET.match(text)
        if found and kind != "csv":
            sheet = found.group(2)
        elif not HARMLESS.match(text):
            raise Refused(f"the proc import statement `{cut(text, 40)}`")
    if ctx.for_lineage and kind == "csv":
        if made := _exported(block, ctx, path):
            table = exp.to_table(f"{out.group(1) or 'work'}.{out.group(2)}")
            return Result(steps=[ctx.make_step(table, made, block.statements)])
    name = data_step_input.source_name(path, sheet)
    table = exp.Table(
        this=exp.to_identifier(out.group(2)),
        db=exp.to_identifier(out.group(1)) if out.group(1) else None,
    )
    tree = exp.select("*").from_(
        exp.Table(
            this=exp.to_identifier(name),
            db=exp.to_identifier(data_step_input.MANUAL),
        )
    )
    tree.meta["unlisted"] = "its columns are in the file, which is not read"
    step = ctx.make_step(table, tree, block.statements)
    how = (
        "the sheet's header row as column names"
        if kind != "csv"
        else ("the header row as column names")
    )
    step.flags = (
        *step.flags,
        data_step_input.needs_loading(name, path, how),
        Flag(
            "import-types",
            f"proc import guessed each column's type from the first rows of "
            f"{path}; the loader of manual.{name} decides them here",
        ),
    )
    return Result(steps=[step])


def _exported(block: Block, ctx: Context, path: str) -> exp.Select | None:
    """The select that reads back a PROC EXPORT table, if safe.

    Returns None when a later step may have written the file or changed the
    table, or when the export's layout is not the plain one the import reads.
    Nothing else is inferred.

    Args:
        block: The PROC IMPORT block that reads the file.
        ctx: The translation context, which holds the job's statements and
            known table columns.
        path: The file path the import reads.

    Returns:
        A select of the exported table's columns, or None when the read cannot
        be trusted.
    """
    before = ctx.statements[: block.statements[0].index]
    words = [_words(s) for s in before]
    export = next(
        (
            s
            for s, bare in zip(reversed(before), reversed(words))
            if bare.lower().startswith("proc export") and _wrote(s) == path
        ),
        None,
    )
    if export is None or any(
        s.keyword == "filename" and path in s.text for s in before
    ):
        return None
    text = " ".join(proc_parts.without_comments(export.text).split())
    bare = words[export.index].lower()
    data = DATA.search(text)
    # LABEL writes the labels as the header, not the names
    if (
        not re.search(r"\bdbms\s*=\s*csv\b", bare)
        or re.search(r"\blabel\b(?!\s*=)", bare)
        or not data
    ):
        return None
    between = words[export.index + 1 :]
    own = next(
        (i for i, w in enumerate(between) if ENDS.match(w)), len(between)
    )
    # PUTNAMES=NO leaves out the names, and the import reads a comma
    if any(OTHER_LAYOUT.match(w) for w in between[:own]) or any(
        map(_writes_files, between[own:])
    ):
        return None
    source = dataset_options.parse(data.group(1))
    if source.rename or not only_read(between, source.name):
        return None
    held = ctx.columns_of(source.library, source.name)
    if held is None:
        return None
    columns = source.columns_after(held)
    return exp.select(*(exp.column(c) for c in columns)).from_(
        exp.table_(source.name, db=source.library)
    )


def _words(statement: Statement) -> str:
    """A statement's words, without comments or quoted text.

    Args:
        statement: The statement to reduce to its words.

    Returns:
        The statement's words with comments, quoted text and the semicolon
        removed.
    """
    text = proc_parts.without_comments(statement.text)
    return QUOTED.sub("''", text).strip(" \t\r\n;")


def _wrote(export: Statement) -> str:
    """The quoted path a PROC EXPORT statement writes to.

    Args:
        export: The PROC EXPORT statement to read the output path from.

    Returns:
        The path in the statement's OUTFILE= option, or an empty string when
        there is none.
    """
    found = OUTFILE.search(proc_parts.without_comments(export.text))
    return found[2] if found else ""


def _writes_files(words: str) -> bool:
    """Whether a statement may write a file.

    A PROC step is judged by its name against a list of steps that never write
    files. Any other statement is checked for words that mark a file writer.

    Args:
        words: The statement's words, as produced by the word extraction.

    Returns:
        True when the statement may write a file, otherwise False.
    """
    if step := re.match(r"proc\s+(\w+)", words, re.I):
        return step[1].lower() not in WRITES_NO_FILE
    return bool(WRITER.search(words))
