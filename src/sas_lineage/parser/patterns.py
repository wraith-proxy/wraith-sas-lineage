"""SAS PERL regex patterns translated to Python re.

Sources:
  SPICE_v0_6.sas: Thomas Peoples (2018)
  SAS/CONNECT documentation for RSUBMIT/SIGNON patterns
"""

import re


def _nested(depth: int) -> str:
    """Builds a pattern for one pair of brackets, nested up to `depth` deep.

    Quoted strings inside the brackets are matched whole, so a bracket in
    a string does not count towards the nesting.

    Args:
        depth: How many levels of nested brackets the pattern allows.

    Returns:
        A regex that matches a pair of brackets and what is in it.
    """
    text = r"""'(?:[^']|'')*'|"(?:[^"]|"")*\""""
    found = r"(?!)"
    for _ in range(depth):
        found = rf"\((?:{text}|[^()]|{found})*+\)"
    return found


# A pair of brackets and what is in it, `(where=(a in ('x', f(g(b)))))` say.
BRACKETS = _nested(8)

# ---------------------------------------------------------------------------
# LIBNAME
# ---------------------------------------------------------------------------

# /libname\s+(\w+)|soix/   (case-insensitive, dotall)
LIBNAME_STMT = re.compile(r"libname\s+(\w+)", re.IGNORECASE)

# Extract quoted path from LIBNAME
LIBNAME_PATH = re.compile(
    r"""libname\s+\w+[^;]+['"]([^'"]+)['"]""", re.IGNORECASE
)

# DB2 datasource keyword: database=X or dsn=X or datasrc=X
LIBNAME_DB2 = re.compile(
    r"(?:database|dsn|datasrc)\s*=\s*(\w+)", re.IGNORECASE
)

