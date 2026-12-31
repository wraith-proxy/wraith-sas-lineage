"""A password that a cut goes through is blanked before the cut, so no part
of it is left in what either tool writes."""

import ast
import time
from pathlib import Path

import pytest
from click.testing import CliRunner

import sas_lineage
from sas_lineage.dbt_project.cli import main as dbt_main
from sas_lineage.parser.cli import main as parse_main
from sas_lineage.secrets import KnownPasswords

# Invented, and built so that detect-secrets does not read it as real.
_SECRET = "Zq4" + "NotRealExample"
_LET = f"%let dbpass = {_SECRET};\n"
# The value crosses the cut; or ends at it, and loses its closing quote.
_PLACES = {"crossing": -8, "before": -len(_SECRET)}


def _padded(head: str, tail: str, at: int) -> str:
    """`head`, a comment, then `tail`, with the password at offset `at`."""
    room = at - len(head) - tail.index(_SECRET)
    return f"{head}/*{'x' * (room - 4)}*/{tail}"


# Without a DI header a program is user code, which no extractor reads.
_STEP = (
    "/*" + "*" * 70 + "\n"
    " * Step:            Load one            A5BUSCO1.BZ00000A *\n"
    " * Transform:       Table Loader                        *\n"
    " " + "*" * 70 + "/\n"
)


def _blocks(where: str) -> dict[str, str]:
    q = f'"{_SECRET}"'
    at200, at300 = 200 + _PLACES[where], 300 + _PLACES[where]
    return {
        "no_set": _padded(
            "data mart.a; ",
            f"K = {q}; run;",
            at200,
        ),
        "merge": _padded(
            "data mart.b; merge src.a src.b; ",
            f"K = {q} || ID; run;",
            at200,
        ),
        "odd": _padded(
            "data mart.c; set src.a; ",
            f"frob {q}; run;",
            at200,
        ),
        "sort": _padded(
            "proc sort data=src.a out=mart.d(keep=x--z); ",
            f"where K = {q}; by ID; run;",
            at200,
        ),
        "means": _padded(
            "proc means data=src.a; ",
            f"where K = {q}; output out=mart.e sum=T; run;",
            at200,
        ),
        "append": _padded(
            "proc append base=mart.f data=src.a; ",
            f"where K = {q}; run;",
            at200,
        ),
        "transpose": _padded(
            "proc transpose data=src.a out=mart.g; ",
            f"where K = {q}; id N; var M; run;",
            at200,
        ),
        "star": _padded(
            "proc sql; create table mart.h as select * from src.zz ",
            f"where K = {q}; quit;",
            at200,
        ),
        "insert": _padded(
            "proc sql; insert into mart.i select * from src.a ",
            f"where K = {q}; quit;",
            at200,
        ),
        "call": _padded(
            "%load(a, ",
            f"b={q});",
            at200,
        ),
        "remote": _padded(
            "rsubmit;\ndata mart.j; set src.a; ",
            f"K = {q}; run;\nendrsubmit;",
            at200,
        ),
        "remote300": _padded(
            "rsubmit;\ndata mart.k; set src.a; ",
            f"K = {q}; run;\nendrsubmit;",
            at300,
        ),
    }


@pytest.mark.parametrize("where", _PLACES)
def test_sas_parse_writes_no_part_of_a_password(
    tmp_path: Path, where: str
) -> None:
    code = tmp_path / "code"
    code.mkdir()
    for name, block in _blocks(where).items():
        (code / f"{name}.sas").write_text(_LET + _STEP + block + "\n")
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    result = CliRunner().invoke(
        parse_main,
        ["--code-dir", str(code), "--output", str(out)]
        + ["--report", str(report)],
    )
    assert result.exit_code == 0, result.output
    written = result.output + out.read_text() + report.read_text()
    assert "XXXX" in written
    assert _SECRET[:6] not in written


@pytest.mark.parametrize("cut_at", [20, 40, 50, 60, 120, 160, 200, 300])
def test_sas_dbt_writes_no_part_of_a_password(
    tmp_path: Path, cut_at: int
) -> None:
    code = tmp_path / "code"
    code.mkdir()
    q = f'"{_SECRET}"'
    for where, shift in _PLACES.items():
        pad = "x" * max(cut_at + shift - 8, 0)
        for name, text in {
            "expr": f"data mart.a; set src.a; K = {pad} {q} {q}; run;",
            "cond": f"data mart.b; set src.a(where=({pad} {q} ~~ 1)); run;",
            "import": f"proc import {pad} {q} junk; run;",
            "change": "proc datasets lib=mart; modify a; "
            f"zap {pad} {q}; run; quit;",
            "sql": f"proc sql; update mart.c set {pad} {q}; quit;",
            "format": f"proc format; value f {pad} {q}; run;",
            "proc": f"proc sort data=src.a {pad} {q}; by ID; run;",
        }.items():
            (code / f"{name}_{where}.sas").write_text(_LET + text + "\n")
    out = tmp_path / "out"
    result = CliRunner().invoke(
        dbt_main, ["--code-dir", str(code), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    written = {"screen": result.output} | {
        p.name: p.read_text() for p in out.rglob("*") if p.is_file()
    }
    assert not [n for n, text in written.items() if _SECRET[:6] in text]


def test_a_comment_wrapped_inside_a_password_writes_no_part_of_it(
    tmp_path: Path,
) -> None:
    secret = "Zq4-" + "Not-Real-Example-1"
    code = tmp_path / "code"
    code.mkdir()
    for size in range(30, 75, 3):
        for form, said in {
            "quoted": f'"{secret}"',
            "option": f"password={secret}",
        }.items():
            (code / f"{form}_{size}.sas").write_text(
                f"%let dbpass = {secret};\n"
                f"/* {('word ' * 15)[:size]} {said} end */\n"
                f"data mart.{form}{size}; set src.a; K = 1; run;\n"
            )
    out = tmp_path / "out"
    result = CliRunner().invoke(
        dbt_main, ["--code-dir", str(code), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    models = [p.read_text() for p in out.rglob("*.sql")]
    assert sum("word word" in text for text in models) >= 30
    parts = ("Zq4", "Not-Real", "Example-1")
    assert not [t for t in models if any(part in t for part in parts)]


def test_a_common_word_is_blanked_quickly_in_a_long_text() -> None:
    known = KnownPasswords("%let dbpass = data;")
    text = "data mart.a; set src.data; K = 'data'; run;\n" * 5000
    assert len(text) > 200_000
    start = time.monotonic()
    blanked = known.blank(text)
    assert time.monotonic() - start < 10
    assert "'XXXX'" in blanked


# Slices of lists and hashes, not of text that is written out.
_NOT_TEXT = {"NAMED", "DIFF_LINES", "LISTED", "SHOWN"}


def _bare_cut(node: ast.expr | None) -> bool:
    if isinstance(node, ast.BinOp):
        return _bare_cut(node.left) or _bare_cut(node.right)
    if isinstance(node, ast.Constant):
        return isinstance(node.value, int) and node.value >= 20
    return (
        isinstance(node, ast.Name)
        and node.id.strip("_").isupper()
        and node.id not in _NOT_TEXT
    )


def test_every_cut_of_a_text_goes_through_cut() -> None:
    root = Path(sas_lineage.__file__).parent
    found = [
        f"{path.relative_to(root)}:{node.lineno}"
        for path in root.rglob("*.py")
        if path.name != "secrets.py"
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Subscript)
        and isinstance(node.slice, ast.Slice)
        and _bare_cut(node.slice.upper)
    ]
    assert not found, "use sas_lineage.secrets.cut"
