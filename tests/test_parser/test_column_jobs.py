"""One table that several jobs state differently (#220)."""

import json
import sqlite3
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main
from sas_lineage.schema_mapper.cli import main as sas_map
from sas_lineage.viewer.cli import main as sas_viewer_data

_SAID = ("data_type", "format", "length", "label", "kind")


def _writes(statements: str) -> str:
    return (
        'libname mart "/data/mart";\n'
        "data mart.orders;\n"
        "    set raw.orders;\n"
        f"    {statements}\n"
        "run;\n"
    )


def _run(command, *args: str) -> None:
    result = CliRunner().invoke(command, list(args))
    assert result.exit_code == 0, result.output


def _parse(
    tmp_path: Path, programs: dict[str, str], logs: dict | None = None
) -> dict:
    for folder, suffix, files in (
        ("code", "sas", programs),
        ("logs", "log", logs or {}),
    ):
        (tmp_path / folder).mkdir(parents=True)
        for name, text in files.items():
            (tmp_path / folder / f"{name}.{suffix}").write_text(text)
    out = tmp_path / "p.json"
    _run(
        main,
        *("--code-dir", str(tmp_path / "code")),
        *("--log-dir", str(tmp_path / "logs")),
        *("--estate", "t", "--output", str(out)),
        *("--report", str(tmp_path / "r.json")),
    )
    return json.loads(out.read_text())


def _columns(data: dict) -> dict[str, dict]:
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in data["tables"]
    }
    return {
        f"{tables[c['table_id']]}.{c['name'].upper()}": c
        for c in data["columns"]
    }


def _said(data: dict) -> dict[str, tuple]:
    return {
        name: tuple(column.get(fact) for fact in _SAID)
        for name, column in _columns(data).items()
    }


def test_renaming_a_program_never_changes_what_a_column_is(tmp_path):
    first = _writes("format placed date9.; length code $ 4; keep code placed;")
    second = _writes(
        "format placed ddmmyy10.; length code $ 8; keep code placed;"
    )

    ab = _said(_parse(tmp_path / "ab", {"a": first, "b": second}))
    ba = _said(_parse(tmp_path / "ba", {"b": first, "a": second}))

    assert ab == ba
    # Two writers differ: neither is chosen.
    assert ab["MART.ORDERS.PLACED"] == ("UNKNOWN", None, None, None, "date")
    assert ab["MART.ORDERS.CODE"] == ("CHAR", None, None, None, "text")


_WRITER = _writes("keep placed;")
_READER = (
    'libname mart "/data/mart";\n'
    "data mart.other;\n"
    "    set mart.orders;\n"
    "    keep placed;\n"
    "run;\n"
)


def _listing(format: str) -> str:
    return (
        " Data Set Name        MART.ORDERS\n"
        " #    Variable    Type    Len    Format\n"
        f" 1    placed      Num       8    {format}\n"
    )


def test_the_job_that_writes_the_table_wins_over_one_that_reads(tmp_path):
    for writer, reader in (("a", "b"), ("b", "a")):
        data = _parse(
            tmp_path / writer,
            {writer: _WRITER, reader: _READER},
            {writer: _listing("DATE9."), reader: _listing("DDMMYY10.")},
        )
        placed = _columns(data)["MART.ORDERS.PLACED"]

        assert placed["format"] == "DATE9."
        assert placed["kind"] == "date"
        assert "stated_by_job" not in placed
        assert not [f for f in data["flags"] if f["reason"] == "kind_conflict"]


def _job_names(data: dict) -> dict[str, str]:
    return {j["id"]: j["name"] for j in data["jobs"]}


def test_writers_that_differ_are_all_shown_and_none_chosen(tmp_path):
    data = _parse(
        tmp_path,
        {
            "a": _writes("format placed date9.; keep placed;"),
            "b": _writes("format placed ddmmyy10.; keep placed;"),
        },
    )
    placed = _columns(data)["MART.ORDERS.PLACED"]
    names = _job_names(data)

    assert "format" not in placed or placed["format"] is None
    assert placed["kind"] == "date"
    assert [
        (names[s["job_id"]], s["fact"], s["value"])
        for s in placed["stated_by_job"]
    ] == [("a", "format", "date9."), ("b", "format", "ddmmyy10.")]
    assert not [f for f in data["flags"] if f["reason"] == "kind_conflict"]


_DAYS = _writes("format placed date9.; keep placed;")
_COUNTS = _writes("format placed comma8.; keep placed;")
_CONFLICT = (
    "MART.ORDERS.placed is stated as date (job days: format date9.) and "
    "as number (job counts: format comma8.)"
)


def test_two_kinds_give_none_and_a_flag_that_names_them(tmp_path):
    data = _parse(tmp_path, {"days": _DAYS, "counts": _COUNTS})
    placed = _columns(data)["MART.ORDERS.PLACED"]

    assert placed.get("kind") is None
    assert placed.get("format") is None
    (flag,) = [f for f in data["flags"] if f["reason"] == "kind_conflict"]
    assert flag["ref_id"] == f"column:{placed['id']}"
    assert flag["context"] == _CONFLICT


def test_the_flag_reaches_the_contract_gaps_viewer_and_database(tmp_path):
    _parse(tmp_path, {"days": _DAYS, "counts": _COUNTS})
    doc = str(tmp_path / "p.json")
    out = tmp_path / "mapped"
    out.mkdir()
    _run(
        sas_map,
        *("--provenance", doc, "--db", str(out / "lineage.db")),
        *("--contracts-dir", str(out / "contracts")),
        *("--gaps", str(out / "mapping_gaps.json")),
        *("--diff", str(out / "lineage_diff.json")),
    )
    events = tmp_path / "events.json"
    _run(sas_openlineage, "--input", doc, "--output", str(events))
    view = tmp_path / "view.json"
    _run(sas_viewer_data, "--input", str(events), "--output", str(view))

    contracts = "".join(p.read_text() for p in out.rglob("*.yml"))
    assert "kind_conflict" in contracts
    assert "job counts: format comma8." in contracts
    gaps = json.loads(next(out.rglob("mapping_gaps.json")).read_text())
    assert _CONFLICT in [f["context"] for f in gaps["flagged_columns"]]
    (shown,) = [
        f
        for f in json.loads(view.read_text())["flags"].values()
        if f["reason"] == "kind_conflict"
    ]
    assert shown["context"] == _CONFLICT
    database = sqlite3.connect(next(out.rglob("lineage.db")))
    assert database.execute(
        "SELECT context FROM flags WHERE reason = 'kind_conflict'"
    ).fetchall() == [(_CONFLICT,)]
