"""`sas-trace`: provenance.json in, one workbook out. Expected rows are
worked out from the SAS or written by hand."""

import json
import os
import subprocess
import sys
from zipfile import ZipFile

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.ids import hop_id
from sas_lineage.parser.cli import main as parse_main
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.trace_export import workbook
from sas_lineage.trace_export.cli import main as sas_trace
from sas_lineage.trace_export.rows import Export

HOPS = [
    "Final column",
    "Hop",
    "Source column",
    "Target column",
    "Job",
    "Transform",
    "Expression",
    "Statement",
    "Gap",
    "Reason",
    "Macro values",
    "Confirmed by a person",
    "Gap id",
    "Statement chain",
]
FINALS = [
    "Final column",
    "Length",
    "Format",
    "Ultimate sources",
    "Source lengths",
    "Source formats",
    "Hops",
    "Gaps",
    "Fully traced",
    "Table kind",
]
CUT = " [cut: too long for an Excel cell]"


def export(provenance, out, *args):
    return CliRunner().invoke(
        sas_trace,
        ["--provenance", str(provenance), "--output", str(out), *args],
    )


def rows(path, sheet: int) -> list[list]:
    ws = load_workbook(path).worksheets[sheet]
    return [["" if v is None else v for v in row] for row in ws.values]


LIBS = "libname raw '/r';\nlibname ods '/o';\nlibname mart '/m';\n"
JOBS = {
    "LOAD": "data work.t; set raw.a(keep=x); y = x + 1; run;\n"
    "data ods.b; set work.t(keep=y); run;\n",
    "SHAPE": "data mart.c; set ods.b(keep=y); z = y * 2; run;\n",
}


def parsed(folder, jobs: dict):
    for name, text in jobs.items():
        (folder / f"{name}.sas").write_text(text)
    out = folder / "p.json"
    args = ["--code-dir", str(folder), "--estate", "test"]
    args += ["--output", str(out), "--report", str(folder / "r.json")]
    done = CliRunner().invoke(sas_parse, args)
    assert done.exit_code == 0, done.output
    return out


@pytest.fixture(scope="module")
def estate(tmp_path_factory):
    jobs = {name: LIBS + text for name, text in JOBS.items()}
    return parsed(tmp_path_factory.mktemp("estate"), jobs)


def test_by_default_the_columns_of_the_tables_nothing_reads_on(
    estate, tmp_path
):
    """ODS.B is read by SHAPE and WORK.T is temporary: MART.C is left."""
    done = export(estate, tmp_path / "t.xlsx")
    assert done.exit_code == 0, done.output
    hops = rows(tmp_path / "t.xlsx", 0)
    assert hops[0] == HOPS
    assert [row[:5] for row in hops[1:]] == [
        ["MART.C.y", 1, "ODS.B.y", "MART.C.y", "SHAPE"],
        ["MART.C.y", 2, "WORK.T.y", "ODS.B.y", "LOAD"],
        ["MART.C.y", 3, "RAW.A.x", "WORK.T.y", "LOAD"],
        ["MART.C.z", 1, "ODS.B.y", "MART.C.z", "SHAPE"],
        ["MART.C.z", 2, "WORK.T.y", "ODS.B.y", "LOAD"],
        ["MART.C.z", 3, "RAW.A.x", "WORK.T.y", "LOAD"],
    ]
    assert hops[4][7] == "data mart.c; set ods.b(keep=y); z = y * 2; run;"
    assert rows(tmp_path / "t.xlsx", 1) == [
        FINALS,
        ["MART.C.y", "", "", "RAW.A.x", "", "", 3, "", "yes", ""],
        ["MART.C.z", "", "", "RAW.A.x", "", "", 3, "", "yes", ""],
    ]


@pytest.mark.parametrize(
    ("args", "finals"),
    [
        (["--table", "ods.B"], ["ODS.B.y"]),
        (["--column", "mart.c.Z"], ["MART.C.z"]),
        (
            ["--column", "MART.C.Z", "--table", "ODS.B"],
            ["MART.C.z", "ODS.B.y"],
        ),
    ],
)
def test_tables_and_columns_can_be_named(estate, tmp_path, args, finals):
    done = export(estate, tmp_path / "t.xlsx", *args)
    assert done.exit_code == 0, done.output
    assert [row[0] for row in rows(tmp_path / "t.xlsx", 1)[1:]] == finals


WORKING = {
    "A": "data work.s; set raw.a(keep=x); y = x + 1; run;\n"
    "proc print data=work.s; run;\n",
    "B": "data work.s; set raw.b(keep=y); run;\n",
}


