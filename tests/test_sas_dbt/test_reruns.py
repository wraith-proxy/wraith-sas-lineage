"""A rerun never loses someone's work: files are replaced only when they
are still as `sas-dbt` wrote them."""

import json
import os
import re

import pytest

from sas_lineage.dbt_project import rerun

from .conftest import run_sas_dbt

LATE = "marts/late.sql"
RECORD = "sas_dbt_record.json"


def program(limit: int = 5, extra: str = "") -> dict[str, str]:
    return {
        "daily.sas": (
            "libname ods '/data/ods';\n"
            "proc sql;\n"
            "    create table mi.late as select trip_id from ods.trip\n"
            f"    where delay > {limit};\n"
            "quit;\n"
            "proc survey data=ods.trip out=mi.sv;\n"
            "run;\n" + extra
        )
    }


def run(tmp_path, programs=None):
    result, project = run_sas_dbt(programs or program(), tmp_path)
    assert result.exit_code == 0, result.output
    return project, result


def tree(project) -> dict[str, bytes]:
    return {
        p.relative_to(project).as_posix(): p.read_bytes()
        for p in sorted(project.rglob("*"))
        if p.is_file()
    }


def report(project) -> str:
    return (project / "report.md").read_text()


def models(project, path: str):
    return project / "models" / path


def test_a_rerun_with_no_edits_gives_the_same_project(tmp_path):
    project, _ = run(tmp_path)
    before = tree(project)
    _, result = run(tmp_path)
    assert tree(project) == before
    assert "edited, kept" not in result.output


def test_the_record_is_small_readable_and_has_no_dates(tmp_path):
    project, _ = run(tmp_path)
    text = (project / RECORD).read_text()
    record = json.loads(text)
    assert record["version"] == 1
    assert set(record["files"]) >= {
        "models/marts/late.sql",
        "models/stubs/sv.sql",
        "dbt_project.yml",
    }
    assert "report.md" not in record["files"]
    assert RECORD not in record["files"]
    assert text.count("\n") < 60
    assert list(record["files"]) == sorted(record["files"])


def test_an_edited_model_survives_and_is_listed(tmp_path):
    project, _ = run(tmp_path)
    mine = models(project, LATE)
    mine.write_text(mine.read_text() + "-- settled by hand\n")
    _, result = run(tmp_path)
    assert mine.read_text().endswith("-- settled by hand\n")
    assert "models/marts/late.sql" in report(project)
    assert "edited" in report(project)
    assert "models/marts/late.sql" in result.output


def test_an_unedited_model_follows_the_sas(tmp_path):
    project, _ = run(tmp_path)
    run(tmp_path, program(limit=9))
    assert "> 9" in models(project, LATE).read_text()
    assert "left alone" not in report(project)


def test_an_edited_model_whose_sas_changed_says_so_every_run(tmp_path):
    project, _ = run(tmp_path)
    mine = models(project, LATE)
    mine.write_text(mine.read_text() + "-- mine\n")
    run(tmp_path, program(limit=9))
    for _ in range(2):
        text = report(project)
        assert "SAS behind" in text
        assert "late" in text and "daily.sas, lines 2 to 5" in text
        assert "delete the file and run" in text
        run(tmp_path, program(limit=9))
    assert "> 9" not in mine.read_text()
    mine.unlink()
    run(tmp_path, program(limit=9))
    assert "> 9" in mine.read_text()
    assert "SAS behind" not in report(project)


def test_a_filled_seed_or_settled_stub_survives(tmp_path):
    project, _ = run(tmp_path)
    stub = models(project, "stubs/sv.sql")
    stub.write_text("select 1 as trip_id\n")
    run(tmp_path)
    assert stub.read_text() == "select 1 as trip_id\n"
    assert "models/stubs/sv.sql" in report(project)