# SLIBREF= for remote library alias
LIBNAME_SLIBREF = re.compile(
    r"libname\s+(\w+)(?=[^;]*\bslibref\s*=\s*(\w+))"
    r"(?=[^;]*\bserver\s*=\s*(&?\w+))",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# DATA step
# ---------------------------------------------------------------------------

DATA_STMT = re.compile(r"\A\s*data\s+", re.IGNORECASE)

# Capture output dataset (with optional libref)
DATA_TARGET = re.compile(
    r"\A\s*data\s+([A-Za-z]\w{0,7})\.(\w+)|" r"\A\s*data\s+(&?\w+)",
    re.IGNORECASE,
)

# SET / MERGE / MODIFY / UPDATE: keyword (group1) + clause body (group2) up
# to ';'. All source datasets are parsed from the body in _parse_sources, not
# just the first (F9).
SET_STMT = re.compile(r"\b(SET|MERGE|MODIFY|UPDATE)\b([^;]*);", re.IGNORECASE)

# NULL datastep
# A DATA step that reads a flat file (DI File Reader): group1 the path text.
DATA_INFILE = re.compile(r"\binfile\s+[\"']([^\"']+)[\"']", re.IGNORECASE)

DATA_NULL = re.compile(r"\A\s*data\s+_null_\s*;", re.IGNORECASE)

# Bare identifier not immediately followed by "(" (i.e. not a function call).
BARE_IDENT = re.compile(r"\b([A-Za-z_]\w*)\b(?!\s*\()")

# A quoted string, with the letters that make it a date, time, name or hex
# literal; and the `of` that opens a variable list in a function call.
_LITERAL = re.compile(
    r"""(?:'(?:[^']|'')*'|"(?:[^"]|"")*")(?:(?:dt|[dtnxb])\b)?""", re.I
)
_OF = re.compile(r"([(,]\s*)of(?=\s+[A-Za-z_])", re.I)


def without_literals(expr: str) -> str:
    """`expr` without the text `BARE_IDENT` would take for a name.

    Quoted literals, with any date, time, name or hex letter after them, are
    blanked out. An `of` that opens a variable list is dropped, so the names
    after it are still seen as names.

    Args:
        expr: A SAS expression.

    Returns:
        The expression with those parts removed.
    """
    return _OF.sub(r"\1", _LITERAL.sub(" ", expr))


# ---------------------------------------------------------------------------
# PROC
# ---------------------------------------------------------------------------

PROC_STMT = re.compile(r"\bproc\s+(\w+)\b", re.IGNORECASE)
PROC_SQL = re.compile(r"\bproc\s+sql\b", re.IGNORECASE)

# data= / out= dataset args on a PROC statement (group1 libref, group2 dsn)
PROC_DATA_ARG = re.compile(
    r"\bdata\s*=\s*(?:([A-Za-z]\w{0,7})\.)?(\w+)", re.IGNORECASE
)
# data= of PROC SORT may be a macro reference (&SYSLAST): group1 its text.
PROC_SORT_DATA = re.compile(r"\bdata\s*=\s*([&\w.]+)", re.IGNORECASE)
PROC_OUT_ARG = re.compile(
    r"\bout\s*=\s*(?:([A-Za-z]\w{0,7})\.)?(\w+)", re.IGNORECASE
)

# PROC SQL: CREATE TABLE ... AS
SQL_CREATE_TABLE = re.compile(
    r"\bcreate\s+(?:table|view)\s+"
    r"(?:([A-Za-z]\w{0,7})\.)?(\w+)"
    rf"(?:\s*{BRACKETS})?"
    r"\s+as\b",
    re.IGNORECASE,
)

# PROC SQL: CREATE TABLE|VIEW [lib.]tbl AS SELECT. group1 libref, group2
# table.
# The select-list/from-clause split and source-table harvest are done by
# sql_tokeniser (F2/F3/F5); a flat regex cannot see paren depth.
SQL_CREATE_AS_SELECT = re.compile(
    r"create\s+(?:table|view)\s+(?:([A-Za-z]\w{0,7})\.)?(\w+)"
    rf"(?:\s*{BRACKETS})?"
    r"\s+as\s+select\b",
    re.IGNORECASE,
)

# DI appends length=/format=/label= attributes to a SELECT-list item.
_ITEM_ATTR = (
    r"\s+(?:(?:length|format|informat|label|transcode)\s*=\s*"
    r"(?:'[^']*'|\"[^\"]*\"|[^\s,'\"][^\s,]*)"
    r"|format\s+\$?\w*\.\d*(?![^\s,]))"
)
SQL_ITEM_ATTRS = re.compile(rf"(?:{_ITEM_ATTR})+\s*$", re.IGNORECASE)
# A label with no `label=`, after a column or its alias: `x as y 'Day'`.
SQL_ITEM_LABEL = re.compile(
    r"^(\s*(?:(?:distinct|unique)\s+)?(?!not\b)(?:\w+\.){0,2}[a-z_]\w*"
    rf"|.*\bas\s+\w+)(?:{_ITEM_ATTR})*"
    r"\s*(?:'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")\s*$",
    re.IGNORECASE | re.DOTALL,
)

# PROC APPEND base=[lib.]tbl data=<ds> [(keep=...)], in either order; group1
# the base= text, group2 the data= text, group3 the keep list or None.
PROC_APPEND = re.compile(
    r"\bproc\s+append\b(?=[^;]*?\bbase\s*=\s*([&\w.]+))"
    rf"[^;]*?\bdata\s*=\s*([&\w.]+)\s*({BRACKETS})?",
    re.IGNORECASE,
)

# Trailing "AS alias" on a single SELECT-list item.
SQL_ITEM_ALIAS = re.compile(r"\bas\s+(\w+)\s*$", re.IGNORECASE)

# A qualified column reference alias.col within an expression; a leading
# libref (LIB.TBL.col) is skipped, the table name stands in for the alias.
SQL_QUALIFIED_COL = re.compile(r"\b(?:[A-Za-z]\w*\.)?([A-Za-z]\w*)\.(\w+)\b")

# ---------------------------------------------------------------------------
# RSUBMIT / SIGNON / SIGNOFF
# ---------------------------------------------------------------------------

RSUBMIT_START = re.compile(r"\brsubmit\b", re.IGNORECASE)
RSUBMIT_SERVER = re.compile(r"\brsubmit\s+(&?\w+)\b", re.IGNORECASE)
RSUBMIT_END = re.compile(r"\bendrsubmit\b", re.IGNORECASE)

