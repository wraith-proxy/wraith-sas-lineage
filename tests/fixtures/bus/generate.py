"""Fake SAS DI Studio 4.905 estate: bus data, RAW -> STG -> ODS -> MART.

Every job, the flow and expected_lineage.json come from the one spec
below, so they cannot drift apart. Run from this folder:

    uv run --no-project --with openpyxl python generate.py
"""

from __future__ import annotations

import csv
import io
import json
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from hashlib import sha1
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import combine_jobs  # noqa: E402
import forms_jobs  # noqa: E402
import history_jobs  # noqa: E402
import sql_jobs  # noqa: E402

# Modules holding a group of transforms: see combine_jobs.
GROUPS = [combine_jobs, sql_jobs, history_jobs, forms_jobs]
HERE = Path(__file__).resolve().parent
ESTATE = "bus"
ORG = "Bus Co"
REPO = "A5BUSCO1"
FLOW = "FL_BUS_DAILY"
FLOW_DESC = "Bus warehouse daily load RAW to MART"
META_SERVER = "meta.bus.example"
W = 76
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_seq: dict[str, int] = {}


def b36(n: int, width: int) -> str:
    s = ""
    while n:
        n, r = divmod(n, 36)
        s = B36[r] + s
    return s.rjust(width, "0")


def oid(kind: str) -> str:
    _seq[kind] = _seq.get(kind, 0) + 1
    return f"{REPO}.{kind}{b36(_seq[kind], 6)}"


# --------------------------------------------------------------------------
# Columns, libraries, tables
# --------------------------------------------------------------------------
COLS: dict[str, tuple[str, int, str]] = {}
for _line in (
    """
VEHICLE_REF C 20
RECORDED_AT_TS N 8 DATETIME20.
LINE_REF C 30
LATITUDE N 8 11.6
LONGITUDE N 8 11.6
BEARING N 8 5.1
OPERATOR_REF C 10
DIRECTION_REF C 10
JOURNEY_REF C 40
ORIGIN_REF C 12
ORIGIN_NAME C 80
DESTINATION_REF C 12
DESTINATION_NAME C 80
ORIGIN_AIMED_DEP_TS N 8 DATETIME20.
DEST_AIMED_ARR_TS N 8 DATETIME20.
BLOCK_REF C 20
SERVICE_DT N 8 DATE9.
ROUTE_ID C 20
AGENCY_ID C 10
ROUTE_SHORT_NAME C 30
ROUTE_LONG_NAME C 120
ROUTE_TYPE N 8 ROUTETYPE.
LINE_NUMBER C 30
LINE_NAME C 120
TRIP_ID C 40
SERVICE_ID C 20
TRIP_HEADSIGN C 80
DIRECTION_ID N 8 1.
BLOCK_ID C 20
VEHICLE_JOURNEY_CODE C 20
STOP_ID C 12
STOP_SEQUENCE N 8 4.
ARRIVAL_TIME C 8
DEPARTURE_TIME C 8
TIMEPOINT N 8 1.
MONDAY N 8 1.
TUESDAY N 8 1.
WEDNESDAY N 8 1.
THURSDAY N 8 1.
FRIDAY N 8 1.
SATURDAY N 8 1.
SUNDAY N 8 1.
START_DATE N 8 DATE9.
END_DATE N 8 DATE9.
OPERATING_DAYS C 7
ATCO_CODE C 12
NAPTAN_CODE C 12
COMMON_NAME C 80
STOP_NAME C 80
LOCALITY_NAME C 60
STOP_TYPE C 3
STOP_STATUS C 10
NOC_CODE C 10
OPERATOR_NAME C 80
LICENCE_NAME C 80
TRANSPORT_MODE C 20
TRAFFIC_REGION C 40
ERROR_REASON C 80
LOAD_DTTM N 8 DATETIME20.
RECORD_DIGEST C 32
VALID_FROM_DTTM N 8 DATETIME20.
VALID_TO_DTTM N 8 DATETIME20.
CURRENT_IND C 1
STOP_VERSION_ID N 8 11.
LINE_VERSION_ID N 8 11.
SCHED_DEP_TIME C 8
SCHED_ARR_TIME C 8
CALL_COUNT N 8 -
JOURNEY_ID C 60
SEGMENT_KM N 8 BEST12.
FIRST_PING_TS N 8 DTDATE9.
OBSERVED_ARR_TS N 8 TOD8.
DISTANCE_KM N 8 COMMA12.2
PING_COUNT N 8 -
DATE_SK N 8 8.
CALENDAR_DT N 8 DATE9.
CAL_YEAR N 8 4.
CAL_MONTH N 8 2.
YEAR_MONTH C 7
DAY_NAME C 9
DAY_TYPE C 8
IS_WEEKEND C 1
OPERATOR_SK N 8 11.
LINE_SK N 8 11.
STOP_SK N 8 11.
DEST_STOP_SK N 8 11.
DELAY_MINS N 8 8.1
JOURNEY_COUNT N 8 8.
VEHICLE_COUNT N 8 6.
ON_TIME_JOURNEYS N 8 8.
ON_TIME_PCT N 8 5.1
AVG_DELAY_MINS N 8 8.1
""".strip().splitlines()
    + [line for g in GROUPS for line in g.COLS.strip().splitlines()]
):
    _n, _t, _l, *_f = _line.split()
    assert _n not in COLS, ("defined twice", _n)
    # "-" is a column with no format at all
    _fmt = _f[0] if _f else f"${_l}."
    COLS[_n] = (_t, int(_l), "" if _fmt == "-" else _fmt)

# What each numeric format above means, written by hand from the table of
# #209. A CHAR column is text whatever its format; "" and any format not
# named here (BEST12., TOD8., a user format) give no kind.
NUMERIC_KINDS = {
    "DATE9.": "date",
    "date9.": "date",
    "DATETIME20.": "datetime",
    "DTDATE9.": "datetime",
    "1.": "number",
    "2.": "number",
    "4.": "number",
    "5.1": "number",
    "6.": "number",
    "8.": "number",
    "8.1": "number",
    "11.": "number",
    "11.6": "number",
    "COMMA12.2": "number",
}


def kind_of(col: str) -> str | None:
    typ, _, fmt = COLS[col]
    return "text" if typ == "C" else NUMERIC_KINDS.get(fmt)


LIBS = {
    "VEHSRC": (
        "Bus Vehicle Location",
        "LIBNAME VEHSRC ORACLE  PATH=busavl  SCHEMA=AVL  "
        'AUTHDOMAIN="BusAVLAuth" ;',
        f"/{ORG}/Data/Source/AVL",
    ),
    "TTSRC": (
        "Bus Timetable",
        "LIBNAME TTSRC ORACLE  PATH=bustt  SCHEMA=GTFS  "
        'AUTHDOMAIN="BusTTAuth" ;',
        f"/{ORG}/Data/Source/GTFS",
    ),
    "RAW": (
        "Bus Raw",
        'LIBNAME RAW BASE "/sasdata/bus/raw";',
        f"/{ORG}/Data/RAW",
    ),
    "STG": (
        "Bus Staging",
        'LIBNAME STG BASE "/saswork/bus/stg";',
        f"/{ORG}/Data/STG",
    ),
    "ODS": (
        "Bus ODS",
        'LIBNAME ODS BASE "/sasdata/bus/ods";',
        f"/{ORG}/Data/ODS",
    ),
    "MART": (
        "Bus Mart",
        'LIBNAME MART BASE "/sasdata/bus/mart";',
        f"/{ORG}/Data/MART",
    ),
    "MARTDB": (
        "Bus Reporting",
        "LIBNAME MARTDB ORACLE  PATH=busrpt  SCHEMA=RPT  "
        'AUTHDOMAIN="BusRptAuth" ;',
        f"/{ORG}/Data/Reporting",
    ),
}

TABLES: dict[str, dict] = {}


def table(ref: str, cols: str) -> None:
    TABLES[ref] = {"cols": cols.split(), "id": oid("BG")}


FILES = {
    "FILE:STOPS": {
        "path": "/landing/bus/naptan/naptan_stops_&RUN_DATE..csv",
        "cols": "ATCO_CODE NAPTAN_CODE COMMON_NAME LOCALITY_NAME LATITUDE "
        "LONGITUDE STOP_TYPE STOP_STATUS".split(),
        "id": oid("BH"),
        "name": "naptan_stops_daily",
    },
    "FILE:OPERATORS": {
        "path": "/landing/bus/reference/noc_operators.csv",
        "cols": "NOC_CODE OPERATOR_NAME LICENCE_NAME TRANSPORT_MODE "
        "TRAFFIC_REGION".split(),
        "id": oid("BH"),
        "name": "noc_operators",
    },
}

SOURCES = {
    "VEHSRC.VEHICLE_ACTIVITY": "VEHICLE_REF RECORDED_AT_TS LINE_REF "
    "LATITUDE LONGITUDE BEARING OPERATOR_REF DIRECTION_REF JOURNEY_REF "
    "ORIGIN_REF ORIGIN_NAME DESTINATION_REF DESTINATION_NAME "
    "ORIGIN_AIMED_DEP_TS DEST_AIMED_ARR_TS BLOCK_REF",
    "TTSRC.ROUTES": "ROUTE_ID AGENCY_ID ROUTE_SHORT_NAME ROUTE_LONG_NAME "
    "ROUTE_TYPE",
    "TTSRC.TRIPS": "TRIP_ID ROUTE_ID SERVICE_ID TRIP_HEADSIGN DIRECTION_ID "
    "BLOCK_ID VEHICLE_JOURNEY_CODE",
    "TTSRC.STOP_TIMES": "TRIP_ID STOP_SEQUENCE STOP_ID ARRIVAL_TIME "
    "DEPARTURE_TIME TIMEPOINT",
    "TTSRC.CALENDAR": "SERVICE_ID MONDAY TUESDAY WEDNESDAY THURSDAY FRIDAY "
    "SATURDAY SUNDAY START_DATE END_DATE",
}
for _r, _c in SOURCES.items():
    table(_r, _c)
    table("RAW." + _r.split(".")[1], _c + " LOAD_DTTM")
table("RAW.NAPTAN_STOPS", " ".join(FILES["FILE:STOPS"]["cols"]) + " LOAD_DTTM")
table(
    "RAW.NOC_OPERATORS",
    " ".join(FILES["FILE:OPERATORS"]["cols"]) + " LOAD_DTTM",
)

table(
    "STG.VEHICLE_PINGS",
    "VEHICLE_REF RECORDED_AT_TS SERVICE_DT LINE_REF LATITUDE LONGITUDE "
    "BEARING OPERATOR_REF DIRECTION_REF JOURNEY_REF ORIGIN_REF "
    "DESTINATION_REF DEST_AIMED_ARR_TS BLOCK_REF LOAD_DTTM",
)
table(
    "STG.PINGS_REJECTED",
    "VEHICLE_REF RECORDED_AT_TS LATITUDE LONGITUDE OPERATOR_REF LOAD_DTTM",
)
table(
    "STG.STOPS",
    "ATCO_CODE NAPTAN_CODE STOP_NAME LOCALITY_NAME LATITUDE LONGITUDE "
    "STOP_TYPE",
)
table(
    "STG.OPERATORS",
    "NOC_CODE OPERATOR_NAME LICENCE_NAME TRANSPORT_MODE TRAFFIC_REGION",
)
table("STG.ROUTES", "ROUTE_ID AGENCY_ID LINE_NUMBER LINE_NAME ROUTE_TYPE")
table(
    "STG.TRIPS",
    "TRIP_ID ROUTE_ID LINE_NUMBER SERVICE_ID TRIP_HEADSIGN DIRECTION_ID "
    "BLOCK_ID VEHICLE_JOURNEY_CODE START_DATE END_DATE OPERATING_DAYS",
)
table("STG.TRIP_REJECTS", "TRIP_ID ROUTE_ID SERVICE_ID ERROR_REASON")
table(
    "STG.STOP_TIMES",
    "TRIP_ID STOP_SEQUENCE STOP_ID ARRIVAL_TIME DEPARTURE_TIME TIMEPOINT",
)
table(
    "ODS.OPERATOR",
    "NOC_CODE OPERATOR_NAME LICENCE_NAME TRANSPORT_MODE TRAFFIC_REGION "
    "LOAD_DTTM",
)
table(
    "ODS.STOP",
    "STOP_VERSION_ID ATCO_CODE NAPTAN_CODE STOP_NAME LOCALITY_NAME "
    "LATITUDE LONGITUDE STOP_TYPE RECORD_DIGEST VALID_FROM_DTTM "
    "VALID_TO_DTTM CURRENT_IND",
)
table(
    "ODS.LINE",
    "LINE_VERSION_ID ROUTE_ID NOC_CODE LINE_NUMBER LINE_NAME ROUTE_TYPE "
    "RECORD_DIGEST VALID_FROM_DTTM VALID_TO_DTTM CURRENT_IND",
)
table(
    "ODS.TRIP",
    "TRIP_ID ROUTE_ID SERVICE_ID TRIP_HEADSIGN DIRECTION_ID BLOCK_ID "
    "VEHICLE_JOURNEY_CODE START_DATE END_DATE OPERATING_DAYS "
    "SCHED_DEP_TIME SCHED_ARR_TIME CALL_COUNT LOAD_DTTM",
)
table(
    "ODS.JOURNEY",
    "JOURNEY_ID TRIP_ID VEHICLE_REF OPERATOR_REF SERVICE_DT "
    "DESTINATION_REF DEST_AIMED_ARR_TS FIRST_PING_TS OBSERVED_ARR_TS "
    "DISTANCE_KM PING_COUNT LOAD_DTTM",
)
table(
    "ODS.JOURNEY_PING",
    "JOURNEY_ID VEHICLE_REF RECORDED_AT_TS LATITUDE LONGITUDE BEARING "
    "SEGMENT_KM LOAD_DTTM",
)
table(
    "MART.DIM_DATE",
    "DATE_SK CALENDAR_DT CAL_YEAR CAL_MONTH YEAR_MONTH DAY_NAME DAY_TYPE "
    "IS_WEEKEND",
)
table(
    "MART.DIM_OPERATOR",
    "OPERATOR_SK NOC_CODE OPERATOR_NAME LICENCE_NAME TRAFFIC_REGION",
)
table(
    "MART.DIM_LINE",
    "LINE_SK ROUTE_ID LINE_NUMBER LINE_NAME NOC_CODE OPERATOR_NAME "
    "VALID_FROM_DTTM VALID_TO_DTTM CURRENT_IND",
)
table("MART.DIM_LINE_OPERATOR", "LINE_NUMBER NOC_CODE OPERATOR_NAME")
table(
    "MART.DIM_STOP",
    "STOP_SK ATCO_CODE NAPTAN_CODE STOP_NAME LOCALITY_NAME LATITUDE "
    "LONGITUDE STOP_TYPE",
)
table(
    "MART.FACT_JOURNEY",
    "DATE_SK LINE_SK OPERATOR_SK DEST_STOP_SK JOURNEY_ID TRIP_ID "
    "VEHICLE_REF DEST_AIMED_ARR_TS OBSERVED_ARR_TS DELAY_MINS DISTANCE_KM "
    "PING_COUNT",
)
table(
    "MART.LINE_PUNCTUALITY_DAILY",
    "CALENDAR_DT DAY_TYPE LINE_NUMBER OPERATOR_NAME JOURNEY_COUNT "
    "VEHICLE_COUNT ON_TIME_JOURNEYS ON_TIME_PCT AVG_DELAY_MINS",
)
table("MART.DIM_DAY_TYPE", "DAY_TYPE IS_WEEKEND")
for _g in GROUPS:
    for _r, _c in _g.TABLES.items():
        table(_r, _c)

# --------------------------------------------------------------------------
# Job spec
# --------------------------------------------------------------------------
LOAD = [("LOAD_DTTM", "datetime()")]


def step(kind, src, tgt, maps=None, name=None, **kw):
    return dict(kind=kind, src=src, tgt=tgt, maps=maps or {}, name=name, **kw)


def raw_db(ref, style="Replace", where=None):
    t = ref.split(".")[1]
    return dict(
        name=f"RAW_LOAD_{t}",
        desc=f"Land {LIBS[ref.split('.')[0]][0]} {t.lower()} into RAW",
        steps=[
            step(
                "Extract",
                [ref],
                ["@1"],
                {"@1": SOURCES[ref].split() + LOAD},
                where=where,
                name=f"Extract {t}",
            ),
            step(
                "Table Loader",
                ["@1"],
                [f"RAW.{t}"],
                style=style,
                name=f"Load RAW.{t}",
            ),
        ],
    )


def raw_file(name, desc, ref, tgt, style, precode=None):
    spec = dict(
        name=name,
        desc=desc,
        steps=[
            step(
                "File Reader",
                [ref],
                ["@1"],
                name=f"Read {FILES[ref]['name']} file",
            ),
            step(
                "Table Loader",
                ["@1"],
                [tgt],
                {tgt: LOAD},
                style=style,
                name=f"Load {tgt}",
            ),
        ],
    )
    if precode:
        spec["precode"] = precode
    return spec


def cleanse(name, desc, src, tgt, cols, by, where=None):
    """Extract with cleansing rules, de-duplicate on the key, load."""
    noun = tgt.split(".")[1].lower().replace("_", " ")
    return dict(
        name=name,
        desc=desc,
        steps=[
            step(
                "Extract",
                [src],
                ["@1"],
                {"@1": cols},
                where=where,
                name=f"Cleanse {noun}",
            ),
            step(
                "Sort",
                ["@1"],
                ["@2"],
                by=by,
                nodupkey=True,
                name=f"Dedupe {noun}",
            ),
            step(
                "Table Loader",
                ["@2"],
                [tgt],
                style="Replace",
                name=f"Load {tgt}",
            ),
        ],
    )


JOURNEY_UW = """\
proc sort data = &_INPUT;
   by VEHICLE_REF SERVICE_DT JOURNEY_REF RECORDED_AT_TS;
run;

data &_OUTPUT (keep = JOURNEY_ID VEHICLE_REF RECORDED_AT_TS SERVICE_DT
                      LATITUDE LONGITUDE BEARING OPERATOR_REF TRIP_ID
                      DESTINATION_REF DEST_AIMED_ARR_TS SEGMENT_KM);
   set &_INPUT;
   by VEHICLE_REF SERVICE_DT JOURNEY_REF;
   length JOURNEY_ID $60;
   retain JOURNEY_SEQ PREV_LAT PREV_LON PREV_TS;
   if first.SERVICE_DT then JOURNEY_SEQ = 0;
   /* A new journey ref, or 30 minutes without a ping, cuts a journey */
   if first.JOURNEY_REF or RECORDED_AT_TS - PREV_TS > 1800 then do;
      JOURNEY_SEQ + 1;
      SEGMENT_KM = 0;
   end;
   else do;
      /* Haversine: great-circle km from the previous ping */
      RAD = constant('pi') / 180;
      HAVERSINE = sin((LATITUDE - PREV_LAT) * RAD / 2) ** 2
                  + cos(PREV_LAT * RAD) * cos(LATITUDE * RAD)
                  * sin((LONGITUDE - PREV_LON) * RAD / 2) ** 2;
      SEGMENT_KM = round(2 * 6371 * arsin(sqrt(HAVERSINE)), 0.001);
   end;
   JOURNEY_ID = catx('-', VEHICLE_REF, put(SERVICE_DT, yymmddn8.),
                     JOURNEY_REF, JOURNEY_SEQ);
   PREV_LAT = LATITUDE;
   PREV_LON = LONGITUDE;
   PREV_TS = RECORDED_AT_TS;
run;"""

