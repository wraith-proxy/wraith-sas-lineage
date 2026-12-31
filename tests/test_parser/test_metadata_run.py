"""sas-parse --metadata-run: a promoted run folder is the metadata input."""

import csv
import json
import re
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.ids import job_id
from sas_lineage.parser.cli import main

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
# Hand-written programs are not deployed: the metadata knows no other job.
_DEPLOYED = {n for n, j in _KEY["jobs"].items() if "trigger" in j}


def _parse(tmp_path: Path, *args: str):
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            *args,
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    return result, out


def _run_copy(tmp_path: Path) -> Path:
    dest = tmp_path / "runs" / _RUN.name
    shutil.copytree(_RUN, dest)
    return dest


def _rewrite_csv(path: Path, edit) -> None:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0])
    edit(rows)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_metadata_only_run_lists_every_job_with_meta_id_and_folder(tmp_path):
    result, out = _parse(tmp_path, "--metadata-run", str(_RUN))
    assert result.exit_code == 0, result.output
    jobs = {j["id"]: j for j in json.loads(out.read_text())["jobs"]}
    assert len(jobs) == len(_DEPLOYED)
    job = jobs[job_id("RAW_LOAD_VEHICLE_ACTIVITY")]
    assert job["name"] == "RAW_LOAD_VEHICLE_ACTIVITY"
    assert job["meta_id"].startswith("A5BUSCO1.")
    assert job["folder_path"] == "01 RAW"
    assert all(j["meta_id"] and j["folder_path"] for j in jobs.values())
    assert set(jobs) == {job_id(n) for n in _DEPLOYED}


def test_code_and_metadata_share_job_ids(tmp_path):
    result, out = _parse(
        tmp_path,
        "--metadata-run",
        str(_RUN),
        "--code-dir",
        str(_BUS / "jobs"),
        "--log-dir",
        str(_BUS / "logs"),
    )
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    assert len(data["jobs"]) == len(_KEY["jobs"])
    assert {j["name"] for j in data["jobs"] if j["meta_id"]} == _DEPLOYED
    assert data["meta"]["job_count"] == len(_KEY["jobs"])


def test_code_only_run_leaves_meta_fields_empty(tmp_path):
    result, out = _parse(
        tmp_path,
        "--code-dir",
        str(_BUS / "jobs"),
        "--log-dir",
        str(_BUS / "logs"),
    )
    assert result.exit_code == 0, result.output
    jobs = json.loads(out.read_text())["jobs"]
    assert all(j["meta_id"] is None and j["folder_path"] is None for j in jobs)


def test_no_code_dir_and_no_metadata_run_is_a_usage_error(tmp_path):
    result, out = _parse(tmp_path)
    assert result.exit_code == 2
    assert not out.exists()


def test_partial_folder_is_refused(tmp_path):
    partial = tmp_path / "runs" / f"{_RUN.name}.partial"
    shutil.copytree(_RUN, partial)
    result, out = _parse(tmp_path, "--metadata-run", str(partial))
    assert result.exit_code != 0
    assert "partial" in result.output
    assert not out.exists()


def test_run_id_disagreement_in_csv_is_refused(tmp_path):
    run = _run_copy(tmp_path)

    def edit(rows):
        rows[3]["run_id"] = "01940b2e-0000-7000-8000-000000000000"

    _rewrite_csv(run / "requested_jobs.csv", edit)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert "run id" in result.output.lower()
    assert not out.exists()


def test_run_id_disagreement_in_response_name_is_refused(tmp_path):
    run = _run_copy(tmp_path)
    second = next(run.glob("*_req002.xml"))
    second.rename(run / "01940b2e-0000-7000-8000-000000000000_req002.xml")
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert not out.exists()


