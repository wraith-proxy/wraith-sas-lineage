"""CLI entry point for the Schema Mapper (Tool 2)."""

from __future__ import annotations

import json
from pathlib import Path

import click
import yaml

from sas_lineage.provenance_input import require_fed_by
from sas_lineage.schema_mapper.diff import generate_diff_report
from sas_lineage.schema_mapper.enrich import load_owners, load_quality_rules
from sas_lineage.schema_mapper.gaps import generate_gaps_report
from sas_lineage.schema_mapper.loader import ProvenanceLoader
from sas_lineage.schema_mapper.odcs import write_contracts
from sas_lineage.schema_mapper.servers import (
    Servers,
    ServersError,
    load_servers,
)


@click.command()
@click.option(
    "--provenance",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Path to provenance.json (output from sas-parse).",
)
@click.option(
    "--db",
    default="lineage.db",
    show_default=True,
    type=click.Path(path_type=Path),
    help="SQLite database output path for lineage queries.",
)
@click.option(
    "--contracts-dir",
    default="contracts",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Directory for generated ODCS YAML contracts.",
)
@click.option(
    "--gaps",
    default="mapping_gaps.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path for the gaps report.",
)
@click.option(
    "--diff",
    default="lineage_diff.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path for the intended-vs-executed lineage diff report.",
)
@click.option(
    "--owners",
    default=None,
    type=click.Path(exists=True, path_type=Path),
    help="Optional owner/domain CSV (job,owner,domain).",
)
@click.option(
    "--params",
    default=None,
    type=click.Path(exists=True, path_type=Path),
    help="Optional quality CSV (job,rule_name,rule_definition,column_id).",
)
@click.option(
    "--servers",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Optional CSV of where each library lives "
    "(libref,server,type,project,dataset,database,schema).",
)
def main(
    provenance: Path,
    db: Path,
    contracts_dir: Path,
    gaps: Path,
    diff: Path,
    owners: Path | None,
    params: Path | None,
    servers: Path | None,
) -> None:
    """Load provenance into a database and generate ODCS data contracts.

    \f

    Args:
        provenance: Path to the provenance.json written by sas-parse.
        db: SQLite database path for lineage queries.
        contracts_dir: Directory for the generated ODCS YAML contracts.
        gaps: Path for the gaps report.
        diff: Path for the intended-versus-executed lineage diff report.
        owners: Optional owner and domain CSV, applied to matching jobs.
        params: Optional quality rules CSV, replacing the provenance's quality
            rules.
        servers: Optional CSV of where each library lives.
    """  # noqa: D301
    data = json.loads(provenance.read_text())
    require_fed_by(data, provenance, "sas-map")

    where = _load_servers(servers, data) if servers else None

    skipped_owners: list[dict] = []
    if owners:
        owner_map, skipped_owners = load_owners(owners, data.get("jobs", []))
        for job in data.get("jobs", []):
            manual = owner_map.get(job["name"])
            if manual:
                job["owner"] = manual["owner"]
                job["domain"] = manual["domain"]

    skipped_rules: list[dict] = []
    if params:
        data["quality_rules"], skipped_rules = load_quality_rules(
            params, data.get("jobs", [])
        )

    loader = ProvenanceLoader(db)
    loader.connect()
    loader.load(data)
    loader.close()
    click.echo(f"Loaded into database: {db}")

    _remove_old_contracts(contracts_dir)
    written = write_contracts(data, contracts_dir, where)
    for path in written.paths:
        click.echo(f"  contract: {path}")

    if written.unplaced_flags:
        click.echo(
            f"{len(written.unplaced_flags)} flag(s) matched no contract:"
        )
        for f in written.unplaced_flags:
            click.echo(f"  {f['ref_id']} ({f['reason']})")

    for libref in written.unserved:
        click.echo(
            f"no server for library {libref}: no row of the servers file "
            "names it, and there is no `*` row"
        )

    for name, skipped in (
        ("owners", skipped_owners),
        ("params", skipped_rules),
    ):
        if skipped:
            click.echo(
                f"{len(skipped)} row(s) of the {name} file skipped: "
                "see the gaps report"
            )

    generate_gaps_report(
        data, gaps, written.unplaced_rules, skipped_owners, skipped_rules
    )
    click.echo(f"Wrote gaps report: {gaps}")

    generate_diff_report(data, diff)
    click.echo(f"Wrote lineage diff: {diff}")


def _load_servers(path: Path, data: dict) -> Servers:
    """Loads the servers file for the librefs in the provenance.

    Args:
        path: Path to the servers CSV.
        data: Parsed provenance data whose tables name the librefs to check.

    Returns:
        Servers mapping of each library in the provenance data.

    Raises:
        BadParameter: When the servers file is invalid for the librefs in the
            data.
    """
    librefs = {t["libref"] for t in data.get("tables", [])}
    try:
        return load_servers(path, librefs)
    except ServersError as error:
        raise click.BadParameter(
            f"{path}: {error}", param_hint="'--servers'"
        ) from None


def _remove_old_contracts(contracts_dir: Path) -> None:
    """Deletes contract files left by an earlier run.

    A rerun rewrites every contract: one left from an earlier run would
    describe a table the estate may no longer have. Other files stay.

    Args:
        contracts_dir: Directory whose DataContract YAML files are checked.
    """
    for path in contracts_dir.glob("*.yml"):
        try:
            doc = yaml.safe_load(path.read_text())
        except yaml.YAMLError:
            continue
        if isinstance(doc, dict) and doc.get("kind") == "DataContract":
            path.unlink()
