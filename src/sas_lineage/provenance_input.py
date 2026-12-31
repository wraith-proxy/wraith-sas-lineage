"""What a command says of a provenance.json it cannot read."""

from pathlib import Path

import click


def unreadable(provenance: Path, command: str) -> str:
    """Return the error text for an unreadable provenance file.

    Args:
        provenance: Path of the provenance.json file that cannot be read.
        command: Name of the command that cannot read the file.

    Returns:
        Message telling the user to run sas-parse again.
    """
    return (
        f"{provenance} is not a provenance.json that {command} can read "
        "(it may be from an older sas-parse): run sas-parse again"
    )


def require_fed_by(document: dict, provenance: Path, command: str) -> None:
    """Refuse provenance files whose hops lack fed_by.

    A file written before each hop recorded the writes it reads has no fed_by,
    so the trail cannot show what feeds each hop.

    Args:
        document: Parsed contents of the provenance.json file.
        provenance: Path of the provenance.json file, named in the error.
        command: Name of the command that refuses the file.

    Raises:
        ClickException: Raised when any hop in lineage_chain lacks fed_by.
    """
    if any("fed_by" not in row for row in document["lineage_chain"]):
        raise click.ClickException(unreadable(provenance, command))
