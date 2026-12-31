"""A temporary table made in an `%include`d file keeps its hops."""

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

_INCLUDED = (
    "proc sql; create table work.nocs as\n"
    "select noc_code, line_number from SRC.LINE; quit;\n"
)


def test_a_temporary_table_from_an_included_file_keeps_its_hops(tmp_path):
    step = (
        "%include 'nocs.inc';\n"
        "data MART.X; set work.nocs; key = line_number; run;\n"
    )
    doc, _ = _parse(tmp_path, f"{HEADER}{step}", files={"nocs.inc": _INCLUDED})
    assert {
        ("SRC.LINE.NOC_CODE", "MART.X.NOC_CODE"),
        ("SRC.LINE.LINE_NUMBER", "MART.X.LINE_NUMBER"),
        ("SRC.LINE.LINE_NUMBER", "MART.X.KEY"),
    } <= _hops(doc)
    assert not [f for f in doc["flags"] if "temp_table" in f["reason"]]


def test_a_file_that_only_includes_another_is_followed(tmp_path):
    step = (
        "%include 'outer.inc';\n"
        "data MART.X; set work.nocs; key = line_number; run;\n"
    )
    files = {"outer.inc": "%include 'nocs.inc';\n", "nocs.inc": _INCLUDED}
    doc, _ = _parse(tmp_path, f"{HEADER}{step}", files=files)
    assert ("SRC.LINE.LINE_NUMBER", "MART.X.KEY") in _hops(doc)


def test_files_that_include_each_other_end(tmp_path):
    step = "%include 'a.inc';\ndata MART.X; set SRC.ONE; run;\n"
    files = {"a.inc": "%include 'b.inc';\n", "b.inc": "%include 'a.inc';\n"}
    doc, _ = _parse(tmp_path, f"{HEADER}{step}", files=files)
    assert doc["jobs"]


def test_a_hand_written_program_reads_the_steps_of_an_included_file(tmp_path):
    step = (
        "%include 'nocs.inc';\n"
        "data MART.X; set work.nocs; key = line_number; run;\n"
    )
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    assert ("SRC.LINE.LINE_NUMBER", "MART.X.KEY") in _hops(doc)
    assert ("SRC.LINE.NOC_CODE", "MART.X.NOC_CODE") in _hops(doc)
    assert not doc["gaps"]
    assert not [f for f in doc["flags"] if "not traced" in f["context"]]


def test_an_included_file_is_read_where_it_stands(tmp_path):
    """`MART.FIRST` is made before the file writes its table anew."""
    step = (
        "data work.nocs; set SRC.OLD(keep=noc_code); run;\n"
        "data MART.FIRST; set work.nocs; run;\n"
        "%include 'nocs.inc';\n"
        "data MART.X; set work.nocs; run;\n"
    )
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    hops = _hops(doc)
    assert ("SRC.OLD.NOC_CODE", "MART.FIRST.NOC_CODE") in hops
    assert ("SRC.LINE.NOC_CODE", "MART.FIRST.NOC_CODE") not in hops
    assert ("SRC.LINE.NOC_CODE", "MART.X.NOC_CODE") in hops


def test_a_file_and_its_program_share_macros_and_variables(tmp_path):
    step = (
        "%let from = SRC.LINE;\n%include 'nocs.inc';\n"
        "%copy(MART.X)\ndata MART.Y; set work.nocs; key = &col; run;\n"
    )
    included = (
        "%let col = line_number;\n"
        "%macro copy(out); data &out; set work.nocs; run; %mend;\n"
        "data work.nocs; set &from(keep=line_number); run;\n"
    )
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": included})
    hops = _hops(doc)
    assert ("SRC.LINE.LINE_NUMBER", "MART.X.LINE_NUMBER") in hops
    assert ("SRC.LINE.LINE_NUMBER", "MART.Y.KEY") in hops
    assert not doc["gaps"]


