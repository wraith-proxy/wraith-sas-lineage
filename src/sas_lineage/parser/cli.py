"""CLI entry point for the SAS Parser (Tool 1)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import click

from sas_lineage.invariants import check_all, to_flags
from sas_lineage.parser import gap_answers as answers
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.columns_export import ColumnsExportError
from sas_lineage.parser.flow_inventory import FlowInventoryError
from sas_lineage.parser.metadata_run import MetadataRunError
from sas_lineage.parser.reconciler import reconcile
from sas_lineage.secrets import blank, blank_all
from sas_lineage.temporary import permanent_only

_NOT_APPLIED = {
    "stale": "no longer applies",
    "not_needed": "is not needed",
    "refused": "is refused",
}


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
    "--columns",
    "columns_file",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=(
        "Export of dictionary.columns (.csv, .tsv, .txt or .xlsx): the "
        "columns of existing tables."
    ),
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
    "--macro-dir",
    "macro_dirs",
    multiple=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of shared macros, searched in the order given; repeatable.",
)
@click.option(
    "--gap-answers",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Answers a person gave to Gaps (schema: gap_answers.json).",
)
@click.option(
    "--show-gap",
    metavar="GAP_ID",
    help="Print what is needed to answer one Gap; write no file.",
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
    columns_file: Path | None,
    flow_inventory: Path | None,
    macro_dirs: tuple[Path, ...],
    gap_answers: Path | None,
    show_gap: str | None,
    estate: str,
    output: Path,
    report: Path,
    excel: tuple[Path, ...],
) -> None:
    """Extract lineage from SAS code and logs, emit provenance.json.

    Writes provenance.json and parse_report.json, unless --show-gap is
    given: that prints what one Gap needs and writes no file. Exits 1
    when a program failed, after the lineage of the others is written.

    \f
    Args:
        code_dir: Root folder of the deployed .sas files, or None.
        log_dir: Root folder of the verbose .log files, or None.
        metadata_run: A promoted metadata run folder, or None.
        columns_file: Columns export of existing tables, or None.
        flow_inventory: Flow inventory giving each job's flows, or None.
        macro_dirs: Folders of shared macros, searched in the order given.
        gap_answers: Answers a person gave to Gaps, or None.
        show_gap: The Gap ID to explain, or None.
        estate: Estate name embedded in the provenance metadata.
        output: Path to write provenance.json to.
        report: Path to write parse_report.json to.
        excel: Manual mapping workbooks or folders, each reconciled alone.

    Raises:
        click.UsageError: When neither code_dir nor metadata_run is given.
        click.ClickException: When a run, inventory, columns export or gap
            answer file is invalid.
    """  # noqa: D301
    if code_dir is None and metadata_run is None:
        raise click.UsageError("give --code-dir, --metadata-run, or both")
    builder = ProvenanceBuilder.with_default_extractors(
        code_dir,
        log_dir,
        estate=estate,
        metadata_run=metadata_run,
        flow_inventory=flow_inventory,
        macro_dirs=macro_dirs,
        columns_file=columns_file,
    )

    builder.gap_answers = gap_answers
    try:
        provenance = builder.build()
        if show_gap:
            click.echo(
                answers.show(
                    builder.assembly,
                    builder.run_code,
                    builder.gaps_found,
                    show_gap,
                )
            )
            _tell_failures(builder)
            return
    except (
        MetadataRunError,
        FlowInventoryError,
        ColumnsExportError,
        answers.GapAnswerError,
    ) as exc:
        raise click.ClickException(blank(str(exc))) from exc

    if excel:
        tables = {
            t.id: f"{t.libref}.{t.name}".upper()
            for t in provenance.tables
            if not t.is_intermediate
        }
        columns = {
            c.id: f"{tables[c.table_id]}.{c.name}".upper()
            for c in provenance.columns
            # A Column family is no real column to compare.
            if c.table_id in tables and not c.family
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
    # built once: the hops of a long step make it large
    written = provenance.to_json()
    output.write_text(written)
    click.echo(blank(f"Wrote provenance: {output}"))

    parse_report = {
        "job_count": provenance.meta.job_count,
        "flow_count": provenance.meta.flow_count,
        "table_count": len(provenance.tables),
        "column_count": len(provenance.columns),
        "lineage_chain_count": len(
            permanent_only(json.loads(written))["lineage_chain"]
        ),
        "flag_count": len(provenance.flags),
        "flags_by_reason": dict(
            Counter(f.reason.value for f in provenance.flags)
        ),
        "gap_count": len(provenance.gaps),
        "gaps_by_reason": dict(
            Counter(g.reason.value for g in provenance.gaps)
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
    if builder.failures:
        parse_report["failed_programs"] = [
            {"program": f.program, "job": f.job_id, "error": f.what}
            for f in builder.failures.values()
        ]
    if builder.inventory_report is not None:
        parse_report["flow_inventory"] = builder.inventory_report
    if builder.followed_steps or builder.left_steps:
        parse_report["data_steps"] = {
            "followed": builder.followed_steps,
            "left_to_other_readers": dict(sorted(builder.left_steps.items())),
        }
    if builder.unread_writes:
        parse_report["unread_unsettled_writes"] = [
            write.report() for write in builder.unread_writes
        ]
    if gap_answers:
        parse_report["gap_answers"] = builder.answer_report
    for told in builder.answer_report:
        if told["state"] in _NOT_APPLIED:
            keys = ("job", "table", "column", "macro_variable")
            kind = "columns" if "table" in told else "macro value"
            what = ".".join(told[k] for k in keys if told.get(k))
            click.echo(
                blank(
                    f"Gap answer {told['answer']} "
                    f"{_NOT_APPLIED[told['state']]}: {what} "
                    f"({told.get('reason', kind)}): {told['why']}"
                )
            )
    report.write_text(json.dumps(blank_all(parse_report), indent=2))
    click.echo(blank(f"Wrote report: {report}"))
    _tell_failures(builder)


def _tell_failures(builder: ProvenanceBuilder) -> None:
    """Name each failed program, then exit 1 if any program failed.

    The lines show which programs left no lineage in the output.

    Args:
        builder: The builder that ran the parse, holding its failures.

    Raises:
        SystemExit: With code 1, when at least one program failed.
    """
    if not builder.failures:
        return
    for failed in builder.failures.values():
        click.echo(blank(f"failed: {failed.program}: {failed.what}"))
    click.echo(
        f"{len(builder.failures)} program(s) failed; the lineage of the "
        "others is written"
    )
    raise SystemExit(1)
