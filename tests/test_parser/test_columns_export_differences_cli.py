"""Where the code and the columns export disagree, through `sas-parse`."""

import json

import pytest

from tests.test_parser.test_columns_export_cli import _hops, _parse, _rows
from tests.test_parser.test_gap_answers_given import (
    _cli,
    _columns,
    _list_pin,
)

_WRITE = "data RAW.A; set SRC.UNK; run;\n"
_RENAME = "proc datasets lib=RAW nolist; modify A; rename Pay1=Salary; quit;\n"


def _said(doc):
    return [
        f["context"]
        for f in doc["flags"]
        if f["reason"] == "columns_export_disagreement"
    ]


def test_a_name_the_export_lacks_keeps_its_hop(tmp_path):
    job = _WRITE + "data OUT.C; set RAW.A; z=Zed; keep z; run;\n"
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Pay1"))
    assert ("RAW.A.ZED", "OUT.C.Z") in _hops(doc)
    assert "ZED" in _said(doc)[0]


def test_a_table_the_code_writes_keeps_its_shape_with_a_flag(tmp_path):
    job = "data RAW.A; set SRC.UNK(keep=Code); run;\n"
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id"))
    assert set(_hops(doc)) == {("SRC.UNK.CODE", "RAW.A.CODE")}
    said = _said(doc)[0]
    assert "CODE" in said and "ID" in said


def test_a_rename_in_place_survives_either_export(tmp_path):
    for listed in ("Pay1", "Salary"):
        for job in (_RENAME, _WRITE + _RENAME):
            rows = _rows("RAW.A", "Id", listed)
            doc = _parse(tmp_path, {"J": job}, rows)
            assert ("RAW.A.PAY1", "RAW.A.SALARY") in _hops(doc)


def test_insert_names_the_export_lacks_stay(tmp_path):
    job = (
        "proc sql; insert into RAW.A(Code) select K from SRC.UNK; quit;\n"
        "data OUT.C; set RAW.A; keep Code; run;\n"
    )
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id"))
    assert ("RAW.A.CODE", "OUT.C.CODE") in _hops(doc)
    assert "CODE" in _said(doc)[0]


def _column(doc, table, name):
    ids = {
        f"{t['libref']}.{t['name']}".upper(): t["id"] for t in doc["tables"]
    }
    return next(
        c
        for c in doc["columns"]
        if c["table_id"] == ids[table] and c["name"].upper() == name
    )


def test_the_export_types_the_columns_it_names(tmp_path):
    rows = ["RAW,A,DATA,Id,char,12,1,$12.,Member", "RAW,A,DATA,N,num,8,2,,"]
    doc = _parse(tmp_path, {"J": "data OUT.B; set RAW.A; run;\n"}, rows)
    column = _column(doc, "RAW.A", "ID")
    assert (column["data_type"], column["length"]) == ("CHAR", 12)
    assert (column["format"], column["label"]) == ("$12.", "Member")
    assert column["kind_evidence"] == "columns_export"
    assert column["label_evidence"] == "columns_export"
    assert "format" not in _column(doc, "RAW.A", "N")


def test_code_outranks_the_export_for_a_column_fact(tmp_path):
    job = "data RAW.A; length Id $5; set SRC.UNK(keep=Id); run;\n"
    doc = _parse(tmp_path, {"J": job}, ["RAW,A,DATA,Id,char,12,1,,"])
    column = _column(doc, "RAW.A", "ID")
    assert (column["length"], column["length_evidence"]) == (
        5,
        "code_statement",
    )
    assert "length" in _said(doc)[0]


def test_proc_contents_wins_over_the_export_with_a_flag(tmp_path):
    listing = (
        "1    proc contents data=RAW.A;\n2    run;\n"
        "                        The CONTENTS Procedure\n\n"
        "Data Set Name        RAW.A       Observations          1\n\n"
        "          Alphabetic List of Variables and Attributes\n\n"
        "          #    Variable    Type    Len\n\n"
        "          1    Id          Char      7\n"
    )
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "J.log").write_text(listing)
    job = "proc contents data=RAW.A; run;\ndata OUT.B; set RAW.A; run;\n"
    doc = _parse(
        tmp_path, {"J": job}, ["RAW,A,DATA,Id,char,12,1,,"], logs=logs
    )
    assert _column(doc, "RAW.A", "ID")["length"] == 7
    said = [
        f["context"]
        for f in doc["flags"]
        if f["reason"] == "code_log_disagreement"
    ]
    assert "columns export" in said[0]


def test_each_hop_of_a_job_that_assigns_the_libref_is_flagged(tmp_path):
    jobs = {
        "Own": "libname RAW '/data/raw';\ndata OUT.B; set RAW.A; run;\n",
        "Other": "data OUT.C; set RAW.A; run;\n",
    }
    doc = _parse(tmp_path, jobs, _rows("RAW.A", "Id", "Pay1"))
    assert set(_hops(doc).values()) == {"columns_export"}
    flagged = {
        f["ref_id"]
        for f in doc["flags"]
        if "LIBNAME" in f["context"]
        and f["reason"] == "columns_export_disagreement"
    }
    hops = {t["id"]: t["name"] for t in doc["tables"]}
    tables = {c["id"]: hops[c["table_id"]] for c in doc["columns"]}
    own = {
        f"edge:{h.get('hop_id') or h['id']}"
        for h in doc["lineage_chain"]
        if tables[h["mart_column_id"]].upper() == "B"
    }
    assert len(own) == 2
    assert flagged == own


