"""Rows typed into a DATA step, or read from a file, as a table of their own.

`lift` takes the `infile`, `input` and `datalines` statements out of a
parsed step and puts a `set` of a hidden working table in the place of the
`input`, so the rest of the step runs as it would over any table. The hidden
table is the typed rows as `select ... union all select ...`, or, for a file,
a select over the source `manual`, which holds every file a person has to
load by hand.

Two forms are read: list input, values split on blanks or on a delimiter
with `dsd`, and, on typed-in rows only, `@n name $charw.`, which takes the
columns it names. Anything SAS would read differently from the plain
reading (a short line, a value that is not a number, a `.` in a text
column) raises `Refused`, so the step is a Stub and no row is wrong without
a word.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass

from sqlglot import exp

from sas_lineage.secrets import blank
from sas_lineage.translator import data_step_parse as p
from sas_lineage.translator.dataset_options import parse as read_data_set
from sas_lineage.translator.refused import Refused, refuse
from sas_lineage.translator.steps import Flag

MANUAL = "manual"
TEXT_LENGTH = 8
NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")
PERSONAL = re.compile(
    "name|mail|phone|dob|birth|address|postcode|zip|ssn|nino|passport|mobile",
    re.IGNORECASE,
)
STEPS_BEFORE_INPUT = (
    p.Assign,
    p.If,
    p.Sum,
    p.Output,
    p.Subset,
    p.Delete,
    p.Loop,
)


@dataclass
class Lifted:
    """The hidden table a step reads, as a query, and what to say of it."""

    table: p.Name
    tree: exp.Select
    flags: list[Flag]
    names: list[str]
    kinds: list[str]
    rows: list[list[str | None]] | None
    file: str | None = None


def lift(step: p.DataStep) -> Lifted | None:
    """Moves a step's input data into a hidden working table.

    The data lines and their infile move into a working table, so the rest of
    the step reads that table as it would any other.

    Args:
        step: the DATA step to rewrite, changed in place.

    Returns:
        The lifted data, or None when the step has no input, infile or
        datalines statement.

    Raises:
        Refused: when the step reads its data in a form that cannot be
            translated with certainty.
    """
    found = {p.Input: [], p.Infile: [], p.Datalines: []}
    for i, item in enumerate(step.body):
        if type(item) in found:
            found[type(item)].append(i)
    nested = _nested(step.body)
    if nested:
        raise Refused(f"an {nested} statement inside a condition or loop")
    inputs, infiles, lines = (
        found[p.Input],
        found[p.Infile],
        found[p.Datalines],
    )
    if not (inputs or infiles or lines):
        return None
    if not inputs:
        word = "the infile statement" if infiles else "datalines"
        raise Refused(f"{word} is not translated without an input statement")
    if len(inputs) != 1 or len(infiles) > 1 or len(lines) > 1:
        raise Refused("more than one input, infile or datalines statement")
    at = inputs[0]
    for item in step.body[:at]:
        if isinstance(item, STEPS_BEFORE_INPUT) or (
            isinstance(item, p.Group)
            and not all(isinstance(g, p.Length) for g in item.body)
        ):
            raise Refused("a statement that runs before the input statement")
    item = step.body[at]
    infile = step.body[infiles[0]] if infiles else None
    typed = infile is None or infile.source == "datalines"
    if typed and not lines:
        raise Refused("an input statement with no datalines")
    if not typed and lines:
        raise Refused("datalines and an infile that names a file")
    if not step.outputs:
        raise Refused("a step that writes no table")
    base = step.outputs[0].table.written
    options = infile.options if infile else {}
    if typed:
        lifted = _typed(base, item, options, step.body[:at], lines, step)
    else:
        lifted = _file(base, item, infile)
    hidden = p.Target(
        lifted.table, read_data_set(f"work.{lifted.table.written}")
    )
    step.body[at] = p.Set([hidden], typed=typed)
    for i in sorted(infiles + lines, reverse=True):
        del step.body[i]
    return lifted


def hidden_name(base: str, typed: bool) -> str:
    """Names the working table that holds what INPUT reads.

    The working table that holds what INPUT reads, for the step whose first
    table is named by base.

    Args:
        base: the name of the step's first output table.
        typed: true when the data is typed into the program, false when read
            from a file.

    Returns:
        The working table name, ending in _datalines or _file.
    """
    return f"{base}_datalines" if typed else f"{base}_file"


def _nested(body: list) -> str:
    """Finds an input statement nested in a condition or loop.

    Args:
        body: the statements to search, descending into conditions and loops.

    Returns:
        The lower-case name of the nested statement type, or an empty string
        when there is none.
    """
    wanted = (p.Input, p.Infile, p.Datalines)
    for item in body:
        inner = []
        if isinstance(item, (p.Loop, p.Group)):
            inner = item.body
        elif isinstance(item, p.If):
            inner = [*item.then, *item.other]
        for sub in inner:
            if isinstance(sub, wanted):
                return type(sub).__name__.lower()
            deeper = _nested([sub])
            if deeper:
                return deeper
    return ""


def _typed(
    base: str,
    item: p.Input,
    options: dict[str, str | None],
    before: list[object],
    lines: list[int],
    step: p.DataStep,
) -> Lifted:
    """Builds the working table for data typed into the program.

    Typed data takes its column names and lengths from the input statement and
    the statements before it.

    Args:
        base: the name of the step's first output table.
        item: the input statement that names the columns.
        options: the infile options, or empty when there is no infile
            statement.
        before: the statements before the input statement.
        lines: the positions of the datalines statements in the step body.
        step: the DATA step the data belongs to.

    Returns:
        The lifted table with its query, column names, kinds and rows, plus any
        personal-data flags.
    """
    names = [n for n, _ in item.fields]
    kinds = ["text" if t else "num" for _, t in item.fields]
    lengths = _lengths(names, before)
    data = step.body[lines[0]].lines
    if item.columns:
        _no_earlier_length(names, before)
        cut = [
            lengths.get(n.lower(), width)
            for n, (_, width) in zip(names, item.columns)
        ]
        rows = _column_rows(data, item.columns, cut, options)
    else:
        cut = [lengths.get(n.lower(), TEXT_LENGTH) for n in names]
        rows = _rows(data, names, kinds, cut, options)
    name = hidden_name(base, True)
    table = p.Name("work", name.lower(), name)
    tree = _query(names, kinds, rows)
    tree.meta["typed_rows"] = (names, kinds, rows)
    return Lifted(table, tree, _personal(names), names, kinds, rows)


def _lengths(names: list[str], before: list) -> dict[str, int]:
    """Finds the length each text variable has when read.

    The length each text variable has when the input reads it: the first
    statement that names it gives it.

    Args:
        names: the variables the input reads.
        before: the statements before the input statement.

    Returns:
        A map from lower-case variable name to its length, for each name found.

    Raises:
        Refused: when a format or informat does not show a length, or changes
            how the value is read.
    """
    wanted = {n.lower() for n in names}
    found: dict[str, int] = {}
    for item in before:
        for one in item.body if isinstance(item, p.Group) else [item]:
            sizes: dict[str, int | None] = {}
            if isinstance(one, p.Length) and one.text:
                sizes = dict.fromkeys((n.lower() for n in one.names), one.size)
            elif isinstance(one, p.Mention):
                sizes = one.sizes
                if one.note == "informat":
                    _plain_informat(wanted, one)
            elif isinstance(one, p.Retain):
                sizes = p.retained_sizes(one)
            for name in wanted & sizes.keys() - found.keys():
                size = sizes[name]
                if size is None:
                    refuse(f"the format of {name} does not show its length")
                found[name] = size or TEXT_LENGTH
    return found


def _plain_informat(wanted: set[str], item: p.Mention) -> None:
    """Refuses an informat that changes the value read.

    `$5.` only gives a length; any other informat changes the value.

    Args:
        wanted: the lower-case names the input reads.
        item: the format or informat statement to check.

    Raises:
        Refused: when a variable the input reads has an informat that gives
            more than a length.
    """
    for name in item.names:
        if name.lower() in wanted and not item.sizes.get(name.lower()):
            refuse(f"the informat of {name}, which changes how it is read")


def _personal(names: list[str]) -> list[Flag]:
    """Flags typed-in columns whose names suggest personal data.

    Real values typed into a program end up in the project, a model or a seed,
    so such columns are flagged.

    Args:
        names: the column names of the typed-in data.

    Returns:
        One personal-data flag naming the columns, or an empty list when none
        match.
    """
    hits = [n for n in names if PERSONAL.search(n)]
    if not hits:
        return []
    many = len(hits) > 1
    return [
        Flag(
            "personal-data",
            f"typed-in column{'s' if many else ''} {', '.join(hits)} "
            f"sound{'' if many else 's'} personal: real values typed into "
            "the program are now in the project, in a model or a seed",
        )
    ]


def _fields(line: str, options: dict) -> list[str]:
    """Splits a data line into its values as the options read it.

    Args:
        line: one line of data.
        options: the infile or datalines options.

    Returns:
        The values of the line, in order.

    Raises:
        Refused: when the delimiter or the line uses a form the options cannot
            read the way SAS does, such as a tab, a quote or a blank round a
            value.
    """
    if "dsd" in options:
        delimiter = options.get("dlm") or options.get("delimiter") or ","
        if len(delimiter) != 1:
            raise Refused(f"the delimiter {delimiter}")
        if not line.strip():
            raise Refused("an empty line among delimited data lines")
        values = next(csv.reader([line], delimiter=delimiter))
        for value in values:
            if value != value.strip():
                raise Refused(
                    f"the value `{value}`, which has blanks round it"
                )
        return values
    if options.get("dlm") or options.get("delimiter"):
        raise Refused("a delimiter without dsd, where runs of it count as one")
    if "\t" in line or "'" in line or '"' in line:
        raise Refused(f"the data line `{line.strip()}` holds a tab or a quote")
    return line.split()


def _no_earlier_length(names: list[str], before: list) -> None:
    """Refuses a format or retain before a named input column.

    The first statement that names a variable gives its length.

    Args:
        names: the column names the input reads.
        before: the statements before the input statement.

    Raises:
        Refused: when a format, informat or retain statement before the input
            names one of the columns.
    """
    wanted = {n.lower() for n in names}
    for one in before:
        named = []
        if isinstance(one, p.Mention):
            named = one.names
        elif isinstance(one, p.Retain):
            named = [n for n, _ in one.names]
        if wanted & {n.lower() for n in named}:
            raise Refused(
                "a format, informat or retain statement before an input that "
                "names columns, which gives a variable its length"
            )


def _every_record(options: dict[str, str | None]) -> None:
    """Refuses options that skip or stop the records read.

    Args:
        options: the datalines options.

    Raises:
        Refused: when firstobs or obs is set, since it skips or stops records
            read.
    """
    for skipping in ("firstobs", "obs"):
        if skipping in options:
            raise Refused(
                f"the infile option {skipping} on datalines, which skips "
                "or stops the records read"
            )


def _column_rows(
    lines: list[str],
    columns: list[tuple[int, int]],
    cut: list[int],
    options: dict[str, str | None],
) -> list[list[str | None]]:
    """Reads fixed-column data lines into rows of text values.

    Every line is a record, a blank one too. `$charw.` keeps leading blanks;
    trailing ones are padding, and all blank is missing.

    Args:
        lines: the data lines, each read as one record.
        columns: the start position and width of each column.
        cut: the length each column value is kept to.
        options: the datalines options.

    Returns:
        One row of values per line, with None where a value is blank.

    Raises:
        Refused: when a line holds a tab or a character of several bytes, so
            its columns cannot be counted, or when the options skip records.
    """
    _every_record(options)
    rows: list[list[str | None]] = []
    for raw in lines:
        line = raw.rstrip("\r")
        if "\t" in line or not line.isascii():
            raise Refused(
                f"the data line `{line.strip()}`, whose columns cannot be "
                "counted: it holds a tab or a character of several bytes"
            )
        row = []
        for (start, width), size in zip(columns, cut):
            value = line[start - 1 : start - 1 + width][:size]
            row.append(value.rstrip() or None)
        rows.append(row)
    return rows


def _rows(
    lines: list[str],
    names: list[str],
    kinds: list[str],
    cut: list[int],
    options: dict[str, str | None],
) -> list[list[str | None]]:
    """Reads data lines into rows of values, delimited or not.

    Blank lines are skipped unless the data is delimited.

    Args:
        lines: the data lines, each holding one record.
        names: the names of the variables the input reads.
        kinds: text or num for each variable.
        cut: the length each value is kept to.
        options: the datalines options.

    Returns:
        One row of values per data line, with None for missing values.

    Raises:
        Refused: when a line has more values than the input reads, or fewer
            without missover or truncover, or when the options skip records.
    """
    count = len(names)
    _every_record(options)
    padded = "missover" in options or "truncover" in options
    rows: list[list[str | None]] = []
    for raw in lines:
        line = raw.rstrip("\r")
        if "dsd" not in options and not line.strip():
            continue
        values = _fields(line, options)
        if len(values) > count:
            raise Refused(
                f"a datalines line has {len(values)} values and the input "
                f"statement reads {count}"
            )
        if len(values) < count:
            if not padded:
                raise Refused(
                    f"a datalines line has {len(values)} of the {count} "
                    "values the input statement reads, and without missover "
                    "SAS would read on into the next line"
                )
            values = values + [""] * (count - len(values))
        row: list[str | None] = []
        for value, name, kind, size in zip(values, names, kinds, cut):
            row.append(_value(value, name, kind, size))
        rows.append(row)
    return rows


def _value(value: str, name: str, kind: str, size: int) -> str | None:
    """Converts one data value to the form its kind needs.

    Args:
        value: the value as read from the data line.
        name: the variable the value belongs to.
        kind: text or num.
        size: the length a text value is kept to.

    Returns:
        The value as text, or None when it is missing.

    Raises:
        Refused: when a text value is a single dot, or a number value is not a
            plain number or is too large to hold.
    """
    if kind == "text":
        if value == ".":
            raise Refused(
                f"a `.` in the text column {name}, which SAS reads as the "
                "text `.` and not as missing"
            )
        return value[:size] or None
    if value in ("", "."):
        return None
    if not NUMBER.fullmatch(value):
        raise Refused(
            f"the value `{value}` for {name} is not a plain number: it "
            "needs an informat or reads as missing"
        )
    if not math.isfinite(float(value)):
        raise Refused(
            f"the value `{value}` for {name} is too large to be a number"
        )
    return value


def _number(value: str) -> exp.Expression:
    """Builds a SQL number from a plain number's text.

    Args:
        value: a number written as plain digits or a decimal.

    Returns:
        A SQL number literal with the value.
    """
    if re.fullmatch(r"[+-]?\d+", value):
        return exp.Literal.number(int(value))
    return exp.Literal.number(repr(float(value)))


def _null(kind: str) -> exp.Expression:
    """Builds a typed NULL for a column of the given kind.

    Args:
        kind: text or num, which picks the SQL type.

    Returns:
        A NULL cast to double for a number kind, otherwise to varchar.
    """
    type_ = "double" if kind == "num" else "varchar"
    return exp.Cast(this=exp.Null(), to=exp.DataType.build(type_))


def _cell(value: str | None, kind: str) -> exp.Expression:
    """Builds a SQL value for one cell of typed data.

    Args:
        value: the value text, or None when it is missing.
        kind: text or num.

    Returns:
        A typed NULL when missing, otherwise a number or string literal.
    """
    if value is None:
        return _null(kind)
    if kind == "num":
        return _number(value)
    return exp.Literal.string(value)


def _query(
    names: list[str], kinds: list[str], rows: list[list[str | None]]
) -> exp.Select:
    """Builds the SQL query that returns the typed rows.

    With no rows it keeps the same columns, so later steps still find them.

    Args:
        names: the column names, in order.
        kinds: text or num for each column.
        rows: the values of each row, None where missing.

    Returns:
        A SELECT over the rows as a union, or an empty one with the same
        columns.
    """

    def row(values: list, named: bool) -> exp.Select:
        """Builds a SELECT that reads the cells of one row.

        Args:
            values: The raw cell values of one input row, in field order.
            named: Whether each cell is aliased to its field name.

        Returns:
            A SELECT expression over the row's cells, aliased to the field
            names when named.
        """
        cells = [_cell(v, k) for v, k in zip(values, kinds)]
        if named:
            cells = [
                exp.alias_(c, exp.to_identifier(n, quoted=_quoted(n)))
                for c, n in zip(cells, names)
            ]
        return exp.Select(expressions=cells)

    if not rows:
        return row([None] * len(names), True).where(exp.false())
    union = row(rows[0], True)
    for values in rows[1:]:
        union = exp.Union(
            this=union, expression=row(values, False), distinct=False
        )
    if len(rows) == 1:
        return union
    named = [exp.column(n, quoted=_quoted(n)) for n in names]
    return exp.Select(expressions=named).from_(
        exp.Subquery(
            this=union,
            alias=exp.TableAlias(this=exp.to_identifier("typed")),
        )
    )


def _quoted(name: str) -> bool:
    """Tells whether a name must be quoted in SQL.

    Args:
        name: the name as written.

    Returns:
        True when the name has characters or capitals that need quoting.
    """
    return not re.fullmatch(r"[a-z_][a-z0-9_]*", name)


def source_name(path: str, sheet: str = "") -> str:
    """Names the table a file is loaded as in the manual source.

    The table a file is loaded as, in the source `manual`: its whole path, so
    two files of one name in two folders stay two tables, and the sheet when it
    has one. A password in a web address is left out.

    Args:
        path: the path or web address of the file.
        sheet: the sheet name, or empty when the file has none.

    Returns:
        The lower-case table name, or file when nothing is left.
    """
    path = blank(path)
    text = f"{path}_{sheet}" if sheet else path
    return re.sub(r"\W+", "_", text).strip("_").lower() or "file"


def needs_loading(table: str, path: str, how: str) -> Flag:
    """Flags a file that must be loaded into the manual source.

    Args:
        table: the table name the file is read as.
        path: the path of the file.
        how: how to load the file into the manual source.

    Returns:
        A needs-loading flag telling the reader to load the file.
    """
    return Flag(
        "needs-loading",
        f"{path} is a file, read here as the source manual.{table}: load "
        f"it there ({how})",
    )


def _file(base: str, item: p.Input, infile: p.Infile) -> Lifted:
    """Lifts a flat input file into a hidden table of its fields.

    The file's fields become trimmed text or numeric columns read from a
    manually loaded copy. Input that the copy cannot represent faithfully is
    refused, so the lineage does not silently differ from the job.

    Args:
        base: The name the hidden work table is derived from.
        item: The parsed input statement, giving its field names, kinds and any
            named columns.
        infile: The parsed infile statement, giving its source path and any
            options.

    Returns:
        The Lifted table for the file: its hidden work table, select tree,
        flags, field names and kinds.

    Raises:
        Refused: When the input names columns, the infile has options, or the
            path holds a macro variable.
    """
    if item.columns:
        raise Refused("an input statement that names columns, on a file")
    names = [n for n, _ in item.fields]
    kinds = ["text" if t else "num" for _, t in item.fields]
    if infile.options:
        raise Refused(
            f"the infile option {next(iter(infile.options))} on a file: it "
            "changes which rows or columns are read, and the loaded copy "
            "cannot tell"
        )
    if "&" in infile.source:
        raise Refused("an infile path that holds a macro variable")
    table = source_name(infile.source)
    items = []
    for n, kind in zip(names, kinds):
        value = exp.column(n.lower())
        if kind == "text":
            value = exp.Trim(this=value, position="TRAILING")
        if kind == "text" or n != n.lower():
            value = exp.alias_(value, exp.to_identifier(n, quoted=_quoted(n)))
        items.append(value)
    tree = exp.Select(expressions=items).from_(
        exp.Table(this=exp.to_identifier(table), db=exp.to_identifier(MANUAL))
    )
    name = hidden_name(base, False)
    hidden = p.Name("work", name.lower(), name)
    how = f"columns {', '.join(names)} named so, in that order, with a header"
    flags = [needs_loading(table, infile.source, how), *_personal(names)]
    return Lifted(hidden, tree, flags, names, kinds, None, infile.source)
