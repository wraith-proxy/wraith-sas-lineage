"""Fixes from a model review of the PROC SQL change and set readers."""

from .conftest import run_sas_dbt

SPARE = [
    {"bus_id": 5, "depot": "West", "seats": 30},
    {"bus_id": 6, "depot": "North", "seats": None},
]
OTHER = [{"seats": 7}, {"seats": 9}]


def _stubs(project) -> str:
    return "".join(
        s.read_text() for s in (project / "models/stubs").glob("*.sql")
    )


def _make(tmp_path, program):
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    return project


def test_a_read_after_a_delete_of_an_unmade_table_is_a_stub(tmp_path):
    project = _make(
        tmp_path,
        "proc sql;\n    delete from work.t;\n"
        "    create table mi.out as select * from work.t;\nquit;\n",
    )
    text = (project / "models/stubs/out.sql").read_text()
    assert "Stub:" in text and "emptied" in text
    assert not (project / "models/marts/out.sql").exists()


def test_char_with_no_length_is_eight_wide_and_cut_only_beyond_it(
    build_programs,
):
    built = build_programs(
        {
            "p.sas": (
                "proc sql;\n    create table work.c (code char, n num);\n"
                "    insert into work.c values ('ABC', 1)\n"
                "        values ('ABCDEFGHIJ', 2);\n"
                "    create table mi.out as select * from work.c;\nquit;\n"
            )
        },
        {"ods.spare": SPARE},
    )
    assert built.build.returncode == 0, built.build.stdout
    got = sorted((r["code"], r["n"]) for r in built.rows("out"))
    assert got == [("ABC", 1), ("ABCDEFGH", 2)]
    assert "when it is longer" in built.file("models/marts/out.sql")


def test_a_column_added_by_alter_is_cut_by_a_later_insert(build_programs):
    built = build_programs(
        {
            "p.sas": (
                "proc sql;\n    create table work.c (n num);\n"
                "    alter table work.c add code char(2);\n"
                "    insert into work.c values (1, 'ABCD');\n"
                "    create table mi.out as select * from work.c;\nquit;\n"
            )
        },
        {"ods.spare": SPARE},
    )
    assert built.build.returncode == 0, built.build.stdout
    assert [(r["n"], r["code"]) for r in built.rows("out")] == [(1, "AB")]


def test_a_number_into_an_added_text_column_is_a_stub(tmp_path):
    project = _make(
        tmp_path,
        "proc sql;\n    create table work.c (n num);\n"
        "    alter table work.c add code char(2);\n"
        "    insert into work.c values (1, 7);\n"
        "    create table mi.out as select * from work.c;\nquit;\n",
    )
    assert "mismatch" in _stubs(project)


def test_length_on_an_unnamed_expression_is_a_stub(tmp_path):
    project = _make(
        tmp_path,
        "proc sql;\n    create table mi.out as\n"
        "    select upcase(depot) length=3 from ods.spare;\nquit;\n",
    )
    assert "no name to keep" in _stubs(project)


def test_length_on_a_bare_name_after_select_is_valid_sql(build_programs):
    built = build_programs(
        {
            "p.sas": (
                "proc sql;\n    create table mi.out as\n"
                "    select depot length=3 from ods.spare;\nquit;\n"
            )
        },
        {"ods.spare": SPARE},
    )
    assert built.build.returncode == 0, built.build.stdout
    assert len(built.rows("out")) == 2
    assert "so it is not cut" in built.file("models/marts/out.sql")


def test_an_unnamed_first_column_of_a_set_operator_is_a_stub(tmp_path):
    project = _make(
        tmp_path,
        "proc sql;\n    create table mi.out as\n"
        "    select bus_id + 1 from ods.spare\n"
        "    union select seats from ods.other;\nquit;\n",
    )
    assert "no name" in _stubs(project)
    assert "quote_name('')" not in "".join(
        f.read_text() for f in (project / "models").rglob("*.sql")
    )


def test_a_set_operator_after_an_outer_join_is_found(build_programs):
    built = build_programs(
        {
            "p.sas": (
                "proc sql;\n    create table mi.out as\n"
                "    select a.bus_id from ods.spare a\n"
                "    left outer join ods.spare b on a.bus_id = b.bus_id\n"
                "    union select seats from ods.other;\nquit;\n"
            )
        },
        {"ods.spare": SPARE, "ods.other": OTHER},
    )
    assert built.build.returncode == 0, built.build.stdout
    assert sorted(r["bus_id"] for r in built.rows("out")) == [5, 6, 7, 9]


def test_the_translated_count_leaves_out_a_skipped_older_version(tmp_path):
    project = _make(
        tmp_path,
        "data mi.a;\n    set ods.spare;\nrun;\n"
        "data mi.a;\n    set ods.other;\nrun;\n",
    )
    report = (project / "report.md").read_text()
    assert "Statements: 6: 3 translated, 0 in Stubs, 3 not translated" in (
        report
    )
    assert "Steps skipped: 1" in report
