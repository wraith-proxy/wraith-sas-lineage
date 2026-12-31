import json
import subprocess
import sys
from pathlib import Path

import pytest

from sas_lineage.models import FlagReason, LineageChain, StepType
from sas_lineage.openlineage.column_lineage import build_facets
from sas_lineage.parser.edge_merge import stitch_chains
from sas_lineage.trace import Tracer

TICKET = """
data work.a; set raw.in1(keep=v); v = v + 1; run;
data work.b; set work.a; v = v * 2; run;
data work.a; set work.b; v = v - 3; run;
data mart.out; set work.a; run;
"""


def run(command: str, args: list) -> subprocess.CompletedProcess:
    return subprocess.run(
        [str(Path(sys.executable).parent / command), *map(str, args)],
        capture_output=True,
        text=True,
    )


def parse_more(tmp_path: Path, code: str) -> dict:
    """Parse `code` as one job beside any already in the folder."""
    (tmp_path / "code").mkdir(exist_ok=True)
    (tmp_path / "code" / "job.sas").write_text(code)
    out = tmp_path / "out.json"
    args = ["--code-dir", tmp_path / "code", "--output", out]
    run(
        "sas-parse", [*args, "--report", tmp_path / "report"]
    ).check_returncode()
    return json.loads(out.read_text())


def parse(tmp_path: Path, code: str) -> dict:
    (tmp_path / "code").mkdir()
    return parse_more(tmp_path, code)


def column(doc: dict, name: str) -> str:
    table = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    return next(
        c["id"]
        for c in doc["columns"]
        if f"{table[c['table_id']]}.{c['name']}".lower() == name
    )


def trail(doc: dict, name: str = "mart.out.v") -> list[tuple[int, str]]:
    """(distance, expression) of each hop, nearest the column first."""
    found = Tracer(doc).trail(column(doc, name))
    return [(h.distance, h.row["transformation_logic"]) for h in found.hops]


def events(doc: dict, name: str = "mart.out") -> list[tuple[str, list]]:
    """(source, expressions of one path, source first), from the events."""
    facets = build_facets(doc, "ns", "p")
    return sorted(
        (i["name"].lower(), [h["logic"] for h in t["hopStatements"]])
        for datasets in facets.values()
        for dataset, facet in datasets.items()
        if dataset.lower() == name
        for field in facet["fields"].values()
        for i in field["inputFields"]
        for t in i["transformations"]
    )


def test_a_table_written_again_keeps_every_hop(tmp_path):
    doc = parse(tmp_path, TICKET)
    assert trail(doc) == [
        (1, "v"),
        (2, "v = v - 3;"),
        (3, "v = v * 2;"),
        (4, "v = v + 1;"),
    ]
    assert events(doc) == [
        ("raw.in1", ["v = v + 1;", "v = v * 2;", "v = v - 3;", "v"])
    ]


def test_a_step_that_rewrites_its_own_table(tmp_path):
    doc = parse(
        tmp_path,
        """
data work.a; set raw.jan(keep=v); v = v * 1; run;
data work.a; set work.a; v = v + 1; run;
data work.a; set work.a; v = v + 1; run;
data work.a; set work.a; run;
data mart.out; set work.a; run;
""",
    )
    assert events(doc) == [
        ("raw.jan", ["v = v * 1;", "v = v + 1;", "v = v + 1;", "v"])
    ]
    assert [d for d, _ in trail(doc)] == [1, 2, 3, 4]


def test_a_permanent_table_that_rewrites_itself(tmp_path):
    doc = parse(
        tmp_path,
        """
data mart.out; set raw.jan(keep=v); v = v + 1; run;
data mart.out; set mart.out; v = v * 2; run;
""",
    )
    assert trail(doc) == [(1, "v = v * 2;"), (2, "v = v + 1;")]
    assert events(doc) == [("raw.jan", ["v = v + 1;", "v = v * 2;"])]


def test_a_reused_name_gives_no_false_source(tmp_path):
    doc = parse(
        tmp_path,
        """
data work.temp; set raw.jan(keep=v); v = v * 1; run;
data mart.x; set work.temp; run;
data work.temp; set raw.feb(keep=v); v = v * 2; run;
data mart.out; set work.temp; run;
""",
    )
    assert events(doc, "mart.x") == [("raw.jan", ["v = v * 1;", "v"])]
    assert events(doc) == [("raw.feb", ["v = v * 2;", "v"])]
    assert trail(doc, "mart.x.v") == [(1, "v"), (2, "v = v * 1;")]