def test_the_last_work_tables_are_traced_and_marked(tmp_path):
    jobs = {name: LIBS + text for name, text in WORKING.items()}
    estate = parsed(tmp_path, jobs)
    done = export(estate, tmp_path / "t.xlsx")
    assert done.exit_code == 0, done.output
    finals = [(row[0], row[-1]) for row in rows(tmp_path / "t.xlsx", 1)[1:]]
    assert sorted(f for f in finals if f[0].startswith("WORK.S.")) == [
        ("WORK.S.x", "temporary (A)"),
        ("WORK.S.y", "temporary (A)"),
        ("WORK.S.y", "temporary (B)"),
    ]


@pytest.mark.parametrize(
    "args", [["--table", "work.s"], ["--column", "work.s.y"]]
)
def test_a_work_name_can_be_asked_for(tmp_path, args):
    jobs = {name: LIBS + text for name, text in WORKING.items()}
    done = export(parsed(tmp_path, jobs), tmp_path / "t.xlsx", *args)
    assert done.exit_code == 0, done.output
    kinds = {row[-1] for row in rows(tmp_path / "t.xlsx", 1)[1:]}
    assert kinds == {"temporary (A)", "temporary (B)"}


@pytest.mark.parametrize(
    "args", [["--table", "work.no"], ["--column", "MART.C.NO"]]
)
def test_a_name_the_estate_does_not_keep_is_refused(estate, tmp_path, args):
    done = export(estate, tmp_path / "t.xlsx", *args)
    assert done.exit_code == 2
    assert args[1] in done.output
    assert not (tmp_path / "t.xlsx").exists()


def test_both_sheets_are_set_up_to_read(estate, tmp_path):
    export(estate, tmp_path / "t.xlsx")
    book = load_workbook(tmp_path / "t.xlsx")
    for ws in book.worksheets:
        assert ws.freeze_panes == "A2"
        assert ws.auto_filter.ref == ws.dimensions
        assert ws.column_dimensions["A"].width > 10
    code = book.worksheets[0]["H2"]
    assert code.font.name == "Consolas"
    assert code.alignment.wrap_text


def column(ident, table, name):
    return {"id": ident, "table_id": table, "name": name}


def hand_made(tmp_path, text: str, columns: list[str], lib="raw", **row):
    """One job, `raw.src` to `mart.out`, each column from the one source."""
    tables = [
        {
            "id": t,
            "libref": lib,
            "name": name,
            "is_intermediate": lib == "work",
        }
        for t, lib, name in [
            ("t1", lib, "src"),
            ("t2", "mart", "out"),
            ("t3", "work", "w"),
        ]
    ]
    provenance = {
        "tables": tables,
        "columns": [column("s", "t1", "=src")]
        + [column(f"c{i}", "t2", n) for i, n in enumerate(columns)],
        "jobs": [{"id": "j", "name": "@job"}],
        "table_lineage": [],
        "gaps": [],
        "statements": [
            {
                "id": "st",
                "job_id": "j",
                "text": text,
                "query_aliases": [
                    {"alias": "a", "table_id": "t1", "resolves_to": []},
                    {"alias": "w", "table_id": "t3", "resolves_to": ["t1"]},
                ],
            }
        ],
        "lineage_chain": [
            {
                "mart_column_id": f"c{i}",
                "source_column_id": "s",
                "chain_order": 1,
                "job_id": "j",
                "step_name": "step",
                "transform_type": None,
                "transformation_logic": "-a.x + w.y",
                "statement_id": "st",
                "no_statement_reason": None,
                "hop_id": hop_id("j", f"c{i}", "s", None),
                "fed_by": [],
            }
            | row
            for i in range(len(columns))
        ],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(provenance))
    done = export(path, tmp_path / "t.xlsx")
    assert done.exit_code == 0, done.output
    return load_workbook(tmp_path / "t.xlsx")


def test_text_that_looks_like_a_formula_is_written_as_text(tmp_path):
    starts = ["=1+1", "+x", "-x", "@x", "\tx", "\rx"]
    book = hand_made(tmp_path, "=cmd|' /C calc'!A0", starts, lib="+raw")
    cells = [c for ws in book for row in ws.iter_rows() for c in row]
    risky = [
        c
        for c in cells
        if isinstance(c.value, str) and c.value[:1] in "=+-@\t\r\n"
    ]
    assert {c.column_letter for c in risky} >= {"C", "E", "G", "H"}
    assert all(c.data_type == "s" and c.quotePrefix for c in risky)
    assert not any(c.data_type == "f" for c in cells)


