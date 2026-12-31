"""Working tables become named steps inside the mart that needs them."""

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import duckdb
import pytest

from .conftest import check_sas, run_sas_dbt

MI = Path(__file__).parent.parent / "fixtures" / "mi"

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "delay_mins": 7, "status": "LATE"},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 2, "status": "ONTIME"},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 9, "status": "LATE"},
    {"trip_id": 4, "route_id": "R2", "delay_mins": 1, "status": "ONTIME"},
    {"trip_id": 5, "route_id": "R3", "delay_mins": 6, "status": "LATE"},
]
ROUTES = [
    {"route_id": "R1", "km": 12},
    {"route_id": "R2", "km": 3},
    {"route_id": "R3", "km": 8},
]

VERSIONS = """\
proc sql;
  create table work.t as select trip_id, delay_mins from ods.trip;
  create table mi.v_before as select count(*) as n from work.t;
  create table work.t as select * from work.t where delay_mins > 5;
  create table mi.v_after as select count(*) as n from work.t;
quit;
"""

SHARED = """\
proc sql;
  create table work.late as
  select trip_id, route_id from ods.trip where delay_mins > 5;
  create table mi.sh_a as
  select route_id, count(*) as n from work.late group by route_id;
  create table mi.sh_b as select trip_id from work.late;
quit;
"""

TARGET_TWICE = """\
proc sql;
  create table mi.tt as select trip_id, delay_mins from ods.trip;
  create table mi.tt_copy as
  select trip_id from mi.tt where delay_mins > 5;
  create table mi.tt as select trip_id from mi.tt where delay_mins < 3;
  create table mi.tt_late as select trip_id from mi.tt;
quit;
"""

FROM_TARGET = """\
proc sql;
  create table mi.base as select trip_id, delay_mins from ods.trip;
  create table work.w as
  select trip_id from mi.base where delay_mins > 5;
  create table mi.from_w as select trip_id from work.w;
quit;
"""

STUBBED = """\
proc survey data=ods.trip out=work.sx;
run;
proc sql;
  create table work.sz as select trip_id from work.sx;
  create table mi.sy as select trip_id from work.sz;
quit;
"""

UNREAD = """\
proc sql;
  create table work.unused as select * from ods.trip;
  create table work.unused_too as
  select trip_id from work.unused where delay_mins > 1;
  create table mi.keeps as select trip_id from ods.trip;
quit;
"""

LIBRARIES = """\
proc sql;
  create table WORK.A1 as select trip_id from ods.trip;
  create table SpdsWork.A2 as select trip_id from WORK.A1;
  create table Stg.A3 as select trip_id from SPDSWORK.a2;
  create table STAGING.a4 as select trip_id from stg.a3;
  create table a5 as select trip_id from Staging.A4;
  create table mi.libs_out as select trip_id from a5;
quit;
"""

QUALIFIED = """\
proc sql;
  create table work.q as
  select trip_id, delay_mins from ods.trip where delay_mins > 5;
  create table mi.q_out as
  select q.trip_id, work.q.delay_mins as d, ods.route.km
  from work.q, ods.route
  where q.trip_id = ods.route.km;
  create table mi.q_out2 as
  select ods.trip.trip_id, trip.delay_mins from ods.trip;
quit;
"""

ORDERING = """\
proc sql;
  create table work.o as
  select trip_id, delay_mins from ods.trip order by delay_mins;
  create table mi.ord as select * from work.o order by trip_id desc;
  create table work.top as
  select trip_id, delay_mins from ods.trip order by delay_mins desc limit 2;
  create table mi.ord_top as select trip_id from work.top;
quit;
"""

COPY = """\
proc sql;
  create table work.c as select * from ods.trip;
  create table mi.copy_out as select trip_id from work.c where delay_mins > 5;
quit;
"""

COMMENTS = """\
/* Header for the whole program. */
proc sql;
  create table work.k as select trip_id, delay_mins from ods.trip; /* trails */
  /* only the {{ late }} {% ones %} {# x #} */
  create table work.k as select * from work.k where delay_mins > 5;
  create table work.k as select * from work.k where trip_id > 0;
  * a star comment;
  create table mi.noted as select trip_id from work.k;
quit;
"""

NAMES = """\
proc sql;
  create table work.trips as
  select trip_id, route_id, delay_mins, status from ods.trip;
  create table work.trips as select * from work.trips where status = 'LATE';
  create table work.trips as
  select t.*, r.km from work.trips t
  inner join ods.route r on t.route_id = r.route_id;
  create table work.trips as select * from work.trips where km > 5;
  create table work.trips as
  select route_id, count(*) as n from work.trips group by route_id;
  create table work.trips as select route_id, n, n * 2 as n2 from work.trips;
  create table mi.names_out as select * from work.trips;
quit;
"""

