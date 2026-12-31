"""sas-parse --columns: every form that reads a table uses the export."""

import pytest

from tests.test_parser.test_columns_export_cli import _hops, _parse, _rows

_LISTED = [
    *_rows("RAW.A", "Id", "Pay1", "Pay2", "Note"),
    *_rows("RAW.B", "Id", "Extra"),
]


def _to(doc, table):
    return {
        (source, target.rsplit(".", 1)[1])
        for source, target in _hops(doc)
        if target.startswith(table + ".")
    }


def _a(*names):
    return {(f"RAW.A.{n}", n) for n in names}


_ALL = _a("ID", "PAY1", "PAY2", "NOTE")


@pytest.mark.parametrize(
    ("code", "wanted"),
    [
        ("set RAW.A;", _ALL),
        (
            "merge RAW.A RAW.B; by Id;",
            _ALL | {("RAW.B.ID", "ID"), ("RAW.B.EXTRA", "EXTRA")},
        ),
        ("set RAW.A; by Id; if first.Id;", _ALL),
        ("set RAW.A(keep=Pay:);", _a("PAY1", "PAY2")),
    ],
)
def test_a_data_step_takes_the_columns_from_the_export(tmp_path, code, wanted):
    jobs = {"J": f"data OUT.C; {code} run;\n"}
    assert _to(_parse(tmp_path, jobs, _LISTED), "OUT.C") == wanted


def test_a_range_list_follows_varnum_order(tmp_path):
    code = "proc freq data=RAW.A; tables Id--Pay2 / out=OUT.C; run;\n"
    doc = _parse(tmp_path, {"J": code}, _LISTED[::-1])
    assert ("RAW.A.PAY2", "COUNT") in _to(doc, "OUT.C"), doc["gaps"]


@pytest.mark.parametrize("table", ["RAW.ABSENT", "WORK.A"])
def test_the_export_gives_no_shape_to_other_tables(tmp_path, table):
    jobs = {"J": f"data OUT.C; set {table}; run;\n"}
    doc = _parse(tmp_path, jobs, [*_LISTED, *_rows("WORK.A", "Id")])
    assert not _hops(doc)
    assert doc["gaps"]


_UNKNOWN_WRITE = (
    "data RAW.A; set SRC.UNK; run;\n",
    "data OUT.C; set RAW.A; run;\n",
)


def test_a_write_of_unknown_columns_takes_the_exports(tmp_path):
    doc = _parse(tmp_path, {"J": "".join(_UNKNOWN_WRITE)}, _LISTED)
    assert _to(doc, "OUT.C") == _ALL, doc["gaps"]
    assert doc["gaps"]
    into = {
        (source, target): how
        for (source, target), how in _hops(doc).items()
        if target.startswith("RAW.A.")
    }
    assert into == {
        (f"SRC.UNK.{n}", f"RAW.A.{n}"): "columns_export"
        for n in ("ID", "PAY1", "PAY2", "NOTE")
    }


def test_an_imported_write_takes_the_exports_columns(tmp_path):
    jobs = {"A_write": _UNKNOWN_WRITE[0], "B_read": _UNKNOWN_WRITE[1]}
    doc = _parse(tmp_path, jobs, _LISTED)
    assert _to(doc, "OUT.C") == _ALL, doc["gaps"]
    assert not _to(doc, "RAW.A")


@pytest.mark.parametrize(
    "read",
    [
        "proc sql; create table OUT.C as select * from RAW.A; quit;",
        "proc append base=OUT.X data=RAW.A; run; data OUT.C; set OUT.X; run;",
    ],
)
def test_other_forms_take_the_columns_from_the_export(tmp_path, read):
    doc = _parse(tmp_path, {"J": f"{read}\n"}, _LISTED)
    ends = {name for _, name in _to(doc, "OUT.C")}
    assert ends == {"ID", "PAY1", "PAY2", "NOTE"}, doc["gaps"]
    assert not doc["gaps"]


def test_a_range_keep_no_reader_takes_stays_a_gap(tmp_path):
    jobs = {"J": "data OUT.C; set RAW.A(keep=Id--Pay2); run;\n"}
    doc = _parse(tmp_path, jobs, _LISTED)
    assert any("Id--Pay2" in g["context"] for g in doc["gaps"])


