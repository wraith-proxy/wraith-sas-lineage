import runpy
from pathlib import Path

tick = runpy.run_path(str(Path(__file__).parents[1] / "docs/agents/gitea.py"))[
    "tick"
]


def test_tick_marks_only_the_closed_ticket():
    body = "- [ ] #4 a\n- [ ] #48 b\n- [x] #5 c\n"
    assert tick(body, 4) == "- [x] #4 a\n- [ ] #48 b\n- [x] #5 c\n"
    assert tick(body, 48) == "- [ ] #4 a\n- [x] #48 b\n- [x] #5 c\n"
    assert tick(body, 5) == body