CLASH = """\
proc sql;
  create table work.trips as
  select trip_id as trips_filtered, delay_mins from ods.trip;
  create table work.trips as select * from work.trips where delay_mins > 5;
  create table mi.clash_out as select * from work.trips;
quit;
"""

LONG_CHAIN = (
    "proc sql;\n"
    "  create table work.t as select trip_id, delay_mins from ods.trip;\n"
    + "".join(
        f"  create table work.t as select * from work.t "
        f"where delay_mins > -{i};\n"
        for i in range(1, 100)
    )
    + "  create table mi.long_chain as select * from work.t;\nquit;\n"
)


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        {
            "versions.sas": VERSIONS,
            "shared.sas": SHARED,
            "target_twice.sas": TARGET_TWICE,
            "from_target.sas": FROM_TARGET,
            "stubbed.sas": STUBBED,
            "unread.sas": UNREAD,
            "libraries.sas": LIBRARIES,
            "qualified.sas": QUALIFIED,
            "ordering.sas": ORDERING,
            "copy.sas": COPY,
            "comments.sas": COMMENTS,
            "names.sas": NAMES,
            "clash.sas": CLASH,
            "long_chain.sas": LONG_CHAIN,
        },
        {"ods.trip": TRIPS, "ods.route": ROUTES},
    )


def mart(built, name: str) -> str:
    return built.file(f"models/marts/{name}.sql")


def cte_names(sql: str) -> list[str]:
    return re.findall(r"^(?:with )?(\w+) as \($", sql, re.MULTILINE)


def models(built) -> set[str]:
    return {p.stem for p in (built.project / "models/marts").glob("*.sql")}


def test_a_table_overwritten_while_read_keeps_the_right_version(built):
    assert built.rows("v_before") == [{"n": 5}]
    assert built.rows("v_after") == [{"n": 3}]


def test_a_working_table_two_targets_need_is_in_each_and_has_no_model(built):
    assert {r["trip_id"] for r in built.rows("sh_b")} == {1, 3, 5}
    assert sorted(r["n"] for r in built.rows("sh_a")) == [1, 1, 1]
    for target in ("sh_a", "sh_b"):
        assert mart(built, target).count("delay_mins > 5") == 1
    assert "late" not in models(built)


def test_every_target_is_a_model_and_no_working_table_is(built):
    assert models(built) == {
        "v_before",
        "v_after",
        "sh_a",
        "sh_b",
        "tt",
        "tt_copy",
        "tt_late",
        "base",
        "from_w",
        "sy",
        "keeps",
        "libs_out",
        "q_out",
        "q_out2",
        "ord",
        "ord_top",
        "copy_out",
        "noted",
        "names_out",
        "clash_out",
        "long_chain",
    }


def test_a_target_written_twice_gives_each_reader_the_version_it_saw(built):
    assert {r["trip_id"] for r in built.rows("tt_copy")} == {1, 3, 5}
    assert {r["trip_id"] for r in built.rows("tt")} == {2, 4}
    assert {r["trip_id"] for r in built.rows("tt_late")} == {2, 4}


def test_an_earlier_version_of_a_target_is_a_step_and_the_last_is_a_ref(built):
    assert "ref('tt')" not in mart(built, "tt_copy")
    assert "ref('tt')" in mart(built, "tt_late")
    assert mart(built, "tt").count("delay_mins < 3") == 1
    assert mart(built, "tt").count("ref(") == 1


def test_a_working_table_made_from_a_target_reads_the_target_model(built):
    assert "ref('base')" in mart(built, "from_w")
    assert {r["trip_id"] for r in built.rows("from_w")} == {1, 3, 5}


def test_a_stub_on_the_path_is_a_ref_and_the_mart_is_not_built(built):
    text = mart(built, "sy")
    assert "ref('sx')" in text
    assert "sz" in text
    assert (built.project / "models/stubs/sx.sql").exists()
    with pytest.raises(duckdb.Error):
        built.rows("sy")


def test_a_working_table_nothing_reads_is_left_out_and_in_the_report(built):
    report = built.file("report.md")
    section = report.split("## Working tables nothing reads")[1]
    section = section.split("\n## ")[0]
    assert "work.unused" in section and "work.unused_too" in section
    assert "work.sz" not in section
    assert "unused" not in mart(built, "keeps")
    assert "unused" not in "".join(
        p.read_text() for p in (built.project / "models").rglob("*.sql")
    )


