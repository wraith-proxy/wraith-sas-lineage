"""Jobs and hand-written programs in SAS forms no other bus job uses (#252).

The same shape as the other groups, with two differences:

- a DI step of the kind ``Custom Transform`` carries its own generated code
  in ``body``, ``<@1>`` standing for that step's work table;
- a ``program`` is written by hand: no metadata, flow or log. Each of its
  steps is its code and, per table it writes, the columns behind each column.

``gaps`` names the columns whose Gap is right, each with the macro variable
it must name: SAS cannot tell the value from the code.
"""

COLS = """
COUNT1 N 8 8.
COUNT2 N 8 8.
COUNT3 N 8 8.
LOAD_TOTAL N 8 8.
LEG_TOTAL N 8 8.
LINE_CODE C 12
RUN_TOTAL N 8 8.
RUNNING_NOC C 10
IDLE_NOC C 10
LINE_KEY C 30
AREA_LABEL C 60
STAT1 N 8 8.
STAT2 N 8 8.
STAT_TOTAL N 8 8.
STAT_SPAN N 8 8.
STAT_CODE C 12
STAT_RUN N 8 8.
SEEN_ATCO C 12
UNSEEN_ATCO C 12
SRC_TABLE C 41
HOME_AREA C 60
"""

DAILY = "MART.LINE_PUNCTUALITY_DAILY"
LOAD_PROFILE = "MART.LINE_LOAD_PROFILE"
RUNNING = "MART.LINE_RUNNING"
BOARD = "MART.JOURNEY_BOARD"
SEEN = "MART.OPERATOR_SEEN"
STOPS = "MART.STOP_LABELS"
LABELS = "MART.OPERATOR_LABELS"
VEHICLES = "MART.JOURNEY_VEHICLES"
RUNNERS = "MART.OPERATORS_RUNNING"
IDLE = "MART.OPERATORS_IDLE"
KEYS = "MART.LINE_OPERATOR_KEYS"
AREAS = "MART.OPERATOR_AREAS"
COUNTS = "MART.DAY_COUNTS"
DAY_RUN = "MART.DAY_RUNNING"
BRANDS = "MART.LINE_BRANDS"
BRAND_LIST = "MART.BRAND_LIST"
STOPS_SEEN = "MART.STOPS_SEEN"
STOPS_UNSEEN = "MART.STOPS_UNSEEN"
CONTROL = "MART.LOAD_CONTROL"
PICKED = "MART.PICKED_STOPS"
PICKED_OPS = "MART.PICKED_OPERATORS"
PICKED_TRIPS = "MART.PICKED_TRIPS"
STOP_AREAS = "MART.STOP_AREAS"
TRIP_LOADS = "MART.TRIP_LOADS"

TABLES = {
    LOAD_PROFILE: "LINE_NUMBER DAY_TYPE COUNT1 COUNT2 COUNT3 LOAD_TOTAL "
    "LEG_TOTAL LINE_CODE",
    RUNNING: "LINE_NUMBER OPERATOR_NAME RUN_TOTAL",
    BOARD: "JOURNEY_ID TRIP_ID OPERATOR_REF OPERATOR_NAME TRIP_HEADSIGN",
    SEEN: "OPERATOR_REF OPERATOR_NAME",
    STOPS: "ATCO_CODE STOP_NAME",
    LABELS: "NOC_CODE OPERATOR_NAME",
    VEHICLES: "JOURNEY_ID VEHICLE_REF",
    RUNNERS: "RUNNING_NOC",
    IDLE: "IDLE_NOC",
    KEYS: "NOC_CODE LINE_NUMBER LINE_KEY",
    AREAS: "NOC_CODE OPERATOR_NAME AREA_LABEL",
    COUNTS: "CALENDAR_DT LINE_NUMBER STAT1 STAT2 STAT_TOTAL STAT_SPAN "
    "STAT_CODE",
    DAY_RUN: "LINE_NUMBER STAT_RUN",
    BRANDS: "NOC_CODE LINE_NUMBER OPERATOR_NAME",
    BRAND_LIST: "NOC_CODE OPERATOR_NAME",
    STOPS_SEEN: "SEEN_ATCO",
    STOPS_UNSEEN: "UNSEEN_ATCO",
    CONTROL: "SRC_TABLE",
    PICKED: "ATCO_CODE",
    PICKED_OPS: "NOC_CODE",
    PICKED_TRIPS: "TRIP_ID",
    STOP_AREAS: "ATCO_CODE LOCALITY_NAME HOME_AREA",
    TRIP_LOADS: "TRIP_ID JOURNEY_ID LOAD_DTTM",
}