def test_job_name_mismatch_is_flagged_and_stem_names_the_job(tmp_path):
    run = _run_copy(tmp_path)
    meta_id = None

    def edit(rows):
        nonlocal meta_id
        for r in rows:
            if r["job_name"] == "RAW_LOAD_VEHICLE_ACTIVITY":
                r["job_name"] = "RAW_LOAD_VEHICLE_ACTIVITY_DEPLOYED"
                meta_id = r["job_meta_id"]

    _rewrite_csv(run / "existing_output.csv", edit)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    stem_id = job_id("RAW_LOAD_VEHICLE_ACTIVITY_DEPLOYED")
    assert {j["meta_id"] for j in data["jobs"] if j["id"] == stem_id} == {
        meta_id
    }
    flags = [f for f in data["flags"] if f["reason"] == "job_name_mismatch"]
    assert [f["ref_id"] for f in flags] == [f"job:{stem_id}"]
    assert "RAW_LOAD_VEHICLE_ACTIVITY" in flags[0]["context"]


def test_job_not_returned_is_flagged_not_refused(tmp_path):
    run = _run_copy(tmp_path)
    second = next(run.glob("*_req002.xml"))
    text = second.read_text()
    gone = re.search(r'<Job Id="([^"]+)" Name="MART_FACT_JOURNEY"', text)
    stripped = re.sub(
        rf'<Job Id="{re.escape(gone.group(1))}".*?\n    </Job>\n',
        "",
        text,
        flags=re.S,
    )
    assert stripped != text
    second.write_text(stripped)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    flags = [f for f in data["flags"] if f["reason"] == "job_not_returned"]
    assert [f["ref_id"] for f in flags] == [
        f"job:{job_id('MART_FACT_JOURNEY')}"
    ]
    assert len(data["jobs"]) == len(_DEPLOYED) - 1


def test_clean_run_raises_no_metadata_flags(tmp_path):
    _, out = _parse(tmp_path, "--metadata-run", str(_RUN))
    reasons = {f["reason"] for f in json.loads(out.read_text())["flags"]}
    assert not reasons & {"job_not_returned", "job_name_mismatch"}


@pytest.mark.parametrize("name", ["existing_output.csv", "requested_jobs.csv"])
def test_missing_run_file_is_refused(tmp_path, name):
    run = _run_copy(tmp_path)
    (run / name).unlink()
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert not out.exists()


@pytest.mark.parametrize(
    "by_way_of, gapped", [("work.mine", False), ("", True)]
)
def test_a_hop_the_code_takes_through_a_work_table_is_no_gap(
    tmp_path, by_way_of, gapped
):
    """The metadata maps ODS.LINE straight to the mart. The code's own path
    through WORK says the same; a program that reads elsewhere does not."""
    (tmp_path / "code").mkdir()
    code = (
        "libname mart '/m'; libname ods '/o';\n"
        "data work.mine; set ods.line (keep=NOC_CODE); run;\n"
        "data mart.line_operator_keys;\n"
        f"  set {by_way_of or 'ods.other'} (keep=NOC_CODE);\n"
        "run;\n"
    )
    (tmp_path / "code" / "MART_OPERATOR_SETS.sas").write_text(code)

    result, out = _parse(
        tmp_path,
        "--metadata-run",
        str(_RUN),
        "--code-dir",
        str(tmp_path / "code"),
    )

    assert result.exit_code == 0, result.output
    p = json.loads(out.read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in p["columns"]
    }
    reasons = {
        g["reason"]
        for g in p["gaps"]
        if g["column_id"]
        and columns[g["column_id"]] == "MART.LINE_OPERATOR_KEYS.NOC_CODE"
    }
    assert ("no_statement" in reasons) is gapped


# MART_DIM_DAY_TYPE has no job file, and its loader no stored code: the
# metadata states its hops, and only the log shows the code that ran.
_HEAD = f"{'2':<58}The SAS System    09:00 Monday, May 4, 2026"
_APPEND = (
    "proc append base = MART.DIM_DAY_TYPE",
    "            data = work.W5Q7EFOS (keep = DAY_TYPE IS_WEEKEND OTHER)",
    "            force;",
    "run;",
)


def _echo(*lines: str, start: int = 1) -> list[str]:
    """Source lines as a log echoes them, numbered in eleven columns."""
    return [f"{n:<11}{line}" for n, line in enumerate(lines, start)]


