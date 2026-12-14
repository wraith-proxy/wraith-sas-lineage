"""Remote-libref table identity, observed through the builder seam."""

from pathlib import Path

from sas_lineage.ids import table_id
from sas_lineage.models import FlagReason
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.table_identity import Library, LibrefScope


def _build(tmp_path: Path, jobs: dict[str, str], scope=None):
    code_dir = tmp_path / "code"
    log_dir = tmp_path / "logs"
    code_dir.mkdir()
    log_dir.mkdir()
    for name, code in jobs.items():
        (code_dir / f"{name}.sas").write_text(code)
    b = ProvenanceBuilder(code_dir, log_dir, estate="t", scope=scope)
    b.register(DataStepExtractor())
    return b.build()


def _read(libname: str) -> str:
    return f"{libname}\ndata WORK.OUT; set RLIB.CUST; run;\n"


def test_same_name_on_two_servers_gets_two_ids(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": _read("libname RLIB slibref=SALESODS server=PROD;"),
            "B": _read("libname RLIB slibref=SALESODS server=TEST;"),
        },
    )
    ids = {t.id for t in p.tables if t.name == "CUST"}
    assert ids == {
        table_id("PROD.SALESODS", "CUST"),
        table_id("TEST.SALESODS", "CUST"),
    }


def test_remote_id_uses_slibref_not_local_alias(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": _read("libname RLIB slibref=SALESODS server=PROD;"),
            "B": _read("libname RLIB server=PROD slibref=SALESODS;"),
        },
    )
    ids = {t.id for t in p.tables if t.name == "CUST"}
    assert ids == {table_id("PROD.SALESODS", "CUST")}
    cust = next(t for t in p.tables if t.name == "CUST")
    assert cust.is_remote
    assert cust.libref == "PROD.SALESODS"


def test_library_named_like_dataset_does_not_collide(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "libname ODS BASE '/data/ods';\n"
            "data ODS.ODS; set WORK.IN; run;\n"
        },
    )
    assert any(t.id == table_id("ODS", "ODS") for t in p.tables)


def test_unresolved_libref_flagged_with_provisional_id(tmp_path):
    p = _build(tmp_path, {"A": "data WORK.OUT; set MYSTERY.SRC; run;\n"})
    tid = table_id("MYSTERY", "SRC")
    assert any(t.id == tid for t in p.tables)
    flags = [f for f in p.flags if f.reason == FlagReason.UNRESOLVED_LIBREF]
    assert [f.ref_id for f in flags] == [f"table:{tid}"]


def test_work_is_never_unresolved(tmp_path):
    p = _build(tmp_path, {"A": "data WORK.OUT; set WORK.SRC; run;\n"})
    assert not [f for f in p.flags if f.reason == FlagReason.UNRESOLVED_LIBREF]


def test_estate_wide_definition_resolves_other_jobs(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "libname RLIB slibref=SALESODS server=PROD;\n"
            "data WORK.X; set WORK.Y; run;\n",
            "B": "data WORK.OUT; set RLIB.CUST; run;\n",
        },
    )
    assert any(t.id == table_id("PROD.SALESODS", "CUST") for t in p.tables)
    assert not [f for f in p.flags if f.reason == FlagReason.UNRESOLVED_LIBREF]


def test_job_libname_beats_estate_wide(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "libname RLIB slibref=SALESODS server=PROD;\n"
            "data WORK.X; set WORK.Y; run;\n",
            "B": "libname RLIB slibref=SALESODS server=TEST;\n"
            "data WORK.OUT; set RLIB.CUST; run;\n",
        },
    )
    assert any(t.id == table_id("TEST.SALESODS", "CUST") for t in p.tables)
    assert not any(t.id == table_id("PROD.SALESODS", "CUST") for t in p.tables)


def test_conflicting_estate_definitions_flag_not_silent(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "libname RLIB slibref=SALESODS server=PROD;\n",
            "B": "libname RLIB slibref=SALESODS server=TEST;\n",
            "C": "data WORK.OUT; set RLIB.CUST; run;\n",
        },
    )
    flags = [f for f in p.flags if f.reason == FlagReason.LIBREF_CONFLICT]
    assert len(flags) == 1
    assert "RLIB" in flags[0].context
    cust = next(t for t in p.tables if t.name == "CUST")
    assert cust.id == table_id("PROD.SALESODS", "CUST")


def test_identical_estate_definitions_do_not_conflict(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "libname RLIB slibref=SALESODS server=PROD;\n",
            "B": "libname RLIB slibref=SALESODS server=PROD;\n",
        },
    )
    assert not [f for f in p.flags if f.reason == FlagReason.LIBREF_CONFLICT]


def test_metadata_library_is_last_resort(tmp_path):
    scope = LibrefScope()
    scope.add_metadata_library(
        Library(
            libref="RLIB",
            engine="REMOTE",
            path="PROD",
            is_remote=True,
            server="PROD",
            remote_libref="SALESODS",
        )
    )
    p = _build(
        tmp_path, {"A": "data WORK.OUT; set RLIB.CUST; run;\n"}, scope=scope
    )
    assert any(t.id == table_id("PROD.SALESODS", "CUST") for t in p.tables)
    assert not [f for f in p.flags if f.reason == FlagReason.UNRESOLVED_LIBREF]


def test_code_definition_beats_metadata_library(tmp_path):
    scope = LibrefScope()
    scope.add_metadata_library(
        Library(
            libref="RLIB",
            engine="REMOTE",
            path="PROD",
            is_remote=True,
            server="PROD",
            remote_libref="SALESODS",
        )
    )
    p = _build(
        tmp_path,
        {
            "A": "libname RLIB slibref=SALESODS server=TEST;\n"
            "data WORK.OUT; set RLIB.CUST; run;\n"
        },
        scope=scope,
    )
    assert any(t.id == table_id("TEST.SALESODS", "CUST") for t in p.tables)


def test_work_table_is_one_table_per_job(tmp_path):
    p = _build(
        tmp_path,
        {
            "A": "data WORK.X; set RLIB.CUST; run;\n",
            "B": "data WORK.X; set RLIB.OTHER; run;\n",
        },
    )
    work = [t for t in p.tables if t.name.upper() == "X"]
    assert len(work) == 2
    assert len({t.id for t in work}) == 2


def test_work_table_id_is_stable_and_other_ids_unchanged(tmp_path):
    jobs = {"A": "data WORK.X; set RLIB.CUST; run;\n"}
    first = {t.id for t in _build(tmp_path, jobs).tables}
    assert table_id("RLIB", "CUST") in first
    assert table_id("WORK", "X") not in first