TABLE_DESC = {
    ref.split(".")[1]: desc
    for ref, desc in {
        LOAD_PROFILE: "Daily counts of each line, side by side",
        RUNNING: "Journeys of each line to date",
        BOARD: "Journeys with operator name and headsign",
        SEEN: "Operators with a journey",
        STOPS: "Stop names for labels",
        LABELS: "Operator names for labels",
        VEHICLES: "Vehicle of each journey",
        RUNNERS: "Operators that run a line",
        IDLE: "Operators that run no line",
        KEYS: "Key of each line with its operator",
        AREAS: "Area each operator is listed under",
        COUNTS: "Daily counts for an ad hoc question",
        DAY_RUN: "Running count for an ad hoc question",
        BRANDS: "Operator name of each line",
        BRAND_LIST: "Operator codes and names",
        STOPS_SEEN: "Stops a journey ends at",
        STOPS_UNSEEN: "Stops no journey ends at",
        CONTROL: "Which table the next load reads",
        PICKED: "Stops from the table named in the control table",
        PICKED_OPS: "Operator codes for an ad hoc load",
        PICKED_TRIPS: "Trip ids for an ad hoc load",
        STOP_AREAS: "Area of each stop",
        TRIP_LOADS: "When each trip and its journeys were last loaded",
    }.items()
}

COL_DESC = {
    "COUNT1": "Journeys",
    "COUNT2": "Vehicles",
    "COUNT3": "Journeys on time",
    "LOAD_TOTAL": "Sum of the three counts",
    "LEG_TOTAL": "Sum of the three counts",
    "LINE_CODE": "Line number and day type",
    "RUN_TOTAL": "Journeys to date",
    "RUNNING_NOC": "Operator that runs a line",
    "IDLE_NOC": "Operator that runs no line",
    "LINE_KEY": "Operator and line",
    "AREA_LABEL": "Traffic region of the operator",
    "STAT1": "Journeys",
    "STAT2": "Vehicles",
    "STAT_TOTAL": "Sum of the two counts",
    "STAT_SPAN": "Sum of the two counts",
    "STAT_CODE": "Line number and day type",
    "STAT_RUN": "Journeys to date",
    "SEEN_ATCO": "Stop a journey ends at",
    "UNSEEN_ATCO": "Stop no journey ends at",
    "SRC_TABLE": "Table the next load reads",
    "HOME_AREA": "Locality of the stop",
}

INCLUDES = {
    "line_nocs.inc": """\
/* Which operator runs which line, today */
proc sql;
   create table work.line_nocs as
   select NOC_CODE, LINE_NUMBER
   from ODS.LINE
   where CURRENT_IND = 'Y';
quit;
"""
}

CUSTOM = "Custom Transform"
FIRST_JOB = "MART_LINE_LOAD_PROFILE"


def _of(ref: str, *cols: str) -> list:
    return [(ref, c) for c in cols]


def _same(ref: str, *cols: str) -> dict:
    return {c: [(ref, c)] for c in cols}