def test_a_persons_columns_win_over_the_export(tmp_path):
    code = (
        'proc import datafile="/in/p.xlsx" out=raw.picks dbms=xlsx; run;\n'
        "data out.sales; set raw.picks; run;\n"
    )
    pin = _list_pin(tmp_path, code, table="RAW.PICKS")
    answers = tmp_path / "answers.json"
    answer = _columns(pin, table="RAW.PICKS")
    answers.write_text(json.dumps({"answers": [answer]}))
    export = tmp_path / "columns.csv"
    header = "libname,memname,memtype,name,type,length,varnum,format,label"
    export.write_text("\n".join([header, *_rows("RAW.PICKS", "Other")]))
    out = tmp_path / "p.json"
    more = ["--output", out, "--report", tmp_path / "r.json"]
    more += ["--gap-answers", answers, "--columns", export]
    _cli(tmp_path, code, *map(str, more))
    doc = json.loads(out.read_text())
    ends = {end for _, end in _hops(doc)}
    assert "OUT.SALES.SHOP" in ends
    assert "OUT.SALES.OTHER" not in ends
    assert "a person's answer" in _said(doc)[0]


@pytest.mark.parametrize(
    "job",
    [
        "proc sql; create table OUT.C as select Code from RAW.A "
        "where Id > 0; quit;\n",
        "data WORK.B; set RAW.B; run;\n"
        "proc sql; create table OUT.C as select Code from RAW.A, WORK.B; "
        "quit;\n",
    ],
)
def test_a_column_the_export_lacks_keeps_its_hop_in_a_query(tmp_path, job):
    rows = [*_rows("RAW.A", "Id"), *_rows("RAW.B", "Other")]
    doc = _parse(tmp_path, {"J": _WRITE + job}, rows)
    assert ("RAW.A.CODE", "OUT.C.CODE") in _hops(doc)
    assert any("CODE" in said for said in _said(doc))


_EXPORT = _rows("RAW.A", "Id", "Pay1")
_LATER = "data OUT.C; set {}; z=Zed; keep z; run;\n"


@pytest.mark.parametrize(
    "read",
    [
        "set RAW.A(keep=Id Zed); z=Zed; keep z;",
        "set RAW.A(rename=(Zed=z)); keep z;",
        "set RAW.A; if Zed > 0; z=Zed; keep z;",
        "set RAW.A; Zed=coalesce(Zed, 0); z=Zed; keep z;",
        "length Zed 8; set RAW.A; z=Zed; keep z;",
    ],
)
def test_a_name_read_any_way_keeps_its_hop(tmp_path, read):
    job = _WRITE + f"data OUT.C; {read} run;\n"
    doc = _parse(tmp_path, {"J": job}, _EXPORT)
    assert ("RAW.A.ZED", "OUT.C.Z") in _hops(doc)
    assert any("ZED" in said for said in _said(doc))


@pytest.mark.parametrize(
    "copy",
    [
        "data WORK.W; set RAW.A; run;\n",
        "proc sort data=RAW.A out=WORK.W; by Id; run;\n",
    ],
)
def test_a_name_read_through_a_copy_keeps_its_hop(tmp_path, copy):
    jobs = {"J": _WRITE + copy + _LATER.format("WORK.W")}
    plain = tmp_path / "plain"
    plain.mkdir()
    without = set(_hops(_parse(plain, jobs)))
    assert ("RAW.A.ZED", "OUT.C.Z") in without
    assert without <= set(_hops(_parse(tmp_path, jobs, _EXPORT)))


@pytest.mark.parametrize(
    "read",
    [
        "set RAW.A(rename=(Id=Num)); z=Num;",
        "merge RAW.A RAW.B; by Id; z=Id*Rate;",
    ],
)
def test_a_name_the_export_or_another_input_has_is_not_flagged(tmp_path, read):
    job = _WRITE + f"data OUT.C; {read} run;\n"
    rows = [*_EXPORT, *_rows("RAW.B", "Id", "Rate")]
    assert not _said(_parse(tmp_path, {"J": job}, rows))


def test_an_array_of_new_names_invents_no_hop(tmp_path):
    job = _WRITE + "data OUT.C; set RAW.A; array q{2} (1 2); run;\n"
    ends = {end for _, end in _hops(_parse(tmp_path, {"J": job}, _EXPORT))}
    assert not {e for e in ends if e.startswith("RAW.A.Q")}


