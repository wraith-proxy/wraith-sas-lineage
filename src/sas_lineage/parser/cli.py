"""CLI entry point for the SAS Parser (Tool 1)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import click

from sas_lineage.invariants import check_all, to_flags
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.flow_inventory import FlowInventoryError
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
    "--flow-inventory",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=(
        "Flow inventory (.xlsx or .csv: FlowName, JobName, TableName, "
        "Usage). Fills each job's flows; jobs match code files by stem."
    ),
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
    multiple=True,
    type=click.Path(exists=True, path_type=Path),
    help="Manual mapping .xlsx (source, target, job), or a folder of them; "
    "repeat the option for more. Each is reconciled on its own.",
)
def main(
    code_dir: Path | None,
    log_dir: Path | None,
    metadata_run: Path | None,
    flow_inventory: Path | None,
    estate: str,
    output: Path,
    report: Path,
    excel: tuple[Path, ...],
) -> None:
    """Extract lineage from SAS code and logs, emit provenance.json."""
    if code_dir is None and metadata_run is None:
        raise click.UsageError("give --code-dir, --metadata-run, or both")
    builder = ProvenanceBuilder.with_default_extractors(
        code_dir,
        log_dir,
        estate=estate,
        metadata_run=metadata_run,
        flow_inventory=flow_inventory,
    )

    try:
        provenance = builder.build()
    except (MetadataRunError, FlowInventoryError) as exc:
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
        job_names = {j.id: j.name for j in provenance.jobs}
        mapping = {
            (
                job_names[hop.job_id],
                columns[hop.source_column_id],
                columns[hop.mart_column_id],
            )
            for hop in provenance.lineage_chain
            if hop.source_column_id in columns
            and hop.mart_column_id in columns
        }
        inventory_tables = provenance.reconciliation.inventory_tables
        provenance.reconciliation = reconcile(
            mapping, excel, known_jobs=job_names.values()
        )
        provenance.reconciliation.inventory_tables = inventory_tables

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
            "workbooks": len(provenance.reconciliation.workbooks),
            "unmatched_workbooks": len(
                provenance.reconciliation.unmatched_workbooks
            ),
            "workbook_conflicts": len(
                provenance.reconciliation.workbook_conflicts
            ),
        },
    }
    diff = provenance.reconciliation.inventory_tables
    if diff is not None:
        parse_report["reconciliation"]["inventory_tables"] = {
            "matches": diff["matches"],
            "inventory_only": len(diff["inventory_only"]),
            "parser_only": len(diff["parser_only"]),
        }
    if builder.inventory_report is not None:
        parse_report["flow_inventory"] = builder.inventory_report
    report.write_text(json.dumps(parse_report, indent=2))
    click.echo(f"Wrote report: {report}")