SIGNON_STMT = re.compile(r"\bsignon\b", re.IGNORECASE)
SIGNON_REMOTE = re.compile(
    r"\bsignon\b.*\bremote\s*=\s*(&?\w+)", re.IGNORECASE
)
SIGNOFF_STMT = re.compile(r"\bsignoff\b", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Macro
# ---------------------------------------------------------------------------

MACRO_DEF = re.compile(r"%macro\s+(\w+)\b", re.IGNORECASE)
MACRO_CALL = re.compile(r"%(\w+)\s*(?:\(|;)", re.IGNORECASE)
MACRO_VAR_REF = re.compile(r"&(\w+)\.?")
# what the macro processor would work out; `a & b` and `"5%"` are not
MACRO_CODE = re.compile(r"&+[A-Za-z_]|%[A-Za-z_*]")
MACRO_LET = re.compile(r"%let\s+(\w+)\s*=\s*([^;]+);", re.IGNORECASE)
MACRO_SYSLPUT = re.compile(r"%syslput\s+(\w+)\s*=\s*([^/;]+)", re.IGNORECASE)

# DI Studio autogen macro column pattern: &input_N_col_name style
# Emitted by the DI Studio "User-written transformations" and SCD macros.
DI_AUTOGEN_COL = re.compile(
    r"&(input_\d+_col_name|output_\d+_col_name)\b", re.IGNORECASE
)

# SCD Type 2 DI Studio macro block signature: %scd2, %di_scd2_load, etc.
SCD2_MACRO = re.compile(r"%(?:\w+_)?scd2?\w*\b", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------

C_COMMENT_FULL = re.compile(r"/\*.*?\*/", re.DOTALL)

# ---------------------------------------------------------------------------
# Log anchors for macro resolution
# ---------------------------------------------------------------------------

# MPRINT/SYMBOLGEN log lines that reveal resolved macro variable values
LOG_MPRINT = re.compile(r"^MPRINT\(([\w.]+)\):\s+(.+)$", re.IGNORECASE)
LOG_SYMBOLGEN = re.compile(
    r"SYMBOLGEN:\s+Macro variable (\w+) resolves to (.+)$", re.IGNORECASE
)
LOG_MLOGIC_VAR = re.compile(
    r"MLOGIC\((\w+)\):\s+%LET\s+(\w+)\s*=\s*(.+)$", re.IGNORECASE
)
LOG_MLOGIC_PARAMETER = re.compile(
    r"MLOGIC\([\w.]+\):\s+Parameter (\w+) has value (.+)$", re.IGNORECASE
)

# Step boundary: NOTE: DATA statement used
LOG_DATA_NOTE = re.compile(r"^NOTE:\s+DATA statement used", re.IGNORECASE)
LOG_PROC_NOTE = re.compile(r"^NOTE:\s+PROCEDURE (\w+) used", re.IGNORECASE)

# Runtime row counts: table creation and data set size NOTEs
LOG_TABLE_CREATED = re.compile(
    r"^NOTE:\s+Table\s+(\S+)\s+created,\s+with\s+(\d+)\s+rows",
    re.IGNORECASE,
)
LOG_DATASET_OBS = re.compile(
    r"^NOTE:\s+The data set\s+(\S+)\s+has\s+(\d+)\s+observations",
    re.IGNORECASE,
)

# The column count of the same two NOTEs, which a long name breaks over
# two lines, and the NOTE that says the next count is of a PROC APPEND base.
LOG_COLUMNS_OR_APPEND = re.compile(
    r"^NOTE:\s+(?:Appending\s+\S+\s+to\s+(?P<base>[\w.]+?)\.?\s*$"
    r"|(?:The data set\s+(?P<data>\S+)\s+has\s+\d+\s+observations\s+and"
    r"|Table\s+(?P<sql>\S+)\s+created,\s+with\s+\d+\s+rows\s+and)"
    r"\s+(?P<n>\d+)\s+(?:variables|columns))",
    re.IGNORECASE | re.MULTILINE,
)

# ISO-8601 run timestamps a scheduler may stamp into the log; used to infer
# cadence when a job's log spans multiple runs.
LOG_TIMESTAMP = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}(?::\d{2})?)")
