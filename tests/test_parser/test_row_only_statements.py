"""The Statements of steps that only filter or remove rows are kept."""

from pathlib import Path

from sas_lineage.parser.builder import ProvenanceBuilder

_CODE = """libname r '/data/r';
libname m '/data/m';
data work.a; set r.trips; run;
proc sort data=work.a nodupkey; by trip_id; run;
data work.a; set work.a; if fare > 0; run;
data m.fares; set work.a; run;
"""


def _document(tmp_path: Path, code: str) -> dict:
    (tmp_path / "fares.sas").write_text(code)
    builder = ProvenanceBuilder.with_default_extractors(tmp_path, None, "x")
    return builder.build().to_dict()


def _written(document: dict) -> list[tuple[int, list[str]]]:
    names = {
        t["id"]: f"{t['libref']}.{t['name']}".lower()
        for t in document["tables"]
    }
    return sorted(
        (s["location"]["start_line"], [names[t] for t in s["writes"]])
        for s in document["statements"]
    )


def test_a_step_that_only_removes_rows_keeps_its_statement(tmp_path):
    assert _written(_document(tmp_path, _CODE)) == [
        (3, ["work.a"]),
        (4, ["work.a"]),
        (5, ["work.a"]),
        (6, ["m.fares"]),
    ]


def test_an_untranslated_step_keeps_its_statement(tmp_path):
    code = (
        "libname m '/data/m';\n"
        "data m.fares; set m.raw; where fare > 0;\n"
        "  if _n_ = 1 then call execute('x'); run;\n"
    )
    assert _written(_document(tmp_path, code)) == [(2, ["m.fares"])]


def test_the_choosing_mark_is_written_only_where_true(tmp_path):
    code = (
        "libname m '/data/m';\n"
        "proc sql; create table work.t as\n"
        "  select legs, fare from m.trips; quit;\n"
        "data m.fares; set work.t;\n"
        "  do i = 1 to legs; part = fare; output; end; run;\n"
    )
    document = _document(tmp_path, code)
    marks = [h.get("choosing") for h in document["lineage_chain"]]
    assert True in marks
    assert False not in marks
