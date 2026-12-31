"""`except all` and `intersect all` of PROC SQL give the columns of the
first query (SAS 9.4 SQL, "set operators"). Invented bus company program.
"""

import pytest

from tests.test_parser.test_transpose_columns_cli import made


@pytest.mark.parametrize("operator", ["except all", "intersect all"])
def test_the_columns_are_those_of_the_first_query(tmp_path, operator):
    code = (
        "proc sql;\n"
        "  create table mart.o as\n"
        "  select route, stop from src.planned\n"
        f"  {operator}\n"
        "  select route, stop from src.driven;\n"
        "quit;\n"
    )

    columns, gaps = made(tmp_path, code)

    assert set(columns) == {"route", "stop"}
    assert gaps == []
