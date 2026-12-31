"""PROC DATASETS MODIFY RENAME renames the column where the table stands.
Every program is invented."""

import pytest

from tests.test_parser.test_data_step_forms_cli import columns, of
from tests.test_parser.test_user_program_lineage import hops, parse

MADE = """\
libname mart '/m';
data work.v; set mart.src(keep=a c d); run;
"""
RENAME = "proc datasets lib=work nolist; modify v; rename a=b; quit;\n"
READ = "data mart.z; set work.v; run;\n"


def run(tmp_path, code: str, made: str = MADE) -> dict:
    return parse(tmp_path, {"j.sas": made + code})


def traced(p: dict, table: str) -> dict[str, set[str]]:
    """Every column each column of `table` is traced back to."""
    found: dict = {}
    for target, source in hops(p, every=True):
        name, column = target.rsplit(".", 1)
        if name == table:
            found.setdefault(column, set()).add(source)
    return found


def refused(p: dict) -> bool:
    return any("modify statement" in g["context"] for g in p["gaps"])


def test_the_new_name_stands_in_place_of_the_old(tmp_path):
    p = run(tmp_path, RENAME + READ)

    assert traced(p, "mart.z") == {
        "b": {"work.v.b", "work.v.a", "mart.src.a"},
        "c": {"work.v.c", "mart.src.c"},
        "d": {"work.v.d", "mart.src.d"},
    }
    assert p["gaps"] == []
    texts = {x["id"]: x["text"] for x in p["statements"]}
    cols = {c["id"]: c["name"] for c in p["columns"]}
    (renaming,) = {
        texts[h["statement_id"]]
        for h in p["lineage_chain"]
        if cols[h["source_column_id"]] == "a" and h["chain_order"] == 2
    }
    assert "rename a=b" in renaming


def test_the_table_left_with_no_reader(tmp_path):
    p = run(tmp_path, RENAME)

    assert of(p, "work.v")["b"] == {"work.v.a"}
    assert columns(p, "work.v") == {"a", "b", "c", "d"}


def test_a_table_never_listed_still_gives_the_new_name_its_hop(tmp_path):
    p = run(tmp_path, RENAME + READ, made="libname mart '/m';\n")

    assert traced(p, "mart.z")["b"] == {"work.v.b", "work.v.a"}
    assert "a" not in columns(p, "mart.z")
    assert any("not listed" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "modify",
    [
        "modify v; rename a=b c=e;",
        "modify v; rename a=b; rename c=e;",
        "modify v; label a='x'; rename a=b c=e; format b 8.; informat d 8.;",
        "modify v; rename a=b; run; modify v; rename c=e;",
    ],
)
def test_several_pairs_and_groups(tmp_path, modify):
    p = run(tmp_path, f"proc datasets lib=work; {modify} quit;\n" + READ)

    found = traced(p, "mart.z")
    assert set(found) == {"b", "d", "e"}
    assert found["b"] == {"work.v.b", "work.v.a", "mart.src.a"}
    assert found["e"] == {"work.v.e", "work.v.c", "mart.src.c"}
    assert p["gaps"] == []


def test_a_name_renamed_twice_is_traced_through(tmp_path):
    steps = "modify v; rename a=b; run; modify v; rename b=e;"
    p = run(tmp_path, f"proc datasets lib=work; {steps} quit;\n" + READ)

    found = traced(p, "mart.z")
    assert set(found) == {"c", "d", "e"}
    assert found["e"] == {"work.v.e", "work.v.b", "work.v.a", "mart.src.a"}
    assert p["gaps"] == []


def test_a_table_of_a_permanent_library(tmp_path):
    p = run(
        tmp_path,
        "libname keep '/k';\n"
        "data keep.m; set mart.src(keep=a c); run;\n"
        "proc datasets library=keep; modify m; rename a=b; quit;\n"
        "data mart.z; set keep.m; run;\n",
    )

    assert traced(p, "mart.z")["b"] == {"keep.m.b"}
    assert of(p, "keep.m")["b"] == {"keep.m.a"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "modify",
    [
        # SAS: the new name must not be a variable of the data set
        "modify v; rename a=b b=a;",
        "modify v; rename a=c c=a;",
        "modify v; rename a=c;",
        "modify v; rename nothere=b;",
        "modify v; rename a=b a=e;",
        "modify v; rename a=b c=b;",
        "modify v; rename a=b b=e;",
        "modify v; rename a=b; length c 8;",
        "modify v; rename a='b c'n;",
    ],
)
def test_a_rename_that_cannot_be_followed_is_a_gap(tmp_path, modify):
    p = run(tmp_path, f"proc datasets lib=work; {modify} quit;\n" + READ)

    assert refused(p)
    assert not any(
        source.startswith("work.v.") and source != f"work.v.{column}"
        for column, sources in traced(p, "mart.z").items()
        for source in sources
    )


def test_a_swap_through_a_third_name_runs_in_no_circle(tmp_path):
    steps = (
        "modify v; rename a=t; run; modify v; rename c=a; run; "
        "modify v; rename t=c;"
    )
    p = run(tmp_path, f"proc datasets lib=work; {steps} quit;\n" + READ)

    assert refused(p)
    # SAS ends with c holding what a held; no one column holds both
    assert "mart.src.a" not in traced(p, "mart.z").get("c", set())


def test_a_run_ends_no_proc_datasets_group(tmp_path):
    steps = (
        "modify v; rename a=b; run; delete gone; run; modify v; rename c=e;"
    )
    p = run(tmp_path, f"proc datasets lib=work; {steps} run;\n" + READ)

    assert set(traced(p, "mart.z")) == {"b", "d", "e"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "between",
    [
        'title "t";',
        "title2 'u'; footnote 'f';",
        "options nonotes;",
        "ods listing close;",
        "libname other '/o';",
        "filename f '/f';",
        "%let n=1;",
        "%put &sysdate;",
        ";",
        "run;",
        "title 't'; run; ;",
    ],
)
def test_only_an_end_of_the_step_ends_the_run_groups(tmp_path, between):
    steps = f"modify v; rename a=b; run; {between} modify v; rename c=e;"
    p = run(tmp_path, f"proc datasets lib=work; {steps} quit;\n" + READ)

    assert set(traced(p, "mart.z")) == {"b", "d", "e"}
    assert p["gaps"] == []


def test_a_global_statement_between_groups_still_takes_effect(tmp_path):
    steps = (
        "modify v; rename a=b; run; libname other '/o'; %let new=e; "
        "modify v; rename c=&new; quit;\n"
    )
    later = "data other.z; set work.v; run;\n"
    p = run(tmp_path, f"proc datasets lib=work; {steps}" + later)

    assert traced(p, "other.z")["e"] == {"work.v.e", "work.v.c", "mart.src.c"}
    assert p["gaps"] == []


def test_run_cancel_ends_the_step(tmp_path):
    steps = "modify v; rename a=b; run cancel; modify v; rename c=e; quit;"
    p = run(tmp_path, f"proc datasets lib=work; {steps}\n" + READ)

    # SAS runs a MODIFY group at once, and what stands after the step's end
    # is no statement of it
    assert set(traced(p, "mart.z")) == {"b", "c", "d"}
