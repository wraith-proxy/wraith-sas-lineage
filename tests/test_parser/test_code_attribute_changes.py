"""What later steps and macro values do to stated facts (#219)."""

import json

import pytest

from tests.test_parser.test_log_listing import _columns, _facts

_HEAD = 'libname mart "/data/mart";\n'
_STEP = "data mart.o; format y {} ; set raw.o; keep y; run;\n"
_SECRET = "Zq9secretpw"
_LIBNAME = "libname d oracle user=u password={};\n"


@pytest.mark.parametrize(
    "log, code, shown",
    [
        (
            "",
            f"%let p={_SECRET}; "
            + _LIBNAME.format("&p")
            + _STEP.format("&p.."),
            "&p..",
        ),
        (
            f"SYMBOLGEN:  Macro variable DBPW resolves to {_SECRET}\n",
            _LIBNAME.format("&dbpw") + _STEP.format("&dbpw.."),
            "&dbpw..",
        ),
        (
            "",
            _LIBNAME.format(_SECRET)
            + f"%let f={_SECRET};\n"
            + _STEP.format("&f.."),
            "&f..",
        ),
        (
            "",
            f"%let p={_SECRET}; "
            + _LIBNAME.format("&p")
            + _STEP.format("$&p.."),
            "$&p..",
        ),
    ],
)
def test_no_password_reaches_a_format(tmp_path, log, code, shown):
    columns = _columns(tmp_path, log, _HEAD + code)

    written = (tmp_path / "p.json").read_text()
    assert _SECRET.lower() not in written.lower()
    assert columns["O.Y"]["format"] == shown
    json.loads(written)


def _run(tmp_path, *steps: str) -> dict:
    return _columns(tmp_path, "", _HEAD + "\n".join(steps))


_FIRST = "data mart.o; set raw.o; format y date9.; keep y z; run;"


@pytest.mark.parametrize(
    "second, facts",
    [
        # Only the fact the later step states is replaced.
        (
            "data mart.o; set mart.o; length y 8; keep y z; run;",
            ("NUM", 8, "date9."),
        ),
        (
            "data mart.o; set mart.o; format y; keep y z; run;",
            ("UNKNOWN", None, None),
        ),
        # Made anew, without reading itself.
        (
            "data mart.o; set raw.p; keep y z; run;",
            ("UNKNOWN", None, None),
        ),
        (
            "data mart.o; set mart.o(drop=y) raw.p; keep y z; run;",
            ("UNKNOWN", None, None),
        ),
        ("proc sort data=mart.o; by z; run;", ("UNKNOWN", None, "date9.")),
        (
            "proc sql; create table mart.o as select y, z from mart.o; quit;",
            ("UNKNOWN", None, "date9."),
        ),
        (
            "proc sql; create table mart.o as "
            "select y + 1 as y, z from mart.o; quit;",
            ("UNKNOWN", None, None),
        ),
        (
            "proc datasets lib=mart; modify o; format y ddmmyy10.; quit;",
            ("UNKNOWN", None, "ddmmyy10."),
        ),
        (
            "proc datasets lib=mart nolist;\n modify o;\n"
            " attrib y format=ddmmyy10.;\nrun; quit;",
            ("UNKNOWN", None, "ddmmyy10."),
        ),
        (
            "proc datasets lib=mart; modify o; format y; quit;",
            ("UNKNOWN", None, None),
        ),
        (
            "proc datasets lib=mart; modify o; rename y=old z=y; quit;",
            ("UNKNOWN", None, None),
        ),
    ],
)
def test_a_later_step_changes_a_column_fact_by_fact(tmp_path, second, facts):
    columns = _run(tmp_path, _FIRST, second)

    assert _facts(columns["O.Y"]) == facts


@pytest.mark.parametrize(
    "second",
    [
        "data mart.o; set mart.o(rename=(y=w)); keep w; run;",
        "data mart.o; set mart.o; rename y=w; run;",
        "data mart.o(rename=(y=w)); set mart.o; keep y; run;",
    ],
)
def test_a_rename_moves_the_facts(tmp_path, second):
    columns = _run(tmp_path, _FIRST, second)

    assert columns["O.W"]["format"] == "date9."


_CONVERT = "length y $ 8; ynum=input(y,date9.); format ynum ddmmyy10.;"


@pytest.mark.parametrize(
    "step",
    [
        "data mart.o(drop=y rename=(ynum=y)); set raw.o; "
        + _CONVERT
        + " run;",
        "data mart.o; set raw.o; " + _CONVERT + " drop y; rename ynum=y; run;",
    ],
)
def test_the_type_conversion_idiom(tmp_path, step):
    columns = _run(tmp_path, step)

    assert _facts(columns["O.Y"]) == ("UNKNOWN", None, "ddmmyy10.")
