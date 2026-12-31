"""A table several programs write, and tables that read each other in a
loop: the project still builds, and dbt is never asked to order a loop."""

import json

import pytest

from sas_lineage.dbt_project.cli import convert
from sas_lineage.dbt_project.fold import Kind

from .conftest import Built, dbt_build, write_inputs

NORTH = [
    {"trip_id": 1, "route_id": "N1"},
    {"trip_id": 2, "route_id": "N2"},
]
SOUTH = [
    {"trip_id": 3, "route_id": "S1"},
    {"trip_id": 4, "route_id": "S2"},
]
INPUTS = {"ods.north": NORTH, "ods.south": SOUTH}


def load(programs: dict[str, str], tmp_path, inputs=INPUTS):
    """Runs `sas-dbt`'s convert, writes the inputs and builds."""
    code = tmp_path / "code"
    code.mkdir()
    for name, text in programs.items():
        (code / name).write_text(text)
    project = tmp_path / "project"
    plan = convert(code, project, echo=lambda _: None)
    write_inputs(project, inputs)
    return plan, Built(project, "", dbt_build(project))


def statuses(project) -> dict[str, str]:
    found = json.loads((project / "target" / "run_results.json").read_text())
    return {
        r["unique_id"].split(".")[2]: r["status"]
        for r in found["results"]
        if r["unique_id"].startswith("model.")
    }


def appender(source: str, columns: str) -> str:
    """A program that makes its own part and appends it to a table no
    program makes."""
    return f"""\
proc sql;
    create table work.part as
    select {columns} from {source};
quit;
proc append base=mi.all_trips data=work.part;
run;
"""


NORTH_APPEND = appender("ods.north", "trip_id, route_id")
SOUTH_APPEND = appender("ods.south", "ROUTE_ID, trip_id")
SOUTH_OTHER = appender("ods.south", "trip_id, route_id as stop")
CREATES = """\
proc sql;
    create table mi.all_trips as
    select trip_id, route_id from ods.south;
quit;
"""
SURVEY = "proc survey data=ods.south out=mi.all_trips;\nrun;\n"

COUNT = """\
proc sql;
    create table mi.trip_count as select count(*) as n from mi.all_trips;
    create table mi.other as select trip_id from ods.north;
quit;
"""


@pytest.fixture(scope="module")
def appended(tmp_path_factory):
    return load(
        {
            "z_north.sas": NORTH_APPEND,
            "a_south.sas": SOUTH_APPEND,
            "m_count.sas": COUNT,
        },
        tmp_path_factory.mktemp("appended"),
    )


@pytest.fixture(scope="module")
def replaced(tmp_path_factory):
    return load(
        {
            "z_north.sas": NORTH_APPEND,
            "a_south.sas": CREATES,
            "m_count.sas": COUNT,
        },
        tmp_path_factory.mktemp("replaced"),
    )


def test_two_programs_appending_to_a_table_are_one_model_of_both_rows(
    appended,
):
    _, built = appended
    assert built.build.returncode == 0, built.build.stdout
    got = sorted(
        (r["trip_id"], r.get("route_id", r.get("ROUTE_ID")))
        for r in built.rows("all_trips")
    )
    assert got == [(1, "N1"), (2, "N2"), (3, "S1"), (4, "S2")]
    assert built.rows("trip_count") == [{"n": 4}]


def test_the_columns_are_matched_by_name_when_the_programs_order_them_apart(
    appended,
):
    _, built = appended
    sql = built.file("models/marts/all_trips.sql")
    assert "union all" in sql.lower()
    assert sorted(c.lower() for c in built.rows("all_trips")[0]) == [
        "route_id",
        "trip_id",
    ]


def test_one_model_of_that_name_and_the_writers_have_none_of_their_own(
    appended,
):
    plan, built = appended
    models = sorted(
        p.name for p in (built.project / "models/marts").glob("*.sql")
    )
    assert models == ["all_trips.sql", "other.sql", "trip_count.sql"]
    assert plan.stubs == []


