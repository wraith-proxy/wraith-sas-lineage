import pytest

from .conftest import run_sas_dbt

TRIPS = [
    {"id": 1, "route": "R1", "delay": 1},
    {"id": 2, "route": "R1", "delay": 7},
    {"id": 3, "route": "R2", "delay": 9},
]

PROGRAMS = {
    "bare_then_work.sas": """\
proc sql;
    create table part as select id from ods.trip where delay > 1;
    create table mi.bare_then_work as select id from work.part;
quit;
""",
    "work_then_bare.sas": """\
proc sql;
    create table work.part as select id from ods.trip where delay > 5;
    create table mi.work_then_bare as select id from part;
quit;
""",
    "case.sas": """\
proc sql;
    create table WORK.Late as select id from ods.trip where delay > 5;
    create table mi.case_final as select id from LATE;
quit;
""",
    "writers.sas": """\
proc sql;
    create table w2 as select id from ods.trip where id < 3;
    create table work.w2 as select id from W2 where id > 1;
    create table mi.writers as select id from w2;
quit;
""",
    "own_one.sas": """\
proc sql;
    create table tmp as select id from ods.trip where id = 1;
    create table mi.own_one as select id from tmp;
quit;
""",
    "own_two.sas": """\
proc sql;
    create table work.tmp as select id from ods.trip where id = 3;
    create table mi.own_two as select id from tmp;
quit;
""",
    "sort_bare_then_work.sas": """\
proc sql;
    create table t1 as select id, route from ods.trip;
quit;
proc sort data=work.t1;
    by route descending id;
run;
proc sort data=t1 out=mi.sort_a nodupkey;
    by route;
run;
""",
    "sort_work_then_bare.sas": """\
proc sql;
    create table work.t2 as select id, route from ods.trip;
quit;
proc sort data=t2;
    by route descending id;
run;
proc sort data=work.t2 out=mi.sort_b nodupkey;
    by route;
run;
""",
    "means.sas": """\
proc sql;
    create table t3 as select route, delay from ods.trip;
    create table work.t4 as select route, delay from ods.trip;
quit;
proc means data=work.t3 noprint nway;
    class route;
    var delay;
    output out=mi.means_a(drop=_type_ _freq_) n=n sum=total;
run;
proc means data=t4 noprint nway;
    class route;
    var delay;
    output out=mi.means_b(drop=_type_ _freq_) n=n sum=total;
run;
""",
    "freq.sas": """\
proc sql;
    create table t5 as select route from ods.trip;
    create table work.t6 as select route from ods.trip;
quit;
proc freq data=work.t5 noprint;
    tables route / out=mi.freq_a;
run;
proc freq data=t6 noprint;
    tables route / out=mi.freq_b;
run;
""",
    "append_bare_base.sas": """\
proc sql;
    create table base1 as select id from ods.trip where id = 1;
    create table x1 as select id from ods.trip where id > 1;
quit;
proc append base=work.base1 data=x1;
run;
proc sql;
    create table mi.append_c as select id from base1;
quit;
""",
    "append.sas": """\
proc sql;
    create table work.base_t as select id from ods.trip where id = 1;
    create table add_t as select id from ods.trip where id > 1;
    create table base_u as select id from ods.trip where id = 1;
    create table work.add_u as select id from ods.trip where id = 3;
quit;
proc append base=base_t data=work.add_t;
run;
proc append base=work.base_u data=add_u;
run;
proc sql;
    create table mi.append_a as select id from work.base_t;
    create table mi.append_b as select id from base_u;
quit;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS})


@pytest.mark.parametrize(
    "target, ids",
    [
        ("bare_then_work", [2, 3]),
        ("work_then_bare", [2, 3]),
        ("case_final", [2, 3]),
        ("writers", [2]),
        ("own_one", [1]),
        ("own_two", [3]),
    ],
)
def test_a_name_with_no_library_is_the_table_in_work(built, target, ids):
    assert built.build.returncode == 0, built.build.stdout
    assert sorted(r["id"] for r in built.rows(target)) == ids


def test_a_sort_remembers_the_order_of_the_table_in_the_other_spelling(built):
    for target in ("sort_a", "sort_b"):
        # by route, id descending first: R1 has 2 before 1, so nodupkey keeps 2
        got = sorted((r["route"], r["id"]) for r in built.rows(target))
        assert got == [("R1", 2), ("R2", 3)], target


def test_means_reads_the_table_in_the_other_spelling(built):
    for target in ("means_a", "means_b"):
        got = sorted(
            (r["route"], r["n"], r["total"]) for r in built.rows(target)
        )
        assert got == [("R1", 2, 8), ("R2", 1, 9)], target


def test_freq_reads_the_table_in_the_other_spelling(built):
    for target in ("freq_a", "freq_b"):
        got = sorted((r["route"], r["COUNT"]) for r in built.rows(target))
        assert got == [("R1", 2), ("R2", 1)], target


def test_append_finds_the_base_and_the_data_in_the_other_spelling(built):
    assert sorted(r["id"] for r in built.rows("append_a")) == [1, 2, 3]
    assert sorted(r["id"] for r in built.rows("append_b")) == [1, 3]
    assert sorted(r["id"] for r in built.rows("append_c")) == [1, 2, 3]


def test_appending_a_table_to_itself_in_two_spellings_is_a_stub(tmp_path):
    result, project = run_sas_dbt(
        {
            "same.sas": "proc sql;\ncreate table t as select id from "
            "ods.trip;\nquit;\nproc append base=work.t data=t;\nrun;\n"
        },
        tmp_path,
    )
    assert result.exit_code == 0, result.output
    text = "".join(
        f.read_text() for f in (project / "models/stubs").glob("*.sql")
    )
    assert "base= and data= are the same table" in text


def test_no_source_in_work_is_asked_for_when_the_program_makes_it(built):
    assert not (built.project / "models/staging/work").exists()


def test_a_program_that_sets_user_is_flagged(tmp_path):
    result, project = run_sas_dbt(
        {
            "user.sas": "options user=mi;\nproc sql;\n"
            "create table t as select id from ods.trip;\n"
            "create table mi.u as select id from t; quit;\n",
            "user_outside.sas": "options user = mi;\nproc sql;\n"
            "create table mart.u1 as select trip_id from ods.trips;\n"
            "quit;\n",
            "plain.sas": "proc sql;\n"
            "create table t as select id from ods.trip;\n"
            "create table mi.p as select id from t; quit;\n",
        },
        tmp_path,
    )
    assert result.exit_code == 0, result.output
    flags = (project / "report.md").read_text().split("## Flags")[1]
    assert "user.sas" in flags and "user-library" in flags
    assert "mart.u1" in flags
    assert "plain.sas" not in flags.split("\n## ")[0]
