"""Acceptance: the fixture estate through the CLIs, scored against its key.

One run (sas-parse with code, logs, metadata run and the analyst's mapping
spec, then sas-openlineage) and every dimension of the answer key must
score 100%: job reads and writes, job-level column pairs (generated columns
included), flow dependencies and triggers, and the mapping-doc drift.
"""

import importlib.util
import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage import ids
from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from tests import bus_misses

_FIXTURES = Path(__file__).parent / "fixtures"

# The key names a file by its logical name; the parser resolves the path
# the job reads (generate.py FILES, with &RUN_DATE. as the logs resolve it).
_FILE_PATHS = {
    "bus": {
        "FILE:STOPS": "/landing/bus/naptan/naptan_stops_20261212.csv",
        "FILE:OPERATORS": "/landing/bus/reference/noc_operators.csv",
    },
}

_DRIFT_KIND = {
    "renamed source": "renamed source",
    "different rule": "different rule",
    "missing from doc": "parser_only",
    "planned, not built": "excel_only",
}

# The spec's estate shape: jobs per layer.
_LAYER_JOBS = {"RAW": 7, "STG": 6, "ODS": 5, "MART": 26}


@pytest.fixture(scope="module")
def estate() -> dict:
    home = _FIXTURES / "bus"
    return {
        "name": "bus",
        "home": home,
        "key": json.loads((home / "expected_lineage.json").read_text()),
        "run": next((home / "metadata_run").iterdir()),
        "files": _FILE_PATHS["bus"],
    }


def _path(ref: str, files: dict[str, str]) -> str:
    """A key table or column ref, with a FILE: name as its resolved path."""
    for name, path in files.items():
        if ref == name or ref.startswith(name + "."):
            return "FILE." + path + ref[len(name) :]
    return ref


@pytest.fixture(scope="module")
def run(estate, tmp_path_factory) -> dict:
    home, name = estate["home"], estate["name"]
    out = tmp_path_factory.mktemp(f"acceptance-{name}")
    parsed = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(home / "jobs"),
            "--log-dir",
            str(home / "logs"),
            "--metadata-run",
            str(estate["run"]),
            "--excel",
            str(home / f"{name}_mapping_spec.xlsx"),
            "--estate",
            name,
            "--output",
            str(out / "p.json"),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert parsed.exit_code == 0, parsed.output
    emitted = CliRunner().invoke(
        sas_openlineage,
        ["--input", str(out / "p.json"), "--output", str(out / "ol.json")],
    )
    assert emitted.exit_code == 0, emitted.output
    parsed_doc = json.loads((out / "p.json").read_text())
    return {
        "events": {
            e["job"]["name"]: e
            for e in json.loads((out / "ol.json").read_text())
        },
        "reconciliation": parsed_doc["reconciliation"],
        "parsed": parsed_doc,
    }


def test_estate_has_the_specs_jobs_per_layer(estate):
    layers = [name.split("_")[0] for name in estate["key"]["jobs"]]
    assert {layer: layers.count(layer) for layer in layers} == _LAYER_JOBS


def test_every_job_is_emitted(estate, run):
    assert sorted(run["events"]) == sorted(estate["key"]["jobs"])


def test_reads_and_writes_per_job(estate, run):
    wrong = {}
    for name, job in estate["key"]["jobs"].items():
        event = run["events"][name]
        found = {
            "reads": {d["name"] for d in event["inputs"]},
            "writes": {d["name"] for d in event["outputs"]},
        }
        expected = {
            side: {_path(t, estate["files"]) for t in job[side]}
            for side in ("reads", "writes")
        }
        missed = {
            "reads": bus_misses.reads(name),
            "writes": bus_misses.writes(name),
        }
        for s in expected:
            if diff := bus_misses.compare(found[s], expected[s], missed[s]):
                wrong[name, s] = diff
    assert wrong == {}


def _column_pairs(event) -> set[tuple[str, str]]:
    pairs = set()
    for out in event["outputs"]:
        fields = out["facets"].get("columnLineage", {}).get("fields", {})
        for column, body in fields.items():
            for src in body["inputFields"]:
                pairs.add(
                    (
                        f"{out['name']}.{column}",
                        f"{src['name']}.{src['field']}",
                    )
                )
    return pairs