def test_work_spdswork_stg_staging_and_no_library_are_working_in_any_case(
    built,
):
    assert {r["trip_id"] for r in built.rows("libs_out")} == {1, 2, 3, 4, 5}
    for name in ("a1", "a2", "a3", "a4", "a5"):
        assert name not in models(built)


def test_a_column_qualified_by_its_table_follows_the_table_to_its_cte(built):
    assert built.build.returncode != 0
    text = mart(built, "q_out")
    assert "q.trip_id" not in text and "work.q" not in text
    assert "ods.route" not in text
    assert {r["trip_id"] for r in built.rows("q_out2")} == {1, 2, 3, 4, 5}
    assert "ods.trip" not in mart(built, "q_out2")


def test_order_by_in_a_working_step_is_dropped_unless_it_has_a_limit(built):
    assert mart(built, "ord").count("order by") == 1
    top = mart(built, "ord_top")
    assert top.count("order by") == 1 and "limit" in top
    assert sorted(r["trip_id"] for r in built.rows("ord_top")) == [1, 3]


def test_a_plain_select_star_copy_is_not_a_step_of_its_own(built):
    text = mart(built, "copy_out")
    assert "copied" not in text
    assert cte_names(text) == ["trip", "final"]


def test_the_sas_comment_above_a_step_is_a_line_comment_above_its_cte(built):
    text = mart(built, "noted")
    assert re.search(r"^-- only the late % ones % # x #\n", text, re.MULTILINE)
    assert "Header for the whole program" not in text
    assert "trails" not in text
    assert "a star comment" in text
    assert "{{ late }}" not in text and "{%" not in text
    assert {r["trip_id"] for r in built.rows("noted")} == {1, 3, 5}


def test_ctes_are_named_for_what_the_step_does(built):
    assert cte_names(mart(built, "names_out")) == [
        "trip",
        "route",
        "trips_selected_columns",
        "trips_filtered",
        "trips_with_route",
        "trips_filtered_by_km",
        "trips_by_route",
        "trips_with_n2",
        "final",
    ]


def test_a_name_never_clashes_with_a_column(built):
    text = mart(built, "clash_out")
    assert "trips_filtered_by_delay_mins as (" in text
    assert "trips_filtered as (" not in text


def test_a_hundred_steps_fold_into_one_mart(built):
    names = cte_names(mart(built, "long_chain"))
    steps = LONG_CHAIN.count("create table work.t")
    assert len(names) == steps + 2
    assert len(set(names)) == len(names)
    assert built.rows("long_chain")


def test_the_whole_project_lints_clean(built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "models/marts"],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_names_are_the_same_on_every_run(tmp_path):
    first = run_sas_dbt({"n.sas": NAMES}, tmp_path / "one")[1]
    second = run_sas_dbt({"n.sas": NAMES}, tmp_path / "two")[1]
    path = "models/marts/names_out.sql"
    assert (first / path).read_text() == (second / path).read_text()


def test_a_long_chain_is_not_slow(tmp_path):
    started = time.monotonic()
    result, _project = run_sas_dbt({"long.sas": LONG_CHAIN}, tmp_path)
    assert result.exit_code == 0, result.output
    assert time.monotonic() - started < 30


def depot_folder(tmp_path_factory, edit=lambda text: text) -> Path:
    folder = tmp_path_factory.mktemp("depot") / "in"
    shutil.copytree(MI / "depot_punctuality", folder)
    program = folder / "code" / "depot_punctuality.sas"
    program.write_text(edit(program.read_text()))
    return folder


def checked(tmp_path_factory, edit=lambda text: text):
    folder = depot_folder(tmp_path_factory, edit)
    work = tmp_path_factory.mktemp("depot_work")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


@pytest.fixture(scope="module")
def depot(tmp_path_factory):
    """The invented program with SAS's `ne` written as `<>`, which holds
    here because no `route_type` is missing."""
    return checked(tmp_path_factory, lambda t: t.replace(" ne ", " <> "))


@pytest.fixture(scope="module")
def depot_as_written(tmp_path_factory):
    return checked(tmp_path_factory)


def test_the_invented_program_matches_its_final_table(depot):
    assert depot.passed, depot.message
    assert depot.outcome("depot_punctuality")[0] == "pass"


