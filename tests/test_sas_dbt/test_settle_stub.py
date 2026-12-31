"""The settle-stub skill: what it tells a person or an agent to write is
tested by writing exactly that into a generated project and building it."""

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main

from .conftest import dbt_build, run_sas_dbt, write_inputs

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".agents" / "skills" / "settle-stub"
SKILL_MD = SKILL / "SKILL.md"
NAME = "survey_out"

PROGRAM = """\
proc survey data=ods.trip out=mi.survey_out;
run;
proc sql;
    create table mi.needs_survey as select * from mi.survey_out;
    create table mi.good as select route_id from ods.route;
quit;
"""
TRIPS = [{"trip_id": 1}, {"trip_id": 2}]
ROUTES = [{"route_id": "R1"}]
MODEL_SQL = "select trip_id from {{ ref('stg_ods__trips') }}"


def skill_text() -> str:
    return "\n".join(
        p.read_text() for p in sorted(SKILL.rglob("*")) if p.is_file()
    )


def block(language: str, containing: str) -> str:
    """The fenced block of SKILL.md in `language` that holds `containing`."""
    found = re.findall(
        rf"```{language}\n(.*?)```", SKILL_MD.read_text(), re.DOTALL
    )
    hits = [b for b in found if containing in b]
    assert len(hits) == 1, (language, containing, len(hits))
    return hits[0]


def fill(template: str, **values: str) -> str:
    for key, value in values.items():
        template = template.replace(f"<{key}>", value)
    assert not re.search(r"<[a-z_ ]+>", template), template
    return template


def model_text(project: Path) -> str:
    return (project / f"models/marts/{NAME}.sql").read_text()


def settle(project: Path) -> None:
    """Do what the skill says to do with an unproven model."""
    view = fill(
        block("sql", "trim_text_columns"),
        library="ods",
        table="trip",
    )
    path = project / "models/staging/ods/stg_ods__trips.sql"
    assert not path.exists()
    path.write_text(view)
    stub = project / f"models/stubs/{NAME}.sql"
    header = "\n".join(
        line for line in stub.read_text().splitlines() if line.startswith("--")
    )
    model = fill(
        block("sql", "allow_unproven"),
        name=NAME,
        header=header,
        sql=MODEL_SQL,
    )
    (project / f"models/marts/{NAME}.sql").write_text(model)
    properties = fill(block("yaml", "matches_sas"), name=NAME)
    (project / f"models/marts/_{NAME}__settled.yml").write_text(properties)
    stub.unlink()
    (project / f"models/stubs/{NAME}.yml").unlink()
    (project / "case_files").mkdir()
    (project / f"case_files/{NAME}.md").write_text("# case file\n")
    (project / "before.txt").write_text(
        model_text(project) + "\n====\n" + view
    )


def rerun(work: Path, project: Path, **programs: str) -> None:
    for name, text in programs.items():
        (work / "code" / name).write_text(text)
    again = CliRunner().invoke(
        main, ["--code-dir", str(work / "code"), "--output", str(project)]
    )
    assert again.exit_code == 0, again.output


def models_named(project: Path, name: str) -> list[Path]:
    return sorted((project / "models").rglob(f"{name}.sql"))


LATER = """\
proc sql;
    create table mi.later as select trip_id from ods.trip;
quit;
"""
THIRD = """\
proc survey data=ods.route out=mi.survey_two;
run;
"""


@pytest.fixture(scope="module")
def first_run(tmp_path_factory):
    work = tmp_path_factory.mktemp("first")
    result, project = run_sas_dbt({"a.sas": PROGRAM}, work)
    assert result.exit_code == 0, result.output
    return work, project


@pytest.fixture(scope="module")
def settled(tmp_path_factory):
    """A project whose only Stub is settled, then a model that reads the
    same table is added and `sas-dbt` run again."""
    work = tmp_path_factory.mktemp("settle")
    result, project = run_sas_dbt({"a.sas": PROGRAM}, work)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": TRIPS, "ods.route": ROUTES})
    settle(project)
    rerun(work, project, **{"b.sas": LATER})
    return project


@pytest.fixture(scope="module")
def grown(tmp_path_factory):
    """One Stub settled, then a third Stub and a new model written."""
    work = tmp_path_factory.mktemp("grown")
    result, project = run_sas_dbt({"a.sas": PROGRAM}, work)
    assert result.exit_code == 0, result.output
    settle(project)
    rerun(work, project, **{"c.sas": THIRD + LATER})
    return project


def test_a_table_only_a_stub_reads_is_a_source_with_no_view(first_run):
    work, project = first_run
    sources = (project / "models/staging/ods/_ods__sources.yml").read_text()
    assert "name: trip" in sources
    assert not list((project / "models/staging").rglob("stg_ods__trips.sql"))
    report = (project / "report.md").read_text()
    assert "ods.trip" in report.split("Sources to load")[-1]