def test_a_first_run_into_a_folder_holding_other_files_overwrites_none(
    tmp_path,
):
    project = tmp_path / "project"
    (project / "models" / "marts").mkdir(parents=True)
    (project / "README.md").write_text("our team notes\n")
    (project / "models" / "marts" / "late.sql").write_text("select 1\n")
    run(tmp_path)
    assert (project / "README.md").read_text() == "our team notes\n"
    assert models(project, LATE).read_text() == "select 1\n"
    text = report(project)
    assert "README.md" in text and "models/marts/late.sql" in text
    assert "would have written" in text
    assert "ods" in text
    assert (
        "README.md" not in json.loads((project / RECORD).read_text())["files"]
    )


def test_a_foreign_file_equal_to_ours_is_adopted(tmp_path):
    project, _ = run(tmp_path)
    (project / RECORD).unlink()
    run(tmp_path)
    assert "models/marts/late.sql" not in report(project)
    assert "models/marts/late.sql" in (project / RECORD).read_text()


def test_line_endings_changed_by_git_do_not_count_as_an_edit(tmp_path):
    project, _ = run(tmp_path)
    mine = models(project, LATE)
    mine.write_bytes(mine.read_bytes().replace(b"\n", b"\r\n"))
    run(tmp_path, program(limit=9))
    assert "> 9" in mine.read_text()


@pytest.mark.parametrize("damage", ["missing", "broken", "later", "shape"])
def test_without_a_usable_record_every_differing_file_is_the_persons(
    tmp_path, damage
):
    project, _ = run(tmp_path)
    mine = models(project, LATE)
    mine.write_text("select 1 as trip_id\n")
    record = project / RECORD
    if damage == "missing":
        record.unlink()
    elif damage == "broken":
        record.write_text("{not json")
    elif damage == "later":
        record.write_text('{"version": 99, "files": {"a": "b"}}')
    else:
        record.write_text('{"version": 1, "files": ["x"]}')
    run(tmp_path, program(limit=9))
    assert mine.read_text() == "select 1 as trip_id\n"
    assert json.loads(record.read_text())["version"] == 1
    if damage != "missing":
        assert "record" in report(project)


def test_a_file_no_longer_needed_is_removed_only_if_unchanged(tmp_path):
    project, _ = run(tmp_path)
    stub = models(project, "stubs/sv.sql")
    assert stub.exists()
    run(
        tmp_path, {"daily.sas": program()["daily.sas"].split("proc survey")[0]}
    )
    assert not stub.exists()
    assert "left from an earlier run" not in report(project)


def test_an_edited_file_no_longer_needed_stays_and_is_listed(tmp_path):
    project, result = run(tmp_path)
    stub = models(project, "stubs/sv.sql")
    stub.write_text("select 1 as trip_id\n")
    gone = {"daily.sas": program()["daily.sas"].split("proc survey")[0]}
    _, result = run(tmp_path, gone)
    assert stub.read_text() == "select 1 as trip_id\n"
    assert "models/stubs/sv.sql" in report(project)
    assert "no longer needed" in report(project)
    assert "models/stubs/sv.sql" in result.output


def test_an_empty_folder_is_removed_only_if_we_made_it(tmp_path):
    project = tmp_path / "project"
    (project / "models" / "stubs").mkdir(parents=True)
    run(tmp_path)
    run(
        tmp_path, {"daily.sas": program()["daily.sas"].split("proc survey")[0]}
    )
    assert not (project / "models" / "stubs" / "sv.sql").exists()
    run(tmp_path, {"daily.sas": "/* nothing */\n"})
    assert not (project / "models" / "marts").exists()
    assert (project / "models").is_dir()
    assert (project / "models" / "stubs").is_dir()


