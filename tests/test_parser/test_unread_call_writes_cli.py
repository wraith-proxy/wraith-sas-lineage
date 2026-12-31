"""A macro call that candidate files define differently is not read: what a
definition may write is still told."""

import json
from pathlib import Path

import pytest

from tests.test_parser.test_macro_known_values_cli import _parse


def _run(
    tmp_path: Path,
    one: str,
    job: str = "%pay;\n",
    reason: str = "step_not_read",
) -> tuple[set[str], list[str]]:
    """Parse a job against two macro files that differ in the table read.

    Args:
        tmp_path: Where the estate is laid out.
        one: The first file's text; the second reads `lib.y` for `lib.x`.
        job: The job's code.
        reason: The Gap reason looked for.

    Returns:
        The tables with such a Gap, and the names listed in
        `unread_unsettled_writes`.

    Raises:
        OSError: The estate or the report cannot be written or read.
    """
    files = {
        "macros/one.sas": one,
        "macros/two.sas": one.replace("lib.x", "lib.y"),
    }
    doc, _ = _parse(tmp_path, job, files=files)
    names = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    gaps = {names[g["table_id"]] for g in doc["gaps"] if g["reason"] == reason}
    listed = json.loads((tmp_path / "r.json").read_text())
    unread = listed.get("unread_unsettled_writes", [])
    return gaps, [w["name"] for w in unread]


def _pay(body: str, params: str = "") -> str:
    """The macro `pay` around `body`.

    Args:
        body: Its statements.
        params: Its parameter list, in parentheses.

    Returns:
        The definition.
    """
    return f"%macro pay{params}; {body} %mend;\n"


@pytest.mark.parametrize(
    "body",
    [
        "proc datasets lib=mart; append base=tgt data=lib.x; quit;",
        "proc datasets; append base=MART.Tgt data=lib.x; run; quit;",
        "PROC DATASETS LIBRARY=mart nolist; APPEND OUT=tgt DATA=lib.x(keep=a"
        " rename=(a=b)); quit;",
        "%let t=tgt; proc datasets lib=mart; append base=&t data=lib.x; quit;",
        "%if &sysdate ne %then %do; proc datasets lib=mart; /* base=no */"
        " append base=tgt data=lib.x; quit; %end;",
    ],
)
def test_datasets_append_leaves_its_base_a_gap(tmp_path, body):
    gaps, _ = _run(tmp_path, _pay(body))
    assert gaps == {"MART.TGT"}


def test_datasets_append_to_a_parameter_default(tmp_path):
    body = "proc datasets lib=mart; append base=&t data=lib.x; quit;"
    gaps, _ = _run(tmp_path, _pay(body, "(t=tgt)"))
    assert gaps == {"MART.TGT"}


@pytest.mark.parametrize(
    "body",
    [
        'title "proc datasets; append base=mart.no data=lib.x;";',
        "* proc datasets; * append base=mart.no data=lib.x;",
    ],
)
def test_quoted_or_commented_appends_are_nothing(tmp_path, body):
    assert _run(tmp_path, _pay(body + " %put lib.x;")) == (set(), [])


@pytest.mark.parametrize(
    "body, name",
    [
        ("data &t; set lib.x; run;", "work.*"),
        ("proc datasets; append base=&t data=lib.x; quit;", "work.*"),
        ("data mart.&t; set lib.x; run;", "mart.*"),
        (
            "proc datasets lib=mart; append base=t_&y data=lib.x; quit;",
            "mart.t_*",
        ),
        ("proc datasets lib=&l; append base=tgt data=lib.x; quit;", "*.tgt"),
        ("proc datasets; append base=mart.&t data=lib.x; quit;", "mart.*"),
    ],
)
def test_a_name_that_does_not_settle_is_listed(tmp_path, body, name):
    gaps, unread = _run(tmp_path, _pay(body))
    assert not gaps
    assert unread == [name]


def test_a_later_step_takes_the_pattern_gap(tmp_path):
    gaps, unread = _run(
        tmp_path,
        _pay("data mart.&t; set lib.x; run;"),
        job="%pay;\ndata out.f; set mart.tgt; run;\n",
        reason="no_source_found",
    )
    assert "MART.*" in gaps
    assert unread == ["mart.*"]


