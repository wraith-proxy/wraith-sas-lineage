"""A job's passwords are blanked wherever they belong to it: its code, shared
files and log, and the stored code and mapping expressions of the metadata."""

import json
import shutil
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main as dbt_main
from sas_lineage.parser.cli import main as parse_main
from tests import bus_misses

_BUS = Path(__file__).parent / "fixtures" / "bus"
# Invented, and built so that detect-secrets does not read it as real.
_VALUE = "Zq4" + "NotRealExample"
_LET = f"%let salt_pwd = {_VALUE};\n"
_DIGEST = "md5(catx('|', NAPTAN_CODE"
_SALTED = f"md5(catx('{_VALUE}', NAPTAN_CODE"


def _run(command, *args) -> str:
    result = CliRunner().invoke(command, [str(a) for a in args])
    assert result.exit_code == 0, repr(result.exception) + result.output
    return result.output


def _parse(tmp_path: Path, *args) -> tuple[str, dict]:
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    screen = _run(parse_main, *args, "--output", out, "--report", report)
    written = screen + out.read_text() + report.read_text()
    return written, json.loads(out.read_text())


def _metadata(tmp_path: Path, job: str, edit: Callable) -> Path:
    """The bus metadata run, with `edit` made to the element of `job`."""
    run = next((_BUS / "metadata_run").iterdir())
    copy = tmp_path / "runs" / run.name
    shutil.copytree(run, copy)
    for path in copy.glob("*_req[0-9][0-9][0-9].xml"):
        tree = ET.parse(path)
        found = tree.getroot().find(f"Objects/Job[@Name='{job}']")
        if found is not None:
            edit(found)
            tree.write(path)
    return copy


def _stored(element: ET.Element) -> ET.Element:
    store = element.find("SourceCode/TextStore")
    if store is None:
        source = ET.SubElement(element, "SourceCode")
        store = ET.SubElement(source, "TextStore")
    return store


def _custom_code(job: ET.Element, code: str) -> None:
    step = job.find("JobActivities/*/Steps/*[@TransformRole='User Written']")
    _stored(step.find("Transformations/*")).set("StoredText", code)


def _disagreements(provenance: dict) -> list:
    return [
        f for f in provenance["flags"] if f["reason"] == "step_disagreement"
    ]


def test_a_stated_password_is_in_no_mapping_expression(tmp_path):
    jobs = tmp_path / "jobs"
    shutil.copytree(_BUS / "jobs", jobs)
    program = jobs / "ODS_STOP.sas"
    program.write_text(_LET + program.read_text().replace(_DIGEST, _SALTED))

    def salt(job: ET.Element) -> None:
        for store in job.iter("TextStore"):
            text = store.get("StoredText", "")
            store.set("StoredText", text.replace(_DIGEST, _SALTED))

    written, provenance = _parse(
        tmp_path,
        *("--code-dir", jobs, "--log-dir", _BUS / "logs"),
        *("--metadata-run", _metadata(tmp_path, "ODS_STOP", salt)),
    )
    assert "catx('XXXX'" in written
    assert _VALUE not in written
    assert bus_misses.flagged(provenance) == bus_misses.METADATA_FLAGS


def test_stored_code_teaches_the_mapping_expressions(tmp_path):
    def state(job: ET.Element) -> None:
        _custom_code(
            job,
            f"{_LET}data &_OUTPUT;\n   set &_INPUT;\n"
            f"   K = '{_VALUE}';\nrun;\n",
        )
        for fm in job.iter("FeatureMap"):
            _stored(fm).set("StoredText", f"catx('{_VALUE}', DAY_TYPE)")

    written, _ = _parse(
        tmp_path,
        *("--metadata-run", _metadata(tmp_path, "MART_DIM_DAY_TYPE", state)),
    )
    assert "catx('XXXX'" in written
    assert _VALUE not in written


def test_blanking_the_first_word_of_stored_code_keeps_its_line(tmp_path):
    code = (
        "\n\ndata &_OUTPUT;\n   set &_INPUT;\nrun;\n"
        '%let db_pwd = data;\ntitle "it\'s";\n'
    )
    _, provenance = _parse(
        tmp_path,
        "--metadata-run",
        _metadata(
            tmp_path,
            "MART_DIM_DAY_TYPE",
            lambda job: _custom_code(job, code),
        ),
    )
    (statement,) = [
        s for s in provenance["statements"] if "XXXX &_OUTPUT" in s["text"]
    ]
    assert statement["text"].startswith("XXXX &_OUTPUT")
    assert statement["location"]["start_line"] == 3


def test_an_unclosed_comment_in_a_job_hides_no_shared_password(tmp_path):
    code, macros = tmp_path / "code", tmp_path / "macros"
    code.mkdir()
    macros.mkdir()
    (macros / "pull.sas").write_text(f"%macro pull(pw={_VALUE});\n%mend;\n")
    (code / "J.sas").write_text(
        "%let files = /data/in/*;\n%pull()\n"
        f"data MART.C; set SRC.A; KEY = 'bob/{_VALUE}' || ID; run;\n"
    )
    args = ("--code-dir", code, "--macro-dir", macros)
    written, _ = _parse(tmp_path, *args)
    out = tmp_path / "dbt"
    built = _run(dbt_main, *args, "--output", out)
    built += "".join(p.read_text() for p in out.rglob("*") if p.is_file())
    for text in (written, built):
        assert "bob/XXXX" in text
        assert _VALUE not in text


def test_a_shared_file_of_stored_code_teaches_its_password(tmp_path):
    macros = tmp_path / "macros"
    macros.mkdir()
    (macros / "pull.sas").write_text(f"%macro pull(pw={_VALUE});\n%mend;\n")

    def call(job: ET.Element) -> None:
        _custom_code(job, "%pull()\ndata &_OUTPUT;\n   set &_INPUT;\nrun;\n")
        for fm in job.iter("FeatureMap"):
            _stored(fm).set("StoredText", f"catx('{_VALUE}', DAY_TYPE)")

    written, _ = _parse(
        tmp_path,
        *("--macro-dir", macros),
        *("--metadata-run", _metadata(tmp_path, "MART_DIM_DAY_TYPE", call)),
    )
    assert "catx('XXXX'" in written
    assert _VALUE not in written