def test_aliases_are_resolved_as_the_viewer_does(tmp_path):
    book = hand_made(tmp_path, "select a.x, w.y, b.z from raw.src a", ["v"])
    assert book.worksheets[0]["H2"].value == (
        "select raw.src.x, raw.src.y, b.z from raw.src a"
    )
    assert book.worksheets[0]["G2"].value == "-raw.src.x + raw.src.y"


def test_a_statement_lists_the_values_of_its_macro_variables(tmp_path):
    folder = tmp_path / "code"
    folder.mkdir()
    (folder / "JOB_A.sas").write_text(
        "/*===*\n * Step:      Work it out      *\n *===*/\n"
        "%let col = amt;\n%let limit = 5;\n"
        "data mart.out;\n   set raw.src;\n"
        "   z = &col + &limit;\n   keep z;\nrun;\n"
    )
    done = CliRunner().invoke(
        parse_main,
        ["--code-dir", str(folder), "--estate", "t"]
        + ["--output", str(tmp_path / "p.json")]
        + ["--report", str(tmp_path / "r.json")],
    )
    assert done.exit_code == 0, done.output
    done = export(
        tmp_path / "p.json", tmp_path / "t.xlsx", "--library", "mart"
    )
    assert done.exit_code == 0, done.output
    head, row = rows(tmp_path / "t.xlsx", 0)[:2]
    assert row[head.index("Macro values")] == "&col = amt\n&limit = 5"


def test_characters_xml_does_not_allow_do_not_break_the_file(tmp_path):
    book = hand_made(tmp_path, "a\x00b\x0bc\ud800d\uffffe\r\nf", ["v"])
    assert book.worksheets[0]["H2"].value == "a�b�c�d�e\nf"


@pytest.mark.parametrize("char", ["x", "\U0001f600"])
def test_a_statement_too_long_for_a_cell_is_cut_and_marked(tmp_path, char):
    book = hand_made(tmp_path, char * 40000, ["v"])
    value = book.worksheets[0]["H2"].value
    assert value.endswith(CUT)
    # Excel counts UTF-16 units.
    assert 32765 <= len(value.encode("utf-16-le")) // 2 <= 32767


def test_a_hop_without_a_statement_says_why(tmp_path):
    book = hand_made(
        tmp_path,
        "unused",
        ["v"],
        statement_id=None,
        no_statement_reason="only the metadata names it",
    )
    row = [c.value for c in book.worksheets[0][2]]
    assert row[7] is None
    assert row[8:] == [
        "No Statement: only the metadata names it",
        "no_statement",
        None,  # no Statement, so no macro values
        None,  # no answer of a person
        None,  # nor a Gap id: this row is the hop
        None,  # no Statement chain
    ]
    assert book.worksheets[1]["I2"].value == "no"


def test_a_library_takes_every_table_of_it(estate, tmp_path):
    done = export(estate, tmp_path / "t.xlsx", "--library", "Ods")
    assert done.exit_code == 0, done.output
    assert [row[0] for row in rows(tmp_path / "t.xlsx", 1)[1:]] == ["ODS.B.y"]
    assert "Left out" not in done.output
    done = export(
        estate,
        tmp_path / "t.xlsx",
        *["--library", "ODS", "--library", "MART"],
    )
    finals = [row[0] for row in rows(tmp_path / "t.xlsx", 1)[1:]]
    assert finals == ["MART.C.y", "MART.C.z", "ODS.B.y"]


def test_the_written_tables_left_out_are_named(estate, tmp_path):
    done = export(estate, tmp_path / "t.xlsx")
    assert (
        "Left out 1 written table that a step reads on: ODS.B. "
        "--library LIBREF takes every table of a library." in done.output
    )


def test_of_many_left_out_tables_ten_are_named(tmp_path):
    code = LIBS + "data ods.t00; set raw.a(keep=x); run;\n"
    for i in range(1, 13):
        code += f"data ods.t{i:02}; set ods.t{i - 1:02}; run;\n"
    done = export(parsed(tmp_path, {"CHAIN": code}), tmp_path / "t.xlsx")
    assert done.exit_code == 0, done.output
    named = ", ".join(f"ODS.T{i:02}" for i in range(10))
    assert (
        f"Left out 12 written tables that a step reads on: {named} and 2 "
        "more." in done.output
    )


def test_tables_that_only_read_each_other_are_named(tmp_path):
    code = LIBS + "data ods.p; set ods.q; run;\ndata ods.q; set ods.p; run;\n"
    done = export(parsed(tmp_path, {"RING": code}), tmp_path / "t.xlsx")
    assert done.exit_code == 0, done.output
    assert "ODS.P, ODS.Q." in done.output


