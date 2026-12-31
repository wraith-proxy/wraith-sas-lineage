import pytest

from sas_lineage.parser.builder import ProvenanceBuilder

HEAD = """libname rlib '/r'; libname mart '/m';
data rlib.a; set rlib.src(keep=k v); run;
"""


def _built(tmp_path, code):
    (tmp_path / "p.sas").write_text(HEAD + code)
    return ProvenanceBuilder.with_default_extractors(
        tmp_path, None, estate="x"
    ).build()


def _hops(built):
    tables = {t.id: f"{t.libref}.{t.name}".upper() for t in built.tables}
    names = {
        c.id: f"{tables[c.table_id]}.{c.name}".upper() for c in built.columns
    }
    return {
        (names[h.source_column_id], names[h.mart_column_id])
        for h in built.lineage_chain
    }


@pytest.mark.parametrize(
    "code, target",
    [
        ("proc download data=rlib.a out=work.b; run;", "WORK.B"),
        (
            "rsubmit;\nproc download data=rlib.a out=b; run;\nendrsubmit;",
            "WORK.B",
        ),
        ("proc download data=rlib.a; run;", "WORK.A"),
        ("proc download inlib=rlib outlib=mart; select a; run;", "MART.A"),
        ("proc upload data=rlib.a out=work.b; run;", "WORK.B"),
        ("proc upload inlib=rlib outlib=mart; select a; run;", "MART.A"),
    ],
)
def test_transfer_copies_each_column(tmp_path, code, target):
    reader = f"\ndata mart.c; set {target}; run;"
    built = _built(tmp_path, code + reader)

    end = "MART.A" if target == "MART.A" else "MART.C"
    assert {("RLIB.A.K", f"{end}.K"), ("RLIB.A.V", f"{end}.V")} <= _hops(built)


@pytest.mark.parametrize(
    "code",
    [
        "proc download inlib=rlib outlib=mart; run;",
        "proc download inlib=rlib outlib=mart; exclude a; run;",
        "proc download inlib=rlib outlib=mart; select a--c; run;",
    ],
)
def test_download_of_unlisted_members_is_flagged(tmp_path, code):
    built = _built(tmp_path, code + "\ndata mart.c; set mart.a; run;")

    assert any("proc download" in f.context for f in built.flags)


def test_download_follows_dataset_options(tmp_path):
    code = (
        "proc download data=rlib.a(rename=(v=w)) out=b(keep=w); run;\n"
        "data mart.c; set b; run;"
    )

    assert ("RLIB.A.V", "MART.C.W") in _hops(_built(tmp_path, code))


def test_upload_of_unlisted_members_is_flagged(tmp_path):
    code = "proc upload inlib=rlib outlib=mart; run;"
    built = _built(tmp_path, code + "\ndata mart.c; set mart.a; run;")

    assert any("proc upload" in f.context for f in built.flags)


FETCH = """%macro fetch(target=, src=);
  %if not %sysfunc(exist(&target)) %then %do;
    {}
  %end;
%mend;
%fetch(target=work.visits, src=far.visits);
data work.d; set work.visits; keep dose; run;
"""
DOWNLOAD = "proc download data=&src out=&target; run;"


@pytest.mark.parametrize(
    "body", [f"rsubmit; {DOWNLOAD} endrsubmit;", DOWNLOAD]
)
def test_download_of_a_table_that_is_not_there(tmp_path, body):
    built = _built(tmp_path, FETCH.format(body))
    assert ("FAR.VISITS.DOSE", "WORK.D.DOSE") in _hops(built)
    assert any("may have been there" in g.context for g in built.gaps)


@pytest.mark.parametrize(
    "old, new",
    [
        ("%if not ", "%if "),
        ("exist(&target)", "exist(work.flag)"),
        (DOWNLOAD, "data &target; set &src; run;"),
        (DOWNLOAD, "proc download data=&src out=work.other; run;"),
    ],
)
def test_no_other_download_is_drawn_under_an_open_if(tmp_path, old, new):
    built = _built(tmp_path, FETCH.format(DOWNLOAD).replace(old, new))
    assert ("FAR.VISITS.DOSE", "WORK.D.DOSE") not in _hops(built)


@pytest.mark.parametrize(
    "other",
    [
        "%else %put NOTE: &target exists -- skipping download.;",
        "%else %do; %put NOTE: &target exists.; %put skipped.; %end;",
    ],
)
def test_an_else_that_only_writes_to_the_log(tmp_path, other):
    code = FETCH.format(f"rsubmit; {DOWNLOAD} endrsubmit;")
    code = code.replace("%mend;", other + "\n%mend;")
    built = _built(tmp_path, code)
    assert ("FAR.VISITS.DOSE", "WORK.D.DOSE") in _hops(built)
    assert any("may have been there" in g.context for g in built.gaps)


@pytest.mark.parametrize(
    "other",
    [
        "%else %let seen=1;",
        "%else %do; %put kept.; data &target; set work.old; run; %end;",
    ],
)
def test_any_other_else_leaves_the_download(tmp_path, other):
    code = FETCH.format(DOWNLOAD).replace("%mend;", other + "\n%mend;")
    built = _built(tmp_path, code)
    assert ("FAR.VISITS.DOSE", "WORK.D.DOSE") not in _hops(built)
