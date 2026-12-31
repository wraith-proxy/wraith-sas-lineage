"""File Reader extractor: a DATA step that reads a flat file with INFILE.

The file is the source dataset (libref FILE, name = the resolved path, so
the dynamic ``&RUN_DATE`` is the day the log ran); each INPUT column maps
to the same-named column of the file. An unresolved path is flagged and
no column edge is drawn.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    LineageChain,
    StepType,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    names_from_calls,
    new_column,
    whole_block,
)
from sas_lineage.parser.extractors.data_step import _parse_data_target
from sas_lineage.parser.extractors.data_step_body import AUTOMATIC
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.translator import data_step_parse
from sas_lineage.translator.data_step_parse import (
    Assign,
    Datalines,
    Delete,
    Group,
    If,
    Ignored,
    Input,
    Length,
    Loop,
    Mention,
    Output,
    Retain,
    Subset,
    Sum,
)
from sas_lineage.translator.refused import Refused, for_columns
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.statements import split_statements

# What an INPUT statement says of where and how a value is read: a quoted
# text, `@5` or `@name`, `#2`, `+3`, an informat, a number, a sign.
_NOT_A_NAME = re.compile(
    r"""'[^']*'|"[^"]*"|[@\#+]\s*[\w(]+|\$?[A-Za-z_]?\w*\.\d*"""
    r"""|\b\d[\d.]*|[^\w\s%-]"""
)
_QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
_INPUT = re.compile(r"(?:;|\b(?:then|else))\s*input\s+([^;(][^;]*)(?=;)", re.I)
# `retain _all_;` names no variable
_LISTS = {name.upper() for name in SPECIAL_LISTS}
_NUMBERED = re.compile(r"([A-Za-z_]\w*?)(\d+)\s*-\s*\1(\d+)\b", re.I)


def input_names(text: str) -> list[str]:
    """Lists the variables an INPUT statement reads.

    Numbered ranges such as `x1-x3` are expanded, and the informats,
    column pointers and quoted text around the names are dropped.

    Args:
        text: The text of the INPUT statement, after its keyword.

    Returns:
        The variable names in upper case, each once, in the order read.
    """
    text = _NUMBERED.sub(
        lambda m: " ".join(
            f"{m[1]}{n:0{len(m[2])}}" for n in range(int(m[2]), int(m[3]) + 1)
        ),
        text,
    )
    words = _NOT_A_NAME.sub(" ", text).upper().split()
    return list(
        dict.fromkeys(w for w in words if re.fullmatch(r"[A-Z_]\w*", w))
    )


# What an INFILE option fills, which SAS does not write to the table.
_FILLED = {"col", "column", "end", "eov", "filename", "filevar"}
_FILLED |= {"length", "line"}


def variables(
    code_block: str,
    inputs: list[str],
    passed: tuple[str, ...] = (),
    loops: bool = False,
) -> list[str] | None:
    """Lists the variables of the table a file-reading step writes.

    None when a statement may add or remove one in a way not followed here.

    INFILE and INPUT are not given to the DATA step parser, which reads
    few of their forms: `inputs` holds what the INPUT statements name. A
    statement that starts with a word of `passed` is left to the caller.

    Args:
        code_block: The SAS code of one step.
        inputs: The variables the INPUT statements of the step name.
        passed: The first words of the statements the caller handles
            itself. Those statements are skipped.
        loops: Whether a DO loop's index counts as a variable the step
            creates.

    Returns:
        The variables the table holds, or None when they cannot all be
        known.
    """
    kept, declared, filled = [], [], set()
    for statement in split_statements("", code_block):
        line = data_step_parse.make_line(statement)
        if line.word in passed:
            continue
        if line.word == "infile":
            for option, _, value in zip(
                line.toks, line.toks[1:], line.toks[2:]
            ):
                if option.text.lower() in _FILLED:
                    filled.add(value.text.upper())
        elif line.word == "input":
            if any(t.kind == "LPAREN" for t in line.toks):
                return None
        elif line.word == "attrib":
            declared.append(line)
        elif line.toks:
            kept.append(statement)
    header = data_step_parse.make_line(kept[0]).toks
    # `data a;` or `data lib.a;`: no options and no second table
    if len(header) not in (2, 4):
        return None
    try:
        with for_columns():
            body = data_step_parse.parse(tuple(kept)).body
            for line in declared:
                body += data_step_parse.attrib_names(line)
    except Refused:
        return None
    names = dict.fromkeys(inputs)
    described: set[str] = set()
    if not _collect(body, names, described, loops):
        return None
    if not names.keys() >= described:
        return None
    return [n for n in names if n not in AUTOMATIC | filled]


_INFILE = re.compile(r"\binfile\s+(?=['\"&\w])", re.I)
_FILE = re.compile(r""""[^"]*"|'[^']*'|[^\s;]+""")


def _files(code_block: str) -> set[str]:
    """Lists the file each INFILE names, as written.

    Typed-in rows among them.

    Args:
        code_block: The SAS code of one step.

    Returns:
        The file names in lower case, without their quotes.
    """
    files = set()
    for statement in split_statements("", code_block):
        text = statement.text
        bare = _QUOTED.sub(lambda q: "'" + "x" * (len(q[0]) - 2) + "'", text)
        if found := _INFILE.search(bare):
            files.add(_FILE.match(text, found.end())[0].strip("\"'").lower())
    return files