DATE_UW = """\
data &_OUTPUT;
   attrib DATE_SK     length = 8   format = 8.
          CALENDAR_DT length = 8   format = DATE9.
          CAL_YEAR    length = 8   format = 4.
          CAL_MONTH   length = 8   format = 2.
          YEAR_MONTH  length = $7
          DAY_NAME    length = $9
          DAY_TYPE    length = $8
          IS_WEEKEND  length = $1;
   do CALENDAR_DT = '01JAN2020'd to '31DEC2030'd;
      DATE_SK = input(put(CALENDAR_DT, yymmddn8.), 8.);
      CAL_YEAR = year(CALENDAR_DT);
      CAL_MONTH = month(CALENDAR_DT);
      YEAR_MONTH = put(CALENDAR_DT, yymmd7.);
      DAY_NAME = strip(put(CALENDAR_DT, downame9.));
      /* Timetables run on three day types */
      DAY_TYPE = choosec(weekday(CALENDAR_DT), 'Sunday', 'Weekday',
                         'Weekday', 'Weekday', 'Weekday', 'Weekday',
                         'Saturday');
      IS_WEEKEND = ifc(weekday(CALENDAR_DT) in (1, 7), 'Y', 'N');
      output;
   end;
run;"""

DAY_TYPE_UW = """\
data &_OUTPUT (keep = DAY_TYPE IS_WEEKEND);
   set &_INPUT;
   by DAY_TYPE IS_WEEKEND notsorted;
   if first.IS_WEEKEND then output;
run;"""

# DATE_UW's assignments; CALENDAR_DT is its DO loop index, so undeclared.
CALENDAR = {
    "DATE_SK": "input(put(CALENDAR_DT, yymmddn8.), 8.)",
    "CAL_YEAR": "year(CALENDAR_DT)",
    "CAL_MONTH": "month(CALENDAR_DT)",
    "YEAR_MONTH": "put(CALENDAR_DT, yymmd7.)",
    "DAY_NAME": "strip(put(CALENDAR_DT, downame9.))",
    "DAY_TYPE": "choosec(weekday(CALENDAR_DT), 'Sunday', 'Weekday', "
    "'Weekday', 'Weekday', 'Weekday', 'Weekday', 'Saturday')",
    "IS_WEEKEND": "ifc(weekday(CALENDAR_DT) in (1, 7), 'Y', 'N')",
}

JOBS = [
    # ---------------------------------------------------------------- RAW
    raw_db(
        "VEHSRC.VEHICLE_ACTIVITY",
        "Append",
        where="RECORDED_AT_TS >= intnx('dtday', datetime(), -1)",
    ),
    raw_db("TTSRC.ROUTES"),
    raw_db("TTSRC.TRIPS", "Append"),
    raw_db("TTSRC.STOP_TIMES"),
    raw_db("TTSRC.CALENDAR"),
    raw_file(
        "RAW_LOAD_STOPS",
        "Land the daily NaPTAN stops file",
        "FILE:STOPS",
        "RAW.NAPTAN_STOPS",
        "Append",
        precode="%let RUN_DATE = %sysfunc(today(), yymmddn8.);",
    ),
    raw_file(
        "RAW_LOAD_OPERATORS",
        "Land the NOC operator list",
        "FILE:OPERATORS",
        "RAW.NOC_OPERATORS",
        "Replace",
    ),
    # ---------------------------------------------------------------- STG
    dict(
        name="STG_VEHICLE_PINGS",
        desc="Split usable positions from those outside GB or stale",
        steps=[
            step(
                "Splitter",
                ["RAW.VEHICLE_ACTIVITY"],
                ["@1", "@2"],
                conds=[
                    "LATITUDE between 49.8 and 60.9 and "
                    "LONGITUDE between -8.7 and 1.8 and "
                    "RECORDED_AT_TS >= intnx('dtday', LOAD_DTTM, -1)",
                    None,
                ],
                name="Split by GB box and age",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.VEHICLE_PINGS"],
                {
                    "STG.VEHICLE_PINGS": [
                        ("SERVICE_DT", "datepart(ORIGIN_AIMED_DEP_TS)"),
                        ("OPERATOR_REF", "upcase(strip(OPERATOR_REF))"),
                    ]
                },
                style="Replace",
                name="Load STG.VEHICLE_PINGS",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["STG.PINGS_REJECTED"],
                style="Replace",
                name="Load STG.PINGS_REJECTED",
            ),
        ],
    ),
    cleanse(
        "STG_STOPS",
        "Cleanse today's active NaPTAN stops",
        "RAW.NAPTAN_STOPS",
        "STG.STOPS",
        [
            ("ATCO_CODE", "upcase(strip(ATCO_CODE))"),
            "NAPTAN_CODE",
            ("STOP_NAME", "propcase(strip(COMMON_NAME))"),
            ("LOCALITY_NAME", "propcase(strip(LOCALITY_NAME))"),
            ("LATITUDE", "round(LATITUDE, 0.000001)"),
            ("LONGITUDE", "round(LONGITUDE, 0.000001)"),
            "STOP_TYPE",
        ],
        "ATCO_CODE",
        where="STOP_STATUS = 'active' and datepart(LOAD_DTTM) = today()",
    ),
    cleanse(
        "STG_OPERATORS",
        "Cleanse bus operators",
        "RAW.NOC_OPERATORS",
        "STG.OPERATORS",
        [
            ("NOC_CODE", "upcase(strip(NOC_CODE))"),
            ("OPERATOR_NAME", "strip(OPERATOR_NAME)"),
            ("LICENCE_NAME", "strip(LICENCE_NAME)"),
            ("TRANSPORT_MODE", "propcase(TRANSPORT_MODE)"),
            ("TRAFFIC_REGION", "propcase(strip(TRAFFIC_REGION))"),
        ],
        "NOC_CODE",
        where="upcase(TRANSPORT_MODE) = 'BUS'",
    ),
    dict(
        name="STG_ROUTES",
        desc="Bus routes with their line number",
        # An autocall macro the job's code calls but never defines: only
        # the log shows the DATA step it runs, so its hops are log-only.
        precode="%agency_label(table=STG.ROUTES);",
        log_only=dict(
            macro="agency_label",
            call="%agency_label(table=STG.ROUTES);",
            step="Macro agency_label (log only)",
            code=[
                "data STG.ROUTES;",
                "set RAW.ROUTES (keep = AGENCY_ID);",
                "LINE_NAME = AGENCY_ID;",
                "run;",
            ],
            edges=[
                ("STG.ROUTES.AGENCY_ID", "RAW.ROUTES.AGENCY_ID"),
                ("STG.ROUTES.LINE_NAME", "RAW.ROUTES.AGENCY_ID"),
            ],
        ),
        steps=[
            step(
                "Extract",
                ["RAW.ROUTES"],
                ["@1"],
                {
                    "@1": [
                        "ROUTE_ID",
                        "AGENCY_ID",
                        ("LINE_NUMBER", "upcase(strip(ROUTE_SHORT_NAME))"),
                        ("LINE_NAME", "propcase(strip(ROUTE_LONG_NAME))"),
                        "ROUTE_TYPE",
                    ]
                },
                where="ROUTE_TYPE = 3",
                name="Name the lines",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.ROUTES"],
                style="Replace",
                name="Load STG.ROUTES",
            ),
        ],
    ),
    dict(
        name="STG_TRIPS",
        desc="Today's trips with service days and line",
        steps=[
            step(
                "Join",
                [("RAW.TRIPS", "t"), ("RAW.CALENDAR", "c")],
                ["@1"],
                {
                    "@1": [
                        ("TRIP_ID", "t.TRIP_ID"),
                        ("ROUTE_ID", "t.ROUTE_ID"),
                        ("SERVICE_ID", "t.SERVICE_ID"),
                        ("TRIP_HEADSIGN", "propcase(strip(t.TRIP_HEADSIGN))"),
                        ("DIRECTION_ID", "t.DIRECTION_ID"),
                        ("BLOCK_ID", "t.BLOCK_ID"),
                        ("VEHICLE_JOURNEY_CODE", "t.VEHICLE_JOURNEY_CODE"),
                        ("START_DATE", "c.START_DATE"),
                        ("END_DATE", "c.END_DATE"),
                        (
                            "OPERATING_DAYS",
                            "cats(c.MONDAY, c.TUESDAY, c.WEDNESDAY, "
                            "c.THURSDAY, c.FRIDAY, c.SATURDAY, c.SUNDAY)",
                        ),
                    ]
                },
                join="{0} as t\n      inner join {1} as c\n"
                "         on t.SERVICE_ID = c.SERVICE_ID",
                where="datepart(t.LOAD_DTTM) = today()",
                name="Join trips to calendar",
            ),
            step(
                "Lookup",
                ["@1", "STG.ROUTES"],
                ["@2", "STG.TRIP_REJECTS"],
                {
                    "@2": [
                        "TRIP_ID",
                        "ROUTE_ID",
                        ("LINE_NUMBER", "strip(LINE_NUMBER)"),
                        "SERVICE_ID",
                        "TRIP_HEADSIGN",
                        "DIRECTION_ID",
                        "BLOCK_ID",
                        "VEHICLE_JOURNEY_CODE",
                        "START_DATE",
                        "END_DATE",
                        "OPERATING_DAYS",
                    ],
                    "STG.TRIP_REJECTS": [
                        "TRIP_ID",
                        "ROUTE_ID",
                        "SERVICE_ID",
                        ("ERROR_REASON", "'ROUTE_ID not in the timetable'"),
                    ],
                },
                key="ROUTE_ID",
                ret=["LINE_NUMBER"],
                name="Lookup trip line",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["STG.TRIPS"],
                style="Replace",
                name="Load STG.TRIPS",
            ),
        ],
    ),
    cleanse(
        "STG_STOP_TIMES",
        "Cleanse scheduled stop times",
        "RAW.STOP_TIMES",
        "STG.STOP_TIMES",
        [
            "TRIP_ID",
            "STOP_SEQUENCE",
            ("STOP_ID", "upcase(strip(STOP_ID))"),
            "ARRIVAL_TIME",
            "DEPARTURE_TIME",
            ("TIMEPOINT", "coalesce(TIMEPOINT, 1)"),
        ],
        "TRIP_ID STOP_SEQUENCE",
        where="STOP_ID is not missing",
    ),
    # ---------------------------------------------------------------- ODS
    dict(
        name="ODS_OPERATOR",
        desc="Upsert every NOC operator, all modes",
        steps=[
            step(
                "Extract",
                ["RAW.NOC_OPERATORS"],
                ["@1"],
                {
                    "@1": [
                        ("NOC_CODE", "upcase(strip(NOC_CODE))"),
                        ("OPERATOR_NAME", "strip(OPERATOR_NAME)"),
                        ("LICENCE_NAME", "strip(LICENCE_NAME)"),
                        ("TRANSPORT_MODE", "propcase(TRANSPORT_MODE)"),
                        ("TRAFFIC_REGION", "propcase(strip(TRAFFIC_REGION))"),
                    ]
                    + LOAD
                },
                where="datepart(LOAD_DTTM) = today()",
                name="Extract today's operators",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["ODS.OPERATOR"],
                style="Update/Insert",
                keys=["NOC_CODE"],
                name="Upsert ODS.OPERATOR",
            ),
        ],
    ),
    dict(
        name="ODS_STOP",
        desc="Stop history (type 2)",
        steps=[
            step(
                "SCD Type 2 Loader",
                ["STG.STOPS"],
                ["ODS.STOP"],
                bk="ATCO_CODE",
                vkey="STOP_VERSION_ID",
                type2=[
                    "NAPTAN_CODE",
                    "STOP_NAME",
                    "LOCALITY_NAME",
                    "LATITUDE",
                    "LONGITUDE",
                    "STOP_TYPE",
                ],
                name="SCD2 ODS.STOP",
            ),
        ],
    ),
    dict(
        name="ODS_LINE",
        desc="Line history with its operator (type 2)",
        steps=[
            step(
                "Extract",
                ["STG.ROUTES"],
                ["@1"],
                {
                    "@1": [
                        "ROUTE_ID",
                        ("NOC_CODE", "upcase(strip(AGENCY_ID))"),
                        "LINE_NUMBER",
                        "LINE_NAME",
                        "ROUTE_TYPE",
                    ]
                },
                name="Key lines by operator",
            ),
            step(
                "Lookup",
                ["@1", "STG.OPERATORS"],
                ["@2"],
                {
                    "@2": [
                        "ROUTE_ID",
                        "NOC_CODE",
                        "LINE_NUMBER",
                        (
                            "LINE_NAME",
                            "coalescec(LINE_NAME, OPERATOR_NAME)",
                        ),
                        "ROUTE_TYPE",
                    ]
                },
                key="NOC_CODE",
                ret=["OPERATOR_NAME"],
                name="Lookup line operator",
            ),
            step(
                "SCD Type 2 Loader",
                ["@2"],
                ["ODS.LINE"],
                bk="ROUTE_ID",
                vkey="LINE_VERSION_ID",
                type2=["NOC_CODE", "LINE_NUMBER", "LINE_NAME", "ROUTE_TYPE"],
                name="SCD2 ODS.LINE",
            ),
        ],
    ),
    dict(
        name="ODS_TRIP",
        desc="Upsert scheduled trips with their first and last call",
        steps=[
            step(
                "Join",
                [("STG.TRIPS", "t"), ("STG.STOP_TIMES", "s")],
                ["@1"],
                {
                    "@1": [
                        ("TRIP_ID", "t.TRIP_ID"),
                        ("ROUTE_ID", "t.ROUTE_ID"),
                        ("SERVICE_ID", "t.SERVICE_ID"),
                        ("TRIP_HEADSIGN", "t.TRIP_HEADSIGN"),
                        ("DIRECTION_ID", "t.DIRECTION_ID"),
                        ("BLOCK_ID", "t.BLOCK_ID"),
                        ("VEHICLE_JOURNEY_CODE", "t.VEHICLE_JOURNEY_CODE"),
                        ("START_DATE", "t.START_DATE"),
                        ("END_DATE", "t.END_DATE"),
                        ("OPERATING_DAYS", "t.OPERATING_DAYS"),
                        ("SCHED_DEP_TIME", "min(s.DEPARTURE_TIME)"),
                        ("SCHED_ARR_TIME", "max(s.ARRIVAL_TIME)"),
                        ("CALL_COUNT", "count(s.STOP_SEQUENCE)"),
                        ("LOAD_DTTM", "datetime()"),
                    ]
                },
                join="{0} as t\n      inner join {1} as s\n"
                "         on t.TRIP_ID = s.TRIP_ID",
                group="t.TRIP_ID, t.ROUTE_ID, t.SERVICE_ID, "
                "t.TRIP_HEADSIGN, t.DIRECTION_ID, t.BLOCK_ID, "
                "t.VEHICLE_JOURNEY_CODE, t.START_DATE, t.END_DATE, "
                "t.OPERATING_DAYS",
                name="Attach calls to trips",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["ODS.TRIP"],
                style="Update/Insert",
                keys=["TRIP_ID"],
                name="Upsert ODS.TRIP",
            ),
        ],
    ),
    dict(
        name="ODS_JOURNEY",
        desc="Cut pings into observed journeys matched to trips",
        steps=[
            step(
                "Join",
                [("STG.VEHICLE_PINGS", "p"), ("ODS.TRIP", "t")],
                ["@1"],
                {
                    "@1": [
                        ("VEHICLE_REF", "p.VEHICLE_REF"),
                        ("RECORDED_AT_TS", "p.RECORDED_AT_TS"),
                        ("SERVICE_DT", "p.SERVICE_DT"),
                        ("LATITUDE", "p.LATITUDE"),
                        ("LONGITUDE", "p.LONGITUDE"),
                        ("BEARING", "p.BEARING"),
                        ("OPERATOR_REF", "p.OPERATOR_REF"),
                        ("JOURNEY_REF", "p.JOURNEY_REF"),
                        ("DESTINATION_REF", "p.DESTINATION_REF"),
                        ("DEST_AIMED_ARR_TS", "p.DEST_AIMED_ARR_TS"),
                        ("TRIP_ID", "t.TRIP_ID"),
                    ]
                },
                join="{0} as p\n      left join {1} as t\n"
                "         on p.JOURNEY_REF = t.VEHICLE_JOURNEY_CODE\n"
                "        and p.SERVICE_DT between t.START_DATE "
                "and t.END_DATE",
                name="Match pings to trips",
            ),
            step(
                "User Written",
                ["@1"],
                ["@2"],
                {
                    "@2": [
                        (
                            "JOURNEY_ID",
                            "catx('-', VEHICLE_REF, "
                            "put(SERVICE_DT, yymmddn8.), JOURNEY_REF, "
                            "JOURNEY_SEQ)",
                        ),
                        "VEHICLE_REF",
                        "RECORDED_AT_TS",
                        "SERVICE_DT",
                        "LATITUDE",
                        "LONGITUDE",
                        "BEARING",
                        "OPERATOR_REF",
                        "TRIP_ID",
                        "DESTINATION_REF",
                        "DEST_AIMED_ARR_TS",
                        (
                            "SEGMENT_KM",
                            "round(2 * 6371 * arsin(sqrt(HAVERSINE)), 0.001)",
                        ),
                    ]
                },
                code=JOURNEY_UW,
                reads={
                    "JOURNEY_ID": [
                        "VEHICLE_REF",
                        "SERVICE_DT",
                        "JOURNEY_REF",
                        "RECORDED_AT_TS",
                    ],
                    "SEGMENT_KM": [
                        "RECORDED_AT_TS",
                        "VEHICLE_REF",
                        "SERVICE_DT",
                        "JOURNEY_REF",
                        "LATITUDE",
                        "LONGITUDE",
                    ],
                },
                name="Cut pings into journeys",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["ODS.JOURNEY_PING"],
                {"ODS.JOURNEY_PING": LOAD},
                style="Append",
                name="Load ODS.JOURNEY_PING",
            ),
            step(
                "Join",
                [("@2", "g")],
                ["@3"],
                {
                    "@3": [
                        ("JOURNEY_ID", "g.JOURNEY_ID"),
                        ("TRIP_ID", "g.TRIP_ID"),
                        ("VEHICLE_REF", "g.VEHICLE_REF"),
                        ("OPERATOR_REF", "g.OPERATOR_REF"),
                        ("SERVICE_DT", "g.SERVICE_DT"),
                        ("DESTINATION_REF", "g.DESTINATION_REF"),
                        ("DEST_AIMED_ARR_TS", "g.DEST_AIMED_ARR_TS"),
                        ("FIRST_PING_TS", "min(g.RECORDED_AT_TS)"),
                        ("OBSERVED_ARR_TS", "max(g.RECORDED_AT_TS)"),
                        ("DISTANCE_KM", "sum(g.SEGMENT_KM)"),
                        ("PING_COUNT", "count(g.RECORDED_AT_TS)"),
                        ("LOAD_DTTM", "datetime()"),
                    ]
                },
                join="{0} as g",
                group="g.JOURNEY_ID, g.TRIP_ID, g.VEHICLE_REF, "
                "g.OPERATOR_REF, g.SERVICE_DT, g.DESTINATION_REF, "
                "g.DEST_AIMED_ARR_TS",
                name="Summarise journeys",
            ),
            step(
                "Table Loader",
                ["@3"],
                ["ODS.JOURNEY"],
                style="Update/Insert",
                keys=["JOURNEY_ID"],
                name="Upsert ODS.JOURNEY",
            ),
        ],
    ),
    # --------------------------------------------------------------- MART
    dict(
        name="MART_DIM_DATE",
        desc="Calendar dimension with timetable day types",
        steps=[
            step(
                "User Written",
                [],
                ["@1"],
                {
                    "@1": [
                        (c, CALENDAR.get(c))
                        for c in TABLES["MART.DIM_DATE"]["cols"]
                    ]
                },
                code=DATE_UW,
                reads={c: [] for c in CALENDAR},
                name="Generate calendar",
            ),
            step(
                "Join",
                [("@1", "d")],
                ["@2"],
                {
                    "@2": [
                        (c, f"d.{c}") for c in TABLES["MART.DIM_DATE"]["cols"]
                    ]
                },
                join="{0} as d",
                name="Pass calendar through",
            ),
            step(
                "Join",
                [("@2", "e")],
                ["@3"],
                {
                    "@3": [
                        (c, f"e.{c}") for c in TABLES["MART.DIM_DATE"]["cols"]
                    ]
                },
                join="{0} as e",
                name="Pass calendar through again",
            ),
            step(
                "Table Loader",
                ["@3"],
                ["MART.DIM_DATE"],
                style="Replace",
                name="Load MART.DIM_DATE",
            ),
        ],
    ),
    dict(
        name="MART_DIM_OPERATOR",
        desc="Bus operator dimension",
        steps=[
            step(
                "Sort",
                ["ODS.OPERATOR"],
                ["@1"],
                by="NOC_CODE",
                name="Order operators",
            ),
            step(
                "Extract",
                ["RAW.NOC_OPERATORS"],
                ["@1"],
                {"@1": TABLES["ODS.OPERATOR"]["cols"]},
                name="Add operators not yet in ODS",
            ),
            step(
                "Join",
                [("@1", "m")],
                ["@2"],
                {
                    "@2": [
                        (c, f"m.{c}") for c in TABLES["ODS.OPERATOR"]["cols"]
                    ]
                },
                join="{0} as m",
                name="Merge operator sources",
            ),
            step(
                "Extract",
                ["@2"],
                ["@3"],
                {
                    "@3": [
                        ("OPERATOR_SK", "monotonic()"),
                        "NOC_CODE",
                        "OPERATOR_NAME",
                        "LICENCE_NAME",
                        "TRAFFIC_REGION",
                    ]
                },
                where="TRANSPORT_MODE = 'Bus'",
                name="Shape operator dimension",
            ),
            step(
                "Table Loader",
                ["@3"],
                ["MART.DIM_OPERATOR"],
                style="Replace",
                name="Load MART.DIM_OPERATOR",
            ),
        ],
    ),
    dict(
        name="MART_DIM_LINE",
        desc="Line dimension",
        steps=[
            step(
                "Join",
                [("ODS.LINE", "l"), ("ODS.OPERATOR", "o")],
                ["@1", "@2"],
                {
                    "@2": [
                        ("LINE_NUMBER", "l.LINE_NUMBER"),
                        ("NOC_CODE", "l.NOC_CODE"),
                        (
                            "OPERATOR_NAME",
                            "coalescec(o.OPERATOR_NAME, 'Unknown')",
                        ),
                    ],
                    "@1": [
                        ("LINE_SK", "l.LINE_VERSION_ID"),
                        ("ROUTE_ID", "l.ROUTE_ID"),
                        ("LINE_NUMBER", "l.LINE_NUMBER"),
                        ("LINE_NAME", "l.LINE_NAME"),
                        ("NOC_CODE", "l.NOC_CODE"),
                        (
                            "OPERATOR_NAME",
                            "coalescec(o.OPERATOR_NAME, 'Unknown')",
                        ),
                        ("VALID_FROM_DTTM", "l.VALID_FROM_DTTM"),
                        ("VALID_TO_DTTM", "l.VALID_TO_DTTM"),
                        ("CURRENT_IND", "l.CURRENT_IND"),
                    ],
                },
                join="{0} as l\n      left join {1} as o\n"
                "         on l.NOC_CODE = o.NOC_CODE",
                name="Attach operator to line",
            ),
            step(
                "Sort",
                ["@1"],
                ["@3"],
                by="LINE_SK",
                name="Order lines",
            ),
            step(
                "Join",
                [("@3", "c")],
                ["@4"],
                {
                    "@4": [
                        (c, f"c.{c}") for c in TABLES["MART.DIM_LINE"]["cols"]
                    ]
                },
                join="{0} as c",
                name="Pass lines through",
            ),
            step(
                "Table Loader",
                ["@4"],
                ["MART.DIM_LINE"],
                style="Replace",
                name="Load MART.DIM_LINE",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["MART.DIM_LINE_OPERATOR"],
                style="Replace",
                name="Load MART.DIM_LINE_OPERATOR",
            ),
        ],
    ),
    dict(
        name="MART_DIM_STOP",
        desc="Stop dimension",
        steps=[
            step(
                "Extract",
                ["ODS.STOP"],
                ["@1"],
                {
                    "@1": [
                        "ATCO_CODE",
                        "NAPTAN_CODE",
                        "STOP_NAME",
                        "LOCALITY_NAME",
                        "LATITUDE",
                        "LONGITUDE",
                        "STOP_TYPE",
                    ]
                },
                where="CURRENT_IND = 'Y'",
                name="Shape stop dimension",
            ),
            step(
                "Surrogate Key Generator",
                ["@1", "MART.DIM_STOP"],
                ["@2"],
                skey="STOP_SK",
                bk="ATCO_CODE",
                name="Assign STOP_SK",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["MART.DIM_STOP"],
                style="Update/Insert",
                keys=["ATCO_CODE"],
                name="Upsert MART.DIM_STOP",
            ),
        ],
    ),
    dict(
        name="MART_FACT_JOURNEY",
        desc="Observed journey fact, delay at the destination",
        steps=[
            step(
                "Join",
                [
                    ("ODS.JOURNEY", "j"),
                    ("ODS.TRIP", "t"),
                    ("MART.DIM_LINE", "l"),
                    ("MART.DIM_OPERATOR", "o"),
                    ("MART.DIM_STOP", "s"),
                    ("MART.DIM_DATE", "d"),
                ],
                ["@1"],
                {
                    "@1": [
                        ("DATE_SK", "coalesce(d.DATE_SK, -1)"),
                        ("LINE_SK", "coalesce(l.LINE_SK, -1)"),
                        ("OPERATOR_SK", "coalesce(o.OPERATOR_SK, -1)"),
                        ("DEST_STOP_SK", "coalesce(s.STOP_SK, -1)"),
                        ("JOURNEY_ID", "j.JOURNEY_ID"),
                        ("TRIP_ID", "j.TRIP_ID"),
                        ("VEHICLE_REF", "j.VEHICLE_REF"),
                        ("DEST_AIMED_ARR_TS", "j.DEST_AIMED_ARR_TS"),
                        ("OBSERVED_ARR_TS", "j.OBSERVED_ARR_TS"),
                        (
                            "DELAY_MINS",
                            "round((j.OBSERVED_ARR_TS - "
                            "j.DEST_AIMED_ARR_TS) / 60, 0.1)",
                        ),
                        ("DISTANCE_KM", "j.DISTANCE_KM"),
                        ("PING_COUNT", "j.PING_COUNT"),
                    ]
                },
                join="{0} as j\n      left join {1} as t\n"
                "         on j.TRIP_ID = t.TRIP_ID\n"
                "      left join {2} as l\n"
                "         on t.ROUTE_ID = l.ROUTE_ID\n"
                "        and j.FIRST_PING_TS between l.VALID_FROM_DTTM "
                "and l.VALID_TO_DTTM\n"
                "      left join {3} as o\n"
                "         on j.OPERATOR_REF = o.NOC_CODE\n"
                "      left join {4} as s\n"
                "         on j.DESTINATION_REF = s.ATCO_CODE\n"
                "      left join {5} as d\n"
                "         on j.SERVICE_DT = d.CALENDAR_DT",
                name="Join journeys to dimensions",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.FACT_JOURNEY"],
                style="Replace",
                name="Load MART.FACT_JOURNEY",
            ),
        ],
    ),
    dict(
        name="MART_LINE_PUNCTUALITY_DAILY",
        desc="Line punctuality at the destination by day",
        steps=[
            step(
                "Join",
                [
                    ("MART.FACT_JOURNEY", "f"),
                    ("MART.DIM_LINE", "l"),
                    ("MART.DIM_DATE", "d"),
                ],
                ["@1"],
                {
                    "@1": [
                        ("CALENDAR_DT", "d.CALENDAR_DT"),
                        ("DAY_TYPE", "d.DAY_TYPE"),
                        ("LINE_NUMBER", "l.LINE_NUMBER"),
                        ("OPERATOR_NAME", "l.OPERATOR_NAME"),
                        ("JOURNEY_COUNT", "count(distinct f.JOURNEY_ID)"),
                        ("VEHICLE_COUNT", "count(distinct f.VEHICLE_REF)"),
                        (
                            "ON_TIME_JOURNEYS",
                            "sum(case when f.DELAY_MINS between -1 and 5.9 "
                            "then 1 else 0 end)",
                        ),
                        (
                            "ON_TIME_PCT",
                            "round(100 * calculated ON_TIME_JOURNEYS / "
                            "calculated JOURNEY_COUNT, 0.1)",
                        ),
                        ("AVG_DELAY_MINS", "round(mean(f.DELAY_MINS), 0.1)"),
                    ]
                },
                join="{0} as f\n      inner join {1} as l\n"
                "         on f.LINE_SK = l.LINE_SK\n"
                "      inner join {2} as d\n"
                "         on f.DATE_SK = d.DATE_SK",
                group="d.CALENDAR_DT, d.DAY_TYPE, l.LINE_NUMBER, "
                "l.OPERATOR_NAME",
                name="Aggregate by line and day",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.LINE_PUNCTUALITY_DAILY"],
                style="Replace",
                name="Load LINE_PUNCTUALITY_DAILY",
            ),
        ],
    ),
    # Deployed without its .sas file: only metadata and the log remain.
    dict(
        name="MART_DIM_DAY_TYPE",
        desc="Timetable day types, one row each",
        metadata_only=True,
        steps=[
            step(
                "User Written",
                ["MART.DIM_DATE"],
                ["@1"],
                {"@1": ["DAY_TYPE", "IS_WEEKEND"]},
                code=DAY_TYPE_UW,
                name="Keep each day type once",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.DIM_DAY_TYPE"],
                style="Replace",
                name="Load MART.DIM_DAY_TYPE",
            ),
        ],
    ),
]
JOBS += [spec for g in GROUPS for spec in g.jobs(step)]
BODIES = {k: f for g in GROUPS for k, f in g.BODIES.items()}
STATEMENTS = {k: p for g in GROUPS for k, p in g.STATEMENTS.items()}
LAYER = {"RAW": "01 RAW", "STG": "02 STG", "ODS": "03 ODS", "MART": "04 MART"}

