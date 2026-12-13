"""Table aliases and metadata object-id conflicts, via the builder seam."""

from pathlib import Path

from jsonschema import validate

from sas_lineage.flag_refs import table_ref
from sas_lineage.ids import table_id
from sas_lineage.models import FlagReason
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractors.data_step import DataStepExtractor

_RUN = next(
    (
        Path(__file__).parents[1] / "fixtures" / "pizza" / "metadata_run"
    ).iterdir()
)
_SCHEMA = Path(__file__).parents[2] / "schema" / "provenance.schema.json"


def _build(tmp_path: Path, jobs: dict[str, str]):
    code_dir = tmp_path / "code"
    log_dir = tmp_path / "logs"
    code_dir.mkdir()
    log_dir.mkdir()
    for name, code in jobs.items():
        (code_dir / f"{name}.sas").write_text(code)
    b = ProvenanceBuilder(code_dir, log_dir, estate="t")
    b.register(DataStepExtractor())
    return b.build()


def _header(src: str, src_id: str, tgt: str, tgt_id: str) -> str:
    return (
        "/*" + "=" * 40 + "*\n"
        " * Step:         Extract T                       *\n"
        " * Transform:    Extract                         *\n"
        f" * Source Table: {src} - lbl  ({src_id})        *\n"
        f" * Target Table: {tgt} - lbl  ({tgt_id})        *\n"
        " *" + "=" * 40 + "*/\n"
        f"data {tgt}; set {src}; run;\n"
    )


_ALIASED = (
    "libname A '/data/shared';\n"
    "libname B '/data/shared/';\n"
    "data WORK.O1; set A.T; run;\n"
    "data WORK.O2; set B.T; run;\n"
)


def test_two_librefs_one_path_give_one_alias_and_two_flags(tmp_path):
    p = _build(tmp_path, {"J": _ALIASED})
    a, b = table_id("A", "T"), table_id("B", "T")
    assert len(p.table_aliases) == 1
    row = p.table_aliases[0]
    assert {row.table_id_a, row.table_id_b} == {a, b}
    assert row.path == "/data/shared"
    flags = [f for f in p.flags if f.reason == FlagReason.TABLE_ALIAS]
    assert {f.ref_id for f in flags} == {table_ref(a), table_ref(b)}
    assert {t.id for t in p.tables if t.name == "T"} == {a, b}


def test_alias_tables_carry_path_resolved(tmp_path):
    p = _build(tmp_path, {"J": _ALIASED})
    paths = {t.path_resolved for t in p.tables if t.name == "T"}
    assert paths == {"/data/shared"}


def test_distinct_paths_are_not_aliases(tmp_path):
    code = _ALIASED.replace("/data/shared/", "/data/other")
    p = _build(tmp_path, {"J": code})
    assert p.table_aliases == []


def test_one_name_two_object_ids_is_a_conflict(tmp_path):
    p = _build(
        tmp_path,
        {
            "J1": _header("RAW.S", "A5.BE0001", "STG.T", "A5.BE0002"),
            "J2": _header("RAW.S", "A5.BE0001", "STG.T", "A5.BE0099"),
        },
    )
    flags = [f for f in p.flags if f.reason == FlagReason.META_ID_CONFLICT]
    assert [f.ref_id for f in flags] == [table_ref(table_id("STG", "T"))]


def test_one_object_id_two_names_is_a_conflict(tmp_path):
    p = _build(
        tmp_path,
        {
            "J1": _header("RAW.S", "A5.BE0001", "STG.T", "A5.BE0002"),
            "J2": _header("RAW.S", "A5.BE0001", "STG.U", "A5.BE0002"),
        },
    )
    flags = [f for f in p.flags if f.reason == FlagReason.META_ID_CONFLICT]
    assert [f.ref_id for f in flags] == [table_ref(table_id("STG", "U"))]


def test_consistent_object_ids_raise_nothing(tmp_path):
    p = _build(
        tmp_path,
        {
            "J1": _header("RAW.S", "A5.BE0001", "STG.T", "A5.BE0002"),
            "J2": _header("RAW.S", "A5.BE0001", "STG.T", "A5.BE0002"),
        },
    )
    assert not [f for f in p.flags if f.reason == FlagReason.META_ID_CONFLICT]


def test_provenance_with_aliases_validates(tmp_path):
    import json

    p = _build(tmp_path, {"J": _ALIASED})
    validate(json.loads(p.to_json()), json.loads(_SCHEMA.read_text()))


def test_metadata_sas_library_rows_resolve_librefs_without_a_libname(
    tmp_path,
):
    import shutil

    run = tmp_path / "runs" / _RUN.name
    shutil.copytree(_RUN, run)
    resp = next(run.glob("*_req001.xml"))
    resp.write_text(
        resp.read_text().replace(
            "<Objects>",
            "<Objects>\n"
            '<SASLibrary Id="A5.LIB1" Name="m" Libref="MDLIB" '
            'Engine="BASE"/>',
            1,
        )
    )
    code_dir = tmp_path / "code"
    log_dir = tmp_path / "logs"
    code_dir.mkdir()
    log_dir.mkdir()
    (code_dir / "J.sas").write_text("data WORK.O; set MDLIB.T; run;\n")
    b = ProvenanceBuilder(code_dir, log_dir, "t", metadata_run=run)
    b.register(DataStepExtractor())
    p = b.build()
    assert not [
        f
        for f in p.flags
        if f.reason == FlagReason.UNRESOLVED_LIBREF and "MDLIB" in f.context
    ]
    assert {t.libref for t in p.tables if t.name == "T"} == {"MDLIB"}
