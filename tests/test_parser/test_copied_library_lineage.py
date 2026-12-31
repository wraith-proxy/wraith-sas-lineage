"""A job that copies a whole library, and another that reads a table of the
copy: the trail does not end at that table as if it were a source."""

import pytest

from sas_lineage.flag_refs import StepRef
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.step_writes import di_writes
from tests.test_parser.test_user_program_lineage import parse

NAMES = "libname raw '/r'; libname stg '/s'; libname mart '/m';\n"
REPORT = "data mart.out; set stg.fare(keep=route price); run;\n"


def gapped(p: dict) -> set[str]:
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    named = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in p["columns"]
    }
    return {named[g["column_id"]] for g in p["gaps"] if g["column_id"]}


@pytest.mark.parametrize(
    "copy",
    [
        "proc copy in=raw out=stg; run;\n",
        "proc datasets lib=raw nolist; copy out=stg; run; quit;\n",
        "proc copy in=raw out=stg; exclude trip; run;\n",
    ],
)
def test_a_reader_of_a_copied_library_has_a_gap(tmp_path, copy):
    p = parse(tmp_path, {"a.sas": NAMES + copy, "b.sas": NAMES + REPORT})

    assert {"stg.fare.route", "stg.fare.price"} <= gapped(p)


def test_a_table_the_copy_leaves_out_has_no_gap(tmp_path):
    copy = "proc copy in=raw out=stg; exclude fare; run;\n"
    p = parse(tmp_path, {"a.sas": NAMES + copy, "b.sas": NAMES + REPORT})

    assert not gapped(p)


WORK_ONLY = "data work.q; set raw.trip(keep=id); run;\n"


@pytest.mark.parametrize(
    "copy",
    [
        WORK_ONLY + "proc copy in=work out=stg; run;\n",
        WORK_ONLY
        + "proc datasets lib=work nolist; copy out=stg; run; quit;\n",
        "proc copy in=raw out=stg memtype=view; run;\n",
        "proc datasets lib=raw nolist;\n"
        "  copy out=stg memtype=view; run; quit;\n",
    ],
)
def test_no_gap_where_what_is_copied_is_known(tmp_path, copy):
    p = parse(tmp_path, {"a.sas": NAMES + copy, "b.sas": NAMES + REPORT})

    assert not gapped(p)


def test_work_filled_by_code_not_seen_is_not_known(tmp_path):
    copy = "%load_fares;\nproc copy in=work out=stg; run;\n"
    p = parse(tmp_path, {"a.sas": NAMES + copy, "b.sas": NAMES + REPORT})

    assert {"stg.fare.route", "stg.fare.price"} <= gapped(p)


def test_a_copy_of_work_writes_only_the_tables_of_work(tmp_path):
    """`stg.old`, written before by the job, is not in WORK."""
    resolver, step = LogResolver(None), StepRef("job", "a", None)
    earlier = [
        resolver.mint.table("STG", "OLD"),
        resolver.mint.table("WORK", "Q"),
    ]

    placed, tables, _ = di_writes(
        "proc copy in=work out=stg; run;",
        ExtractResult(),
        resolver,
        step,
        "COPY_1",
        earlier=earlier,
    )

    written = {t.id: f"{t.libref}.{t.name}" for t in tables}
    assert [written[w.table_id] for w, _ in placed] == ["STG.Q"]