def test_a_join_that_reads_a_name_the_export_lacks_is_flagged(tmp_path):
    job = _WRITE + (
        "data RAW.B; set SRC.TWO; run;\n"
        "proc sql; create table OUT.C as select a.Zed, b.Rate from "
        "RAW.A a, RAW.B b where a.Id = b.Id; quit;\n"
    )
    rows = [*_EXPORT, *_rows("RAW.B", "Id", "Rate")]
    doc = _parse(tmp_path, {"J": job}, rows)
    assert ("RAW.A.ZED", "OUT.C.ZED") in _hops(doc)
    assert any("ZED" in said for said in _said(doc))


@pytest.mark.parametrize(
    "job",
    [
        "data OUT.C; set RAW.A; z=Zed; keep z; run;",
        "data OUT.C; set RAW.A; keep Id Zed; run;",
        "data OUT.C; merge RAW.A RAW.A(rename=(Id=n)); by Zed; run;",
        "data OUT.C; set RAW.A; rename Zed=y; run;",
        "data OUT.C; set RAW.A(keep=Id Zed); run;",
        "data OUT.C; set RAW.A(rename=(Zed=y)); keep y; run;",
        "data OUT.C(keep=Id Zed); set RAW.A; run;",
        "proc append base=OUT.C data=RAW.A(keep=Id Zed); run;",
    ],
)
def test_a_step_that_names_what_the_export_lacks_is_flagged(tmp_path, job):
    said = _said(_parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Pay1")))
    assert any("RAW.A: the code reads ZED" in s for s in said)


@pytest.mark.parametrize(
    "read",
    [
        "set RAW.A; if Id>1 then n=1; keep Id n;",
        "set RAW.A; total+Id; keep total;",
        "set RAW.A(drop=Pay1); keep Id;",
        "set RAW.A(drop=Pay1); z=Pay1; keep z;",
        "set RAW.A(rename=(Id=Num)); keep Num; if Num>0;",
    ],
)
def test_a_step_that_names_only_listed_and_new_names_is_not_flagged(
    tmp_path, read
):
    job = f"data OUT.C; {read} run;\n"
    rows = _rows("RAW.A", "Id", "Pay1")
    assert not _said(_parse(tmp_path, {"J": job}, rows))


@pytest.mark.parametrize(
    "job",
    [
        "data OUT.C; set RAW.A; a=Zed; b=Zod; keep a b; run;",
        "data OUT.C(keep=Id Zed Zod); set RAW.A; run;",
        "data OUT.C; set RAW.A; z=ifn(Zed>1, Pay1, Zod); run;",
        "data OUT.C; set RAW.A; if Zed=1 then z=Zod; else z=Id; run;",
        "data OUT.C; do until(last.Id); set RAW.A; by Id; "
        "s=sum(s,Zed); s2=sum(s2,Zod); end; run;",
        "data OUT.C; set RAW.A; retain p; q=p; p=Id; a=Zed; b=Zod; run;",
        "data WORK.W; set RAW.A; run; "
        "data OUT.C; set WORK.W; a=Zed; b=Zod; keep a b; run;",
        "data WORK.W; set RAW.A; run; "
        "data OUT.C; set WORK.W(keep=Id Zed Zod); run;",
    ],
)
def test_each_name_whose_hop_the_export_loses_is_flagged(tmp_path, job):
    doc = _parse(tmp_path, {"J": job}, _EXPORT)
    said = " ".join(_said(doc))
    assert "ZED" in said and "ZOD" in said


@pytest.mark.parametrize(
    "job",
    [
        "data OUT.C; length Zed $8; set RAW.A; z=Zed; run;",
        "data OUT.C; length Zed 8; set RAW.A; keep Id Zed; run;",
        "data OUT.C; set RAW.A; array q{2} Zed Pay1; n=q{1}; run;",
        "data OUT.C; set RAW.A; array q{*} Zod Zed; "
        "do i=1 to dim(q); n=q{i}; end; run;",
        "data RAW.A; modify RAW.A; Zed=Zed+1; run;",
        "data OUT.C; set RAW.A; Zed=coalesce(Zed,0); run;",
        "data OUT.C; set RAW.A RAW.B; by Zed; run;",
        "proc sort data=RAW.A out=OUT.C; by Zed; run;",
        "proc rank data=RAW.A out=OUT.C; var Zed; ranks r; run;",
        "proc append base=OUT.N data=RAW.A(keep=Id Zed); run;",
        "data W; set RAW.A; run; "
        "data OUT.C; set W; if Zed>1; keep Id Zed; run;",
    ],
)
def test_a_hop_the_export_loses_is_flagged(tmp_path, job):
    rows = [*_EXPORT, *_rows("RAW.B", "Id", "Extra")]
    doc = _parse(tmp_path, {"J": job}, rows)
    assert any("ZED" in said for said in _said(doc))


@pytest.mark.parametrize(
    "body",
    [
        "r=sum(r,Id); keep r;",
        "if Id>1 then r=r+Id; keep r;",
        "if Id>1 then z=1;",
        "by groupformat Id;",
        "drop Zed;",
        "if Zed>1; keep Id;",
        "by Zed; keep Id;",
    ],
)
def test_no_flag_where_the_export_loses_no_read_name(tmp_path, body):
    job = f"data OUT.C; set RAW.A; {body} run;"
    assert not _said(_parse(tmp_path, {"J": job}, _EXPORT))
