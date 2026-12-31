"""How much of the bus estate's lineage is found, scored on every run.

    uv run pytest tests/test_trace_score.py

The trace of every mart column is compared with the answer key, back to its
ultimate source; `trace_score` holds the definitions. The score is printed at
the end of every run. `trace_score.json` records each number as [found,
missed], and the invented hops: fewer found, more missed or more invented
fails; the other way warns, so record it. A column with no source in the key
(a generated date, a literal) has no hops: it is its own ultimate source, and
counts when the output has the column.
"""

import json
import warnings
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from tests import bus_misses
from tests.trace_score import (
    Trace,
    _feeders,
    _walk,
    behind_macro,
    check,
    describe,
    file_ref,
    read_trace,
    score,
)

FIXTURES = Path(__file__).parent / "fixtures"
BUS = FIXTURES / "bus"
BORROWED = FIXTURES / "borrowed"
RECORDED = Path(__file__).parent / "trace_score.json"
INPUTS = {
    "code only": [],
    "every input": [
        *("--log-dir", BUS / "logs"),
        *("--metadata-run", next((BUS / "metadata_run").iterdir())),
        *("--excel", BUS / "bus_mapping_spec.xlsx"),
        *("--flow-inventory", BUS / "flow_inventory" / "flow_inventory.csv"),
    ],
}
# The public programs: what others wrote, with no answer key.
PROGRAMS = {
    "enlighten-apply": BORROWED / "enlighten-apply",
    "sas-lexer samples": BORROWED
    / "sas-lexer/crates/sas-lexer/src/lexer/tests/samples",
}

# A hand-worked estate: `X` is carried all the way, the hop behind `Y` is
# the one a tool loses, `D` is generated, `SK` is kept from the last run.
KEY = {
    "jobs": {
        "ODS_A": {
            "columns": [
                {"to": "ODS.A.X", "from": ["SRC.T.X"]},
                {"to": "ODS.A.Y", "from": ["SRC.T.Y"]},
            ]
        },
        "MART_B": {
            "columns": [
                {"to": "MART.B.X", "from": ["ODS.A.X"]},
                {"to": "MART.B.Y", "from": ["ODS.A.Y"]},
                {"to": "MART.B.D", "from": []},
                {"to": "MART.B.SK", "from": ["MART.B.SK"]},
            ]
        },
    }
}
# Every hop of KEY, each with its Statement.
ALL = {
    ("ODS_A", "SRC.T.X", "ODS.A.X"): True,
    ("ODS_A", "SRC.T.Y", "ODS.A.Y"): True,
    ("MART_B", "ODS.A.X", "MART.B.X"): True,
    ("MART_B", "ODS.A.Y", "MART.B.Y"): True,
    ("MART_B", "MART.B.SK", "MART.B.SK"): True,
}
LOST = ("ODS_A", "SRC.T.Y", "ODS.A.Y")


COLUMNS = {
    *("SRC.T.X", "SRC.T.Y", "ODS.A.X", "ODS.A.Y"),
    *("MART.B.X", "MART.B.Y", "MART.B.D", "MART.B.SK"),
}


def scored(hops: dict, columns: set = COLUMNS) -> dict:
    return score(KEY, Trace(hops, columns))


def test_the_whole_trail_scores_in_full():
    assert scored(ALL) == {
        "hops": (5, 5),
        "fully traced": (4, 4),
        "right source": (4, 4),
        "invented": 0,
    }


def test_a_break_counts_only_the_hops_the_tool_lacks():
    tool = {hop: stated for hop, stated in ALL.items() if hop != LOST}

    assert scored(tool) == {
        "hops": (4, 5),
        "fully traced": (3, 4),
        "right source": (3, 4),
        "invented": 0,
    }


def test_a_hop_without_its_statement_leads_back_but_is_not_found():
    assert scored(ALL | {LOST: False}) == {
        "hops": (4, 5),
        "fully traced": (3, 4),
        "right source": (4, 4),
        "invented": 0,
    }


def test_a_gap_on_the_trail_means_not_fully_traced():
    """Every hop is there, but the tool itself says one more is missing."""
    now = score(KEY, Trace(ALL, COLUMNS, {"ODS.A.Y"}))

    assert now == {
        "hops": (5, 5),
        "fully traced": (3, 4),
        "right source": (4, 4),
        "invented": 0,
    }


