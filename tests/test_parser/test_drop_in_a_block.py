"""DROP and KEEP are declarations: inside a block they hold for the step."""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse
from tests.test_sas_dbt.conftest import run_sas_dbt

REFUSED = "statement inside a condition or loop"
# what the translator says of a step it read; a refused step does not
TRANSLATED = "work.t copies every column of inlib.src"


def program(block: str, data: str = "t") -> str:
    return (
        f"libname inlib 'x';\ndata {data};\n  set inlib.src;\n"
        f"  z = d + 1;\n  if a then c = 1;\n  {block}\n  w = n * 2;\nrun;\n"
        "data u;\n  set t;\n  keep a c d;\nrun;\n"
    )


def columns(p: dict, table: str) -> set[str]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == table}
    return {c["name"].lower() for c in p["columns"] if c["table_id"] in ids}


BLOCKS = {
    "else_do": "else do; n = b; if n = 6 then c = 1; else c = 2; drop n; end;",
    "plain_do": "do; n = b; drop n; end;",
    "loop": "do i = 1 to 3; n = b; drop n i; end;",
    "nested": "if b then do; do; n = b; drop n; end; end;",
    "select": "select; when (b) do; n = b; drop n; end; otherwise; end;",
    "used_later": "do; n = b; drop n; end; if n = 6 then c = 3;",
}


@pytest.mark.parametrize("block", BLOCKS.values(), ids=BLOCKS)
def test_drop_in_a_block(tmp_path, block):
    p = parse(tmp_path, {"j.sas": program(block)})
    assert TRANSLATED in str(p["flags"])
    assert ("work.t.z", "inlib.src.d") in hops(p)
    assert "n" not in columns(p, "t")
    assert REFUSED not in str(p["flags"] + p["gaps"])


def test_keep_in_a_block(tmp_path):
    p = parse(tmp_path, {"j.sas": program("do; n = b; keep a c d z w; end;")})
    assert ("work.t.w", "inlib.src.b") in hops(p)
    assert ("work.t.z", "inlib.src.d") in hops(p)
    assert "n" not in columns(p, "t")
    assert REFUSED not in str(p["flags"] + p["gaps"])


def test_two_output_tables(tmp_path):
    p = parse(
        tmp_path,
        {"j.sas": program("do; n = b; drop n; end;", "t v(drop=c)")},
    )
    assert TRANSLATED in str(p["flags"])
    assert ("work.t.z", "inlib.src.d") in hops(p)
    assert "n" not in columns(p, "t") | columns(p, "v")
    assert "c" not in columns(p, "v")


@pytest.mark.parametrize(
    "block",
    ["if a then drop b;", "if a then c = 2; else drop b;"],
)
def test_bare_clause_is_still_refused(tmp_path, block):
    p = parse(tmp_path, {"j.sas": program(block)})
    assert TRANSLATED not in str(p["flags"])


def test_sas_dbt_still_refuses(tmp_path):
    code = "data mi.t;\n  set ods.trip;\n  do; n = fare; drop n; end;\nrun;\n"
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    said = result.output + "".join(
        f.read_text() for f in project.rglob("*") if f.is_file()
    )
    assert f"a drop {REFUSED}" in said
