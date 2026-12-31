import json

from click.testing import CliRunner

from sas_lineage.parser.cli import main


def test_a_double_quoted_constant_with_a_length_is_no_column(tmp_path):
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.sas").write_text(
        "proc sql;\n"
        "  create table lib.counts as\n"
        '  select "Rows read" as step length=20 from lib.src;\n'
        "quit;\n"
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
    columns = json.loads(out.read_text())["columns"]
    assert [c["name"] for c in columns] == ["step"]
