"""Format and length of each column, with what they rest on (#217)."""

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
_FACTS = ("format", "format_evidence", "length", "length_evidence")

_DI_JOB = """\
/*==========================================================================*
 * Step:            Load                                  A5X.{job}Z00001 *
 * Transform:       Extract                                                 *
 * Source Table:    IN - {source}                         A5X.{job}G00001 *
 * Target Table:    OUT - {target}                        A5X.{job}G00002 *
 *==========================================================================*/
%let jobID = %quote({job});
%let etls_jobName = %quote({job});
%let _INPUT_count = 1;
%let _INPUT1 = {source};
%let _OUTPUT_count = 1;
%let _OUTPUT1 = {target};
%let _OUTPUT1_col_count = 1;
%let _OUTPUT1_col0_name = {column};
%let _OUTPUT1_col0_table = {target};
%let _OUTPUT1_col0_type = {type};
%let _OUTPUT1_col0_input = {reads};
%let _OUTPUT1_col0_input_table = {source};
%let _OUTPUT1_col0_input_count = 1;
"""


def _parse(tmp_path: Path, *args: str) -> dict:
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
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _by_name(data: dict) -> dict[str, dict]:
    tables = {t["id"]: t for t in data["tables"]}
    return {
        f"{tables[c['table_id']]['libref']}."
        f"{tables[c['table_id']]['name']}.{c['name']}".upper(): c
        for c in data["columns"]
    }


def test_every_bus_column_has_the_format_and_length_of_the_key(tmp_path):
    columns = _by_name(_parse(tmp_path, "--metadata-run", str(_RUN)))
    stated = _KEY["column_formats"]
    described = columns.keys() & stated.keys()

    assert len(described) > 300
    for name in described:
        column = columns[name]
        want = stated[name]
        assert column["length"] == want["length"], name
        assert column["length_evidence"] == "metadata_run", name
        if "format" in want:
            assert column["format"] == want["format"], name
            assert column["format_evidence"] == "metadata_run", name
        else:
            assert "format" not in column, name
            assert "format_evidence" not in column, name
    shown = {columns[n].get("format") for n in described}
    assert {"DATE9.", "DTDATE9.", "TOD8.", "COMMA12.2", "BEST12."} <= shown
    assert None in shown
    for name in described:
        if columns[name].get("format") in ("DATE9.", "DTDATE9."):
            assert columns[name]["data_type"] == "NUM", name


def test_a_column_nobody_describes_says_nothing(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "a.sas").write_text(
        "data mart.out; set stg.in(keep=amount); run;\n"
    )

    data = _parse(tmp_path, "--code-dir", str(tmp_path / "code"))

    assert data["columns"]
    for column in data["columns"]:
        assert not set(_FACTS) & column.keys(), column


