"""Jobs for the DI transforms of the SQL group (#237).

The same shape as ``combine_jobs``. These transforms write their target
tables directly, and one column may be filled by several branches, so each
step lists the columns it writes (``partial``) and, by hand from the
business rule, every input column that can fill each one (``feeds``). A
column that only takes its own old value, a constant or the database's
clock has no input. ``query_aliases`` are the aliases of the step's
Statement.

The Merge and Execute jobs work in an Oracle reporting database, MARTDB,
whose schema there is RPT: PROC SQL has no MERGE of its own.
"""

COLS = """
LATE_JOURNEYS N 8 8.
LINE_LABEL C 100
TOTAL_JOURNEYS N 8 8.
FIRST_SERVICE_DT N 8 date9.
LAST_SERVICE_DT N 8 date9.
BOARD_STATUS C 8
SNAPSHOT_DT N 8 date9.
LINE_COUNT N 8 6.
DIRECTORY_STATUS C 8
"""

STAGE = "MARTDB.LINE_DAY_STAGE"
BOARD = "MARTDB.LINE_BOARD"
HISTORY = "MARTDB.LINE_BOARD_HISTORY"
DIRECTORY = "MART.OPERATOR_DIRECTORY"
DAILY = "MART.LINE_PUNCTUALITY_DAILY"

TABLES = {
    STAGE: "LINE_NUMBER OPERATOR_NAME CALENDAR_DT JOURNEY_COUNT "
    "LATE_JOURNEYS ON_TIME_PCT",
    BOARD: "LINE_NUMBER LINE_LABEL FIRST_SERVICE_DT LAST_SERVICE_DT "
    "TOTAL_JOURNEYS LATE_JOURNEYS BEST_ON_TIME_PCT BOARD_STATUS",
    HISTORY: "SNAPSHOT_DT LINE_NUMBER LINE_LABEL TOTAL_JOURNEYS",
    DIRECTORY: "NOC_CODE OPERATOR_NAME TRAFFIC_REGION LINE_COUNT "
    "DIRECTORY_STATUS",
}

TABLE_DESC = {
    "LINE_DAY_STAGE": "Daily line figures, staged in the database",
    "LINE_BOARD": "One row per line for the reporting board",
    "LINE_BOARD_HISTORY": "The board as it stood after each load",
    "OPERATOR_DIRECTORY": "Every operator ever seen, kept up to date",
}

COL_DESC = {
    "LATE_JOURNEYS": "Journeys outside the on-time window",
    "LINE_LABEL": "Name the board shows for the line",
    "TOTAL_JOURNEYS": "Journeys since the line joined the board",
    "FIRST_SERVICE_DT": "First service day on the board",
    "LAST_SERVICE_DT": "Latest service day on the board",
    "BOARD_STATUS": "Whether the last load added or updated the row",
    "SNAPSHOT_DT": "Day the board was copied",
    "LINE_COUNT": "Lines the operator runs",
    "DIRECTORY_STATUS": "Whether the operator is listed today",
}

# The reporting database, as the SAS libref and as Oracle names it.
_CONNECT = 'connect to oracle (path=busrpt authdomain="BusRptAuth");'


def _of(ref: str, *cols: str) -> list:
    return [(ref, c) for c in cols]