# --------------------------------------------------------------------------
# Expression -> input columns
# --------------------------------------------------------------------------
KW = set(
    "AS CASE WHEN THEN ELSE END AND OR NOT IN IS NULL LIKE BETWEEN "
    "DISTINCT MISSING NE EQ GT LT GE LE".split()
)


LITERAL = re.compile(r"'[^']*'\w*")


def idents(expr: str) -> list[tuple[str | None, str, bool]]:
    s = LITERAL.sub(" ", expr)
    s = re.sub(r"\$\w+\.", " ", s)
    s = re.sub(r"&\w+\.?", " ", s)
    out = []
    for m in re.finditer(
        r"(calculated\s+)?\b([A-Za-z_]\w*)(?:\.([A-Za-z_]\w*))?\b"
        r"(?!\s*\()(?!\.)",
        s,
        re.I,
    ):
        calc, a, b = m.groups()
        if b:
            out.append((a, b, False))
        elif a.upper() not in KW and a.lower() != "calculated":
            out.append((None, a, bool(calc)))
    return out


def reads(st: dict, col: str, expr: str | None) -> list:
    """The columns a mapping reads: its expression's names, unless the
    step lists them (`reads`), as a User Written step does for a column
    its code derives from retained state the assignment does not name."""
    named = st.get("reads", {}).get(col)
    if named is not None:
        return [(None, c, False) for c in named]
    return idents(expr) if expr else []


# --------------------------------------------------------------------------
# Rendering helpers
# --------------------------------------------------------------------------
def bline(label="", value="", ident=""):
    inner = f"{label:<17}{value}" if label else " " * 17 + value
    return " * " + inner.ljust(W - 4 - len(ident)) + ident + " *"


def tlines(label, entries):
    out = []
    for i, (disp, sasname, ident) in enumerate(entries):
        lab = label if i == 0 else ""
        full = f"{disp} - {sasname}"
        if len(full) + 17 + len(ident) + 1 <= W - 4:
            out.append(bline(lab, full, ident))
        else:
            out.append(bline(lab, f"{disp} -", ident))
            out.append(bline("", f" {sasname}"))
    return out


def attrib(col, informat=False):
    t, ln, fmt = COLS[col]
    dollar = "$" if t == "C" else ""
    s = f"attrib {col} length = {dollar}{ln}"
    if fmt:
        s += f" format = {fmt}"
    if informat:
        inf = (
            "ANYDTDTM19."
            if fmt.startswith("DATETIME")
            else "ANYDTDTE10."
            if fmt.startswith("DATE")
            else fmt
            if t == "C"
            else "BEST32."
        )
        s += f" informat = {inf}"
    return s + f" label = '{col}';"


def sel(col, expr):
    _, ln, fmt = COLS[col]
    tail = (
        f"length = {ln}\n            "
        + (f"format = {fmt}\n            " if fmt else "")
        + f"label = '{col}'"
    )
    if expr == col or expr.endswith("." + col):
        return f"{expr} {tail}"
    return f"({expr}) as {col} {tail}"


