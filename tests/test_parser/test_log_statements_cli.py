"""A hop only the log saw carries the code the log shows, through
sas-parse."""

from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as openlineage_main
from sas_lineage.schema_mapper.cli import main as map_main
from sas_lineage.viewer.cli import main as viewer_main

from .conftest import hop_with_logic as _hop

# Split, so that detect-secrets does not read the fixture as a real secret.
_PW = "pass" + "word"

_JOB = "%load(in=S);\n"
_LOG = (
    "NOTE: SAS started.\n"  # 1
    "\f\n"  # 2: a page break does not move the line numbers
    "MPRINT(LOAD):   data STG.T;\n"  # 3
    "MPRINT(LOAD):   set RAW.S;\n"  # 4
    "SYMBOLGEN:  Macro variable K resolves to 1\n"  # 5
    "MPRINT(LOAD):   B = A + 1;\n"  # 6
    "MPRINT(LOAD):   run;\n"  # 7
    "NOTE: DATA statement used.\n"
)
_TEXT = "data STG.T;\nset RAW.S;\nB = A + 1;\nrun;"


def _statement(parsed: dict, hop: dict) -> dict:
    (found,) = [
        s for s in parsed["statements"] if s["id"] == hop["statement_id"]
    ]
    return found


def test_a_log_only_hop_has_the_step_the_log_shows(parse_jobs):
    parsed = parse_jobs({"J": _JOB}, {"J": _LOG})
    hop = _hop(parsed, "B=A+1;")
    assert hop["no_statement_reason"] is None
    statement = _statement(parsed, hop)
    assert statement["text"] == _TEXT
    assert statement["location"] == {
        "kind": "log",
        "path": "J.log",
        "start_line": 3,
        "end_line": 7,
    }


def test_a_log_sql_statement_is_split_as_code_is(parse_jobs):
    log = (
        "MPRINT(LOAD):   proc sql;\n"
        "MPRINT(LOAD):   create table STG.T as select a.X from RAW.S a;\n"
        "MPRINT(LOAD):   create table STG.U as select b.Y from RAW.R b;\n"
        "MPRINT(LOAD):   quit;\n"
    )
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    found = sorted(
        (s["location"]["start_line"], s["location"]["end_line"], s["text"])
        for s in parsed["statements"]
    )
    assert found == [
        (2, 2, "create table STG.T as select a.X from RAW.S a;"),
        (3, 3, "create table STG.U as select b.Y from RAW.R b;"),
    ]


def test_the_statement_from_code_wins_over_the_log(parse_jobs):
    code = "data STG.T;\n  set RAW.S;\n  B = A + 1;\nrun;\n"
    parsed = parse_jobs({"J": code}, {"J": _LOG})
    hop = _hop(parsed, "B=A+1;")
    assert hop["confirmed_by"] == ["log_confirmed"]
    (statement,) = parsed["statements"]
    assert statement["id"] == hop["statement_id"]
    assert statement["location"]["kind"] == "file"


def test_a_password_in_a_log_statement_is_blanked(parse_jobs):
    log = (
        "MPRINT(LOAD):   data STG.T;\n"
        "MPRINT(LOAD):   set RAW.S;\n"
        f'MPRINT(LOAD):   {_PW}="Plant3dValue";\n'
        "MPRINT(LOAD):   B = A + 1;\n"
        "MPRINT(LOAD):   run;\n"
    )
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    text = _statement(parsed, _hop(parsed, "B=A+1;"))["text"]
    assert f'{_PW}="XXXX";' in text


def test_a_log_statement_id_does_not_change_between_runs(tmp_path, parse_jobs):
    """Nor with a later run's log, where the same step sits lower down."""
    ids = []
    for name, log in (("one", _LOG), ("two", _LOG), ("later", "\n" + _LOG)):
        (tmp_path / name).mkdir()
        parsed = parse_jobs({"J": _JOB}, {"J": log}, workdir=tmp_path / name)
        ids.append([s["id"] for s in parsed["statements"]])
    assert ids[0] == ids[1] == ids[2]
    assert len(ids[0]) == 1


def _wrapped(*lines: str) -> str:
    """A log of one DATA step; a line given with no prefix is the rest of a
    wrapped MPRINT line."""
    body = ["data STG.T;", "set RAW.S;", *lines, "run;"]
    return "".join(
        f"{line[1:]}\n" if line[0] == "|" else f"MPRINT(LOAD):   {line}\n"
        for line in body
    )