def test_a_normal_build_refuses_the_unproven_model_and_builds_the_rest(
    settled,
):
    done = dbt_build(settled)
    out = done.stdout
    assert done.returncode != 0
    assert "Unproven:" in out
    assert re.search(r"SKIP relation main\.needs_survey\b", out), out
    assert re.search(r"OK created sql table model main\.good\b", out), out


def test_with_the_variable_set_everything_builds(settled):
    done = dbt_build(settled, "--vars", "allow_unproven: true")
    assert done.returncode == 0, done.stdout
    assert re.search(
        r"OK created sql table model main\.needs_survey\b", done.stdout
    )


def test_a_rerun_leaves_the_settled_model_alone_and_adds_no_second_one(
    settled,
):
    mart = settled / f"models/marts/{NAME}.sql"
    view = (settled / "models/staging/ods/stg_ods__trips.sql").read_text()
    before = model_text(settled) + "\n====\n" + view
    assert before == (settled / "before.txt").read_text()
    assert not (settled / f"models/stubs/{NAME}.sql").exists()
    assert not (settled / f"models/stubs/{NAME}.yml").exists()
    assert models_named(settled, NAME) == [mart]


def test_the_model_keeps_the_sas_the_tag_the_link_and_the_state(settled):
    text = (settled / f"models/marts/{NAME}.sql").read_text()
    assert "tags=['ai_written']" in text
    assert f"case_files/{NAME}.md" in text
    assert "'state': 'unproven'" in text
    assert "-- proc survey data=ods.trip out=mi.survey_out;" in text


def test_the_front_matter_uses_only_fields_both_tools_read():
    text = SKILL_MD.read_text()
    front = yaml.safe_load(text.split("---")[1])
    assert set(front) <= {"name", "description"}
    assert front["name"] == SKILL.name == "settle-stub"
    assert re.fullmatch(r"[a-z0-9-]{1,64}", front["name"])
    assert 0 < len(front["description"]) <= 1024


def test_the_skill_names_no_model_agent_type_or_one_tools_feature():
    text = skill_text().lower()
    for word in [
        "claude",
        "sonnet",
        "opus",
        "haiku",
        "fable",
        "gpt",
        "gemini",
        "copilot",
        "anthropic",
        "openai",
        "subagent_type",
        "explore agent",
    ]:
        assert word not in text, word


def test_every_file_and_path_the_skill_names_exists(settled, first_run):
    text = skill_text()
    named = set(re.findall(r"`([A-Za-z0-9_./<>-]+)`", text))
    named |= set(re.findall(r"\]\(([^)#]+)\)", text))
    paths = {
        n
        for n in named
        if ("/" in n or n.endswith((".md", ".sql", ".yml")))
        and not n.startswith((".", "<"))
    }
    assert {
        "translator.md",
        "challenger.md",
        "sas_check/expected/<name>.csv",
    } <= paths
    readme = (settled / "README.md").read_text()
    for path in sorted(paths):
        where = (
            path.replace("<name>", NAME)
            .replace("<library>", "ods")
            .replace("<table>", "trip")
        )
        assert (
            (SKILL / where).exists()
            or (settled / where).exists()
            or (first_run[1] / where).exists()
            or (settled / where).parent.exists()
            or path.split("<")[0].rstrip("/") in readme
            or path.startswith("case_files/")
        ), path


