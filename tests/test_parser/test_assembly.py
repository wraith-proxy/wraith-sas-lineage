"""The add rules of an Assembly, through its public interface."""

from sas_lineage.flag_refs import column_ref, job_ref
from sas_lineage.models import (
    Column,
    Flag,
    FlagReason,
    Layer,
    LineageChain,
    StepType,
    Table,
)
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.table_identity import LibrefScope


def _assembly() -> Assembly:
    return Assembly(LibrefScope(), {})


def _table(name: str) -> Table:
    return Table("t", name, "LIB", "BASE", "", Layer.RAW, False)


def _column(ident: str, data_type: str = "") -> Column:
    return Column(ident, "t", ident, Layer.RAW, data_type, True)


def _hop(target: str) -> LineageChain:
    return LineageChain("", target, "src", 1, "j", "s", StepType.DATA, "")


def _flag(ref: str) -> Flag:
    return Flag(ref, FlagReason.DUPLICATE_JOB_STEM, "", "")


def test_add_table_keeps_the_first_mint() -> None:
    assembly = _assembly()
    first = assembly.add_table(_table("FIRST"))
    assert assembly.add_table(_table("SECOND")) is first
    assert assembly.tables["t"] is first


def test_keep_column_keeps_the_first_and_takes_what_the_next_saw() -> None:
    assembly = _assembly()
    first = assembly.keep_column(_column("c"))
    later = _column("c")
    later.family = {"stem": "c"}
    assert assembly.keep_column(later) is first
    assert assembly.columns["c"].family == {"stem": "c"}


def test_drop_columns_takes_their_hops_and_flags() -> None:
    assembly = _assembly()
    for ident in ("a", "b"):
        assembly.add_column(_column(ident))
        assembly.add_hops([_hop(ident)])
        assembly.add_flag(_flag(column_ref(ident)))
    assembly.drop_columns({"a"})
    assert list(assembly.columns) == ["b"]
    assert [h.mart_column_id for h in assembly.hops] == ["b"]
    assert [f.ref_id for f in assembly.flags] == [column_ref("b")]


def test_rollback_restores_hops_and_flags_but_not_dropped_hops() -> None:
    assembly = _assembly()
    assembly.add_hops([_hop("a"), _hop("b")])
    assembly.add_flag(_flag(job_ref("before")))
    mark = assembly.mark()
    assembly.replace_hops([_hop("stitched")])
    assembly.add_flags([_flag(job_ref("after"))])
    assembly.rollback(mark, [_hop("a")])
    assert [h.mart_column_id for h in assembly.hops] == ["b"]
    assert [f.ref_id for f in assembly.flags] == [job_ref("before")]
