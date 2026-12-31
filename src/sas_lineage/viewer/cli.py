"""CLI entry point: OpenLineage JSON to the viewer's data file."""

from __future__ import annotations

import json
from pathlib import Path

import click

from sas_lineage.provenance_input import require_fed_by
from sas_lineage.viewer.data import build_viewer_data


@click.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="OpenLineage events file written by sas-openlineage.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Viewer data JSON to write.",
)
def main(input_path: Path, output: Path) -> None:
    """Write the search index and reach lists the viewer page loads.

    With a provenance.json beside the events file, the WORK trails too.

    \f

    Args:
        input_path: OpenLineage events file written by sas-openlineage.
        output: Viewer data JSON to write.
    """  # noqa: D301
    beside = input_path.with_name("provenance.json")
    provenance = None
    if beside.is_file():
        provenance = json.loads(beside.read_text())
        require_fed_by(provenance, beside, "sas-viewer-data")
    data = build_viewer_data(
        json.loads(input_path.read_text()), provenance=provenance
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    click.echo(f"Wrote viewer data for {len(data['nodes'])} nodes to {output}")