def _output_columns(event) -> set[str]:
    return {
        f"{out['name']}.{column}"
        for out in event["outputs"]
        for column in out["facets"]["wraith_dataset"]["fields"]
    }


def test_job_level_column_pairs(estate, run):
    wrong = {}
    for name, job in estate["key"]["jobs"].items():
        expected = {
            (c["to"], _path(src, estate["files"]))
            for c in job["columns"]
            for src in c["from"]
        }
        found = _column_pairs(run["events"][name])
        missed = bus_misses.hops(name, metadata=True)
        if diff := bus_misses.compare(found, expected, missed):
            wrong[name] = diff
    assert wrong == {}


def test_generated_columns_are_written_columns_with_no_source(estate, run):
    wrong = {}
    for name, job in estate["key"]["jobs"].items():
        expected = {c["to"] for c in job["columns"]}
        found = _output_columns(run["events"][name])
        missed = bus_misses.columns(name) | bus_misses.no_field(name)
        if diff := bus_misses.compare(found, expected, missed):
            wrong[name] = diff
    assert wrong == {}


def test_a_trail_that_ends_in_the_code_is_generated_and_no_gap(estate, run):
    """Exactly the key's columns with no source are marked as made by their
    job: dates from the clock, keys, counters, the SCD2 housekeeping."""
    marked = {
        f"{out['name']}.{column}"
        for event in run["events"].values()
        for out in event["outputs"]
        for column, body in out["facets"]["wraith_dataset"]["fields"].items()
        if body.get("generated")
    }
    expected = {
        c["to"]
        for job in estate["key"]["jobs"].values()
        for c in job["columns"]
        # No source and a Gap the key calls right: not made by the job.
        if not c["from"]
        and c["to"] not in {g["to"] for g in job.get("gaps", ())}
    }
    missed = bus_misses.columns() & expected
    assert bus_misses.compare(marked, expected, missed) == {}


def test_the_only_gaps_are_the_hops_with_no_code(run):
    """`%agency_label` is not supplied, but the log shows what it ran.
    MART_DIM_DAY_TYPE has no job file: its log shows its load."""
    parsed = run["parsed"]
    names = {c["id"]: c["name"] for c in parsed["columns"]}
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    found = {
        (tables[g["table_id"]], names.get(g["column_id"]), g["reason"])
        for g in parsed["gaps"]
    }
    expected = {
        # The key's `gaps`: SAS cannot tell these from the code.
        ("MART.LINE_OPERATOR_KEYS", "LINE_KEY", "dynamic_column_name"),
        ("MART.STOP_AREAS", "HOME_AREA", "step_not_read"),
        ("MART.PICKED_STOPS", "ATCO_CODE", "step_not_read"),
    } | set(bus_misses.GAPS_NOT_IN_KEY)
    missed = set(bus_misses.GAPS_NOT_SHOWN)
    assert bus_misses.compare(found, expected, missed) == {}


def _predecessors(triggers: list[dict]) -> list[str]:
    return sorted(
        name
        for t in triggers
        for name in re.findall(r"done\((\w+)\)", t["raw_text"])
    )


def test_flow_dependencies_and_triggers(estate, run):
    key = estate["key"]
    wrong = {}
    for name, job in key["jobs"].items():
        # A hand-written program is in no flow.
        if "trigger" not in job:
            continue
        facet = run["events"][name]["job"]["facets"]["wraith_job"]
        found = (
            facet["flow"],
            _predecessors(facet["triggers"]),
            [(t["type"], t["raw_text"]) for t in facet["triggers"]],
        )
        expected = (
            key["flow"]["name"],
            sorted(key["flow"]["dependencies"][name]),
            [(job["trigger"]["type"], job["trigger"]["text"])],
        )
        if found != expected:
            wrong[name] = {"found": found, "expected": expected}
    assert wrong == {}


def test_mapping_doc_drift_is_exactly_the_keys_four(estate, run):
    key = estate["key"]
    rec = run["reconciliation"]
    found = set()
    for entry in rec["mismatches"]:
        for wb in entry["workbooks"]:
            found.add((entry["target"], wb["kind"]))
    for bucket in ("parser_only", "excel_only"):
        found |= {(e["target"], bucket) for e in rec[bucket]}
    expected = {
        (d["target"], _DRIFT_KIND[d["kind"]]) for d in key["mapping_doc_drift"]
    }
    assert len(key["mapping_doc_drift"]) == 4
    expected |= bus_misses.unreconciled(key["jobs"], metadata=True)
    assert found == expected


