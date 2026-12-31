"""A refused step lists every table it reads and writes."""

import pytest

from tests.test_parser.test_step_names_cli import _HEADER
from tests.test_parser.test_user_program_lineage import parse

HEAD = "libname src '/s';\nlibname mart '/m';\n"
SORT = "proc sort data=src.a(obs=5) out=mart.b"


def read(tmp_path, code):
    """The table hops, the tables with a Gap and the Gaps' text."""
    p = parse(tmp_path, {"j.sas": HEAD + code + "\n"})
    names = {
        t["id"]: f"{t['libref']}.{t['name']}".lower() for t in p["tables"]
    }
    hops = {
        (names[h["source_table_id"]], names[h["target_table_id"]])
        for h in p["table_lineage"]
    }
    gapped = {names.get(g["table_id"]) for g in p["gaps"]}
    return hops, gapped, " ".join(g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "option", ["dupout=mart.d nodupkey", "uniqueout=mart.d nouniquekey"]
)
def test_the_second_table_of_a_sort_is_listed(tmp_path, option):
    hops, gapped, _ = read(tmp_path, f"{SORT} {option}; by k; run;")

    assert hops == {("src.a", "mart.b"), ("src.a", "mart.d")}
    assert gapped == {"mart.b", "mart.d"}


def test_a_sort_in_place_with_dupout_writes_both(tmp_path):
    code = "proc sort data=mart.a dupout=mart.d nodupkey bogus; by k; run;"
    hops, gapped, _ = read(tmp_path, code)

    assert ("mart.a", "mart.d") in hops
    assert gapped == {"mart.a", "mart.d"}


def test_a_refused_append_of_datasets_keeps_its_source(tmp_path):
    code = (
        "proc datasets lib=mart; append base=b data=src.a(obs=5); "
        "append base=c data=d(obs=5); quit;"
    )
    hops, gapped, _ = read(tmp_path, code)

    assert hops == {("src.a", "mart.b"), ("mart.d", "mart.c")}
    assert gapped == {"mart.b", "mart.c"}


def test_a_refused_change_keeps_each_old_name(tmp_path):
    code = "proc datasets lib=mart; change a=b c=d / bogus; quit;"
    hops, gapped, _ = read(tmp_path, code)

    assert hops == {("mart.a", "mart.b"), ("mart.c", "mart.d")}
    assert gapped == {"mart.b", "mart.d"}


def test_an_unknown_header_option_of_datasets_loses_no_table(tmp_path):
    code = "proc datasets lib=mart bogus; append base=b data=src.a; quit;"
    hops, gapped, why = read(tmp_path, code)

    assert hops == {("src.a", "mart.b")}
    assert gapped == {"mart.b"}
    assert "may be incomplete" in why


@pytest.mark.parametrize(
    "code",
    [
        f"{SORT} bogus; by k; run;",
        "proc append base=mart.b data=src.a bogus; run;",
        "proc rank data=src.a out=mart.b bogus; var x; run;",
        "proc means data=src.a bogus; output out=mart.b sum=; var x; run;",
        "proc transpose data=src.a out=mart.b bogus; var x; run;",
        "proc freq data=src.a bogus; tables k / out=mart.b; run;",
        "proc freq data=src.a; tables k / out=mart.b bogus; run;",
    ],
)
def test_an_unknown_option_says_the_list_may_be_short(tmp_path, code):
    _, gapped, why = read(tmp_path, code)

    assert gapped == {"mart.b"}
    assert "may be incomplete" in why


def tables(tmp_path, code):
    p = parse(tmp_path, {"j.sas": code + "\n"})
    return {f"{t['libref']}.{t['name']}".lower() for t in p["tables"]}


CHANGE = "proc datasets lib=work nowarn; change ghost=fresh; quit;"
BOTH = {"work.ghost", "work.fresh"}


@pytest.mark.parametrize(
    "before",
    [
        "",
        "libname src '/s';\noptions nodate;\ntitle 'a';\n",
        "libname src '/s' access=readonly;\nlibname old clear;\n",
        "data a b; v = 1; run;\n"
        "proc datasets lib=work nolist nowarn; delete b nosuch; quit;\n"
        "data _null_; k = exist('a'); put k=; run;\n",
        "proc datasets lib=work nolist; run; quit;\n",
    ],
)
def test_a_change_of_a_member_that_is_missing_makes_no_table(tmp_path, before):
    assert not tables(tmp_path, before + CHANGE) & BOTH


def test_the_other_names_of_the_change_are_still_followed(tmp_path):
    code = (
        "data work.a; set sashelp.class; run;\n"
        "proc datasets nowarn; change ghost=fresh a=b; quit;"
    )
    found = tables(tmp_path, code)

    assert "work.b" in found
    assert not found & BOTH


@pytest.mark.parametrize(
    "before",
    [
        "data ghost; set sashelp.class; run;\n",
        "%include 'not_there.sas';\n",
        "%make_it\n",
        "%make_it()\n",
        "data &name; set sashelp.class; run;\n",
        "proc sort data=sashelp.class out=c bogus; by age; run;\n",
        "proc unheard of; run;\n",
        "data _null_; call execute('data ghost; run;'); run;\n",
        "data a; set sashelp.class; call execute('data ghost; run;'); run;\n",
        "proc datasets; copy in=sashelp out=work; quit;\n",
        "options user=mart;\n",
        "libname w (work);\ndata w.ghost; set sashelp.class; run;\n",
        'libname w "%sysfunc(pathname(work))";\n',
        "data a; set sashelp.class; run;\n"
        "proc print data=a; ods output print=ghost; run;\n",
    ],
)
def test_a_member_that_may_be_there_is_still_renamed(tmp_path, before):
    assert BOTH <= tables(tmp_path, before + CHANGE)


@pytest.mark.parametrize(
    "earlier",
    [
        "copy in=src out=work;",
        "copy in=src out=work; exclude x;",
        "change a=b;",
    ],
)
def test_after_another_statement_of_its_step_it_is_still_renamed(
    tmp_path, earlier
):
    code = (
        "libname src '/s';\nproc datasets lib=work nowarn; "
        f"{earlier} change ghost=fresh; quit;"
    )

    assert BOTH <= tables(tmp_path, code)


@pytest.mark.parametrize(
    "change",
    [
        "proc datasets lib=work; change ghost=fresh; quit;",
        "proc datasets lib=mart nowarn; change ghost=fresh; quit;",
    ],
)
def test_without_nowarn_or_outside_work_it_is_renamed(tmp_path, change):
    names = {t.split(".")[1] for t in tables(tmp_path, change)}

    assert names == {"ghost", "fresh"}


def test_a_member_a_generated_step_may_have_made_is_still_renamed(tmp_path):
    made = _HEADER.format("Load") + "data work.ghost; set ods.a; run;\n"
    user = (
        _HEADER.format("User Written")
        + "/*---- Start of User Written Code ----*/\n"
        + CHANGE
        + "\n/*---- End of User Written Code ----*/\n"
    )

    assert BOTH <= tables(tmp_path, made + user)
