"""An answer that gives a macro value the code does not say."""

import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

JOB = """\
proc import datafile="/in/picks.xlsx" out=work.picks dbms=xlsx replace; run;
data work.sales; input shop_no amount; datalines;
1 10
;
data _null_; set work.picks; call symputx('nshops', _n_); run;
%macro per_shop;
  %do i = 1 %to &nshops;
    data work.shop&i; set work.sales; where shop_no = &i; run;
  %end;
%mend;
%per_shop
"""


def _run(tmp_path, code=JOB, answers=()):
    (tmp_path / "code").mkdir(exist_ok=True)
    (tmp_path / "code" / "load_shop.sas").write_text(code)
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    args = ["--code-dir", str(tmp_path / "code")]
    args += ["--output", str(out), "--report", str(report)]
    if answers:
        path = tmp_path / "answers.json"
        path.write_text(json.dumps({"answers": list(answers)}))
        args += ["--gap-answers", str(path)]
    result = CliRunner().invoke(main, args, catch_exceptions=False)
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text()), json.loads(report.read_text())


def _loop_gaps(found):
    return [g for g in found["gaps"] if "%do loop" in g["context"]]


def _hops(found):
    """(source, target) -> evidence of each hop into a shop table."""
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in found["tables"]}
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in found["columns"]
    }
    return {
        (columns[e["source_column_id"]], columns[e["mart_column_id"]]): e[
            "evidence"
        ]
        for e in found["lineage_chain"]
        if columns[e["mart_column_id"]].startswith("WORK.SHOP")
    }


def _shop_tables(found):
    """The tables drawn: the pattern row is only a target for its Gap."""
    names = [t["name"] for t in found["tables"]]
    return [n for n in names if n.startswith("SHOP") and "*" not in n]


def _answer(tmp_path, value="2", **changed):
    (gap,) = _loop_gaps(_run(tmp_path)[0])
    return {
        "job": "load_shop",
        "macro_variable": "nshops",
        "value": value,
        "source": "the picks workbook has two rows",
        "verdict": "accepted",
        "fingerprint": re.search(r"fingerprint (\w+)", gap["context"])[1],
        "date": "2026-12-28",
        **changed,
    }


def test_an_uncounted_loop_leaves_a_gap_and_draws_no_table(tmp_path):
    found, _ = _run(tmp_path)
    (gap,) = _loop_gaps(found)
    assert "work.shop*" in gap["context"]
    assert "&nshops" in gap["context"]
    assert not _shop_tables(found)


def test_show_gap_says_the_loop_gap_takes_a_value(tmp_path):
    (gap,) = _loop_gaps(_run(tmp_path)[0])
    args = ["--code-dir", str(tmp_path / "code"), "--show-gap", gap["id"]]
    result = CliRunner().invoke(main, args, catch_exceptions=False)
    assert "answer it with a macro value" in result.output
    assert "cannot be answered" not in result.output


def test_a_given_count_makes_the_tables_and_marks_their_hops(tmp_path):
    found, report = _run(tmp_path, answers=[_answer(tmp_path)])
    hops = _hops(found)
    for table in ("SHOP1", "SHOP2"):
        for column in ("SHOP_NO", "AMOUNT"):
            hop = (f"WORK.SALES.{column}", f"WORK.{table}.{column}")
            assert hops[hop] == "person_confirmed"
    assert not _loop_gaps(found)
    assert [a["state"] for a in report["gap_answers"]] == ["applied"]


def test_a_value_the_code_sets_is_not_overridden(tmp_path):
    answer = _answer(tmp_path, value="3")
    code = JOB.replace("%macro", "%let nshops=1;\n%macro")
    found, report = _run(tmp_path, code, [answer])
    names = {t["name"] for t in found["tables"] if "SHOP" in t["name"]}
    assert names == {"SHOP1"}
    assert "person_confirmed" not in _hops(found).values()
    assert [a["state"] for a in report["gap_answers"]] == ["not_needed"]


def test_a_no_or_a_changed_loop_gives_no_value(tmp_path):
    no = _answer(tmp_path, verdict="rejected")
    old = _answer(tmp_path, fingerprint="0" * 12)
    other = _answer(tmp_path, job="load_other")
    found, report = _run(tmp_path, answers=[no, old, other])
    assert len(_loop_gaps(found)) == 1
    assert [a["state"] for a in report["gap_answers"]] == [
        "rejected",
        "stale",
        "refused",
    ]


