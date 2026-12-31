"""The names a model procedure reads are columns of its input (#403).

Every program is an invented bus company one; the expected values are
worked out by hand from SAS's rules.
"""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

HEAD = "libname l 'x';\ndata s; set l.src; run;\ndata t; set s; run;\n"


def copies(*names: str) -> set[tuple[str, str]]:
    """The hops that end in t's columns, from s and from l.src."""
    return {
        (f"work.t.{n}", f"{source}.{n}")
        for n in names
        for source in ("work.s", "l.src")
    }


def read(tmp_path, code: str, head: str = HEAD) -> set[tuple[str, str]]:
    return set(hops(parse(tmp_path, {"j.sas": head + code}), every=True))


PROCS = {
    "logistic": (
        "proc logistic data=t; where z=1; model y=x1; run;",
        ("y", "x1", "z"),
    ),
    "no data=": ("proc logistic; model y=x1; run;", ("y", "x1")),
    "reg": (
        "proc reg data=t; fit: model y = x1 x2 / vif; run; quit;",
        ("y", "x1", "x2"),
    ),
    "glm": (
        "proc glm data=t; model y = a|b c*d e(f) @2 / solution; run;",
        ("y", "a", "b", "c", "d", "e", "f"),
    ),
    "genmod": (
        "proc genmod data=t; model n/m = a*b / dist=bin offset=o; run;",
        ("n", "m", "a", "b", "o"),
    ),
    "phreg": (
        "proc phreg data=t; model time*censor(0)=x1; run;",
        ("time", "censor", "x1"),
    ),
    "response options": (
        "proc logistic data=t; model y(event='1') = x1 / link=logit; run;",
        ("y", "x1"),
    ),
    "data= options": (
        "proc logistic data=t(keep=y x1 k where=(w>0)); model y=x1; run;",
        ("y", "x1", "k", "w"),
    ),
    "list not written out": (
        "proc reg data=t; model y = x: z; run;",
        ("y",),
    ),
    "comments": (
        "proc logistic data=t; model y /* no4 */ = x1 /* / offset=no5 */;\n"
        "where z=1 /* and no6=1 */; run;",
        ("y", "x1", "z"),
    ),
    "made by programming statements": (
        "proc phreg data=t; model time*c(0)=x1 xt xu xv; xt=x2*log(time);\n"
        "if x1=1 then xu=1; else do; xv=2; end; run;",
        ("time", "c", "x1"),
    ),
    "made in an array": (
        "proc phreg data=t; model time=x1 a1 a2; array a{2} a1 a2;\n"
        "do i=1 to 2; a{i}=x1*i; end; run;",
        ("time", "x1"),
    ),
    "made by effect": (
        "proc logistic data=t; effect spl=spline(x1); model y=spl x2; run;",
        ("y", "x2"),
    ),
    "response option without a value": (
        "proc logistic data=t; model y(descending)=x1; run;",
        ("y", "x1"),
    ),
    "macro left": ("proc reg data=t; model y = &xs; run;", ("y",)),
}


@pytest.mark.parametrize("code,names", PROCS.values(), ids=PROCS)
def test_names_read_are_columns(tmp_path, code, names):
    assert read(tmp_path, code) == copies(*names)


NOTHING = {
    "renamed on input": (
        "proc logistic data=t(rename=(a=y)); model y=x1; run;"
    ),
    "another procedure": "proc print data=t; where z=1; run;",
    "made by code not read since": (
        "proc optmodel; create data t from [i] x; quit;\n"
        "proc logistic data=t; model y=x1; run;"
    ),
}


@pytest.mark.parametrize("code", NOTHING.values(), ids=NOTHING)
def test_nothing_is_asked(tmp_path, code):
    assert read(tmp_path, code) == set()


def test_no_column_is_made_up_for_a_listed_table(tmp_path):
    head = "libname l 'x';\ndata t; set l.src(keep=x1); keep x1; run;\n"
    code = "proc logistic data=t; model y=x1; run;"
    assert read(tmp_path, code, head) == {("work.t.x1", "l.src.x1")}


def test_a_later_step_does_not_give_the_columns(tmp_path):
    code = "proc reg data=t; model y=x1; run;\ndata t; set l.other; run;"
    head = "libname l 'x';\ndata t; set l.src; run;\n"
    assert read(tmp_path, code, head) == {
        (f"work.t.{n}", f"l.src.{n}") for n in ("y", "x1")
    }


VISITS = "libname l 'x';\ndata t; set l.visits; run;\n"


def visits(*names: str) -> set[str]:
    return {f"l.visits.{n}" for n in names}


def read_from_l(tmp_path, code: str, head: str = VISITS) -> set[str]:
    """The columns of l.visits a chain starts at; a chain that goes on into
    the step's own table ends there, not in t."""
    found = read(tmp_path, code, head)
    return {source for _, source in found if source.startswith("l.")}


WRITING = {
    "ods output": (
        "proc reg data=t; ods output ParameterEstimates=est;\n"
        "model score = age; run;",
        ("score", "age"),
    ),
    "ods output before the step": (
        "ods output ParameterEstimates=est;\n"
        "proc reg data=t; model score = age; run;",
        ("score", "age"),
    ),
    "outest=": (
        "proc reg data=t outest=e; model score = age; run;",
        ("score", "age"),
    ),
    "output out=": (
        "proc logistic data=t; model score = age; freq n;\n"
        "output out=o p=pred; run;",
        ("score", "age", "n"),
    ),
    "weight": (
        "proc reg data=t outest=e; model score = age; weight w; run;",
        ("score", "age", "w"),
    ),
    "weight option, no output": (
        "proc logistic data=t; model score = age; weight w / norm; run;",
        ("score", "age", "w"),
    ),
    "names made in the step": (
        "proc logistic data=t outest=e; effect s=spline(age);\n"
        "array v{2} v1 v2; n = 1;\n"
        "model score = s v1 age; freq n; run;",
        ("score", "age"),
    ),
}


@pytest.mark.parametrize("name", WRITING)
def test_a_model_step_that_writes_a_table_reads_its_names(tmp_path, name):
    code, names = WRITING[name]
    assert read_from_l(tmp_path, code) == visits(*names)


def test_a_name_the_listed_input_lacks_is_not_asked_of_it(tmp_path):
    head = "libname l 'x';\ndata t; set l.visits(keep=score); run;\n"
    code = "proc reg data=t outest=e; model score = age; weight w; run;"
    assert read_from_l(tmp_path, code, head) == visits("score")
