import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main as parse_main

ZEBRA_A = "Zebra" + "96x"
ZEBRA_B = "Zebra" + "95x"
HEADER = """/*==================================================
 * Step: Loader A0001
 *==================================================*/
"""
OPEN = "data MART.X; set SRC.ONE; "


def _parse(
    tmp_path: Path,
    job: str,
    files: dict[str, str] | None = None,
    log: str = "",
    macro_dirs: tuple[str, ...] = ("macros",),
) -> tuple[dict, str]:
    """Runs `sas-parse` on a job.

    Args:
        tmp_path: The test's folder.
        job: The program.
        files: More files, their text by path from `tmp_path`.
        log: The job's log, if any.
        macro_dirs: Folders from `tmp_path`; those there are searched.

    Returns:
        The provenance, and all text written.
    """
    code = tmp_path / "code"
    code.mkdir(exist_ok=True)
    (code / "job.sas").write_text(job)
    args = ["--code-dir", str(code)]
    for name, text in (files or {}).items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        if path.parent == tmp_path:
            path = code / name
        path.write_text(text)
    for folder in macro_dirs:
        if (tmp_path / folder).is_dir():
            args += ["--macro-dir", str(tmp_path / folder)]
    if log:
        (tmp_path / "logs").mkdir(exist_ok=True)
        (tmp_path / "logs" / "job.log").write_text(log)
        args += ["--log-dir", str(tmp_path / "logs")]
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    args += ["--output", str(out), "--report", str(report)]
    result = CliRunner().invoke(parse_main, args)
    assert result.exit_code == 0, result.output
    written = result.output + out.read_text() + report.read_text()
    return json.loads(out.read_text()), written


def _hops(doc):
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    named = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in doc["columns"]
    }
    return {
        (named[e["source_column_id"]], named[e["mart_column_id"]])
        for e in doc["lineage_chain"]
        if e["source_column_id"]
    }


def _sources(doc):
    return sorted(s for s, m in _hops(doc) if m.endswith(".Z"))


def _values(doc):
    return [
        (v["name"].lower(), v["value"])
        for s in doc["statements"]
        for v in s.get("macro_values", [])
    ]


def _gaps(doc):
    return [f["context"] for f in doc["flags"] if "macro" in f["context"]]


def _step(body):
    return f"{HEADER}{OPEN}{body} keep z; run;\n"


@pytest.mark.parametrize(
    "setup",
    [
        f"%let k = {ZEBRA_A}; libname q oracle user=u password=&k path=p;",
        f"%let k = {ZEBRA_A}; %let pw = &k;\n"
        "libname q oracle user=u password=&pw path=p;",
        f"%let k = %str({ZEBRA_B}); libname q oracle user=u pw=&k path=p;",
        f"%let k = {ZEBRA_A}; %let c = user=u password=&k;\n"
        "libname q oracle &c path=p;",
    ],
)
def test_a_password_in_a_macro_variable_is_never_written(tmp_path, setup):
    doc, written = _parse(tmp_path, f"{setup}\n{_step('z = &k;')}")
    assert ZEBRA_A.lower() not in written.lower()
    assert ZEBRA_B.lower() not in written.lower()
    assert _sources(doc) == []


SET_B = "%let k = b;"
FOLDER = {"macros/chgdir.sas": "%macro chgdir; %let k = b; %mend;"}


@pytest.mark.parametrize(
    "between, files",
    [
        ('%include "top.inc";', {"top.inc": SET_B}),
        (
            '%include "top.inc";\n%chginc;',
            {"top.inc": "%macro chginc; %let k = b; %mend;"},
        ),
        ("%chgdir;", FOLDER),
        ('title "Bob\'s"; %let k = b; title2 "Sue\'s";', None),
    ],
)
def test_a_value_set_in_between_is_followed(tmp_path, between, files):
    job = f"%let k = a;\n{between}\n{_step('z = &k;')}"
    doc, _ = _parse(tmp_path, job, files)
    assert _sources(doc) == ["SRC.ONE.B"]
    assert ("k", "a") not in _values(doc)


def test_a_let_in_the_step_runs_before_it(tmp_path):
    job = f"%let k = a;\n{_step('%let k = b; z = &k;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.B"]


SYMPUT = "data _null_; call symput('k','b'); run;"


@pytest.mark.parametrize(
    "between",
    [
        SYMPUT,
        "proc sql; select name into :k from SRC.NAMES; quit;",
        '%include "nowhere.inc";',
        "%symdel k;",
        "data _null_; x = 'k'; call symputx(x, 'b'); run;",
    ],
)
def test_a_value_that_may_have_changed_is_a_gap(tmp_path, between):
    job = f"%let k = a;\n{between}\n{_step('z = &k;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == []
    assert any("k" in c.split(":")[-1] for c in _gaps(doc))
    assert _values(doc) == []


def test_the_log_gives_a_value_set_by_symput(tmp_path):
    job = f"%let k = a;\n{SYMPUT}\n{_step('z = &k;')}"
    log = "SYMBOLGEN:  Macro variable K resolves to b\n"
    doc, _ = _parse(tmp_path, job, log=log)
    assert _sources(doc) == ["SRC.ONE.B"]


def test_a_supplied_macro_that_does_not_set_it_leaves_it(tmp_path):
    job = f"%let k = a;\n%noop;\n{_step('z = &k;')}"
    doc, _ = _parse(
        tmp_path, job, {"macros/noop.sas": "%macro noop; %put x; %mend;"}
    )
    assert _sources(doc) == ["SRC.ONE.A"]


