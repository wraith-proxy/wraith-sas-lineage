"""Jobs for the DI transforms that combine and summarise (#236).

A group of transforms lives in a module like this one, which
`generate.py` merges into its spec:

- ``COLS``, ``TABLES``, ``TABLE_DESC``, ``COL_DESC``: the new columns and
  tables. New tables only, so no existing answer in the key changes.
- ``jobs(step)``: the job specs. ``feeds`` on a step says, by hand from
  the business rule, which input columns each output column comes from.
- ``BODIES``: one generated-code writer per transform kind, and
  ``STATEMENTS``, the pattern cutting the statements its hops come from.
- ``LINEAGE_CHECKS``, ``KIND_FLOOR``: the self-check.
"""

COLS = """
SEARCH_CODE C 20
SEARCH_NAME C 100
SEARCH_AREA C 60
MEASURE_NAME C 32
_NAME_ C 32
AVG_JOURNEYS N 8 8.1
AVG_VEHICLES N 8 8.1
BEST_ON_TIME_PCT N 8 5.1
ON_SATURDAY N 8 8.1
ON_SUNDAY N 8 8.1
ON_WEEKDAY N 8 8.1
"""

TABLES = {
    "MART.PING_AUDIT": "VEHICLE_REF RECORDED_AT_TS LATITUDE LONGITUDE "
    "OPERATOR_REF LOAD_DTTM",
    "MART.SEARCH_NAME": "SEARCH_CODE SEARCH_NAME SEARCH_AREA ROUTE_ID",
    "MART.LINE_DAY_TYPE_SUMMARY": "LINE_NUMBER DAY_TYPE AVG_JOURNEYS "
    "AVG_VEHICLES BEST_ON_TIME_PCT",
    "MART.LINE_DAY_TYPE_PROFILE": "LINE_NUMBER MEASURE_NAME ON_SATURDAY "
    "ON_SUNDAY ON_WEEKDAY",
}

TABLE_DESC = {
    "PING_AUDIT": "Every ping received, accepted or rejected",
    "SEARCH_NAME": "Stops, operators and lines by name, for search",
    "LINE_DAY_TYPE_SUMMARY": "Average day of each line by day type",
    "LINE_DAY_TYPE_PROFILE": "Day types side by side for each line",
}

COL_DESC = {
    "SEARCH_CODE": "Stop, operator or line code",
    "SEARCH_NAME": "Name to search on",
    "SEARCH_AREA": "Locality or traffic region",
    "MEASURE_NAME": "Which measure the row holds",
    "_NAME_": "Name of the transposed variable",
    "AVG_JOURNEYS": "Journeys on an average day",
    "AVG_VEHICLES": "Vehicles on an average day",
    "BEST_ON_TIME_PCT": "Best daily on-time share",
    "ON_SATURDAY": "Value on Saturdays",
    "ON_SUNDAY": "Value on Sundays",
    "ON_WEEKDAY": "Value on weekdays",
}

PINGS = ["STG.VEHICLE_PINGS", "STG.PINGS_REJECTED"]
SUMMARY = "MART.LINE_DAY_TYPE_SUMMARY"
DAY_TYPES = ["ON_SATURDAY", "ON_SUNDAY", "ON_WEEKDAY"]
MEASURES = ["AVG_JOURNEYS", "AVG_VEHICLES"]


def _from(ref: str, *cols: str) -> list:
    return [(ref, c) for c in cols]


def _union(step, name, srcs, tgt, rows, query):
    """A Set Operators step. ``rows`` is each output column with the
    column of each input feeding it, None where an input has none."""
    return step(
        "Set Operators",
        srcs,
        [tgt],
        {tgt: [(col, col) for col, *_ in rows]},
        name=name,
        query=query,
        feeds={
            col: [(r, c) for r, c in zip(srcs, used) if c]
            for col, *used in rows
        },
    )


