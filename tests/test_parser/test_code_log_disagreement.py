"""Code against log: the code wins where it settles, and says so (#321)."""

import json
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.parser.log_resolver import LogResolver

_CODE = """\
libname mart "/data/mart";
libname raw "/data/raw";
%let src=orders_new;
data mart.orders;
    set raw.&src;
    keep code;
run;
"""


def _parse(tmp_path: Path, code: str, log: str) -> dict:
    for name, text in (("code/j.sas", code), ("logs/j.log", log)):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            *("--code-dir", str(tmp_path / "code")),
            *("--log-dir", str(tmp_path / "logs")),
            *("--estate", "t", "--output", str(out)),
            *("--report", str(tmp_path / "r.json")),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _said(data: dict) -> list[str]:
    return [
        flag["context"]
        for flag in data["flags"]
        if flag["reason"] == "code_log_disagreement"
    ]


def _symbolgen(*values: str) -> str:
    return "".join(
        f"SYMBOLGEN:  Macro variable SRC resolves to {v}\n" for v in values
    )


def _tables(data: dict) -> set[str]:
    return {t["name"].upper() for t in data["tables"]}


def test_the_code_wins_over_the_log_and_a_flag_says_so(tmp_path):
    data = _parse(tmp_path, _CODE, _symbolgen("orders_old"))

    assert "ORDERS_NEW" in _tables(data)
    assert "ORDERS_OLD" not in _tables(data)
    (said,) = _said(data)
    assert "SRC" in said and "orders_new" in said and "orders_old" in said


def test_a_value_the_log_also_states_is_no_disagreement(tmp_path):
    log = _symbolgen("ORDERS_NEW", "orders_later")

    assert _said(_parse(tmp_path, _CODE, log)) == []


def test_the_log_fills_what_the_code_cannot_say(tmp_path):
    (tmp_path / "j.log").write_text(_symbolgen("orders_old"))
    resolver = LogResolver(tmp_path / "j.log")
    code = "%let src=&fromoutside;\n"
    resolver.load_code_macros(code)
    resolver.apply_lets(code)

    assert resolver.resolve("raw.&src") == ("raw.orders_old", True)
    assert resolver.disagreements("job") == []


def test_a_password_is_not_repeated_in_a_flag(tmp_path):
    code = _CODE.replace("src", "dbpassword")
    log = _symbolgen("Zq9old").replace("SRC", "DBPASSWORD")

    data = _parse(tmp_path, code.replace("orders_new", "Zq9new"), log)

    assert "Zq9" not in json.dumps(_said(data))


def test_a_listed_type_is_shown_and_the_code_that_differs_flagged(tmp_path):
    code = """\
libname mart "/data/mart";
data mart.orders;
    length code $ 4;
    set raw.orders;
    keep code;
run;
"""
    listing = """\
                      The CONTENTS Procedure

 Data Set Name        MART.ORDERS                Observations     3

             Alphabetic List of Variables and Attributes

 #    Variable     Type    Len

 1    CODE         Num       8
NOTE: PROCEDURE CONTENTS used (Total process time):
"""

    data = _parse(tmp_path, code, listing)

    mart = {t["id"] for t in data["tables"] if t["libref"].upper() == "MART"}
    (code_column,) = [c for c in data["columns"] if c["table_id"] in mart]
    assert code_column["data_type"] == "NUM"
    said = _said(data)
    assert any("CHAR" in s and "NUM" in s for s in said), said