def test_a_macro_reusing_tables_gives_a_hop_per_call(tmp_path):
    doc = parse(
        tmp_path,
        """
%macro one(m, k);
data work.a; set raw.&m(keep=v); v = v * &k; run;
data work.b; set work.a; v = v - &k; run;
data work.a; set work.b; run;
proc append base=work.all data=work.a; run;
%mend;
%one(jan, 1)
%one(feb, 2)
%one(mar, 3)
data mart.out; set work.all; run;
""",
    )
    assert events(doc) == [
        (f"raw.{m}", [f"v = v * {k};", f"v = v - {k};", "v", "v", "v"])
        for m, k in (("feb", 2), ("jan", 1), ("mar", 3))
    ]
    assert {text for _, text in trail(doc)} == {
        "v",
        *(f"v = v {op} {k};" for op in "*-" for k in (1, 2, 3)),
    }


def test_append_keeps_earlier_writes(tmp_path):
    doc = parse(
        tmp_path,
        """
data work.a; set raw.jan(keep=v); v = v * 1; run;
data work.b; set raw.feb(keep=v); v = v * 2; run;
proc append base=work.a data=work.b; run;
data mart.out; set work.a; run;
""",
    )
    assert [source for source, _ in events(doc)] == ["raw.feb", "raw.jan"]


def test_two_jobs_with_one_work_name_do_not_cross(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "other.sas").write_text(
        "data work.a; set raw.feb(keep=v); v = v * 2; run;\n"
        "data mart.two; set work.a; run;\n"
    )
    doc = parse_more(
        tmp_path,
        "data work.a; set raw.jan(keep=v); v = v * 1; run;\n"
        "data mart.out; set work.a; run;\n",
    )
    assert events(doc) == [("raw.jan", ["v = v * 1;", "v"])]
    assert events(doc, "mart.two") == [("raw.feb", ["v = v * 2;", "v"])]


def hop(hop_id: str, target: str, source: str, step: str) -> LineageChain:
    return LineageChain(
        id="",
        mart_column_id=target,
        source_column_id=source,
        chain_order=1,
        job_id="job_1",
        step_name=step,
        step_type=StepType.DATA,
        transformation_logic=f"from {source}",
        hop_id=hop_id,
    )


@pytest.mark.parametrize(
    "edges, flagged",
    [
        # Which of two writes of `a` the last step reads is not told.
        (
            [
                hop("h1", "a", "raw", "one"),
                hop("h2", "a", "old", "two"),
                hop("h3", "out", "a", "three"),
            ],
            {"h3"},
        ),
        # Writes that feed each other.
        (
            [
                hop("h1", "a", "b", "one"),
                hop("h2", "b", "a", "two"),
                hop("h3", "out", "a", "three"),
            ],
            {"h1", "h2"},
        ),
    ],
)
def test_an_order_that_cannot_be_told_is_flagged(edges, flagged):
    chains, flags = stitch_chains(edges, {"a", "b"})
    assert {c.hop_id for c in chains} == {e.hop_id for e in edges}
    named = {
        f.ref_id.removeprefix("edge:")
        for f in flags
        if f.reason == FlagReason.WRITE_ORDER_UNKNOWN
    }
    assert named and named <= flagged


def test_one_output_of_a_step_does_not_hide_a_source(tmp_path):
    doc = parse(
        tmp_path,
        """
data work.a; set raw.in1(keep=k v); run;
data work.a(keep=k) work.b; set work.a; run;
data mart.outb; set work.b; run;
""",
    )
    assert events(doc, "mart.outb") == [
        ("raw.in1", ["k", "k", "k"]),
        ("raw.in1", ["v", "v", "v"]),
    ]
    assert trail(doc, "mart.outb.v") == [(1, "v"), (2, "v"), (3, "v")]


def test_one_output_of_a_step_does_not_read_another(tmp_path):
    doc = parse(
        tmp_path,
        """
data work.a; set raw.in1(keep=v); run;
data work.a mart.x; set work.a; v = v * 2; run;
""",
    )
    assert events(doc, "mart.x") == [("raw.in1", ["v", "v = v * 2;"])]
    assert trail(doc, "mart.x.v") == [(1, "v = v * 2;"), (2, "v")]


def test_a_later_write_is_no_source_of_an_earlier_read(tmp_path):
    doc = parse(
        tmp_path,
        """
data mart.t; set raw.in1(keep=v); run;
data mart.x; set mart.t; run;
data mart.t; set mart.t; v = v + 1; run;
""",
    )
    assert trail(doc, "mart.x.v") == [(1, "v"), (2, "v")]
    assert events(doc, "mart.x") == [("mart.t", ["v"])]
    assert events(doc, "mart.t") == [("raw.in1", ["v", "v = v + 1;"])]


def test_a_permanent_scratch_table_made_again(tmp_path):
    doc = parse(
        tmp_path,
        """
data mart.tmp; set raw.jan(keep=v); run;
data mart.x; set mart.tmp; run;
data mart.tmp; set raw.feb(keep=v); run;
data mart.y; set mart.tmp; run;
""",
    )
    found = Tracer(doc).trail(column(doc, "mart.x.v"))
    assert found.source_column_ids == [column(doc, "raw.jan.v")]


