"""What PROC SQL cannot say with certainty becomes a Stub that names it,
and nothing from `sqlglot` reaches the user. No dbt build here."""

import pytest
import sqlglot

from sas_lineage.translator import sas_rows

from .conftest import run_sas_dbt

QUERIES = {
    "soundex": "select soundex(note) as s from ods.trip",
    "put": "select put(delay, z3.) as s from ods.trip",
    "input": "select input(note, comma8.) as s from ods.trip",
    "monotonic": "select monotonic() as n from ods.trip",
    "sounds_like": "select trip_id from ods.trip where note =* 'late'",
    "week": "select intck('week', start_day, end_day) as w from ods.trip",
    "special_missing": "select trip_id from ods.trip where delay = .a",
    "std_columns": "select std(delay, km) as m from ods.trip",
    "contains_column": "select trip_id from ods.trip where note contains km",
    "min_operator": "select trip_id from ods.trip where delay >< km",
    "bad_date": "select trip_id from ods.trip where start_day > '31FEB2026'd",
    "macro_variable": "select a from ods.trip join mi.y_&ds on 1 = 1",
    "table_options": "select trip_id from ods.trip(where=(delay > 1))",
    "into_macro": "select trip_id into :first from ods.trip",
    "macro_quote": "select %str(a) from ods.trip",
    "calculated_unknown": (
        "select trip_id from ods.trip where calculated nothing > 1"
    ),
}
NAMES = {
    "soundex": "soundex",
    "put": "put",
    "input": "input",
    "monotonic": "monotonic",
    "sounds_like": "=*",
    "week": "intck('week'",
    "special_missing": ".a",
    "std_columns": "std",
    "contains_column": "contains",
    "min_operator": "><",
    "bad_date": "31FEB2026",
    "macro_variable": "&ds",
    "table_options": "data set options after the table ods.trip",
    "into_macro": "into :",
    "macro_quote": "%str",
    "calculated_unknown": "nothing",
}


@pytest.fixture(scope="module")
def stubs(tmp_path_factory):
    code = "proc sql;\n" + "".join(
        f"create table mi.{name} as {query};\n"
        for name, query in QUERIES.items()
    )
    code += "quit;\n"
    workdir = tmp_path_factory.mktemp("refused")
    result, project = run_sas_dbt({"main.sas": code}, workdir)
    assert result.exit_code == 0, result.output
    return {
        path.stem: path.read_text()
        for path in (project / "models" / "stubs").glob("*.sql")
    }


@pytest.mark.parametrize("name", list(QUERIES))
def test_a_query_that_cannot_be_read_is_a_stub_that_names_why(stubs, name):
    header = stubs[name].split("select error")[0]
    first = header.split("-- From:")[0]
    assert NAMES[name] in first, first
    assert "not `as select`" not in first


def test_no_warning_from_the_library_reaches_the_user(tmp_path, capfd):
    code = (
        "proc sql;\n"
        "create table mi.a as select trip_id from ods.trip "
        "where 'x' ne note;\n"
        "create table mi.b as select trip_id from ods.trip "
        "except all select trip_id from ods.trip;\n"
        "create table mi.c as select compress(note) as n from ods.trip;\n"
        "create table mi.d as select trip_id from ods.trip(where=(a>1));\n"
        "quit;\n"
    )
    result, _ = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0
    seen = capfd.readouterr()
    assert "sqlglot" not in seen.err.lower()
    assert "WARNING" not in seen.err


def test_a_command_node_is_a_failure_with_no_warning(tmp_path, capfd):
    """`sqlglot` falls back to a `Command` for text it half reads, and says
    so in a warning. It is a Stub, never a model made from it."""
    code = "proc sql;\ncreate table mi.a as call x;\nquit;\n"
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0
    assert "only partly read" in (project / "models/stubs/a.sql").read_text()
    assert not (project / "models/marts/a.sql").exists()
    assert "Command" not in capfd.readouterr().err


def test_the_shared_module_knows_nothing_of_proc_sql():
    """A tree from any reader, here one read as DuckDB: missing values come
    first going up, `x < 5` keeps the missing row."""
    tree = sqlglot.parse_one(
        "select x from t where x < 5 order by x", dialect="duckdb"
    )
    text = sas_rows.apply(tree).sql(dialect="duckdb")
    assert "NULLS FIRST" in text
    assert "x IS NULL" in text
    assert sqlglot.parse_one("select 1", dialect="duckdb").sql() == "SELECT 1"