def refused(tmp_path, text: str) -> str:
    """The one line a file that cannot be read is refused with."""
    path = tmp_path / "bad.json"
    path.write_text(text)
    done = export(path, tmp_path / "t.xlsx")
    assert done.exit_code == 2, done.output
    assert not (tmp_path / "t.xlsx").exists()
    assert done.output.count("\n") == 1, done.output
    assert "run sas-parse again" in done.output
    return done.output


@pytest.mark.parametrize("text", ["{}", "[]", "3", "not json", ""])
def test_a_file_that_is_no_provenance_is_refused(tmp_path, text):
    refused(tmp_path, text)


def drop(key):
    def change(doc):
        del doc[key]

    return change


def drop_from_rows(name, key):
    def change(doc):
        for row in doc[name]:
            del row[key]

    return change


def metadata_only(doc):
    """No Statement on any hop, and nothing that says why."""
    for row in doc["lineage_chain"]:
        row["statement_id"] = None
        del row["no_statement_reason"]


@pytest.mark.parametrize(
    "change",
    [
        drop("gaps"),
        drop("jobs"),
        drop("statements"),
        drop("table_lineage"),
        drop_from_rows("tables", "is_intermediate"),
        drop_from_rows("statements", "query_aliases"),
        metadata_only,
    ],
)
def test_an_older_or_broken_provenance_is_refused(estate, tmp_path, change):
    doc = json.loads(estate.read_text())
    change(doc)
    refused(tmp_path, json.dumps(doc))


def test_a_fault_of_the_tool_is_named(estate, tmp_path, monkeypatch):
    def broken(*_):
        raise KeyError("a bug in the tool")

    monkeypatch.setattr(Export, "sheets", broken)
    assert "a bug in the tool" in refused(tmp_path, estate.read_text())


def test_more_rows_than_a_sheet_holds_are_refused(
    estate, tmp_path, monkeypatch
):
    monkeypatch.setattr(workbook, "ROW_LIMIT", 5)
    done = export(estate, tmp_path / "t.xlsx")
    assert done.exit_code == 2, done.output
    assert done.output.count("\n") == 1, done.output
    for part in ("6 rows", "5", "--library", "--table"):
        assert part in done.output
    assert not (tmp_path / "t.xlsx").exists()


@pytest.mark.parametrize(
    ("reason", "sentence"),
    [
        ("log_origin", "this hop was found only in the run log"),
        ("macro_unresolved", "produced inside a macro, not yet resolved"),
        ("no_code", "this step has no code"),
        ("new_kind", "new kind"),
    ],
)
def test_a_hop_with_no_statement_says_why_in_words(tmp_path, reason, sentence):
    book = hand_made(
        tmp_path,
        "x",
        ["v"],
        statement_id=None,
        no_statement_reason=reason,
    )
    head, row = list(book.worksheets[0].values)[:2]
    assert row[head.index("Gap")] == f"No Statement: {sentence}"
    assert row[head.index("Reason")] == "no_statement"


def test_a_literal_excel_escape_is_shown_as_written(tmp_path):
    hand_made(tmp_path, "a_x000D_b _x0041_", ["v"])
    with ZipFile(tmp_path / "t.xlsx") as parts:
        raw = b"".join(parts.read(n) for n in parts.namelist())
    assert b"a_x005F_x000D_b _x005F_x0041_" in raw


def test_a_long_text_of_escapes_is_cut_with_its_mark(tmp_path):
    text = "_x000D_" * 5000
    book = hand_made(tmp_path, text, ["v"])
    # What Excel shows: `_x005F_` is the underscore it stands for.
    value = book.worksheets[0]["H2"].value.replace("_x005F_", "_")
    assert value.endswith(CUT)
    assert text.startswith(value.removesuffix(CUT))
    assert len(book.worksheets[0]["H2"].value) <= 32767


def test_the_same_input_gives_the_same_rows(estate, tmp_path):
    found = []
    for seed in ("1", "2"):
        out = tmp_path / f"{seed}.xlsx"
        run = "from sas_lineage.trace_export.cli import main; main()"
        args = ["--provenance", str(estate), "--output", str(out)]
        subprocess.run(
            [sys.executable, "-c", run, *args],
            env=os.environ | {"PYTHONHASHSEED": seed},
            check=True,
        )
        found.append((rows(out, 0), rows(out, 1)))
    assert found[0] == found[1]
