"""Where the bus tests differ from the answer key, all in one place.

First what the tool does not find on the bus estate, then what the answer
key does not list. The tests hold both exactly: a difference that is not
listed fails, and so does a listed miss that the tool now finds.
"""

import copy

_RUNNING = "MART.LINE_RUNNING"
_KEYS = "MART.LINE_OPERATOR_KEYS"
_PICKED = "MART.PICKED_STOPS"

# --- what the tool misses -------------------------------------------------

# (job, to, from, also missed with a metadata run)
HOPS = [
    # `%bus_env`, not supplied, stands between `%let KEY_COL` (line 135 of
    # the job) and its use (line 257), so it may change the value: the Gap
    # on LINE_KEY is right, and no hop is guessed.
    (
        "MART_OPERATOR_SETS",
        f"{_KEYS}.LINE_KEY",
        "ODS.LINE.LINE_NUMBER",
        False,
    ),
]

# (job, table read)
READS: list = []

# (job, table written): the step is not read, so nothing is written.
WRITES = [("MART_ADHOC_NAMES", _PICKED)]

# (job, written column the tool does not list)
COLUMNS: list = []
# (job, column) listed with its Gap and no hop, so OpenLineage has no field
# for it.
NO_FIELD = [("MART_ADHOC_NAMES", f"{_PICKED}.ATCO_CODE")]

# (table, column, reason) of a Gap, with every input.
GAPS_NOT_SHOWN: list = []
GAPS_NOT_IN_KEY = [
    (_PICKED, None, "step_not_read"),
    # MODIFY is taken to copy every column of its transaction.
    (_RUNNING, None, "no_source_found"),
]

# (job, first line) of a key Statement the tool does not give.
STATEMENTS = [("MART_ADHOC_NAMES", 9)]

# (job, to, from) of a hop that has no Statement with a metadata run.
NO_STATEMENT = []

# --- what the answer key does not list ------------------------------------

# A temporary table of a hand program or of an included file: the key's
# step-level edges go straight from the table it is made from.
# job: (work table, made from, columns, step name, file, first, last line)
WORK_TABLES = {
    "MART_ADHOC_COUNTS": (
        "work.daily",
        "MART.LINE_PUNCTUALITY_DAILY",
        "CALENDAR_DT DAY_TYPE LINE_NUMBER JOURNEY_COUNT VEHICLE_COUNT",
        "Step 1",
        "MART_ADHOC_COUNTS.sas",
        3,
        7,
    ),
    "MART_ADHOC_LOOKUP": (
        "work.line_nocs",
        "ODS.LINE",
        "NOC_CODE LINE_NUMBER",
        "globals_0",
        "includes/line_nocs.inc",
        3,
        6,
    ),
    "MART_OPERATOR_SETS": (
        "work.line_nocs",
        "ODS.LINE",
        "NOC_CODE LINE_NUMBER",
        "SQL_0",
        "includes/line_nocs.inc",
        3,
        6,
    ),
}

# The step reads the work table and, beside it, the one it is made from.
READS_BOTH = {"MART_ADHOC_LOOKUP"}

# The metadata does not know `work.line_nocs`, so it maps LINE_KEY straight
# from ODS.LINE. The code's path says the same of NOC_CODE, not of
# LINE_NUMBER: that hop no line of code holds, so it has a Gap.
NO_STATEMENT += [
    ("MART_OPERATOR_SETS", f"{_KEYS}.LINE_KEY", "ODS.LINE.LINE_NUMBER")
]
GAPS_NOT_IN_KEY += [(_KEYS, "LINE_KEY", "no_statement")]


# The key lists no query aliases for a hand program.
# (job, first line): {alias: table}
ALIASES = {
    ("MART_ADHOC_NAMES", 27): {"tr": "ODS.TRIP"},
    ("MART_NAME_REFRESH", 201): {"op": "ODS.OPERATOR"},
}

# `step_disagreement`: the metadata maps the column with no expression (or
# with `&AREA_FROM`) and the code computes it. (job, column)
CODE_FLAGS = {("MART_OPERATOR_AREAS", "MART.OPERATOR_AREAS.AREA_LABEL")}
METADATA_FLAGS = CODE_FLAGS | {
    ("MART_JOURNEY_BOARD", "MART.OPERATOR_SEEN.OPERATOR_NAME"),
    ("MART_LINE_LOAD_PROFILE", f"{_RUNNING}.RUN_TOTAL"),
    *(
        ("MART_LINE_LOAD_PROFILE", f"MART.LINE_LOAD_PROFILE.{c}")
        for c in "COUNT1 COUNT2 COUNT3 LOAD_TOTAL LEG_TOTAL LINE_CODE".split()
    ),
}


