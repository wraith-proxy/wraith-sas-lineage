"""Step types and reasons on a hop, through `sas-parse` (#248)."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.openlineage.column_lineage import build_facets
from sas_lineage.parser.cli import main
from tests.test_parser.test_metadata_run import _RUN

LIB = 'libname mart "/m"; libname src "/s";\n'


def _hops(parsed: dict) -> dict[tuple[str, str], tuple]:
    """(target column, source column) -> step type, step name, reason."""
    cols = {c["id"]: c for c in parsed["columns"]}
    tabs = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}

    def named(ident: str) -> str:
        col = cols[ident]
        return f"{tabs[col['table_id']]}.{col['name']}".lower()

    return {
        (named(h["mart_column_id"]), named(h["source_column_id"])): (
            h["step_type"],
            h["step_name"],
            h["unmappable_reason"],
        )
        for h in parsed["lineage_chain"]
    }


def test_code_run_by_rsubmit_is_told_from_local_code(parse_jobs):
    code = (
        "rsubmit;\n"
        "data mart.a; set src.t; keep x; run;\n"
        "proc sql; create table mart.b as select x from src.t; quit;\n"
        "endrsubmit;\n"
        "data mart.c; set src.t; keep x; run;\n"
    )

    hops = _hops(parse_jobs({"j": LIB + code}))

    remote_data = hops["mart.a.x", "src.t.x"]
    assert remote_data[0] == "RSUBMIT"
    assert re.fullmatch(r"rsubmit_\d\.data_\d", remote_data[1])
    remote_sql = hops["mart.b.x", "src.t.x"]
    assert remote_sql[0] == "RSUBMIT"
    assert re.fullmatch(r"rsubmit_\d\.SQL_\d", remote_sql[1])
    assert hops["mart.c.x", "src.t.x"][0] == "DATA"


def test_a_step_in_rsubmit_made_by_a_macro_still_says_which(parse_jobs):
    code = (
        "%macro m(); data mart.a; set src.t; keep x; run; %mend;\n"
        "rsubmit;\n%m();\nendrsubmit;\n"
    )

    hops = _hops(parse_jobs({"j": LIB + code}))

    kind, name, _ = hops["mart.a.x", "src.t.x"]
    assert kind == "RSUBMIT"
    assert re.fullmatch(r"rsubmit_\d\.data", name)


def test_a_hop_from_a_column_of_more_than_one_table_says_so(parse_jobs):
    code = (
        "data work.a; set raw.a0; p = n; run;\n"
        "data mart.t; merge work.a raw.r; by id; c = p; run;\n"
    )

    parsed = parse_jobs({"j": code})

    hops = _hops(parsed)
    assert hops["mart.t.c", "work.a.p"][2] == "multi_source"
    assert hops["mart.t.c", "raw.a0.n"][2] is None
    # a candidate hop is still a hop: OpenLineage keeps it
    facets = build_facets(parsed, "ns", "producer")
    fields = [f["fields"] for by in facets.values() for f in by.values()]
    assert any("c" in map(str.lower, f) for f in fields)


def test_a_step_that_is_proc_format_gives_its_declared_hops_its_type(
    tmp_path,
):
    """A DI step of the invented run, its stored code swapped for a PROC
    FORMAT that writes the step's table."""
    plain = _metadata_hops(tmp_path / "plain", None)
    swapped = _metadata_hops(
        tmp_path / "swapped",
        "proc format cntlout=&amp;_OUTPUT.; run;",
    )

    assert plain.keys() == swapped.keys()
    changed = {k for k in plain if plain[k] != swapped[k]}
    assert changed
    assert {swapped[k][0] for k in changed} == {"PROC_FORMAT"}


def _metadata_hops(folder: Path, code: str | None) -> dict:
    run = folder / "runs" / _RUN.name
    shutil.copytree(_RUN, run)
    if code is not None:
        for xml in run.glob("*_req*.xml"):
            text = re.sub(
                r'(TransformRole="User Written"(?:(?!</ClassifierMap>).)*?'
                r'<SourceCode>\s*<TextStore\b[^>]*?StoredText=")[^"]*(")',
                lambda m: m[1] + code + m[2],
                xml.read_text(),
                flags=re.S,
            )
            xml.write_text(text)
    out = folder / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--metadata-run",
            str(run),
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(folder / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return _hops(json.loads(out.read_text()))


def test_a_copy_taken_from_an_unread_step_in_rsubmit_is_remote_too(
    parse_jobs,
):
    code = (
        "rsubmit;\n"
        "data mart.a; set src.t(keep=x); array n{*} _numeric_; run;\n"
        "endrsubmit;\n"
    )

    hops = _hops(parse_jobs({"j": LIB + code}))

    kind, name, _ = hops["mart.a.x", "src.t.x"]
    assert kind == "RSUBMIT"
    assert re.fullmatch(r"rsubmit_\d\.data_\d", name)


def test_a_hop_has_no_field_that_nothing_fills(parse_jobs):
    parsed = parse_jobs({"j": LIB + "data mart.a; set src.t; keep x; run;"})

    (hop,) = parsed["lineage_chain"]
    schema = Path(__file__).parents[2] / "schema"
    text = "".join(f.read_text() for f in schema.iterdir() if f.is_file())
    for name in ("data_type_at_step", "nullable_at_step"):
        assert name not in hop
        assert name not in text
