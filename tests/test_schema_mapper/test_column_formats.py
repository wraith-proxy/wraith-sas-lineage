"""Format and length of each column reach lineage.db (#217)."""

import json
import sqlite3
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_FACTS = ("format", "format_evidence", "length", "length_evidence")


def _run(command, *args: str) -> None:
    result = CliRunner().invoke(command, list(args))
    assert result.exit_code == 0, result.output


def test_database_holds_the_facts_of_provenance(tmp_path):
    prov, db = tmp_path / "p.json", tmp_path / "lineage.db"
    _run(
        sas_parse,
        "--code-dir",
        str(_BUS / "jobs"),
        "--metadata-run",
        str(next((_BUS / "metadata_run").iterdir())),
        "--estate",
        "bus",
        "--output",
        str(prov),
        "--report",
        str(tmp_path / "r.json"),
    )
    _run(
        sas_map,
        "--provenance",
        str(prov),
        "--db",
        str(db),
        "--contracts-dir",
        str(tmp_path / "contracts"),
        "--gaps",
        str(tmp_path / "gaps.json"),
        "--diff",
        str(tmp_path / "diff.json"),
    )
    columns = json.loads(prov.read_text())["columns"]
    with sqlite3.connect(db) as conn:
        rows = {
            row[0]: row[1:]
            for row in conn.execute(
                f"SELECT id, {', '.join(_FACTS)} FROM columns"
            )
        }
    assert rows == {c["id"]: tuple(c.get(k) for k in _FACTS) for c in columns}
    # both cases occur on the bus: stated, and nothing stated (NULL)
    assert ("DATE9.", "metadata_run", 8, "metadata_run") in rows.values()
    assert (None, None, None, None) in rows.values()
