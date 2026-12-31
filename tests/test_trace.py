"""The trail of a column, walked over what sas-parse writes. Each trail is
worked out from the SAS by hand."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.trace import Tracer

LIBS = (
    "libname raw '/r';\nlibname ods '/o';\n"
    "libname stg '/s';\nlibname mart '/m';\n"
)


class Walked:
    """A trail with names in place of ids."""

    def __init__(self, doc: dict, column: str, job: str | None) -> None:
        tables = {
            t["id"]: f"{t['libref']}.{t['name']}".upper()
            for t in doc["tables"]
        }
        names = {
            c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
            for c in doc["columns"]
        }
        ids = {name: ident for ident, name in names.items()}
        jobs = {j["name"]: j["id"] for j in doc["jobs"]}
        trail = Tracer(doc).trail(ids[column], jobs.get(job))
        self.hops = [
            (h.distance, names[h.source_column_id], names[h.target_column_id])
            for h in trail.hops
        ]
        self.gaps = [
            (g.distance, names[g.gap["column_id"]], g.gap["reason"])
            for g in trail.gaps
        ]
        self.by_table = [
            (t.distance, tables[t.source_table_id], tables[t.target_table_id])
            for t in trail.table_hops
        ]
        self.sources = [names[c] for c in trail.source_column_ids]
        self.source_tables = [tables[t] for t in trail.source_table_ids]
        self.made = [names[c] for c in trail.generated_column_ids]
        self.end_unknown = trail.end_unknown
        self.complete = trail.complete
        self.percent = trail.percent


@pytest.fixture
def walk(tmp_path):
    def run(jobs: dict[str, str], column: str, job=None) -> Walked:
        for name, text in jobs.items():
            (tmp_path / f"{name}.sas").write_text(LIBS + text)
        out = tmp_path / "p.json"
        args = ["--code-dir", str(tmp_path), "--estate", "test"]
        args += ["--output", str(out), "--report", str(tmp_path / "r.json")]
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output
        return Walked(json.loads(out.read_text()), column, job)

    return run


LOAD = (
    "data work.t; set raw.a(keep=x); y = x + 1; run;\n"
    "data ods.b; set work.t(keep=y); run;\n"
)
SHAPE = "data mart.c; set ods.b(keep=y); z = y * 2; now = today(); run;\n"


def test_the_hops_come_back_in_order_through_every_job(walk):
    trail = walk({"LOAD": LOAD, "SHAPE": SHAPE}, "MART.C.Z")
    assert trail.hops == [
        (1, "ODS.B.Y", "MART.C.Z"),
        (2, "WORK.T.Y", "ODS.B.Y"),
        (3, "RAW.A.X", "WORK.T.Y"),
    ]
    assert trail.sources == ["RAW.A.X"]
    assert trail.gaps == [] and trail.by_table == []
    assert trail.complete and trail.percent == 100


def test_a_column_made_in_the_job_ends_there(walk):
    trail = walk({"LOAD": LOAD, "SHAPE": SHAPE}, "MART.C.NOW")
    assert trail.hops == [] and trail.sources == []
    assert trail.made == ["MART.C.NOW"]
    assert trail.complete and trail.percent == 100


def test_past_a_gap_the_trail_goes_on_by_table(walk):
    jobs = {
        "LOAD": LOAD,
        "MACRO": "%mystery(in=ods.b, out=stg.m);\n",
        "SHAPE": "data mart.c; set stg.m(keep=y); run;\n",
    }
    trail = walk(jobs, "MART.C.Y")
    assert trail.hops == [(1, "STG.M.Y", "MART.C.Y")]
    assert trail.gaps == [(2, "STG.M.Y", "macro_not_supplied")]
    # the Gap itself leads to ODS.B; from there on it is table by table
    assert trail.by_table == [
        (3, "WORK.T", "ODS.B"),
        (4, "RAW.A", "WORK.T"),
    ]
    assert trail.sources == [] and trail.source_tables == ["RAW.A"]
    assert not trail.end_unknown and not trail.complete
    # one hop found of four: the Gap and the two hops past it are missed
    assert trail.percent == 25


def test_a_gap_that_names_no_table_leaves_the_end_unknown(walk):
    jobs = {
        "MACRO": "data stg.m; set raw.a(keep=y); run;\n"
        "%mystery(table=stg.m);\n",
        "SHAPE": "data mart.c; set stg.m(keep=y); run;\n",
    }
    trail = walk(jobs, "MART.C.Y")
    assert trail.gaps == [(2, "STG.M.Y", "macro_not_supplied")]
    # what is known is still shown
    assert trail.sources == ["RAW.A.Y"]
    assert trail.end_unknown and not trail.complete
    assert trail.percent is None


def test_an_unknown_end_further_back_is_still_unknown(walk):
    jobs = {
        "FIRST": "%mystery(table=ods.b);\n",
        "MACRO": "%mystery(in=ods.b, out=stg.m);\n",
        "SHAPE": "data mart.c; set stg.m(keep=y); run;\n",
    }
    trail = walk(jobs, "MART.C.Y")
    assert trail.end_unknown and trail.percent is None


def test_a_table_that_reads_itself_ends(walk):
    jobs = {
        "J": "proc sql; create table work.k as\n"
        "  select d.sk, a.x from raw.a a left join mart.d d on a.x = d.x;\n"
        "quit;\n"
        "data mart.d; set work.k(keep=sk x); run;\n"
    }
    key = walk(jobs, "MART.D.SK")
    assert key.hops == [
        (1, "WORK.K.SK", "MART.D.SK"),
        (2, "MART.D.SK", "WORK.K.SK"),
    ]
    assert key.sources == ["MART.D.SK"]
    assert key.complete
    assert walk(jobs, "MART.D.X").sources == ["RAW.A.X"]


def test_two_tables_that_feed_each_other_past_a_gap_end(walk):
    jobs = {
        "A": "%one(in=stg.q, out=stg.p);\n",
        "B": "%two(in=stg.p, out=stg.q);\n",
        "C": "data mart.c; set stg.p(keep=y); run;\n",
    }
    trail = walk(jobs, "MART.C.Y")
    # a ring with no way in: where it starts is not known
    assert trail.end_unknown and trail.source_tables == []


def test_a_source_column_is_its_own_source(walk):
    trail = walk({"LOAD": LOAD}, "RAW.A.X")
    assert trail.sources == ["RAW.A.X"] and trail.hops == []
    assert trail.complete


def test_one_jobs_part_of_a_trail_ends_at_the_first_permanent_table(walk):
    trail = walk({"LOAD": LOAD, "SHAPE": SHAPE}, "MART.C.Z", job="SHAPE")
    assert trail.hops == [(1, "ODS.B.Y", "MART.C.Z")]
    assert trail.sources == ["ODS.B.Y"]