def _loads(tmp_path: Path, log: list[str]):
    """The Statement behind each loader hop, the columns with a Gap, and
    all that was written."""
    folder = tmp_path / "logs" / "04_mart"
    folder.mkdir(parents=True)
    (folder / "MART_DIM_DAY_TYPE.log").write_text("\n".join(log) + "\n")
    result, out = _parse(
        tmp_path,
        "--metadata-run",
        str(_RUN),
        "--log-dir",
        str(tmp_path / "logs"),
    )
    assert result.exit_code == 0, result.output
    p = json.loads(out.read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in p["columns"]
    }
    statements = {s["id"]: s for s in p["statements"]}
    loads = {
        columns[h["source_column_id"]]: statements.get(h["statement_id"])
        for h in p["lineage_chain"]
        if h["step_name"] == "Load MART.DIM_DAY_TYPE"
    }
    assert set(loads) == {"WORK.W5Q7EFOS.DAY_TYPE", "WORK.W5Q7EFOS.IS_WEEKEND"}
    # the log's own `OTHER` is no hop: the log adds none
    assert not any(c.endswith(".OTHER") for c in columns.values())
    gapped = {
        columns[g["column_id"]]
        for g in p["gaps"]
        if g["column_id"] and "DIM_DAY_TYPE." in columns[g["column_id"]]
    }
    written = out.read_text() + (tmp_path / "r.json").read_text()
    return loads, gapped, written + result.output


def _lines(statement: dict) -> tuple:
    where = statement["location"]
    return (
        where["kind"],
        where["path"],
        where["start_line"],
        where["end_line"],
    )


_WHERE = ("log", "04_mart/MART_DIM_DAY_TYPE.log")


def test_a_job_with_no_file_takes_the_statements_its_log_echoes(tmp_path):
    """The Statement is broken over lines, with a page head and a NOTE
    between them: it is placed on the log's lines."""
    echo = _echo("libname mart '/m';", *_APPEND)
    log = [*echo[:2], _HEAD, "NOTE: a note.", *echo[2:]]

    loads, gapped, _ = _loads(tmp_path, log)

    assert not gapped
    for statement in loads.values():
        assert _lines(statement) == (*_WHERE, 2, 7)
        assert "SAS System" not in statement["text"]
        assert "NOTE" not in statement["text"]


def test_code_a_macro_ran_is_read_from_its_mprint_lines(tmp_path):
    log = _echo("%load_days;") + [
        f"MPRINT(LOAD_DAYS):   {line.strip()}" for line in _APPEND
    ]

    loads, gapped, _ = _loads(tmp_path, log)

    assert not gapped
    for statement in loads.values():
        assert _lines(statement) == (*_WHERE, 2, 5)


@pytest.mark.parametrize(
    "log",
    [
        _echo("%load_days;"),
        ["NOTE: The data set MART.DIM_DAY_TYPE has 2 observations."],
        _echo("libname mart '/m';", "options nosource;"),
    ],
    ids=["macro-without-mprint", "nosource", "nosource-part-way"],
)
def test_code_the_log_does_not_show_keeps_its_gap(tmp_path, log):
    loads, gapped, _ = _loads(tmp_path, log)

    assert set(loads.values()) == {None}
    assert gapped == {
        "MART.DIM_DAY_TYPE.DAY_TYPE",
        "MART.DIM_DAY_TYPE.IS_WEEKEND",
    }


def test_no_password_comes_through_from_a_log(tmp_path):
    log = _echo(
        "libname mart oracle user=etl password=Zebra77quux;",
        "proc append base = MART.DIM_DAY_TYPE (pw=Zebra77quux)",
        "            data = work.W5Q7EFOS (keep = DAY_TYPE IS_WEEKEND);",
        "run;",
    )

    loads, gapped, written = _loads(tmp_path, log)

    assert not gapped and all(loads.values())
    assert "Zebra77quux" not in written


def test_a_log_that_does_not_fit_is_flagged(tmp_path):
    """The log states more steps than its echo has."""
    note = "NOTE: PROCEDURE APPEND used (Total process time):"
    log = _echo(*_APPEND) + [note] * 3

    _, _, written = _loads(tmp_path, log)

    assert "step_count_mismatch" in written


