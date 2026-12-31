"""A `%let` in the text of `call execute` or `dosubl` runs as the step does
(#398)."""

import pytest

_LIBS = "libname raw '/d/raw';\nlibname mart '/d/mart';\n%let old=a;\n"
_USE = "data mart.out; set raw.s(keep=a b); z = &old; run;\n"


def _parse(parse_jobs, step: str) -> tuple[set[str], str]:
    """The columns that feed `z`, and the Gaps."""
    parsed = parse_jobs({"JOB_A": _LIBS + step + "\n" + _USE})
    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    feeds = {
        names[h["source_column_id"]]
        for h in parsed["lineage_chain"]
        if names[h["mart_column_id"]] == "z"
    }
    return feeds, " ".join(g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize(
    "step",
    [
        "data _null_; call execute('%let old = b;'); run;",
        "data _null_; call execute('%let old=b'); run;",
        "data _null_; call execute('%let x=b; %let old=&x;'); run;",
        "data _null_; call execute('%nrstr(%let old=b;)'); run;",
        "data _null_; call execute('%let old=b;\ndata w; run;'); run;",
        "data _null_; call execute('data w; run; %let old=b;'); run;",
        "data _null_; rc = dosubl('%let old=b;'); run;",
        "data _null_; do i=1 to 2; call execute('%let old=b;'); end; run;",
        "data _null_; call execute(cats('%let old=', 'b', ';')); run;",
        "data _null_; x='%let old=b;'; call execute(x); run;",
        "data _null_; call execute('%global old; %let old=b;'); run;",
        "%macro m(k); %mend;\n"
        "data _null_; call execute('%let old=b; %m(&old)'); run;",
        # double quotes: run as the step compiles, whether it is called or not
        'data _null_; call execute("%let old = b;"); run;',
        'data _null_; if 0 then call execute("%let old = b;"); run;',
    ],
)
def test_the_value_holds_after_the_step(parse_jobs, step):
    feeds, gaps = _parse(parse_jobs, step)

    assert feeds == {"b"}
    assert not gaps


@pytest.mark.parametrize(
    "step",
    [
        "data _null_; set raw.c; if x then call execute('%let old=b;'); run;",
        "data _null_; set raw.c; call execute('%let old=b;'); run;",
        "data _null_; set raw.c; call execute('%let old='||strip(v)||';');"
        " run;",
        "data _null_; set raw.c; call execute('%let '||nm||'=b;'); run;",
        "data _null_; set raw.c; call execute(cats('%let ol', v, '=b;'));"
        " run;",
        "data _null_; set raw.c; rc = dosubl(cats('%let ', nm, '=b;')); run;",
        "data _null_; call execute('%if 0 %then %let old=b;'); run;",
        "data _null_; call execute('%let old=b; %not_here'); run;",
        "data _null_; call execute('%let old=b; data _null_;"
        ' call symputx("old", "a"); run;\'); run;',
    ],
)
def test_a_value_that_may_have_changed_is_not_known(parse_jobs, step):
    feeds, gaps = _parse(parse_jobs, step)

    assert feeds == set()
    assert gaps


@pytest.mark.parametrize(
    "step",
    [
        "data _null_; set raw.c; call execute('%let other=b;'); run;",
        "data _null_; set raw.c; call execute('%let n'||v||'=b;'); run;",
        "data _null_; call execute('data w; x=\"%nrstr(a)\"; run;'); run;",
        "data _null_; set raw.c; call execute('%global old;'); run;",
    ],
)
def test_a_name_the_text_cannot_set_keeps_its_value(parse_jobs, step):
    feeds, gaps = _parse(parse_jobs, step)

    assert feeds == {"a"}
    assert not gaps


@pytest.mark.parametrize("comment", ["/* %let old=b; */", "%* %let old=b;"])
def test_a_let_in_a_comment_does_not_run(parse_jobs, comment):
    step = f"data _null_; call execute('{comment} data w; run;'); run;"

    feeds, _ = _parse(parse_jobs, step)

    assert feeds == {"a"}


def test_a_let_in_a_star_comment_runs(parse_jobs):
    step = "data _null_; call execute('* c %let old=b;; data w; run;'); run;"

    feeds, gaps = _parse(parse_jobs, step)

    assert feeds == {"b"} or "old" in gaps


_NOT_HERE = (
    "the code of %not_here was not supplied, so what it does to this table "
    "is not known"
)


def _told(parse_jobs, step: str) -> list[tuple[str, str]]:
    code = f"libname raw '/d/raw';\n{step}\ndata t; set raw.c(keep=a); run;\n"
    parsed = parse_jobs({"JOB_A": code})
    tables = {t["id"]: t["name"].lower() for t in parsed["tables"]}
    return sorted(
        (tables[g["table_id"]], g["context"]) for g in parsed["gaps"]
    )


@pytest.mark.parametrize(
    "text",
    [
        "%not_here(out=z); %let v=1;",
        "%let v=1; %not_here(out=z)",
        "%not_here(out=z);",
        "%not_here(out=z)",
        "%nrstr(%not_here(out=z);) %let v=1;",
    ],
)
@pytest.mark.parametrize(
    "start", ["", "set raw.c(keep=q); ", "set raw.c(keep=q); if q then "]
)
def test_a_macro_not_supplied_is_told_as_in_open_code(parse_jobs, text, start):
    step = f"data _null_; {start}call execute('{text}'); run;"

    open_code = _told(parse_jobs, "%not_here(out=z);")

    assert open_code == [("z", _NOT_HERE)]
    assert _told(parse_jobs, step) == open_code


def test_a_macro_supplied_is_read_beside_one_that_is_not(parse_jobs):
    step = (
        "%macro here; data y; set raw.c(keep=b); run; %mend;\n"
        "data _null_; call execute('%here; %not_here(out=z);'); run;"
    )
    code = f"libname raw '/d/raw';\n{step}\n"
    parsed = parse_jobs({"JOB_A": code})

    names = {t["name"].lower() for t in parsed["tables"]}
    assert {"y", "z"} <= names
    assert _NOT_HERE in [g["context"] for g in parsed["gaps"]]
    assert "here" not in [g["macro"] for g in parsed["gaps"]]


def test_a_call_run_as_the_step_compiles_is_told_once(parse_jobs):
    step = 'data _null_; call execute("%not_here(out=z);"); run;'

    assert _told(parse_jobs, step) == [("z", _NOT_HERE)]


@pytest.mark.parametrize(
    "text", ["%put z;", "%abort;", "%return;", "%symdel z;", "%sysfunc(z);"]
)
def test_a_macro_statement_is_not_a_macro_not_supplied(parse_jobs, text):
    assert not _told(parse_jobs, f"data _null_; call execute('{text}'); run;")


def test_a_macro_behind_a_condition_is_read_beside_a_let(parse_jobs):
    step = (
        "%macro here; data mart.y; set raw.c(keep=b); run; %mend;\n"
        "data _null_; set raw.q; if n then "
        "call execute('%let v=1; %here;'); run;\n"
    )
    parsed = parse_jobs({"JOB_A": _LIBS + step})

    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    assert ("b", "b") in {
        (names[h["source_column_id"]], names[h["mart_column_id"]])
        for h in parsed["lineage_chain"]
    }