def _hop_names(parsed: dict) -> set[tuple[str, str]]:
    name = {c["id"]: c["name"] for c in parsed["columns"]}
    return {
        (name[h["mart_column_id"]], name[h["source_column_id"]])
        for h in parsed["lineage_chain"]
    }


def _table_edges(parsed: dict) -> set[tuple[str, str]]:
    name = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    return {
        (name[e["source_table_id"]], name[e["target_table_id"]])
        for e in parsed["table_lineage"]
    }


@pytest.mark.parametrize(
    "lines",
    [
        ("B = A + 1; C = D +", "|E;"),
        ("B = A +", "|Z;", "F = G;"),
        ("B = A +", "|Z;", "|and more;", "F = G;"),
    ],
)
def test_a_wrapped_step_gives_no_statement_and_no_column_hop(
    parse_jobs, lines
):
    parsed = parse_jobs({"J": _JOB}, {"J": _wrapped(*lines)})
    assert parsed["statements"] == []
    assert parsed["lineage_chain"] == []
    assert parsed["columns"] == []
    assert _table_edges(parsed) == {("RAW.S", "STG.T")}
    (flag,) = [
        f for f in parsed["flags"] if f["reason"] == "log_only_provenance"
    ]
    for said in ("data_", "STG.T", "J.log", "line 3", "linesize=max"):
        assert said in flag["context"]
    assert flag["snippet"] == ""


def test_the_steps_around_a_wrapped_one_are_still_read(parse_jobs):
    log = _wrapped("B = A +", "|Z;") + (
        "MPRINT(LOAD):   data STG.U;\n"
        "MPRINT(LOAD):   set RAW.R;\n"
        "MPRINT(LOAD):   Q = P;\n"
        "MPRINT(LOAD):   run;\n"
    )
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    # P is a column the step names, so STG.U holds it too
    assert _hop_names(parsed) == {("Q", "P"), ("P", "P")}
    (statement,) = parsed["statements"]
    assert statement["text"] == "data STG.U;\nset RAW.R;\nQ = P;\nrun;"


def test_code_keeps_its_hops_when_the_log_wraps_the_same_step(parse_jobs):
    code = "data STG.T;\n  set RAW.S;\n  B = A + 1;\n  C = D + E;\nrun;\n"
    log = _wrapped("B = A + 1;", "C = D +", "|E;")
    parsed = parse_jobs({"J": code}, {"J": log})
    # and the columns it reads are in STG.T as they were
    assert _hop_names(parsed) == {
        ("B", "A"),
        ("C", "D"),
        ("C", "E"),
        ("A", "A"),
        ("D", "D"),
        ("E", "E"),
    }
    (statement,) = parsed["statements"]
    assert statement["location"]["kind"] == "file"


def test_no_part_of_a_password_cut_by_a_wrap_is_written(tmp_path, parse_jobs):
    """The wrap leaves a quote open, which must not take in later steps."""
    code = f"%let db{_PW}=Zebra99QxLongValue;\n%load;\n"
    log = (
        "MPRINT(M):   data STG.T;\n"
        "MPRINT(M):   set RAW.S;\n"
        'MPRINT(M):   x = "Zebra99Qx\n'
        'LongValue";\n'
        "MPRINT(M):   run;\n"
        "MPRINT(M):   data STG.U;\n"
        "MPRINT(M):   set RAW.R;\n"
        'MPRINT(M):   y = "abc";\n'
        "MPRINT(M):   Q = P;\n"
        "MPRINT(M):   run;\n"
    )
    parsed = parse_jobs({"J": code}, {"J": log})
    assert [s["location"]["start_line"] for s in parsed["statements"]] == [6]
    out = tmp_path / "out"
    out.mkdir()
    for command, args in (
        (openlineage_main, ("--input", tmp_path / "p.json")),
        (viewer_main, ("--input", out / "events.json")),
        (map_main, ("--provenance", tmp_path / "p.json")),
    ):
        args += {
            openlineage_main: ("--output", out / "events.json"),
            viewer_main: ("--output", out / "viewer.json"),
            map_main: (
                *("--db", out / "lineage.db"),
                *("--contracts-dir", out / "contracts"),
                *("--gaps", out / "gaps.json", "--diff", out / "diff.json"),
            ),
        }[command]
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    written: list[Path] = [
        *(p for p in out.rglob("*") if p.is_file()),
        tmp_path / "p.json",
        tmp_path / "r.json",
    ]
    assert len(written) > 5
    assert [
        p.name for p in written if b"ZEBRA99" in p.read_bytes().upper()
    ] == []


