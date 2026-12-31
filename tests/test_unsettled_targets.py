"""A table written under a name that never settles has its own row and Gap,
so its columns are not missed with nothing to say so. Invented programs."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main as dbt
from sas_lineage.openlineage.cli import main as openlineage
from sas_lineage.parser.cli import main
from sas_lineage.schema_mapper.cli import main as sas_map

COUNT = (
    "proc sql noprint; select count(*) into :n trimmed from r.rules; quit;\n"
)


def run(tmp_path, code, **more_jobs):
    (tmp_path / "code").mkdir()
    for job, text in {"job": code, **more_jobs}.items():
        (tmp_path / "code" / f"{job}.sas").write_text(text)
    out = tmp_path / "p.json"
    args = ["--code-dir", str(tmp_path / "code"), "--output", str(out)]
    args += ["--report", str(tmp_path / "r.json")]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    found = json.loads(out.read_text())
    assert not [f for f in found["flags"] if "invariant" in json.dumps(f)]
    return found


def table(found, name):
    (ident,) = [
        t["id"]
        for t in found["tables"]
        if f"{t['libref']}.{t['name']}".lower() == name
    ]
    return ident


def gaps(found, name):
    ident = table(found, name)
    return [g for g in found["gaps"] if g["table_id"] == ident]


def assert_target(found, name, *said):
    """A row with no columns or hops, and one table-level Gap."""
    ident = table(found, name)
    assert not [c for c in found["columns"] if c["table_id"] == ident]
    assert ident not in json.dumps(found["lineage_chain"])
    (gap,) = gaps(found, name)
    assert gap["column_id"] is None
    for each in said:
        assert each in gap["context"].lower()


@pytest.mark.parametrize(
    ("code", "name", "said"),
    [
        (
            COUNT + "%macro m; %do k = 1 %to &n;\n"
            "data work.shop&k; set r.a; run;\n%end; %mend; %m\n",
            "work.shop*",
            ("&k",),
        ),
        ("data work.visit_&area; set r.a; run;", "work.visit_*", ("&area",)),
        ("DATA Work.Visit_&AREA; SET r.a; RUN;", "work.visit_*", ("&area",)),
        (
            "proc sql; create table work.sum_&area as\n"
            "select id from r.a; quit;",
            "work.sum_*",
            ("&area",),
        ),
        (
            "%macro m(to=&area); data out.t_&to(keep=a rename=(a=b));\n"
            "set r.a r.b; by id; run; %mend; %m()",
            "out.t_*",
            ("&area",),
        ),
        (
            "proc sql noprint; select region into :area from r.rules; quit;\n"
            "data work.visit_&area; set r.a; run;",
            "work.visit_*",
            ("&area",),
        ),
        (
            "%macro m; %if &x = 1 %then %do;\n"
            "data work.visit_&area; set r.a; run; %end; %mend; %m",
            "work.visit_*",
            ("&area",),
        ),
    ],
)
def test_the_written_table_has_a_row_and_a_gap(tmp_path, code, name, said):
    assert_target(run(tmp_path, code), name, *said)


@pytest.mark.parametrize(
    "code",
    [
        "%let area = north; data work.visit_&area; set r.a; run;",
        "%macro m(area=north); data work.visit_&area; set r.a; run; %mend; %m",
        "/* data work.visit_&area; */ %put 'data work.visit_&area;';\n"
        "data work.visit_north; set r.a; run;",
    ],
)
def test_a_name_that_settles_makes_no_pattern_row(tmp_path, code):
    found = run(tmp_path, code)
    assert not [t for t in found["tables"] if "*" in t["name"]]


@pytest.mark.parametrize("name", ["&out", "work.&out", "&lib..&out"])
def test_a_name_with_no_known_part_is_only_listed(tmp_path, name):
    found = run(tmp_path, f"data {name}; set r.a; run;")
    assert not [t for t in found["tables"] if "*" in t["name"]]
    report = json.loads((tmp_path / "r.json").read_text())
    assert len(report["unread_unsettled_writes"]) == 1


def test_the_row_takes_no_read_and_a_settled_table_is_its_own(tmp_path):
    found = run(
        tmp_path,
        "data work.shop&k; set r.a; run;\n"
        "data work.shop1; set r.b; x = a; run;\n"
        "data work.out; set work.shop1; y = x; run;\n"
        "data work.two; set work.shop2; z = c; run;\n",
    )
    assert_target(found, "work.shop*")
    source = table(found, "r.a")
    assert not any(
        source in g["source_table_ids"] for g in gaps(found, "work.shop1")
    )
    assert any(
        source in g["source_table_ids"] for g in gaps(found, "work.shop2")
    )
    row = table(found, "work.shop*")
    assert not [g for g in found["gaps"] if row in g["source_table_ids"]]


def test_a_later_write_that_reads_it_has_its_own_gap(tmp_path):
    found = run(
        tmp_path,
        "data work.visit_&area; set r.a; run;\n"
        "data out.final; set work.visit_&area; run;\n",
    )
    assert_target(found, "work.visit_*")
    assert gaps(found, "out.final")


def test_columns_named_from_an_unknown_value_leave_a_gap(tmp_path):
    found = run(
        tmp_path,
        COUNT + "%macro pay; data work.out; set r.a;\n"
        "%do i = 1 %to &n; pay&i = base&i * 2; %end; run; %mend; %pay\n"
        "data out.final; set work.out; run;\n",
    )
    (gap,) = gaps(found, "work.out")
    assert gap["reason"] == "step_not_read" and "&n" in gap["context"]
    assert gaps(found, "out.final")
    assert not found["lineage_chain"]


def test_each_job_that_writes_a_shared_name_has_its_own_gap(tmp_path):
    found = run(
        tmp_path,
        "data out.sum_&area; set r.a; b = a; run;",
        other="data out.sum_&zone; set r.b; c = a; run;",
    )
    jobs = {j["id"]: j["name"] for j in found["jobs"]}
    said = {jobs[g["job_id"]]: g for g in gaps(found, "out.sum_*")}
    assert len(gaps(found, "out.sum_*")) == 2
    for job, ref, read in (("job", "&area", "r.a"), ("other", "&zone", "r.b")):
        assert ref in said[job]["context"]
        assert said[job]["source_table_ids"] == [table(found, read)]


def test_writes_that_share_a_row_are_all_told(tmp_path):
    found = run(
        tmp_path,
        "data out.sum_&area; set r.a; run;\n"
        "data out.sum_&zone; set r.b; run;\n",
    )
    (gap,) = gaps(found, "out.sum_*")
    for each in ("lines 1, 2", "&area", "&zone"):
        assert each in gap["context"].lower()


def test_the_row_is_cased_and_classed_as_any_other(tmp_path):
    found = run(
        tmp_path,
        "data work.visit_&area; set r.a; run;\n"
        "data work.real; set r.a; run;\n",
    )
    rows = {(t["libref"], t["name"]): t for t in found["tables"]}
    assert rows["WORK", "REAL"]["is_intermediate"]
    assert rows["WORK", "VISIT_*"]["is_intermediate"]


def test_no_contract_is_written_for_a_pattern_row(tmp_path):
    run(
        tmp_path,
        "data out.sum_&area; set r.a; b = a; run;\n"
        "data &lib..tot_&area; set r.a; run;\n"
        "data work.v_&area; set r.a; run;\n"
        "data out.real; set r.a; z = a; run;\n",
    )
    out = tmp_path / "contracts"
    args = ["--provenance", str(tmp_path / "p.json")]
    args += ["--contracts-dir", str(out), "--db", str(tmp_path / "l.db")]
    args += ["--gaps", str(tmp_path / "g.json")]
    args += ["--diff", str(tmp_path / "d.json")]
    result = CliRunner().invoke(sas_map, args)
    assert result.exit_code == 0, result.output
    written = [p.name for p in out.rglob("*.yml")]
    assert any("REAL" in n for n in written)
    assert not [n for n in written if "*" in n]


def test_neither_export_claims_the_pattern_row(tmp_path):
    run(
        tmp_path,
        "data work.visit_&area; set r.a; x = a; run;\n"
        "data out.sum_&area; set r.a; y = a; run;\n"
        "data out.real; set r.a; z = a; run;\n",
    )
    doc, ol = str(tmp_path / "p.json"), tmp_path / "ol"
    code, out = str(tmp_path / "code"), str(tmp_path / "dbt")
    for command, args in (
        (openlineage, ["--input", doc, "--output", str(ol)]),
        (dbt, ["--code-dir", code, "--output", out]),
    ):
        result = CliRunner().invoke(command, args)
        assert result.exit_code == 0, result.output
    models = [p.stem for p in (tmp_path / "dbt").rglob("*.sql")]
    assert any("real" in m for m in models)
    assert not [m for m in models if "visit" in m or "sum_" in m]
    datasets = [
        d["name"].lower()
        for p in ol.rglob("*.json")
        for e in _events(json.loads(p.read_text()))
        for d in e.get("inputs", []) + e.get("outputs", [])
    ]
    assert any("real" in d for d in datasets)
    assert not [d for d in datasets if "*" in d]


def _events(document):
    if isinstance(document, list):
        return document
    return document.get("events", [document])