def test_a_gap_the_key_calls_right_must_be_shown():
    """SAS cannot tell `Y`'s source from the code: saying so is right."""
    mart = KEY["jobs"]["MART_B"] | {
        "gaps": [{"to": "MART.B.Y", "variable": "v"}]
    }
    key = {"jobs": KEY["jobs"] | {"MART_B": mart}}

    shown = score(key, Trace(ALL, COLUMNS, {"MART.B.Y"}))
    silent = score(key, Trace(ALL, COLUMNS))
    unnamed = score(key, Trace(ALL, COLUMNS, {"MART.B.Y", "ODS.A.X"}))

    assert shown["fully traced"] == (4, 4)
    assert silent["fully traced"] == (3, 4)
    # A Gap the key does not name, on the trail of `MART.B.X`, still spoils.
    assert unnamed["fully traced"] == (3, 4)


def test_a_gap_off_every_trail_does_not_count():
    now = score(KEY, Trace(ALL, COLUMNS, {"SRC.T.OTHER"}))

    assert now["fully traced"] == (4, 4)


def test_saying_nothing_of_gaps_never_makes_a_lost_hop_found():
    tool = {hop: stated for hop, stated in ALL.items() if hop != LOST}

    assert score(KEY, Trace(tool, COLUMNS, set())) == scored(tool)


def test_an_invented_hop_is_counted_and_spoils_the_trail():
    now = scored(ALL | {("MART_B", "ODS.A.Y", "MART.B.D"): True})

    assert now["invented"] == 1
    assert now["hops"] == (5, 5)
    assert now["fully traced"] == (3, 4)
    assert now["right source"] == (3, 4)


def test_a_hop_off_every_trail_is_not_invented():
    now = scored(ALL | {("MART_B", "ODS.A.Y", "STG.OFF.Z"): True})

    assert now["invented"] == 0


def test_a_column_the_tool_does_not_have_is_not_scored_as_right():
    """`D` has no hop to lose: it must still be in the output."""
    now = scored(ALL, COLUMNS - {"MART.B.D"})

    assert now["fully traced"] == (3, 4)
    assert now["right source"] == (3, 4)


def test_an_empty_output_scores_nothing():
    assert scored({}, set()) == {
        "hops": (0, 5),
        "fully traced": (0, 4),
        "right source": (0, 4),
        "invented": 0,
    }


def test_the_line_says_what_lies_behind_a_macro_not_supplied():
    """`Y` is lost behind `ODS.A`, which a macro that was not given writes;
    `X` goes that way too and is traced."""
    tool = {hop: stated for hop, stated in ALL.items() if hop != LOST}
    trace = Trace(tool, COLUMNS, set(), {"ODS.A"})

    behind = behind_macro(KEY, trace)

    assert behind == 1
    assert describe("code only", score(KEY, trace), behind).endswith(
        "untraced behind a macro not supplied 1 of 1"
    )


def test_a_column_the_tool_never_saw_ends_at_itself():
    """A generated column carried to a mart: losing that hop is not right."""
    key = {
        "jobs": {
            "MART_A": {"columns": [{"to": "MART.A.D", "from": []}]},
            "MART_B": {"columns": [{"to": "MART.B.D", "from": ["MART.A.D"]}]},
        }
    }

    now = score(key, Trace({}, {"MART.A.D", "MART.B.D"}))

    assert now["right source"] == (1, 2)


THEN = {"hops": [4, 1], "fully traced": [3, 1], "invented": 1}
SAME = {"hops": (4, 5), "fully traced": (3, 4), "invented": 1}


def test_the_recorded_score_passes():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        check("tiny", SAME, THEN)


@pytest.mark.parametrize(
    ("changed", "message"),
    [
        ({"hops": (3, 4)}, "hops 3 of 4"),
        # More found, and more lost: a gain does not hide a loss.
        ({"hops": (9, 11)}, "hops 9 of 11"),
        ({"invented": 2}, "invented hops 2"),
    ],
)
def test_a_fall_a_new_miss_or_a_new_invention_fails(changed, message):
    with pytest.raises(AssertionError, match=message):
        check("tiny", SAME | changed, THEN)


@pytest.mark.parametrize(
    "changed",
    [{"hops": (5, 6)}, {"fully traced": (4, 4)}, {"invented": 0}],
)
def test_a_rise_warns(changed):
    with pytest.warns(UserWarning, match="record it"):
        check("tiny", SAME | changed, THEN)


@pytest.mark.parametrize(
    ("path", "ref"),
    [
        ("/landing/naptan_stops_20261212.csv", "FILE:STOPS"),
        (
            "/landing/naptan_stops_%sysfunc(today(), yymmddn8.).csv",
            "FILE:STOPS",
        ),
        ("/landing/noc_operators.csv", "FILE:OPERATORS"),
        ("/tmp/x/naptan_stops_rejects_OLD.csv", None),
        ("/tmp/x/naptan_stops_20261212.csv.bak", None),
        ("/tmp/x/noc_operators_old.csv", None),
    ],
)
def test_a_file_is_matched_by_its_whole_name(path, ref):
    assert file_ref(path) == ref


