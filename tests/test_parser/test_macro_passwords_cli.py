"""Whatever a macro reference in a password position can stand for is a
password."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    _gaps,
    _hops,
    _parse,
    _step,
)

# Split, so that detect-secrets does not read the fixtures as real secrets.
_PW = "pass" + "word"
PW = "Quokka" + "20"
HEAD, TAIL = "Quok", "ka21x"
CONNECT = f"libname q oracle user=u {_PW}=&k path=p;"


def _conn(params: str, value: str = "&p") -> str:
    return (
        f"%macro conn({params});\n"
        f"libname q oracle user=u {_PW}={value} path=p;\n%mend;\n"
    )


@pytest.mark.parametrize(
    "setup",
    [
        *(
            f"%let k = %{function}({PW}); {CONNECT}"
            for function in (
                "upcase lowcase trim left cmpres unquote kcmpres".split()
            )
        ),
        f"%let j = {PW}; %let k = %upcase(&j); {CONNECT}",
        f"%let k = {PW}; libname q oracle pw=%upcase(&k) path=p;",
        f"%let k = %substr({PW},1,6); {CONNECT}",
        f"%let k = {PW}; libname q oracle pw=ab%trim(x)&k path=p;",
        f"{_conn('p')}%let k = {PW};\n%conn(&k);",
        f"{_conn('p')}%conn({PW});",
        f"{_conn('p')}%conn(p={PW});",
        f"{_conn('a, p')}%let k = {PW};\n%conn(x, &k);",
        f"{_conn(f'p={PW}')}%conn();",
        f"{_conn('p', '%upcase(&p)')}%conn(%str({PW}));",
    ],
)
def test_what_a_password_reference_stands_for_is_never_written(
    tmp_path, setup
):
    doc, written = _parse(tmp_path, f"{setup}\n{_step(f'z = {PW};')}")
    values = [
        v["value"]
        for s in doc["statements"]
        for v in s.get("macro_values", [])
    ]
    assert PW.lower() not in str(values).lower()
    without_step = written.replace(f"z = {PW}", "")
    assert f"%conn({PW}".lower() not in without_step.lower()
    doc, written = _parse(tmp_path, f"{setup}\n{_step('z = &k;')}")
    assert PW.lower() not in written.lower()


@pytest.mark.parametrize("used", ["&k.&j", "&k.&j.", "&j"])
def test_each_part_of_a_glued_password_is_one(tmp_path, used):
    setup = (
        f"%let k = {HEAD}; %let j = {TAIL};\n"
        f"libname q oracle user=u {_PW}=&k.&j path=p;"
    )
    doc, written = _parse(tmp_path, f"{setup}\n{_step(f'z = {used};')}")
    assert TAIL.lower() not in written.lower()
    assert not _hops(doc) - {("SRC.ONE.Z", "MART.X.Z")}


def test_a_password_inside_a_longer_word_makes_the_word_unknown(tmp_path):
    setup = f"%let k = {PW}; libname q oracle user=u {_PW}=&k.x path=p;"
    doc, written = _parse(tmp_path, f"{setup}\n{_step('z = &k.x;')}")
    assert PW.lower() not in written.lower()
    assert "SRC.ONE.X" not in {s for s, _ in _hops(doc)}
    assert any("&k.x" in gap for gap in _gaps(doc))


def test_a_short_value_blanks_no_column(tmp_path):
    setup = f"%let k = id; libname q oracle user=u {_PW}=&k path=p;"
    doc, _ = _parse(tmp_path, f"{setup}\n{_step('z = id;')}")
    assert ("SRC.ONE.ID", "MART.X.Z") in _hops(doc)
