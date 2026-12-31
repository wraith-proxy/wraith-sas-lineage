"""The column count a SAS log states is checked against the columns listed.
Every expected Gap is worked out from the SAS by hand."""

from .test_gaps_cli import LIBS, gaps, parse  # noqa: F401

DATA_USED = "NOTE: DATA statement used (Total process time):\n"
SQL_USED = "NOTE: PROCEDURE SQL used (Total process time):\n"

# MART.X copies a table whose columns are not known; the next step names two.
COPY = LIBS + (
    "data mart.x; set stg.y; run;\n"
    "proc sql; create table mart.z as select a, b from mart.x; quit;\n"
)


def data_note(table, n):
    return (
        f"NOTE: The data set {table} has 7 observations and {n} variables.\n"
    )


def sql_note(table, n):
    return f"NOTE: Table {table} created, with 7 rows and {n} columns.\n"


def keep(names, table="mart.x"):
    return f"data {table}; set stg.y; keep {names}; run;\n"


def said(p, table="MART.X"):
    """The contexts of the table Gaps of `table`."""
    ids = {
        t["id"]
        for t in p["tables"]
        if f"{t['libref']}.{t['name']}".upper() == table
    }
    return [
        g["context"]
        for g in p["gaps"]
        if g["table_id"] in ids and g["column_id"] is None
    ]


def states(context, wrote, listed):
    return f"SAS wrote {wrote} columns" in context and (
        f"{listed} are listed" in context
    )


def test_log_with_more_columns_than_listed(parse):  # noqa: F811
    code = {"J": LIBS + keep("a b")}
    assert said(parse(code)) == []
    log = data_note("MART.X", 3) + DATA_USED
    [context] = said(parse(code, logs={"J": log}))
    assert states(context, 3, 2)


def test_log_with_fewer_columns_than_listed(parse):  # noqa: F811
    log = data_note("MART.X", 2) + DATA_USED
    [context] = said(parse({"J": LIBS + keep("a b c")}, logs={"J": log}))
    assert states(context, 2, 3)


def test_the_same_count_clears_a_table_that_may_lack_columns(parse):  # noqa: F811
    assert said(parse({"J": COPY}))
    log = data_note("MART.X", 2) + DATA_USED + sql_note("MART.Z", 2) + SQL_USED
    p = parse({"J": COPY}, logs={"J": log})
    assert said(p) == []
    assert gaps(p) == {}


def test_a_higher_count_is_stated_on_a_copy(parse):  # noqa: F811
    log = data_note("MART.X", 5) + DATA_USED + sql_note("MART.Z", 2) + SQL_USED
    [context] = said(parse({"J": COPY}, logs={"J": log}))
    assert states(context, 5, 2)


def test_each_write_of_a_table_has_its_own_count(parse):  # noqa: F811
    code = {"J": LIBS + keep("a") + keep("a b")}
    right = data_note("MART.X", 1) + DATA_USED + data_note("MART.X", 2)
    assert said(parse(code, logs={"J": right + DATA_USED})) == []
    swapped = data_note("MART.X", 2) + DATA_USED + data_note("MART.X", 1)
    first, second = sorted(said(parse(code, logs={"J": swapped + DATA_USED})))
    assert states(first, 1, 2)
    assert states(second, 2, 1)


def test_the_note_of_proc_sql(parse):  # noqa: F811
    code = LIBS + "proc sql; create table mart.x as select a, b from stg.y;\n"
    log = sql_note("MART.X", 3) + SQL_USED
    [context] = said(parse({"J": code + "quit;\n"}, logs={"J": log}))
    assert states(context, 3, 2)


def test_a_note_broken_over_two_lines(parse):  # noqa: F811
    log = (
        "NOTE: The data set MART.X has 7 observations and 3 \n"
        "      variables.\n" + DATA_USED
    )
    [context] = said(parse({"J": LIBS + keep("a b")}, logs={"J": log}))
    assert states(context, 3, 2)


def test_a_log_that_does_not_fit_the_code_clears_nothing(parse):  # noqa: F811
    # Three steps in the log, two in the code.
    log = (
        data_note("MART.X", 2)
        + DATA_USED
        + DATA_USED
        + sql_note("MART.Z", 2)
        + SQL_USED
    )
    assert said(parse({"J": COPY}, logs={"J": log}))


def test_a_gap_for_another_reason_stays(parse):  # noqa: F811
    code = LIBS + "proc stdize data=stg.y out=mart.x; var a; run;\n"
    before = said(parse({"J": code}))
    log = data_note("MART.X", 1) + "NOTE: PROCEDURE STDIZE used (Total):\n"
    after = said(parse({"J": code}, logs={"J": log}))
    assert before
    assert len(after) == 1
    assert after[0].startswith(before[0])


def test_the_count_of_proc_append_is_of_the_whole_base(parse):  # noqa: F811
    code = LIBS + (
        keep("a b c")
        + "data work.more; set stg.z; keep a; run;\n"
        + "proc append base=mart.x data=work.more force; run;\n"
    )
    log = (
        data_note("MART.X", 3)
        + DATA_USED
        + data_note("WORK.MORE", 1)
        + DATA_USED
        + "NOTE: Appending WORK.MORE to MART.X.\n"
        + data_note("MART.X", 3)
        + "NOTE: PROCEDURE APPEND used (Total process time):\n"
    )
    assert said(parse({"J": code}, logs={"J": log})) == []