class Job:
    def __init__(self, spec: dict, n: int):
        self.spec, self.n = spec, n
        self.name = spec["name"]
        self.layer = self.name.split("_")[0]
        self.id = oid("BY")
        self.work: dict[str, dict] = {}
        self.scratch: dict[str, int] = {}
        self.edges: list[dict] = []  # step-level column edges
        self.reads: list[str] = []
        self.writes: list[str] = []
        self.steps_meta: list[dict] = []
        self.step_kind: dict[str, str] = {}
        self.statement_text: list[dict] = []  # statements that carry hops

    # ---- references -------------------------------------------------------
    def wk(self, ref: str, kind: str, cols: list[str] | None = None):
        if ref not in self.work:
            h = int(sha1(f"{self.name}{ref}".encode()).hexdigest(), 16)
            wname = "W" + b36(h % 36**7, 7)
            self.work[ref] = {
                "name": f"work.{wname}",
                "cols": cols,
                "id": oid("C4"),
                "disp": f"{kind} - work.{wname}",
            }
        elif cols is not None:
            self.work[ref]["cols"] = cols
        return self.work[ref]

    def sas(self, ref):
        if ref.startswith("@"):
            return self.work[ref]["name"]
        if ref.startswith("FILE:"):
            return FILES[ref]["path"]
        return ref

    def cols(self, ref):
        if ref.startswith("@"):
            return self.work[ref]["cols"]
        if ref.startswith("FILE:"):
            return FILES[ref]["cols"]
        return TABLES[ref]["cols"]

    def entry(self, ref):
        if ref.startswith("@"):
            w = self.work[ref]
            return (w["disp"].split(" - ")[0], w["name"], w["id"])
        if ref.startswith("FILE:"):
            f = FILES[ref]
            return (f["name"], f["path"], f["id"])
        lib, t = ref.split(".")
        return (t, ref, TABLES[ref]["id"])

    def node(self, ref, col):
        if ref.startswith("@"):
            return f"~{self.name}:{self.work[ref]['name']}.{col}"
        return f"{ref}.{col}"

    # ---- mappings + lineage ----------------------------------------------
    def maps_for(self, st, tgt, srcs):
        given = st["maps"].get(tgt)
        base = srcs[0] if srcs else None
        if tgt.startswith("@") or st.get("partial"):
            if given is None:
                given = list(self.cols(base))
        else:
            extra = dict(m for m in (given or []) if isinstance(m, tuple))
            given = [
                (c, extra[c]) if c in extra else c for c in TABLES[tgt]["cols"]
            ]
        return [(m, m) if isinstance(m, str) else m for m in given]

    def resolve(self, st, srcs, aliases, maps, sname):
        done: dict[str, list] = {}
        for col, expr in maps:
            if "feeds" in st:
                done[col] = st["feeds"][col]
                continue
            ins = []
            for a, c, calc in reads(st, col, expr):
                if calc:
                    ins += done[c]
                    continue
                if a:
                    ref = aliases[a]
                    assert c in self.cols(ref), (self.name, sname, a, c)
                    ins.append((ref, c))
                    continue
                hit = next((r for r in srcs if c in self.cols(r)), None)
                if hit is None:
                    raise ValueError(f"{self.name}/{sname}: {c} in {expr!r}")
                ins.append((hit, c))
            done[col] = list(dict.fromkeys(ins))
        return done

    def record(self, st, tgt, maps, resolved):
        self.step_kind[st["name"]] = st["kind"]
        for col, expr in maps:
            self.edges.append(
                {
                    "step": st["name"],
                    "to": self.node(tgt, col),
                    "from": [self.node(r, c) for r, c in resolved[col]],
                    "expr": expr,
                }
            )

    # ---- rendering --------------------------------------------------------
    def render(self, when: datetime) -> str:
        sp = self.spec
        if sp.get("program"):
            return self.render_program()
        steps_txt = []
        for st in sp["steps"]:
            steps_txt.append(self.render_step(st))
        lo = sp.get("log_only")
        for to, frm in lo["edges"] if lo else ():
            self.step_kind[lo["step"]] = "Macro"
            self.edges.append(
                {
                    "step": lo["step"],
                    "to": to,
                    "from": [frm],
                    "expr": frm.rsplit(".", 1)[1],
                }
            )
        self.reads = [r for r in dict.fromkeys(self.reads) if r[0] != "@"]
        self.writes = [r for r in dict.fromkeys(self.writes) if r[0] != "@"]
        perf = self.layer in ("RAW", "MART")
        hdr = [
            "/" + "*" * W,
            bline("Job:", self.name, self.id),
            bline("Description:", sp["desc"]),
            bline(),
            bline("Metadata Server:", META_SERVER),
            bline("Port:", "8561"),
            bline("Location:", f"/{ORG}/Jobs/{LAYER[self.layer]}"),
            bline(),
            bline("Server:", "SASApp", f"{REPO}.AS000001"),
            bline(),
        ]
        if self.reads:
            hdr += tlines(
                "Source Tables:", [self.entry(r) for r in self.reads]
            )
        if self.writes:
            hdr += tlines(
                "Target Tables:", [self.entry(r) for r in self.writes]
            )
        hdr += [
            bline(),
            bline(
                "Generated on:",
                when.strftime("%A, %B %-d, %Y %-I:%M:%S %p UTC"),
            ),
            bline("Generated by:", "etl_svc"),
            bline("Version:", "SAS Data Integration Studio 4.905"),
            " " + "*" * W + "/",
        ]
        pre = PRELUDE.format(jid=self.id, job=self.name, meta=META_SERVER)
        if perf:
            pre = pre.replace(
                "/* Setup to capture return codes  */",
                PERF_INIT + "\n/* Setup to capture return codes  */",
            )
        if sp.get("precode"):
            pre += (
                "\n/*---- Start of Pre-Process Code  ----*/\n"
                f"{sp['precode']}\n"
                "/*---- End of Pre-Process Code  ----*/\n"
            )
        tail = "\n%let etls_endTime = %sysfunc(datetime(),datetime.);\n"
        if perf:
            tail += PERF_END
        body = "\n".join(steps_txt)
        if not perf:
            body = re.sub(
                r"\n/\* Runtime statistics macros  \*/\n.*?\n.*?"
                r"\n",
                "\n",
                body,
            )
            body = re.sub(
                r"\n%perfstop\(.*?\n%let etls_recnt=-1;\n", "\n", body
            )
        return "\n".join(hdr) + "\n\n" + pre + "\n" + body + tail

    def render_program(self) -> str:
        """A hand-written program: its code as it is, and the hops and
        Statements its spec gives."""
        out = [f"/* {self.spec['desc']}. Written by hand. */"]
        for n, (code, writes) in enumerate(self.spec["steps"], 1):
            out.append(code)
            name = f"Step {n}"
            for tgt, feeds in writes.items():
                self.writes.append(tgt)
                for col, used in feeds.items():
                    self.reads += [r for r, _ in used]
                    self.edges.append(
                        {
                            "step": name,
                            "to": f"{tgt}.{col}",
                            "from": [f"{r}.{c}" for r, c in used],
                            "expr": col,
                        }
                    )
                self.step_kind[name] = "Program"
                # The Statement is the statement, without what leads to it.
                (text,) = re.findall(
                    r"(?ms)^data .*?^run;|create table [^;]*;", code
                )
                self.statement_text.append(
                    {
                        "step": name,
                        "text": text,
                        "table": tgt,
                        "query_aliases": {},
                    }
                )
        self.reads += self.spec.get("also_reads", [])
        self.reads = list(dict.fromkeys(self.reads))
        self.writes = list(dict.fromkeys(self.writes))
        return "\n\n".join(out) + "\n"

    def render_step(self, st) -> str:
        kind = st["kind"]
        sid = oid("BZ")
        joined = kind == "Join"
        srcs = [s[0] if joined else s for s in st["src"]]
        aliases = {s[1]: s[0] for s in st["src"]} if joined else {}
        for r in srcs:
            self.reads.append(r)
        # create work targets with their columns
        mapsets = {}
        for i, tgt in enumerate(st["tgt"]):
            if tgt.startswith("@"):
                self.wk(tgt, kind)
            if kind == "Surrogate Key Generator":
                maps = [(c, c) for c in self.cols(srcs[0])] + [
                    (st["skey"], st["skey"])
                ]
            elif kind == "SCD Type 2 Loader":
                maps = self.scd2_maps(st, tgt)
            else:
                maps = self.maps_for(st, tgt, srcs)
            if tgt.startswith("@"):
                self.work[tgt]["cols"] = [c for c, _ in maps]
            mapsets[tgt] = maps
        for tgt in st["tgt"]:
            self.writes.append(tgt)
            rs = (
                srcs
                if kind != "Surrogate Key Generator"
                else ([srcs[1]] if False else srcs)
            )
            res = self.resolve(
                st,
                rs
                if kind != "Surrogate Key Generator"
                else self.skg_order(srcs, st),
                aliases,
                mapsets[tgt],
                st["name"],
            )
            self.record(st, tgt, mapsets[tgt], res)

        self.steps_meta.append(
            dict(id=sid, st=st, srcs=srcs, aliases=aliases, mapsets=mapsets)
        )
        ban = [
            "/*" + "=" * (W - 2) + "*",
            bline("Step:", st["name"], sid),
            bline("Transform:", kind),
            bline("Description:", ""),
            bline(),
        ]
        if srcs:
            lab = "Source Tables:" if len(srcs) > 1 else "Source Table:"
            ban += tlines(lab, [self.entry(r) for r in srcs])
        lab = "Target Tables:" if len(st["tgt"]) > 1 else "Target Table:"
        ban += tlines(lab, [self.entry(r) for r in st["tgt"]])
        if kind == "User Written":
            ban += [bline(), bline("User Written:", "SourceCode")]
        ban.append(" *" + "=" * (W - 2) + "*/")

        out = [
            "\n".join(ban),
            "",
            f"%let transformID = %quote({sid});",
            "%let trans_rc = 0;",
            "%let etls_stepStartTime = %sysfunc(datetime(), datetime20.);",
            "",
        ]
        libs = dict.fromkeys(
            r.split(".")[0]
            for r in srcs + st["tgt"]
            if r[0] not in "@F" and "." in r
        )
        for lib in libs:
            out += [
                f"/* Access the data for {LIBS[lib][0]}  */",
                LIBS[lib][1],
                "%rcSet(&syslibrc);",
                "",
            ]
        first = srcs[0] if srcs else None
        if first and not first.startswith("FILE:"):
            nm = self.sas(first)
            out += [
                "%let etls_recnt = 0;",
                "%macro etls_recordCheck;",
                "   %let etls_recCheckExist = %eval(%sysfunc(exist("
                f"{nm}, DATA)) or ",
                f"         %sysfunc(exist({nm}, VIEW)));",
                "",
                "   %if (&etls_recCheckExist) %then",
                "   %do;",
                "      proc sql noprint;",
                f"         select count(*) into :etls_recnt from {nm};",
                "      quit;",
                "   %end;",
                "%mend etls_recordCheck;",
                "%etls_recordCheck;",
                "",
            ]
            out.append(f"%let SYSLAST = %nrquote({nm});")
            out.append("")
        out += [
            "/* Runtime statistics macros  */",
            "%etls_setPerfInit;",
            "%perfstrt(txnname=%BQUOTE(_DISARM|&transformID|"
            f"&syshostname|{kind.replace(' ', '')}), "
            "metrNam6=_DISROWCNT, metrDef6=Count32);",
            "",
        ]
        if kind in BODIES:
            body, rc = BODIES[kind](
                self, st, srcs, mapsets[st["tgt"][0]], COLS
            )
        else:
            body, rc = getattr(
                self, "b_" + kind.replace(" ", "_").replace("/", "_").lower()
            )(st, srcs, mapsets)
        out.append(body)
        data = data_statement(kind, body)
        if kind == "User Written" and srcs:
            # The whole region between DI's markers is the Statement; the
            # generated _INPUT/_OUTPUT assignments are Query aliases.
            self.statement_text.append(
                {
                    "step": st["name"],
                    "text": st["code"],
                    "table": None,
                    "query_aliases": {
                        "_INPUT": self.sas(srcs[0]),
                        "_OUTPUT": self.sas(st["tgt"][0]),
                    },
                    "stored_code": st["code"],
                    "step_id": sid,
                }
            )
        elif data and srcs:
            self.statement_text.append(
                {
                    "step": st["name"],
                    "text": data,
                    "table": None,
                    "query_aliases": {},
                }
            )
        block = block_statement(kind, body, self.sas(st["tgt"][0]))
        if block and srcs:
            self.statement_text.append(
                {
                    "step": st["name"],
                    "text": block,
                    "table": self.sas(st["tgt"][0]),
                    "query_aliases": {},
                }
            )
        for text in re.findall(STATEMENTS.get(kind, "(?!)"), body, re.S):
            self.statement_text.append(
                {
                    "step": st["name"],
                    "text": text,
                    "table": self.sas(st["tgt"][0]),
                    "query_aliases": st.get("query_aliases", {}),
                }
            )
        for text, query_aliases in self.sql_statements(st, body, aliases):
            target = re.match(r"\w+ (?:\w+ )?(\S+)", text)[1]
            self.statement_text.append(
                {
                    "step": st["name"],
                    "text": text,
                    "table": target,
                    "query_aliases": query_aliases,
                }
            )
        last = st["tgt"][0]
        out += [
            "",
            f"%let SYSLAST = {self.sas(last)};",
            "",
            f"%rcSet({rc});",
            "",
            "%perfstop(metrVal6=%sysfunc(max(&etls_recnt,-1)));",
            "%let etls_recnt=-1;",
            "",
            "",
            f"/** Step end {st['name']} **/",
            "",
        ]
        return "\n".join(out)

    def sql_statements(self, st, body, aliases):
        """The SQL statements of a step that its hops come from, each
        with the tables its Query aliases name. Everything else a step's
        PROC SQL does (the Loader's own column map, counts, deletes)
        draws no hop of its own."""
        kind = st["kind"]
        if kind == "Extract":
            found = re.findall(r"create view [^;]*;", body)
            return [(t, {}) for t in found]
        if kind == "Join":
            found = re.findall(r"create table [^;]*;", body)
            return [
                (t, {a: self.sas(r) for a, r in aliases.items()})
                for t in found
            ]
        if kind == "Table Loader" and st["style"] == "Update/Insert":
            (text,) = re.findall(r"insert into [^;]*;", body)
            tgt = self.sas(st["tgt"][0])
            data = self.loader_input
            if data.startswith("&etls_lastTable"):
                data = self.sas(st["src"][0])
            return [(text, {"s": data, "t": tgt})]
        return []

    def skg_order(self, srcs, st):
        return srcs  # the key comes from the target itself (self-read)

    def scd2_maps(self, st, tgt):
        tc = TABLES[tgt]["cols"]
        gen = {
            st["vkey"]: None,
            "VALID_FROM_DTTM": None,
            "VALID_TO_DTTM": None,
            "CURRENT_IND": None,
            "RECORD_DIGEST": "md5(catx('|', " + ", ".join(st["type2"]) + "))",
        }
        return [(c, gen[c]) if c in gen else (c, c) for c in tc]

    def io_macros(self, prefix, refs):
        out = [f"%let {prefix}_count = {len(refs)};"]
        for i, r in enumerate(refs):
            for p in ([prefix] if i == 0 else []) + [f"{prefix}{i + 1}"]:
                eng = "BASE" if r.startswith("@") else engine(r)
                ft = "WorkTable" if r.startswith("@") else "PhysicalTable"
                out += [
                    f"%let {p} = {self.sas(r)};",
                    f"%let {p}_engine = {eng};",
                    f"%let {p}_memtype = DATA;",
                    f"%let {p}_options = %nrquote();",
                    f"%let {p}_alter = %nrquote();",
                    f"%let {p}_type = 1;",
                    f"%let {p}_label = %nrquote();",
                    f"%let {p}_filetype = {ft};",
                ]
                if ft == "PhysicalTable":
                    lib, t = r.split(".")
                    out.append(
                        f"%let {p}_path = %nrquote({LIBS[lib][2]}/"
                        f"{t}%(Table%));"
                    )
                out.append("")
        return out

    # ---- transform bodies -------------------------------------------------
    def b_extract(self, st, srcs, ms):
        tgt = st["tgt"][0]
        t = self.sas(tgt)
        items = ",\n         ".join(sel(c, e) for c, e in ms[tgt])
        where = f"\n      where {st['where']}" if st.get("where") else ""
        lib, mem = t.split(".")
        return (
            f"/*---- Map the columns  ----*/\n"
            f"proc datasets lib = {lib} nolist nowarn memtype = "
            f"(data view);\n   delete {mem};\nquit;\n\n"
            f"%put %str(NOTE: Mapping columns ...);\nproc sql;\n"
            f"   create view {t} as\n      select\n         {items}\n"
            f"   from &SYSLAST{where}\n   ;\nquit;",
            "&sqlrc",
        )

    def b_join(self, st, srcs, ms):
        """One PROC SQL block, a CREATE TABLE statement per target."""
        names = [self.sas(tgt) for tgt in st["tgt"]]
        lib = names[0].split(".")[0]
        assert {n.split(".")[0] for n in names} == {lib}, st["name"]
        frm = st["join"].format(*[self.sas(s) for s in srcs])
        where = f"\n   where\n      {st['where']}" if st.get("where") else ""
        grp = f"\n   group by\n      {st['group']}" if st.get("group") else ""
        deletes = "".join(f"   delete {n.split('.')[1]};\n" for n in names)
        creates = ""
        for tgt, t in zip(st["tgt"], names):
            items = ",\n      ".join(sel(c, e) for c, e in ms[tgt])
            creates += (
                f"   create table {t} as\n   select\n      "
                f"{items}\n   from\n      {frm}{where}{grp}\n   ;\n"
            )
        return (
            f"proc datasets lib = {lib} nolist nowarn memtype = "
            f"(data view);\n{deletes}quit;\n\n"
            f"proc sql;\n{creates}quit;",
            "&sqlrc",
        )

    def b_sort(self, st, srcs, ms):
        t = self.sas(st["tgt"][0])
        dedup = " nodupkey" if st.get("nodupkey") else ""
        return (
            f"proc sort data = &SYSLAST\n          out = {t}{dedup};\n"
            f"   by {st['by']};\nrun;",
            "&syserr",
        )

    def b_file_reader(self, st, srcs, ms):
        f = FILES[srcs[0]]
        t = self.sas(st["tgt"][0])
        attrs = "\n   ".join(attrib(c, True) for c in f["cols"])
        return (
            f'data {t};\n   infile "{f["path"]}"\n'
            f"          lrecl = 32767\n          delimiter = ','\n"
            f"          dsd\n          missover\n          firstobs = 2;"
            f"\n   {attrs}\n   input {' '.join(f['cols'])};\nrun;",
            "&syserr",
        )

    def b_splitter(self, st, srcs, ms):
        outs = [self.sas(t) for t in st["tgt"]]
        keep = " ".join(self.cols(srcs[0]))
        head = "\n     ".join(f"{o} (keep = {keep})" for o in outs)
        lines = []
        for i, (o, c) in enumerate(zip(outs, st["conds"])):
            if c is None:
                lines.append(f"   else output {o};")
            else:
                pre = "if" if i == 0 else "else if"
                lines.append(f"   {pre} ({c}) then output {o};")
        return (
            f"data {head};\n   set &SYSLAST;\n" + "\n".join(lines) + "\nrun;",
            "&syserr",
        )

    def b_table_loader(self, st, srcs, ms):
        tgt = st["tgt"][0]
        t = self.sas(tgt)
        lib, mem = t.split(".")
        maps = ms[tgt]
        ident = all(c == e for c, e in maps)
        attrs = "\n      ".join(attrib(c) for c, _ in maps)
        out = self.io_macros("_INPUT", srcs) + self.io_macros("_OUTPUT", [tgt])
        out += [
            f"%let etls_lib = {lib};",
            f"%let etls_table = {mem};",
            "%let etls_lastTable = &SYSLAST;",
            "",
            "/*---- Create the target table if it does not exist  ----*/",
            "%macro etls_createTarget;",
            f"   %if (%sysfunc(exist({t}, DATA)) eq 0) %then",
            "   %do;",
            f"      %put %str(NOTE: Creating table {t} ...);",
            f"      data {t};",
            f"      {attrs}",
            "         call missing(of _all_);",
            "         stop;",
            "      run;",
            "      %rcSet(&syserr);",
            "   %end;",
            "%mend etls_createTarget;",
            "%etls_createTarget;",
            "",
            "proc sql noprint;",
            f"   select count(*) into :etls_recordsBefore from {t};",
            "quit;",
            "",
        ]
        cols = " ".join(c for c, _ in maps)
        if ident and st["style"] != "Update/Insert":
            data = f"&etls_lastTable (keep = {cols})"
        else:
            v = self.wk(f"#{tgt}", "Mapping")["name"]
            items = ",\n         ".join(sel(c, e) for c, e in maps)
            out += [
                "/*---- Map the columns  ----*/",
                "proc datasets lib = work nolist nowarn memtype = "
                "(data view);",
                f"   delete {v.split('.')[1]};",
                "quit;",
                "",
                "proc sql;",
                f"   create view {v} as",
                "      select",
                f"         {items}",
                "   from &etls_lastTable",
                "   ;",
                "quit;",
                "",
            ]
            data = v
        self.loader_input = data
        style = st["style"]
        if style == "Replace":
            out += [
                "/*---- Replace: truncate then append  ----*/",
                "proc sql;",
                f"   delete from {t};",
                "quit;",
                "",
                f"proc append base = {t}",
                f"            data = {data}",
                "            force;",
                "run;",
            ]
        elif style == "Append":
            out += [
                "/*---- Append to existing  ----*/",
                f"proc append base = {t}",
                f"            data = {data}",
                "            force;",
                "run;",
            ]
        else:
            keys = st["keys"]
            on = " and ".join(f"s.{k} = t.{k}" for k in keys)
            nonkey = [c for c, _ in maps if c not in keys]
            sets = ",\n          ".join(
                f"{c} = (select s.{c} from {data} as s where {on})"
                for c in nonkey
            )
            out += [
                "/*---- Update/Insert by key  ----*/",
                "proc sql;",
                f"   update {t} as t",
                f"      set {sets}",
                f"      where exists (select 1 from {data} as s where {on});",
                f"   insert into {t} ({', '.join(c for c, _ in maps)})",
                "      select " + ", ".join(f"s.{c}" for c, _ in maps),
                f"      from {data} as s",
                f"      where not exists (select 1 from {t} as t where {on});",
                "quit;",
            ]
        out += [
            "",
            "proc sql noprint;",
            f"   select count(*) into :etls_recordsAfter from {t};",
            "quit;",
        ]
        return "\n".join(out), "&syserr"

    def b_lookup(self, st, srcs, ms):
        main = st["tgt"][0]
        exc = st["tgt"][1] if len(st["tgt"]) > 1 else None
        lk = srcs[1]
        out_t = self.sas(main)
        key, ret = st["key"], st["ret"]
        keepm = " ".join(c for c, _ in ms[main])
        head = f"data {out_t} (keep = {keepm})"
        if exc:
            head += (
                f"\n     {self.sas(exc)} (keep = "
                f"{' '.join(c for c, _ in ms[exc])})"
            )
        attrs = "\n   ".join(
            attrib(c) for c, _ in ms[main] if c not in self.cols(srcs[0])
        )
        if exc:
            attrs += "\n   " + attrib("ERROR_REASON")
        maps = "\n   ".join(f"{c} = {e};" for c, e in ms[main] if c != e)
        miss = ", ".join(ret)
        lines = [
            head + ";",
            f"   {attrs}",
            "   if _n_ = 1 then do;",
            f"      /* Build hash object from {self.sas(lk)} */",
            f'      declare hash lookup0(dataset: "{self.sas(lk)}'
            f'(keep = {key} {" ".join(ret)})");',
            f'      lookup0.defineKey("{key}");',
            "      lookup0.defineData("
            + ", ".join(f'"{r}"' for r in ret)
            + ");",
            "      lookup0.defineDone();",
            f"      call missing({miss});",
            "   end;",
            "",
            "   set &SYSLAST end = etls_lastRec;",
            "",
            f"   /* Lookup into {self.sas(lk)} */",
            f"   etls_rc0 = lookup0.find(key: {key});",
        ]
        if exc:
            lines += [
                "   if etls_rc0 ne 0 then do;",
                f"      ERROR_REASON = {dict(ms[exc])['ERROR_REASON']};",
                f"      output {self.sas(exc)};",
                "      return;",
                "   end;",
            ]
        else:
            lines += [
                "   if etls_rc0 ne 0 then",
                f"      call missing({miss});",
            ]
        lines += [
            "",
            "   /*---- Map the columns  ----*/",
            f"   {maps}",
            f"   output {out_t};",
            "run;",
        ]
        return "\n".join(lines), "&syserr"

    def b_user_written(self, st, srcs, ms):
        tgt = st["tgt"][0]
        out = (
            self.io_macros("_INPUT", srcs)
            if srcs
            else ["%let _INPUT_count = 0;", ""]
        )
        out += self.io_macros("_OUTPUT", [tgt])
        for i, (c, e) in enumerate(ms[tgt]):
            t, ln, fmt = COLS[c]
            p = f"%let _OUTPUT1_col{i}"
            ins = [b for _, b, _ in reads(st, c, e)]
            out += [
                f"{p}_name = {c};",
                f"{p}_table = {self.sas(tgt)};",
                f"{p}_length = {ln};",
                f"{p}_type = {t};",
                f"{p}_format = {fmt};",
            ]
            ins = list(dict.fromkeys(ins))
            if ins:
                out.append(f"{p}_input = {ins[0]};")
            # DI numbers several inputs from 1, `_input` repeating the first.
            if len(ins) > 1:
                for j, x in enumerate(ins, 1):
                    out.append(f"{p}_input{j} = {x};")
            out.append(f"{p}_input_count = {len(ins)};")
            if e:
                out.append(f"{p}_exp = %nrquote({e});")
        out += [
            f"%let _OUTPUT1_col_count = {len(ms[tgt])};",
            f"%let _OUTPUT1_keep = {' '.join(c for c, _ in ms[tgt])};",
            "",
            "/*---- Start of User Written Code  ----*/",
            "",
            st["code"],
            "",
            "/*---- End of User Written Code  ----*/",
            "",
            "%rcSet(&syserr);",
        ]
        return "\n".join(out), "&sqlrc"

    def b_scd_type_2_loader(self, st, srcs, ms):
        tgt = st["tgt"][0]
        t = self.sas(tgt)
        bk, vk, t2 = st["bk"], st["vkey"], st["type2"]
        cols = [c for c, _ in ms[tgt]]
        load = [
            c
            for c in cols
            if c
            not in (
                vk,
                "VALID_FROM_DTTM",
                "VALID_TO_DTTM",
                "CURRENT_IND",
                "RECORD_DIGEST",
            )
        ]
        attrs = "\n      ".join(attrib(c) for c in cols)
        # The loader's staging tables are not in the metadata; their
        # column counts, for the log, follow from the code below.
        self.scratch.update(
            {
                "WORK.ETLS_INCOMING": len(load) + 1,
                "WORK.ETLS_CURRENT": 3,
                "WORK.ETLS_NEW": len(load) + 3,
                "WORK.ETLS_CLOSE": 1,
                "WORK.ETLS_INSERT": len(cols),
            }
        )
        out = self.io_macros("_INPUT", srcs) + self.io_macros("_OUTPUT", [tgt])
        out += [
            "/*---- SCD Type 2 Loader  ----*/",
            f"%let etls_scdBusKey = {bk};",
            f"%let etls_scdRetainedKey = {vk};",
            f"%let etls_scdTrackCols = {' '.join(t2)};",
            "%let etls_scdRunDttm = %sysfunc(datetime());",
            "",
            "%macro etls_createTarget;",
            f"   %if (%sysfunc(exist({t}, DATA)) eq 0) %then",
            "   %do;",
            f"      data {t};",
            f"      {attrs}",
            "         call missing(of _all_);",
            "         stop;",
            "      run;",
            "   %end;",
            "%mend etls_createTarget;",
            "%etls_createTarget;",
            "",
            "/* Compute digest of tracked columns for incoming rows */",
            "data work.etls_incoming;",
            f"   set &SYSLAST (keep = {' '.join(load)});",
            "   length RECORD_DIGEST $32;",
            "   RECORD_DIGEST = put(md5(catx('|', "
            + ", ".join(t2)
            + ")), $hex32.);",
            "run;",
            "",
            f"proc sort data = work.etls_incoming; by {bk}; run;",
            "",
            "/* Current versions in the target */",
            "proc sql;",
            "   create table work.etls_current as",
            f"   select {bk}, {vk}, RECORD_DIGEST as etls_tgtDigest",
            f"   from {t}",
            "   where CURRENT_IND = 'Y'",
            f"   order by {bk};",
            "quit;",
            "",
            "data work.etls_new",
            f"     work.etls_close (keep = {vk});",
            "   merge work.etls_incoming (in = etls_inSrc)",
            "         work.etls_current (in = etls_inTgt);",
            f"   by {bk};",
            "   if etls_inSrc and not etls_inTgt then output work.etls_new;",
            "   else if etls_inSrc and RECORD_DIGEST ne etls_tgtDigest "
            "then do;",
            "      output work.etls_close;",
            "      output work.etls_new;",
            "   end;",
            "run;",
            "",
            "/* Close changed versions */",
            "proc sql;",
            f"   update {t}",
            "      set VALID_TO_DTTM = &etls_scdRunDttm - 1,",
            "          CURRENT_IND = 'N'",
            f"      where CURRENT_IND = 'Y' and {vk} in",
            f"         (select {vk} from work.etls_close);",
            "quit;",
            "",
            "/* Generate retained keys and insert new versions */",
            "proc sql noprint;",
            f"   select coalesce(max({vk}), 0) into :etls_maxKey from {t};",
            "quit;",
            "",
            "data work.etls_insert;",
            f"   set work.etls_new (drop = {vk} etls_tgtDigest);",
            "   retain etls_key &etls_maxKey;",
            "   etls_key + 1;",
            f"   {vk} = etls_key;",
            "   VALID_FROM_DTTM = &etls_scdRunDttm;",
            "   VALID_TO_DTTM = '31DEC9999:23:59:59'dt;",
            "   CURRENT_IND = 'Y';",
            "   drop etls_key;",
            "run;",
            "",
            f"proc append base = {t}",
            "            data = work.etls_insert",
            "            force;",
            "run;",
        ]
        return "\n".join(out), "&syserr"

    def b_surrogate_key_generator(self, st, srcs, ms):
        t = self.sas(st["tgt"][0])
        dim = self.sas(srcs[1])
        sk, bk = st["skey"], st["bk"]
        self.scratch["WORK.ETLS_KEYED"] = len(ms[st["tgt"][0]])
        return (
            "\n".join(
                [
                    "/*---- Surrogate Key Generator  ----*/",
                    "%let etls_maxKey = 0;",
                    "%macro etls_getMaxKey;",
                    f"   %if %sysfunc(exist({dim})) %then %do;",
                    "      proc sql noprint;",
                    f"         select coalesce(max({sk}), 0) into :etls_maxKey "
                    f"from {dim};",
                    "      quit;",
                    "   %end;",
                    "%mend etls_getMaxKey;",
                    "%etls_getMaxKey;",
                    "",
                    "proc sql;",
                    "   create table work.etls_keyed as",
                    f"   select s.*, k.{sk}",
                    "   from &SYSLAST as s",
                    f"      left join {dim} as k",
                    f"         on s.{bk} = k.{bk}",
                    f"   order by s.{bk};",
                    "quit;",
                    "",
                    f"data {t};",
                    "   set work.etls_keyed;",
                    "   retain etls_nextKey &etls_maxKey;",
                    f"   if missing({sk}) then do;",
                    "      etls_nextKey + 1;",
                    f"      {sk} = etls_nextKey;",
                    "   end;",
                    "   drop etls_nextKey;",
                    "run;",
                ]
            ),
            "&syserr",
        )