def jobs(step) -> list[dict]:
    pings = TABLES["MART.PING_AUDIT"].split()

    def load(src, table, maps=None):
        return step(
            "Table Loader",
            [src],
            [table],
            {table: maps or []},
            style="Replace",
            name=f"Load {table}",
        )

    return [
        dict(
            name="MART_PING_AUDIT",
            desc="Put accepted and rejected pings side by side",
            steps=[
                step(
                    "Append",
                    PINGS,
                    ["@1"],
                    {"@1": pings},
                    name="Append accepted and rejected pings",
                    feeds={c: [(r, c) for r in PINGS] for c in pings},
                ),
                load("@1", "MART.PING_AUDIT"),
            ],
        ),
        dict(
            name="MART_SEARCH_NAME",
            desc="One list of names to search: stops, operators, lines",
            steps=[
                # By position: the second query's names do not matter.
                _union(
                    step,
                    "Union stops and operators",
                    ["ODS.STOP", "ODS.OPERATOR"],
                    "@1",
                    [
                        ("SEARCH_CODE", "ATCO_CODE", "NOC_CODE"),
                        ("SEARCH_NAME", "STOP_NAME", "OPERATOR_NAME"),
                        ("SEARCH_AREA", "LOCALITY_NAME", "TRAFFIC_REGION"),
                    ],
                    "select ATCO_CODE as SEARCH_CODE,\n"
                    "          STOP_NAME as SEARCH_NAME,\n"
                    "          LOCALITY_NAME as SEARCH_AREA\n"
                    "   from {0}\n"
                    "   union\n"
                    "   select NOC_CODE, OPERATOR_NAME, TRAFFIC_REGION\n"
                    "   from {1}",
                ),
                # By name: another order, and LICENCE_NAME is dropped.
                _union(
                    step,
                    "Union operator names in the mart",
                    ["@1", "MART.DIM_OPERATOR"],
                    "@2",
                    [
                        ("SEARCH_CODE", "SEARCH_CODE", "NOC_CODE"),
                        ("SEARCH_NAME", "SEARCH_NAME", "OPERATOR_NAME"),
                        ("SEARCH_AREA", "SEARCH_AREA", "TRAFFIC_REGION"),
                    ],
                    "select SEARCH_CODE, SEARCH_NAME, SEARCH_AREA\n"
                    "   from {0}\n"
                    "   union corr\n"
                    "   select TRAFFIC_REGION as SEARCH_AREA,\n"
                    "          LICENCE_NAME,\n"
                    "          OPERATOR_NAME as SEARCH_NAME,\n"
                    "          NOC_CODE as SEARCH_CODE\n"
                    "   from {1}",
                ),
                # By name, keeping the columns only one side has.
                _union(
                    step,
                    "Outer union line names",
                    ["@2", "ODS.LINE"],
                    "@3",
                    [
                        ("SEARCH_CODE", "SEARCH_CODE", "LINE_NUMBER"),
                        ("SEARCH_NAME", "SEARCH_NAME", "LINE_NAME"),
                        ("SEARCH_AREA", "SEARCH_AREA", None),
                        ("ROUTE_ID", None, "ROUTE_ID"),
                    ],
                    "select SEARCH_CODE, SEARCH_NAME, SEARCH_AREA\n"
                    "   from {0}\n"
                    "   outer union corr\n"
                    "   select ROUTE_ID,\n"
                    "          LINE_NAME as SEARCH_NAME,\n"
                    "          LINE_NUMBER as SEARCH_CODE\n"
                    "   from {1}",
                ),
                load("@3", "MART.SEARCH_NAME"),
            ],
        ),
        dict(
            name="MART_LINE_DAY_SUMMARY",
            desc="Average each line's day by day type",
            steps=[
                step(
                    "Summary Statistics",
                    ["MART.LINE_PUNCTUALITY_DAILY"],
                    ["@1"],
                    {
                        "@1": [
                            ("LINE_NUMBER", "LINE_NUMBER"),
                            ("DAY_TYPE", "DAY_TYPE"),
                            ("AVG_JOURNEYS", "mean(JOURNEY_COUNT)"),
                            ("AVG_VEHICLES", "mean(VEHICLE_COUNT)"),
                            ("BEST_ON_TIME_PCT", "max(ON_TIME_PCT)"),
                        ]
                    },
                    name="Summarise by line and day type",
                ),
                load("@1", SUMMARY),
            ],
        ),
        dict(
            name="MART_LINE_DAY_PROFILE",
            desc="Turn the day types of each line into columns",
            steps=[
                step(
                    "Transpose",
                    [SUMMARY],
                    ["@1"],
                    {"@1": ["LINE_NUMBER", "_NAME_", *DAY_TYPES]},
                    name="Transpose day types",
                    feeds={
                        "LINE_NUMBER": _from(SUMMARY, "LINE_NUMBER"),
                        "_NAME_": [],
                        **{
                            d: _from(SUMMARY, *MEASURES, "DAY_TYPE")
                            for d in DAY_TYPES
                        },
                    },
                ),
                load(
                    "@1",
                    "MART.LINE_DAY_TYPE_PROFILE",
                    [("MEASURE_NAME", "_NAME_")],
                ),
            ],
        ),
    ]


