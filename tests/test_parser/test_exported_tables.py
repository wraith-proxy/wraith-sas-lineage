import json

from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.trace_export.rows import Export


def test_a_table_written_to_a_file_is_marked_exported(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.sas").write_text(
        "data mart.a; set lib.src; run;\n"
        "data mart.b; set lib.src; run;\n"
        "data mart.c; set lib.src; run;\n"
        "proc export data=mart.a(keep=x) outfile='a.csv' dbms=csv; run;\n"
        "data _null_; set mart.b; file 'b.txt'; put x; run;\n"
        "data _null_; set mart.c; put x; run;\n"
        "ods csv file='c.csv';\n"
        "proc print data=mart.c; run;\n"
        "ods csv close;\n"
    )
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code),
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    document = json.loads(out.read_text())
    exported = {
        f"{t['libref']}.{t['name']}".lower()
        for t in document["tables"]
        if t["is_exported"]
    }
    assert exported == {"mart.a", "mart.b"}
    assert "exported" in Export(document)._kinds.values()