def parse(code_dir: Path, out: Path, extra: list):
    args = ["--code-dir", code_dir, *extra]
    args += ["--output", out / "p.json", "--report", out / "r.json"]
    return CliRunner().invoke(sas_parse, [str(a) for a in args])


@pytest.fixture(scope="module")
def bus(tmp_path_factory) -> dict[str, dict]:
    """The tool's trace of the bus estate, for each set of inputs."""
    found = {}
    for name, extra in INPUTS.items():
        out = tmp_path_factory.mktemp("trace")
        done = parse(BUS / "jobs", out, ["--estate", "bus", *extra])
        assert done.exit_code == 0, done.output
        found[name] = read_trace(json.loads((out / "p.json").read_text()))
    return found


def test_hops_are_read_through_work_tables_and_files(bus):
    """Facts from the job code: a load from a landing file, and a key
    looked up through the work tables of the fact job."""
    for trace in bus.values():
        hops = trace.hops
        assert hops[
            "RAW_LOAD_STOPS",
            "FILE:STOPS.ATCO_CODE",
            "RAW.NAPTAN_STOPS.ATCO_CODE",
        ]
        assert hops[
            "MART_FACT_JOURNEY",
            "MART.DIM_DATE.DATE_SK",
            "MART.FACT_JOURNEY.DATE_SK",
        ]
        assert all("WORK." not in ref for _, *ends in hops for ref in ends)


def test_a_missing_macro_leaves_the_columns_behind_it_untraced(bus):
    """`%agency_label(table=STG.ROUTES)` is not supplied: with code alone
    every column that comes through STG.ROUTES is in doubt, and a log that
    shows the macro settles it."""
    assert {
        "STG.ROUTES.LINE_NAME",
        "ODS.LINE.LINE_NAME",
        "MART.DIM_LINE.LINE_NAME",
    } <= bus["code only"].gaps
    assert "MART.DIM_STOP.STOP_NAME" not in bus["code only"].gaps
    assert "MART.DIM_LINE.LINE_NAME" not in bus["every input"].gaps


@pytest.mark.parametrize(
    ("inputs", "hidden"), [("code only", "STG.ROUTES."), ("every input", "-")]
)
def test_only_a_trail_with_a_break_shows_a_gap(bus, inputs, hidden):
    """A mart column whose every hop is found shows a Gap only when the
    macro that was not supplied is behind it. A date, a counter or a key the
    code makes is no Gap."""
    key = json.loads((BUS / "expected_lineage.json").read_text())
    truth = [
        (job, source, column["to"])
        for job, spec in key["jobs"].items()
        for column in spec["columns"]
        for source in column["from"]
    ]
    feeders = _feeders(truth)
    trace = bus[inputs]
    right = {g["to"] for s in key["jobs"].values() for g in s.get("gaps", ())}
    if inputs == "every input":
        right |= {
            f"{table}.{column}"
            for table, column, reason in bus_misses.GAPS_NOT_IN_KEY
            if reason == "no_statement"
        }
    found = {hop for hop, stated in trace.hops.items() if stated}
    for mart in {t for j, _, t in truth if j.startswith("MART_")}:
        reached, _ = _walk(mart, feeders)
        if {hop for hop in truth if hop[2] in reached} <= found:
            behind = any(ref.startswith(hidden) for ref in reached)
            assert (mart in trace.gaps) == (behind or mart in right), mart


@pytest.mark.parametrize("inputs", INPUTS)
def test_the_bus_trace_does_not_fall(bus, inputs, record_property):
    key = json.loads((BUS / "expected_lineage.json").read_text())
    now = score(key, bus[inputs])

    behind = behind_macro(key, bus[inputs])
    record_property("trace score", describe(inputs, now, behind))
    check(inputs, now, json.loads(RECORDED.read_text())[inputs])


def test_the_public_programs_are_reported_and_never_fail(
    tmp_path, record_property
):
    for name, folder in PROGRAMS.items():
        out = tmp_path / name
        out.mkdir()
        done = parse(folder, out, [])
        if done.exit_code:
            warnings.warn(f"{name}: not measured, {done.exception!r}")
            continue
        provenance = json.loads((out / "p.json").read_text())
        tables = {
            t["id"] for t in provenance["tables"] if not t["is_intermediate"]
        }
        table_of = {c["id"]: c["table_id"] for c in provenance["columns"]}
        traced = {
            table_of[row["mart_column_id"]]
            for row in provenance["lineage_chain"]
        }
        record_property(
            "trace score",
            f"{name}: column lineage for {len(traced & tables)} of "
            f"{len(tables)} permanent tables",
        )