def test_a_program_that_creates_the_table_another_appends_to_is_a_stub(
    replaced,
):
    plan, built = replaced
    stubs = sorted(
        p.name for p in (built.project / "models/stubs").glob("*.sql")
    )
    assert stubs == ["all_trips.sql"]
    text = built.file("models/stubs/all_trips.sql")
    assert "Stub: 2 programs write mi.all_trips" in text
    assert "not every writer only adds rows" in text
    assert "z_north.sas, lines" in text and "a_south.sas, lines" in text
    assert "create table mi.all_trips" in text
    assert "proc append base=mi.all_trips" in text
    assert "Needed by: trip_count" in text


def test_the_rest_of_the_project_builds_around_a_several_writer_stub(
    replaced,
):
    _, built = replaced
    found = statuses(built.project)
    assert found["all_trips"] == "error"
    assert found["trip_count"] == "skipped"
    assert found["other"] == "success"


def test_the_report_has_a_part_on_tables_with_several_writers(replaced):
    _, built = replaced
    report = built.file("report.md")
    part = report.split("## Tables with several writers")[1].split("\n## ")[0]
    assert "mi.all_trips" in part
    assert "z_north.sas" in part and "a_south.sas" in part


TWICE = """\
proc sql;
    create table work.part1 as
    select trip_id, route_id from ods.north where trip_id < 2;
quit;
proc append base=mi.all_trips data=work.part1;
run;
proc sql;
    create table work.part2 as
    select trip_id, route_id from ods.south;
quit;
proc append base=mi.all_trips data=work.part2;
run;
"""
ONCE_SPELLED_DIFFERENTLY = """\
proc sql;
    create table work.part as
    select trip_id, route_id from ods.north where trip_id > 1;
quit;
proc append base=MI.All_Trips data=work.part;
run;
"""


@pytest.fixture(scope="module")
def twice_and_once(tmp_path_factory):
    return load(
        {"a.sas": TWICE, "b.sas": ONCE_SPELLED_DIFFERENTLY},
        tmp_path_factory.mktemp("twice"),
    )


def test_a_program_appending_twice_and_another_once_make_one_model_of_all(
    twice_and_once,
):
    plan, built = twice_and_once
    assert built.build.returncode == 0, built.build.stdout
    table = next(m.name for m in plan.models)
    got = sorted(
        (r["trip_id"], r.get("route_id", r.get("ROUTE_ID")))
        for r in built.rows(table)
    )
    assert got == [(1, "N1"), (2, "N2"), (3, "S1"), (4, "S2")]
    assert plan.stubs == []
    assert [m.name.lower() for m in plan.models] == ["all_trips"]


def test_the_first_of_two_appends_is_not_reported_as_lost(twice_and_once):
    plan, built = twice_and_once
    report = built.file("report.md")
    assert plan.skipped == []
    assert "written again later" not in report
    assert "## Steps skipped" not in report


def test_appends_with_different_columns_are_one_stub(tmp_path):
    _, built = load({"a.sas": NORTH_APPEND, "b.sas": SOUTH_OTHER}, tmp_path)
    text = built.file("models/stubs/all_trips.sql")
    assert "the writers do not make the same columns" in text


def test_a_stub_writer_and_a_step_writer_make_one_stub_naming_the_writer(
    tmp_path,
):
    plan, built = load({"a.sas": NORTH_APPEND, "b.sas": SURVEY}, tmp_path)
    assert [plan.names[s] for s in plan.stubs] == ["all_trips"]
    assert len(list((built.project / "models/stubs").glob("*.sql"))) == 1
    stub = built.file("models/stubs/all_trips.sql")
    assert "b.sas" in stub and "a.sas" in stub
    assert "a writer is itself a Stub (b.sas, lines 1 to 2: " in stub


LOOP_A = """\
proc sql;
    create table mi.a as select trip_id from mi.b where trip_id > 0;
quit;
"""
LOOP_B = """\
proc sql;
    create table mi.b as select trip_id from MI.A;
quit;
"""
LOOP_C = """\
proc sql;
    create table mi.c as select trip_id from mi.a;
    create table mi.d as select trip_id from ods.north;
quit;
"""
LOOP_SEED = """\
proc sql;
    create table mi.b as select trip_id from ods.north;
quit;
"""


@pytest.fixture(scope="module")
def looped(tmp_path_factory):
    return load(
        {"a.sas": LOOP_A, "b.sas": LOOP_B, "c.sas": LOOP_C},
        tmp_path_factory.mktemp("looped"),
    )