@pytest.mark.parametrize(
    "let, body, name",
    [
        ("%let k = col%eval(1+1);", "z = &k;", "k"),
        ("%let k = amt%length(ab);", "z = &k;", "k"),
        ("%let n = %eval(1+1);", "z = x + &n;", "n"),
    ],
)
def test_a_computed_part_makes_the_value_unknown(tmp_path, let, body, name):
    doc, _ = _parse(tmp_path, f"{let}\n{_step(body)}")
    assert not {"SRC.ONE.COL", "SRC.ONE.AMT"} & set(_sources(doc))
    assert any(name in c.split(":")[-1] for c in _gaps(doc))
    assert _values(doc) == []


@pytest.mark.parametrize(
    "lets, body",
    [
        ("%let k = 'abc';", "z = &k;"),
        ("%let k = ;", "z = x &k;"),
        ("%let n1 = amt; %let i = 1;", "z = &&n&i;"),
    ],
)
def test_a_known_value_is_no_gap(tmp_path, lets, body):
    doc, _ = _parse(tmp_path, f"{lets}\n{_step(body)}")
    assert _gaps(doc) == []


def test_each_target_keeps_only_the_old_value_it_wrote(tmp_path):
    job = (
        f"{HEADER}data MART.T MART.U; set SRC.ONE(keep=a b); "
        "output MART.T; a = b; output MART.U; run;\n"
    )
    doc, _ = _parse(tmp_path, job)
    assert ("SRC.ONE.A", "MART.T.A") in _hops(doc)
    assert ("SRC.ONE.A", "MART.U.A") not in _hops(doc)


def test_a_listed_column_written_before_it_is_replaced(tmp_path):
    job = f"{HEADER}{OPEN}output; a = b; output; keep a; run;\n"
    doc, _ = _parse(tmp_path, job)
    assert ("SRC.ONE.A", "MART.X.A") in _hops(doc)


def _after_symdel(tmp_path, symdel: str, given: str):
    job = (
        f"%macro s(v); {symdel} %mend;\n"
        f"%macro m(kind=); %s({given})\n"
        f"%if &kind eq A %then %do;\n{_step('z = a;')}\n%end; %mend;\n"
        "%m(kind=A);"
    )
    doc, _ = _parse(tmp_path, job)
    return _sources(doc), [c for c in _gaps(doc) if "&kind" in c]


@pytest.mark.parametrize(
    "symdel, given",
    [
        ("%symdel &v;", "zz"),
        ("%symdel &v / nowarn;", "zz yy"),
        ("%symdel run_&v.;", "kind"),
    ],
)
def test_symdel_of_a_made_name_puts_no_other_variable_in_doubt(
    tmp_path, symdel, given
):
    sources, doubts = _after_symdel(tmp_path, symdel, given)
    assert sources == ["SRC.ONE.A"]
    assert doubts == []


@pytest.mark.parametrize(
    "symdel, given",
    [
        ("%symdel &v;", "zz kind"),
        ("%symdel &v;", "&nowhere"),
        ("%symdel %names(&v);", "zz"),
    ],
)
def test_symdel_of_a_name_that_may_be_the_one_used_is_a_gap(
    tmp_path, symdel, given
):
    _, doubts = _after_symdel(tmp_path, symdel, given)
    assert doubts


SYMDEL = """%let spare=old;
%let tab=seed;
%macro pick;
%let mv=tab;
%mend;
%macro make(type=);
%macro inner(mv);
INNER
%mend;
%inner(CALL)
%if %upcase(&type) eq SAS %then %do;
data work.out; set work.&tab; keep key_a; run;
%end;
%mend;
%make(type=sas);
"""
GUARDED = "%if %symexist(&mv) %then %do; %symdel &mv; %end;"
SEED_HOP = {("WORK.SEED.KEY_A", "WORK.OUT.KEY_A")}


def _symdel(tmp_path, inner, call):
    job = SYMDEL.replace("INNER", inner)
    return _parse(tmp_path, job.replace("CALL", call))


@pytest.mark.parametrize(
    "inner, call",
    [
        (GUARDED, "list_a"),
        (GUARDED, "mv=list_a"),
        (GUARDED.replace("&mv;", "&mv &mv._x / nowarn;"), "list_a"),
        (GUARDED, "&spare"),
        ("%if &sysver eq 1 %then %do; %symdel &spare; %end;", "a"),
    ],
)
def test_symdel_of_a_known_name_forgets_that_name_only(tmp_path, inner, call):
    doc, _ = _symdel(tmp_path, inner, call)
    assert _hops(doc) == SEED_HOP


@pytest.mark.parametrize(
    "inner, call",
    [
        # the name is the very one the step reads
        (GUARDED, "tab"),
        # a name that is not known may be any
        (GUARDED, "&nowhere"),
        (GUARDED, "%scan(tab b, 1)"),
        # the parameter is given another value inside the macro
        ("%let mv=tab; " + GUARDED, "list_a"),
        # a macro it calls gives the parameter another value
        ("%pick " + GUARDED, "list_a"),
        # so does a statement that sets the macro variable it names
        ("%input mv; " + GUARDED, "list_a"),
        (f"%input mv; %if &sysver eq 1 %then %do; {GUARDED} %end;", "list_a"),
        (
            "%input mv; %if &sysver eq 1 %then %do; %symdel &mv; %end;",
            "list_a",
        ),
    ],
)
def test_symdel_of_a_name_not_certain_leaves_a_gap(tmp_path, inner, call):
    doc, written = _symdel(tmp_path, inner, call)
    assert _hops(doc) == set()
    assert "step_not_read" in written
