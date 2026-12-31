"""DI jobs that hold a User-written step become dbt, source to target."""

import re
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from sas_lineage.translator import di_job

from .conftest import check_sas

FIXTURES = Path(__file__).parent.parent / "fixtures"
DEPOT = FIXTURES / "mi" / "depot_incidents"
BUS = FIXTURES / "bus"
USER_JOBS = ("MART_DIM_DATE", "ODS_JOURNEY")
GENERATED_JOB = "RAW_LOAD_ROUTES"

SCAFFOLDING = re.compile(
    r"etls_|%perf|rcSet|\b_INPUT|\b_OUTPUT|SYSLAST|transformID|"
    r"Step end|Start of User|End of User|Runtime statistics|A5BUSCO1|"
    r"Transform:|armagent|log4sas|syserr|trans_rc|job_rc|sas_cutlength|"
    r"%let |%macro |%mend ",
    re.IGNORECASE,
)


def _convert(code: Path, tmp_path: Path, *extra: str):
    project = tmp_path / "project"
    result = CliRunner().invoke(
        main, ["--code-dir", str(code), "--output", str(project), *extra]
    )
    assert result.exit_code == 0, result.output
    return result, project


def _generated_text(project: Path) -> dict[str, str]:
    return {
        path.relative_to(project).as_posix(): path.read_text()
        for path in (project / "models").rglob("*.sql")
    }


def _bus_job(tmp_path: Path, *names: str) -> Path:
    code = tmp_path / "code"
    code.mkdir()
    for name in names:
        shutil.copy(BUS / "jobs" / f"{name}.sas", code)
    return code


def test_the_depot_job_matches_its_hand_worked_table(tmp_path):
    folder = tmp_path / "depot_incidents"
    shutil.copytree(DEPOT, folder)
    checked = check_sas(folder, tmp_path / "work")
    assert checked.passed, checked.message
    assert checked.results["DEPOT_INCIDENTS"][0] == "pass"


def test_no_model_of_the_depot_job_holds_di_scaffolding(tmp_path):
    _, project = _convert(DEPOT / "code", tmp_path)
    texts = _generated_text(project)
    assert any("DEPOT_INCIDENTS" in path for path in texts)
    for path, text in texts.items():
        assert not SCAFFOLDING.search(text), path


def test_the_generated_steps_are_translated_with_the_user_ones(tmp_path):
    _, project = _convert(DEPOT / "code", tmp_path)
    sql = "\n".join(_generated_text(project).values()).lower()
    assert "left join" in sql
    assert "uncosted" in sql
    report = (project / "report.md").read_text()
    assert "Stubs: 0" in report
    assert "proc export" not in sql