def jobs(step) -> list[dict]:
    def writes(kind, src, tgt, name, rows, **kw):
        """``rows``: each column the step writes, as (name, expression as
        the code has it, the input columns it can be filled from)."""
        return step(
            kind,
            src,
            [tgt],
            {tgt: [(col, expr) for col, expr, _ in rows]},
            name=name,
            feeds={col: used for col, _, used in rows},
            partial=True,
            **kw,
        )

    def copies(ref, *cols, alias=""):
        return [(c, alias + c, _of(ref, c)) for c in cols]

    def looked_up(expr, alias, table):
        return (
            f"(select {expr}\n"
            f"             from {table} as {alias}\n"
            f"             where {alias}.NOC_CODE = t.NOC_CODE)"
        )

    operators, lines = "MART.DIM_OPERATOR", "MART.DIM_LINE"
    region = looked_up("r.TRAFFIC_REGION", "r", operators)

    # MERGE: each column of a matched row, and of a new one.
    matched = {
        "LINE_LABEL": "s.OPERATOR_NAME",
        "LAST_SERVICE_DT": "s.LAST_DT",
        "TOTAL_JOURNEYS": "t.TOTAL_JOURNEYS + s.JOURNEYS",
        "LATE_JOURNEYS": "s.LATE",
        "BEST_ON_TIME_PCT": "greatest(t.BEST_ON_TIME_PCT, s.BEST_PCT)",
        "BOARD_STATUS": "'UPDATED'",
    }
    inserted = {
        "LINE_NUMBER": "s.LINE_NUMBER",
        "LINE_LABEL": "coalesce(s.OPERATOR_NAME, s.LINE_NUMBER)",
        "FIRST_SERVICE_DT": "s.FIRST_DT",
        "LAST_SERVICE_DT": "s.LAST_DT",
        "TOTAL_JOURNEYS": "s.JOURNEYS",
        "LATE_JOURNEYS": "s.LATE",
        "BEST_ON_TIME_PCT": "s.BEST_PCT",
        "BOARD_STATUS": "'ADDED'",
    }
    merged = {
        "LINE_NUMBER": ["LINE_NUMBER"],
        # A new line with no operator shows its number.
        "LINE_LABEL": ["OPERATOR_NAME", "LINE_NUMBER"],
        "FIRST_SERVICE_DT": ["CALENDAR_DT"],
        "LAST_SERVICE_DT": ["CALENDAR_DT"],
        "TOTAL_JOURNEYS": ["JOURNEY_COUNT"],
        "LATE_JOURNEYS": ["LATE_JOURNEYS"],
        "BEST_ON_TIME_PCT": ["ON_TIME_PCT"],
        "BOARD_STATUS": [],
    }

    return [
        dict(
            name="MART_OPERATOR_DIRECTORY",
            desc="Add new operators to the directory and refresh the rest",
            steps=[
                writes(
                    "Insert Rows",
                    ["ODS.OPERATOR"],
                    DIRECTORY,
                    "Insert new operators",
                    copies(
                        "ODS.OPERATOR",
                        "NOC_CODE",
                        "OPERATOR_NAME",
                        "TRAFFIC_REGION",
                        alias="o.",
                    )
                    + [("DIRECTORY_STATUS", "'NEW'", [])],
                    query_aliases={"o": "ODS.OPERATOR"},
                ),
                writes(
                    "Update",
                    [operators, lines],
                    DIRECTORY,
                    "Refresh listed operators",
                    [
                        (
                            "OPERATOR_NAME",
                            looked_up("d.OPERATOR_NAME", "d", operators),
                            _of(operators, "OPERATOR_NAME"),
                        ),
                        # With no region it keeps the value it had.
                        (
                            "TRAFFIC_REGION",
                            f"coalesce(\n          {region},\n"
                            "          t.TRAFFIC_REGION)",
                            _of(operators, "TRAFFIC_REGION"),
                        ),
                        (
                            "LINE_COUNT",
                            looked_up(
                                "count(distinct l.LINE_NUMBER)", "l", lines
                            ),
                            _of(lines, "LINE_NUMBER"),
                        ),
                        ("DIRECTORY_STATUS", "'LISTED'", []),
                    ],
                    query_aliases={
                        "t": DIRECTORY,
                        "d": operators,
                        "r": operators,
                        "l": lines,
                        "e": operators,
                    },
                ),
            ],
        ),
        dict(
            name="MART_LINE_BOARD",
            desc="Stage the daily figures and merge them into the board",
            steps=[
                writes(
                    "Create Table",
                    [DAILY],
                    STAGE,
                    "Stage daily line figures",
                    [
                        *copies(
                            DAILY,
                            "LINE_NUMBER",
                            "OPERATOR_NAME",
                            "CALENDAR_DT",
                            "JOURNEY_COUNT",
                        ),
                        (
                            "LATE_JOURNEYS",
                            "(JOURNEY_COUNT - ON_TIME_JOURNEYS)",
                            _of(DAILY, "JOURNEY_COUNT", "ON_TIME_JOURNEYS"),
                        ),
                        *copies(DAILY, "ON_TIME_PCT"),
                    ],
                ),
                writes(
                    "Merge",
                    [STAGE],
                    BOARD,
                    "Merge the board",
                    [
                        (col, matched.get(col, inserted[col]), _of(STAGE, *u))
                        for col, u in merged.items()
                    ],
                    matched=matched,
                    inserted=inserted,
                    rules={
                        ("LINE_LABEL", "LINE_NUMBER"): inserted["LINE_LABEL"]
                    },
                    query_aliases={"t": BOARD},
                ),
            ],
        ),
        dict(
            name="MART_LINE_BOARD_HISTORY",
            desc="Keep a copy of the board as it stands",
            steps=[
                writes(
                    "Execute",
                    [BOARD],
                    HISTORY,
                    "Copy the board to history",
                    [
                        ("SNAPSHOT_DT", "trunc(sysdate)", []),
                        *copies(
                            BOARD,
                            "LINE_NUMBER",
                            "LINE_LABEL",
                            "TOTAL_JOURNEYS",
                        ),
                    ],
                ),
            ],
        ),
    ]


# -------------------------------------------------------------------------
# Generated code, in our own words. The Execute step's SQL is what a user
# would type into the transform.
# -------------------------------------------------------------------------
def _sql(*statements: str) -> str:
    body = "\n".join(f"   {s}" for s in statements)
    return f"proc sql;\n{body}\nquit;"


