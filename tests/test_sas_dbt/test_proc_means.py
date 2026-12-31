"""PROC MEANS and PROC SUMMARY with `output out=`: which class levels and
`_TYPE_` values come out, what `_FREQ_` counts, and how missing values
act. Expected rows are worked out by hand from the SAS documentation, and
the build runs on DuckDB through `sas-dbt`."""

import re
from math import isclose, sqrt

import pytest

from .conftest import run_sas_dbt

# Rows 6 and 7 each miss one class value; row 4 and 5 miss a delay or a
# passenger count.
TRIPS = [
    {
        "trip_id": 1,
        "route_id": "R1",
        "shift": "AM",
        "delay_mins": 5,
        "pax": 10,
    },
    {
        "trip_id": 2,
        "route_id": "R1",
        "shift": "AM",
        "delay_mins": 9,
        "pax": 12,
    },
    {"trip_id": 3, "route_id": "R1", "shift": "PM", "delay_mins": 2, "pax": 8},
    {"trip_id": 4, "route_id": "R2", "shift": "AM", "delay_mins": 4, "pax": 7},
    {
        "trip_id": 5,
        "route_id": "R2",
        "shift": "PM",
        "delay_mins": None,
        "pax": 6,
    },
    {"trip_id": 6, "route_id": None, "shift": "AM", "delay_mins": 7, "pax": 5},
    {"trip_id": 7, "route_id": "R1", "shift": None, "delay_mins": 3, "pax": 4},
]

NAMED = """\
output out=mi.{name} sum(delay_mins)=total_delay mean(delay_mins)=avg_delay
       n(delay_mins)=n_delays nmiss(delay_mins)=n_missing
       std(delay_mins)=sd_delay;
"""

PROGRAMS = {
    "both_ways.sas": (
        "proc means data=ods.trip noprint;\n"
        "    class route_id shift;\n    var delay_mins;\n    "
        + NAMED.format(name="all_types")
        + "run;\n"
        "proc means data=ods.trip noprint nway;\n"
        "    class route_id shift;\n    var delay_mins;\n    "
        + NAMED.format(name="only_cells")
        + "run;\n"
    ),
    "missing.sas": (
        "proc means data=ods.trip noprint missing;\n"
        "    class route_id shift;\n    var delay_mins;\n    "
        + NAMED.format(name="missing_levels")
        + "run;\n"
        "proc means data=ods.trip noprint nway;\n"
        "    class route_id shift / missing;\n    var delay_mins;\n    "
        + NAMED.format(name="missing_cells")
        + "run;\n"
        "proc means data=ods.trip noprint nway;\n"
        "    class route_id / missing;\n    class shift;\n"
        "    var delay_mins;\n    "
        + NAMED.format(name="one_missing")
        + "run;\n"
    ),
    "default_stats.sas": (
        "proc means data=ods.trip noprint;\n"
        "    class route_id;\n    var delay_mins;\n"
        "    output out=mi.default_stats;\n"
        "run;\n"
    ),
    "types.sas": (
        "proc summary data=ods.trip;\n"
        "    class route_id shift;\n    var delay_mins;\n"
        "    types shift route_id*shift ();\n"
        "    output out=mi.some_types sum=total;\n"
        "run;\n"
        "proc summary data=ods.trip;\n"
        "    class route_id shift;\n    var delay_mins;\n"
        "    ways 1;\n"
        "    output out=mi.one_way sum=total;\n"
        "run;\n"
    ),
    "names.sas": (
        "proc summary data=ods.trip nway;\n"
        "    class route_id;\n    var delay_mins pax;\n"
        "    output out=mi.auto sum= / autoname;\n"
        "    output out=mi.pair sum= total_delay total_pax\n"
        "           max(delay_mins)=worst_delay;\n"
        "run;\n"
    ),
    "auto_more.sas": (
        "proc means data=ods.trip noprint nway;\n"
        "    class route_id;\n    var delay_mins;\n"
        "    output out=mi.auto_more n= nmiss= mean= min= max= / autoname;\n"
        "run;\n"
    ),
    "by_group.sas": (
        "proc sort data=ods.trip out=work.in_order;\n    by route_id;\nrun;\n"
        "proc means data=work.in_order noprint;\n"
        "    by route_id;\n    var delay_mins;\n"
        "    output out=mi.per_route n=n_delays;\n"
        "run;\n"
    ),
    "no_class.sas": (
        "proc means data=ods.trip noprint;\n"
        "    var delay_mins pax;\n"
        "    output out=mi.overall sum=total_delay total_pax;\n"
        "run;\n"
    ),
    "options.sas": (
        "proc means data=ods.trip(where=(shift = 'AM')) noprint nway;\n"
        "    class route_id;\n    var delay_mins;\n"
        "    output out=mi.am_only(drop=_type_ rename=(_freq_=trips))\n"
        "           sum=total_delay;\n"
        "run;\n"
        "proc means data=ods.trip noprint nway;\n"
        "    class route_id;\n    var delay_mins;\n    where pax > 5;\n"
        "    output out=mi.heavy sum=total_delay;\n"
        "run;\n"
    ),
    "vardef.sas": (
        "proc means data=ods.trip noprint vardef=n;\n"
        "    var delay_mins;\n"
        "    output out=mi.sd_n std=sd_delay;\n"
        "run;\n"
    ),
    "prints.sas": (
        "proc means data=ods.trip n mean;\n    var delay_mins;\nrun;\n"
    ),
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS})