def test_metadata_only_run_resolves_every_libref(estate, tmp_path):
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        sas_parse,
        [
            "--metadata-run",
            str(estate["run"]),
            "--estate",
            estate["name"],
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    flags = json.loads(out.read_text())["flags"]
    assert [f for f in flags if f["reason"] == "unresolved_libref"] == []


def _user_written_jobs(home: Path) -> list[str]:
    return sorted(
        sas.stem
        for sas in (home / "jobs").glob("*.sas")
        if re.search(r"Transform:\s+User Written", sas.read_text())
    )


def _flagged_jobs(parsed: dict, reason: str) -> set[str]:
    """Names of the jobs whose hops carry a flag of this reason."""
    names = {j["id"]: j["name"] for j in parsed["jobs"]}
    job_of_hop = {
        e["hop_id"]: names[e["job_id"]] for e in parsed["lineage_chain"]
    }
    return {
        job_of_hop[f["ref_id"].removeprefix("edge:")]
        for f in parsed["flags"]
        if f["reason"] == reason
    }


def test_user_written_steps_agree_with_their_own_code(estate, run):
    """A User Written step is described by its mapping macros, its metadata
    FeatureMaps and its code; all three spell each column alike, so a full
    run raises no step disagreement on it."""
    jobs = set(_user_written_jobs(estate["home"]))
    found = bus_misses.flagged(run["parsed"])
    assert {f for f in found if f[0] in jobs} == {
        f for f in bus_misses.METADATA_FLAGS if f[0] in jobs
    }


def _bus_generator():
    path = _FIXTURES / "bus" / "generate.py"
    spec = importlib.util.spec_from_file_location("bus_generate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _declarations(sas: str) -> dict[str, str | None]:
    """Each `_OUTPUT1_colN` the job declares: its `_exp`, if any."""
    names = dict(re.findall(r"%let _OUTPUT1_col(\d+)_name = (\w+);", sas))
    exps = dict(
        re.findall(
            r"^%let _OUTPUT1_col(\d+)_exp = %nrquote\((.*)\);$", sas, re.M
        )
    )
    return {name: exps.get(n) for n, name in names.items()}


def test_user_written_declarations_spell_columns_as_the_code_does(estate):
    """Each `_OUTPUT1_colN_exp` is its column's own code assignment (or,
    for a column the code passes through, its name), and a column the
    code assigns is declared. The parser compares the texts only where a
    declared and a coded edge share a source, so the rendered jobs are
    held to it directly."""
    gen = _bus_generator()
    wrong = {}
    for name in _user_written_jobs(estate["home"]):
        sas = (estate["home"] / "jobs" / f"{name}.sas").read_text()
        code = sas.split("Start of User Written Code")[1].split(
            "End of User Written Code"
        )[0]
        said = gen.assignments(code)
        for col in gen.undeclared(code, set(_declarations(sas))):
            wrong[f"{name}.{col}"] = "assigned, not declared"
        for col, exp in _declarations(sas).items():
            if exp is None:
                if col in said:
                    wrong[f"{name}.{col}"] = None
            elif gen._squash(exp) not in said.get(col, {gen._squash(col)}):
                wrong[f"{name}.{col}"] = exp
    assert wrong == {}


def _split_node(node: str) -> tuple[str, str, str]:
    """A key node (`LIB.TABLE.COL` or `~JOB:work.TABLE.COL`) as parts."""
    lib, table, col = node.split(":")[-1].split(".")
    return lib, table, col


def _user_written_sources(home: Path, name: str, key: dict, parsed: dict):
    """Each User Written output column's sources: as the key has them and
    as the parser's hops do (a hop is keyed by job, target and source)."""
    sas = (home / "jobs" / f"{name}.sas").read_text()
    out_tables = set(
        re.findall(r"Target Table:\s+User Written - work\.(\w+)", sas)
    )
    want: dict[str, set[str]] = {}
    for e in key["jobs"][name]["steps"]:
        lib, table, col = _split_node(e["to"])
        if lib == "work" and table in out_tables:
            want.setdefault(e["to"], set()).update(e["from"])
    where = {}
    table_of = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]
    }
    for c in parsed["columns"]:
        where[c["id"]] = f"{table_of[c['table_id']]}.{c['name']}"
    job = ids.job_id(name)
    targets = {
        ids.column_id(
            ids.table_id(*_split_node(to)[:2], job), _split_node(to)[2]
        ): to
        for to in want
    }
    got: dict[str, set[str]] = {to: set() for to in want}
    for e in parsed["lineage_chain"]:
        if e["job_id"] != job:
            continue
        for target, to in targets.items():
            hop = ids.hop_id(job, target, e["source_column_id"])
            if hop == e["hop_id"]:
                src = where[e["source_column_id"]]
                # A work table is the job's own: the key names it so.
                own = src.startswith("work.")
                got[to].add(f"{to.split(':')[0]}:{src}" if own else src)
    return want, got


