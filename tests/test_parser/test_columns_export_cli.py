"""sas-parse --columns: a columns export lists the tables no job writes."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_HEADER = "libname,memname,memtype,name,type,length,varnum,format,label"
_COPY = "data OUT.B; set RAW.A; run;\n"


def _rows(table, *names, memtype="DATA"):
    libref, name = table.split(".")
    return [
        f"{libref},{name},{memtype},{n},num,8,{i},,"
        for i, n in enumerate(names, 1)
    ]


def _run(tmp_path, jobs, rows=None, header=_HEADER, logs=None):
    code = tmp_path / "code"
    code.mkdir(exist_ok=True)
    for name, text in jobs.items():
        (code / f"{name}.sas").write_text(text)
    out = tmp_path / "provenance.json"
    args = ["--code-dir", code, "--output", out]
    args += ["--report", tmp_path / "report.json"]
    if logs is not None:
        args += ["--log-dir", logs]
    if rows is not None:
        export = tmp_path / "columns.csv"
        export.write_text("\n".join([header, *rows]) + "\n")
        args += ["--columns", export]
    return CliRunner().invoke(main, [str(a) for a in args]), out


def _parse(tmp_path, jobs, rows=None, header=_HEADER, logs=None):
    result, out = _run(tmp_path, jobs, rows, header, logs)
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _hops(doc):
    """(source, target) as LIB.TABLE.COLUMN -> the hop's evidence."""
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    cols = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in doc["columns"]
    }
    return {
        (cols[h["source_column_id"]], cols[h["mart_column_id"]]): h["evidence"]
        for h in doc["lineage_chain"]
    }


def test_a_star_copy_takes_its_hops_from_the_export(tmp_path):
    # lower-case names, an extra column, rows out of order
    rows = [r + ",x" for r in _rows("raw.a", "Id", "Amount")][::-1]
    doc = _parse(tmp_path, {"J": _COPY}, rows, _HEADER + ",extra")
    assert _hops(doc) == {
        ("RAW.A.ID", "OUT.B.ID"): "columns_export",
        ("RAW.A.AMOUNT", "OUT.B.AMOUNT"): "columns_export",
    }
    out = [c["name"] for c in doc["columns"] if c["name"] != ""]
    assert out.index("Id") < out.index("Amount")
    assert doc["gaps"] == []


def test_a_view_is_listed_and_other_member_types_are_not(tmp_path):
    rows = _rows("RAW.A", "Id", memtype="VIEW")
    assert _hops(_parse(tmp_path, {"J": _COPY}, rows))
    rows = _rows("RAW.A", "Id", memtype="CATALOG")
    assert _parse(tmp_path, {"J": _COPY}, rows)["gaps"]


def test_a_column_the_statement_spells_is_not_marked(tmp_path):
    job = "proc sql; create table OUT.B as select Id from RAW.A; quit;\n"
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Amount"))
    assert _hops(doc) == {("RAW.A.ID", "OUT.B.ID"): "parsed_sql"}


def test_another_jobs_write_outranks_the_export(tmp_path):
    jobs = {
        "A_READ": _COPY,
        "B_WRITE": "data RAW.A; set SRC.T(keep=Code); run;\n",
    }
    hops = _hops(_parse(tmp_path, jobs, _rows("RAW.A", "Id")))
    assert hops[("RAW.A.CODE", "OUT.B.CODE")] == "parsed_sql"
    assert ("RAW.A.ID", "OUT.B.ID") not in hops


def test_the_jobs_own_write_outranks_the_export(tmp_path):
    job = (
        "data OUT.B; set RAW.A; run;\ndata RAW.A; set SRC.T(keep=Code); run;\n"
    )
    hops = _hops(_parse(tmp_path, {"J": job}, _rows("RAW.A", "Id")))
    assert hops[("RAW.A.CODE", "OUT.B.CODE")] == "parsed_sql"
    assert ("RAW.A.ID", "OUT.B.ID") not in hops


def test_a_work_table_never_asks_the_export(tmp_path):
    job = "data OUT.B; set work.seed; run;\n"
    assert _parse(tmp_path, {"J": job}, _rows("work.seed", "Id"))["gaps"]


@pytest.mark.parametrize(
    ("listed", "from_export"), [("Id", True), ("X", False)]
)
def test_insert_names_give_way_to_an_export_that_holds_them(
    tmp_path, listed, from_export
):
    jobs = {
        "A_READ": _COPY,
        "B_LOAD": "proc sql; insert into RAW.A(Id) select Id from S.T;\n",
    }
    hops = _hops(_parse(tmp_path, jobs, _rows("RAW.A", listed, "Amount")))
    assert (("RAW.A.AMOUNT", "OUT.B.AMOUNT") in hops) is from_export


