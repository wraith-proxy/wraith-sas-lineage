"""PROC RANK and PROC TRANSPOSE (wide to long), the invented vehicle_km
program, and the report procs and PROC DATASETS around them. Expected rows
are worked out by hand from SAS's pages (see the readers' docstrings)."""

import shutil
from pathlib import Path

import pytest

from .conftest import check_sas

MI = Path(__file__).parent.parent / "fixtures" / "mi"


@pytest.fixture(scope="module")
def vehicle_km(tmp_path_factory):
    folder = tmp_path_factory.mktemp("vehicle_km") / "in"
    shutil.copytree(MI / "vehicle_km", folder)
    work = tmp_path_factory.mktemp("vehicle_km_work")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


def test_vehicle_km_matches_its_final_table(vehicle_km):
    assert vehicle_km.passed, vehicle_km.message
    assert vehicle_km.outcome("final_v2_USE_THIS")[0] == "pass"


RUNS = [
    {"id": 1, "grp": "A", "x": 10},
    {"id": 2, "grp": "A", "x": 20},
    {"id": 3, "grp": "A", "x": 20},
    {"id": 4, "grp": "A", "x": None},
    {"id": 5, "grp": "B", "x": 5},
    {"id": 6, "grp": "B", "x": 5},
    {"id": 7, "grp": "B", "x": 5},
    {"id": 8, "grp": None, "x": 7},
    {"id": 9, "grp": "B", "x": 9},
]
WIDE = [
    {"key": "K1", "a": 1, "b": 2, "c": 3},
    {"key": "K2", "a": 4, "b": None, "c": 6},
]