def test_a_write_the_export_does_not_cover_stays_a_gap(tmp_path):
    code = (
        "data RAW.A; set SRC.UNK; New=1; run;\ndata OUT.C; set RAW.A; run;\n"
    )
    doc = _parse(tmp_path, {"J": code}, _LISTED)
    assert not _to(doc, "OUT.C") - {("RAW.A.NEW", "NEW")}
    assert doc["gaps"]


_U = "data RAW.A; set SRC.UNK; run;\n"


def test_a_column_the_code_names_is_still_asked_of_the_write(tmp_path):
    code = _U + "data OUT.C; set RAW.A; y=Pay1*2; keep y; run;\n"
    doc = _parse(tmp_path, {"J": code}, _LISTED)
    assert _hops(doc)["SRC.UNK.PAY1", "RAW.A.PAY1"] == "parsed_sql"


@pytest.mark.parametrize(
    "later",
    [
        "proc datasets lib=RAW nolist; modify A; rename Pay1=Salary; quit;",
        "proc append base=OUT.N data=RAW.A; run; data RAW.A; Q=1; run;",
        "proc append base=OUT.N data=RAW.A; run;"
        " proc sql; create table RAW.A as select k from SRC.T; quit;",
    ],
)
def test_the_export_is_not_the_shape_the_job_leaves(tmp_path, later):
    code = f"{later}\ndata OUT.C; set RAW.A; run;\n"
    doc = _parse(tmp_path, {"J": code}, _LISTED)
    assert not any("no column" in str(g) for g in doc["gaps"])
    assert ("RAW.A.Q", "OUT.N.Q") not in _hops(doc)
    assert ("RAW.A.K", "OUT.N.K") not in _hops(doc)
    if "append" in later:
        # as for `set`, a job's code outranks the export: no list is taken
        assert doc["gaps"]
    else:
        # the rename is seen: the old name is not read after it
        assert ("RAW.A.PAY1", "OUT.C.PAY1") not in _hops(doc)
        assert ("RAW.A.ID", "OUT.C.ID") in _hops(doc)


@pytest.mark.parametrize(
    "write",
    [
        "data RAW.A; set SRC.UNK; drop Note; run;",
        "data RAW.A(drop=Note); set SRC.UNK; run;",
        "data RAW.A(keep=Id Pay:); set SRC.UNK; run;",
        "proc sql; create table RAW.A(drop=Note) as"
        " select * from SRC.UNK; quit;",
        "proc sort data=SRC.UNK out=RAW.A(drop=Note); by Id; run;",
    ],
)
def test_a_name_the_write_leaves_out_is_not_filled_in(tmp_path, write):
    code = f"{write}\ndata OUT.C; set RAW.A; run;\n"
    doc = _parse(tmp_path, {"J": code}, _LISTED)
    assert {n for _, n in _to(doc, "OUT.C")} == {"ID", "PAY1", "PAY2"}
    assert not any("note is not found" in str(g).lower() for g in doc["gaps"])


@pytest.mark.parametrize("force", ["", " force"])
def test_append_drops_what_a_listed_base_lacks(tmp_path, force):
    code = f"proc append base=OUT.X data=RAW.B{force}; run;\n"
    rows = [*_LISTED, *_rows("OUT.X", "Id", "Pay1")]
    doc = _parse(tmp_path, {"J": code}, rows)
    assert _to(doc, "OUT.X") == ({("RAW.B.ID", "ID")} if force else set())
    said = str(doc["gaps"] if not force else doc).lower()
    assert "extra" in said


def test_append_of_fewer_columns_than_a_listed_base(tmp_path):
    code = "proc append base=OUT.X data=RAW.B; run;\n"
    rows = [*_LISTED, *_rows("OUT.X", "Id", "Extra", "More")]
    doc = _parse(tmp_path, {"J": code}, rows)
    assert {n for _, n in _to(doc, "OUT.X")} == {"ID", "EXTRA"}
    assert not doc["gaps"]


def test_append_from_a_table_another_job_writes(tmp_path):
    jobs = {
        "A_READ": "proc append base=OUT.N data=RAW.A; run;\n",
        "B_WRITE": "data RAW.A; set SRC.T(keep=Code); run;\n",
    }
    doc = _parse(tmp_path, jobs, _LISTED)
    assert _to(doc, "OUT.N") == {("RAW.A.CODE", "CODE")}