def test_the_joined_columns_keep_no_length_format_or_label(tmp_path):
    prepared = di_job.prepare(
        (DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas").read_text()
    )
    assert prepared.kind == di_job.USER
    assert not re.search(
        r"length\s*=\s*8", prepared.text.split("User Written Code")[0]
    )


@pytest.mark.parametrize("job", USER_JOBS)
def test_a_bus_job_with_a_user_step_converts_without_scaffolding(
    tmp_path, job
):
    code = _bus_job(tmp_path, job)
    _, project = _convert(code, tmp_path)
    texts = _generated_text(project)
    assert texts
    for path, text in texts.items():
        assert not SCAFFOLDING.search(text), path
    report = (project / "report.md").read_text()
    assert "DI jobs skipped" not in report


def test_the_bus_job_with_a_user_data_step_gives_a_true_reason(tmp_path):
    code = _bus_job(tmp_path, "MART_DIM_DATE")
    _, project = _convert(code, tmp_path)
    report = (project / "report.md").read_text()
    stubs = report.split("## Stubs")[1].split("\n## ")[0]
    assert "the attrib statement is not translated" in stubs
    assert not re.search(r"SYSLAST|etls_|_INPUT|_OUTPUT", stubs)


def test_the_bus_job_with_a_lag_gives_a_true_reason(tmp_path):
    code = _bus_job(tmp_path, "ODS_JOURNEY")
    _, project = _convert(code, tmp_path)
    report = (project / "report.md").read_text()
    stubs = report.split("## Stubs")[1].split("\n## ")[0]
    assert "feeds on the row before" in stubs
    assert not re.search(r"SYSLAST|etls_|_INPUT|_OUTPUT", stubs)
    assert "lineage-differs" in report


def test_a_fully_generated_job_is_skipped_and_listed(tmp_path):
    code = _bus_job(tmp_path, GENERATED_JOB, "MART_DIM_DATE")
    result, project = _convert(code, tmp_path)
    report = (project / "report.md").read_text()
    assert "## DI jobs skipped" in report
    assert f"{GENERATED_JOB}.sas" in report.split("## DI jobs skipped")[1]
    assert (
        f"skipped {GENERATED_JOB}" in result.output
        or GENERATED_JOB in result.output
    )
    assert not any(
        GENERATED_JOB.lower() in p for p in _generated_text(project)
    )


def test_a_plain_program_is_read_as_before(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.sas").write_text(
        "proc sql; create table mart.t as select a from ods.s; quit;\n"
    )
    _, project = _convert(code, tmp_path)
    assert "DI jobs skipped" not in (project / "report.md").read_text()
    assert (project / "models" / "marts" / "t.sql").exists()


JOB = """\
/*==========================================================================*
 * Step:            Cost                                  A5BUSCO1.BZ0000M2 *
 * Transform:       User Written                                            *
 *==========================================================================*/
%let transformID = %quote(A5BUSCO1.BZ0000M2);
%let _INPUT = ods.stop;
%let _OUTPUT = mart.stop_out;
%mystery_scaffold(1);
/*---- Start of User Written Code  ----*/
proc sql;
   create table &_OUTPUT as select a from &_INPUT;
quit;
/*---- End of User Written Code  ----*/
"""


def test_a_form_that_is_not_recognised_stays_and_gets_a_true_reason(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "job.sas").write_text(JOB)
    _, project = _convert(code, tmp_path)
    report = (project / "report.md").read_text()
    assert "mystery_scaffold" in report
    assert "found nowhere" in report


def test_scaffolding_a_user_step_uses_is_kept():
    text = JOB.replace(
        "%mystery_scaffold(1);\n", "%let etls_x = 1;\n"
    ).replace("select a from &_INPUT", "select a, &etls_x as b from &_INPUT")
    prepared = di_job.prepare(text)
    assert "%let etls_x = 1;" in prepared.text
    assert "transformID" not in prepared.text


def test_blanking_keeps_every_line_where_it_was():
    source = (DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas").read_text()
    prepared = di_job.prepare(source)
    assert prepared.text.count("\n") == source.count("\n")
    lines = source.splitlines()
    for first, last in prepared.user_lines:
        body = prepared.text.splitlines()[first - 1 : last]
        assert body == lines[first - 1 : last]


def test_a_loader_that_does_not_list_the_target_columns_is_left_alone():
    source = (DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas").read_text()
    source = source.replace("keep = DEPOT_NAME COST_BAND", "keep = DEPOT_NAME")
    prepared = di_job.prepare(source)
    assert "proc append" in prepared.text
    assert "create table MART.DEPOT_INCIDENTS" not in prepared.text


def test_a_delete_of_a_table_in_another_library_is_not_skipped():
    source = (DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas").read_text()
    source = source.replace("lib = work", "lib = mart", 1)
    assert "lib = mart" in di_job.prepare(source).text


def test_the_ne_operator_keeps_its_text_after_it():
    from sas_lineage.translator import sas_sql_text

    assert "'9'" in sas_sql_text.to_sql("select x ne '9'")


def test_sas_parse_and_the_translator_agree_on_the_depot_job(tmp_path):
    _, project = _convert(DEPOT / "code", tmp_path)
    assert "lineage-differs" not in (project / "report.md").read_text()


def test_a_generated_step_the_two_readers_read_differently_is_flagged(
    tmp_path, monkeypatch
):
    from sas_lineage.translator import di_lineage

    monkeypatch.setattr(
        di_lineage,
        "parsed_sources",
        lambda source: {"work.w5mi01jn": {"ods.incident"}},
    )
    _, project = _convert(DEPOT / "code", tmp_path)
    report = (project / "report.md").read_text()
    assert "lineage-differs" in report
    assert "ods.depot" in report


def _run_copy(tmp_path: Path, change) -> Path:
    source = next((BUS / "metadata_run").iterdir())
    run = tmp_path / source.name
    shutil.copytree(source, run)
    table = run / "existing_output.csv"
    table.write_text(change(table.read_text()))
    return run


def test_a_metadata_run_that_agrees_with_the_code_adds_no_note(tmp_path):
    code = _bus_job(tmp_path, "MART_DIM_DATE", "ODS_JOURNEY")
    run = next((BUS / "metadata_run").iterdir())
    _, project = _convert(code, tmp_path, "--metadata-run", str(run))
    report = (project / "report.md").read_text()
    assert "Targets and the metadata run" not in report


def test_the_report_says_where_the_code_and_the_run_differ_on_targets(
    tmp_path,
):
    def change(text: str) -> str:
        own = ",MART_DIM_DATE,MART,DIM_DATE,output"
        lines = [line for line in text.splitlines() if own not in line]
        row = next(line for line in text.splitlines() if own in line)
        lines.append(row.replace("DIM_DATE,output", "NOT_WRITTEN,output"))
        return "\n".join(lines) + "\n"

    code = _bus_job(tmp_path, "MART_DIM_DATE")
    run = _run_copy(tmp_path, change)
    _, project = _convert(code, tmp_path, "--metadata-run", str(run))
    report = (project / "report.md").read_text()
    section = report.split("## Targets and the metadata run")[1]
    assert "writes mart.DIM_DATE, which the metadata run does not" in section
    assert "lists mart.not_written as an output" in section
    assert "mart.DIM_DATE as model" in report


def test_a_job_the_metadata_run_does_not_list_is_said_so(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    shutil.copy(DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas", code)
    run = next((BUS / "metadata_run").iterdir())
    _, project = _convert(code, tmp_path, "--metadata-run", str(run))
    report = (project / "report.md").read_text()
    assert "the metadata run does not list this job" in report


def _depot_text() -> str:
    return (DEPOT / "code" / "MART_DEPOT_INCIDENTS.sas").read_text()


def _convert_text(tmp_path: Path, text: str):
    code = tmp_path / "code"
    code.mkdir()
    (code / "MART_DEPOT_INCIDENTS.sas").write_text(text)
    return _convert(code, tmp_path)


def test_unbalanced_user_markers_are_said_not_called_fully_generated(
    tmp_path,
):
    text = re.sub(r"/\*-+ End of User Written Code[^\n]*\n", "", _depot_text())
    result, project = _convert_text(tmp_path, text)
    report = (project / "report.md").read_text()
    assert "unbalanced (1 start, 0 end)" in report
    assert "fully generated" not in report
    assert "unbalanced" in result.output


def test_a_user_step_with_no_markers_at_all_is_said_so():
    text = re.sub(r"/\*-+ (Start|End) of User[^\n]*\n", "", _depot_text())
    prepared = di_job.prepare(text)
    assert prepared.kind == di_job.BROKEN
    assert "no User Written markers" in prepared.skipped


@pytest.mark.parametrize("break_it", ["empty", "garbage"])
def test_a_bad_metadata_run_is_a_clean_error(tmp_path, break_it):
    run = tmp_path / "run"
    run.mkdir()
    if break_it == "garbage":
        (run / "existing_output.csv").write_text("not,a,run\n1,2,3\n")
        (run / "requested_jobs.csv").write_text("x\n")
    code = _bus_job(tmp_path, "MART_DIM_DATE")
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code),
            "--output",
            str(tmp_path / "out"),
            "--metadata-run",
            str(run),
        ],
    )
    assert result.exit_code != 0
    assert "cannot be read" in result.output
    assert "Traceback" not in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


def test_an_empty_metadata_run_names_the_missing_file(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    code = _bus_job(tmp_path, "MART_DIM_DATE")
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code),
            "--output",
            str(tmp_path / "out"),
            "--metadata-run",
            str(run),
        ],
    )
    assert "existing_output.csv" in result.output


def test_a_loader_keeping_fewer_columns_is_a_stub_with_that_reason(tmp_path):
    text = re.sub(r"(keep = [^)]*) LAST_INCIDENT_DT\)", r"\1)", _depot_text())
    assert text != _depot_text()
    _, project = _convert_text(tmp_path, text)
    report = (project / "report.md").read_text()
    stubs = report.split("## Stubs")[1].split("\n## ")[0]
    assert "the keep list differs from the target's columns" in stubs
    assert "leaves out last_incident_dt" in stubs
    assert "never makes" not in stubs
    assert "mart.DEPOT_INCIDENTS as model" not in report


def test_a_replace_load_with_no_target_columns_listed_is_a_stub(tmp_path):
    text = re.sub(
        r"%macro etls_createTarget.*?%mend etls_createTarget;",
        "",
        _depot_text(),
        flags=re.DOTALL,
    )
    _, project = _convert_text(tmp_path, text)
    report = (project / "report.md").read_text()
    assert "cannot be compared with them" in report


@pytest.mark.parametrize(
    "op, sql",
    [("not =", "<>"), ("not <", ">="), ("not >", "<="), ("^ =", "<>")],
)
def test_not_followed_by_a_comparison_is_one_symbol(op, sql):
    from sas_lineage.translator import sas_sql_text

    out = sas_sql_text.to_sql(f"select x {op} 3 label='a' from t")
    assert f"x {sql} 3" in out
    assert "not" not in out.lower()


CATEGORY_SNIPPETS = {
    "performance statistics": "%perfstrt(txnname=%BQUOTE(a), m=1);",
    "return codes": "%rcSet(&syserr);",
    "record counts": (
        "proc sql noprint;\n select count(*) into :etls_recordsDeleted "
        "from MART.T;\nquit;"
    ),
    "library statements": 'LIBNAME ODS BASE "/sasdata/bus/ods";',
    "deletes of working tables": (
        "proc datasets lib = work nolist nowarn memtype = (data view);\n"
        "   delete W1;\nquit;"
    ),
}


@pytest.mark.parametrize("category", sorted(CATEGORY_SNIPPETS))
def test_each_skipped_form_is_counted_in_its_category(category):
    text = JOB.replace("%mystery_scaffold(1);", CATEGORY_SNIPPETS[category])
    prepared = di_job.prepare(text)
    assert prepared.skipped_forms()[category] == 1
    body = prepared.text.split("Start of User")[0]
    assert category.split()[0] not in body


def test_the_report_lists_the_skipped_forms_by_category(tmp_path):
    _, project = _convert(DEPOT / "code", tmp_path)
    section = (project / "report.md").read_text()
    section = section.split("## DI scaffolding skipped")[1].split("\n## ")[0]
    for category in CATEGORY_SNIPPETS:
        assert category in section


def test_column_clauses_in_a_create_block_are_reported_not_hidden():
    snippet = (
        "proc sql;\n create table W1 (a char(5) length=5 format=$5. "
        "label='Code');\nquit;"
    )
    text = JOB.replace("%mystery_scaffold(1);", snippet)
    forms = di_job.prepare(text).skipped_forms()
    assert forms.get(di_job.COLS) == 1, forms
    assert "a text length can cut values" in di_job.COLS