def test_an_unread_include_tells_the_same(tmp_path):
    for name, source in (("one", "x"), ("two", "y")):
        path = tmp_path / "macros" / name / "mod.sas"
        path.parent.mkdir(parents=True)
        path.write_text(
            f"data &t; set lib.{source}; run;\n"
            "proc datasets lib=mart; append base=tgt data=lib.x; quit;\n"
        )
    gaps, unread = _run(tmp_path, "", job='%include "C:\\jobs\\mod.sas";\n')
    assert gaps == {"MART.TGT"}
    assert unread == ["work.*"]


@pytest.mark.parametrize(
    "body, name",
    [
        ("proc datasets lib=mart; append base=&t data=lib.x; quit;", "mart.*"),
        (
            "proc datasets lib=mart; append base=&t. data=lib.x; quit;",
            "mart.*",
        ),
        (
            'proc datasets lib=mart; append base="&t"n data=lib.x; quit;',
            "mart.*",
        ),
        ('proc datasets; append base=mart."&t"n data=lib.x; quit;', "mart.*"),
        ('proc datasets; append base="my &t"n data=lib.x; quit;', "work.*"),
        ('proc append base="&t"n data=lib.x; run;', "work.*"),
        (
            "proc datasets lib=mart; run; append base=&t data=lib.x; quit;",
            "mart.*",
        ),
        (
            "proc datasets dd=mart; append base=t_&y data=lib.x; quit;",
            "mart.t_*",
        ),
    ],
)
def test_the_procedure_library_holds_a_name_that_does_not_settle(
    tmp_path, body, name
):
    assert _run(tmp_path, _pay(body))[1] == [name]


def test_a_read_of_work_is_not_the_procedure_library(tmp_path):
    body = (
        "proc datasets lib=mart; append base=&t data=lib.x; quit;"
        " data mart.f; set all; run;"
    )
    gaps, _ = _run(tmp_path, _pay(body), reason="no_source_found")
    assert "WORK.ALL" not in gaps


def test_a_one_level_data_is_in_the_procedure_library(tmp_path):
    body = "proc datasets lib=mart; append base=&t data=src; quit;"
    _run(tmp_path, _pay(body))
    listed = json.loads((tmp_path / "r.json").read_text())
    inputs = listed["unread_unsettled_writes"][0]["inputs"]
    assert inputs == ["mart.src"]


@pytest.mark.parametrize(
    "body",
    [
        "%if &a=1 %then append base=tgt data=lib.x; ;",
        "%if &a=1 %then %put; %else append base=tgt data=lib.x; ;",
    ],
)
def test_an_append_behind_a_macro_condition(tmp_path, body):
    body = f"proc datasets lib=mart; {body} quit;"
    assert _run(tmp_path, _pay(body))[0] == {"MART.TGT"}


@pytest.mark.parametrize("option", ["dd", "DDNAME", "lib"])
def test_the_aliases_of_library(tmp_path, option):
    body = f"proc datasets {option}=mart; append base=tgt data=lib.x; quit;"
    assert _run(tmp_path, _pay(body))[0] == {"MART.TGT"}


def test_an_alias_of_library_in_code_that_is_read(tmp_path):
    body = "proc datasets dd=mart; append base=tgt data=lib.x; quit;\n"
    assert _run(tmp_path, "", job=body)[0] == {"MART.TGT"}


@pytest.mark.parametrize(
    "body",
    [
        "proc datasets lib=mart; append base=tgt"
        " data=lib.x(where=(base=t_&v)); quit;",
        "proc append base=mart.tgt data=lib.x(where=(base=t_&v)); run;",
    ],
)
def test_nothing_in_data_set_options_is_a_name(tmp_path, body):
    assert _run(tmp_path, _pay(body))[1] == []
    (tmp_path / "read").mkdir()
    doc, _ = _parse(tmp_path / "read", body + "\n")
    assert not [t for t in doc["tables"] if "*" in t["name"]]