ARRAYS = """\
data MART.LINE_LOAD_PROFILE (keep = LINE_NUMBER DAY_TYPE COUNT1-COUNT3
                                    LOAD_TOTAL LEG_TOTAL LINE_CODE);
   set <@1>;
   length LINE_CODE $ 12;
   array counts{3} JOURNEY_COUNT VEHICLE_COUNT ON_TIME_JOURNEYS;
   array c{3} COUNT1-COUNT3;
   do i = 1 to 3;
      c{i} = counts{i};
   end;
   LOAD_TOTAL = sum(of counts{*});
   LEG_TOTAL = sum(of COUNT1-COUNT3);
   LINE_CODE = LINE_NUMBER;
   substr(LINE_CODE, 9, 4) = DAY_TYPE;
run;"""

MODIFY = """\
data MART.LINE_RUNNING;
   modify MART.LINE_RUNNING
          <@1> (keep = LINE_NUMBER OPERATOR_NAME JOURNEY_COUNT);
   by LINE_NUMBER;
   RUN_TOTAL = sum(RUN_TOTAL, JOURNEY_COUNT);
   if _iorc_ = 0 then replace;
   else do;
      _error_ = 0;
      output;
   end;
run;"""

HASH = """\
data <@2> (keep = JOURNEY_ID TRIP_ID OPERATOR_REF OPERATOR_NAME
                  TRIP_HEADSIGN);
   length OPERATOR_NAME $ 80;
   if _n_ = 1 then do;
      declare hash ops(dataset:
         "ODS.OPERATOR (rename = (NOC_CODE = OPERATOR_REF))");
      ops.defineKey('OPERATOR_REF');
      ops.defineData('OPERATOR_NAME');
      ops.defineDone();
      call missing(OPERATOR_NAME);
   end;
   merge <@1> (in = a keep = JOURNEY_ID TRIP_ID OPERATOR_REF)
         ODS.TRIP (keep = TRIP_ID TRIP_HEADSIGN);
   by TRIP_ID;
   if a;
   if ops.find() ne 0 then OPERATOR_NAME = ' ';
run;"""

HASH_OUTPUT = """\
data _null_;
   if 0 then set <@2> (keep = OPERATOR_REF OPERATOR_NAME);
   declare hash seen(dataset: "<@2>", ordered: 'a');
   seen.defineKey('OPERATOR_REF');
   seen.defineData('OPERATOR_REF', 'OPERATOR_NAME');
   seen.defineDone();
   seen.output(dataset: 'MART.OPERATOR_SEEN');
   stop;
run;"""

# `into :` takes a literal here, so SAS does know the table it names.
NAMED = """\
%let STOP_SRC = ODS.STOP;
%let TBL1 = OPERATOR;
%let i = 1;
%let AL = op;
%let JNY = ODS.STOP;
proc sql noprint;
   select "ODS.JOURNEY" into :JNY trimmed
   from MART.DIM_DATE (obs = 1);
quit;

data MART.STOP_LABELS;
   set &STOP_SRC (keep = ATCO_CODE STOP_NAME);
run;"""

NAMED_SQL = """\
proc sql;
   create table MART.OPERATOR_LABELS as
   select &AL..NOC_CODE, &AL..OPERATOR_NAME
   from ODS.&&TBL&i as &AL;
quit;"""

NAMED_INTO = """\
data MART.JOURNEY_VEHICLES;
   set &JNY (keep = JOURNEY_ID VEHICLE_REF);
run;"""

INTERSECT = """\
%include 'includes/line_nocs.inc';

%let KEY_COL = LINE_NUMBER;
%bus_env(prod)
proc sql;
   create table MART.OPERATORS_RUNNING as
   select NOC_CODE as RUNNING_NOC from ODS.OPERATOR
   intersect
   select NOC_CODE from work.line_nocs;
quit;"""

EXCEPT = """\
proc sql;
   create table MART.OPERATORS_IDLE as
   select NOC_CODE as IDLE_NOC from ODS.OPERATOR
   except
   select NOC_CODE from work.line_nocs;
quit;"""

COPY_ALL = """\
data MART.LINE_OPERATOR_KEYS;
   set work.line_nocs;
   LINE_KEY = catx('-', NOC_CODE, &KEY_COL);
run;"""

