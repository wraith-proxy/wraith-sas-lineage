"""Steps where two columns feed each other: the paths from a source to a
column double with each step, the events must not."""

import json
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage import column_lineage
from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse


def _program(steps: int) -> str:
    code = (
        "libname raw '/data/raw';\n"
        "libname mart '/data/mart';\n"
        "data work.s0; set raw.trips(keep=fare tip); run;\n"
    )
    for i in range(1, steps + 1):
        code += (
            f"data work.s{i};\n"
            f"  set work.s{i - 1}(rename=(fare=f tip=t));\n"
            "  fare = f + t;\n"
            "  tip = f - t;\n"
            "  keep fare tip;\n"
            "run;\n"
        )
    return code + f"data mart.totals; set work.s{steps}; run;\n"


def _fields(folder: Path, steps: int) -> dict[str, dict]:
    return _events_fields(folder, _program(steps))


def _events_fields(folder: Path, program: str) -> dict[str, dict]:
    """Column of mart.totals to source column to its transformations."""
    (folder / "code").mkdir()
    (folder / "code" / "job.sas").write_text(program)
    for command, args in (
        (
            sas_parse,
            ["--code-dir", str(folder / "code"), "--estate", "x"]
            + ["--output", str(folder / "p.json")]
            + ["--report", str(folder / "r.json")],
        ),
        (
            sas_openlineage,
            ["--input", str(folder / "p.json")]
            + ["--output", str(folder / "events.json")],
        ),
    ):
        result = CliRunner().invoke(command, args)
        assert result.exit_code == 0, result.output
    (event,) = json.loads((folder / "events.json").read_text())
    (output,) = event["outputs"]
    return {
        name: {i["field"]: i["transformations"] for i in field["inputFields"]}
        for name, field in output["facets"]["columnLineage"]["fields"].items()
    }


def test_few_paths_are_each_listed(tmp_path):
    fields = _fields(tmp_path, 4)

    for sources in fields.values():
        assert sorted(sources) == ["fare", "tip"]
        for transformations in sources.values():
            assert len(transformations) == 8
            assert not any("pathsMerged" in t for t in transformations)
            assert len({t["description"] for t in transformations}) == 8


@pytest.mark.parametrize("steps", [5, 30])
def test_many_paths_are_merged_into_every_hop_once(tmp_path, steps):
    calls = 0

    def count(frame, event, arg):
        nonlocal calls
        if event == "call" and frame.f_code.co_filename == walker:
            calls += 1
            # Walked one by one, 30 steps are over a thousand million paths.
            assert calls <= 200 * steps, "the paths are walked one by one"

    walker = column_lineage.__file__
    before = sys.getprofile()
    sys.setprofile(count)
    try:
        fields = _fields(tmp_path, steps)
    finally:
        sys.setprofile(before)

    assert sorted(fields) == ["fare", "tip"]
    for name, sources in fields.items():
        assert sorted(sources) == ["fare", "tip"]
        for source, transformations in sources.items():
            (merged,) = transformations
            assert merged["pathsMerged"] is True
            hops = [(h["step"], h["logic"]) for h in merged["hopStatements"]]
            # The copy into s0, both expressions of each step but the last,
            # the last step's one for this column and the copy out.
            assert len(hops) == len(set(hops)) == 2 * steps + 1
            assert hops[0][1] == source
            assert hops[-1][1] == name
            assert (
                merged["statementId"]
                == (merged["hopStatements"][-1]["statementId"])
            )
            assert all("statementId" in h for h in merged["hopStatements"])


def _wide_program(columns: int, steps: int) -> str:
    """Each column of each step is made from every column of the one
    before."""
    names = [f"c{i}" for i in range(columns)]
    renames = " ".join(f"c{i}=p{i}" for i in range(columns))
    total = " + ".join(f"p{i}" for i in range(columns))
    keep = " ".join(names)
    code = (
        "libname raw '/data/raw';\n"
        "libname mart '/data/mart';\n"
        f"data work.s0; set raw.trips(keep={keep}); run;\n"
    )
    for i in range(1, steps + 1):
        code += f"data work.s{i};\n  set work.s{i - 1}(rename=({renames}));\n"
        code += "".join(f"  {name} = {total};\n" for name in names)
        code += f"  keep {keep};\nrun;\n"
    return code + f"data mart.totals; set work.s{steps}; run;\n"


def test_a_wide_step_lists_every_source(tmp_path):
    fields = _events_fields(tmp_path, _wide_program(8, 3))

    assert len(fields) == 8
    for sources in fields.values():
        assert sorted(sources) == [f"c{i}" for i in range(8)]