def test_every_table_in_a_loop_is_a_stub_that_names_the_loop(looped):
    plan, built = looped
    project = built.project
    assert sorted(plan.names[s] for s in plan.stubs) == ["a", "b"]
    text = (project / "models/stubs/a.sql").read_text()
    assert "loop between programs: mi.a reads mi.b, mi.b reads mi.a" in text
    assert "loop between programs: mi.a reads mi.b, mi.b reads mi.a" in (
        (project / "models/stubs/b.sql").read_text()
    )


def test_dbt_does_not_stop_on_a_loop_and_what_does_not_need_it_builds(
    looped,
):
    _, built = looped
    project, done = built.project, built.build
    assert "Found a cycle" not in done.stdout
    found = statuses(project)
    assert found["d"] == "success"
    assert found["a"] == "error"
    assert found["c"] == "skipped"


def test_the_report_names_the_loop(looped):
    _, built = looped
    project = built.project
    report = (project / "report.md").read_text()
    assert "## Tables with several writers, and loops" in report
    assert "mi.a reads mi.b, mi.b reads mi.a" in report


def test_dbt_can_parse_the_project_of_a_loop(looped):
    _, built = looped
    project = built.project
    done = dbt_build(project, command=("parse",))
    assert done.returncode == 0, done.stdout


THREE = {
    "a.sas": (
        "proc sql;\n create table mi.a as select trip_id from mi.b;\nquit;\n"
    ),
    "b.sas": (
        "proc sql;\n create table mi.b as select trip_id from mi.c;\nquit;\n"
    ),
    "c.sas": (
        "proc sql;\n"
        " create table work.x as select trip_id from mi.a;\n"
        " create table mi.c as select trip_id from work.x;\n"
        "quit;\n"
    ),
}


def plan_of(programs: dict[str, str], tmp_path):
    code = tmp_path / "code"
    code.mkdir(parents=True)
    for name, text in programs.items():
        (code / name).write_text(text)
    said: list[str] = []
    plan = convert(
        code,
        tmp_path / "project",
        echo=said.append,
    )
    return plan, tmp_path / "project", said


def test_a_loop_of_three_through_a_working_table_is_named_in_order(tmp_path):
    plan, project, said = plan_of(THREE, tmp_path)
    assert sorted(plan.names[s] for s in plan.stubs) == ["a", "b", "c"]
    text = (project / "models/stubs/b.sql").read_text()
    assert (
        "loop between programs: mi.a reads mi.b, mi.b reads mi.c, "
        "mi.c reads mi.a" in text
    )
    assert any("mi.a reads mi.b" in line for line in said)


def test_the_same_loop_comes_out_whatever_the_files_are_called(tmp_path):
    first, one, _ = plan_of(THREE, tmp_path / "one")
    swapped = dict(zip(["c.sas", "b.sas", "a.sas"], THREE.values()))
    second, two, _ = plan_of(swapped, tmp_path / "two")
    for name in ("a", "b", "c"):
        before = (one / f"models/stubs/{name}.sql").read_text()
        after = (two / f"models/stubs/{name}.sql").read_text()
        assert before.replace("a.sas", "X").replace("b.sas", "X").replace(
            "c.sas", "X"
        ) == after.replace("a.sas", "X").replace("b.sas", "X").replace(
            "c.sas", "X"
        )


def test_a_table_that_reads_itself_through_another_program_is_a_loop(
    tmp_path,
):
    plan, project, _ = plan_of(
        {
            "a.sas": (
                "proc sql;\n create table mi.t as select trip_id "
                "from mi.u;\nquit;\n"
            ),
            "b.sas": (
                "proc sql;\n create table mi.u as select trip_id "
                "from mi.t;\nquit;\n"
            ),
        },
        tmp_path,
    )
    assert sorted(plan.names[s] for s in plan.stubs) == ["t", "u"]