def test_the_invented_program_as_written_matches_its_final_table(
    depot_as_written,
):
    assert depot_as_written.passed, depot_as_written.message


def test_the_invented_program_is_one_mart_and_no_model_for_a_working_table(
    depot,
):
    marts = list((depot.project / "models/marts").glob("*.sql"))
    assert [m.name for m in marts] == ["depot_punctuality.sql"]
    text = marts[0].read_text()
    names = cte_names(text)
    assert len(set(names)) == len(names)
    assert names[-1] == "final"
    assert not any(re.fullmatch(r".*_\d+", n) for n in names)
    assert text.rstrip().splitlines()[-1] == "select * from final"
    assert "-- one row per depot" in text


def test_the_invented_program_keeps_the_order_of_its_columns(depot):
    expected = (
        (depot.project / "sas_check/expected/depot_punctuality.csv")
        .read_text()
        .splitlines()[0]
        .split(",")
    )
    con = duckdb.connect(str(depot.project / "dev.duckdb"), read_only=True)
    try:
        cursor = con.execute("select * from main.depot_punctuality")
        assert [d[0] for d in cursor.description] == expected
    finally:
        con.close()


def test_the_invented_program_lints_clean(depot):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=depot.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


THROUGH_WORKING = """\
proc survey data=ods.trip out=work.sx;
run;
proc sql;
  create table work.sz as select trip_id, delay_mins from work.sx;
  create table work.sw as select trip_id from work.sz;
  create table mi.q3 as select trip_id from work.sw;
  create table work.sv as select trip_id from work.sx;
quit;
proc survey data=work.sz out=mi.s2;
run;
"""


def stub_header(project: Path, name: str) -> str:
    text = (project / "models/stubs" / f"{name}.sql").read_text()
    return text.split("\nselect error")[0]


def test_a_stub_is_needed_by_what_reads_it_through_working_tables(tmp_path):
    result, project = run_sas_dbt({"t.sas": THROUGH_WORKING}, tmp_path)
    assert result.exit_code == 0, result.output
    header = stub_header(project, "sx")
    assert "-- Needed by: q3, s2\n" in header
    report = (project / "report.md").read_text()
    assert "stubs/sx.sql" in report
    assert "needed by q3, s2" in report
    assert "-- Needed by: nothing\n" in stub_header(project, "s2")


def test_a_stub_reading_a_working_table_says_what_that_table_is(tmp_path):
    result, project = run_sas_dbt({"t.sas": THROUGH_WORKING}, tmp_path)
    assert result.exit_code == 0, result.output
    reads = next(
        line
        for line in stub_header(project, "s2").splitlines()
        if line.startswith("-- Reads:")
    )
    assert "skipped" not in reads
    assert "work.sz" in reads
    assert "working table with no model of its own" in reads
    assert "t.sas, lines 3 to 4" in reads


SUBQUERY = """\
proc sql;
  create table work.w as select trip_id, delay_mins from ods.trip;
  create table mi.above_average as
  select trip_id from work.w
  where delay_mins > (select avg(delay_mins) from work.w);
quit;
"""


def test_a_subquery_over_the_same_working_table_lints_clean(tmp_path):
    result, project = run_sas_dbt({"s.sas": SUBQUERY}, tmp_path)
    assert result.exit_code == 0, result.output
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "models/marts"],
        cwd=project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


TWO_LIBRARIES = """\
proc sql;
  create table work.q as select trip_id from ods.trip;
  create table spdswork.q as select trip_id from work.q;
  create table mi.two_libs as select trip_id from spdswork.q;
  create table work.solo as select trip_id from ods.trip;
  create table mi.one_lib as select trip_id from work.solo;
quit;
"""

EARLIER = """\
proc sql;
  create table mi.p3 as select trip_id, delay_mins from ods.trip;
  create table mi.p3_copy as
  select trip_id from mi.p3 where delay_mins > 5;
  create table mi.p3 as select trip_id from mi.p3 where delay_mins < 3;
quit;
"""


def test_two_working_tables_of_one_name_are_told_apart_by_library(tmp_path):
    result, project = run_sas_dbt({"l.sas": TWO_LIBRARIES}, tmp_path)
    assert result.exit_code == 0, result.output
    names = cte_names((project / "models/marts/two_libs.sql").read_text())
    assert names == [
        "trip",
        "work_q_keeping_trip_id",
        "spdswork_q_keeping_trip_id",
        "final",
    ]
    solo = cte_names((project / "models/marts/one_lib.sql").read_text())
    assert solo == ["trip", "solo_keeping_trip_id", "final"]