# -------------------------------------------------------------------------
# Generated code, in our own words. SAS does not document what Append
# generates: one DATA step that SETs every input is assumed.
# -------------------------------------------------------------------------
def _drop_work(name: str) -> str:
    return (
        "proc datasets lib = work nolist nowarn memtype = (data view);\n"
        f"   delete {name.split('.')[1]};\n"
        "quit;\n\n"
    )


def b_append(job, st, srcs, maps, cols):
    out = job.sas(st["tgt"][0])
    keep = " ".join(c for c, _ in maps)
    inputs = "\n       ".join(f"{job.sas(s)} (keep = {keep})" for s in srcs)
    code = f"data {out};\n   set {inputs};\nrun;"
    return _drop_work(out) + code, "&syserr"


def b_set_operators(job, st, srcs, maps, cols):
    out = job.sas(st["tgt"][0])
    query = st["query"].format(*[job.sas(s) for s in srcs])
    return (
        f"{_drop_work(out)}proc sql;\n"
        f"   create table {out} as\n"
        f"   {query}\n"
        "   ;\nquit;",
        "&sqlrc",
    )


def b_summary_statistics(job, st, srcs, maps, cols):
    out = job.sas(st["tgt"][0])
    classes = [c for c, e in maps if c == e]
    stats = [(c, e[:-1].split("(")) for c, e in maps if c != e]
    named = "\n      ".join(f"{s}({v}) = {c}" for c, (s, v) in stats)
    return (
        f"{_drop_work(out)}proc means data = {job.sas(srcs[0])} "
        "nway noprint;\n"
        f"   class {' '.join(classes)};\n"
        f"   var {' '.join(v for _, (_, v) in stats)};\n"
        f"   output out = {out} (drop = _TYPE_ _FREQ_)\n"
        f"      {named};\n"
        "run;",
        "&syserr",
    )


def b_transpose(job, st, srcs, maps, cols):
    out = job.sas(st["tgt"][0])
    macros = []
    for i, (c, _) in enumerate(maps):
        kind, length, _ = cols[c]
        p = f"%let _OUTPUT1_col{i}"
        macros += [
            f"{p}_name = {c};",
            f"{p}_table = {out};",
            f"{p}_length = {length};",
            f"{p}_type = {kind};",
        ]
    macros.append(f"%let _OUTPUT1_col_count = {len(maps)};")
    return (
        "\n".join(macros) + "\n\n"
        f"{_drop_work(out)}proc transpose data = {job.sas(srcs[0])}\n"
        f"               out = {out}\n"
        "               prefix = ON_;\n"
        "   by LINE_NUMBER;\n"
        "   id DAY_TYPE;\n"
        f"   var {' '.join(MEASURES)};\n"
        "run;",
        "&syserr",
    )


BODIES = {
    "Append": b_append,
    "Set Operators": b_set_operators,
    "Summary Statistics": b_summary_statistics,
    "Transpose": b_transpose,
}
STATEMENTS = {
    "Append": r"data work\..*?\nrun;",
    "Set Operators": r"create table [^;]*;",
    "Summary Statistics": r"proc means .*?\nrun;",
    "Transpose": r"proc transpose .*?\nrun;",
}
LINEAGE_CHECKS = {
    "MART.PING_AUDIT.LATITUDE": {"VEHSRC.VEHICLE_ACTIVITY.LATITUDE"},
    "MART.SEARCH_NAME.SEARCH_CODE": {
        "FILE:STOPS.ATCO_CODE",
        "FILE:OPERATORS.NOC_CODE",
        "TTSRC.ROUTES.ROUTE_SHORT_NAME",
    },
    "MART.LINE_DAY_TYPE_PROFILE.ON_WEEKDAY": {
        "VEHSRC.VEHICLE_ACTIVITY.VEHICLE_REF",
        "VEHSRC.VEHICLE_ACTIVITY.ORIGIN_AIMED_DEP_TS",
    },
}
KIND_FLOOR = {
    "Append": 1,
    "Set Operators": 3,
    "Summary Statistics": 1,
    "Transpose": 1,
}