def test_code_alone_carries_user_written_column_lineage(tmp_path):
    """The `_OUTPUT1_colN_*` macros alone give a User Written job's lineage.

    No metadata run: its FeatureMaps would fill any column the macros drop.
    """
    home = _FIXTURES / "bus"
    key = json.loads((home / "expected_lineage.json").read_text())
    jobs = _user_written_jobs(home)
    assert jobs == ["MART_DIM_DATE", "MART_OPERATOR_AREAS", "ODS_JOURNEY"]
    parsed = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(home / "jobs"),
            "--log-dir",
            str(home / "logs"),
            "--estate",
            "bus",
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert parsed.exit_code == 0, parsed.output
    emitted = CliRunner().invoke(
        sas_openlineage,
        [
            "--input",
            str(tmp_path / "p.json"),
            "--output",
            str(tmp_path / "ol.json"),
        ],
    )
    assert emitted.exit_code == 0, emitted.output
    events = {
        e["job"]["name"]: e
        for e in json.loads((tmp_path / "ol.json").read_text())
    }
    wrong = {}
    parsed_doc = json.loads((tmp_path / "p.json").read_text())
    for name in jobs:
        expected = {
            (c["to"], src)
            for c in key["jobs"][name]["columns"]
            for src in c["from"]
        }
        found = _column_pairs(events[name])
        if found != expected:
            wrong[name] = {
                "missing": sorted(expected - found),
                "extra": sorted(found - expected),
            }
        want, got = _user_written_sources(home, name, key, parsed_doc)
        for to in want:
            if got[to] != want[to]:
                wrong[to] = {
                    "missing": sorted(want[to] - got[to]),
                    "extra": sorted(got[to] - want[to]),
                }
    assert wrong == {}


def test_same_work_name_in_two_jobs_is_two_tables(run):
    parsed = run["parsed"]
    names: dict[str, list[str]] = {}
    for t in parsed["tables"]:
        names.setdefault(t["name"].lower(), []).append(t["id"])
    shared = [ids for n, ids in names.items() if n == "etls_new"]
    assert shared and len(shared[0]) >= 2
    assert len(set(shared[0])) == len(shared[0])
    column_ids = [c["id"] for c in parsed["columns"]]
    assert len(set(column_ids)) == len(column_ids)


def _column(node: str, job: str) -> str:
    for name, path in _FILE_PATHS["bus"].items():
        if node.startswith(name + "."):
            table = ids.table_id("FILE", path)
            return ids.column_id(table, node[len(name) + 1 :])
    lib, table, col = _split_node(node)
    return ids.column_id(ids.table_id(lib, table, job), col)


_STATEMENT_SHAPE = ("job_id", "text", "location", "query_aliases")

# The one step the estate runs that no stored code holds, read off lines
# 94 to 97 of its job's log.
_LOG_STEP = (
    "data STG.ROUTES;\nset RAW.ROUTES (keep = AGENCY_ID);\n"
    "LINE_NAME = AGENCY_ID;\nrun;"
)
# The Table Loader of the job with no .sas file, which only its log shows.
_LOADER = (
    "proc append base = MART.DIM_DAY_TYPE\n"
    "            data = &etls_lastTable (keep = DAY_TYPE IS_WEEKEND)\n"
    "            force;\nrun;"
)


def _statement_shape(statement: dict) -> dict:
    shape = {k: statement[k] for k in _STATEMENT_SHAPE}
    shape["query_aliases"] = sorted(
        shape["query_aliases"], key=lambda a: a["alias"]
    )
    return shape


