"""PROC APPEND with options on the data set it appends."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from tests.test_parser.test_doubted_names_cli import _doubted
from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

_APPEND = "proc append base=MART.X data={}; run;\n"


@pytest.mark.parametrize("error_check", ["", "%error_check;\n"])
@pytest.mark.parametrize(
    "step",
    [
        _APPEND.format("SRC.ONE(rename=(&v=price) keep=amt)"),
        "data work.t; set SRC.ONE(keep=amt); rename amt=price; run;\n"
        + _APPEND.format("work.t(keep=price)"),
        "data work.t; set SRC.ONE(keep=&v); rename &v=price; run;\n"
        + _APPEND.format("work.t(keep=price)"),
    ],
)
def test_a_rename_before_proc_append_names_the_new_column(
    tmp_path, step, error_check
):
    lets = "%let v = amt; %let\n"
    doc, _ = _parse(tmp_path, f"{lets}{error_check}{HEADER}{step}")
    assert ("SRC.ONE.AMT", "MART.X.PRICE") in _hops(doc)
    assert not any(target.endswith(".AMT") for _, target in _hops(doc))
    doubted = _doubted(doc)
    assert doubted == ({"price"} if error_check and "&v" in step else set())


@pytest.mark.parametrize(
    ("step", "base"),
    [
        (
            "proc datasets lib=mart; append base=copy data=shop; quit;\n",
            "MART.COPY",
        ),
        (
            "proc datasets library=mart nolist;\n"
            "  modify other; label x='y'; run;\n"
            "  append out=copy new=src.one force;\nquit;\n",
            "MART.COPY",
        ),
        (
            "proc datasets; append base=mart.copy data=src.one; run;\n",
            "MART.COPY",
        ),
        ("proc datasets; append base=copy data=src.one; quit;\n", "WORK.COPY"),
    ],
)
def test_a_datasets_append_leaves_a_gap_on_its_base(tmp_path, step, base):
    doc, _ = _parse(tmp_path, f"{HEADER}{step}")
    tables = {f"{t['libref']}.{t['name']}": t["id"] for t in doc["tables"]}
    assert base in tables
    assert [
        g
        for g in doc["gaps"]
        if g["table_id"] == tables[base] and "DATASETS" in g["context"]
    ]


@pytest.mark.parametrize("export", [None, "STG,DAY,DATA,D,num,8,1,,\n"])
def test_a_set_that_never_reads_an_unlisted_table_leaves_a_gap(
    tmp_path, export
):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "job.sas").write_text(
        "libname mart '/m'; libname stg '/s';\n"
        "data mart.copy; if 0 then set mart.shop; set stg.day(keep=D); run;\n"
    )
    out = tmp_path / "provenance.json"
    args = ["--code-dir", str(tmp_path / "code"), "--output", str(out)]
    args += ["--report", str(tmp_path / "report.json")]
    if export:
        header = "libname,memname,memtype,name,type,length,varnum,format,label"
        (tmp_path / "columns.csv").write_text(f"{header}\n{export}")
        args += ["--columns", str(tmp_path / "columns.csv")]

    assert CliRunner().invoke(main, args).exit_code == 0

    provenance = json.loads(out.read_text())
    copy = next(t for t in provenance["tables"] if t["name"] == "COPY")
    assert [
        g["context"] for g in provenance["gaps"] if g["table_id"] == copy["id"]
    ] == ["it copies every column of its input, and they are not listed"]


def _append_gaps(doc):
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    return {
        tables[g["table_id"]]
        for g in doc["gaps"]
        if "DATASETS" in g["context"]
    }


@pytest.mark.parametrize(
    ("step", "base", "sources"),
    [
        (
            "%let l=mart;\n"
            "proc datasets lib=&l; append base=copy data=shop; quit;\n",
            "MART.COPY",
            {"MART.SHOP"},
        ),
        (
            "proc datasets lib=mart;\n"
            "  append base=copy data=src.one(where=(new=flagx)); quit;\n",
            "MART.COPY",
            {"SRC.ONE"},
        ),
        (
            "proc datasets lib=mart;\n"
            "  append base=copy data=src.one(where=(base=flagx)); quit;\n",
            "MART.COPY",
            {"SRC.ONE"},
        ),
        (
            "proc datasets lib=mart;\n"
            "  append base='my copy'n data=shop; quit;\n",
            "MART.MY COPY",
            {"MART.SHOP"},
        ),
    ],
)
def test_a_datasets_append_reads_only_its_two_tables(
    tmp_path, step, base, sources
):
    doc, _ = _parse(tmp_path, f"{HEADER}{step}")
    names = {f"{t['libref']}.{t['name']}".upper() for t in doc["tables"]}
    assert _append_gaps(doc) == {base}
    assert sources <= names
    assert not {n for n in names if "FLAGX" in n}


def test_out_of_proc_datasets_append_is_its_base(tmp_path):
    step = "proc datasets lib=mart; append out=copy data=shop; quit;\n"
    doc, _ = _parse(tmp_path, HEADER + step)
    names = {f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    assert "MART.COPY" in names
    assert "WORK.COPY" not in names
