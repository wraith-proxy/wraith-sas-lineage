"""CI steps can read the release tokens, so each action is one commit."""

import re
from pathlib import Path

import pytest

_WORKFLOWS = Path(__file__).parents[1] / ".gitea" / "workflows"


@pytest.mark.parametrize(
    "workflow", sorted(_WORKFLOWS.glob("*.y*ml")), ids=lambda p: p.name
)
def test_every_action_is_named_by_its_commit(workflow):
    used = re.findall(r"uses:\s*(\S+)", workflow.read_text())
    assert [u for u in used if not re.search(r"@[0-9a-f]{40}$", u)] == []
