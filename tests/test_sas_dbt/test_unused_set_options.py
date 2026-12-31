"""A `set` option whose variable the step never uses changes nothing."""

import pytest

from .conftest import run_sas_dbt

HEAD = "libname src '/s';\nlibname mart '/m';\n"


def models(tmp_path, options: str, body: str) -> dict[str, str]:
    step = (
        f"data mart.t;\n  set src.trips(keep=route fare){options};\n"
        f"{body}run;\n"
    )
    result, project = run_sas_dbt({"p.sas": HEAD + step}, tmp_path)
    assert result.exit_code == 0, result.output
    folder = project / "models"
    return {
        str(f.relative_to(folder)): f.read_text()
        for f in folder.rglob("*")
        if f.is_file()
    }


BODY = "  cost = fare * 2;\n  keep route cost;\n"


@pytest.mark.parametrize(
    "options",
    [
        " end=last_row",
        " indsname=from",
        " nobs=rows",
        " end=last_row nobs=rows indsname=from",
        "  END = last_row",
    ],
)
def test_an_option_never_used_leaves_the_model_as_it_was(tmp_path, options):
    with_it = models(tmp_path / "a", options, BODY)
    without = models(tmp_path / "b", "", BODY)

    assert with_it == without
    assert not [name for name in with_it if name.startswith("stubs")]


@pytest.mark.parametrize(
    "option, use",
    [
        ("end=done", "if done;"),
        ("end=done", "x = done;"),
        ("end=done", "keep route done;"),
        ("end=done", "drop done;"),
        ("end=done", "where done = 1;"),
        ("end=done", "put done=;"),
        ("end=done", "x = cats(of _char_);"),
        ("end=done", "put _all_;"),
        ("end=done", "x = sum(of _numeric_);"),
        ("end=done", "array a{*} fare -- done; x = a{1};"),
        ("end=done", "array a{*} do:; x = a{1};"),
        ("end=e2", "x = sum(of e1-e3);"),
        ("end=done", "call symputx('n', done);"),
        ("end=done", 'x = "&done_text";'),
        ("end=done", "%check;"),
        ("end=done", "x = vvaluex(route);"),
        ("indsname=from", "by from;"),
        ("indsname=from", "x = from;"),
    ],
)
def test_an_option_that_may_be_used_is_still_a_stub(tmp_path, option, use):
    found = models(tmp_path, f" {option}", f"  {use}\n")

    assert "stubs/t.sql" in found, sorted(found)