def _passthrough(statement: str) -> str:
    return _sql(
        _CONNECT,
        f"execute (\n{statement}\n   ) by oracle;",
        "disconnect from oracle;",
    )


def b_insert_rows(job, st, srcs, maps, cols):
    tgt = st["tgt"][0]
    names = ",\n       ".join(c for c, _ in maps)
    items = ",\n          ".join(e for _, e in maps)
    return (
        _sql(
            f"insert into {tgt}\n"
            f"      ({names})\n"
            f"   select {items}\n"
            f"   from {srcs[0]} as o\n"
            "   where o.NOC_CODE not in\n"
            f"      (select NOC_CODE from {tgt});"
        ),
        "&sqlrc",
    )


def b_update(job, st, srcs, maps, cols):
    tgt = st["tgt"][0]
    sets = ",\n          ".join(f"{c} =\n          {e}" for c, e in maps)
    return (
        _sql(
            f"update {tgt} as t\n"
            f"      set {sets}\n"
            "      where exists\n"
            f"         (select 1 from {srcs[0]} as e\n"
            "          where e.NOC_CODE = t.NOC_CODE);"
        ),
        "&sqlrc",
    )


def b_create_table(job, st, srcs, maps, cols):
    out = st["tgt"][0]
    lib, mem = out.split(".")
    items = ",\n         ".join(
        c if c == e else f"{e} as {c} length = 8" for c, e in maps
    )
    return (
        f"proc datasets lib = {lib} nolist nowarn memtype = (data view);\n"
        f"   delete {mem};\n"
        "quit;\n\n"
        + _sql(
            f"create table {out} as\n"
            f"   select\n         {items}\n"
            f"   from {srcs[0]}\n"
            "   ;"
        ),
        "&sqlrc",
    )


def b_merge(job, st, srcs, maps, cols):
    stage = "RPT." + srcs[0].split(".")[1]
    board = "RPT." + st["tgt"][0].split(".")[1]
    sets = ",\n".join(
        f"         t.{c} = {e}" for c, e in st["matched"].items()
    )
    names = ",\n          ".join(st["inserted"])
    values = ",\n          ".join(st["inserted"].values())
    return (
        _passthrough(
            f"      merge into {board} t\n"
            "      using (\n"
            "         select LINE_NUMBER,\n"
            "                max(OPERATOR_NAME) as OPERATOR_NAME,\n"
            "                min(CALENDAR_DT) as FIRST_DT,\n"
            "                max(CALENDAR_DT) as LAST_DT,\n"
            "                sum(JOURNEY_COUNT) as JOURNEYS,\n"
            "                sum(LATE_JOURNEYS) as LATE,\n"
            "                max(ON_TIME_PCT) as BEST_PCT\n"
            f"         from {stage}\n"
            "         group by LINE_NUMBER\n"
            "      ) s\n"
            "      on (t.LINE_NUMBER = s.LINE_NUMBER)\n"
            "      when matched then update set\n"
            f"{sets}\n"
            "      when not matched then insert\n"
            f"         ({names})\n"
            "      values\n"
            f"         ({values})"
        ),
        "&sqlrc",
    )


def b_execute(job, st, srcs, maps, cols):
    board = "RPT." + srcs[0].split(".")[1]
    history = "RPT." + st["tgt"][0].split(".")[1]
    names = ", ".join(c for c, _ in maps)
    items = ", ".join(e for _, e in maps)
    return (
        _passthrough(
            f"      insert into {history}\n"
            f"         ({names})\n"
            f"      select {items}\n"
            f"      from {board}"
        ),
        "&sqlrc",
    )


BODIES = {
    "Insert Rows": b_insert_rows,
    "Update": b_update,
    "Create Table": b_create_table,
    "Merge": b_merge,
    "Execute": b_execute,
}
STATEMENTS = {
    "Insert Rows": r"insert into [^;]*;",
    "Update": r"update [^;]*;",
    "Create Table": r"create table [^;]*;",
    "Merge": r"execute \(.*?\) by oracle;",
    "Execute": r"execute \(.*?\) by oracle;",
}
LINEAGE_CHECKS = {
    f"{DIRECTORY}.OPERATOR_NAME": {"FILE:OPERATORS.OPERATOR_NAME"},
    f"{DIRECTORY}.LINE_COUNT": {"TTSRC.ROUTES.ROUTE_SHORT_NAME"},
    f"{BOARD}.TOTAL_JOURNEYS": {"VEHSRC.VEHICLE_ACTIVITY.VEHICLE_REF"},
    f"{HISTORY}.LINE_LABEL": {"FILE:OPERATORS.OPERATOR_NAME"},
}
KIND_FLOOR = {
    "Create Table": 1,
    "Insert Rows": 1,
    "Update": 1,
    "Merge": 1,
    "Execute": 1,
}