PRELUDE = """\
/* Generate the process id for job  */
%put Process ID: &SYSJOBID;

/* General macro variables  */
%let jobID = %quote({jid});
%let etls_jobName = %nrquote({job});
%let etls_userID = %nrquote(etl_svc);

/* Setup to capture return codes  */
%global job_rc trans_rc sqlrc;
%let sysrc = 0;
%let job_rc = 0;
%let trans_rc = 0;
%let sqlrc = 0;
%let syscc = 0;
%global etls_stepStartTime;
/* initialize syserr to 0 */
data _null_; run;

%macro rcSet(error);
   %if (&error gt &trans_rc) %then
      %let trans_rc = &error;
   %if (&error gt &job_rc) %then
      %let job_rc = &error;
%mend rcSet;

%macro rcSetDS(error);
   if &error gt input(symget('trans_rc'),12.) then
      call symput('trans_rc',trim(left(put(&error,12.))));
   if &error gt input(symget('job_rc'),12.) then
      call symput('job_rc',trim(left(put(&error,12.))));
%mend rcSetDS;

/* Create metadata macro variables */
%let IOMServer      = %nrquote(SASApp);
%let metaPort       = %nrquote(8561);
%let metaServer     = %nrquote({meta});

/* Setup for capturing job status  */
%let etls_startTime = %sysfunc(datetime(),datetime.);
%let etls_recordsBefore = 0;
%let etls_recordsAfter = 0;
%let etls_lib = 0;
%let etls_table = 0;

%global etls_debug;
%macro etls_setDebug;
   %if %str(&etls_debug) ne 0 %then
      OPTIONS MPRINT%str(;);
%mend;
%etls_setDebug;
"""

PERF_INIT = """\
%global applName;
data _null_;
applName="SAS Data Integration Studio";
call symput('applName',%nrstr(applName));
run;

/* Performance Statistics require ARM_PROC sub-system   */
%macro etls_startPerformanceStats;
   %log4sas();
   options armagent=log4sas armsubsys=(ARM_PROC);
   %perfinit(applname="&applName");
%mend;
%etls_startPerformanceStats;
"""

PERF_END = """
/* Turn off performance statistics collection  */
data _null_;
   if "&_perfinit" eq "1" then
      call execute('%perfend;');
run;
"""


# --------------------------------------------------------------------------
# Lineage collapse, flow, self-check
# --------------------------------------------------------------------------
def data_statement(kind: str, body: str) -> str | None:
    """The DATA step of a step's code that the parser reads its hops from:
    a Splitter and a Lookup are one DATA step; an SCD Type 2 Loader's
    columns come from the one that digests the incoming rows."""
    if kind in ("Splitter", "Lookup"):
        return body
    if kind == "SCD Type 2 Loader":
        start = body.index("data work.etls_incoming;")
        return body[start : body.index("\nrun;", start) + len("\nrun;")]
    return None


def block_statement(kind: str, body: str, target: str) -> str | None:
    """The PROC or DATA block a step's non-SQL hops come from: a Sort, a
    File Reader, a Surrogate Key Generator's keyed copy or a loader's
    PROC APPEND is one Statement, the whole block."""
    if kind in ("Sort", "File Reader"):
        return body
    if kind == "Surrogate Key Generator":
        start = body.index(f"data {target};")
    elif kind == "Table Loader" and "proc append" in body:
        start = body.index("proc append")
    else:
        return None
    return body[start : body.index("\nrun;", start) + len("\nrun;")]


def real_tables_behind(job: Job, table: str) -> list[str]:
    """The persistent tables a WORK table's columns trace back to."""
    prefix = f"~{job.name}:{table}."
    back: dict[str, set[str]] = {}
    for e in job.edges:
        back.setdefault(e["to"], set()).update(e["from"])
    real: set[str] = set()
    seen: set[str] = set()
    todo = [n for n in back if n.startswith(prefix)]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        for p in back.get(n, ()):
            if p.startswith("~"):
                todo.append(p)
            else:
                real.add(p.rsplit(".", 1)[0])
    return sorted(real)


def locate_statements(job: Job, placed: str) -> list[dict]:
    """Each such statement with the lines it occupies in the job's file."""
    found = []
    for st in job.statement_text:
        text = _clean(st["text"]).rstrip("\n")
        if job.spec.get("metadata_only"):
            if "stored_code" not in st:
                continue
            start = 1
        else:
            assert placed.count(text) == 1, (job.name, st["step"])
            start = placed.count("\n", 0, placed.index(text)) + 1
        found.append(
            {
                "step": st["step"],
                "start_line": start,
                "end_line": start + text.count("\n"),
                "table": st["table"],
                "query_aliases": st["query_aliases"],
                **(
                    {"stored_code": st["stored_code"]}
                    if "stored_code" in st
                    else {}
                ),
                **(
                    {"metadata_object_id": st["step_id"]}
                    if "step_id" in st and job.spec.get("metadata_only")
                    else {}
                ),
                "resolves_to": {
                    alias: real_tables_behind(job, table)
                    for alias, table in st["query_aliases"].items()
                    if table.lower().startswith("work.")
                },
            }
        )
    return found


def collapse(job: Job) -> list[dict]:
    """Job-level column edges: persistent targets <- persistent sources."""
    back: dict[str, set[str]] = {}
    for e in job.edges:
        back.setdefault(e["to"], set()).update(e["from"])

    def roots(n):
        if not n.startswith("~"):
            return {n}
        return set().union(set(), *(roots(p) for p in back.get(n, ())))

    res = []
    for e in job.edges:
        if e["to"].startswith("~"):
            continue
        res.append(
            {
                "to": e["to"],
                "from": sorted(
                    set().union(*[roots(p) for p in e["from"]])
                    if e["from"]
                    else set()
                ),
            }
        )
    return res


def trigger_of(pre: list[str]) -> tuple[str, str]:
    """Raw trigger text and type for a job with these predecessors."""
    if pre:
        return " AND ".join(f"done({p})" for p in pre), "dependency"
    return "time(02:00)", "time"


def flow_xml(jobs: list[Job], deps: dict[str, list[str]]) -> tuple[str, str]:
    flow_id, act_id = oid("C6"), oid("C7")
    step_ids = {j.name: oid("C8") for j in jobs}
    req = f"""\
<GetMetadataObjects>
  <Reposid>A0000001.{REPO}</Reposid>
  <Type>JFJob</Type>
  <Objects/>
  <NS>SAS</NS>
  <!-- 388 = OMI_GET_METADATA(256) + OMI_XMLSELECT(128) + OMI_TEMPLATE(4) -->
  <Flags>388</Flags>
  <Options>
    <XMLSelect search="JFJob[@PublicType='DeployedFlow'][@Name='{FLOW}']"/>
    <Templates>
      <JFJob Id="" Name="" PublicType="" Desc="" MetadataCreated="" MetadataUpdated="">
        <JobActivities/>
        <SourceCode/>
        <AssociatedJob/>
      </JFJob>
      <TransformationActivity Id="" Name="">
        <Steps/>
      </TransformationActivity>
      <TransformationStep Id="" Name="">
        <Transformations/>
        <TriggeringEvents/>
        <Properties/>
      </TransformationStep>
      <Event Id="" Name="" Condition="">
        <Properties/>
      </Event>
      <Property Id="" Name="" DefaultValue=""/>
      <File Id="" Name="" FileName="">
        <Directories/>
      </File>
      <Directory Id="" Name="" DirectoryName=""/>
      <Job Id="" Name=""/>
    </Templates>
  </Options>
</GetMetadataObjects>
"""
    ts = "2026-12-11T14:00:00.000Z"
    steps = []
    for j in jobs:
        sid = step_ids[j.name]
        pre = deps[j.name]
        cond, _ = trigger_of(pre)
        if pre:
            ev_name = "Dependencies"
            props = "\n".join(
                f'                      <Property Id="{oid("CC")}" '
                f'Name="PredecessorStep" DefaultValue="{step_ids[p]}"/>'
                for p in pre
            )
        else:
            ev_name = "Daily 02:00"
            props = (
                f'                      <Property Id="{oid("CC")}" '
                f'Name="StartTime" DefaultValue="02:00"/>'
            )
        cmd = (
            f"/sas/config/Lev1/SASApp/BatchServer/sasbatch.sh -log "
            f"/sas/{ESTATE}/logs/{j.name}_#Y.#m.#d_#H.#M.#s.log -batch "
            f"-noterminal -logparm &quot;rollover=session&quot; -sysin "
            f"/sas/{ESTATE}/jobs/{j.name}.sas"
        )
        steps.append(f"""\
              <TransformationStep Id="{sid}" Name="{j.name}">
                <Transformations>
                  <JFJob Id="{oid("C5")}" Name="{j.name}" PublicType="DeployedJob" Desc="{j.spec["desc"]}" MetadataCreated="{ts}" MetadataUpdated="{ts}">
                    <SourceCode>
                      <File Id="{oid("CA")}" Name="{j.name}.sas" FileName="{j.name}.sas">
                        <Directories>
                          <Directory Id="{REPO}.CB000001" Name="{ORG} Deployment" DirectoryName="/sas/{ESTATE}/jobs"/>
                        </Directories>
                      </File>
                    </SourceCode>
                    <AssociatedJob>
                      <Job Id="{j.id}" Name="{j.name}"/>
                    </AssociatedJob>
                  </JFJob>
                </Transformations>
                <TriggeringEvents>
                  <Event Id="{oid("C9")}" Name="{ev_name}" Condition="{cond}">
                    <Properties>
{props}
                    </Properties>
                  </Event>
                </TriggeringEvents>
                <Properties>
                  <Property Id="{oid("CC")}" Name="CmdLine" DefaultValue="{cmd}"/>
                </Properties>
              </TransformationStep>""")
    body = "\n".join(steps)
    resp = f"""\
<GetMetadataObjects>
  <Reposid>A0000001.{REPO}</Reposid>
  <Type>JFJob</Type>
  <Objects>
    <JFJob Id="{flow_id}" Name="{FLOW}" PublicType="DeployedFlow" Desc="{FLOW_DESC}" MetadataCreated="{ts}" MetadataUpdated="{ts}">
      <JobActivities>
        <TransformationActivity Id="{act_id}" Name="{FLOW}">
          <Steps>
{body}
          </Steps>
        </TransformationActivity>
      </JobActivities>
    </JFJob>
  </Objects>
  <NS>SAS</NS>
  <Flags>388</Flags>
  <Options/>
</GetMetadataObjects>
"""
    return req, resp