AREA_UW = """\
data &_OUTPUT (keep = NOC_CODE OPERATOR_NAME AREA_LABEL);
   set &_INPUT (keep = &KEEP_COLS);
   AREA_LABEL = &AREA_FROM;
run;"""


def di_jobs(step) -> list[dict]:
    def custom(name, src, tgt, body, feeds, cols=None):
        return step(
            CUSTOM,
            src,
            [tgt],
            {tgt: cols or []},
            name=name,
            body=body,
            feeds=feeds,
        )

    def load(src, table):
        return step(
            "Table Loader",
            [src],
            [table],
            style="Replace",
            name=f"Load {table}",
        )

    counts = ["JOURNEY_COUNT", "VEHICLE_COUNT", "ON_TIME_JOURNEYS"]
    journey = "ODS.JOURNEY"

    return [
        dict(
            name="MART_LINE_LOAD_PROFILE",
            desc="Put each line's daily counts side by side and add up",
            steps=[
                step(
                    "Extract",
                    [DAILY],
                    ["@1"],
                    {
                        "@1": [
                            "LINE_NUMBER",
                            "DAY_TYPE",
                            "OPERATOR_NAME",
                            *counts,
                        ]
                    },
                    name="Read the daily counts",
                ),
                custom(
                    "Total the counts",
                    ["@1"],
                    LOAD_PROFILE,
                    ARRAYS,
                    {
                        **_same("@1", "LINE_NUMBER", "DAY_TYPE"),
                        **{
                            f"COUNT{n}": [("@1", c)]
                            for n, c in enumerate(counts, 1)
                        },
                        "LOAD_TOTAL": _of("@1", *counts),
                        "LEG_TOTAL": _of("@1", *counts),
                        "LINE_CODE": _of("@1", "LINE_NUMBER", "DAY_TYPE"),
                    },
                ),
                custom(
                    "Keep the running totals",
                    [RUNNING, "@1"],
                    RUNNING,
                    MODIFY,
                    {
                        # MODIFY adds no column: the master's alone. A
                        # matched row keeps its BY variable; OUTPUT appends
                        # the others with the transaction's.
                        "LINE_NUMBER": [("@1", "LINE_NUMBER")],
                        "OPERATOR_NAME": [
                            ("@1", "OPERATOR_NAME"),
                            (RUNNING, "OPERATOR_NAME"),
                        ],
                        "RUN_TOTAL": [
                            (RUNNING, "RUN_TOTAL"),
                            ("@1", "JOURNEY_COUNT"),
                        ],
                    },
                ),
            ],
        ),
        dict(
            name="MART_JOURNEY_BOARD",
            desc="Journeys with their operator and headsign",
            steps=[
                step(
                    "Sort",
                    [journey],
                    ["@1"],
                    by="TRIP_ID",
                    name="Order journeys by trip",
                ),
                custom(
                    "Look up operator and trip",
                    ["@1", "ODS.TRIP", "ODS.OPERATOR"],
                    "@2",
                    HASH,
                    {
                        **_same("@1", "JOURNEY_ID", "OPERATOR_REF"),
                        "TRIP_ID": [
                            ("@1", "TRIP_ID"),
                            ("ODS.TRIP", "TRIP_ID"),
                        ],
                        **_same("ODS.OPERATOR", "OPERATOR_NAME"),
                        **_same("ODS.TRIP", "TRIP_HEADSIGN"),
                    },
                    TABLES[BOARD].split(),
                ),
                load("@2", BOARD),
                custom(
                    "List the operators seen",
                    ["@2"],
                    SEEN,
                    HASH_OUTPUT,
                    _same("@2", "OPERATOR_REF", "OPERATOR_NAME"),
                ),
            ],
        ),
        dict(
            name="MART_NAME_REFRESH",
            desc="Refresh label tables named by macro variables",
            steps=[
                custom(
                    "Copy stop names",
                    ["ODS.STOP", "MART.DIM_DATE"],
                    STOPS,
                    NAMED,
                    _same("ODS.STOP", "ATCO_CODE", "STOP_NAME"),
                ),
                custom(
                    "Copy operator names",
                    ["ODS.OPERATOR"],
                    LABELS,
                    NAMED_SQL,
                    _same("ODS.OPERATOR", "NOC_CODE", "OPERATOR_NAME"),
                ),
                custom(
                    "Copy journey vehicles",
                    [journey],
                    VEHICLES,
                    NAMED_INTO,
                    _same(journey, "JOURNEY_ID", "VEHICLE_REF"),
                ),
            ],
        ),
        dict(
            name="MART_OPERATOR_SETS",
            desc="Which operators run a line and which do not",
            gaps={f"{KEYS}.LINE_KEY": "KEY_COL"},
            steps=[
                custom(
                    "Operators with lines",
                    ["ODS.OPERATOR", "ODS.LINE"],
                    RUNNERS,
                    INTERSECT,
                    {
                        "RUNNING_NOC": [
                            ("ODS.OPERATOR", "NOC_CODE"),
                            ("ODS.LINE", "NOC_CODE"),
                        ]
                    },
                ),
                # EXCEPT takes its values from the first query alone.
                custom(
                    "Operators without lines",
                    ["ODS.OPERATOR", "ODS.LINE"],
                    IDLE,
                    EXCEPT,
                    {"IDLE_NOC": [("ODS.OPERATOR", "NOC_CODE")]},
                ),
                custom(
                    "Key each line",
                    ["ODS.LINE"],
                    KEYS,
                    COPY_ALL,
                    {
                        **_same("ODS.LINE", "NOC_CODE", "LINE_NUMBER"),
                        "LINE_KEY": _of("ODS.LINE", "NOC_CODE", "LINE_NUMBER"),
                    },
                ),
            ],
        ),
        dict(
            name="MART_OPERATOR_AREAS",
            desc="Label each operator with its area",
            precode="%let KEEP_COLS = NOC_CODE OPERATOR_NAME TRAFFIC_REGION;\n"
            "%let AREA_FROM = TRAFFIC_REGION;",
            steps=[
                step(
                    "User Written",
                    ["ODS.OPERATOR"],
                    ["@1"],
                    {
                        "@1": [
                            "NOC_CODE",
                            "OPERATOR_NAME",
                            ("AREA_LABEL", "&AREA_FROM"),
                        ]
                    },
                    reads={"AREA_LABEL": ["TRAFFIC_REGION"]},
                    code=AREA_UW,
                    name="Label areas",
                ),
                load("@1", AREAS),
            ],
        ),
    ]


