"""A libref assigned to the WORK directory, through the builder."""

from pathlib import Path

import pytest

from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.work_alias import work_librefs

LET = "%let w = %sysfunc(getoption(work)) ;\n"
ASSIGN = LET + 'libname scratch "&w" ;\n'
WRITE = "data work.stage ;\n  set lib.src(keep=id amt) ;\nrun ;\n"
READ = "data work.final ;\n  set scratch.stage ;\nrun ;\n"
BOTH = {("stage.id", "final.id"), ("stage.amt", "final.amt")}


def _hops(tmp_path: Path, code: str) -> set[tuple[str, str]]:
    (tmp_path / "code").mkdir(exist_ok=True)
    (tmp_path / "logs").mkdir()
    (tmp_path / "code" / "job.sas").write_text(code)
    b = ProvenanceBuilder(tmp_path / "code", tmp_path / "logs", estate="t")
    b.register(DataStepExtractor())
    p = b.build()
    tables = {t.id: t.name for t in p.tables}
    names = {c.id: f"{tables[c.table_id]}.{c.name}".lower() for c in p.columns}
    hops = {
        (names[r.source_column_id], names[r.mart_column_id])
        for r in p.lineage_chain
    }
    final = {h for h in hops if h[1].startswith("final.")}
    if not final:
        assert [g for g in p.gaps if tables[g.table_id] == "FINAL"]
    return final


@pytest.mark.parametrize(
    "assign",
    [
        ASSIGN,
        LET.upper() + 'LIBNAME Scratch "&W." ;\n',
        'libname scratch "%sysfunc(getoption(work))" ;\n',
        ASSIGN + "/* libname scratch clear; */\n",
        ASSIGN + "%put 'libname scratch clear;' ;\n",
        LET + '%let v = &w ;\nlibname scratch "&v" ;\n',
    ],
)
def test_alias_of_work_reads_the_work_table(tmp_path, assign):
    assert _hops(tmp_path, assign + WRITE + READ) >= BOTH


def test_written_through_the_alias(tmp_path):
    code = ASSIGN + WRITE.replace("work.", "scratch.")
    code += READ.replace("scratch.", "work.")
    assert _hops(tmp_path, code) >= BOTH


def test_dataset_options_and_a_later_step(tmp_path):
    code = ASSIGN + WRITE
    code += "data work.mid ;\n  set scratch.stage(rename=(amt=val)) ;\nrun ;\n"
    code += "data work.final ;\n  set work.mid(keep=val) ;\nrun ;\n"
    assert _hops(tmp_path, code) >= {("mid.val", "final.val")}


@pytest.mark.parametrize(
    "assign",
    [
        LET + 'libname scratch "&w/sub" ;\n',
        LET + "libname scratch '&w' ;\n",
        LET + '%let w = /data ;\nlibname scratch "&w" ;\n',
        ASSIGN + 'libname scratch "/data" ;\n',
        ASSIGN + "libname scratch clear ;\n",
        ASSIGN + "libname _all_ clear ;\n",
        "%if &x %then %let w = %sysfunc(getoption(work)) ;\n"
        'libname scratch "&w" ;\n',
        LET + '%if &x %then %do ;\nlibname scratch "&w" ;\n%end ;\n',
        ASSIGN + "%macro m ;\nlibname scratch '/d' ;\n%mend ;\n%m\n",
        LET + "data _null_ ; call symputx('w', '/d') ; run ;\n"
        'libname scratch "&w" ;\n',
        LET + "proc sql ; select p into :w from lib.c ; quit ;\n"
        'libname scratch "&w" ;\n',
    ],
)
def test_not_surely_work_draws_no_hop_and_says_so(tmp_path, assign):
    assert _hops(tmp_path, assign + WRITE + READ) == set()


B = 'libname b "&w" ;\n'
AB = LET + B
SOURCE = (
    "data work.stage ;\n  set lib.src(keep=id amt) ;\nrun ;\n"
    "data work.o ;\n  set lib.o(keep=id) ;\nrun ;\n"
)


@pytest.mark.parametrize(
    "from_",
    [
        "work.stage a, work.o b",
        "work.stage(where=(id>0)) b",
        "(select id from work.stage) b",
    ],
)
def test_table_alias_spelled_like_the_libref(tmp_path, from_):
    column = "a.id" if ", " in from_ else "b.id"
    code = AB + SOURCE + "proc sql ;\n create table work.final as\n"
    code += f" select {column} from {from_} ;\nquit ;\n"
    assert ("stage.id", "final.id") in _hops(tmp_path, code)


