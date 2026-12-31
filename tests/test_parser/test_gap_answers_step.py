"""An answer is about a step and the hops a person confirmed there (#241).

The jobs and the answers are invented.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.ids import column_id
from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main
from sas_lineage.trace_export.cli import main as sas_trace
from sas_lineage.viewer.cli import main as sas_viewer

FROM_FEE = "from work.a a;"
FEE = f"""\
proc sql;
  create table mart.fee as
  select a.acct_id, a.balance * 3 as balance,
    %fee_calc(a.balance) as fee_amt
  {FROM_FEE}
quit;
"""
FEE_LINE = "    %fee_calc(a.balance) as fee_amt"
READER = """\
proc sql;
  create table mart.report as
  select f.balance, f.fee_amt from mart.fee f;
quit;
"""
FEE_HOP = {"table": "WORK.A", "column": "balance", "line": FEE_LINE}
ACCOUNT = """\
proc sql;
  create table work.fee as
  select a.acct_id, %fee_calc(a.balance, r.fee_rate) as fee_amt
  from stg.account a, stg.rate r;
quit;
"""
ACCOUNT_LINE = (
    "  select a.acct_id, %fee_calc(a.balance, r.fee_rate) as fee_amt"
)
SECOND = """\
proc sql;
  create table work.fee2 as
  select %uplift(f.fee_amt) as fee_amt from work.fee f;