def _expected_statements(home: Path, key: dict) -> dict[str, dict]:
    """Each key Statement as the lines of its .sas file, and the hops of
    the step it belongs to, under every writer position a hop id may have.
    """
    found = {}
    for name, job in key["jobs"].items():
        jid = ids.job_id(name)
        stored = job["file"] is None
        lines = [] if stored else (home / job["file"]).read_text().splitlines()
        for n, st in enumerate(job["statements"]):
            # An included file has its own path and lines.
            path, text = job["file"], lines
            if "path" in st:
                path = f"jobs/{st['path']}"
                text = (home / path).read_text().splitlines()
            hops = {
                ids.hop_id(jid, _column(e["to"], jid), _column(f, jid), w)
                for e in job["steps"]
                if e["step"] == st["step"]
                and st["table"] in (None, ".".join(_split_node(e["to"])[:2]))
                for f in e["from"]
                for w in (None, 0, 1, 2, 3)
            }
            found[f"{name}:{n}:{st['step']}"] = {
                "job_id": jid,
                "text": (
                    st["stored_code"]
                    if stored
                    else "\n".join(
                        text[st["start_line"] - 1 : st["end_line"]]
                    ).strip()
                ),
                "location": {
                    "kind": "metadata",
                    "metadata_object_id": st["metadata_object_id"],
                    "start_line": st["start_line"],
                    "end_line": st["end_line"],
                }
                if stored
                else {
                    "kind": "file",
                    "path": Path(path).relative_to("jobs").as_posix(),
                    "start_line": st["start_line"],
                    "end_line": st["end_line"],
                },
                "query_aliases": [
                    {
                        "alias": alias,
                        "table_id": ids.table_id(*table.split("."), job=jid),
                        "resolves_to": sorted(
                            ids.table_id(*real.split("."))
                            for real in st["resolves_to"].get(alias, [])
                        ),
                    }
                    for alias, table in sorted(st["query_aliases"].items())
                ],
                "hops": hops,
            }
        if stored:
            (log,) = (home / "logs").glob(f"{name}_*.log")
            found[f"{name}:load"] = {
                "job_id": jid,
                "text": _LOADER,
                "location": {
                    "kind": "log",
                    "path": log.name,
                    "start_line": 350,
                    "end_line": 353,
                },
                "query_aliases": [],
                "hops": {
                    ids.hop_id(jid, _column(e["to"], jid), _column(f, jid), w)
                    for e in job["steps"]
                    if e["step"] not in {s["step"] for s in job["statements"]}
                    for f in e["from"]
                    for w in (None, 0, 1, 2, 3)
                },
            }
        if job.get("log_only"):
            (log,) = (home / "logs").glob(f"{name}_*.log")
            found[f"{name}:log"] = {
                "job_id": jid,
                "text": _LOG_STEP,
                "location": {
                    "kind": "log",
                    "path": log.name,
                    "start_line": 94,
                    "end_line": 97,
                },
                "query_aliases": [],
                "hops": {
                    ids.hop_id(
                        jid,
                        _column(c["to"], jid),
                        _column(c["from"], jid),
                        w,
                    )
                    for c in job["log_only"]
                    for w in (None, 0, 1, 2, 3)
                },
            }
    return found


def test_hops_carry_their_statement(estate, run):
    """The key's Statements are lines of the deployed file, or of the log
    for the step only it shows; each hop of the step they belong to links
    to its Statement, and no other hop links to one."""
    parsed = run["parsed"]
    by_id = {s["id"]: s for s in parsed["statements"]}
    expected = _expected_statements(
        estate["home"], bus_misses.adjusted(estate["key"])
    )
    owner = {h: k for k, e in expected.items() for h in e["hops"]}
    wrong, seen = {}, set()
    for row in parsed["lineage_chain"]:
        key = owner.get(row["hop_id"])
        found = by_id.get(row["statement_id"])
        if key is None:
            if row["statement_id"] is not None:
                wrong[row["hop_id"]] = "unexpected statement"
            continue
        seen.add(key)
        want = expected[key]
        got = found and _statement_shape(found)
        if got != _statement_shape(want):
            wrong[row["hop_id"]] = {"got": got, "want": key}
    assert wrong == {}
    assert seen == set(expected)