def test_an_earlier_version_of_a_target_is_named_as_earlier(tmp_path):
    result, project = run_sas_dbt({"e.sas": EARLIER}, tmp_path)
    assert result.exit_code == 0, result.output
    for model in ("p3_copy", "p3"):
        names = cte_names((project / f"models/marts/{model}.sql").read_text())
        assert "earlier_p3_keeping_trip_id_and_delay_mins" in names
        assert not any(n.startswith("p3_") for n in names)


def test_a_choice_of_more_than_two_columns_is_not_listed(built):
    names = cte_names(mart(built, "names_out"))
    assert names[2] == "trips_selected_columns"


IN_LISTS = """\
proc sql;
  create table work.late_ids as
  select trip_id, delay_mins from ods.trip where delay_mins > 5;
  create table work.checked as
  select trip_id, route_id from ods.trip
  where delay_mins in (select delay_mins from work.late_ids);
  create table mi.in_fold as
  select c.trip_id from work.checked c
  where c.trip_id in (select trip_id from work.late_ids)
    and c.route_id = 'R1';
  create table mi.in_plain as
  select trip_id from ods.trip
  where route_id in (select route_id from ods.route where km > 5);
quit;
"""


@pytest.fixture(scope="module")
def in_built(build_programs):
    return build_programs(
        {"in_lists.sas": IN_LISTS}, {"ods.trip": TRIPS, "ods.route": ROUTES}
    )


def test_a_list_reading_a_working_table_folds_with_its_step(in_built):
    assert in_built.build.returncode == 0, in_built.build.stdout
    assert {r["trip_id"] for r in in_built.rows("in_fold")} == {1}
    assert {r["trip_id"] for r in in_built.rows("in_plain")} == {1, 2, 5}
    text = in_built.file("models/marts/in_fold.sql")
    assert text.count("sas_in_1 as (") == 2
    assert "work." not in text


def test_lists_in_two_steps_of_one_mart_lint_clean(in_built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "models/marts"],
        cwd=in_built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


LONG_COLUMN = "extremely_long_column_name_for_a_bus_depot"
LONG_NAMES = f"""\
proc sql;
  create table work.t as
  select trip_id, {LONG_COLUMN} from ods.trip;
  create table work.t as
  select * from work.t where {LONG_COLUMN} > 5;
  create table work.t as
  select {LONG_COLUMN}, count(*) as n from work.t group by {LONG_COLUMN};
  create table work.t as
  select t.n, r.km from work.t t inner join ods.route r on t.n = r.km;
  create table work.a_table_with_a_very_long_name_indeed as
  select n, km from work.t;
  create table mi.long_out as
  select n from work.a_table_with_a_very_long_name_indeed;
quit;
"""


def test_a_name_too_long_for_a_cte_name_is_never_cut(tmp_path):
    result, project = run_sas_dbt({"l.sas": LONG_NAMES}, tmp_path)
    assert result.exit_code == 0, result.output
    names = cte_names((project / "models/marts/long_out.sql").read_text())
    assert names == [
        "trip",
        "route",
        "t_selected_columns",
        "t_filtered",
        "t_summarised",
        "t_with_route",
        "a_table_with_a_very_long_keeping_n_and_km",
        "final",
    ]


COMMENTED = """\
proc sql;
  create table work.rates as
  select route_id, delay_mins / km as per_km from ods.trip t
  inner join ods.route r on t.route_id = r.route_id
  where t.status ne 'LATE';
  create table work.picked as
  select route_id from work.rates
  where route_id in (select route_id from ods.route where km > 5);
  create table mi.commented as
  select route_id, per_km / km as twice from work.rates r, ods.route
  where route_id in (select route_id from work.picked);
quit;
"""


def test_a_comment_in_a_cte_is_indented_with_the_query_it_belongs_to(tmp_path):
    result, project = run_sas_dbt({"c.sas": COMMENTED}, tmp_path)
    assert result.exit_code == 0, result.output
    text = (project / "models/marts/commented.sql").read_text()
    notes = [i for i, row in enumerate(text.splitlines()) if "/* SAS" in row]
    assert len(notes) >= 3
    lines = text.splitlines()
    assert not any(
        line.lstrip().startswith("/*") and not line.startswith("    ")
        for line in lines
    )
    for i in notes:
        after = next(r for r in lines[i + 1 :] if r.strip())
        indent = len(lines[i]) - len(lines[i].lstrip())
        assert len(after) - len(after.lstrip()) == indent