def test_a_log_of_another_program_gives_no_statement(tmp_path):
    log = _echo("data work.other;", "  set raw.thing;", "run;")

    loads, gapped, _ = _loads(tmp_path, log)

    assert set(loads.values()) == {None}
    assert len(gapped) == 2


_HEADS = {
    "nodate": [f"{'2':<58}The SAS System"],
    "dated": [_HEAD],
    "form-feed": [f"\f{'2':<58}The SAS System"],
}
_LOAD = _echo("libname mart '/m';", *_APPEND)


@pytest.mark.parametrize("head", _HEADS.values(), ids=_HEADS)
def test_a_certain_page_head_inside_a_step_is_not_code(tmp_path, head):
    log = [*_LOAD[:3], "", *head, "", *_LOAD[3:]]

    loads, gapped, _ = _loads(tmp_path, log)

    assert not gapped
    for statement in loads.values():
        assert "SAS System" not in statement["text"]


_CUT = _echo(
    "proc append base = MART.DIM_DAY_TYPE (pw=",
    "Zebra77quux)",
    "data = work.W5Q7EFOS (keep = DAY_TYPE IS_WEEKEND OTHER);",
    "run;",
)
# the second line as SAS breaks it: its rest has no number
_REST = "           Zebra77quux)"
_TITLE = f"{'2':<58}Monthly run"
_NO_DATE = _HEADS["nodate"][0]


@pytest.mark.parametrize(
    "log",
    [
        [_CUT[0], _REST, *_CUT[2:]],
        [_CUT[0], _NO_DATE, _REST, *_CUT[2:]],
        [_CUT[0], _TITLE, _REST, *_CUT[2:]],
        [_CUT[0], f"\f{_REST}", *_CUT[2:]],
        # the page number is the next line's number
        [_CUT[0], _TITLE, *_CUT[1:]],
        [_CUT[0], f"{'7':<58}Monthly run", *_CUT[1:]],
        # a line is missing, or comes twice
        [_CUT[0], *_CUT[2:]],
        [*_CUT[:3], _CUT[2], _CUT[3]],
    ],
    ids=[
        "wrapped",
        "wrapped-after-head",
        "wrapped-after-title",
        "wrapped-after-form-feed",
        "title-numbered-as-next-line",
        "title-out-of-order",
        "missing",
        "twice",
    ],
)
def test_a_step_whose_lines_are_broken_gives_no_statement(tmp_path, log):
    loads, gapped, written = _loads(tmp_path, log)

    assert set(loads.values()) == {None}
    assert len(gapped) == 2
    assert "Zebra77quux" not in written


def test_known_lines_and_a_break_after_the_step_leave_it_whole(tmp_path):
    log = [
        *_LOAD[:2],
        "WARNING: a warning that goes on",
        "         on a second line.",
        "SYMBOLGEN:  Macro variable X resolves to 1",
        "MLOGIC(M):  Beginning execution.",
        *_LOAD[2:],
        "a line nothing explains",
    ]

    loads, gapped, _ = _loads(tmp_path, log)

    assert not gapped and all(loads.values())


def _confirmed(tmp_path: Path) -> set[bool]:
    p = json.loads((tmp_path / "p.json").read_text())
    return {
        "log_confirmed" in h["confirmed_by"]
        for h in p["lineage_chain"]
        if h["step_name"] == "Load MART.DIM_DAY_TYPE"
    }


_ERROR = "ERROR: File WORK.W5Q7EFOS.DATA does not exist."
_STOPPED = "NOTE: The SAS System stopped processing this step"


@pytest.mark.parametrize(
    "log, ran",
    [
        (_LOAD, True),
        ([*_LOAD, _ERROR], False),
        ([*_LOAD, _STOPPED], False),
        ([*_LOAD[:-1], _ERROR, _LOAD[-1]], False),
        (
            _echo("libname mart '/m';", "options obs=0 noreplace;", *_APPEND),
            False,
        ),
        (
            [*_echo("data a; run;"), _ERROR]
            + ["NOTE: SAS set option OBS=0 and will continue."]
            + _echo("libname mart '/m';", *_APPEND, start=2),
            False,
        ),
        (
            _echo("options obs=0;", "options obs=max;")
            + _echo(*_APPEND, start=3),
            True,
        ),
    ],
    ids=["ran", "error", "stopped", "error-inside", "obs0", "syntax", "max"],
)
def test_a_step_that_did_not_run_keeps_its_statement_unconfirmed(
    tmp_path, log, ran
):
    loads, _, _ = _loads(tmp_path, log)

    assert all(loads.values())
    assert _confirmed(tmp_path) == {ran}