quit;
"""
SECOND_LINE = "  select %uplift(f.fee_amt) as fee_amt from work.fee f;"


def _run(folder: Path, jobs: dict, answers: list | None = None, *more):
    code = folder / "code"
    code.mkdir(exist_ok=True)
    for old in code.glob("*.sas"):
        old.unlink()
    for name, text in jobs.items():
        (code / f"{name}.sas").write_text(text)
    args = ["--code-dir", str(code), "--output", str(folder / "p.json")]
    args += ["--report", str(folder / "r.json"), *more]
    if answers is not None:
        file = folder / "answers.json"
        file.write_text(json.dumps({"answers": answers}))
        args += ["--gap-answers", str(file)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    return result.output


def _document(folder: Path) -> dict:
    return json.loads((folder / "p.json").read_text())


def _states(folder: Path) -> list[str]:
    report = json.loads((folder / "r.json").read_text())
    return [r["state"] for r in report["gap_answers"]]


def _table(document: dict, name: str) -> str:
    (ident,) = [
        t["id"]
        for t in document["tables"]
        if f"{t['libref']}.{t['name']}".lower() == name
    ]
    return ident


def _gaps(folder: Path, table: str) -> list[dict]:
    document = _document(folder)
    ident = _table(document, table)
    return [g for g in document["gaps"] if g["table_id"] == ident]


def _confirmed(folder: Path, table: str, column: str) -> list[str]:
    document = _document(folder)
    ident = column_id(_table(document, table), column)
    return [
        r["source_column_id"]
        for r in document["lineage_chain"]
        if r["mart_column_id"] == ident and r["evidence"] == "person_confirmed"
    ]


def _answer(folder: Path, jobs: dict, table: str, column, hops) -> dict:
    """The keys as the tool prints them for one Gap of the table."""
    _run(folder, jobs)
    gaps = _gaps(folder, table)
    if column:
        wanted = column_id(_table(_document(folder), table), column)
        gaps = [g for g in gaps if g["column_id"] == wanted]
    shown = _run(folder, jobs, None, "--show-gap", gaps[0]["id"])
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    return {
        **keys,
        "verdict": "accepted",
        "hops": hops,
        "date": "2026-12-22",
    }


def test_an_answer_survives_a_job_that_names_the_columns(tmp_path: Path):
    alone = {"a_load": FEE}
    answer = _answer(
        tmp_path, alone, "mart.fee", None, [{**FEE_HOP, "to": "fee_amt"}]
    )
    _run(tmp_path, {**alone, "b_use": READER}, [answer])

    assert _states(tmp_path) == ["applied"]
    assert _confirmed(tmp_path, "mart.fee", "fee_amt")


def test_a_column_answer_survives_the_job_that_named_it(tmp_path: Path):
    both = {"a_load": FEE, "b_use": READER}
    answer = _answer(tmp_path, both, "mart.fee", "fee_amt", [FEE_HOP])
    _run(tmp_path, {"a_load": FEE}, [answer])

    assert _states(tmp_path) == ["applied"]
    assert _confirmed(tmp_path, "mart.fee", "fee_amt")


def test_a_table_gap_stays_for_the_columns_not_answered(tmp_path: Path):
    jobs = {"a_load": FEE}
    hop = {**FEE_HOP, "to": "fee_amt"}
    answer = _answer(tmp_path, jobs, "mart.fee", None, [hop])
    _run(tmp_path, jobs, [answer])

    (gap,) = _gaps(tmp_path, "mart.fee")
    assert "answered for fee_amt; the other columns" in gap["context"]
    assert _confirmed(tmp_path, "mart.fee", "fee_amt")


def test_a_source_the_line_names_is_accepted(tmp_path: Path):
    jobs = {"fee": ACCOUNT}
    hop = {
        "table": "STG.ACCOUNT",
        "column": "balance",
        "line": ACCOUNT_LINE,
        "to": "fee_amt",
    }
    answer = _answer(tmp_path, jobs, "work.fee", None, [hop])
    _run(tmp_path, jobs, [answer])
    assert _states(tmp_path) == ["applied"]

    # `a.` is the other table's alias: balance is not said to be RATE's.
    wrong = {**answer, "hops": [{**hop, "table": "STG.RATE"}]}
    output = _run(tmp_path, jobs, [wrong])
    assert "there is no column STG.RATE.balance" in output
    assert "--show-gap gap_" in output


@pytest.mark.parametrize(
    "word", ["sum", "fee_amt", "select", "as", "old_bal", "from"]
)
def test_a_word_that_is_no_column_is_refused(tmp_path: Path, word):
    line = (
        "  select a.acct_id, sum(%fee_calc(a.balance, r.fee_rate)) as fee_amt"
        " /* was old_bal */ from stg.account a, stg.rate r;"
    )
    code = f"proc sql;\n  create table work.fee as\n{line}\nquit;\n"
    hop = {"table": "STG.ACCOUNT", "line": line, "to": "fee_amt"}
    good = {**hop, "column": "balance"}
    answer = _answer(tmp_path, {"fee": code}, "work.fee", None, [good])
    _run(tmp_path, {"fee": code}, [answer])
    assert _states(tmp_path) == ["applied"]

    wrong = {**answer, "hops": [{**hop, "column": word}]}
    output = _run(tmp_path, {"fee": code}, [wrong])
    assert f"there is no column STG.ACCOUNT.{word}" in output


def test_the_order_of_answers_does_not_matter(tmp_path: Path):
    jobs = {"fee": ACCOUNT + SECOND}
    first = _answer(
        tmp_path,
        jobs,
        "work.fee",
        None,
        [
            {
                "table": "STG.ACCOUNT",
                "column": "balance",
                "line": ACCOUNT_LINE,
                "to": "fee_amt",
            }
        ],
    )
    second = _answer(
        tmp_path,
        jobs,
        "work.fee2",
        None,
        [
            {
                "table": "WORK.FEE",
                "column": "fee_amt",
                "line": SECOND_LINE,
                "to": "fee_amt",
            }
        ],
    )
    for answers in ([first, second], [second, first]):
        _run(tmp_path, jobs, answers)
        assert _states(tmp_path) == ["applied", "applied"]


def test_a_copy_of_an_answered_table_can_be_answered(tmp_path: Path):
    copy = "data mart.copy; set mart.fee; run;\n"
    jobs = {"a_load": FEE, "c_copy": copy}
    first = _answer(
        tmp_path,
        jobs,
        "mart.fee",
        None,
        [{**FEE_HOP, "to": "fee_amt"}],
    )
    hop = {
        "table": "MART.FEE",
        "column": "fee_amt",
        "line": copy.strip(),
        "to": "fee_amt",
    }
    second = _answer(tmp_path, jobs, "mart.copy", None, [hop])
    for answers in ([first, second], [second, first]):
        _run(tmp_path, jobs, answers)
        assert _states(tmp_path) == ["applied", "applied"]
        assert _confirmed(tmp_path, "mart.copy", "fee_amt")


def test_not_needed_only_when_the_run_finds_every_hop(tmp_path: Path):
    jobs = {"a_load": FEE}
    hop = {**FEE_HOP, "to": "fee_amt"}
    answer = _answer(tmp_path, jobs, "mart.fee", None, [hop])
    # The call is gone, and the column now comes from somewhere else.
    changed = {"a_load": FEE.replace("%fee_calc(a.balance)", "a.acct_id")}
    output = _run(tmp_path, changed, [answer])

    assert _states(tmp_path) == ["stale"]
    assert "not needed" not in output


def test_the_viewer_and_workbook_show_a_persons_hop_and_the_gap_id(
    tmp_path: Path,
):
    jobs = {"a_load": FEE.replace("work.a", "stg.a")}
    hop = {**FEE_HOP, "table": "STG.A", "to": "fee_amt"}
    answer = _answer(tmp_path, jobs, "mart.fee", None, [hop])
    _run(tmp_path, jobs, [answer])
    (gap,) = _gaps(tmp_path, "mart.fee")

    for command, args in (
        (sas_openlineage, ["--input", "p.json", "--output", "ol.json"]),
        (sas_viewer, ["--input", "ol.json", "--output", "v.json"]),
        (sas_trace, ["--provenance", "p.json", "--output", "t.xlsx"]),
    ):
        args = [a if a.startswith("--") else str(tmp_path / a) for a in args]
        result = CliRunner().invoke(command, args)
        assert result.exit_code == 0, result.output

    viewed = json.loads((tmp_path / "v.json").read_text())
    (table,) = [c for k, c in viewed["columns"].items() if k == "ds:MART.FEE"]
    (seen,) = table["fee_amt"]["inputs"]
    assert [step.get("confirmed") for step in seen["path"]] == [True]
    hops = load_workbook(tmp_path / "t.xlsx")["Hops"]
    rows = [[c.value for c in row] for row in hops.iter_rows()]
    confirmed, gap_id = (
        rows[0].index("Confirmed by a person"),
        rows[0].index("Gap id"),
    )
    assert [row[gap_id] for row in rows[1:] if row[confirmed] == "yes"] == [
        None
    ]
    others = "MART.FEE (other columns)"
    assert [row[gap_id] for row in rows if row[0] == others] == [gap["id"]]
    finals = load_workbook(tmp_path / "t.xlsx")["Columns"].values
    at = next(finals).index("Fully traced")
    traced = {row[0]: row[at] for row in finals}
    assert traced["MART.FEE.fee_amt"] == "yes"
    assert traced[others] == "no"
