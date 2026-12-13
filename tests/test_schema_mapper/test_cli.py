"""Tests for sas-map CLI."""

import json
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.schema_mapper.cli import main

_PROVENANCE = {
    "meta": {
        "generated_at": "2026-06-20T00:00:00Z",
        "parser_version": "0.0.1",
        "estate": "test",
        "job_count": 1,
        "flow_count": 0,
    },
    "tables": [
        {
            "id": "tbl_aabbccddeeff",
            "name": "ALL_EMP",
            "libref": "SALESODS",
            "engine": "BASE",
            "path": "/data/ods",
            "layer": "ODS",
            "is_remote": False,
        }
    ],
    "columns": [],
    "jobs": [
        {
            "id": "job_aabb",
            "name": "SALES_LOAD",
            "flow_id": None,
            "frequency": "daily",
            "frequency_evidence": [],
            "owner": None,
            "domain": None,
        }
    ],
    "lineage_chain": [],
    "quality_rules": [],
    "flags": [],
    "reconciliation": {
        "excel_supplied": False,
        "matches": 0,
        "parser_only": [],
        "excel_only": [],
    },
}


def _write_provenance(tmp_path: Path) -> Path:
    p = tmp_path / "p.json"
    p.write_text(json.dumps(_PROVENANCE))
    return p


def test_cli_runs(tmp_path: Path):
    runner = CliRunner()
    p = _write_provenance(tmp_path)
    result = runner.invoke(
        main,
        [
            "--provenance",
            str(p),
            "--db",
            str(tmp_path / "l.db"),
            "--contracts-dir",
            str(tmp_path / "contracts"),
            "--gaps",
            str(tmp_path / "gaps.json"),
        ],
    )
    assert result.exit_code == 0, result.output


def test_cli_writes_db(tmp_path: Path):
    runner = CliRunner()
    p = _write_provenance(tmp_path)
    db = tmp_path / "l.db"
    runner.invoke(
        main,
        [
            "--provenance",
            str(p),
            "--db",
            str(db),
            "--contracts-dir",
            str(tmp_path / "contracts"),
            "--gaps",
            str(tmp_path / "gaps.json"),
        ],
    )
    assert db.exists()


def test_cli_writes_contracts(tmp_path: Path):
    runner = CliRunner()
    p = _write_provenance(tmp_path)
    contracts = tmp_path / "contracts"
    runner.invoke(
        main,
        [
            "--provenance",
            str(p),
            "--db",
            str(tmp_path / "l.db"),
            "--contracts-dir",
            str(contracts),
            "--gaps",
            str(tmp_path / "gaps.json"),
        ],
    )
    assert contracts.exists()
    ymls = list(contracts.glob("*.yml"))
    assert len(ymls) >= 1


def test_cli_writes_gaps(tmp_path: Path):
    runner = CliRunner()
    p = _write_provenance(tmp_path)
    gaps = tmp_path / "gaps.json"
    runner.invoke(
        main,
        [
            "--provenance",
            str(p),
            "--db",
            str(tmp_path / "l.db"),
            "--contracts-dir",
            str(tmp_path / "contracts"),
            "--gaps",
            str(gaps),
        ],
    )
    assert gaps.exists()


def test_cli_replaces_stale_contracts_and_keeps_other_files(tmp_path: Path):
    contracts = tmp_path / "contracts"
    contracts.mkdir()
    stale = contracts / "ODS_GONE.yml"
    stale.write_text("apiVersion: v2.3.0\nkind: DataContract\nname: GONE\n")
    notes = contracts / "notes.yml"
    notes.write_text("owner: me\n")
    CliRunner().invoke(
        main,
        [
            "--provenance",
            str(_write_provenance(tmp_path)),
            "--db",
            str(tmp_path / "l.db"),
            "--contracts-dir",
            str(contracts),
            "--gaps",
            str(tmp_path / "gaps.json"),
        ],
    )
    assert sorted(p.name for p in contracts.iterdir()) == [
        "SALESODS.ALL_EMP.yml",
        "notes.yml",
    ]


def _routing_provenance() -> dict:
    def tbl(n: str) -> dict:
        return {**_PROVENANCE["tables"][0], "id": f"tbl_{n}", "name": n}

    def col(n: str) -> dict:
        return {
            "id": f"col_{n}",
            "table_id": f"tbl_{n}",
            "name": "X",
            "data_type": "NUM",
            "nullable": True,
            "layer": "ODS",
        }

    def hop(n: str, job: str) -> dict:
        return {
            "id": f"lc_{n}",
            "hop_id": f"hop_{n}",
            "mart_column_id": f"col_{n}",
            "source_column_id": f"col_{n}",
            "chain_order": 1,
            "job_id": job,
            "step_name": "SQL_1",
            "step_type": "PROC_SQL",
        }

    def job(n: str, flow: str | None) -> dict:
        return {**_PROVENANCE["jobs"][0], "id": n, "flow_id": flow}

    def flag(ref: str, reason: str = "hand_written_code") -> dict:
        return {
            "id": f"f_{ref}",
            "ref_id": ref,
            "reason": reason,
            "context": "",
            "snippet": "",
        }

    return {
        **_PROVENANCE,
        "tables": [tbl("A"), tbl("B"), tbl("C")],
        "columns": [col("A"), col("B"), col("C")],
        "jobs": [job("j1", "fl1"), job("j2", "fl1"), job("j3", None)],
        "lineage_chain": [hop("A", "j1"), hop("B", "j2"), hop("C", "j3")],
        "flags": [
            flag("job:j1"),
            flag("step:j2#3"),
            flag("flow:fl1"),
            flag("edge:hop_C"),
            flag("job:nowhere"),
        ],
    }


def _contract_flags(tmp_path: Path, data: dict) -> tuple[dict, str]:
    p = tmp_path / "p.json"
    p.write_text(json.dumps(data))
    contracts = tmp_path / "contracts"
    result = CliRunner().invoke(
        main,
        [
            "--provenance",
            str(p),
            "--db",
            str(tmp_path / "l.db"),
            "--contracts-dir",
            str(contracts),
            "--gaps",
            str(tmp_path / "gaps.json"),
            "--diff",
            str(tmp_path / "diff.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    import yaml

    flags = {
        n: yaml.safe_load((contracts / f"SALESODS.{n}.yml").read_text())[
            "lineageFlags"
        ]
        for n in "ABC"
    }
    return flags, result.output


def test_job_step_flow_edge_flags_reach_the_right_contracts(tmp_path: Path):
    flags, _ = _contract_flags(tmp_path, _routing_provenance())
    got = {
        n: {f["ref_id"]: f.get("jobRef") for f in fs}
        for n, fs in flags.items()
    }
    assert got == {
        "A": {"job:j1": "job:j1", "flow:fl1": "job:j1"},
        "B": {"step:j2#3": "job:j2", "flow:fl1": "job:j2"},
        "C": {"edge:hop_C": "job:j3"},
    }


def test_flag_with_no_contract_is_reported_not_dropped(tmp_path: Path):
    _, output = _contract_flags(tmp_path, _routing_provenance())
    assert "1 flag(s) matched no contract" in output
    assert "job:nowhere" in output