# --------------------------------------------------------------------------
# Data dictionary text
# --------------------------------------------------------------------------
TABLE_DESC = {
    **{k: v for g in GROUPS for k, v in g.TABLE_DESC.items()},
    "VEHICLE_ACTIVITY": "Vehicle positions from the SIRI-VM feed",
    "ROUTES": "Published routes, one per line (GTFS routes)",
    "TRIPS": "Scheduled trips (GTFS trips)",
    "STOP_TIMES": "Scheduled calls at each stop of a trip (GTFS stop_times)",
    "CALENDAR": "Service days and validity (GTFS calendar)",
    "NAPTAN_STOPS": "NaPTAN stops, one snapshot per daily load",
    "NOC_OPERATORS": "National Operator Codes list",
    "VEHICLE_PINGS": "Vehicle positions inside GB and no older than a day",
    "PINGS_REJECTED": "Vehicle positions outside GB or stale",
    "STOPS": "Active NaPTAN stops, cleansed",
    "OPERATORS": "Bus operators, cleansed",
    "TRIP_REJECTS": "Trips whose route is not in the timetable",
    "OPERATOR": "Every NOC operator, any mode, integrated",
    "STOP": "Stop history, one row per version",
    "LINE": "Line history, one row per version",
    "TRIP": "Scheduled trip with its first and last call",
    "JOURNEY": "Observed journey: one vehicle working one trip",
    "JOURNEY_PING": "Vehicle position within an observed journey",
    "DIM_DATE": "Calendar dimension with timetable day type",
    "DIM_DAY_TYPE": "One row per timetable day type",
    "DIM_OPERATOR": "Bus operator dimension",
    "DIM_LINE": "Line dimension, one row per line version",
    "DIM_LINE_OPERATOR": "Operator of each line, from the same query",
    "DIM_STOP": "Stop dimension",
    "FACT_JOURNEY": "One row per observed journey, delay at the destination",
    "LINE_PUNCTUALITY_DAILY": "Journeys, vehicles and on-time share by "
    "line and day",
}
COL_DESC = {
    **{k: v for g in GROUPS for k, v in g.COL_DESC.items()},
    "VEHICLE_REF": "Vehicle identifier as the operator reports it",
    "RECORDED_AT_TS": "When the vehicle recorded its position",
    "LINE_REF": "Line as the vehicle reports it",
    "LATITUDE": "Latitude, WGS84 degrees",
    "LONGITUDE": "Longitude, WGS84 degrees",
    "BEARING": "Heading in degrees clockwise from north",
    "OPERATOR_REF": "National Operator Code of the running operator",
    "DIRECTION_REF": "Direction: inbound or outbound",
    "JOURNEY_REF": "Dated vehicle journey reference",
    "ORIGIN_REF": "ATCO code of the journey's first stop",
    "ORIGIN_NAME": "Name of the journey's first stop",
    "DESTINATION_REF": "ATCO code of the journey's last stop",
    "DESTINATION_NAME": "Name of the journey's last stop",
    "ORIGIN_AIMED_DEP_TS": "Scheduled departure from the first stop",
    "DEST_AIMED_ARR_TS": "Scheduled arrival at the last stop",
    "BLOCK_REF": "Running board the vehicle is working",
    "SERVICE_DT": "Operating day of the journey",
    "ROUTE_ID": "Timetable route identifier",
    "AGENCY_ID": "Timetable agency identifier",
    "ROUTE_SHORT_NAME": "Route short name as published",
    "ROUTE_LONG_NAME": "Route long name as published",
    "ROUTE_TYPE": "GTFS route type; 3 is bus",
    "LINE_NUMBER": "Line number shown to passengers, upper case",
    "LINE_NAME": "Line name, proper case",
    "TRIP_ID": "Timetable trip identifier",
    "SERVICE_ID": "Timetable service (calendar) identifier",
    "TRIP_HEADSIGN": "Destination shown on the vehicle",
    "DIRECTION_ID": "Timetable direction: 0 or 1",
    "BLOCK_ID": "Timetable block (running board)",
    "VEHICLE_JOURNEY_CODE": "Vehicle journey code shared with the live feed",
    "STOP_ID": "ATCO code of the stop called at",
    "STOP_SEQUENCE": "Order of the call within the trip",
    "ARRIVAL_TIME": "Scheduled arrival, HH:MM:SS, may pass 24:00",
    "DEPARTURE_TIME": "Scheduled departure, HH:MM:SS, may pass 24:00",
    "TIMEPOINT": "1 if the time is a timing point, 0 if approximate",
    "MONDAY": "1 if the service runs on Monday",
    "TUESDAY": "1 if the service runs on Tuesday",
    "WEDNESDAY": "1 if the service runs on Wednesday",
    "THURSDAY": "1 if the service runs on Thursday",
    "FRIDAY": "1 if the service runs on Friday",
    "SATURDAY": "1 if the service runs on Saturday",
    "SUNDAY": "1 if the service runs on Sunday",
    "START_DATE": "First day the service runs",
    "END_DATE": "Last day the service runs",
    "OPERATING_DAYS": "Seven 0/1 flags, Monday first",
    "ATCO_CODE": "NaPTAN ATCO stop code, upper case",
    "NAPTAN_CODE": "NaPTAN SMS code for passenger enquiries",
    "COMMON_NAME": "Stop name as NaPTAN publishes it",
    "STOP_NAME": "Stop name, proper case",
    "LOCALITY_NAME": "Town or locality of the stop",
    "STOP_TYPE": "NaPTAN stop type, e.g. BCT for a bus stop on street",
    "STOP_STATUS": "NaPTAN status: active, inactive or pending",
    "NOC_CODE": "National Operator Code",
    "OPERATOR_NAME": "Operator public name",
    "LICENCE_NAME": "Name on the operator's PSV licence",
    "TRANSPORT_MODE": "Mode the operator runs, e.g. Bus",
    "TRAFFIC_REGION": "Traffic commissioner region of the licence",
    "ERROR_REASON": "Why the row was rejected",
    "LOAD_DTTM": "When the row was loaded",
    "RECORD_DIGEST": "MD5 of the tracked columns, for change detection",
    "VALID_FROM_DTTM": "Version valid from",
    "VALID_TO_DTTM": "Version valid to; 31DEC9999 for the current version",
    "CURRENT_IND": "Y for the current version",
    "STOP_VERSION_ID": "Retained key of the stop version",
    "LINE_VERSION_ID": "Retained key of the line version",
    "SCHED_DEP_TIME": "Scheduled departure from the first stop, HH:MM:SS",
    "SCHED_ARR_TIME": "Scheduled arrival at the last stop, HH:MM:SS",
    "CALL_COUNT": "Number of scheduled calls on the trip",
    "JOURNEY_ID": "Observed journey: vehicle, day, journey ref, sequence",
    "SEGMENT_KM": "Haversine km from the journey's previous ping",
    "FIRST_PING_TS": "First position recorded on the journey",
    "OBSERVED_ARR_TS": "Last position recorded on the journey",
    "DISTANCE_KM": "Distance travelled on the journey, km",
    "PING_COUNT": "Positions recorded on the journey",
    "DATE_SK": "Date key YYYYMMDD",
    "CALENDAR_DT": "Calendar date",
    "CAL_YEAR": "Calendar year",
    "CAL_MONTH": "Calendar month number",
    "YEAR_MONTH": "Year and month, YYYY-MM",
    "DAY_NAME": "Day of week",
    "DAY_TYPE": "Timetable day type: Weekday, Saturday or Sunday",
    "IS_WEEKEND": "Y on Saturday and Sunday",
    "OPERATOR_SK": "Operator surrogate key",
    "LINE_SK": "Line surrogate key (the line version)",
    "STOP_SK": "Stop surrogate key",
    "DEST_STOP_SK": "Stop surrogate key of the journey's destination",
    "DELAY_MINS": "Minutes late at the destination; negative is early",
    "JOURNEY_COUNT": "Distinct observed journeys",
    "VEHICLE_COUNT": "Distinct vehicles",
    "ON_TIME_JOURNEYS": "Journeys from 1 minute early to 5:59 late",
    "ON_TIME_PCT": "On-time journeys as a percentage of all journeys",
    "AVG_DELAY_MINS": "Mean delay at the destination, minutes",
}
assert set(COL_DESC) == set(COLS), set(COLS) ^ set(COL_DESC)


# --------------------------------------------------------------------------
# Metadata XML (synthetic responses; shape follows public request templates)
# --------------------------------------------------------------------------
_colids: dict[str, str] = {}


def col_id(node: str) -> str:
    if node not in _colids:
        _colids[node] = oid("C3" if node.startswith("~") else "BK")
    return _colids[node]


def _el(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})


def _tbl(parent, job, ref):
    if ref.startswith("@") or ref.startswith("#"):
        w = job.work[ref]
        return _el(
            parent,
            "WorkTable",
            Id=w["id"],
            Name=w["name"].split(".")[1],
            SASTableName=w["name"].split(".")[1],
        )
    if ref.startswith("FILE:"):
        f = FILES[ref]
        return _el(
            parent,
            "ExternalTable",
            Id=f["id"],
            Name=f["name"],
            FileName=f["path"],
        )
    lib, t = ref.split(".")
    table = _el(
        parent,
        "PhysicalTable",
        Id=TABLES[ref]["id"],
        Name=t,
        SASTableName=t,
        Desc=TABLE_DESC[t],
    )
    _el(
        _el(table, "TablePackage"),
        "SASLibrary",
        Id=_lib_id(lib),
        Name=LIBS[lib][0],
        Libref=lib,
        Engine=engine(lib),
    )
    return table


def engine(ref: str) -> str:
    """The SAS engine of a libref or table ref, from its LIBNAME statement."""
    return LIBS[ref.split(".")[0]][1].split()[2]


def _lib_id(lib):
    return f"{REPO}.B{list(LIBS).index(lib) + 5}000001"


def _col(parent, job, node):
    tbl_node, col = node.rsplit(".", 1)
    c = _el(parent, "Column", Id=col_id(node), Name=col, SASColumnName=col)
    if tbl_node.startswith("~"):
        ref = next(
            r
            for r, w in job.work.items()
            if w["name"] == tbl_node.split(":", 1)[1]
        )
    else:
        ref = tbl_node
    _tbl(_el(c, "Table"), job, ref)
    return c


def _envelope(typ, flags=388):
    root = ET.Element("GetMetadataObjects")
    _el(root, "Reposid").text = f"A0000001.{REPO}"
    _el(root, "Type").text = typ
    objs = _el(root, "Objects")
    return root, objs


def _tail(root, flags=388):
    _el(root, "NS").text = "SAS"
    _el(root, "Flags").text = str(flags)
    _el(root, "Options")
    ET.indent(root)
    return ET.tostring(root, encoding="unicode") + "\n"


JOBS_REQUEST = f"""\
<GetMetadataObjects>
  <Reposid>A0000001.{REPO}</Reposid>
  <Type>Job</Type>
  <Objects/>
  <NS>SAS</NS>
  <!-- 388 = OMI_GET_METADATA(256) + OMI_XMLSELECT(128) + OMI_TEMPLATE(4) -->
  <Flags>388</Flags>
  <Options>
    <XMLSelect search="Job[@PublicType='Job']"/>
    <Templates>
      <Job Id="" Name="" Desc="" PublicType="" MetadataCreated="" MetadataUpdated="">
        <JobActivities/>
        <Trees/>
      </Job>
      <TransformationActivity Id="" Name="">
        <Steps/>
      </TransformationActivity>
      <TransformationStep Id="" Name="" TransformRole="">
        <Transformations/>
      </TransformationStep>
      <ClassifierMap Id="" Name="" TransformRole="">
        <ClassifierSources/>
        <ClassifierTargets/>
        <FeatureMaps/>
        <SourceCode/>
      </ClassifierMap>
      <Select Id="" Name="" TransformRole="">
        <ClassifierSources/>
        <ClassifierTargets/>
        <FeatureMaps/>
      </Select>
      <FeatureMap Id="" Name="">
        <FeatureSources/>
        <FeatureTargets/>
        <SourceCode/>
      </FeatureMap>
      <Column Id="" Name="" SASColumnName="">
        <Table/>
      </Column>
      <PhysicalTable Id="" Name="" SASTableName="" Desc="">
        <TablePackage/>
      </PhysicalTable>
      <SASLibrary Id="" Name="" Libref="" Engine=""/>
      <WorkTable Id="" Name="" SASTableName=""/>
      <ExternalTable Id="" Name="" FileName=""/>
      <TextStore Id="" Name="" StoredText=""/>
      <Tree Id="" Name=""/>
    </Templates>
  </Options>
</GetMetadataObjects>
"""

TABLES_REQUEST = f"""\
<GetMetadataObjects>
  <Reposid>A0000001.{REPO}</Reposid>
  <Type>PhysicalTable</Type>
  <Objects/>
  <NS>SAS</NS>
  <Flags>388</Flags>
  <Options>
    <XMLSelect search="PhysicalTable[TablePackage/SASLibrary]"/>
    <Templates>
      <PhysicalTable Id="" Name="" SASTableName="" Desc="" MemberType="">
        <Columns/>
        <TablePackage/>
        <Trees/>
      </PhysicalTable>
      <Column Id="" Name="" SASColumnName="" SASColumnType="" SASColumnLength="" SASFormat="" Desc=""/>
      <SASLibrary Id="" Name="" Libref="" Engine=""/>
      <Tree Id="" Name=""/>
    </Templates>
  </Options>
</GetMetadataObjects>
"""


def _feature_map(fms, j, col, sources, target, expr):
    fm = _el(fms, "FeatureMap", Id=oid("C1"), Name=col)
    fs = _el(fm, "FeatureSources")
    for p in sources:
        _col(fs, j, p)
    _col(_el(fm, "FeatureTargets"), j, target)
    if expr and expr != col and not expr.endswith("." + col):
        _el(
            _el(fm, "SourceCode"),
            "TextStore",
            Id=oid("CE"),
            Name=f"{col} expression",
            StoredText=expr,
        )


def jobs_xml(jobs: list[Job], when: datetime) -> str:
    root, objs = _envelope("Job")
    ts = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for j in jobs:
        if j.name == forms_jobs.FIRST_JOB:
            # An older column no job names got its ID from the dictionary:
            # hand those out before these jobs take any, so none moves.
            for ref, t in TABLES.items():
                if ref not in forms_jobs.TABLES:
                    for c in t["cols"]:
                        col_id(f"{ref}.{c}")
        je = _el(
            objs,
            "Job",
            Id=j.id,
            Name=j.name,
            Desc=j.spec["desc"],
            PublicType="Job",
            MetadataCreated=ts,
            MetadataUpdated=ts,
        )
        _el(
            _el(je, "Trees"),
            "Tree",
            Id=f"{REPO}.CD0000{len(j.layer)}",
            Name=LAYER[j.layer],
        )
        steps = _el(
            _el(
                _el(je, "JobActivities"),
                "TransformationActivity",
                Id=oid("C7"),
                Name=j.name,
            ),
            "Steps",
        )
        for sm in j.steps_meta:
            st = sm["st"]
            se = _el(
                steps,
                "TransformationStep",
                Id=sm["id"],
                Name=st["name"],
                TransformRole=st["kind"],
            )
            tag = "Select" if st["kind"] == "Join" else "ClassifierMap"
            cm = _el(
                _el(se, "Transformations"),
                tag,
                Id=oid("C2"),
                Name=st["name"],
                TransformRole=st["kind"],
            )
            srcs = _el(cm, "ClassifierSources")
            for r in sm["srcs"]:
                _tbl(srcs, j, r)
            tgts = _el(cm, "ClassifierTargets")
            for r in st["tgt"]:
                _tbl(tgts, j, r)
            fms = _el(cm, "FeatureMaps")
            for e in (e for e in j.edges if e["step"] == st["name"]):
                col = e["to"].rsplit(".", 1)[1]
                if "feeds" in st:
                    # One mapping per input column, none sharing a rule
                    # unless the step computes: a union has no one rule.
                    for p in e["from"]:
                        read = p.rsplit(".", 1)[1]
                        if st.get("partial"):
                            # The expression as the code has it.
                            rules = st.get("rules", {})
                            rule = rules.get((col, read), e["expr"])
                        elif "(" in (e["expr"] or ""):
                            rule = e["expr"]
                        else:
                            rule = read
                        _feature_map(fms, j, col, [p], e["to"], rule)
                    continue
                _feature_map(fms, j, col, e["from"], e["to"], e["expr"])
            if st.get("code"):
                _el(
                    _el(cm, "SourceCode"),
                    "TextStore",
                    Id=oid("CE"),
                    Name=f"{st['name']} code",
                    StoredText=st["code"],
                )
    return _tail(root)


RUN_ID = "01940b2e-3c5d-7a1f-8e62-4b7c9d0a2e15"
RUN_SPLIT = 12


def _csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def run_folder(jobs: list[Job], deps: dict[str, list[str]], when: datetime):
    """Spec-shaped promoted run folder.

    Copy CSV, requests, 2 job responses and 1 tables response.
    """
    out = HERE / "metadata_run" / RUN_ID
    shutil.rmtree(HERE / "metadata_run", ignore_errors=True)
    out.mkdir(parents=True)
    stamp = when.strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for j in jobs:
        text, typ = trigger_of(deps[j.name])
        for direction, tables in (("input", j.reads), ("output", j.writes)):
            for t in tables:
                if t.startswith("FILE:"):
                    libref, name = "FILE", FILES[t]["name"]
                else:
                    libref, name = t.split(".", 1)
                rows.append(
                    [
                        RUN_ID,
                        stamp,
                        f"/sas/{ESTATE}/etl/flow_job_table.sas7bdat",
                        stamp,
                        FLOW,
                        j.id,
                        j.name,
                        libref,
                        name,
                        direction,
                        text,
                        typ,
                    ]
                )
    _csv(
        out / "existing_output.csv",
        [
            "run_id",
            "extracted_at",
            "source_path",
            "source_modified_at",
            "flow_name",
            "job_meta_id",
            "job_name",
            "table_libref",
            "table_name",
            "direction",
            "trigger_text",
            "trigger_type",
        ],
        rows,
    )
    chunks = [jobs[:RUN_SPLIT], jobs[RUN_SPLIT:]]
    _csv(
        out / "requested_jobs.csv",
        ["run_id", "request", "job_meta_id"],
        [[RUN_ID, n, j.id] for n, c in enumerate(chunks, 1) for j in c],
    )
    for n, c in enumerate(chunks, 1):
        (out / f"{RUN_ID}_req{n:03d}.xml").write_text(jobs_xml(c, when))
    (out / f"{RUN_ID}_req{len(chunks) + 1:03d}.xml").write_text(
        tables_xml(when)
    )


