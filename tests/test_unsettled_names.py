"""A name that does not settle is never silent: a read of a table it may
be has a Gap, and a write that nothing reads is listed in the report."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main


def run(tmp_path, code):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "job.sas").write_text(code)
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    args = ["--code-dir", str(tmp_path / "code"), "--output", str(out)]
    result = CliRunner().invoke(main, [*args, "--report", str(report)])
    assert result.exit_code == 0, result.output
    found = json.loads(out.read_text())
    names = {
        t["id"]: f"{t['libref']}.{t['name']}".lower() for t in found["tables"]
    }
    columns = {c["id"]: c["name"].lower() for c in found["columns"]}
    gaps = {
        (
            names[g["table_id"]],
            columns.get(g["column_id"]),
            tuple(sorted(names[s] for s in g["source_table_ids"])),
        )
        for g in found["gaps"]
    }
    unread = json.loads(report.read_text()).get("unread_unsettled_writes", [])
    return set(names.values()), gaps, unread


@pytest.mark.parametrize(
    "written",
    ["lib1.t_&region", "lib1.t_%sysfunc(today())", "lib1.&nm._north"],
)
def test_a_read_that_may_be_the_name_has_a_gap(tmp_path, written):
    tables, gaps, unread = run(
        tmp_path,
        f"data {written}; set lib0.src; x = a; run;\n"
        "data lib2.out; set lib1.t_north; y = x; run;\n",
    )
    assert ("lib1.t_north", "x", ("lib0.src",)) in gaps
    assert not any("&" in t or "%" in t or "zq" in t for t in tables)
    assert unread == []


def test_a_work_read_no_step_writes_takes_the_writer_inputs(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data work.w_&n; set lib0.src; z = b; run;\n"
        "data lib2.out; set work.w_1; v = z; run;\n",
    )
    assert ("work.w_1", "z", ("lib0.src",)) in gaps


def test_a_write_nothing_reads_is_listed(tmp_path):
    _, gaps, unread = run(
        tmp_path,
        "data lib3.&nm; set lib0.src; q = c; run;\n"
        "data lib2.out; set lib3.other; y = x; run;\n",
    )
    assert not any(table == "lib3.other" for table, _, _ in gaps)
    [write] = unread
    assert write | {"job": ""} == {
        "job": "",
        "line": 1,
        "call": "data lib3.&nm",
        "name": "lib3.*",
        "inputs": ["lib0.src"],
        "missing": "the value of &nm",
    }


def test_a_macro_called_under_a_condition_not_worked_out(tmp_path):
    _, gaps, unread = run(
        tmp_path,
        "%macro m; data lib3.k_&env; set lib0.src; run; %mend;\n"
        "%macro o; %if &flag = 1 %then %do; %m %end; %mend;\n"
        "%o\n",
    )
    [write] = unread
    assert (write["name"], write["line"], write["call"]) == (
        "lib3.k_*",
        3,
        "%o",
    )
    assert write["inputs"] == ["lib0.src"]