def test_only_the_first_hop_from_the_export_is_marked(tmp_path):
    job = "data work.t; set RAW.A; run;\ndata OUT.B; set work.t; run;\n"
    hops = _hops(_parse(tmp_path, {"J": job}, _rows("RAW.A", "Id")))
    assert sorted(hops.values()) == ["columns_export", "parsed_sql"]


def test_a_table_the_export_lacks_stays_as_without_it(tmp_path):
    def body(doc):
        del doc["meta"]["generated_at"]
        return doc

    plain = body(_parse(tmp_path, {"J": _COPY}))
    other = body(_parse(tmp_path, {"J": _COPY}, _rows("RAW.Z", "Id")))
    assert other == plain and plain["gaps"]


@pytest.mark.parametrize(
    ("rows", "header", "said"),
    [
        ([], _HEADER.replace(",varnum", ""), "varnum"),
        (_rows("RAW.A", "Id") * 2, _HEADER, "RAW.A is listed twice"),
        (
            _rows("RAW.A", "Id") + _rows("raw.a", "Other"),
            _HEADER,
            "RAW.A is listed twice",
        ),
    ],
)
def test_a_bad_export_is_refused(tmp_path, rows, header, said):
    result, out = _run(tmp_path, {"J": _COPY}, rows, header)
    assert result.exit_code == 1
    assert said in result.output
    assert not out.exists()


def test_a_mark_belongs_to_one_read_not_to_the_job(tmp_path):
    job = _COPY + (
        "data RAW.A; set SRC.UNK; New=1; run;\ndata OUT.C; set RAW.A; run;\n"
    )
    hops = _hops(_parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Amount")))
    assert hops[("RAW.A.AMOUNT", "OUT.B.AMOUNT")] == "columns_export"
    assert hops[("RAW.A.NEW", "OUT.C.NEW")] == "parsed_sql"


@pytest.mark.parametrize(
    "job",
    [
        "data OUT.AMOUNT; set RAW.A; run;\n",
        "data OUT.B; /* amount is in GBP */ set RAW.A; run;\n",
        "data OUT.B(label='Amount by id'); set RAW.A; run;\n",
    ],
)
def test_a_word_in_the_statement_does_not_spell_a_column(tmp_path, job):
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Amount"))
    assert set(_hops(doc).values()) == {"columns_export"}
    assert len(_hops(doc)) == 2


def test_columns_named_as_keywords_are_marked(tmp_path):
    rows = _rows("RAW.A", "Set", "Data", "B")
    hops = _hops(_parse(tmp_path, {"J": _COPY}, rows))
    assert list(hops.values()) == ["columns_export"] * 3


def test_a_column_spelled_by_a_macro_value_is_not_marked(tmp_path):
    job = (
        "%let c=Amount;\n"
        "proc sql; create table OUT.B as select &c from RAW.A; quit;\n"
    )
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Amount"))
    assert _hops(doc) == {("RAW.A.AMOUNT", "OUT.B.AMOUNT"): "parsed_sql"}


def test_a_hop_the_log_confirms_keeps_its_evidence(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "J.log").write_text("MPRINT(GO):   data OUT.B; set RAW.A; run;\n")
    doc = _parse(
        tmp_path,
        {"J": "%go\n"},
        _rows("RAW.A", "Id", "Amount"),
        logs=logs,
    )
    assert set(_hops(doc).values()) == {"log_confirmed"}


def test_the_export_does_not_answer_for_hidden_code(tmp_path):
    # RATE is unplaced, whatever RAW.A is listed as holding
    job = (
        "data OUT.B; merge RAW.A SRC.UNK SRC.UNK2; by Id; "
        "if Id then Amount = Rate; run;\n"
    )

    def lost(doc):
        names = {c["id"]: c["name"].upper() for c in doc["columns"]}
        return {(names.get(g["column_id"]), g["reason"]) for g in doc["gaps"]}

    assert ("AMOUNT", "no_source_found") in lost(_parse(tmp_path, {"J": job}))
    doc = _parse(tmp_path, {"J": job}, _rows("RAW.A", "Id", "Amount"))
    assert _hops(doc)[("RAW.A.AMOUNT", "OUT.B.AMOUNT")] == "columns_export"
    assert ("AMOUNT", "no_source_found") in lost(doc)