def test_a_read_before_the_write_with_another_writer_is_a_stub_that_says_so(
    tmp_path,
):
    plan, project, _ = plan_of(
        {
            "a.sas": (
                "proc sql;\n create table mi.t as select trip_id from "
                "mi.t where trip_id > 1;\nquit;\n"
            ),
            "b.sas": (
                "proc sql;\n create table mi.t as select trip_id "
                "from ods.north;\nquit;\n"
            ),
        },
        tmp_path,
    )
    text = " ".join(n.text for n in plan.notes if n.kind == "read")
    assert "does not say which version it reads" in text
    assert "b.sas, lines 1 to 3" in text
    assert [plan.names[s] for s in plan.stubs] == ["t"]


def test_one_table_in_two_libraries_is_two_tables_and_case_is_not_a_library(
    tmp_path,
):
    plan, project, _ = plan_of(
        {
            "a.sas": (
                "proc sql;\n create table MI.late as select trip_id "
                "from ods.north;\nquit;\n"
            ),
            "b.sas": (
                "proc sql;\n create table dw.late as select trip_id "
                "from ods.south;\nquit;\n"
            ),
            "c.sas": (
                "proc sql;\n create table mi.later as select trip_id from "
                "mi.LATE;\n create table dw.later as select trip_id from "
                "DW.late;\nquit;\n"
            ),
        },
        tmp_path,
    )
    names = {m.name for m in plan.models}
    assert {"mi_late", "dw_late"} <= names
    assert not plan.staging.keys() & {("mi", "late"), ("dw", "late")}
    mart = (project / "models/marts/mi_later.sql").read_text()
    assert "ref('mi_late')" in mart and "dw_late" not in mart


APPEND_READ_APPEND = """\
proc sql;
    create table work.p1 as select trip_id, route_id from ods.north;
quit;
proc append base=mi.t data=work.p1;
run;
proc sql;
    create table mi.cnt as select count(*) as n from mi.t;
quit;
proc sql;
    create table work.p2 as select trip_id, route_id from ods.south;
quit;
proc append base=mi.t data=work.p2;
run;
"""
OTHER_APPENDS = """\
proc sql;
    create table work.p3 as select trip_id, route_id from ods.north;
quit;
proc append base=mi.t data=work.p3;
run;
"""
CREATE_APPEND_READ = """\
proc sql;
    create table mi.t as select trip_id, route_id from ods.north;
    create table work.p1 as select trip_id, route_id from ods.south;
quit;
proc append base=mi.t data=work.p1;
run;
proc sql;
    create table mi.cnt as select count(*) as n from mi.t;
quit;
"""


def test_a_read_between_two_appends_while_another_program_writes_is_a_stub(
    tmp_path,
):
    plan, built = load(
        {"a.sas": APPEND_READ_APPEND, "b.sas": OTHER_APPENDS}, tmp_path
    )
    assert "cnt" in [plan.names[s] for s in plan.stubs]
    text = built.file("models/stubs/cnt.sql")
    assert "b.sas, lines" in text
    assert "has not made it" in text
    assert "does not say which version it reads" in text


def test_a_read_after_the_own_program_made_the_table_is_settled(tmp_path):
    plan, _ = load(
        {"a.sas": CREATE_APPEND_READ, "b.sas": OTHER_APPENDS}, tmp_path
    )
    assert [n for n in plan.notes if n.kind == "read"] == []
    assert "cnt" not in [plan.names[s] for s in plan.stubs]


def test_a_reader_of_a_table_only_appended_to_is_flagged(tmp_path):
    reader = "proc sql;\n create table mi.cnt as select count(*) as n "
    reader += "from mi.t;\nquit;\n"
    _, built = load({"a.sas": OTHER_APPENDS, "b.sas": reader}, tmp_path)
    report = built.file("report.md")
    flags = report.split("## Flags")[1].split("\n## ")[0]
    assert "mi.cnt" in flags and "only the added rows" in flags
    same = load(
        {"a.sas": OTHER_APPENDS + reader},
        (tmp_path / "same").mkdir() or tmp_path / "same",
    )[1]
    assert "only the added rows" in same.file("report.md").split("## Flags")[1]