def _given(tmp_path, code, **values):
    context = _loop_gaps(_run(tmp_path, code)[0])[0]["context"]
    pin = re.search(r"fingerprint (\w+)", context)[1]
    answers = [
        {
            "job": "load_shop",
            "macro_variable": name,
            "value": value,
            "source": "the log",
            "verdict": "accepted",
            "fingerprint": pin,
            "date": "2026-12-28",
        }
        for name, value in values.items()
    ]
    return _run(tmp_path, code, answers)


def _states(report):
    return [a["state"] for a in report["gap_answers"]]


PARAM = (
    JOB.replace("per_shop;", "per_shop(n);")
    .replace("%to &nshops", "%to &n")
    .replace("%per_shop\n", "%per_shop(&nshops)\n")
)


@pytest.mark.parametrize(
    "code, values",
    [
        (PARAM, {"n": "2"}),
        (JOB, {"nshops": "two"}),
        (JOB, {"nshops": "0"}),
    ],
)
def test_an_answer_that_draws_nothing_keeps_the_gap(tmp_path, code, values):
    found, report = _given(tmp_path, code, **values)
    assert not _shop_tables(found)
    assert len(_loop_gaps(found)) == 1
    written = [w["name"] for w in report["unread_unsettled_writes"]]
    assert written == ["work.shop*"]
    assert _states(report) == ["refused"]


def test_nested_loop_hops_are_marked(tmp_path):
    code = JOB.replace("  %do i", "  %do j = 1 %to &na;\n  %do i")
    code = code.replace("  %end;\n", "  %end;\n  %end;\n")
    code = code.replace("work.shop&i;", "work.shop&j._&i;").replace(
        "_n_); run;", "_n_); call symputx('na', _n_); run;"
    )
    found, _ = _given(tmp_path, code, na="2", nshops="2")
    hops = _hops(found)
    assert ("WORK.SALES.AMOUNT", "WORK.SHOP2_2.AMOUNT") in hops
    direct = {e for (s, _), e in hops.items() if s.startswith("WORK.SALES.")}
    assert direct == {"person_confirmed"}


def test_a_later_name_from_the_value_is_marked_and_settled(tmp_path):
    code = JOB + "data work.shopx&nshops; set work.sales; run;\n"
    found, report = _given(tmp_path, code, nshops="2")
    hop = ("WORK.SALES.AMOUNT", "WORK.SHOPX2.AMOUNT")
    assert _hops(found)[hop] == "person_confirmed"
    assert not report.get("unread_unsettled_writes")


@pytest.mark.parametrize("code_dir", ["code", "./code"])
def test_a_relative_code_dir_reads_an_include_beside_the_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, code_dir: str
) -> None:
    """A loop-count answer finds the file a job in a subfolder includes.

    Args:
        tmp_path: The test's folder, made the working folder.
        monkeypatch: Changes the working folder.
        code_dir: `--code-dir` as typed, relative to the working folder.
    """
    job = tmp_path / "code" / "shop"
    job.mkdir(parents=True)
    (job / "load_shop.sas").write_text(
        JOB.replace("work.shop&i;", "work.&stem&i;").replace(
            "%macro", '%include "names.sas";\n%macro'
        )
    )
    (job / "names.sas").write_text("%let stem = shop;\n")
    monkeypatch.chdir(tmp_path)
    args = ["--code-dir", code_dir]
    args += ["--output", "p.json", "--report", "r.json"]

    def run(*extra: str) -> tuple[dict, dict]:
        command = [*args, *extra]
        result = CliRunner().invoke(main, command, catch_exceptions=False)
        assert result.exit_code == 0, result.output
        found = json.loads((tmp_path / "p.json").read_text())
        return found, json.loads((tmp_path / "r.json").read_text())

    context = _loop_gaps(run()[0])[0]["context"]
    answer = {
        "job": "load_shop",
        "macro_variable": "nshops",
        "value": "2",
        "source": "the log",
        "verdict": "accepted",
        "fingerprint": re.search(r"fingerprint (\w+)", context)[1],
        "date": "2026-12-28",
    }
    (tmp_path / "a.json").write_text(json.dumps({"answers": [answer]}))

    found, report = run("--gap-answers", "a.json")

    hop = ("WORK.SALES.AMOUNT", "WORK.SHOP2.AMOUNT")
    assert _hops(found)[hop] == "person_confirmed"
    assert _states(report) == ["applied"]