def level(rows, **keys):
    found = [r for r in rows if all(r[k] == v for k, v in keys.items())]
    assert len(found) == 1, (keys, found)
    return found[0]


def facts(row, *names):
    return tuple(row[n] for n in names)


def test_every_class_level_is_written_with_its_type_and_freq(built):
    assert built.build.returncode == 0, built.build.stdout
    rows = built.rows("all_types")
    assert len(rows) == 9
    overall = level(rows, _TYPE_=0)
    assert facts(
        overall, "_FREQ_", "total_delay", "avg_delay", "n_delays", "n_missing"
    ) == (5, 20, 5, 4, 1)
    # _TYPE_ 1 is the last class variable on its own, 2 the first.
    am = level(rows, _TYPE_=1, shift="AM")
    assert facts(am, "route_id", "_FREQ_", "total_delay") == (None, 3, 18)
    r1 = level(rows, _TYPE_=2, route_id="R1")
    assert facts(r1, "shift", "_FREQ_", "total_delay", "n_delays") == (
        None,
        3,
        16,
        3,
    )
    assert isclose(r1["avg_delay"], 16 / 3)


def test_freq_counts_rows_whose_analysis_value_is_missing(built):
    cell = level(built.rows("all_types"), _TYPE_=3, route_id="R2", shift="PM")
    assert facts(cell, "_FREQ_", "n_delays", "n_missing") == (1, 0, 1)


def test_a_sum_of_only_missing_values_is_missing(built):
    cell = level(built.rows("all_types"), _TYPE_=3, route_id="R2", shift="PM")
    assert facts(cell, "total_delay", "avg_delay", "sd_delay") == (
        None,
        None,
        None,
    )


def test_std_divides_by_n_minus_one_and_is_missing_for_one_value(built):
    rows = built.rows("all_types")
    assert isclose(level(rows, _TYPE_=0)["sd_delay"], sqrt(26 / 3))
    assert isclose(
        level(rows, _TYPE_=3, route_id="R1", shift="AM")["sd_delay"],
        sqrt(8),
    )
    assert level(rows, _TYPE_=3, route_id="R1", shift="PM")["sd_delay"] is None


def test_nway_writes_only_the_cells_of_all_class_variables(built):
    rows = built.rows("only_cells")
    assert {r["_TYPE_"] for r in rows} == {3}
    assert len(rows) == 4