def test_the_code_of_a_hop_is_cut_from_the_included_file(tmp_path):
    step = "%include 'nocs.inc';\ndata MART.X; set work.nocs; run;\n"
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    (code,) = [
        s for s in doc["statements"] if s["location"]["path"] == "nocs.inc"
    ]
    assert code["text"].startswith("proc sql; create table work.nocs")
    assert code["location"]["start_line"] == 1


def test_an_include_with_a_macro_variable_path_is_read(tmp_path):
    mod = "data out.tgt; set out.src; y = val; keep y; run;\n"
    folder = tmp_path / "macros"
    step = (
        f'%let dir = {folder}/;\n%let run = &dir.mod.sas;\n%include "&run";\n'
    )
    doc, _ = _parse(tmp_path, step, files={"macros/mod.sas": mod})
    assert ("OUT.SRC.VAL", "OUT.TGT.Y") in _hops(doc)
    assert not [f for f in doc["flags"] if "%include" in f["context"]]
    assert not doc["gaps"]


def test_an_include_with_a_relative_macro_path_is_read(tmp_path):
    step = (
        "%let f = nocs.inc;\n"
        '%include "&f";\n'
        "data MART.X; set work.nocs; key = line_number; run;\n"
    )
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    assert ("SRC.LINE.LINE_NUMBER", "MART.X.KEY") in _hops(doc)
    assert not doc["gaps"]


def test_an_include_with_an_unsettled_macro_path_is_flagged(tmp_path):
    step = '%include "&unknown";\n'
    doc, _ = _parse(tmp_path, step)
    told = [f["context"] for f in doc["flags"] if "%include" in f["context"]]
    assert len(told) == 1
    assert "&unknown" in told[0]


def test_an_include_with_a_macro_path_to_a_missing_file_names_it(tmp_path):
    step = '%let f = gone.sas;\n%include "&f";\n'
    doc, _ = _parse(tmp_path, step)
    told = [f["context"] for f in doc["flags"] if "%include" in f["context"]]
    assert len(told) == 1
    assert "gone.sas" in told[0]


def test_a_single_quoted_macro_reference_in_include_is_not_resolved(tmp_path):
    step = "%let f = nocs.inc;\n%include '&f';\n"
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    assert not _hops(doc)
    assert [f for f in doc["flags"] if "%include" in f["context"]]


def test_an_include_with_a_macro_path_outside_allowed_folders_is_refused(
    tmp_path,
):
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.sas"
    secret.write_text("data out.tgt; set out.src; y = val; run;\n")
    step = f'%let f = {secret};\n%include "&f";\n'
    doc, _ = _parse(tmp_path, step)
    assert not _hops(doc)
    told = [f["context"] for f in doc["flags"] if "%include" in f["context"]]
    assert len(told) == 1
    assert "outside" in told[0]


def test_a_macro_path_include_preserves_earlier_macro_values_for_resolver(
    tmp_path,
):
    step = (
        "%let col = line_number;\n"
        "%let f = nocs.inc;\n"
        '%include "&f";\n'
        "data MART.X; set work.nocs; key = &col; run;\n"
    )
    doc, _ = _parse(tmp_path, step, files={"nocs.inc": _INCLUDED})
    assert ("SRC.LINE.LINE_NUMBER", "MART.X.KEY") in _hops(doc)
    assert not doc["gaps"]


def test_an_include_of_a_macro_holding_a_quoted_path_is_read(tmp_path):
    folder = tmp_path / "macros"
    mod = "data out.tgt; set out.src; y = val; keep y; run;\n"
    step = f'%let run = "{folder}/mod.sas";\n%include &run;\n'
    doc, _ = _parse(tmp_path, step, files={"macros/mod.sas": mod})
    assert ("OUT.SRC.VAL", "OUT.TGT.Y") in _hops(doc)
    assert not [f for f in doc["flags"] if "%include" in f["context"]]
    assert not doc["gaps"]
