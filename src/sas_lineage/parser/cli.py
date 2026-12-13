"""CLI entry point for the SAS Parser (Tool 1)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import click

from sas_lineage.invariants import check_all, to_flags
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.metadata_run import MetadataRunError
from sas_lineage.parser.reconciler import reconcile


@click.command()
@click.option(
    "--code-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Root directory containing all deployed .sas files.",
)
@click.option(
    "--log-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Root directory containing verbose .log files from SAS execution.",
)
@click.option(
    "--metadata-run",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="A promoted metadata run folder (<run_id>/), never a .partial one.",
)
@click.option(
    "--estate",
    default="sas-estate",
    show_default=True,
    help="Estate name to embed in provenance.json metadata.",
)
@click.option(
    "--output",
    default="provenance.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for provenance.json.",
)
@click.option(
    "--report",
    default="parse_report.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for parse_report.json.",
)
@click.option(
    "--excel",
    default=None,
    type=click.Path(exists=True, path_type=Path),
    help="Optional manual mapping .xlsx (source, target, job) to reconcile.",
)
def main(
    code_dir: Path | None,
    log_dir: Path | None,
    metadata_run: Path | None,
    estate: str,
    output: Path,
    report: Path,
    excel: Path | None,
) -> None:
    """Extract lineage from SAS code and logs, emit provenance.json."""
    if code_dir is None and metadata_run is None:
        raise click.UsageError("give --code-dir, --metadata-run, or both")
    builder = ProvenanceBuilder.with_default_extractors(
        code_dir, log_dir, estate=estate, metadata_run=metadata_run
    )

    try:
        provenance = builder.build()
    except MetadataRunError as exc:
        raise click.ClickException(str(exc)) from exc

    if excel:
        tables = {
            t.id: f"{t.libref}.{t.name}".upper()
            for t in provenance.tables
            if not t.is_intermediate
        }
        columns = {
            c.id: f"{tables[c.table_id]}.{c.name}".upper()
            for c in provenance.columns
            if c.table_id in tables
        }
        mapping = {
            (columns[hop.source_column_id], columns[hop.mart_column_id])
            for hop in provenance.lineage_chain
            if hop.source_column_id in columns
            and hop.mart_column_id in columns
        }
        provenance.reconciliation = reconcile(mapping, excel)

    provenance.flags.extend(
        to_flags(check_all(json.loads(provenance.to_json())))
    )
    output.write_text(provenance.to_json())
    click.echo(f"Wrote provenance: {output}")

    parse_report = {
        "job_count": provenance.meta.job_count,
        "flow_count": provenance.meta.flow_count,
        "table_count": len(provenance.tables),
        "column_count": len(provenance.columns),
        "lineage_chain_count": len(provenance.lineage_chain),
        "flag_count": len(provenance.flags),
        "flags_by_reason": dict(
            Counter(f.reason.value for f in provenance.flags)
        ),
        "row_counts": builder.row_counts,
        "reconciliation": {
            "excel_supplied": provenance.reconciliation.excel_supplied,
            "matches": provenance.reconciliation.matches,
            "mismatches": len(provenance.reconciliation.mismatches),
            "parser_only": len(provenance.reconciliation.parser_only),
            "excel_only": len(provenance.reconciliation.excel_only),
        },
    }
    report.write_text(json.dumps(parse_report, indent=2))
    click.echo(f"Wrote report: {report}")