def tables_xml(when: datetime) -> str:
    root, objs = _envelope("PhysicalTable")
    for ref, t in TABLES.items():
        lib, name = ref.split(".")
        pe = _el(
            objs,
            "PhysicalTable",
            Id=t["id"],
            Name=name,
            SASTableName=name,
            Desc=TABLE_DESC[name],
            MemberType="DATA",
        )
        cols = _el(pe, "Columns")
        for c in t["cols"]:
            typ, ln, fmt = COLS[c]
            _el(
                cols,
                "Column",
                Id=col_id(f"{ref}.{c}"),
                Name=c,
                SASColumnName=c,
                SASColumnType=typ,
                SASColumnLength=ln,
                SASFormat=fmt,
                Desc=COL_DESC[c],
            )
        _el(
            _el(pe, "TablePackage"),
            "SASLibrary",
            Id=_lib_id(lib),
            Name=LIBS[lib][0],
            Libref=lib,
            Engine=engine(lib),
        )
        _el(
            _el(pe, "Trees"),
            "Tree",
            Id=f"{REPO}.CF0000{len(lib)}",
            Name=LIBS[lib][2].rsplit("/", 1)[1],
        )
    return _tail(root)


def columns_export(path: Path) -> None:
    """Every table of the data dictionary as `dictionary.columns` lists it,
    for `sas-parse --columns`."""
    rows = []
    for ref, t in TABLES.items():
        lib, name = ref.split(".")
        for n, c in enumerate(t["cols"], 1):
            typ, ln, fmt = COLS[c]
            kind = "char" if typ == "C" else "num"
            rows.append([lib, name, "DATA", c, kind, ln, n, fmt, COL_DESC[c]])
    header = "libname memname memtype name type length varnum format label"
    _csv(path, header.split(), rows)


# --------------------------------------------------------------------------
# Logs (simulated batch run of each deployed job)
# --------------------------------------------------------------------------
SEED_ROWS = {
    "VEHSRC.VEHICLE_ACTIVITY": 412380,
    "TTSRC.ROUTES": 214,
    "TTSRC.TRIPS": 18342,
    "TTSRC.STOP_TIMES": 611205,
    "TTSRC.CALENDAR": 96,
    "RAW.VEHICLE_ACTIVITY": 37520114,
    "RAW.TRIPS": 1204118,
    "RAW.NAPTAN_STOPS": 8913600,
    "FILE:STOPS": 43180,
    "FILE:OPERATORS": 1190,
    "ODS.OPERATOR": 1190,
    "ODS.STOP": 47215,
    "ODS.LINE": 251,
    "ODS.TRIP": 18342,
    "ODS.JOURNEY": 2210457,
    "ODS.JOURNEY_PING": 36114820,
    "MART.DIM_STOP": 43020,
}
RUN = datetime(2026, 12, 12, 2, 0, 5)


def _rows(name: str, counts: dict) -> int:
    key = name.upper()
    if key not in counts:
        h = int(sha1(key.encode()).hexdigest(), 16)
        counts[key] = SEED_ROWS.get(name, SEED_ROWS.get(key, 500 + h % 9000))
    return counts[key]


def _evalmv(v: str, mv: dict) -> str:
    v = v.strip()
    v = re.sub(
        r"%sysfunc\(datetime\(\),\s*datetime20\.\)",
        RUN.strftime("%d%b%Y:%H:%M:%S").upper(),
        v,
        flags=re.I,
    )
    v = re.sub(
        r"%sysfunc\(datetime\(\),\s*datetime\.\)",
        RUN.strftime("%d%b%y:%H:%M:%S").upper(),
        v,
        flags=re.I,
    )
    v = re.sub(
        r"%sysfunc\(today\(\),\s*yymmddn8\.\)",
        RUN.strftime("%Y%m%d"),
        v,
        flags=re.I,
    )
    v = re.sub(r"%sysfunc\(datetime\(\)\)", "2081124005.4", v, flags=re.I)
    m = re.fullmatch(r"%(?:nr)?quote\((.*)\)", v, flags=re.I | re.S)
    if m:
        v = m.group(1)
    return _resolve(v, mv)


def _resolve(text: str, mv: dict) -> str:
    for _ in range(4):
        text = re.sub(
            r"&(\w+)\.?",
            lambda m: mv.get(m.group(1).upper(), m.group(0)),
            text,
        )
    return text


def _times(rng: int) -> list[str]:
    real = 0.01 + (rng % 97) / 100
    return [
        f"      real time           {real:.2f} seconds",
        f"      cpu time            {real / 3:.2f} seconds",
        "",
    ]


def _ncols(job, name):
    up = name.upper()
    if up in job.scratch:
        return job.scratch[up]
    for r, w in job.work.items():
        if w["name"].upper() == up and w["cols"]:
            return len(w["cols"])
    if up in TABLES:
        return len(TABLES[up]["cols"])
    return 12