def test_proc_sql_and_sort_read_through_the_alias(tmp_path):
    code = ASSIGN + WRITE
    code += "proc sort data=scratch.stage out=scratch.s2 ; by id ; run ;\n"
    code += "proc sql ; create table work.final as\n"
    code += " select * from scratch.s2 ; quit ;\n"
    assert _hops(tmp_path, code) >= {("s2.id", "final.id")}


@pytest.mark.parametrize(
    "between",
    [
        '%n\nlibname scratch "/data" ;\n',
        "%n\nlibname scratch clear ;\n",
        "%n ;\n",
        "%include 'gone.sas' ;\n",
        "data _null_ ; call execute('libname scratch \"/d\";') ; run ;\n",
        'libname s1 "&w" ;\nlibname scratch&n "/data" ;\n',
        '%macro r ;\n%mend ;\nlibname scratch "/data" ;\n%r\n',
        "data _null_ ; n='w' ; call symputx(n, '/d') ; run ;\n"
        'libname scratch "&w" ;\n',
        "%macro m(w) ;\n%mend ;\n",
        "%macro m ;\n%let w=/d ;\n%mend ;\n%m\n",
        "proc sql ; select p into :w1-:w3 from lib.c ; quit ;\n",
    ],
)
def test_another_value_somewhere_draws_no_hop(tmp_path, between):
    code = ASSIGN + between + WRITE + READ
    assert _hops(tmp_path, code) == set()


@pytest.mark.parametrize(
    "included",
    ["libname _all_ clear ;\n", "%let w = /data ;\n"],
)
def test_include_draws_no_hop(tmp_path, included):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "inc.txt").write_text(included)
    code = LET + "%include 'inc.txt' ;\n" + 'libname scratch "&w" ;\n'
    assert _hops(tmp_path, code + WRITE + READ) == set()


@pytest.mark.parametrize(
    "library_step",
    [
        "proc datasets lib=scratch ; change stage=moved ; quit ;\n",
        "proc copy in=scratch out=keep ; select stage ; run ;\n",
    ],
)
def test_library_step_through_the_alias(tmp_path, library_step):
    name = "moved" if "change" in library_step else "stage"
    lib = "work" if "change" in library_step else "keep"
    code = ASSIGN + WRITE + library_step
    code += f"data work.final ;\n  set {lib}.{name} ;\nrun ;\n"
    hops = _hops(tmp_path, code)
    assert hops >= {(f"{name}.id", "final.id")}


OTHER = "data work.stage ;\n  set lib.o(keep=id zz) ;\nrun ;\n"
THROUGH = WRITE.replace("work.stage", "scratch.stage")
ZZ = OTHER.replace("work.stage", "scratch.stage")


@pytest.mark.parametrize(
    "steps, last",
    [
        (THROUGH + OTHER + READ, "zz"),
        (ZZ + WRITE + READ, "amt"),
        (WRITE + ZZ + READ.replace("scratch", "work"), "zz"),
        (OTHER + THROUGH + READ.replace("scratch", "work"), "amt"),
        (
            THROUGH
            + OTHER.replace("work.", "WORK.")
            + READ.replace("scratch", "SCRATCH"),
            "zz",
        ),
    ],
)
def test_later_write_under_the_other_spelling_replaces(tmp_path, steps, last):
    hops = _hops(tmp_path, ASSIGN + steps)
    assert {into for _, into in hops} == {"final.id", f"final.{last}"}
    assert {("stage.id", "final.id"), (f"stage.{last}", f"final.{last}")} <= (
        hops
    )


@pytest.mark.parametrize(
    "code",
    [
        # read by the parser, written by the translator's stub
        WRITE + "proc standard data=work.stage out=scratch.f; run;\n"
        "data work.final; set work.f; run;\n",
        # names a macro makes, in a `%do` loop
        WRITE + "%macro m; %do i=1 %to 2 %by 1;\n"
        "data scratch.f&i; set work.stage; run; %end;\n"
        "data work.final; set work.f1 work.f2; run; %mend; %m\n",
    ],
)
def test_alias_holds_beyond_the_data_step(tmp_path, code):
    (tmp_path / "job.sas").write_text(ASSIGN + code)
    result = ProvenanceBuilder.with_default_extractors(
        tmp_path, tmp_path, estate="t"
    ).build()
    assert not {t.libref for t in result.tables} & {"SCRATCH"}
    assert not [g for g in result.gaps if "not listed" in g.context]


def test_a_libname_a_macro_variable_writes_is_not_guessed():
    code = ASSIGN + '%let c=libname;\n&c scratch "/d";\n'
    assert work_librefs(code, []) == set()