# -------------------------------------------------------------------------
# Hand-written programs
# -------------------------------------------------------------------------
def _writes(code: str, table: str | None = None, **feeds) -> tuple:
    return code, ({table: feeds} if table else {})


def programs() -> list[dict]:
    daily = lambda *c: _of(DAILY, *c)  # noqa: E731
    counts = ("JOURNEY_COUNT", "VEHICLE_COUNT")
    line = lambda c: [("ODS.LINE", c)]  # noqa: E731
    op = lambda c: [("ODS.OPERATOR", c)]  # noqa: E731

    return [
        dict(
            name="MART_ADHOC_COUNTS",
            desc="Daily counts and a running total, for one question",
            steps=[
                _writes(
                    """\
data work.daily;
   set MART.LINE_PUNCTUALITY_DAILY
       (keep = CALENDAR_DT DAY_TYPE LINE_NUMBER JOURNEY_COUNT
               VEHICLE_COUNT);
run;"""
                ),
                _writes(
                    """\
data MART.DAY_COUNTS (drop = DAY_TYPE JOURNEY_COUNT VEHICLE_COUNT i);
   set work.daily;
   length STAT_CODE $ 12;
   array m{2} JOURNEY_COUNT VEHICLE_COUNT;
   array s{2} STAT1-STAT2;
   do i = 1 to 2;
      s{i} = m{i};
   end;
   STAT_TOTAL = sum(of m{*});
   STAT_SPAN = sum(of STAT1-STAT2);
   STAT_CODE = LINE_NUMBER;
   substr(STAT_CODE, 9, 4) = DAY_TYPE;
run;""",
                    COUNTS,
                    CALENDAR_DT=daily("CALENDAR_DT"),
                    LINE_NUMBER=daily("LINE_NUMBER"),
                    STAT1=daily("JOURNEY_COUNT"),
                    STAT2=daily("VEHICLE_COUNT"),
                    STAT_TOTAL=daily(*counts),
                    STAT_SPAN=daily(*counts),
                    STAT_CODE=daily("LINE_NUMBER", "DAY_TYPE"),
                ),
                _writes(
                    """\
data MART.DAY_RUNNING;
   modify MART.DAY_RUNNING
          work.daily (keep = LINE_NUMBER JOURNEY_COUNT);
   by LINE_NUMBER;
   STAT_RUN = sum(STAT_RUN, JOURNEY_COUNT);
   if _iorc_ = 0 then replace;
run;""",
                    DAY_RUN,
                    # The BY variable is matched, not written: no hop.
                    LINE_NUMBER=[],
                    STAT_RUN=[(DAY_RUN, "STAT_RUN")] + daily("JOURNEY_COUNT"),
                ),
            ],
        ),
        dict(
            name="MART_ADHOC_LOOKUP",
            desc="Brand names by line and the stops journeys end at",
            steps=[
                _writes("%include 'includes/line_nocs.inc';"),
                _writes(
                    """\
data MART.LINE_BRANDS (keep = NOC_CODE LINE_NUMBER OPERATOR_NAME);
   length OPERATOR_NAME $ 80;
   if _n_ = 1 then do;
      declare hash h(dataset: 'ODS.OPERATOR');
      h.defineKey('NOC_CODE');
      h.defineData('OPERATOR_NAME');
      h.defineDone();
      call missing(OPERATOR_NAME);
   end;
   set work.line_nocs
       ODS.LINE (keep = NOC_CODE LINE_NUMBER);
   rc = h.find();
run;""",
                    BRANDS,
                    NOC_CODE=line("NOC_CODE"),
                    LINE_NUMBER=line("LINE_NUMBER"),
                    OPERATOR_NAME=op("OPERATOR_NAME"),
                ),
                _writes(
                    """\
data _null_;
   if 0 then set ODS.OPERATOR (keep = NOC_CODE OPERATOR_NAME);
   declare hash b(dataset: 'ODS.OPERATOR', ordered: 'a');
   b.defineKey('NOC_CODE');
   b.defineData('NOC_CODE', 'OPERATOR_NAME');
   b.defineDone();
   b.output(dataset: 'MART.BRAND_LIST');
   stop;
run;""",
                    BRAND_LIST,
                    NOC_CODE=op("NOC_CODE"),
                    OPERATOR_NAME=op("OPERATOR_NAME"),
                ),
                _writes(
                    """\
proc sql;
   create table MART.STOPS_SEEN as
   select ATCO_CODE as SEEN_ATCO from ODS.STOP
   intersect
   select DESTINATION_REF from ODS.JOURNEY;
quit;""",
                    STOPS_SEEN,
                    SEEN_ATCO=[
                        ("ODS.STOP", "ATCO_CODE"),
                        ("ODS.JOURNEY", "DESTINATION_REF"),
                    ],
                ),
                _writes(
                    """\
proc sql;
   create table MART.STOPS_UNSEEN as
   select ATCO_CODE as UNSEEN_ATCO from ODS.STOP
   except
   select DESTINATION_REF from ODS.JOURNEY;
quit;""",
                    STOPS_UNSEEN,
                    UNSEEN_ATCO=[("ODS.STOP", "ATCO_CODE")],
                ),
            ],
        ),
        dict(
            name="MART_ADHOC_NAMES",
            desc="Ad hoc loads from tables named by macro variables",
            # The control table's value is data, and nobody has bus_env.
            also_reads=[CONTROL],
            gaps={
                f"{PICKED}.ATCO_CODE": "SRC",
                f"{STOP_AREAS}.HOME_AREA": "AREA_COL",
            },
            steps=[
                _writes(
                    """\
%let SRC = ODS.STOP;
proc sql noprint;
   select SRC_TABLE into :SRC trimmed
   from MART.LOAD_CONTROL;
quit;"""
                ),
                _writes(
                    """\
data MART.PICKED_STOPS;
   set &SRC (keep = ATCO_CODE);
run;""",
                    PICKED,
                    ATCO_CODE=[],
                ),
                _writes(
                    """\
%let OPS = ODS.STOP;
proc sql noprint;
   select "ODS.OPERATOR" into :OPS trimmed
   from MART.LOAD_CONTROL (obs = 1);
quit;"""
                ),
                _writes(
                    """\
data MART.PICKED_OPERATORS;
   set &OPS (keep = NOC_CODE);
run;""",
                    PICKED_OPS,
                    NOC_CODE=op("NOC_CODE"),
                ),
                _writes(
                    """\
%let TBL2 = TRIP;
%let pick = 2;
%let a = tr;
proc sql;
   create table MART.PICKED_TRIPS as
   select &a..TRIP_ID
   from ODS.&&TBL&pick as &a;
quit;""",
                    PICKED_TRIPS,
                    TRIP_ID=[("ODS.TRIP", "TRIP_ID")],
                ),
                _writes(
                    """\
%let AREA_COL = LOCALITY_NAME;
%bus_env(prod)
data MART.STOP_AREAS;
   set ODS.STOP (keep = ATCO_CODE LOCALITY_NAME);
   HOME_AREA = &AREA_COL;
run;""",
                    STOP_AREAS,
                    ATCO_CODE=[("ODS.STOP", "ATCO_CODE")],
                    LOCALITY_NAME=[("ODS.STOP", "LOCALITY_NAME")],
                    HOME_AREA=[("ODS.STOP", "LOCALITY_NAME")],
                ),
            ],
        ),
        dict(
            name="MART_ADHOC_LOADS",
            desc="Trips with their journeys, to see what was loaded when",
            steps=[
                # LOAD_DTTM is in both: a row has the value read last, so
                # either table gives it.
                _writes(
                    """\
data MART.TRIP_LOADS;
   merge ODS.TRIP (keep = TRIP_ID LOAD_DTTM)
         ODS.JOURNEY (keep = TRIP_ID JOURNEY_ID LOAD_DTTM);
   by TRIP_ID;
run;""",
                    TRIP_LOADS,
                    TRIP_ID=[
                        ("ODS.TRIP", "TRIP_ID"),
                        ("ODS.JOURNEY", "TRIP_ID"),
                    ],
                    JOURNEY_ID=[("ODS.JOURNEY", "JOURNEY_ID")],
                    LOAD_DTTM=[
                        ("ODS.TRIP", "LOAD_DTTM"),
                        ("ODS.JOURNEY", "LOAD_DTTM"),
                    ],
                ),
            ],
        ),
    ]


def jobs(step) -> list[dict]:
    return di_jobs(step) + [dict(p, program=True) for p in programs()]


def b_custom(job, st, srcs, maps, cols):
    body = st["body"]
    for ref, work in job.work.items():
        body = body.replace(f"<{ref}>", work["name"])
    return body, "&syserr"


BODIES = {CUSTOM: b_custom}
STATEMENTS = {CUSTOM: r"(?m)^data [^\n]*;?.*?^run;|create table [^;]*;"}
LINEAGE_CHECKS = {
    f"{BOARD}.OPERATOR_NAME": {"FILE:OPERATORS.OPERATOR_NAME"},
    f"{IDLE}.IDLE_NOC": {"FILE:OPERATORS.NOC_CODE"},
}
KIND_FLOOR = {CUSTOM: 1}