def test_a_row_missing_a_class_value_is_dropped_everywhere(built):
    # Rows 6 and 7 are in no level, not even the overall one.
    assert level(built.rows("all_types"), _TYPE_=0)["_FREQ_"] == 5
    assert not [
        r
        for r in built.rows("all_types")
        if r["route_id"] is None and r["_TYPE_"] in (2, 3)
    ]


def test_missing_makes_a_missing_class_value_a_level(built):
    rows = built.rows("missing_levels")
    assert level(rows, _TYPE_=0)["_FREQ_"] == 7
    assert facts(
        level(rows, _TYPE_=2, route_id=None), "_FREQ_", "total_delay"
    ) == (1, 7)
    assert facts(
        level(rows, _TYPE_=2, route_id="R1"), "_FREQ_", "total_delay"
    ) == (4, 19)
    assert facts(
        level(rows, _TYPE_=1, shift=None), "_FREQ_", "total_delay"
    ) == (1, 3)
    assert len(rows) == 1 + 3 + 3 + 6


def test_missing_in_the_class_statement_is_per_variable(built):
    assert len(built.rows("missing_cells")) == 6
    cell = level(built.rows("missing_cells"), route_id="R1", shift=None)
    assert facts(cell, "_FREQ_", "total_delay") == (1, 3)
    # Only route_id may be missing: row 7 (missing shift) is dropped.
    rows = built.rows("one_missing")
    assert len(rows) == 5
    assert level(rows, route_id=None, shift="AM")["total_delay"] == 7
    assert sum(r["_FREQ_"] for r in rows) == 6


def test_output_with_no_names_has_a_row_for_each_default_statistic(built):
    rows = built.rows("default_stats")
    assert len(rows) == 15
    assert {r["_STAT_"] for r in rows} == {"N", "MIN", "MAX", "MEAN", "STD"}
    overall = {r["_STAT_"]: r["delay_mins"] for r in rows if r["_TYPE_"] == 0}
    assert overall["N"] == 5 and overall["MIN"] == 2 and overall["MAX"] == 9
    assert isclose(overall["MEAN"], 4.6)
    assert isclose(overall["STD"], sqrt(7.3))
    r2 = {r["_STAT_"]: r["delay_mins"] for r in rows if r["route_id"] == "R2"}
    assert r2["N"] == 1 and r2["STD"] is None
    assert {r["_FREQ_"] for r in rows if r["route_id"] == "R2"} == {2}


def test_types_and_ways_choose_the_levels(built):
    rows = built.rows("some_types")
    assert {r["_TYPE_"] for r in rows} == {0, 1, 3}
    assert len(rows) == 1 + 2 + 4
    assert level(rows, _TYPE_=1, shift="PM")["total"] == 2
    one = built.rows("one_way")
    assert {r["_TYPE_"] for r in one} == {1, 2}
    assert len(one) == 4


def test_autoname_and_name_lists(built):
    rows = built.rows("auto")
    r1 = level(rows, route_id="R1")
    assert facts(r1, "delay_mins_Sum", "pax_Sum") == (19, 34)
    pair = level(built.rows("pair"), route_id="R2")
    assert facts(pair, "total_delay", "total_pax", "worst_delay") == (
        4,
        13,
        4,
    )
    assert "worst_delay" not in rows[0]


def test_autoname_appends_the_keyword_to_the_variable_name(built):
    # SAS's OUTPUT statement page: "appending the statistic-keyword to the
    # end of the input variable name", `min(x)=/autoname` gives x_Min.
    rows = built.rows("auto_more")
    stats = ("delay_mins_N", "delay_mins_NMiss", "delay_mins_Mean")
    assert facts(level(rows, route_id="R1"), *stats) == (4, 0, 4.75)
    assert facts(level(rows, route_id="R2"), *stats) == (1, 1, 4)
    assert facts(
        level(rows, route_id="R1"), "delay_mins_Min", "delay_mins_Max"
    ) == (2, 9)