PROGRAMS = {
    "rank_ties.sas": """\
proc rank data=ods.run out=mi.r_mean;
    var x;
    ranks rx;
run;
proc rank data=ods.run out=mi.r_low ties=low;
    var x;
    ranks rx;
run;
proc rank data=ods.run out=mi.r_high ties=high;
    var x;
    ranks rx;
run;
proc rank data=ods.run out=mi.r_dense ties=dense;
    var x;
    ranks rx;
run;
proc rank data=ods.run out=mi.r_desc descending;
    var x;
    ranks rx;
run;
proc rank data=ods.run out=mi.r_inplace;
    var x;
run;
""",
    "rank_groups.sas": """\
proc rank data=ods.run out=mi.r_groups groups=3;
    var x;
    ranks gx;
run;
proc sort data=ods.run out=work.run_by_grp;
    by grp;
run;
proc rank data=work.run_by_grp out=mi.r_by;
    by grp;
    var x;
    ranks rx;
run;
""",
    "rank_stubs.sas": """\
proc rank data=ods.run out=mi.r_percent percent;
    var x;
run;
proc rank data=ods.run out=mi.r_dense_groups ties=dense groups=4;
    var x;
run;
""",
    "long.sas": """\
proc sort data=ods.wide out=work.wide_once nodupkey;
    by key;
run;
proc transpose data=work.wide_once out=mi.t_long;
    by key;
    var c a b;
run;
proc transpose data=ods.wide out=mi.t_named name=measure prefix=v;
    by key;
    var a b;
run;
proc transpose data=ods.wide out=mi.t_renamed(rename=(col1=amount));
    by key;
    var b;
run;
""",
    "long_from_sql.sas": """\
proc sql;
    create table work.wide_copy as
    select key, a, c from ods.wide;
quit;
proc transpose data=work.wide_copy out=mi.t_from_sql;
    by key;
    var a c;
run;
""",
    "long_stubs.sas": """\
proc transpose data=ods.wide out=mi.t_no_by;
    var a b;
run;
proc transpose data=ods.wide out=mi.t_id;
    by key;
    id key;
    var a;
run;
proc transpose data=ods.wide out=mi.t_range;
    by key;
    var a-c;
run;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.run": RUNS, "ods.wide": WIDE})


def ranked(built, table, column="rx"):
    return {r["id"]: r[column] for r in built.rows(table)}


def test_tied_values_share_the_mean_of_their_ranks(built):
    # sorted x: 5 5 5 7 9 10 20 20 -> 5 has ordinals 1-3 (mean 2),
    # 20 has ordinals 7-8 (mean 7.5); the missing x has no rank
    assert ranked(built, "r_mean") == {
        1: 6, 2: 7.5, 3: 7.5, 4: None, 5: 2, 6: 2, 7: 2, 8: 4, 9: 5,
    }  # fmt: skip


def test_ties_low_high_and_dense(built):
    assert ranked(built, "r_low") == {
        1: 6, 2: 7, 3: 7, 4: None, 5: 1, 6: 1, 7: 1, 8: 4, 9: 5,
    }  # fmt: skip
    assert ranked(built, "r_high") == {
        1: 6, 2: 8, 3: 8, 4: None, 5: 3, 6: 3, 7: 3, 8: 4, 9: 5,
    }  # fmt: skip
    assert ranked(built, "r_dense") == {
        1: 4, 2: 5, 3: 5, 4: None, 5: 1, 6: 1, 7: 1, 8: 2, 9: 3,
    }  # fmt: skip


def test_descending_gives_the_largest_value_rank_one(built):
    # 20 20 10 9 7 5 5 5 -> 20 has ordinals 1-2, 5 has ordinals 6-8
    assert ranked(built, "r_desc") == {
        1: 3, 2: 1.5, 3: 1.5, 4: None, 5: 7, 6: 7, 7: 7, 8: 5, 9: 4,
    }  # fmt: skip


def test_without_ranks_the_values_are_replaced_in_their_place(built):
    rows = built.rows("r_inplace")
    assert list(rows[0]) == ["id", "grp", "x"]
    assert {r["id"]: r["x"] for r in rows} == ranked(built, "r_mean")


def test_a_rank_variable_is_added_after_the_input_columns(built):
    assert list(built.rows("r_mean")[0]) == ["id", "grp", "x", "rx"]


def test_groups_use_floor_of_rank_times_groups_over_n_plus_one(built):
    # n = 8, groups = 3: floor(rank * 3 / 9); ranks as in r_mean, so the
    # two 20s share group 2 and the three 5s are all group 0
    assert ranked(built, "r_groups", "gx") == {
        1: 2, 2: 2, 3: 2, 4: None, 5: 0, 6: 0, 7: 0, 8: 1, 9: 1,
    }  # fmt: skip


def test_by_groups_rank_separately_and_a_missing_group_is_a_group(built):
    # A: 10 20 20 -> 1, 2.5, 2.5; B: 5 5 5 9 -> 2, 2, 2, 4; missing: 7 -> 1
    assert ranked(built, "r_by") == {
        1: 1, 2: 2.5, 3: 2.5, 4: None, 5: 2, 6: 2, 7: 2, 8: 1, 9: 4,
    }  # fmt: skip


def stub_text(built, name):
    return built.file(f"models/stubs/{name}.sql")


def test_rank_methods_that_are_not_translated_are_stubs(built):
    assert "percent" in stub_text(built, "r_percent")
    assert "dense" in stub_text(built, "r_dense_groups")


def long_rows(built, table, name="_NAME_", value="COL1"):
    return sorted((r["key"], r[name], r[value]) for r in built.rows(table))


def test_wide_to_long_gives_a_row_for_each_variable_in_each_group(built):
    assert list(built.rows("t_long")[0]) == ["key", "_NAME_", "COL1"]
    assert long_rows(built, "t_long") == [
        ("K1", "a", 1), ("K1", "b", 2), ("K1", "c", 3),
        ("K2", "a", 4), ("K2", "b", None), ("K2", "c", 6),
    ]  # fmt: skip


def test_name_and_prefix_rename_the_new_columns(built):
    assert list(built.rows("t_named")[0]) == ["key", "measure", "v1"]
    assert long_rows(built, "t_named", "measure", "v1") == [
        ("K1", "a", 1), ("K1", "b", 2), ("K2", "a", 4), ("K2", "b", None),
    ]  # fmt: skip


def test_rename_on_the_output_applies_to_the_new_columns(built):
    assert list(built.rows("t_renamed")[0]) == ["key", "_NAME_", "amount"]


def test_transpose_flags_what_the_code_cannot_show(built):
    report = built.file("report.md")
    assert "transpose-unseen" in report and "_LABEL_" in report


def test_a_group_the_code_does_not_prove_unique_is_tested(built):
    # a nodupkey sort on the key proves it, so nothing is tested there;
    # a table read straight from outside is tested in its staging view,
    # and a working table that is not proved becomes a model to carry it
    staging = built.file("models/staging/ods/_ods__models.yml")
    assert "unique_by" in staging and "key" in staging
    marts = built.file("models/marts/_marts__models.yml")
    assert "wide_copy" in marts and "unique_by" in marts
    assert "wide_once" not in marts
    assert {r["key"] for r in built.rows("t_from_sql")} == {"K1", "K2"}
    assert (built.project / "models/marts/wide_copy.sql").exists()


def test_transposes_that_name_columns_from_the_data_are_stubs(built):
    assert "by statement" in stub_text(built, "t_no_by")
    assert "id" in stub_text(built, "t_id")
    assert "range" in stub_text(built, "t_range") or "plain list" in (
        stub_text(built, "t_range")
    )


DUP_WIDE = [
    {"key": "K1", "a": 1},
    {"key": "K1", "a": 2},
    {"key": "K2", "a": 4},
]


def test_a_repeated_group_fails_the_test_and_stops_what_reads_it(
    build_programs,
):
    built = build_programs(
        {
            "dup.sas": """\
proc transpose data=ods.wide out=work.t_dup;
    by key;
    var a;
run;
proc sql;
    create table mi.after_dup as select * from work.t_dup;
quit;
"""
        },
        {"ods.wide": DUP_WIDE},
    )
    assert built.build.returncode != 0
    assert "unique_by" in built.build.stdout
    with pytest.raises(Exception):
        built.rows("after_dup")


REPORTS = {
    "reports.sas": """\
proc sql;
    create table work.top as
    select id, x from ods.run where x > 8;
    create table work.shown as
    select id, grp from ods.run where id < 3;
    create table work.charted as
    select id, x from ods.run where id > 7;
quit;
proc print data=work.top;
    title 'Top runs';
run;
proc export data=work.shown outfile='shown.csv' dbms=csv replace;
run;
proc sgplot data=work.charted;
    scatter x=id y=x;
run;
proc contents data=ods.run;
run;
proc tabulate data=ods.run;
    class grp;
    table grp;
run;
proc print data=ods.run;
run;
""",
    "report_out.sas": """\
proc report data=ods.run out=mi.report_table;
    column grp x;
run;
proc tabulate data=ods.run out=mi.tab_table;
    class grp;
    table grp;
run;
""",
    "datasets.sas": """\
proc sql;
    create table work.d1 as select id, x from ods.run where id < 3;
    create table work.d2 as select id, x from ods.run
    where id >= 3 and id < 5;
    create table work.junk as select id from ods.run;
quit;
proc datasets lib=work nolist;
    delete junk;
    change d1=first;
    append base=first data=d2;
quit;
proc sql;
    create table mi.after_datasets as select * from work.first;
quit;
""",
    "ods_output.sas": """\
ods output Summary=mi.ods_table;
proc means data=ods.run mean;
    var x;
run;
ods output close;
""",
    "datasets_other.sas": """\
proc datasets lib=work nolist;
    copy out=mi;
run;
    kill;
quit;
""",
    "datasets_refused.sas": """\
proc sql;
    create table mi.base_trips as select id from ods.run where id < 3;
    create table mi.renamed_trips as select id, x from ods.run;
    create table mi.labelled_trips as select id, x from ods.run;
quit;
proc datasets lib=mi nolist;
    append base=base_trips data=ods.run force;
    modify renamed_trips;
        rename x=km;
    modify labelled_trips;
        label x='Kilometres';
        format x 8.2;
    exchange swap_a=swap_b;
    age age_a age_b age_c;
    change old_trips=new_trips / memtype=view;
    copy out=archive;
        select copy_a copy_b;
quit;
proc sql;
    create table mi.after_base as select * from mi.base_trips;
quit;
""",
    "transpose_again.sas": """\
proc sql;
    create table work.tsrc as select grp, x from ods.run;
quit;
proc transpose data=work.tsrc out=mi.t_again;
    by grp;
    var x;
run;
proc sql;
    create table work.tsrc as select grp, x from ods.run where id < 3;
    create table mi.t_other as select * from work.tsrc;
quit;
""",
}


@pytest.fixture(scope="module")
def reported(build_programs):
    return build_programs(REPORTS, {"ods.run": RUNS})


def test_a_report_on_a_working_table_gives_a_model_for_its_data(reported):
    for name in ("top", "shown", "charted"):
        assert (reported.project / f"models/marts/{name}.sql").exists(), name
    assert sorted(r["id"] for r in reported.rows("top")) == [1, 2, 3, 9]
    assert sorted(r["id"] for r in reported.rows("shown")) == [1, 2]


def test_report_steps_are_listed_not_translated(reported):
    text = reported.file("report.md")
    assert "report layout, no dbt equivalent" in text
    assert "reports.sas line" in text


def test_a_report_on_a_table_nothing_else_makes_adds_no_model(reported):
    marts = {p.stem for p in (reported.project / "models/marts").glob("*.sql")}
    assert not {"run", "ods"} & marts


def test_report_and_tabulate_with_out_are_stubs(reported):
    assert "out=" in reported.file("models/stubs/report_table.sql")
    assert "out=" in reported.file("models/stubs/tab_table.sql")


def test_datasets_skips_a_delete_follows_a_change_and_appends(reported):
    assert sorted(r["id"] for r in reported.rows("after_datasets")) == [
        1,
        2,
        3,
        4,
    ]
    assert not (reported.project / "models/marts/junk.sql").exists()
    assert "delete" in reported.file("report.md")


def test_datasets_statements_that_name_no_table_are_listed_plainly(reported):
    text = reported.file("report.md")
    assert "writes no table it names" in text
    assert "kill" in text


def test_a_refused_datasets_statement_stubs_every_table_it_changes(reported):
    stubs = {p.stem for p in (reported.project / "models/stubs").glob("*.sql")}
    assert {
        "base_trips",
        "renamed_trips",
        "swap_a",
        "swap_b",
        "age_a",
        "age_b",
        "age_c",
        "new_trips",
        "copy_a",
        "copy_b",
    } <= stubs
    assert "labelled_trips" not in stubs
    assert "old_trips" not in stubs
    assert not (reported.project / "models/marts/base_trips.sql").exists()
    assert "ref('base_trips')" in reported.file("models/marts/after_base.sql")
    assert (reported.project / "models/marts/labelled_trips.sql").exists()


def test_a_transposed_table_written_again_is_not_silently_untested(reported):
    assert "t_again" in reported.file("report.md")
    assert "written again later" in reported.file("report.md")


def test_ods_output_and_statistics_procs_that_write_tables_are_stubs(
    reported,
):
    assert (reported.project / "models/stubs/ods_table.sql").exists()