def test_a_type_stated_on_a_column_first_made_elsewhere_is_kept(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    # a.sas reads STG.MID.AMOUNT and states no type for it; b.sas writes it.
    # Each reads the other's table, so neither can be put first
    (code / "a.sas").write_text(
        _DI_JOB.format(
            job="a",
            source="STG.MID",
            target="MART.OUT",
            column="TOTAL",
            reads="AMOUNT",
            type="N",
        )
    )
    (code / "b.sas").write_text(
        _DI_JOB.format(
            job="b",
            source="MART.OUT",
            target="STG.MID",
            column="AMOUNT",
            reads="TOTAL",
            type="N",
        )
    )

    columns = _by_name(_parse(tmp_path, "--code-dir", str(code)))

    assert columns["STG.MID.AMOUNT"]["data_type"] == "NUM"


def test_user_written_code_held_in_metadata_states_a_length(tmp_path):
    data = _parse(tmp_path, "--metadata-run", str(_RUN))

    # `length JOURNEY_ID $60;` in the User Written step that cuts journeys.
    assert any(
        c["name"].upper() == "JOURNEY_ID"
        and c.get("length") == 60
        and c.get("length_evidence") == "code_statement"
        for c in data["columns"]
    )


# Lengths only a `length` statement in a hand-written program gives.
_CODE_LENGTHS = {
    "MART.DAY_COUNTS.STAT_CODE",
    "MART.LINE_BRANDS.OPERATOR_NAME",
}


def test_job_code_alone_gives_the_stated_formats(tmp_path):
    columns = _by_name(_parse(tmp_path, "--code-dir", str(_BUS / "jobs")))

    for name, column in columns.items():
        right = _KEY["column_formats"].get(name)
        if right is None:
            continue
        for fact in ("length", "format"):
            if fact in column:
                assert column[fact] == right.get(fact), (name, fact)
                stated = "di_macro"
                if fact == "length" and name in _CODE_LENGTHS:
                    stated = "code_statement"
                # A copy gives it where no statement does.
                evidence = column[f"{fact}_evidence"]
                assert evidence in (stated, "copy"), (name, fact)

    # Stated by the loader's create-target step, by `attrib`.
    trip = columns["ODS.TRIP.TRIP_ID"]
    assert (trip["data_type"], trip["length"], trip["format"]) == (
        "CHAR",
        40,
        "$40.",
    )
    start = columns["ODS.TRIP.START_DATE"]
    assert (start["data_type"], start["length"], start["format"]) == (
        "NUM",
        8,
        "DATE9.",
    )
    # By a `length` statement in a hand-shaped DATA step.
    status = columns["MART.OPERATOR_CHECKED.DQ_STATUS"]
    assert (status["data_type"], status["length"]) == ("CHAR", 8)
    # PROC SQL `length=` states a length and no type.
    late = columns["MARTDB.LINE_DAY_STAGE.LATE_JOURNEYS"]
    assert (late["data_type"], late["length"]) == ("UNKNOWN", 8)
    # No statement of the code reaches the source system's table.
    source = columns["TTSRC.TRIPS.TRIP_ID"]
    assert source["data_type"] == "UNKNOWN"
    assert "length" not in source and "format" not in source


def _code(tmp_path: Path, after_macros: str) -> str:
    code = tmp_path / "code"
    code.mkdir()
    job = _DI_JOB.format(
        job="LOAD",
        source="RAW.PINGS",
        target="STG.PINGS",
        column="SEEN_AT",
        type="N",
        reads="SEEN_AT",
    )
    (code / "LOAD.sas").write_text(
        job
        + "%let _OUTPUT1_col0_length = 8;\n"
        + "%let _OUTPUT1_col0_format = DATETIME20.;\n"
        + after_macros
    )
    return str(code)


def test_the_column_macros_alone_give_length_and_format(tmp_path):
    columns = _by_name(_parse(tmp_path, "--code-dir", _code(tmp_path, "")))
    seen = columns["STG.PINGS.SEEN_AT"]

    assert tuple(seen.get(f) for f in _FACTS) == (
        "DATETIME20.",
        "di_macro",
        8,
        "di_macro",
    )


def test_a_work_tables_facts_stay_with_it_and_the_code_wins(tmp_path):
    step = (
        "data STG.PINGS;\n"
        "  set RAW.PINGS;\n"
        "  format SEEN_AT dtdate9.;\n"
        "run;\n"
        "data work.other;\n"
        "  set RAW.PINGS;\n"
        "  format SEEN_AT time8.;\n"
        "run;\n"
    )
    columns = _by_name(_parse(tmp_path, "--code-dir", _code(tmp_path, step)))

    assert columns["STG.PINGS.SEEN_AT"]["format"] == "dtdate9."
    assert "format" not in columns["RAW.PINGS.SEEN_AT"]


@pytest.mark.parametrize(
    "options", ["(label='a/b')", '(label="x)")', "(where=(x/2>1))", " / debug"]
)
def test_options_of_the_output_do_not_hide_its_formats(tmp_path, options):
    step = (
        f"data STG.PINGS{options};\n"
        "  set RAW.PINGS;\n"
        "  format SEEN_AT dtdate9.;\n"
        "run;\n"
    )
    columns = _by_name(_parse(tmp_path, "--code-dir", _code(tmp_path, step)))

    assert columns["STG.PINGS.SEEN_AT"]["format"] == "dtdate9."


def test_the_jobs_code_wins_over_the_metadata_run(tmp_path):
    code = tmp_path / "code"
    shutil.copytree(_BUS / "jobs", code)
    job = code / "ODS_TRIP.sas"
    stated = "attrib START_DATE length = 8 format = DATE9."
    assert stated in job.read_text()
    job.write_text(
        job.read_text().replace(
            stated, "attrib START_DATE length = 8 format = DDMMYY10."
        )
    )

    columns = _by_name(
        _parse(tmp_path, "--code-dir", str(code), "--metadata-run", str(_RUN))
    )

    start = columns["ODS.TRIP.START_DATE"]
    assert (start["format"], start["format_evidence"]) == (
        "DDMMYY10.",
        "di_macro",
    )
