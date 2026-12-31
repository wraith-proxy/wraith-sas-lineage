"""Words the parts share."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sas_lineage.translator.steps import Step

if TYPE_CHECKING:
    from sas_lineage.translator.steps import Stub


def origin(step: Step | Stub) -> str:
    """Return the place in the SAS source where a step sits.

    Args:
        step: The translated step or Stub whose origin is wanted.

    Returns:
        The place the step has in its source file.
    """
    return step.place


def fault(error: Exception) -> str:
    """Return a one-line description of an error, naming its class.

    A report line says what went wrong and where, without a traceback
    that a reader has to unpick.

    Args:
        error: The exception that stopped the work.

    Returns:
        The class name of the error, a colon, and its message.
    """
    return f"{type(error).__name__}: {error}"
