"""CLI entry point: provenance.json to OpenLineage JobEvents."""

from __future__ import annotations

import json
from pathlib import Path

import click

from sas_lineage.openlineage.events import build_job_events
from sas_lineage.provenance_input import require_fed_by


@click.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to provenance.json (output from sas-parse).",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(path_type=Path),
    help="A .json file (array of events) or a directory (file per job).",
)
def main(input_path: Path, output: Path) -> None:
    """Write one static OpenLineage JobEvent per SAS job.

    \f

    Args:
        input_path: The provenance.json that sas-parse wrote.
        output: A .json file that holds the array of events, or a
            directory that gets one file per job.
    """  # noqa: D301
    document = json.loads(input_path.read_text())
    require_fed_by(document, input_path, "sas-openlineage")
    events = build_job_events(document)
    if output.suffix == ".json":
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(events, indent=2) + "\n")
    else:
        output.mkdir(parents=True, exist_ok=True)
        for event in events:
            path = output / f"{event['job']['name']}.json"
            path.write_text(json.dumps(event, indent=2) + "\n")
    click.echo(f"Wrote {len(events)} JobEvents to {output}")