BUS_A = """\
proc sql;
    create table mi.fares as select trip_id, route_id from ods.north;
quit;
"""
BUS_B = """\
proc sql;
    create table mi.fares as select trip_id, route_id from ods.south;
quit;
"""
BUS_READER = """\
proc sql;
    create table work.busy as select trip_id from mi.fares;
    create table mi.fare_count as select count(*) as n from work.busy;
quit;
"""
BUS_SAME_PROGRAM = (
    BUS_A
    + """\
proc sql;
    create table mi.fare_total as select count(*) as n from mi.fares;
quit;
"""
)
READERS = {
    "another program": {"a.sas": BUS_A, "b.sas": BUS_B, "c.sas": BUS_READER},
    "a writer's own program": {"a.sas": BUS_SAME_PROGRAM, "b.sas": BUS_B},
}


@pytest.fixture(params=READERS)
def stubbed_reader(request, tmp_path):
    return plan_of(READERS[request.param], tmp_path)[0]


def test_a_reader_of_a_stubbed_table_never_folds_a_writer_in(stubbed_reader):
    plan = stubbed_reader
    assert [plan.names[s] for s in plan.stubs] == ["fares"]
    for model in plan.models:
        assert not any(
            "earlier_fares" in c.name or "fares" == c.name for c in model.ctes
        )


def test_every_statement_is_in_one_bucket_only(stubbed_reader):
    from sas_lineage.dbt_project.parts.report import counts

    plan = stubbed_reader
    n = counts(plan)
    assert n["in_steps"] + n["in_stubs"] + n["left"] == n["statements"]


def test_every_statement_in_a_loop_between_programs_is_in_one_bucket(looped):
    from sas_lineage.dbt_project.parts.report import counts

    n = counts(looped[0])
    assert n["in_stubs"] > 0
    assert n["in_steps"] + n["in_stubs"] + n["left"] == n["statements"]
    assert n["in_steps"] > 0
    assert n["left"] == 0
    assert n["steps"] == 2


OWN_EARLIER = {
    "a.sas": """\
proc sql;
    create table mi.fares as select trip_id, route_id from ods.north;
    create table mi.fares as
        select trip_id, route_id from mi.fares where trip_id > 1;
quit;
""",
    "b.sas": BUS_B,
}


def test_a_stub_never_reads_the_earlier_version_of_the_table_it_replaces(
    tmp_path,
):
    plan = plan_of(OWN_EARLIER, tmp_path)[0]
    (stub,) = plan.stubs
    assert [r.label for r in stub.inputs] == ["ods.south", "ods.north"]
    for read in stub.inputs:
        assert read.writer is None


def test_a_writer_that_reads_its_own_table_is_still_one_stub(tmp_path):
    plan = plan_of({**OWN_EARLIER, "c.sas": BUS_READER}, tmp_path)[0]
    (stub,) = plan.stubs
    assert plan.names[stub] == "fares"
    assert "fares" not in {m.name for m in plan.models}
    assert {r.label for r in stub.inputs} == {"ods.north", "ods.south"}
    assert all(r.writer is None for r in stub.inputs)


def test_a_chain_of_earlier_versions_is_followed_to_what_it_read(tmp_path):
    chain = """\
proc sql;
    create table mi.fares as select trip_id, route_id from ods.north;
    create table mi.fares as
        select trip_id, route_id from mi.fares where trip_id > 1;
    create table mi.fares as
        select trip_id, route_id from mi.fares where trip_id > 2;
quit;
"""
    plan = plan_of({"a.sas": chain, "b.sas": BUS_B}, tmp_path)[0]
    (stub,) = plan.stubs
    assert {r.label for r in stub.inputs} == {"ods.north", "ods.south"}


def test_a_rewrite_in_another_program_reads_a_source_not_the_stub(tmp_path):
    again = """\
proc sql;
    create table mi.fares as
        select trip_id, route_id from mi.fares where trip_id > 2;
quit;
"""
    plan = plan_of({"a.sas": BUS_A, "b.sas": again}, tmp_path)[0]
    (stub,) = plan.stubs
    assert {r.label for r in stub.inputs} == {"ods.north", "mi.fares"}
    assert all(r.writer is None for r in stub.inputs)


def test_the_models_come_in_step_order(tmp_path):
    plan = plan_of(
        {"a.sas": BUS_A + BUS_READER, "z.sas": BUS_SAME_PROGRAM}, tmp_path
    )[0]
    order = [s for s in plan.steps if plan.fates[s].kind is Kind.TARGET]
    assert [m.name for m in plan.models] == [plan.names[s] for s in order]