def _step_notes(job, block: list[str], counts: dict, n: int) -> list[str]:
    text = "\n".join(block)
    low = text.lower().strip()
    out: list[str] = []
    if low.startswith("proc sql"):
        for stmt in text.split(";"):
            s = " ".join(stmt.split())
            if s.lower().startswith(("connect ", "execute ", "disconnect ")):
                continue  # a database gives no row counts back
            m = re.search(r"create view (\S+)", s, re.I)
            if m:
                src = re.search(r"\bfrom (\S+)", s, re.I)
                if src:
                    counts[m[1].upper()] = int(_rows(src[1], counts) * 0.97)
                out.append(f"NOTE: SQL view {m[1].upper()} has been defined.")
                continue
            m = re.search(r"create table (\S+)", s, re.I)
            if m:
                frm = re.findall(r"\b(?:from|join) (\S+)", s, re.I)
                rows = max(
                    (_rows(f, counts) for f in frm if "." in f), default=0
                )
                if " group by " in s.lower():
                    rows = max(1, rows // 37)
                counts[m[1].upper()] = rows
                cols = s.lower().count(" label = ") or _ncols(job, m[1])
                out.append(
                    f"NOTE: Table {m[1].upper()} created, with "
                    f"{rows} rows and {cols} columns."
                )
                continue
            m = re.search(r"delete from (\S+)", s, re.I)
            if m:
                k = _rows(m[1], counts)
                counts[m[1].upper()] = 0
                out.append(
                    f"NOTE: {k} rows were deleted from {m[1].upper()}."
                    if k
                    else f"NOTE: No rows were deleted from {m[1].upper()}."
                )
                continue
            m = re.search(r"\bupdate (\S+)", s, re.I)
            if m:
                k = _rows(m[1], counts) // 50
                out.append(f"NOTE: {k} rows were updated in {m[1].upper()}.")
                continue
            m = re.search(r"insert into (\S+).*?\bfrom (\S+)", s, re.I)
            if m:
                k = max(1, _rows(m[2], counts) // 40)
                counts[m[1].upper()] = _rows(m[1], counts) + k
                out.append(
                    f"NOTE: {k} rows were inserted into {m[1].upper()}."
                )
        out += ["NOTE: PROCEDURE SQL used (Total process time):"] + _times(n)
    elif low.startswith("proc append"):
        base = re.search(r"base = (\S+)", text, re.I)[1].upper()
        data = re.search(r"data = (\S+)", text, re.I)[1].upper()
        k = _rows(data, counts)
        total = _rows(base, counts) + k
        counts[base] = total
        out += [
            f"NOTE: Appending {data} to {base}.",
            f"NOTE: There were {k} observations read from the data "
            f"set {data}.",
            f"NOTE: {k} observations added.",
            f"NOTE: The data set {base} has {total} observations and "
            f"{_ncols(job, base)} variables.",
            "NOTE: PROCEDURE APPEND used (Total process time):",
        ] + _times(n)
    elif low.startswith("proc sort"):
        data = re.search(r"data = ([\w.&]+)", text, re.I)[1].upper()
        m = re.search(r"out = ([\w.]+)", text, re.I)
        outn = m[1].upper() if m else data
        k = _rows(data, counts)
        d = k // 60 if "nodupkey" in low else 0
        counts[outn] = k - d
        out.append(
            f"NOTE: There were {k} observations read from the data set {data}."
        )
        if "nodupkey" in low:
            out.append(
                f"NOTE: {d} observations with duplicate key values "
                "were deleted."
            )
        out += [
            f"NOTE: The data set {outn} has {k - d} observations and "
            f"{_ncols(job, outn)} variables.",
            "NOTE: PROCEDURE SORT used (Total process time):",
        ] + _times(n)
    elif low.startswith("proc format"):
        for f in re.findall(r"value (\$?\w+)", text, re.I):
            out.append(f"NOTE: Format {f.upper()} has been output.")
        out += ["NOTE: PROCEDURE FORMAT used (Total process time):"] + _times(
            n
        )
    elif low.startswith("proc "):
        proc = low.split()[1].upper()
        out += [f"NOTE: PROCEDURE {proc} used (Total process time):"] + _times(
            n
        )
    elif low.startswith("data "):
        head = text.split(";", 1)[0][5:]
        outs = [
            o.upper()
            for o in re.findall(
                r"([\w.]+)(?:\s*\([^)]*\))?", re.sub(r"\([^)]*\)", "", head)
            )
            if o.lower() != "_null_"
        ]
        read = 0
        m = re.search(r'infile "([^"]+)"', text, re.I)
        if m:
            path = m[1]
            fref = next(
                k
                for k, f in FILES.items()
                if path.startswith(f["path"].split("&")[0])
            )
            read = _rows(fref, counts)
            out += [
                f'NOTE: The infile "{path}" is:',
                f"      Filename={path},",
                "      Owner Name=sasbatch,Group Name=sasusers,",
                "      Access Permission=-rw-r--r--,",
                f"      File Size (bytes)={read * 71 + 64}",
                "",
                f"NOTE: {read + 1} records were read from the infile "
                f'"{path}".',
                "      The minimum record length was 23.",
                "      The maximum record length was 118.",
            ]
        for h in re.findall(r'dataset:\s*"([\w.]+)', text, re.I):
            out.append(
                f"NOTE: There were {_rows(h, counts)} observations "
                f"read from the data set {h.upper()}."
            )
        for s in re.findall(r"\b(?:set|merge)\s+([\w.]+)", text, re.I):
            if "." in s or s.lower().startswith("work"):
                read = max(read, _rows(s, counts))
                out.append(
                    f"NOTE: There were {_rows(s, counts)} "
                    f"observations read from the data set "
                    f"{s.upper()}."
                )
        if "do calendar_dt" in low:
            read = 4018
        for i, o in enumerate(outs):
            name = o if "." in o else f"WORK.{o}"
            k = read if i == 0 else max(0, read // 25)
            if (
                len(outs) > 1
                and "splitter" not in low
                and i == 1
                and "rejects" in name.lower()
            ):
                k = read // 250
            counts[name] = k
            # SAS states no column count for a table changed in place
            if re.search(rf"\bmodify\s+{re.escape(o)}\b", text, re.I):
                out.append(f"NOTE: The data set {name} has been updated.")
                continue
            out.append(
                f"NOTE: The data set {name} has {k} observations "
                f"and {_ncols(job, name)} variables."
            )
        out += ["NOTE: DATA statement used (Total process time):"] + _times(n)
    return out


def sim_log(job: Job, code: str) -> str:
    when = RUN + timedelta(minutes=job.n)
    out = (
        [
            "1"
            + " " * 58
            + "The SAS System"
            + " " * 24
            + when.strftime("%H:%M %A, %B %-d, %Y"),
            "",
            "NOTE: Copyright (c) 2016 by SAS Institute Inc., Cary, NC, USA.",
            "NOTE: SAS (r) Proprietary Software 9.4 (TS1M7)",
            f"      Licensed to {ORG.upper()} (FICTIONAL), Site 70000000.",
            "NOTE: This session is executing on the Linux "
            "4.18.0-553.el8_10.x86_64 (LIN X64) platform.",
            "",
            "NOTE: SAS initialization used:",
        ]
        + _times(job.n)
        + [
            "NOTE: AUTOEXEC processing beginning; file is "
            "/sas/config/Lev1/SASApp/BatchServer/autoexec.sas.",
            "",
            "NOTE: AUTOEXEC processing completed.",
            "",
        ]
    )
    mv: dict[str, str] = {
        "SYSJOBID": str(40000 + 97 * job.n),
        "SYSHOSTNAME": "sasapp01",
        "SQLRC": "0",
        "SYSERR": "0",
        "SYSLIBRC": "0",
    }
    counts: dict[str, int] = {}
    symbolgen = bool(job.spec.get("precode"))
    in_macro, block = 0, []
    for i, line in enumerate(code.splitlines(), 1):
        out.append(f"{i:<11}{line}")
        s = line.strip()
        low = s.lower()
        if low.startswith("%macro"):
            in_macro += 1
            continue
        if low.startswith("%mend"):
            in_macro -= 1
            continue
        if in_macro or not s or s.startswith(("/*", "*")):
            continue
        if symbolgen:
            for ref in re.findall(r"&(\w+)", line):
                if ref.upper() in mv:
                    out.append(
                        f"SYMBOLGEN:  Macro variable {ref.upper()} "
                        f"resolves to {mv[ref.upper()]}"
                    )
        m = re.match(r"%let\s+(\w+)\s*=\s*(.*?);\s*$", s, re.I)
        if m:
            mv[m[1].upper()] = _evalmv(m[2], mv)
            continue
        m = re.search(r'select "([\w.]+)" into :(\w+)', s, re.I)
        if m:
            mv[m[2].upper()] = m[1]
        m = re.match(r"%put\s+(.*);$", s, re.I)
        if m:
            msg = re.sub(r"%str\((.*)\)", r"\1", m[1])
            out.append(_resolve(msg, mv))
            continue
        lo = job.spec.get("log_only")
        if lo and s == lo["call"]:
            out += [
                f"MPRINT({lo['macro'].upper()}):   {text}"
                for text in lo["code"]
            ]
            continue
        if re.match(r"(data|proc)\b(?!\s*=)", low):
            block = []
        block.append(_resolve(line, mv))
        if re.search(r"\b(run|quit);\s*$", low):
            out += _step_notes(job, block, counts, i)
            block = []
    out += [
        "",
        "NOTE: SAS Institute Inc., SAS Campus Drive, Cary, NC USA 27513-2414",
        "NOTE: The SAS System used:",
        f"      real time           {3 + job.n * 1.7:.2f} seconds",
        f"      cpu time            {1 + job.n * 0.4:.2f} seconds",
        "",
    ]
    return "\n".join(out)


# --------------------------------------------------------------------------
# Mapping spec workbook (what an analyst wrote; drifts on purpose)
# --------------------------------------------------------------------------
DRIFT = [
    {
        "kind": "renamed source",
        "target": "STG.ROUTES.LINE_NUMBER",
        "doc_source": "RAW.ROUTES.LINE_REF",
        "code_source": "RAW.ROUTES.ROUTE_SHORT_NAME",
        "doc_rule": "upcase(strip(LINE_REF))",
    },
    {
        "kind": "missing from doc",
        "target": "MART.FACT_JOURNEY.DELAY_MINS",
    },
    {
        "kind": "different rule",
        "target": "MART.LINE_PUNCTUALITY_DAILY.ON_TIME_PCT",
        "doc_rule": "100 * mean(-2 <= intck('minute', DEST_AIMED_ARR_TS, "
        "OBSERVED_ARR_TS) <= 5)",
        "doc_source": "ODS.JOURNEY.OBSERVED_ARR_TS",
    },
    {
        "kind": "planned, not built",
        "target": "MART.DIM_OPERATOR.FLEET_SIZE",
        "doc_source": "FLEET.VEHICLES.FLEET_SIZE",
        "doc_type": "Num(8)",
        "notes": "Phase 2",
    },
]


def _rule_chain(job, node, back_expr):
    rules = []
    frontier = [node]
    while frontier:
        n = frontier.pop()
        for expr, srcs in back_expr.get(n, []):
            col = n.rsplit(".", 1)[1]
            if expr and expr != col and not expr.endswith("." + col):
                rules.append(expr)
            frontier += [p for p in srcs if p.startswith("~")]
    return " <- ".join(dict.fromkeys(rules)) or "Direct move"


def _save(wb, path: Path) -> None:
    """Save with fixed timestamps, so regeneration changes no byte."""
    from openpyxl.xml.constants import ARC_CORE
    from openpyxl.xml.functions import tostring

    buf = io.BytesIO()
    wb.save(buf)
    wb.properties.created = wb.properties.modified = RUN
    core = tostring(wb.properties.to_tree())
    with ZipFile(buf) as src, ZipFile(path, "w", ZIP_DEFLATED) as out:
        for info in src.infolist():
            data = core if info.filename == ARC_CORE else src.read(info)
            out.writestr(
                ZipInfo(info.filename, RUN.timetuple()[:6]),
                data,
                ZIP_DEFLATED,
            )


def mapping_xlsx(jobs: list[Job], drift: list[dict], path: Path) -> None:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mapping"
    head = ["source", "target", "job", "layer", "rule", "target_type", "notes"]
    ws.append(head)
    skip = {d["target"] for d in drift if d["kind"] == "missing from doc"}
    for j in jobs:
        back_expr: dict[str, list] = {}
        for e in j.edges:
            back_expr.setdefault(e["to"], []).append((e["expr"], e["from"]))
        for e in collapse(j):
            tgt = e["to"]
            if tgt in skip:
                continue
            typ, ln, _ = COLS[tgt.rsplit(".", 1)[1]]
            ttype = f"{'Char' if typ == 'C' else 'Num'}({ln})"
            rule = _rule_chain(j, tgt, back_expr)
            srcs = e["from"] or [""]
            for d in drift:
                if d["target"] == tgt and d["kind"] == "renamed source":
                    srcs = [d["doc_source"]]
                    rule = d["doc_rule"]
                if d["target"] == tgt and d["kind"] == "different rule":
                    srcs = sorted(set(srcs) | {d["doc_source"]})
                    rule = d["doc_rule"]
            for s in srcs:
                ws.append(
                    [
                        s.replace("FILE:", "file:"),
                        tgt,
                        j.name,
                        j.layer,
                        rule,
                        ttype,
                        "",
                    ]
                )
    writer = {t: j for j in jobs for t in j.writes}
    for d in drift:
        if d["kind"] == "planned, not built":
            j = writer[d["target"].rsplit(".", 1)[0]]
            ws.append(
                [
                    d["doc_source"],
                    d["target"],
                    j.name,
                    j.layer,
                    "Direct move",
                    d["doc_type"],
                    d["notes"],
                ]
            )
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
    for col, w in zip("ABCDEFG", (42, 46, 30, 7, 60, 11, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"

    tt = wb.create_sheet("Tables")
    tt.append(["table", "library", "layer", "description", "columns"])
    for ref, t in TABLES.items():
        lib, name = ref.split(".")
        tt.append([ref, LIBS[lib][0], lib, TABLE_DESC[name], len(t["cols"])])
    cc = wb.create_sheet("Columns")
    cc.append(["table", "column", "type", "length", "format", "description"])
    for ref, t in TABLES.items():
        for c in t["cols"]:
            typ, ln, fmt = COLS[c]
            cc.append(
                [ref, c, "Char" if typ == "C" else "Num", ln, fmt, COL_DESC[c]]
            )
    for sh in (tt, cc):
        for c in sh[1]:
            c.font = Font(bold=True)
        sh.freeze_panes = "A2"
    _save(wb, path)


def _step_path(node: str, back: dict[str, list[dict]]) -> list[str]:
    """Steps on every route into node, upstream first."""
    steps: list[str] = []
    for e in back.get(node, []):
        for p in e["from"]:
            if p.startswith("~"):
                steps += _step_path(p, back)
        steps.append(e["step"])
    return list(dict.fromkeys(steps))


def lineage_xlsx(jobs: list[Job], path: Path) -> None:
    """The true column lineage, no drift: a readable pseudo answer key."""
    import openpyxl
    from openpyxl.styles import Font

    wb = openpyxl.Workbook()
    mp = wb.active
    mp.title = "Mapping"
    mp.append(["source", "target", "job", "layer", "rule", "step_path"])
    st = wb.create_sheet("Steps")
    st.append(["job", "step", "transform", "target", "source", "expr"])
    per_table: dict[str, list[list]] = {}
    for j in jobs:
        back: dict[str, list[dict]] = {}
        back_expr: dict[str, list] = {}
        for e in j.edges:
            back.setdefault(e["to"], []).append(e)
            back_expr.setdefault(e["to"], []).append((e["expr"], e["from"]))
            for s in e["from"] or [""]:
                st.append(
                    [
                        j.name,
                        e["step"],
                        j.step_kind[e["step"]],
                        e["to"],
                        s,
                        e["expr"],
                    ]
                )
        for e in collapse(j):
            tgt = e["to"]
            rule = _rule_chain(j, tgt, back_expr)
            route = _step_path(tgt, back)
            if not e["from"]:
                made = rule if rule != "Direct move" else "no input column"
                rule = f"Generated in '{route[0]}': {made}"
            steps = " > ".join(route)
            srcs = e["from"] or [""]
            for s in srcs:
                mp.append([s, tgt, j.name, j.layer, rule, steps])
            table, col = tgt.rsplit(".", 1)
            per_table.setdefault(table, []).append(
                [col, ", ".join(srcs), j.name, rule, steps]
            )
    for table, rows in per_table.items():
        ws = wb.create_sheet(table)
        ws.append(["column", "sources", "job", "rule", "step_path"])
        for r in rows:
            ws.append(r)
    rd = wb.create_sheet("README")
    for line in (
        f"True column lineage of the {ORG} estate, generated with the "
        "jobs from one spec.",
        "Mapping: job-level edges, persistent source -> persistent target "
        "(the --excel reconciler's shape).",
        "Steps: every step-level edge, through WORK tables, with the DI "
        "transform and expression.",
        "One tab per target table: each column's sources, job, rule and "
        "ordered step path.",
        "An empty source means the column is generated (no input column); "
        "its rule starts 'Generated:'.",
        "Data flow only: join keys, WHERE, splitter and lookup predicates "
        "are not sources.",
        f"{ESTATE}_mapping_spec.xlsx is the analyst's doc and drifts on "
        "purpose; this workbook does not.",
    ):
        rd.append([line])
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font = Font(bold=True)
        ws.freeze_panes = "A2"
    _save(wb, path)


# Self-check: end-to-end lineage reaches the sources it should, the flow
# orders the jobs, and every DI transform kind is used at least as often as
# in the estate this one replaced, so no step parser loses its fixture.
LINEAGE_CHECKS = {
    "STG.TRIPS.LINE_NUMBER": {"TTSRC.ROUTES.ROUTE_SHORT_NAME"},
    "STG.VEHICLE_PINGS.SERVICE_DT": {
        "VEHSRC.VEHICLE_ACTIVITY.ORIGIN_AIMED_DEP_TS"
    },
    "STG.STOPS.STOP_NAME": {"FILE:STOPS.COMMON_NAME"},
    "ODS.JOURNEY.JOURNEY_ID": {
        "STG.VEHICLE_PINGS.VEHICLE_REF",
        "STG.VEHICLE_PINGS.SERVICE_DT",
        "STG.VEHICLE_PINGS.JOURNEY_REF",
        "STG.VEHICLE_PINGS.RECORDED_AT_TS",
    },
    "ODS.JOURNEY_PING.SEGMENT_KM": {
        "STG.VEHICLE_PINGS.VEHICLE_REF",
        "STG.VEHICLE_PINGS.SERVICE_DT",
        "STG.VEHICLE_PINGS.JOURNEY_REF",
        "STG.VEHICLE_PINGS.RECORDED_AT_TS",
        "STG.VEHICLE_PINGS.LATITUDE",
        "STG.VEHICLE_PINGS.LONGITUDE",
    },
    "MART.DIM_LINE.LINE_NUMBER": {"TTSRC.ROUTES.ROUTE_SHORT_NAME"},
    "MART.DIM_LINE.OPERATOR_NAME": {"FILE:OPERATORS.OPERATOR_NAME"},
    "MART.DIM_STOP.STOP_NAME": {"FILE:STOPS.COMMON_NAME"},
    "MART.FACT_JOURNEY.DISTANCE_KM": {
        "VEHSRC.VEHICLE_ACTIVITY.LATITUDE",
        "VEHSRC.VEHICLE_ACTIVITY.LONGITUDE",
    },
    "MART.FACT_JOURNEY.DELAY_MINS": {
        "VEHSRC.VEHICLE_ACTIVITY.RECORDED_AT_TS",
        "VEHSRC.VEHICLE_ACTIVITY.DEST_AIMED_ARR_TS",
    },
    "MART.LINE_PUNCTUALITY_DAILY.ON_TIME_PCT": {
        "VEHSRC.VEHICLE_ACTIVITY.RECORDED_AT_TS",
        "VEHSRC.VEHICLE_ACTIVITY.DEST_AIMED_ARR_TS",
        "VEHSRC.VEHICLE_ACTIVITY.VEHICLE_REF",
    },
}
DEPENDENCY_CHECKS = {
    "STG_TRIPS": ["RAW_LOAD_CALENDAR", "RAW_LOAD_TRIPS", "STG_ROUTES"],
    "ODS_OPERATOR": ["RAW_LOAD_OPERATORS"],
    "ODS_JOURNEY": ["ODS_TRIP", "STG_VEHICLE_PINGS"],
    "MART_FACT_JOURNEY": [
        "MART_DIM_DATE",
        "MART_DIM_LINE",
        "MART_DIM_OPERATOR",
        "MART_DIM_STOP",
        "ODS_JOURNEY",
        "ODS_TRIP",
    ],
    "MART_LINE_PUNCTUALITY_DAILY": [
        "MART_DIM_DATE",
        "MART_DIM_LINE",
        "MART_FACT_JOURNEY",
    ],
}
KIND_FLOOR = {
    "Extract": 12,
    "File Reader": 2,
    "Join": 4,
    "Lookup": 2,
    "Sort": 2,
    "Splitter": 1,
    "Table Loader": 24,
    "SCD Type 2 Loader": 2,
    "Surrogate Key Generator": 1,
    "User Written": 2,
}
for _g in GROUPS:
    LINEAGE_CHECKS.update(_g.LINEAGE_CHECKS)
    KIND_FLOOR.update(_g.KIND_FLOOR)
APPEND_FLOOR = 3


def _squash(text: str) -> str:
    """Case and whitespace folded outside string literals only."""
    out, at = [], 0
    for m in LITERAL.finditer(text):
        out.append("".join(text[at : m.start()].split()).lower())
        out.append(m[0])
        at = m.end()
    out.append("".join(text[at:].split()).lower())
    return "".join(out)


def assignments(code: str) -> dict[str, set[str]]:
    """Each variable's `VAR = expr;` texts in DATA-step code, squashed.
    Statements are cut on a copy with comments and literals blanked, so
    a `;` inside either does not end one."""
    blank = re.sub(r"/\*.*?\*/", lambda m: " " * len(m[0]), code, flags=re.S)
    blank = LITERAL.sub(lambda m: "_" * len(m[0]), blank)
    said: dict[str, set[str]] = {}
    at = 0
    for stmt in blank.split(";"):
        m = re.fullmatch(
            r"\s*(?:(?:(?:else\s+)?if\s.+?\sthen|else)\s+)?"
            r"([A-Za-z_]\w*)\s*=\s*(.+?)\s*",
            stmt,
            re.S | re.I,
        )
        if m:
            expr = code[at + m.start(2) : at + m.end(2)]
            said.setdefault(m[1].upper(), set()).add(_squash(expr))
        at += len(stmt) + 1
    return said


def undeclared(code: str, declared: set[str]) -> set[str]:
    """Columns the code assigns into its output table but nobody
    declared. The output is the DATA statement's `keep=` list, or, with
    none, every assigned variable; step-local helpers kept out of it
    are not columns."""
    said = set(assignments(code))
    keep = re.search(
        r"\bdata\s+&_OUTPUT\s*\(.*?keep\s*=([^)]*)\)", code, re.I | re.S
    )
    out = {c.upper() for c in keep[1].split()} if keep else said
    return (said & out) - declared


def check_user_written(st: dict) -> None:
    """A User Written step declares each column as its code assigns it:
    the parser compares the two texts, so any other spelling is a
    disagreement. A column the code does not assign passes through and
    is declared as its own name; one it does assign must be declared."""
    said = assignments(st["code"])
    for maps in st["maps"].values():
        for m in maps:
            col, expr = (m, m) if isinstance(m, str) else m
            if expr is None:
                assert col not in said, (st["name"], col, "not declared")
            else:
                want = said.get(col, {_squash(col)})
                assert _squash(expr) in want, (st["name"], col, expr)
    declared = {
        m if isinstance(m, str) else m[0]
        for ms in st["maps"].values()
        for m in ms
    }
    assert not undeclared(st["code"], declared), st["name"]


def _clean(text: str) -> str:
    return "\n".join(x.rstrip() for x in text.splitlines()) + "\n"


# What one row of each mart table stands for, worked out by hand from the
# code that writes it: the columns no two rows share, or None where the code
# does not show them.
GRAINS = {
    # DI jobs
    "MART.DIM_DATE": ["CALENDAR_DT"],
    "MART.DIM_OPERATOR": ["NOC_CODE"],
    "MART.DIM_LINE": ["LINE_SK"],
    "MART.DIM_LINE_OPERATOR": None,
    "MART.DIM_STOP": ["ATCO_CODE"],  # the loader's business key
    "MART.DIM_DAY_TYPE": ["DAY_TYPE"],
    "MART.FACT_JOURNEY": ["JOURNEY_ID"],
    # its `group by`
    "MART.LINE_PUNCTUALITY_DAILY": [
        "CALENDAR_DT",
        "DAY_TYPE",
        "LINE_NUMBER",
        "OPERATOR_NAME",
    ],
    "MART.PING_AUDIT": None,
    "MART.SEARCH_NAME": None,
    "MART.LINE_DAY_TYPE_SUMMARY": ["LINE_NUMBER", "DAY_TYPE"],  # nway
    "MART.LINE_DAY_TYPE_PROFILE": ["LINE_NUMBER"],  # transposed by line
    "MART.OPERATOR_DIRECTORY": ["NOC_CODE"],  # inserts only new codes
    "MART.OPERATOR_AREAS": ["NOC_CODE"],  # one per operator
    "MART.OPERATOR_CHECKED": ["NOC_CODE"],  # operators, filtered
    "MART.OPERATOR_CURRENT": ["NOC_CODE"],  # the SCD 1 business key
    "MART.LINE_ON_TIME_PERIOD": None,  # two operators can share a line
    "MART.LINE_LOAD_PROFILE": None,
    "MART.LINE_RUNNING": None,
    "MART.JOURNEY_BOARD": ["JOURNEY_ID"],
    "MART.OPERATOR_SEEN": ["OPERATOR_REF"],  # a hash keeps one of each
    "MARTDB.LINE_DAY_STAGE": None,
    "MARTDB.LINE_BOARD": ["LINE_NUMBER"],  # merged on it
    "MARTDB.LINE_BOARD_HISTORY": None,
    # Programs written by hand
    "MART.TRIP_LOADS": None,  # a merge shows no unique column
    "MART.DAY_COUNTS": None,
    "MART.DAY_RUNNING": None,
    "MART.LINE_BRANDS": None,
    "MART.BRAND_LIST": ["NOC_CODE"],
    "MART.STOPS_SEEN": ["SEEN_ATCO"],
    "MART.STOPS_UNSEEN": ["UNSEEN_ATCO"],
    "MART.OPERATORS_RUNNING": ["RUNNING_NOC"],
    "MART.OPERATORS_IDLE": ["IDLE_NOC"],
    "MART.LINE_OPERATOR_KEYS": None,
    "MART.PICKED_STOPS": None,
    "MART.PICKED_OPERATORS": None,
    "MART.PICKED_TRIPS": None,
    "MART.STOP_AREAS": None,
    "MART.STOP_LABELS": None,
    "MART.OPERATOR_LABELS": None,
    "MART.JOURNEY_VEHICLES": None,
    "MART.LOAD_CONTROL": None,
}


def main() -> None:
    (HERE / "jobs").mkdir(exist_ok=True)
    (HERE / "flow").mkdir(exist_ok=True)
    base = datetime(2026, 12, 11, 14, 0, 0)
    jobs = []
    for n, spec in enumerate(JOBS, 1):
        j = Job(spec, n)
        text = j.render(base + timedelta(minutes=3 * n, seconds=7 * n))
        j.code = _clean(text)
        if j.spec.get("metadata_only"):
            (HERE / "jobs" / f"{j.name}.sas").unlink(missing_ok=True)
        else:
            (HERE / "jobs" / f"{j.name}.sas").write_text(j.code)
        j.statements = locate_statements(j, j.code)
        jobs.append(j)

    includes = HERE / "jobs" / "includes"
    includes.mkdir(exist_ok=True)
    for name, text in forms_jobs.INCLUDES.items():
        (includes / name).write_text(text)

    # Only DI jobs are deployed: metadata, the flow and logs know no other.
    di = [j for j in jobs if not j.spec.get("program")]
    writer = {}
    for j in di:
        for t in j.writes:
            writer.setdefault(t, j.name)
    deps = {
        j.name: sorted(
            {writer[t] for t in j.reads if t in writer and writer[t] != j.name}
        )
        for j in di
    }

    lineage = {
        "jobs": {},
        "flow": {"name": FLOW, "dependencies": deps},
    }
    for j in jobs:
        lineage["jobs"][j.name] = {
            "file": (
                None if j.spec.get("metadata_only") else f"jobs/{j.name}.sas"
            ),
            "reads": j.reads,
            "writes": j.writes,
            **(
                {
                    "trigger": dict(
                        zip(
                            ("text", "type"),
                            trigger_of(deps[j.name]),
                            strict=True,
                        )
                    )
                }
                if j.name in deps
                else {}
            ),
            "columns": collapse(j),
            "steps": j.edges,
            "statements": j.statements,
            **(
                {
                    "gaps": [
                        {"to": to, "variable": v}
                        for to, v in j.spec["gaps"].items()
                    ]
                }
                if "gaps" in j.spec
                else {}
            ),
            **(
                {
                    "log_only": [
                        {"to": to, "from": frm}
                        for to, frm in j.spec["log_only"]["edges"]
                    ]
                }
                if "log_only" in j.spec
                else {}
            ),
        }
    lineage["grains"] = GRAINS
    lineage["column_formats"] = {
        f"{ref}.{c}": {"length": COLS[c][1]}
        | ({"format": COLS[c][2]} if COLS[c][2] else {})
        | ({"kind": kind_of(c)} if kind_of(c) else {})
        # The column's `Desc` in the metadata; no code gives a better one.
        | {"label": COL_DESC[c]}
        for ref, t in TABLES.items()
        for c in t["cols"]
    }
    (HERE / "expected_lineage.json").write_text(
        json.dumps(lineage, indent=2) + "\n"
    )
    req, resp = flow_xml(di, deps)
    (HERE / "flow" / f"{FLOW}.request.xml").write_text(req)
    (HERE / "flow" / f"{FLOW}.response.xml").write_text(resp)

    md = HERE / "metadata"
    md.mkdir(exist_ok=True)
    (md / "jobs.request.xml").write_text(JOBS_REQUEST)
    (md / "jobs.response.xml").write_text(jobs_xml(di, base))
    (md / "tables.request.xml").write_text(TABLES_REQUEST)
    (md / "tables.response.xml").write_text(tables_xml(base))
    run_folder(di, deps, base)
    columns_export(HERE / f"{ESTATE}_columns_export.csv")
    logs = HERE / "logs"
    logs.mkdir(exist_ok=True)
    for j in di:
        stamp = (RUN + timedelta(minutes=j.n)).strftime("%Y.%m.%d_%H.%M.%S")
        (logs / f"{j.name}_{stamp}.log").write_text(_clean(sim_log(j, j.code)))
    mapping_xlsx(jobs, DRIFT, HERE / f"{ESTATE}_mapping_spec.xlsx")
    lineage_xlsx(jobs, HERE / f"{ESTATE}_column_lineage.xlsx")
    lineage["mapping_doc_drift"] = DRIFT
    (HERE / "expected_lineage.json").write_text(
        json.dumps(lineage, indent=2) + "\n"
    )

    back: dict[str, set[str]] = {}
    for jl in lineage["jobs"].values():
        for e in jl["columns"]:
            back.setdefault(e["to"], set()).update(e["from"])

    def up(n, seen=None):
        seen = set() if seen is None else seen
        for p in back.get(n, ()):
            if p not in seen:
                seen.add(p)
                up(p, seen)
        return seen

    for node, want in LINEAGE_CHECKS.items():
        assert want <= up(node), (node, up(node))
    for name, want in DEPENDENCY_CHECKS.items():
        assert deps[name] == want, (name, deps[name])
    steps = [
        st for spec in JOBS if not spec.get("program") for st in spec["steps"]
    ]
    for kind, floor in KIND_FLOOR.items():
        used = sum(st["kind"] == kind for st in steps)
        assert used >= floor, (kind, used, floor)
    for st in steps:
        if st["kind"] == "User Written":
            check_user_written(st)
    appends = sum(st.get("style") == "Append" for st in steps)
    assert appends >= APPEND_FLOOR, ("Append", appends)
    for log in sorted(logs.iterdir()):
        for name in re.findall(
            r"\bdata set (\S+?)(?:\.$| has )", log.read_text(), re.M
        ):
            assert re.fullmatch(r"\w+\.\w+", name), (log.name, name)
    print(
        f"{len(jobs)} jobs, flow and expected_lineage.json written; "
        "self-check passed"
    )


if __name__ == "__main__":
    main()