def test_a_code_hop_with_no_statement_takes_the_log_s(parse_jobs):
    """The DI step's SQL sits in a %macro, so the code gives no Statement."""
    code = (
        "/*\n * Step: Load T      A5AAAAAA.BB000001 *\n */\n"
        "%macro build;\n"
        "proc sql;\n"
        "create table STG.T as select a.X from RAW.S a;\n"
        "quit;\n"
        "%mend;\n"
        "%build;\n"
    )
    log = (
        "MPRINT(BUILD):   proc sql;\n"
        "MPRINT(BUILD):   create table STG.T as select a.X from RAW.S a;\n"
        "MPRINT(BUILD):   quit;\n"
    )
    parsed = parse_jobs({"J": code}, {"J": log})
    (hop,) = parsed["lineage_chain"]
    assert hop["no_statement_reason"] is None
    assert hop["confirmed_by"] == ["log_confirmed"]
    statement = _statement(parsed, hop)
    assert statement["location"]["kind"] == "log"
    assert statement["location"]["start_line"] == 2


def _mprint(*lines: str) -> str:
    return "".join(f"MPRINT(LOAD):   {line}\n" for line in lines)


_STEP_LOG = _mprint("data STG.T;", "set RAW.S;", "B = A + 1;", "run;")
_NOTE = "NOTE: DATA statement used.\n      real time  0.01 seconds\n      \n"


@pytest.mark.parametrize(
    "log",
    [
        # what a batch log may print straight after a step ends
        _STEP_LOG + "A=1 B=2\nA=2 B=3\n" + _NOTE,
        _STEP_LOG + "\nA=1 B=2\n" + _NOTE,
        _STEP_LOG + "                       Monthly load\n\n" + _NOTE,
        _STEP_LOG + "\f2    The SAS System   10:00 Monday\n\n" + _NOTE,
        _STEP_LOG + "Load done\n",
        # `run;` alone as the last line of the log
        _STEP_LOG,
        # a macro may emit a piece of a statement as its own MPRINT line
        _mprint("data STG.T;", "set RAW.S;", "B = A", "+ 1;", "run;"),
        "MPRINT(LOAD):   data STG.T;\n"
        "MPRINT(LOAD):   set RAW.S;\n"
        "MPRINT(LOAD):   B = A\n"
        "SYMBOLGEN:  Macro variable N resolves to 1\n"
        "MLOGIC(LOAD):  Ending execution.\n"
        "MPRINT(LOAD):   + 1;\n"
        "MPRINT(LOAD):   run;\n",
        # data lines: a macro cannot hold them, so they are only ever
        # echoed as source, after a statement that ended
        _STEP_LOG
        + _mprint("data STG.U;", "input K;")
        + "12         datalines;\n13         1\n14         ;\n"
        + _NOTE,
        _STEP_LOG + "12         data u; input k; cards;\n1\n;\n" + _NOTE,
    ],
)
def test_a_step_whose_lines_all_end_is_read(parse_jobs, log):
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    assert ("B", "A") in _hop_names(parsed)
    assert _statement(parsed, _hop(parsed, "B=A+1;"))
    assert not [f for f in parsed["flags"] if "wrapped" in f["context"]]


def test_output_after_quit_leaves_the_sql_step_whole(parse_jobs):
    log = (
        _mprint("proc sql;", "create table STG.T as select a.X from RAW.S a;")
        + "NOTE: Table STG.T created.\n\n"
        + _mprint("quit;")
        + "Load done\n"
    )
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    assert _hop_names(parsed) == {("X", "X")}
    assert len(parsed["statements"]) == 1


@pytest.mark.parametrize(
    "cut",
    [
        # the rest of the line looks like a numbered source line
        ("B = A +", "2 * Z;"),
        ("B = A; C = D +", "1 + E;"),
        # a page break inside the wrapped line
        ("B = A +", "\f2    The SAS System   10:00 Monday\n\nZ;"),
        # a `;` inside an open string or comment ends nothing
        ('x = "a;', 'b" || A;'),
        ("B = A /* a;", "b */ + Z;"),
    ],
)
def test_a_line_that_does_not_end_and_runs_over_is_cut(parse_jobs, cut):
    first, rest = cut
    log = (
        _mprint("data STG.T;", "set RAW.S;", first)
        + f"{rest}\n"
        + _mprint("F = G;", "run;")
    )
    parsed = parse_jobs({"J": _JOB}, {"J": log})
    assert parsed["statements"] == []
    assert parsed["lineage_chain"] == []
    (flag,) = [f for f in parsed["flags"] if "wrapped" in f["context"]]
    assert "line 3" in flag["context"]