def test_what_is_not_ours_is_never_touched(tmp_path):
    project, _ = run(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("keep\n")
    for name in ["sas_check/input/x.csv", "target/x", "logs/dbt.log"]:
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("keep\n")
    record = json.loads((project / RECORD).read_text())
    keep = {
        "../outside.txt": "0" * 64,
        "sas_check/input/x.csv": "1" * 64,
        "target/x": "2" * 64,
        "logs/dbt.log": "3" * 64,
    }
    record["files"].update(keep)
    (project / RECORD).write_text(json.dumps(record))
    os.symlink(outside, project / "link.txt")
    record["files"]["link.txt"] = "4" * 64
    (project / RECORD).write_text(json.dumps(record))
    run(tmp_path, {"daily.sas": "/* nothing */\n"})
    assert outside.read_text() == "keep\n"
    assert (project / "link.txt").is_symlink()
    for name in ["sas_check/input/x.csv", "target/x", "logs/dbt.log"]:
        assert (project / name).read_text() == "keep\n"


def test_a_symlink_where_we_would_write_is_left_alone(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep\n")
    os.symlink(outside, project / "README.md")
    run(tmp_path)
    assert outside.read_text() == "keep\n"
    assert (project / "README.md").is_symlink()


def test_a_person_model_at_another_path_replaces_our_stub(tmp_path):
    project, _ = run(tmp_path)
    ours = models(project, "stubs/sv.sql")
    theirs = models(project, "marts/sv.sql")
    theirs.write_text("select 1 as trip_id\n")
    run(tmp_path)
    assert theirs.read_text() == "select 1 as trip_id\n"
    assert not ours.exists()
    text = report(project)
    assert "models/stubs/sv.sql" in text and "models/marts/sv.sql" in text
    assert "same name" in text


def test_a_person_model_blocks_ours_on_the_first_run(tmp_path):
    project = tmp_path / "project"
    (project / "models" / "marts").mkdir(parents=True)
    (project / "models" / "marts" / "sv.sql").write_text("select 1\n")
    run(tmp_path)
    assert not models(project, "stubs/sv.sql").exists()
    assert "same name" in report(project)


def test_an_edited_stub_blocks_the_mart_that_replaces_it(tmp_path):
    project, _ = run(tmp_path)
    stub = models(project, "stubs/sv.sql")
    stub.write_text("select 1 as trip_id\n")
    mart = (
        "proc sql;\n create table mi.sv as select trip_id from ods.trip;\n"
        "quit;\n"
    )
    run(
        tmp_path,
        {"daily.sas": program()["daily.sas"].split("proc survey")[0] + mart},
    )
    assert stub.read_text() == "select 1 as trip_id\n"
    assert not models(project, "marts/sv.sql").exists()
    assert "same name" in report(project)


def test_an_edited_yml_is_left_alone_and_what_would_change_is_listed(
    tmp_path,
):
    project, _ = run(tmp_path)
    yml = models(project, "marts/_marts__models.yml")
    yml.write_text(yml.read_text() + "# reviewed\n")
    run(
        tmp_path,
        program(
            extra="proc sql;\n create table mi.more as "
            "select trip_id from ods.trip;\nquit;\n"
        ),
    )
    assert yml.read_text().endswith("# reviewed\n")
    assert "more" not in yml.read_text()
    text = report(project)
    assert "_marts__models.yml" in text
    assert "+" in text and "more" in text


def test_a_run_that_stops_half_way_does_not_call_our_files_edited(
    tmp_path, monkeypatch
):
    project, _ = run(tmp_path)
    real = rerun.put
    calls = []

    def dying(path, data):
        calls.append(path)
        if len(calls) == 3:
            raise OSError("disk gone")
        real(path, data)

    monkeypatch.setattr(rerun, "put", dying)
    result, _ = run_sas_dbt(program(limit=9), tmp_path)
    assert result.exit_code != 0
    monkeypatch.setattr(rerun, "put", real)
    run(tmp_path, program(limit=9))
    assert "> 9" in models(project, LATE).read_text()
    text = report(project)
    assert "edited" not in text and "SAS behind" not in text


def test_the_output_is_the_same_for_the_same_input(tmp_path):
    one, _ = run(tmp_path / "a")
    two, _ = run(tmp_path / "b")
    assert (one / RECORD).read_text() == (two / RECORD).read_text()
    assert report(one) == report(two)


def test_the_summary_counts_files_wrote_kept_and_removed(tmp_path):
    project, first = run(tmp_path)
    assert "1 models in the project" in first.output
    wrote = int(re.search(r"wrote (\d+) files", first.output).group(1))
    assert wrote == len(json.loads((project / RECORD).read_text())["files"])
    _, again = run(tmp_path)
    assert "wrote 0 files, kept 0, removed 0" in again.output
    mine = models(project, LATE)
    mine.write_text(mine.read_text() + "-- mine\n")
    _, edited = run(tmp_path)
    assert "wrote 0 files, kept 1, removed 0" in edited.output
    assert "1 models in the project" in edited.output


def test_a_report_of_a_person_is_not_overwritten(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "report.md").write_text("# quarterly report\n")
    _, result = run(tmp_path)
    assert (project / "report.md").read_text() == "# quarterly report\n"
    assert (
        (project / "sas_dbt_report.md")
        .read_text()
        .startswith("# sas-dbt report")
    )
    assert "sas_dbt_report.md" in result.output
    _, again = run(tmp_path)
    assert (project / "report.md").read_text() == "# quarterly report\n"
    assert "every run" in (project / "README.md").read_text()


def test_our_own_report_is_rewritten_every_run(tmp_path):
    project, _ = run(tmp_path)
    run(tmp_path, program(limit=9))
    assert not (project / "sas_dbt_report.md").exists()
    assert "Programs: 1" in report(project)


def test_a_folder_called_report_md_gives_the_other_name(tmp_path):
    project = tmp_path / "project"
    (project / "report.md").mkdir(parents=True)
    run(tmp_path)
    assert (project / "sas_dbt_report.md").is_file()


def test_a_file_where_we_need_a_folder_is_listed_and_the_rest_written(
    tmp_path,
):
    project = tmp_path / "project"
    project.mkdir()
    (project / "macros").write_text("mine\n")
    (project / "models").mkdir()
    (project / "models" / "marts").write_text("mine\n")
    (project / "README.md").mkdir()
    run(tmp_path)
    assert (project / "macros").read_text() == "mine\n"
    assert (project / "dbt_project.yml").exists()
    assert (project / "models/stubs/sv.sql").exists()
    text = report(project)
    assert "macros/quote_name.sql" in text
    assert "models/marts/late.sql" in text
    assert "README.md" in text


def test_edited_files_say_how_to_take_the_new_version(tmp_path):
    project, _ = run(tmp_path)
    mine = models(project, LATE)
    mine.write_text(mine.read_text() + "-- mine\n")
    run(tmp_path)
    section = report(project).split("## Files you edited, left alone")[1]
    assert "delete the file and run sas-dbt again" in section


def test_a_record_of_a_later_version_is_kept_beside_the_new_one(tmp_path):
    project, _ = run(tmp_path)
    later = '{"version": 99, "files": {"a": "b"}}'
    (project / RECORD).write_text(later)
    run(tmp_path)
    assert (project / "sas_dbt_record.old.json").read_text() == later
    assert json.loads((project / RECORD).read_text())["version"] == 1
    assert "sas_dbt_record.old.json" in report(project)


def test_a_seed_a_person_filled_survives_and_is_listed(tmp_path):
    output = tmp_path / "out"
    seed = {"seeds/sas_formats.csv": "format,value,label\n"}
    rerun.settle(output, seed)
    (output / "seeds/sas_formats.csv").write_text(
        "format,value,label\nA,1,x\n"
    )
    settled = rerun.settle(
        output, {"seeds/sas_formats.csv": "format,value,label\nB,2,y\n"}
    )
    assert (output / "seeds/sas_formats.csv").read_text().endswith("A,1,x\n")
    assert [k.path for k in settled.edited] == ["seeds/sas_formats.csv"]


def test_a_file_edited_after_an_interrupted_run_is_kept(tmp_path):
    project, _ = run(tmp_path)
    path = "models/marts/late.sql"
    record = json.loads((project / RECORD).read_text())
    record["pending"] = {path: record["files"].pop(path)}
    (project / RECORD).write_text(json.dumps(record))
    mine = project / path
    mine.write_text(mine.read_text() + "-- settled by hand\n")
    _, result = run(tmp_path)
    assert mine.read_text().endswith("-- settled by hand\n")
    assert path in json.loads((project / RECORD).read_text())["files"]
