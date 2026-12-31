"""A statistic `sas-dbt` cannot translate still reads its analysis variable.
The columns are worked out by hand from the SAS documentation of PROC MEANS.
"""

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)
from tests.test_sas_dbt.conftest import run_sas_dbt


def program(output: str, classed: str = "class route;") -> str:
    return (
        "proc means data=src.trips noprint nway;\n"
        f"  {classed}\n  var fare;\n  {output}\nrun;\n"
    )


def read_from_stats(p: dict) -> set[tuple[str, str]]:
    return {
        (target.removeprefix("mart.stats."), source)
        for target, source in hops(p)
    }


def assert_complete(p: dict, columns: dict[str, str]) -> None:
    """Every column of mart.stats is listed, traced to what it reads, and
    nothing says a hop is missing."""
    tables = {t["id"]: t["name"] for t in p["tables"]}
    listed = {
        c["name"].lower()
        for c in p["columns"]
        if tables[c["table_id"]].lower() == "stats"
    }
    assert listed == {"route", "_type_", "_freq_", *columns}
    assert read_from_stats(p) == {("route", "src.trips.route")} | {
        (name, f"src.trips.{read}") for name, read in columns.items()
    }
    assert not flags_about(p, "could not be translated")
    assert not flags_about(p, "not translated")


def test_median_beside_n_with_the_automatic_columns_dropped(tmp_path):
    step = program(
        "output out=mart.stats(drop=_type_ _freq_) median=mid_fare n=trips;"
    )

    p = parse(tmp_path, {"j.sas": step})

    assert read_from_stats(p) == {
        ("route", "src.trips.route"),
        ("mid_fare", "src.trips.fare"),
        ("trips", "src.trips.fare"),
    }
    assert not flags_about(p, "could not be translated")


@pytest.mark.parametrize(
    "statistic",
    ["median", "p1", "p5", "p10", "p25", "p50", "p75", "p90", "p95", "p99",
     "q1", "q3", "qrange", "MEDIAN",
     # not quantiles, refused for the same reason: SQL has no like of them
     "range", "stderr", "cv", "skew", "skewness", "kurt", "kurtosis",
     "mode", "uss", "css", "lclm", "uclm", "t", "probt", "sumwgt"],
)  # fmt: skip
@pytest.mark.parametrize("form", ["{s}=x", "{s}(fare)=x"])
def test_each_statistic_reads_its_variable(tmp_path, statistic, form):
    step = program(f"output out=mart.stats {form.format(s=statistic)};")

    assert_complete(parse(tmp_path, {"j.sas": step}), {"x": "fare"})


@pytest.mark.parametrize(
    ("statistic", "name"),
    [("median", "fare_median"), ("p90", "fare_p90"), ("q1", "fare_q1"),
     ("qrange", "fare_qrange"), ("std", "fare_stddev"),
     ("range", "fare_range"), ("skew", "fare_skew")],
)  # fmt: skip
def test_autoname_appends_the_keyword(tmp_path, statistic, name):
    step = program(f"output out=mart.stats {statistic}= / autoname;")

    assert_complete(parse(tmp_path, {"j.sas": step}), {name: "fare"})


@pytest.mark.parametrize("statistic", ["skewness", "kurtosis", "prt"])
def test_a_name_nothing_shows_is_not_guessed(tmp_path, statistic):
    step = program(f"output out=mart.stats {statistic}= / autoname;")

    p = parse(tmp_path, {"j.sas": step})

    assert not hops(p)
    assert flags_about(p, "autoname")


@pytest.mark.parametrize("output", ["wat=x", "idgroup(max(fare) out=x)"])
def test_an_unknown_output_form_stays_a_gap(tmp_path, output):
    step = program(f"output out=mart.stats median=m {output};")

    p = parse(tmp_path, {"j.sas": step})

    assert not hops(p)
    assert flags_about(p, "could not be translated")
    assert p["gaps"]


@pytest.mark.parametrize("statistic", ["median", "p90"])
def test_sas_dbt_still_writes_the_same_stub(tmp_path, statistic):
    step = program(f"output out=mart.stats {statistic}=x;")

    result, project = run_sas_dbt({"j.sas": step}, tmp_path)

    assert result.exit_code == 0, result.output
    (stub,) = (project / "models/stubs").glob("*.sql")
    assert (
        f"{statistic} is not translated: SAS's default quantile method "
        "(qntldef=5) differs from SQL's percentiles"
    ) in stub.read_text()