def test_the_skills_are_tracked_and_claude_is_ignored():
    def ignored(path: str) -> bool:
        return (
            subprocess.run(
                ["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT
            ).returncode
            == 0
        )

    assert not ignored(".agents/skills/settle-stub/SKILL.md")
    assert not ignored(".agents/skills/settle-stub/translator.md")
    assert not ignored(".agents/skills/settle-gap/SKILL.md")
    assert ignored(".claude/skills/other/SKILL.md")
    # The local link that lets Claude Code find a skill.
    assert ignored(".claude/skills/settle-gap")
    assert ignored(".claude/settings.local.json")
    assert ignored(".claude/knowledge/notes.md")


def test_a_view_sas_dbt_wants_later_is_left_as_the_skill_wrote_it(settled):
    models = (settled / "models/staging/ods/_ods__models.yml").read_text()
    assert "stg_ods__trips" in models
    assert (settled / "models/marts/later.sql").exists()


def test_after_settling_one_a_new_stub_and_model_are_all_described(grown):
    assert (grown / "models/stubs/survey_two.yml").exists()
    assert not (grown / f"models/stubs/{NAME}.yml").exists()
    done = dbt_build(grown, command=("parse",))
    assert done.returncode == 0, done.stdout
    manifest = json.loads((grown / "target/manifest.json").read_text())
    models = {
        n["name"]: n["description"]
        for n in manifest["nodes"].values()
        if n["resource_type"] == "model"
    }
    assert {"survey_out", "survey_two", "later"} <= set(models)
    assert not [name for name, text in models.items() if not text], models


def test_undoing_a_settled_model_brings_the_stub_back_and_dbt_parses(
    tmp_path,
):
    result, project = run_sas_dbt({"a.sas": PROGRAM}, tmp_path)
    assert result.exit_code == 0, result.output
    settle(project)
    (project / f"models/marts/{NAME}.sql").unlink()
    (project / f"models/marts/_{NAME}__settled.yml").unlink()
    rerun(tmp_path, project)
    assert (project / f"models/stubs/{NAME}.sql").exists()
    assert (project / f"models/stubs/{NAME}.yml").exists()
    done = dbt_build(project, "--no-partial-parse", command=("parse",))
    assert done.returncode == 0, done.stdout


def traps_in_template() -> list[str]:
    text = (SKILL / "case-file-template.md").read_text()
    section = text.split("## Trap checklist")[1].split("\n## ")[0]
    return [
        norm(line[2:])
        for line in section.splitlines()
        if line.startswith("- ")
    ]


def norm(text: str) -> str:
    return re.sub(r"[`.]", "", text).strip().lower()


def test_the_template_and_the_challenger_name_the_same_traps():
    text = (SKILL / "challenger.md").read_text()
    section = text.split("## The traps")[1]
    named = [norm(m) for m in re.findall(r"^- \*\*(.+?)\*\*", section, re.M)]
    assert len(named) == 12
    assert sorted(named) == sorted(traps_in_template())


def names_in_the_table() -> tuple[set[str], set[str]]:
    text = SKILL_MD.read_text()
    section = text.split("## After a ruling, look here")[1].split("\n## ")[0]
    rows = [r for r in section.splitlines() if r.startswith("| ")][2:]
    states = {
        name
        for row in rows
        for name in re.findall(r"`([^`]+)`", row.split("|")[1])
    }
    bullet = next(
        line for line in text.splitlines() if line.startswith("- **Ruling**")
    )
    return states, set(re.findall(r"`([^`]+)`", bullet))


STATES = {"open", "waiting for SAS output", "unproven", "stub", "proven"}
RULINGS = {"succeeded", "failed", "open"}


def names_used(text: str) -> tuple[set[str], set[str]]:
    """Every backticked state and ruling in `text`, by where it stands."""

    def tokens(pattern: str, flags: int = 0) -> set[str]:
        return {t.split(":")[0] for t in re.findall(pattern, text, flags)}

    states = tokens(r"`State`(?: to)? `([^`]+)`")
    states |= tokens(r"^State: (.+)$", re.M)
    states |= tokens(r"'state': '([^']+)'")
    states |= tokens(r"^\| `([^`]+)`", re.M)
    states |= tokens(r"^\| `[^|]*`(?:, `([^`|]+)`)", re.M)
    for line in text.splitlines():
        if line.startswith("States:"):
            states |= {t for t in re.findall(r"`([^`]+)`", line)}
    rulings = tokens(r"\b(?:ruling|rules?|ruled)\b[^`\n.:;]{0,14}`([^`]+)`")
    rulings |= tokens(r"`([^`]+)` attack")
    rulings |= tokens(r"^Ruling: `?(\w+)", re.M)
    rulings |= (
        tokens(r"^- `([^`]+)`", re.M) if "## Ruling on" in text else set()
    )
    for line in text.splitlines():
        if line.startswith("Rulings on an attack:"):
            rulings |= {
                t.split(":")[0] for t in re.findall(r"`([^`]+)`", line)
            }
    return states, rulings


def test_the_four_files_use_exactly_the_states_and_rulings_of_the_table():
    states, rulings = names_in_the_table()
    assert states == STATES
    assert rulings == RULINGS
    used_states: set[str] = set()
    used_rulings: set[str] = set()
    for path in SKILL.glob("*.md"):
        found_states, found_rulings = names_used(path.read_text())
        assert found_states <= STATES, (path.name, found_states - STATES)
        assert found_rulings <= RULINGS, (path.name, found_rulings - RULINGS)
        used_states |= found_states
        used_rulings |= found_rulings
    assert used_states == STATES
    assert used_rulings == RULINGS


def test_an_open_attack_does_not_hold_a_stub_back_from_unproven():
    section = SKILL_MD.read_text().split("## After a ruling, look here")[1]
    section = section.split("\n## ")[0]
    rows = [r for r in section.splitlines() if r.startswith("| `open`")]
    waiting = [
        r for r in rows if "`waiting for SAS output`" in r.split("|")[3]
    ]
    assert len(waiting) == 1
    assert "under 2" in waiting[0]
    unproven = [r for r in rows if "`unproven`" in r.split("|")[3]]
    assert len(unproven) == 1
    assert "with or without an `open` attack left" in unproven[0]