def test_by_groups_include_a_missing_by_value(built):
    rows = built.rows("per_route")
    assert sorted(
        (r["route_id"] or "", r["_FREQ_"], r["n_delays"]) for r in rows
    ) == [("", 1, 1), ("R1", 4, 4), ("R2", 2, 1)]
    assert {r["_TYPE_"] for r in rows} == {0}


def test_without_class_the_one_row_has_type_zero(built):
    (row,) = built.rows("overall")
    assert facts(row, "_TYPE_", "_FREQ_", "total_delay", "total_pax") == (
        0,
        7,
        30,
        52,
    )


def test_dataset_options_where_statement_and_output_options(built):
    am = {r["route_id"]: r for r in built.rows("am_only")}
    assert set(am[next(iter(am))]) >= {"trips", "total_delay"}
    assert "_TYPE_" not in am["R1"]
    assert facts(am["R1"], "trips", "total_delay") == (2, 14)
    assert facts(am["R2"], "trips", "total_delay") == (1, 4)
    heavy = {r["route_id"]: r["total_delay"] for r in built.rows("heavy")}
    assert heavy == {"R1": 16, "R2": 4}


def test_vardef_n_divides_by_n(built):
    (row,) = built.rows("sd_n")
    values = [5, 9, 2, 4, 7, 3]
    mean = sum(values) / 6
    assert isclose(
        row["sd_delay"], sqrt(sum((v - mean) ** 2 for v in values) / 6)
    )


STUBS = {
    "autoname_std": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output out=mi.a std= / autoname;\nrun;\n",
        "autoname",
    ),
    "autoname_stddev": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output out=mi.a stddev= / autoname;\nrun;\n",
        "autoname",
    ),
    "weight": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    weight pax;\n    output out=mi.w mean=m;\nrun;\n",
        "weight statement",
    ),
    "freq": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    freq pax;\n    output out=mi.f mean=m;\nrun;\n",
        "freq statement",
    ),
    "median": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output out=mi.m median=med;\nrun;\n",
        "median",
    ),
    "percentile": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output out=mi.p p90=top;\nrun;\n",
        "p90",
    ),
    "no_var": (
        "proc means data=ods.trip noprint;\n    class shift;\n"
        "    output out=mi.nv mean=;\nrun;\n",
        "var statement",
    ),
    "format": (
        "proc means data=ods.trip noprint;\n    class shift;\n"
        "    var delay_mins;\n    format shift $shiftfmt.;\n"
        "    output out=mi.fm mean=m;\nrun;\n",
        "format statement",
    ),
    "id": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    id trip_id;\n    output out=mi.idd mean=m;\nrun;\n",
        "id statement",
    ),
    "completetypes": (
        "proc means data=ods.trip noprint completetypes;\n"
        "    class shift;\n    var delay_mins;\n"
        "    output out=mi.ct mean=m;\nrun;\n",
        "completetypes",
    ),
    "range": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output out=mi.rg range=r;\nrun;\n",
        "range",
    ),
    "no_out_name": (
        "proc means data=ods.trip noprint;\n    var delay_mins;\n"
        "    output mean=m;\nrun;\n",
        "out=",
    ),
}


@pytest.mark.parametrize("name", STUBS)
def test_what_is_not_handled_is_a_stub_that_names_it(name, tmp_path):
    program, word = STUBS[name]
    result, project = run_sas_dbt({f"{name}.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = list((project / "models/stubs").glob("*.sql"))
    if name == "no_out_name":
        assert re.search(r"[1-9]\d* not translated", result.output)
        return
    assert len(stubs) == 1, result.output
    assert "Stub:" in stubs[0].read_text()
    assert word in stubs[0].read_text()


def test_a_print_only_means_is_listed_as_not_translated(tmp_path):
    result, project = run_sas_dbt({"p.sas": PROGRAMS["prints.sas"]}, tmp_path)
    assert "3 not translated" in result.output
    assert not list((project / "models").rglob("prints*.sql"))
