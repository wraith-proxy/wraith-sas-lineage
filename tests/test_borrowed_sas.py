"""SAS that others wrote: both commands finish and account for the code.

The files under `tests/fixtures/borrowed/` prove robustness. They are not
translation coverage: nothing here says what the output should be, only that
each command ends, without a traceback, and that no statement goes missing.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from math import ceil
from pathlib import Path

import pytest
from sas_lexer import lex_program_from_str
from sas_lexer.token_channel import TokenChannel

from sas_lineage.translator.macros import expand

ROOT = Path(__file__).resolve().parents[1]
BORROWED = Path(__file__).parent / "fixtures" / "borrowed"
SOURCES = ("sas-lexer", "enlighten-apply")
LEXER_SNIPPETS = (
    BORROWED
    / "sas-lexer/crates/sas-lexer/src/lexer/tests/test_inline_strings.rs"
)
LEXER_SAMPLES = LEXER_SNIPPETS.parent / "samples"

BATCH_SIZE = 200
PROCESS_LIMIT = 90
PROGRAM_LIMIT = 20

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\"}
RAW_OPEN = re.compile(r'(?<![\w])b?r(#*)"')
CHAR = re.compile(r"'(?:\\u\{[0-9a-fA-F]+\}|\\x[0-9a-fA-F]{2}|\\.|[^\\'])'")


def rust_strings(source: str) -> list[str]:
    """Every string literal in a Rust file, in order, as the text it holds.

    Comments and character literals such as `'"'` are stepped over.
    """
    found: list[str] = []
    i = 0
    while i < len(source):
        if source.startswith("//", i):
            i = _after(source, "\n", i)
        elif source.startswith("/*", i):
            i = _after(source, "*/", i) + 2
        elif raw := RAW_OPEN.match(source, i):
            end = source.index('"' + raw.group(1), raw.end())
            found.append(source[raw.end() : end])
            i = end + 1 + len(raw.group(1))
        elif source[i] == "'":
            char = CHAR.match(source, i)
            i = char.end() if char else i + 1
        elif source[i] == '"':
            text, i = _quoted(source, i + 1)
            found.append(text)
        else:
            i += 1
    return found


def _after(source: str, mark: str, start: int) -> int:
    end = source.find(mark, start)
    return len(source) if end < 0 else end


def _quoted(source: str, i: int) -> tuple[str, int]:
    out: list[str] = []
    while source[i] != '"':
        if source[i] != "\\":
            out.append(source[i])
            i += 1
            continue
        kind = source[i + 1]
        if kind == "\n":
            i += 2
            while source[i] in " \t\r\n":
                i += 1
        elif kind == "u":
            end = source.index("}", i)
            out.append(chr(int(source[i + 3 : end], 16)))
            i = end + 1
        elif kind == "x":
            out.append(chr(int(source[i + 2 : i + 4], 16)))
            i += 4
        else:
            out.append(ESCAPES.get(kind, kind))
            i += 2
    return "".join(out), i + 1


def lexer_snippets() -> list[str]:
    """The SAS in `sas-lexer`'s inline tests: each distinct, non-blank
    string literal once. Some are token text only, which is fine input."""
    text = LEXER_SNIPPETS.read_bytes().decode("utf-8")
    return list(dict.fromkeys(s for s in rust_strings(text) if s.strip()))


SNIPPETS = lexer_snippets()
SNIPPET_BATCHES = [
    f"sas-lexer-snippets-{n}" for n in range(ceil(len(SNIPPETS) / BATCH_SIZE))
]
BATCHES = ["enlighten-apply", "sas-lexer-samples", *SNIPPET_BATCHES]


@pytest.fixture(scope="module")
def code_dirs(tmp_path_factory) -> dict[str, Path]:
    dirs = {
        "enlighten-apply": BORROWED / "enlighten-apply",
        "sas-lexer-samples": LEXER_SAMPLES,
    }
    for n, name in enumerate(SNIPPET_BATCHES):
        folder = tmp_path_factory.mktemp(name)
        chunk = SNIPPETS[n * BATCH_SIZE : (n + 1) * BATCH_SIZE]
        for k, text in enumerate(chunk):
            (folder / f"s{n * BATCH_SIZE + k:04d}.sas").write_bytes(
                text.encode("utf-8")
            )
        dirs[name] = folder
    return dirs


def sas_files(folder: Path) -> list[Path]:
    return sorted(folder.rglob("*.sas"))


def program_text(path: Path) -> str:
    return path.read_text(errors="replace")


def statements_in(text: str) -> int:
    """Statements by the lexer alone: each semicolon on the code channel,
    plus a last statement that never reaches its semicolon."""
    tokens, _errors, _buffer = lex_program_from_str(text)
    code = [
        t.token_type.name
        for t in tokens
        if t.channel == TokenChannel.DEFAULT and t.token_type.name != "EOF"
    ]
    return code.count("SEMI") + bool(code and code[-1] != "SEMI")


def command(name: str) -> str:
    found = shutil.which(name, path=str(Path(sys.executable).parent))
    assert found, f"{name} is not installed next to {sys.executable}"
    return found


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    """The command, killed if it passes PROCESS_LIMIT seconds."""
    try:
        done = subprocess.run(
            args,
            capture_output=True,
            timeout=PROCESS_LIMIT,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f"passed {PROCESS_LIMIT}s and was killed: {args[:3]}")
    assert "Traceback" not in done.stderr + done.stdout, done.stderr[-2000:]
    assert done.returncode == 0, (done.stdout + done.stderr)[-2000:]
    return done


COUNTS = re.compile(
    r"(\d+) programs, (\d+) statements: (\d+) in \d+ steps, "
    r"(\d+) in \d+ Stubs, (\d+) not translated"
)


def test_the_cutter_reads_rust_strings():
    source = (
        '// "not this"\n'
        'let a = "x\\n\\"y\\"\\u{1F525}";\n'
        "let q = '\"';\n"
        'let r = r#"raw "quoted" \\n"#;\n'
        'let c = "one \\\n      two";\n'
    )
    assert rust_strings(source) == [
        'x\n"y"\U0001f525',
        'raw "quoted" \\n',
        "one two",
    ]


def test_the_lexer_inline_tests_give_hundreds_of_snippets():
    assert len(SNIPPETS) > 500
    assert any("%macro" in s.lower() or "%put" in s for s in SNIPPETS)


@pytest.mark.parametrize("source", SOURCES)
def test_the_files_match_the_originals_byte_for_byte(source):
    folder = BORROWED / source
    listed = {}
    for line in (folder / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        listed[name] = digest
    kept = {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*")
        if p.is_file() and p.name not in {"SOURCE.md", "SHA256SUMS"}
    }
    assert kept == set(listed)
    for name, digest in listed.items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == (
            digest
        ), name


@pytest.mark.parametrize("source", SOURCES)
def test_each_source_names_its_commit_and_licence(source):
    text = (BORROWED / source / "SOURCE.md").read_text()
    assert re.search(r"\b[0-9a-f]{40}\b", text)
    assert re.search(r"AGPL-3\.0|Apache-2\.0", text)
    assert re.search(r"\d{4}-\d{2}-\d{2}", text)
    assert list((BORROWED / source).glob("LICENSE*"))


def test_git_does_not_touch_line_endings_or_ignore_the_files():
    if not (ROOT / ".git").exists():
        pytest.skip("not a git checkout")
    some = (
        "tests/fixtures/borrowed/enlighten-apply/SVM/Multinomial/"
        "SAS_SVM_DAG.sas"
    )
    attrs = subprocess.run(
        ["git", "check-attr", "text", "eol", "--", some],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "text: unset" in attrs
    names = "\n".join(
        p.relative_to(ROOT).as_posix()
        for p in BORROWED.rglob("*")
        if p.is_file()
    )
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "--stdin"],
        cwd=ROOT,
        input=names,
        capture_output=True,
        text=True,
    )
    assert ignored.stdout == "", ignored.stdout[:500]


@pytest.mark.parametrize("batch", BATCHES)
def test_sas_dbt_finishes_and_accounts_for_every_statement(
    batch, code_dirs, tmp_path
):
    folder = code_dirs[batch]
    files = sas_files(folder)
    expected = sum(statements_in(expand(program_text(f)).text) for f in files)

    done = run(
        [
            command("sas-dbt"),
            "--code-dir",
            str(folder),
            "--output",
            str(tmp_path / "dbt"),
            "--time-limit",
            str(PROGRAM_LIMIT),
        ]
    )

    found = COUNTS.search(done.stdout)
    assert found, done.stdout[-1000:]
    programs, statements, in_steps, in_stubs, left = map(int, found.groups())
    failed = [ln for ln in done.stdout.splitlines() if ": program " in ln]
    assert not failed, failed[:5]
    assert programs == len(files)
    assert statements == expected
    assert in_steps + in_stubs + left == expected


@pytest.mark.parametrize("batch", BATCHES)
def test_sas_parse_finishes_and_flags_what_it_could_not_trace(
    batch, code_dirs, tmp_path
):
    folder = code_dirs[batch]
    files = sas_files(folder)

    run(
        [
            command("sas-parse"),
            "--code-dir",
            str(folder),
            "--output",
            str(tmp_path / "provenance.json"),
            "--report",
            str(tmp_path / "parse_report.json"),
        ]
    )

    provenance = json.loads((tmp_path / "provenance.json").read_text())
    report = json.loads((tmp_path / "parse_report.json").read_text())
    assert report["job_count"] == len(files)
    assert len(provenance["jobs"]) == len(files)
    flags = provenance["flags"]
    assert report["flag_count"] == len(flags)
    assert sum(report["flags_by_reason"].values()) == len(flags)
    assert all(f["reason"] and f["ref_id"] for f in flags)


def test_the_built_package_holds_none_of_them(tmp_path):
    uv = shutil.which("uv")
    assert uv, "uv is needed to build the package"
    subprocess.run(
        [uv, "build", "--out-dir", str(tmp_path)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        timeout=PROCESS_LIMIT,
    )
    (wheel,) = tmp_path.glob("*.whl")
    (sdist,) = tmp_path.glob("*.tar.gz")
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
    with tarfile.open(sdist) as t:
        names += t.getnames()
    assert any(n.endswith("sas_lineage/parser/cli.py") for n in names)
    assert [n for n in names if "fixtures/borrowed" in n] == []
