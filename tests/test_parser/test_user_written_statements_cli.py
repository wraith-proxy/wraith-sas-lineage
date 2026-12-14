"""A user-written step's hops link to its code: the `.sas` region when the
job has a file, the stored metadata text when it has none."""

import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from click.testing import CliRunner

from sas_lineage import ids
from sas_lineage.parser.cli import main as sas_parse

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
_JOB = "ODS_JOURNEY"
_STEP = "Cut pings into journeys"
_JOB_ID = ids.job_id(_JOB)


def _parse(tmp_path: Path, code_dir: Path | None) -> dict:
    args = ["--metadata-run", str(_RUN), "--estate", "bus"]
    if code_dir:
        args += ["--code-dir", str(code_dir)]
    args += [
        "--output",
        str(tmp_path / "p.json"),
        "--report",
        str(tmp_path / "r.json"),
    ]
    result = CliRunner().invoke(sas_parse, args)
    assert result.exit_code == 0, result.output
    return json.loads((tmp_path / "p.json").read_text())


def _jobs_without(tmp_path: Path, name: str) -> Path:
    code = tmp_path / "code"
    shutil.copytree(_BUS / "jobs", code)
    if name:
        (code / f"{name}.sas").unlink()
    return code


def _key_statement() -> dict:
    (st,) = [s for s in _KEY["jobs"][_JOB]["statements"] if "stored_code" in s]
    return st


def _step_hops(parsed: dict) -> list[dict]:
    return [
        h
        for h in parsed["lineage_chain"]
        if h["job_id"] == _JOB_ID and h["step_name"] == _STEP
    ]


def _step_meta_id() -> str:
    for path in sorted(_RUN.glob("*_req[0-9][0-9][0-9].xml")):
        for step in ET.parse(path).getroot().iter("TransformationStep"):
            if step.get("Name") == _STEP:
                return step.get("Id")
    raise AssertionError("step not in the run")


def test_metadata_only_hops_link_to_the_stored_code(tmp_path):
    parsed = _parse(tmp_path, _jobs_without(tmp_path, _JOB))
    key = _key_statement()
    hops = _step_hops(parsed)
    assert len(hops) == 34
    assert len({h["statement_id"] for h in hops}) == 1
    (statement,) = [
        s for s in parsed["statements"] if s["id"] == hops[0]["statement_id"]
    ]
    assert statement["text"] == key["stored_code"]
    assert statement["location"] == {
        "kind": "metadata",
        "metadata_object_id": _step_meta_id(),
        "start_line": 1,
        "end_line": key["stored_code"].count("\n") + 1,
    }


def test_input_and_output_are_query_aliases_never_statement_text(tmp_path):
    for code_dir in (None, _jobs_without(tmp_path, "")):
        parsed = _parse(tmp_path, code_dir)
        hop = _step_hops(parsed)[0]
        (statement,) = [
            s for s in parsed["statements"] if s["id"] == hop["statement_id"]
        ]
        assert "%let _INPUT" not in statement["text"]
        assert "%let _OUTPUT" not in statement["text"]
        tables = {t["id"]: t for t in parsed["tables"]}
        got = {
            a["alias"]: (tables[a["table_id"]]["name"], a["resolves_to"])
            for a in statement["query_aliases"]
        }
        real = sorted(
            ids.table_id(*t.split("."))
            for t in ("ODS.TRIP", "STG.VEHICLE_PINGS")
        )
        assert got == {
            "_INPUT": ("WLTBA30U", real),
            "_OUTPUT": ("WQPGWEP6", real),
        }


def _edited_code(tmp_path: Path) -> Path:
    code = _jobs_without(tmp_path, "")
    path = code / f"{_JOB}.sas"
    path.write_text(
        path.read_text().replace(
            "JOURNEY_SEQ + 1;", "JOURNEY_SEQ + 1; /* patched */"
        )
    )
    return code


def test_differing_sas_and_metadata_code_use_the_sas_and_flag(tmp_path):
    parsed = _parse(tmp_path, _edited_code(tmp_path))
    hop = _step_hops(parsed)[0]
    (statement,) = [
        s for s in parsed["statements"] if s["id"] == hop["statement_id"]
    ]
    assert "/* patched */" in statement["text"]
    assert statement["location"]["kind"] == "file"
    (flag,) = [
        f for f in parsed["flags"] if f["reason"] == "code_source_mismatch"
    ]
    assert flag["ref_id"].startswith(f"step:{_JOB_ID}@")


def test_matching_sas_and_metadata_code_raise_no_flag(tmp_path):
    parsed = _parse(tmp_path, _jobs_without(tmp_path, ""))
    reasons = [f["reason"] for f in parsed["flags"]]
    assert "code_source_mismatch" not in reasons


def test_file_region_spans_both_steps_between_the_markers(tmp_path):
    lines = (_BUS / "jobs" / f"{_JOB}.sas").read_text().splitlines()
    start = lines.index("/*---- Start of User Written Code  ----*/") + 3
    end = lines.index("/*---- End of User Written Code  ----*/") - 1
    parsed = _parse(tmp_path, _jobs_without(tmp_path, ""))
    hop = _step_hops(parsed)[0]
    (statement,) = [
        s for s in parsed["statements"] if s["id"] == hop["statement_id"]
    ]
    assert statement["text"].startswith("proc sort data = &_INPUT;")
    assert (
        statement["text"].rstrip().endswith("PREV_TS = RECORDED_AT_TS;\nrun;")
    )
    assert statement["text"] == "\n".join(lines[start - 1 : end]).strip()
    assert (
        statement["location"]["start_line"],
        statement["location"]["end_line"],
    ) == (349, 379)
    assert (start, end) == (349, 379)
    assert statement["location"]["kind"] == "file"