def _fields(code_block: str) -> list[str]:
    """Lists the variables the INPUT statements of a step read.

    Args:
        code_block: The SAS code of one step.

    Returns:
        The variable names, as `input_names` gives them.
    """
    inputs = " ; ".join(_INPUT.findall(_QUOTED.sub("''", code_block)))
    return input_names(inputs)


def calculating_read(
    code_block: str,
) -> tuple[str, list[str], set[str]] | None:
    """Finds the file a step reads, and the variables that may hold more.

    The file, as written, the variables of a step that reads it, before
    its `keep` and `drop` statements limit the table, and those of them that
    may hold more than a field as read: each one made by the step, or a field
    assigned again. None for any other step, and for one whose variables
    cannot all be listed.

    Args:
        code_block: The SAS code of one step.

    Returns:
        The file as written, its variables, and the variables that may
        hold more than a field. None for any other step.
    """
    infile = patterns.DATA_INFILE.search(code_block)
    if infile is None:
        return None
    read = _fields(code_block)
    names = variables(code_block, read, ("keep", "drop"))
    if names is None:
        return None
    code = _QUOTED.sub("''", code_block)
    made = set(names) - set(read)
    made |= {
        name
        for name in read
        if re.search(rf"\b{name}\s*[+=]", code, re.IGNORECASE)
    }
    return (infile.group(1), names, made) if made else None


def _collect(
    items: Sequence[object],
    names: dict[str, None],
    described: set[str],
    loops: bool = False,
) -> bool:
    """Collects the variables a list of DATA step statements creates.

    Adds the variables `items` create to `names`, and those they only
    describe to `described`; False at an item not followed.

    Args:
        items: The parsed DATA step statements, in order.
        names: The variables created so far, which this call adds to.
        described: The variables only described so far, which this call
            adds to.
        loops: Whether a DO loop's index counts as a variable created.

    Returns:
        False when an item is not followed, True when all were read.
    """
    for item in items:
        match item:
            case Assign(name=name, index=None) | Sum(name=name):
                names[name.upper()] = None
            case Length():
                names.update(dict.fromkeys(n.upper() for n in item.names))
            case Retain():
                kept = [n.upper() for n, _ in item.names]
                if _LISTS.intersection(kept):
                    return False
                names.update(dict.fromkeys(kept))
            case Mention():
                described.update(n.upper() for n in item.names)
            case Group(body=body):
                if not _collect(body, names, described, loops):
                    return False
            case If(then=then, other=other):
                if not _collect([*then, *other], names, described, loops):
                    return False
            # an INPUT under `then` or `else`, named in `inputs`
            case Loop(var=var, body=body) if loops:
                names[var.upper()] = None
                if not _collect(body, names, described, loops):
                    return False
            case Input() | Datalines() | Subset() | Delete() | Ignored():
                pass
            case Output(table=None):
                pass
            case _:
                return False
    return True


class FileReaderExtractor:
    """Column edges from a flat file to the DATA step's output table.

    The file is a source dataset under the FILE libref, so a step that
    reads a file is traced from that file to its output table.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the code block is a DATA step with an INFILE.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when both a DATA statement and an INFILE option match.
        """
        return bool(
            patterns.DATA_STMT.search(code_block)
            and patterns.DATA_INFILE.search(code_block)
        )

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Traces each INPUT column from the file to the output table.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which replaces macro variables and
                mints the file's dataset.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The tables, hops and flags of the step. Hops are left out when
            the path does not resolve or more than one file is read.
        """
        infile = patterns.DATA_INFILE.search(code_block)
        flags: list[Flag] = []
        lib, name = _parse_data_target(code_block, resolver, flags, step)
        if infile is None or not name or "&" in name:
            return ExtractResult(flags=flags)
        out = resolver.mint.table((lib or "WORK").upper(), name.upper())
        path, resolved = resolver.resolve(infile.group(1))
        if not resolved:
            flag_macro(infile.group(1), resolver, step_ref(step), flags)
            return ExtractResult([out], [], [], flags, outputs=[out])

        if len(_files(code_block)) > 1:
            # which file a field comes from is not told here: no hop
            return ExtractResult([out], [], [], flags, outputs=[out])
        source = resolver.mint.file(path)
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        for col in _fields(code_block):
            out_col = new_column(out.id, col)
            src_col = new_column(source.id, col)
            columns += [out_col, src_col]
            lineage.append(
                LineageChain(
                    id=make_hop_id(step.job_id, out_col.id, src_col.id),
                    mart_column_id=out_col.id,
                    source_column_id=src_col.id,
                    chain_order=1,
                    job_id=step.job_id,
                    step_name=step_name,
                    step_type=StepType.DATA,
                    transformation_logic=col,
                    evidence=Evidence.PARSED_SQL,
                )
            )
        names = variables(code_block, [c.name for c in columns[::2]])
        resolver.note_columns((out.libref, out.name), names or [])
        result = whole_block(
            code_block, [out, source], columns, lineage, flags, [out]
        )
        # a variable the step computes is listed with no column
        read = {c.name for c in columns[::2]}
        result.complete = names is not None and read.issuperset(names)
        result.shaped = names is not None
        return result