@pytest.mark.parametrize(
    "before",
    [
        "proc append base=mart.hist data=work.n; run;",
        "data mart.hist; set mart.hist(keep=v); run;\n"
        "proc append base=mart.hist data=work.n; run;",
        "proc append base=mart.hist data=work.n; run;\n"
        "proc sql; update mart.hist set v = v * 2 where v > 0; quit;",
    ],
)
def test_a_table_only_added_to_keeps_what_other_jobs_load(tmp_path, before):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "load.sas").write_text(
        "data mart.hist; set raw.old(keep=v); run;\n"
    )
    doc = parse_more(
        tmp_path,
        f"data work.n; set raw.new(keep=v); run;\n{before}\n"
        "data mart.out; set mart.hist; run;\n",
    )
    found = Tracer(doc).trail(column(doc, "mart.out.v"))
    assert set(found.source_column_ids) == {
        column(doc, "raw.old.v"),
        column(doc, "raw.new.v"),
    }


@pytest.mark.parametrize(
    "where, itself", [(" where v > 0", True), ("", False)]
)
def test_update_is_a_source_of_itself_only_with_a_where(
    tmp_path, where, itself
):
    doc = parse(
        tmp_path,
        "proc sql;\n  create table mart.t as select v, w from raw.r;\n"
        f"  update mart.t set v = w{where};\nquit;\n",
    )
    v = column(doc, "mart.t.v")
    assert itself == any(
        h["source_column_id"] == v and h["mart_column_id"] == v
        for h in doc["lineage_chain"]
    )


@pytest.mark.parametrize("command", ["sas-openlineage", "sas-map"])
def test_an_older_provenance_file_is_refused(tmp_path, command):
    doc = parse(tmp_path, TICKET)
    for row in doc["lineage_chain"]:
        del row["fed_by"]
    old = tmp_path / "old.json"
    old.write_text(json.dumps(doc))
    args = {
        "sas-openlineage": ["--input", old, "--output", tmp_path / "e.json"],
        "sas-map": [
            "--provenance",
            old,
            "--db",
            tmp_path / "db",
            "--contracts-dir",
            tmp_path / "contracts",
            "--gaps",
            tmp_path / "gaps.json",
            "--diff",
            tmp_path / "diff.json",
        ],
    }[command]
    done = run(command, args)
    assert done.returncode != 0
    assert "it may be from an older sas-parse" in done.stderr
    assert "Traceback" not in done.stderr


@pytest.mark.parametrize(
    "step",
    [
        "merge mart.t work.n; by k;",
        "merge mart.t(in=a) work.n; by k; if a;",
        "merge work.n mart.t; by k;",
        "merge mart.t work.n(rename=(z=v)); by k;",
    ],
)
def test_a_merge_into_its_own_table_keeps_what_it_held(tmp_path, step):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "load.sas").write_text(
        "data mart.t; set raw.in1(keep=k v); run;\n"
    )
    new = "z" if "rename" in step else "v"
    doc = parse_more(
        tmp_path,
        f"data work.n; set raw.in2(keep=k {new}); run;\n"
        f"data mart.t; {step} run;\n"
        "data mart.x; set mart.t; run;\n",
    )
    found = Tracer(doc).trail(column(doc, "mart.x.v"))
    assert set(found.source_column_ids) == {
        column(doc, "raw.in1.v"),
        column(doc, f"raw.in2.{new}"),
    }


@pytest.mark.parametrize(
    "step",
    [
        "proc sql; create table mart.t as select a.k, b.v"
        " from mart.t a, work.n b where a.k = b.k; quit;",
        "data mart.t; set mart.t(rename=(w=q)); v = q; run;",
    ],
)
def test_a_table_made_again_from_itself_drops_what_it_held(tmp_path, step):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "load.sas").write_text(
        "data mart.t; set raw.in1(keep=k v w); run;\n"
    )
    doc = parse_more(
        tmp_path,
        "data work.n; set raw.in2(keep=k v); run;\n"
        f"{step}\n"
        "data mart.x; set mart.t; run;\n",
    )
    found = Tracer(doc).trail(column(doc, "mart.x.v"))
    assert column(doc, "raw.in1.v") not in found.source_column_ids


@pytest.mark.parametrize("value", ["1", "w"])
def test_an_assignment_in_its_own_table_replaces_the_column(tmp_path, value):
    doc = parse(
        tmp_path,
        "data work.t; set raw.in1(keep=v w); run;\n"
        f"data work.t; set work.t; v = {value}; run;\n"
        "data mart.x; set work.t; run;\n",
    )
    found = Tracer(doc).trail(column(doc, "mart.x.v"))
    assert column(doc, "raw.in1.v") not in found.source_column_ids
