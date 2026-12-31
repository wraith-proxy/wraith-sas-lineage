"""The shapes later tickets add to: a reader, and a part of the project."""

import textwrap

import yaml

from sas_lineage.dbt_project import parts
from sas_lineage.translator import readers
from sas_lineage.translator.program import read_program

from .conftest import run_sas_dbt


def test_a_new_reader_file_is_found_without_editing_anything(
    tmp_path, monkeypatch
):
    (tmp_path / "data_step.py").write_text(
        textwrap.dedent(
            """\
            import sqlglot

            from sas_lineage.translator.steps import Result


            def read(block, ctx):
                if block.kind != "data":
                    return None
                tree = sqlglot.parse_one("select a from ods.trip")
                target = sqlglot.exp.to_table("mi.copy")
                step = ctx.make_step(target, tree, block.statements)
                return Result(steps=[step])
            """
        )
    )
    monkeypatch.setattr(
        readers, "__path__", [*readers.__path__, str(tmp_path)]
    )

    program = read_program("a.sas", "data mi.copy; set ods.trip; run;")

    assert [s.output.name for s in program.steps] == ["copy"]
    assert program.untranslated == []


def test_a_new_part_adds_files_and_extends_files_another_part_wrote(
    tmp_path, monkeypatch
):
    folder = tmp_path / "parts"
    folder.mkdir()
    (folder / "vars.py").write_text(
        textwrap.dedent(
            """\
            def files(plan):
                return {
                    "dbt_project.yml": "vars:\\n  month: '202611'\\n",
                    "NOTES.md": "notes\\n",
                }
            """
        )
    )
    monkeypatch.setattr(parts, "__path__", [*parts.__path__, str(folder)])

    result, project = run_sas_dbt({"a.sas": "libname x 'y';"}, tmp_path)

    assert result.exit_code == 0, result.output
    settings = yaml.safe_load((project / "dbt_project.yml").read_text())
    assert settings["vars"] == {"month": "202611"}
    assert settings["profile"] == project.name
    assert (project / "NOTES.md").read_text() == "notes\n"