def test_two_logs_of_one_name_give_no_statement_and_are_named(tmp_path):
    other = tmp_path / "logs" / "00_old"
    other.mkdir(parents=True)
    (other / "MART_DIM_DAY_TYPE.log").write_text("\n".join(_LOAD) + "\n")

    loads, gapped, written = _loads(tmp_path, _LOAD)

    assert set(loads.values()) == {None}
    assert len(gapped) == 2
    assert "00_old/MART_DIM_DAY_TYPE.log" in written
    assert "04_mart/MART_DIM_DAY_TYPE.log" in written


@pytest.mark.parametrize("other", ["work.DAY_NAMES", "raw.DAY_NAMES"])
def test_a_statement_from_a_log_names_no_table_that_is_not_kept(
    tmp_path: Path, other: str
) -> None:
    """A table only the log names is not kept, nor is its Query alias.

    Args:
        tmp_path: The folder of the test.
        other: A table the logged query joins and the metadata never names.
    """
    log = _echo(
        "proc sql;",
        "create table MART.DIM_DAY_TYPE as",
        "select a.DAY_TYPE, a.IS_WEEKEND",
        f"from work.W5Q7EFOS as a left join {other} as b",
        "on a.DAY_TYPE = b.DAY_TYPE;",
        "quit;",
    )

    loads, gapped, _ = _loads(tmp_path, log)

    assert not gapped
    p = json.loads((tmp_path / "p.json").read_text())
    names = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    assert not any(n.upper().endswith(".DAY_NAMES") for n in names.values())
    for statement in loads.values():
        aliases = statement["query_aliases"]
        assert [a["alias"] for a in aliases] == ["a"]
        assert names[aliases[0]["table_id"]].upper() == "WORK.W5Q7EFOS"
        assert aliases[0]["resolves_to"]


@pytest.mark.parametrize(
    "select, where, named",
    [
        (
            "coalesce(a.DAY_TYPE, b.DAY_TYPE) as DAY_TYPE, a.IS_WEEKEND",
            "as a left join raw.DAY_NAMES as b on a.DAY_TYPE = b.DAY_TYPE",
            "RAW.DAY_NAMES",
        ),
        (
            "DAY_TYPE, IS_WEEKEND",
            "as a where a.DAY_TYPE in (select DAY_TYPE from raw.DAY_NAMES)",
            "RAW.DAY_NAMES",
        ),
        (
            "a.DAY_TYPE, a.IS_WEEKEND",
            "as a left join mart.LINE_OPERATOR_KEYS as b "
            "on a.DAY_TYPE = b.NOC_CODE",
            "MART.LINE_OPERATOR_KEYS",
        ),
        ("DAY_TYPE, IS_WEEKEND", "", None),
    ],
)
def test_a_table_only_the_log_statement_reads_is_named_in_a_gap(
    tmp_path: Path, select: str, where: str, named: str | None
) -> None:
    """The log adds no hop, so a table it reads beside those the metadata
    draws from is named by a Gap on the table written.

    Args:
        tmp_path: The folder of the test.
        select: The columns the logged query selects.
        where: What follows the metadata's source in its FROM clause.
        named: The table the Gap names; None for no Gap.
    """
    log = _echo(
        "proc sql;",
        "create table MART.DIM_DAY_TYPE as",
        f"select {select}",
        f"from work.W5Q7EFOS {where};",
        "quit;",
    )

    loads, _, _ = _loads(tmp_path, log)

    assert all(loads.values())
    p = json.loads((tmp_path / "p.json").read_text())
    names = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in p["tables"]
    }
    said = [
        g["context"]
        for g in p["gaps"]
        if names[g["table_id"]] == "MART.DIM_DAY_TYPE" and not g["column_id"]
    ]
    assert [named in c for c in said] == ([True] if named else [])
