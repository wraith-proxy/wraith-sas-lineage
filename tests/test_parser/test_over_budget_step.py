"""A step too long for `pdv` falls to the older readers, which give the
same hops."""

import sys

import pytest

import sas_lineage.parser.pdv  # noqa: F401
from tests.test_parser.conftest import column_sources

_PDV_RUN = sys.modules["sas_lineage.parser.pdv.run"]

_STEP = (
    "proc sql;\n"
    "   create table SRC.FARES (route num, fare num);\n"
    "   create table SRC.ROUTES (route num, depot num);\n"
    "quit;\n"
    "data MART.TRIPS;\n"
    "   merge SRC.FARES(in=f) SRC.ROUTES;\n"
    "   by route;\n"
    "   if f;\n"
    "   {}\n"
    "run;\n"
)


@pytest.mark.parametrize("limit", [_PDV_RUN.LIMIT, 0])
@pytest.mark.parametrize(
    "body, column",
    [
        ("keep route fare depot;", "ROUTE"),
        ("leg = route + 1; keep leg;", "LEG"),
    ],
)
def test_the_by_column_comes_from_every_merged_table(
    parse_jobs, monkeypatch, limit, body, column
):
    monkeypatch.setattr(_PDV_RUN, "LIMIT", limit)
    parsed = parse_jobs({"JOB_A": _STEP.format(body)})
    assert column_sources(parsed, "MART.TRIPS", column) == {
        "SRC.FARES.ROUTE",
        "SRC.ROUTES.ROUTE",
    }
