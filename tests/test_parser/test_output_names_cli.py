"""The names a DATA step's output takes, and the values its rows keep."""

import pytest

# What makes a job DI Studio's: a step header.
_HEADER = "/*===*\n * Step:      Work it out      *\n *===*/\n"


def _hops(parsed: dict) -> set[tuple[str, str]]:
    names = {c["id"]: c["name"].upper() for c in parsed["columns"]}
    return {
        (names[h["mart_column_id"]], names[h["source_column_id"]])
        for h in parsed["lineage_chain"]
    }


def _step(data: str, source: str, body: str) -> str:
    return (
        f"{_HEADER}data MART.OUT {data};\n"
        f"   set SRC.ONE {source};\n"
        f"   {body}\n"
        "run;\n"
    )


@pytest.mark.parametrize(
    ("data", "source", "body", "expected"),
    [
        ("(keep=K Z)", "(keep=K A)", "rename A=Z;", {("Z", "A")}),
        ("(drop=B)", "(keep=K A B)", "rename A=Z;", {("Z", "A")}),
        ("(keep=K Z)", "(keep=K X rename=(X=A))", "rename A=Z;", {("Z", "X")}),
        ("(rename=(A=Z))", "(keep=K A)", "keep K A;", {("Z", "A")}),
        ("(keep=K Y rename=(Z=W))", "(keep=K A)", "rename A=Y;", {("Y", "A")}),
        ("(keep=K Z)", "(drop=B)", "keep K A;\n   rename A=Z;", {("Z", "A")}),
    ],
)
def test_a_renamed_column_comes_from_the_column_it_was(
    parse_jobs, data, source, body, expected
):
    parsed = parse_jobs({"JOB_A": _step(data, source, body)})
    assert _hops(parsed) == expected | {("K", "K")}


def test_rows_written_before_a_value_is_replaced_keep_the_old_one(parse_jobs):
    body = "if K then do; output; delete; end;\n   A=K;\n   output;"
    parsed = parse_jobs({"JOB_A": _step("", "(keep=K A)", body)})
    assert {("A", "A"), ("A", "K")} <= _hops(parsed)


def test_a_value_replaced_before_every_output_is_not_kept(parse_jobs):
    parsed = parse_jobs({"JOB_A": _step("", "(keep=K A)", "A=K;\n   output;")})
    assert ("A", "A") not in _hops(parsed)
