"""Tests for ProvenanceBuilder end-to-end (thin slice)."""

from pathlib import Path

from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.extractors.proc_sql import ProcSqlExtractor
from sas_lineage.parser.extractors.rsubmit import RsubmitExtractor
from sas_lineage.parser.extractors.scd2 import Scd2Extractor


def _make_estate(tmp_path: Path) -> tuple[Path, Path]:
    code_dir = tmp_path / "code"
    log_dir = tmp_path / "logs"
    code_dir.mkdir()
    log_dir.mkdir()
    return code_dir, log_dir


def _builder(code_dir: Path, log_dir: Path) -> ProvenanceBuilder:
    b = ProvenanceBuilder(code_dir, log_dir, estate="test-estate")
    b.register(DataStepExtractor())
    b.register(ProcSqlExtractor())
    b.register(RsubmitExtractor())
    b.register(Scd2Extractor())
    return b


def test_build_empty_estate(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    p = _builder(code_dir, log_dir).build()
    assert p.meta.estate == "test-estate"
    assert p.meta.job_count == 0


def test_build_single_job(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "DAILY_LOAD.sas").write_text(
        "libname ODS BASE '/data/ods';\ndata ODS.OUT; set ODS.SRC; run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    assert p.meta.job_count == 1


def test_build_job_name_captured(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "MONTHLY_REPORT.sas").write_text("data x; set y; run;")
    p = _builder(code_dir, log_dir).build()
    assert any(j.name == "MONTHLY_REPORT" for j in p.jobs)


def test_build_frequency_inferred_from_name(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "LOAD_DAILY.sas").write_text("data x; set y; run;")
    p = _builder(code_dir, log_dir).build()
    job = next(j for j in p.jobs if j.name == "LOAD_DAILY")
    assert job.frequency is not None
    assert job.frequency.value == "daily"


def test_build_provenance_to_json(tmp_path: Path):
    import json

    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "JOB_A.sas").write_text(
        "proc sql; create table OUT as select * from SRC; quit;"
    )
    p = _builder(code_dir, log_dir).build()
    raw = p.to_json()
    parsed = json.loads(raw)
    assert parsed["meta"]["estate"] == "test-estate"


def test_build_tables_discovered(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "JOB.sas").write_text(
        "libname RAWDATA BASE '/data/raw';\n"
        "data WORK.OUT; set RAWDATA.SRC; run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    names = {t.name for t in p.tables}
    assert "RAWDATA" in names or "OUT" in names or "SRC" in names


def test_build_rsubmit_flagged(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "REMOTE_JOB.sas").write_text(
        "rsubmit SERVER1;\n proc sort data=x; run;\nendrsubmit;"
    )
    p = _builder(code_dir, log_dir).build()
    assert any(f.reason.value == "remote_execution" for f in p.flags)


def test_build_register_extractor(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    b = ProvenanceBuilder(code_dir, log_dir, estate="t")
    assert len(b._extractors) == 0
    b.register(DataStepExtractor())
    assert len(b._extractors) == 1


def test_build_stitches_multi_step_chain_through_work(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "MART_LOAD.sas").write_text(
        "data WORK.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
        "proc sql; create table MART.SALES_FACT as "
        "select s.AMOUNT as FINAL_AMT from WORK.STG s; quit;\n"
    )
    p = _builder(code_dir, log_dir).build()
    final = next(c for c in p.columns if c.name == "FINAL_AMT")
    hops = [h for h in p.lineage_chain if h.mart_column_id == final.id]
    assert hops
    # Chain reaches back through the DATA step to QTY/PRICE (order >= 2).
    assert max(h.chain_order for h in hops) >= 2


def test_chain_stops_at_a_persistent_table(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "MART_LOAD.sas").write_text(
        "data SALESODS.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
        "proc sql; create table MART.SALES_FACT as "
        "select s.AMOUNT as FINAL_AMT from SALESODS.STG s; quit;\n"
    )
    p = _builder(code_dir, log_dir).build()
    final = next(c for c in p.columns if c.name == "FINAL_AMT")
    hops = [h for h in p.lineage_chain if h.mart_column_id == final.id]
    assert {h.chain_order for h in hops} == {1}


def test_log_edges_of_one_job_never_reach_another_job(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    body = "data SALESODS.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
    (code_dir / "A.sas").write_text(body)
    (code_dir / "B.sas").write_text(body)
    (log_dir / "A.log").write_text(
        "MPRINT(M):   data SALESODS.STG;\n"
        "MPRINT(M):   set SALESODS.SRC;\n"
        "MPRINT(M):   AMOUNT = QTY * PRICE;\n"
        "MPRINT(M):   run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    job = {j.name: j.id for j in p.jobs}
    confirmed = {
        (h.job_id, tuple(sorted(e.value for e in h.confirmed_by)))
        for h in p.lineage_chain
    }
    assert {h.evidence.value for h in p.lineage_chain} == {"parsed_sql"}
    assert confirmed == {
        (job["A"], ("log_confirmed",)),
        (job["B"], ()),
    }
    assert len({h.id for h in p.lineage_chain}) == len(p.lineage_chain)


def test_extractor_edges_carry_parsed_sql_evidence(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "MART_LOAD.sas").write_text(
        "data SALESODS.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
        "proc sql; create table MART.SALES_FACT as "
        "select s.AMOUNT as FINAL_AMT from SALESODS.STG s; quit;\n"
    )
    p = _builder(code_dir, log_dir).build()
    assert p.lineage_chain
    assert all(h.evidence is not None for h in p.lineage_chain)
    assert {h.evidence.value for h in p.lineage_chain} == {"parsed_sql"}


def test_mprint_confirms_executed_edges(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text(
        "data SALESODS.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
    )
    (log_dir / "J.log").write_text(
        "MPRINT(LOADER):   data SALESODS.STG;\n"
        "MPRINT(LOADER):   set SALESODS.SRC;\n"
        "MPRINT(LOADER):   AMOUNT = QTY * PRICE;\n"
        "MPRINT(LOADER):   run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    assert p.lineage_chain
    assert {h.evidence.value for h in p.lineage_chain} == {"parsed_sql"}
    assert all(
        {e.value for e in h.confirmed_by} == {"log_confirmed"}
        for h in p.lineage_chain
    )


def test_mprint_reveals_log_only_edges(tmp_path: Path):
    """Code hides the transform in a macro call; only the log shows it."""
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text("%load_sales(in=SRC, out=STG);\n")
    (log_dir / "J.log").write_text(
        "MPRINT(LOAD_SALES):   data SALESODS.STG;\n"
        "MPRINT(LOAD_SALES):   set SALESODS.SRC;\n"
        "MPRINT(LOAD_SALES):   AMOUNT = QTY * PRICE;\n"
        "MPRINT(LOAD_SALES):   run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    log_edges = [
        h for h in p.lineage_chain if h.evidence.value == "log_confirmed"
    ]
    assert log_edges, "log-only hops must be captured"


def test_code_only_edges_keep_static_evidence(tmp_path: Path):
    """Log lacks the DATA step: edge stays parsed_sql for the diff."""
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text(
        "data SALESODS.STG; set SALESODS.SRC; AMOUNT = QTY * PRICE; run;\n"
    )
    (log_dir / "J.log").write_text("MPRINT(OTHER):   options nosymbolgen;\n")
    p = _builder(code_dir, log_dir).build()
    assert {h.evidence.value for h in p.lineage_chain} == {"parsed_sql"}


def test_build_libname_inheritance(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text(
        "libname SALESODS DB2 database=PR01;\n"
        "data SALESODS.OUT; set SALESODS.SRC; X = A; run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    out = next(t for t in p.tables if t.name == "OUT")
    assert out.engine == "DB2"
    assert out.layer.value == "ODS"
    # Library pseudo-rows are dropped from the dataset list.
    assert not any(t.name == t.libref for t in p.tables)


def test_every_work_table_is_intermediate(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text(
        "data work.W54ABCDE;\n    set RAWLIB.ORDERS;\nrun;\n"
        "data work.KEEP_ME;\n    set work.W54ABCDE;\nrun;\n"
    )
    p = _builder(code_dir, log_dir).build()
    by_name = {t.name: t for t in p.tables}
    assert by_name["W54ABCDE"].is_intermediate is True
    assert by_name["KEEP_ME"].is_intermediate is True
    assert by_name["ORDERS"].is_intermediate is False


def test_flag_refs_are_typed_and_point_at_real_entities(tmp_path: Path):
    from sas_lineage.flag_refs import StepRef, parse_ref

    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "J.sas").write_text(
        "proc sort data=WORK.A out=WORK.B; by X; run;\n"
        "proc transpose data=WORK.A out=WORK.T; run;\n"
        "proc sql; create table WORK.C as select &m as v from WORK.A; quit;\n"
        + _DI
    )
    (log_dir / "J.log").write_text(
        "NOTE: PROCEDURE SORT used (Total process time):\n"
    )
    from sas_lineage.parser.extractors.proc_generic import (
        GenericProcExtractor,
    )

    b = _builder(code_dir, log_dir)
    b.register(GenericProcExtractor())
    p = b.build()
    job_id = p.jobs[0].id
    col_ids = {c.id for c in p.columns}
    parsed = [parse_ref(f.ref_id) for f in p.flags]
    assert {r.kind for r in parsed} >= {"step", "column", "job"}
    for r in parsed:
        if r.kind == "column":
            assert r.id in col_ids
        if r.kind == "job":
            assert r.id == job_id
        if r.kind == "step":
            assert r.step.job_id == job_id
            assert isinstance(r.step, StepRef) and r.step.position


def test_hash_lookup_table_outside_set_builds(tmp_path: Path):
    code_dir, log_dir = _make_estate(tmp_path)
    (code_dir / "LOOKUP.sas").write_text(
        "data STG.OUT;\n"
        "  set STG.SRC;\n"
        '  declare hash h(dataset:"REF.LOOKUP");\n'
        "  h.defineKey('K');\n"
        "  h.defineData('NAME');\n"
        "  h.defineDone();\n"
        "  rc = h.find();\n"
        "  LABEL = NAME;\n"
        "run;\n"
    )
    p = _builder(code_dir, log_dir).build()
    assert any(t.name == "LOOKUP" for t in p.tables)


def test_full_run_raises_each_finding_once_per_ref():
    bus = Path(__file__).parents[1] / "fixtures" / "bus"
    p = ProvenanceBuilder.with_default_extractors(
        bus / "jobs",
        bus / "logs",
        estate="bus",
        metadata_run=next((bus / "metadata_run").iterdir()),
    ).build()

    keys = [(f.ref_id, f.reason) for f in p.flags]
    assert len(keys) == len(set(keys))


_DI = (
    "/*****************************************\n"
    " * Step:   Test step    A5BUSCO1.BZ000001 *\n"
    " *****************************************/\n"
)


def _di(jobs: dict[str, str]) -> dict[str, str]:
    """The same programs as DI-generated jobs: a step banner makes the
    blocks the extractors', whose flag texts these tests pin."""
    return {name: code + _DI for name, code in jobs.items()}


def _estate_edges(
    code_dir: Path, log_dir: Path, jobs: dict[str, str]
) -> tuple[set[tuple[str, str]], list[str]]:
    """Every (source, target) column hop, upper case, and flag contexts."""
    from sas_lineage.parser.extractors.proc_sort import ProcSortExtractor

    for rel, code in jobs.items():
        (code_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        (code_dir / rel).write_text(code)
    b = _builder(code_dir, log_dir)
    b.register(ProcSortExtractor())
    p = b.build()
    tables = {t.id: t for t in p.tables}
    name = {
        c.id: f"{tables[c.table_id].libref}.{tables[c.table_id].name}"
        f".{c.name}".upper()
        for c in p.columns
    }
    edges = {
        (name[e.source_column_id], name[e.mart_column_id])
        for e in b.step_edges
    }
    return edges, [f.context for f in p.flags]


_SORT_T = "proc sort data = ODS.T out = work.S; by K; run;\n"


def test_reader_sorting_before_a_header_less_writer_sees_its_columns(
    tmp_path,
):
    """Lineage does not depend on which job's file name sorts first."""
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "A_READER.sas": _SORT_T,
            "Z_WRITER.sas": (
                "proc sql;\ncreate table ODS.T as select K, V from SRC.X;"
                "\nquit;\n"
            ),
        },
    )
    assert {("ODS.T.K", "WORK.S.K"), ("ODS.T.V", "WORK.S.V")} <= edges


def test_same_named_jobs_in_different_folders_are_both_extracted(tmp_path):
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "nightly/LOAD.sas": (
                "proc sql;\ncreate table ODS.A as select K from SRC.X;"
                "\nquit;\n"
            ),
            "weekly/LOAD.sas": (
                "proc sql;\ncreate table ODS.B as select K from SRC.X;"
                "\nquit;\n"
            ),
        },
    )
    assert {("SRC.X.K", "ODS.A.K"), ("SRC.X.K", "ODS.B.K")} <= edges


def test_columns_only_read_elsewhere_leave_the_sort_flagged(tmp_path):
    """A read site names some columns, not the table's whole output."""
    edges, flags = _estate_edges(
        *_make_estate(tmp_path),
        _di(
            {
                "A_READ.sas": (
                    "proc sql;\ncreate table WORK.Y as select K from ODS.T;"
                    "\nquit;\n"
                ),
                "B_SORT.sas": _SORT_T,
            },
        ),
    )
    assert not any(target.startswith("WORK.S.") for _, target in edges)
    assert "PROC SORT input T has no known columns" in flags


def test_a_job_sorting_the_table_it_rebuilt_uses_its_own_columns(tmp_path):
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "A_OLD.sas": (
                "proc sql;\ncreate table ODS.T as select A, B from SRC.X;"
                "\nquit;\n"
            ),
            "B_REBUILD.sas": (
                "data ODS.T; set SRC.Y; C = E; D = F; run;\n"
                "proc sort data = ODS.T out = work.S; by C; run;\n"
            ),
        },
    )
    assert not {("ODS.T.A", "WORK.S.A"), ("ODS.T.B", "WORK.S.B")} & edges


def test_a_lower_case_writer_serves_an_upper_case_reader(tmp_path):
    """The writer's DI banner names ``ods.T``; the reader says ODS.T."""
    banner = (
        "/*" + "=" * 74 + "*\n"
        " * Step:            Load" + " " * 34 + "A5TEST01.BZ000001 *\n"
        " * Source Table:    X - src.X" + " " * 29 + "A5TEST01.BG000001 *\n"
        " * Target Table:    T - ods.T" + " " * 29 + "A5TEST01.BG000002 *\n"
        " *" + "=" * 74 + "*/\n"
    )
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "A_READ.sas": _SORT_T,
            "Z_WRITE.sas": banner
            + "proc sql;\ncreate table ods.T as select K from src.X;"
            "\nquit;\n",
        },
    )
    assert ("ODS.T.K", "WORK.S.K") in edges


_CHAIN = {
    "make": ("proc sql;\ncreate table ODS.C as select X from SRC.Z;\nquit;\n"),
    "middle": "proc sort data = ODS.C out = ODS.B; by X; run;\n",
    "end": "proc sort data = ODS.B out = work.S; by X; run;\n",
}


def test_a_chain_of_sorts_reads_the_same_whatever_the_file_order(tmp_path):
    """Each reader learns its table once the writer before it has."""
    found = []
    for order, names in enumerate([("C", "B", "A"), ("A", "B", "C")]):
        jobs = {
            f"{name}_JOB.sas": _CHAIN[step]
            for name, step in zip(names, _CHAIN, strict=True)
        }
        (tmp_path / str(order)).mkdir()
        code_dir, log_dir = _make_estate(tmp_path / str(order))
        found.append(_estate_edges(code_dir, log_dir, jobs)[0])
    assert ("ODS.B.X", "WORK.S.X") in found[0]
    assert found[0] == found[1]


def test_a_read_before_the_job_rebuilds_the_table_gets_its_columns(
    tmp_path,
):
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "SNAPSHOT.sas": (
                "proc sort data = MART.T out = work.PREV; by K; run;\n"
                "proc sql;\ncreate table MART.T as select K, V from SRC.X;"
                "\nquit;\n"
            ),
        },
    )
    assert {("MART.T.K", "WORK.PREV.K"), ("MART.T.V", "WORK.PREV.V")} <= edges