# --- the helpers the tests use --------------------------------------------


def hops(job: str | None = None, *, metadata: bool = False) -> set:
    """(to, from) pairs the tool misses, of one job or of all."""
    return {
        (to, source)
        for j, to, source, both in HOPS
        if job in (None, j) and (both or not metadata)
    }


def step_hops(job: str) -> set:
    """`hops` at step level, where a source may be a work table."""
    missed = hops(job)
    if job in WORK_TABLES:
        work, made_from = (t.upper() for t in WORK_TABLES[job][:2])
        missed = {
            (to, s.replace(f"{made_from}.", f"{work}.")) for to, s in missed
        }
    return missed


def writes(job: str) -> set[str]:
    return {table for j, table in WRITES if j == job}


def reads(job: str) -> set[str]:
    return {table for j, table in READS if j == job}


def tables(jobs: dict) -> set[str]:
    """Tables no job is found to read or write, of the key's `jobs`."""
    used = {
        t
        for name, job in jobs.items()
        for t in job["reads"] + job["writes"]
        if t not in reads(name)
    }
    return {table for _, table in READS} - used


def unreconciled(jobs: dict, *, metadata: bool = False) -> set:
    """(target, kind) a true workbook reports because of the missed hops."""
    missed = hops(metadata=metadata)
    sources = {
        (c["to"], s)
        for job in jobs.values()
        for c in job["columns"]
        for s in c["from"]
    }
    return {
        (
            to,
            "different rule"
            if sources - missed & {p for p in sources if p[0] == to}
            else "excel_only",
        )
        for to, _ in missed
    }


def no_field(job: str) -> set[str]:
    return {column for j, column in NO_FIELD if j == job}


def columns(job: str | None = None) -> set[str]:
    return {column for j, column in COLUMNS if job in (None, j)}


def compare(found: set, expected: set, missed: set = frozenset()) -> dict:
    """{} when `found` is `expected` without exactly the listed misses."""
    wrong = {
        "missing": expected - found - missed,
        "extra": found - expected,
        "found now, take it off the list": missed & found,
        "listed but not in the key": missed - expected,
    }
    return {what: sorted(v, key=str) for what, v in wrong.items() if v}


def flagged(provenance) -> set[tuple[str, str]]:
    """(job, column) of each `step_disagreement` in a parsed document."""
    jobs = {j["id"]: j["name"] for j in provenance["jobs"]}
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in provenance["tables"]
    }
    names = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}"
        for c in provenance["columns"]
    }
    rows = {r["hop_id"]: r for r in provenance["lineage_chain"]}
    found = set()
    for flag in provenance["flags"]:
        if flag["reason"] == "step_disagreement":
            row = rows[flag["ref_id"].removeprefix("edge:")]
            found.add((jobs[row["job_id"]], names[row["mart_column_id"]]))
    return found


def adjusted(key: dict) -> dict:
    """The key as the tool is held to: each unlisted work table with its
    hops and Statement, the aliases of the hand programs, and without the
    Statements listed above as not given."""
    key = copy.deepcopy(key)
    for name, table in WORK_TABLES.items():
        work, made_from, cols, step, path, start, end = table
        job = key["jobs"][name]
        node = f"~{name}:{work}"
        for edge in job["steps"]:
            through = [
                f.replace(f"{made_from}.", f"{node}.") for f in edge["from"]
            ]
            both = edge["from"] if name in READS_BOTH else []
            edge["from"] = list(dict.fromkeys([*through, *both]))
        job["steps"] += [
            {"step": step, "to": f"{node}.{c}", "from": [f"{made_from}.{c}"]}
            for c in cols.split()
        ]
        job["statements"].append(
            {
                "step": step,
                "table": None,
                "path": path,
                "start_line": start,
                "end_line": end,
                "query_aliases": {},
                "resolves_to": {},
            }
        )
    for name, job in key["jobs"].items():
        job["statements"] = [
            st
            for st in job["statements"]
            if (name, st["start_line"]) not in STATEMENTS
        ]
        for st in job["statements"]:
            st["query_aliases"] = ALIASES.get(
                (name, st["start_line"]), st["query_aliases"]
            )
    return key
