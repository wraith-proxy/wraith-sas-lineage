"""CLI entry point: provenance.json to the trace workbook."""

from __future__ import annotations

import json
from pathlib import Path

import click

from sas_lineage.provenance_input import unreadable
from sas_lineage.trace_export import workbook
from sas_lineage.trace_export.rows import (
    FINAL_HEADINGS,
    HOP_HEADINGS,
    Export,
    UnknownName,
)

# What is read of provenance.json; an older sas-parse wrote no `gaps`.
NEEDED = {
    "tables",
    "columns",
    "jobs",
    "statements",
    "lineage_chain",
    "table_lineage",
    "gaps",
}
NAMED = 10


class Refused(click.ClickException):
    """One line and exit code 2."""

    exit_code = 2


def _unreadable(provenance: Path, error: Exception | None = None) -> Refused:
    """Builds a Refused error for an unreadable provenance file.

    When an error is given, the message also says sas-trace may be at fault and
    includes that error.

    Args:
        provenance: the provenance file that could not be read as expected
        error: the exception that showed the file has an unexpected shape, if
            any

    Returns:
        a Refused error naming the file as unreadable, with the fault note when
        an error is given
    """
    fault = (
        f". If that does not help, sas-trace is at fault: {error!r}"
        if error
        else ""
    )
    return Refused(unreadable(provenance, "sas-trace") + fault)


def _read(provenance: Path, asked: tuple) -> tuple[Export, list, list]:
    """Loads provenance.json and the sheets asked for.

    Args:
        provenance: the provenance.json file written by sas-parse
        asked: the tables, columns and libraries to trace, as one tuple

    Returns:
        the export, the hop rows and the final column rows

    Raises:
        UsageError: when a named table, column or library is not in the export
        Refused: when the file is not the shape sas-parse writes
    """
    try:
        document = json.loads(provenance.read_text("utf-8"))
        if not (isinstance(document, dict) and NEEDED <= document.keys()):
            raise _unreadable(provenance)
        export = Export(document)
        return export, *export.sheets(*asked)
    except UnknownName as unknown:
        raise click.UsageError(
            f"no table, column or library is named {unknown}"
        ) from unknown
    # A shape that is not the one sas-parse writes now.
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise _unreadable(provenance, error) from error


def _say_left_out(names: list[str]) -> None:
    """Reports tables left out of an unfiltered trace.

    Prints nothing when no tables were left out. Lists up to a fixed number of
    names and counts the rest.

    Args:
        names: the names of written tables that a step reads on but that were
            left out
    """
    if not names:
        return
    listed = ", ".join(names[:NAMED])
    if len(names) > NAMED:
        listed += f" and {len(names) - NAMED} more"
    tables = "table that" if len(names) == 1 else "tables that"
    click.echo(
        f"Left out {len(names)} written {tables} a step reads on: {listed}. "
        "--library LIBREF takes every table of a library."
    )


@click.command()
@click.option(
    "--provenance",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="provenance.json written by sas-parse.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Workbook to write (.xlsx).",
)
@click.option(
    "--library",
    "libraries",
    multiple=True,
    help="LIBREF to trace every table of. May be given again.",
)
@click.option(
    "--table",
    "tables",
    multiple=True,
    help="LIBREF.TABLE whose columns to trace. May be given again.",
)
@click.option(
    "--column",
    "columns",
    multiple=True,
    help="LIBREF.TABLE.COLUMN to trace. May be given again.",
)
def main(
    provenance: Path,
    output: Path,
    libraries: tuple[str, ...],
    tables: tuple[str, ...],
    columns: tuple[str, ...],
) -> None:
    """Write the trail of each final column to a workbook, a row per hop.

    \f

    Args:
        provenance: the provenance.json file written by sas-parse to trace from
        output: the workbook path to write, as .xlsx
        libraries: LIBREF names whose every table to trace
        tables: LIBREF.TABLE names whose columns to trace
        columns: LIBREF.TABLE.COLUMN names to trace

    Raises:
        Refused: when the trace would have more rows than one sheet holds
    """  # noqa: D301
    asked = (tables, columns, libraries)
    export, hops, finals = _read(provenance, asked)
    rows = max(len(hops), len(finals))
    if rows > workbook.ROW_LIMIT:
        raise Refused(
            f"{rows} rows are more than the {workbook.ROW_LIMIT} a sheet "
            "holds: narrow the trace with --library or --table"
        )
    workbook.write_workbook(
        output,
        {
            "Hops": (HOP_HEADINGS, hops),
            "Columns": (FINAL_HEADINGS, finals),
        },
    )
    click.echo(f"Wrote {len(hops)} rows for {len(finals)} columns to {output}")
    if not any(asked):
        _say_left_out(export.left_out())