def test_an_insert_column_list_does_not_shrink_the_table(tmp_path):
    edges, _ = _estate_edges(
        *_make_estate(tmp_path),
        {
            "LOAD.sas": (
                "proc sql;\ncreate table ODS.T as select K, V from SRC.X;"
                "\nquit;\n"
                "proc sql;\ninsert into ODS.T (K) select K from SRC.Y;"
                "\nquit;\n" + _SORT_T
            ),
        },
    )
    assert {("ODS.T.K", "WORK.S.K"), ("ODS.T.V", "WORK.S.V")} <= edges


def test_columns_known_only_from_an_insert_list_are_flagged(tmp_path):
    """An INSERT names the columns it fills, not the table's shape."""
    edges, flags = _estate_edges(
        *_make_estate(tmp_path),
        _di(
            {
                "A_SORT.sas": _SORT_T,
                "B_INSERT.sas": (
                    "proc sql;\ninsert into ODS.T (K) select K from SRC.Y;"
                    "\nquit;\n"
                ),
            },
        ),
    )
    assert ("ODS.T.K", "WORK.S.K") in edges
    assert "PROC SORT input T columns inferred from INSERT lists" in flags


def test_a_table_loader_insert_is_a_full_write_not_an_inferred_one():
    """DI's loader INSERT lists every column of its map: no flag."""
    bus = Path(__file__).parents[1] / "fixtures" / "bus"
    p = ProvenanceBuilder.with_default_extractors(
        bus / "jobs", bus / "logs", estate="bus"
    ).build()
    assert not [f.context for f in p.flags if "INSERT lists" in f.context]