def test_parsed_statements_are_exactly_the_keys(estate, run):
    expected = _expected_statements(
        estate["home"], bus_misses.adjusted(estate["key"])
    )
    want = sorted(
        json.dumps(_statement_shape(e), sort_keys=True)
        for e in expected.values()
    )
    linked = {h["statement_id"] for h in run["parsed"]["lineage_chain"]}
    got = sorted(
        json.dumps(_statement_shape(s), sort_keys=True)
        for s in run["parsed"]["statements"]
        if s["id"] in linked
    )
    assert got == want
    # and those of the hand-written steps that feed no hop
    assert sorted(
        (s["location"]["path"], s["location"]["start_line"])
        for s in run["parsed"]["statements"]
        if s["id"] not in linked
    ) == [
        ("MART_ADHOC_NAMES.sas", 9),
        ("MART_DIM_DATE.sas", 183),
        ("ODS_JOURNEY.sas", 349),
        ("ODS_JOURNEY.sas", 353),
    ]
    stated = [s["id"] for s in run["parsed"]["statements"]]
    assert len(set(stated)) == len(stated)


def test_the_job_without_a_sas_file_has_a_metadata_statement(estate, run):
    (name,) = [
        n for n, j in estate["key"]["jobs"].items() if j["file"] is None
    ]
    jid = ids.job_id(name)
    (found,) = [
        s
        for s in run["parsed"]["statements"]
        if s["job_id"] == jid and s["location"]["kind"] == "metadata"
    ]
    (key,) = estate["key"]["jobs"][name]["statements"]
    assert found["text"] == key["stored_code"]
    assert found["location"] == {
        "kind": "metadata",
        "metadata_object_id": key["metadata_object_id"],
        "start_line": 1,
        "end_line": key["stored_code"].count("\n") + 1,
    }


def test_temporary_table_flags_follow_the_key(estate, run):
    """Several writers of a WORK column and the literal-only WORK tables
    (generators with no real input) are flagged; the key's several-writer
    job is the one the flag lands in."""
    parsed = run["parsed"]
    reasons = [f["reason"] for f in parsed["flags"]]
    jid = ids.job_id("MART_DIM_OPERATOR")
    flagged = {
        f["ref_id"].removeprefix("column:")
        for f in parsed["flags"]
        if f["reason"] == "multi_writer_temp_column"
    }
    assert flagged
    jobs = {
        r["job_id"]
        for r in parsed["lineage_chain"]
        if r["source_column_id"] in flagged or r["mart_column_id"] in flagged
    }
    assert jobs == {jid}
    assert reasons.count("literal_only_temp_table") == 6
    assert "unreached_temp_table" not in reasons


def _hop_names(parsed: dict, row: dict) -> tuple[str, str]:
    table = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    column = {c["id"]: c for c in parsed["columns"]}

    def name(col_id: str) -> str:
        col = column[col_id]
        return f"{table[col['table_id']]}.{col['name']}"

    return name(row["mart_column_id"]), name(row["source_column_id"])


def test_no_hop_lacks_a_statement(estate, run):
    """A job with no .sas file takes its stored code from metadata and the
    rest from the source its log shows; the key's log-only hops take theirs
    from the log and reach OpenLineage."""
    parsed = run["parsed"]
    expected = {
        (name, c["to"], c["from"])
        for name, job in estate["key"]["jobs"].items()
        for c in job.get("log_only", [])
    }
    assert expected
    bare = {
        (j["name"], *_hop_names(parsed, row))
        for row in parsed["lineage_chain"]
        if row["statement_id"] is None
        for j in parsed["jobs"]
        if j["id"] == row["job_id"]
    }
    assert bus_misses.compare(bare, set(bus_misses.NO_STATEMENT)) == {}
    flagged = [
        f for f in parsed["flags"] if f["reason"] == "log_only_provenance"
    ]
    assert len(flagged) == len(expected) == 2
    emitted = {
        (name, to, src)
        for name, event in run["events"].items()
        for to, src in _column_pairs(event)
    }
    assert expected <= emitted
    reasons = {
        t["noStatementReason"]
        for event in run["events"].values()
        for out in event["outputs"]
        for body in out["facets"]
        .get("columnLineage", {})
        .get("fields", {})
        .values()
        for src in body["inputFields"]
        for t in src["transformations"]
        if "noStatementReason" in t
    }
    assert reasons == {"no_code"}
