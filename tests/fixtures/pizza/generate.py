"""Fake SAS DI Studio 4.905 estate: pizza orders, RAW -> STG -> ODS -> MART.

Every job, the flow and expected_lineage.json come from the one spec
below, so they cannot drift apart. Run from this folder:

    uv run --no-project python generate.py
"""

from __future__ import annotations

import csv
import json
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from hashlib import sha1
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = "A5PIZZA1"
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
for _line in """
CUSTOMER_ID N 8 11.
FIRST_NAME C 40
LAST_NAME C 40
CUSTOMER_NAME C 80
EMAIL C 120
PHONE C 20
ADDRESS_LINE1 C 100
POSTCODE C 10
SIGNUP_DT N 8 DATE9.
MARKETING_OPT_IN C 1
STORE_ID N 8 11.
STORE_NAME C 60
STORE_POSTCODE C 10
OPENED_DT N 8 DATE9.
MENU_ITEM_ID N 8 11.
ITEM_NAME C 60
ITEM_CATEGORY C 2
CATEGORY_NAME C 30
PIZZA_SIZE C 10
BASE_PRICE N 8 12.2
IS_VEGETARIAN C 1
ORDER_ID N 8 15.
ORDER_TS N 8 DATETIME20.
ORDER_CHANNEL C 10
PAYMENT_METHOD C 12
ORDER_STATUS C 12
ORDER_TOTAL N 8 12.2
LINE_NO N 8 4.
QTY N 8 6.
UNIT_PRICE N 8 12.2
LINE_AMT N 8 12.2
DELIVERY_ID N 8 15.
DRIVER_ID C 10
DISPATCHED_TS N 8 DATETIME20.
DELIVERED_TS N 8 DATETIME20.
DELIVERY_STATUS C 12
DELIVERY_MINS N 8 6.
DELIVERED_FLAG C 1
TOWN C 40
COUNTY C 40
REGION C 40
STORE_TOWN C 40
STORE_REGION C 40
ERROR_REASON C 80
LOAD_DTTM N 8 DATETIME20.
RECORD_DIGEST C 32
VALID_FROM_DTTM N 8 DATETIME20.
VALID_TO_DTTM N 8 DATETIME20.
CURRENT_IND C 1
CUSTOMER_VERSION_ID N 8 11.
MENU_ITEM_VERSION_ID N 8 11.
CUSTOMER_SK N 8 11.
STORE_SK N 8 11.
PRODUCT_SK N 8 11.
DATE_SK N 8 8.
CALENDAR_DT N 8 DATE9.
CAL_YEAR N 8 4.
CAL_MONTH N 8 2.
YEAR_MONTH C 7
DAY_NAME C 9
IS_WEEKEND C 1
CUSTOMER_TOWN C 40
CUSTOMER_REGION C 40
PRODUCT_NAME C 60
ORDER_COUNT N 8 11.
PIZZA_QTY N 8 11.
REVENUE N 8 15.2
AVG_ORDER_VALUE N 8 12.2
""".strip().splitlines():
    _n, _t, _l, *_f = _line.split()
    COLS[_n] = (_t, int(_l), _f[0] if _f else f"${_l}.")

LIBS = {
    "POSSRC": (
        "Pizza POS",
        "LIBNAME POSSRC ORACLE  PATH=pizzapos  SCHEMA=POS  "
        'AUTHDOMAIN="PizzaPOSAuth" ;',
        "/Pizza Co/Data/Source/POS",
    ),
    "RAW": (
        "Pizza Raw",
        'LIBNAME RAW BASE "/sasdata/pizza/raw";',
        "/Pizza Co/Data/RAW",
    ),
    "STG": (
        "Pizza Staging",
        'LIBNAME STG BASE "/saswork/pizza/stg";',
        "/Pizza Co/Data/STG",
    ),
    "ODS": (
        "Pizza ODS",
        'LIBNAME ODS BASE "/sasdata/pizza/ods";',
        "/Pizza Co/Data/ODS",
    ),
    "MART": (
        "Pizza Mart",
        'LIBNAME MART BASE "/sasdata/pizza/mart";',
        "/Pizza Co/Data/MART",
    ),
}

TABLES: dict[str, dict] = {}


def table(ref: str, cols: str) -> None:
    TABLES[ref] = {"cols": cols.split(), "id": oid("BG")}


FILES = {
    "FILE:DELIVERIES": {
        "path": "/landing/pizza/deliveries/deliveries_&RUN_DATE..csv",
        "cols": "DELIVERY_ID ORDER_ID DRIVER_ID DISPATCHED_TS DELIVERED_TS "
        "DELIVERY_STATUS".split(),
        "id": oid("BH"),
        "name": "deliveries_daily",
    },
    "FILE:POSTCODES": {
        "path": "/landing/pizza/reference/postcode_towns.csv",
        "cols": "POSTCODE TOWN COUNTY REGION".split(),
        "id": oid("BH"),
        "name": "postcode_towns",
    },
}

POS = {
    "CUSTOMERS": "CUSTOMER_ID FIRST_NAME LAST_NAME EMAIL PHONE ADDRESS_LINE1 "
    "POSTCODE SIGNUP_DT MARKETING_OPT_IN",
    "STORES": "STORE_ID STORE_NAME STORE_POSTCODE OPENED_DT",
    "MENU_ITEMS": "MENU_ITEM_ID ITEM_NAME ITEM_CATEGORY PIZZA_SIZE BASE_PRICE "
    "IS_VEGETARIAN",
    "ORDERS": "ORDER_ID CUSTOMER_ID STORE_ID ORDER_TS ORDER_CHANNEL "
    "PAYMENT_METHOD ORDER_STATUS ORDER_TOTAL",
    "ORDER_LINES": "ORDER_ID LINE_NO MENU_ITEM_ID QTY UNIT_PRICE",
}
for _t, _c in POS.items():
    table(f"POSSRC.{_t}", _c)
    table(f"RAW.{_t}", _c + " LOAD_DTTM")
table(
    "RAW.DELIVERIES", " ".join(FILES["FILE:DELIVERIES"]["cols"]) + " LOAD_DTTM"
)
table("RAW.POSTCODE_TOWNS", "POSTCODE TOWN COUNTY REGION LOAD_DTTM")

table(
    "STG.CUSTOMERS",
    "CUSTOMER_ID CUSTOMER_NAME EMAIL PHONE ADDRESS_LINE1 "
    "POSTCODE SIGNUP_DT MARKETING_OPT_IN",
)
table("STG.POSTCODES", "POSTCODE TOWN COUNTY REGION")
table(
    "STG.MENU_ITEMS",
    "MENU_ITEM_ID ITEM_NAME ITEM_CATEGORY CATEGORY_NAME "
    "PIZZA_SIZE BASE_PRICE IS_VEGETARIAN",
)
table(
    "STG.DELIVERIES_OK",
    "DELIVERY_ID ORDER_ID DRIVER_ID DISPATCHED_TS "
    "DELIVERED_TS DELIVERY_STATUS DELIVERY_MINS",
)
table(
    "STG.DELIVERIES_FAILED",
    "DELIVERY_ID ORDER_ID DRIVER_ID DISPATCHED_TS DELIVERY_STATUS",
)
table(
    "STG.ORDERS",
    "ORDER_ID CUSTOMER_ID STORE_ID ORDER_TS ORDER_CHANNEL "
    "PAYMENT_METHOD ORDER_STATUS ORDER_TOTAL DELIVERED_TS DELIVERY_MINS "
    "DELIVERED_FLAG",
)
table(
    "STG.ORDER_LINES", "ORDER_ID LINE_NO MENU_ITEM_ID QTY UNIT_PRICE LINE_AMT"
)
table(
    "STG.ORDER_LINE_REJECTS",
    "ORDER_ID LINE_NO MENU_ITEM_ID QTY UNIT_PRICE ERROR_REASON",
)

table("ODS.POSTCODE", "POSTCODE TOWN COUNTY REGION LOAD_DTTM")
table(
    "ODS.STORE",
    "STORE_ID STORE_NAME STORE_POSTCODE STORE_TOWN "
    "STORE_REGION OPENED_DT LOAD_DTTM",
)
table(
    "ODS.CUSTOMER",
    "CUSTOMER_VERSION_ID CUSTOMER_ID CUSTOMER_NAME EMAIL "
    "PHONE ADDRESS_LINE1 POSTCODE TOWN REGION SIGNUP_DT MARKETING_OPT_IN "
    "RECORD_DIGEST VALID_FROM_DTTM VALID_TO_DTTM CURRENT_IND",
)
table(
    "ODS.MENU_ITEM",
    "MENU_ITEM_VERSION_ID MENU_ITEM_ID ITEM_NAME "
    "CATEGORY_NAME PIZZA_SIZE BASE_PRICE IS_VEGETARIAN RECORD_DIGEST "
    "VALID_FROM_DTTM VALID_TO_DTTM CURRENT_IND",
)
table(
    "ODS.PIZZA_ORDER",
    "ORDER_ID CUSTOMER_ID STORE_ID ORDER_TS "
    "ORDER_CHANNEL PAYMENT_METHOD ORDER_STATUS ORDER_TOTAL DELIVERED_TS "
    "DELIVERY_MINS DELIVERED_FLAG LOAD_DTTM",
)
table(
    "ODS.ORDER_LINE",
    "ORDER_ID LINE_NO MENU_ITEM_ID QTY UNIT_PRICE LINE_AMT LOAD_DTTM",
)

table(
    "MART.DIM_DATE",
    "DATE_SK CALENDAR_DT CAL_YEAR CAL_MONTH YEAR_MONTH DAY_NAME IS_WEEKEND",
)
table(
    "MART.DIM_CUSTOMER",
    "CUSTOMER_SK CUSTOMER_ID CUSTOMER_NAME "
    "CUSTOMER_TOWN CUSTOMER_REGION MARKETING_OPT_IN VALID_FROM_DTTM "
    "VALID_TO_DTTM CURRENT_IND",
)
table("MART.DIM_STORE", "STORE_SK STORE_ID STORE_NAME STORE_TOWN STORE_REGION")
table(
    "MART.DIM_PRODUCT",
    "PRODUCT_SK MENU_ITEM_ID PRODUCT_NAME "
    "CATEGORY_NAME PIZZA_SIZE IS_VEGETARIAN VALID_FROM_DTTM VALID_TO_DTTM",
)
table(
    "MART.FACT_ORDER_LINE",
    "DATE_SK CUSTOMER_SK STORE_SK PRODUCT_SK "
    "ORDER_ID LINE_NO ORDER_CHANNEL QTY LINE_AMT DELIVERED_FLAG "
    "DELIVERY_MINS",
)
table(
    "MART.ORDERS_BY_CUSTOMER_TOWN",
    "CUSTOMER_TOWN CUSTOMER_REGION "
    "YEAR_MONTH CATEGORY_NAME ORDER_COUNT PIZZA_QTY REVENUE "
    "AVG_ORDER_VALUE",
)

# --------------------------------------------------------------------------
# Job spec
# --------------------------------------------------------------------------
LOAD = [("LOAD_DTTM", "datetime()")]


def step(kind, src, tgt, maps=None, name=None, **kw):
    return dict(kind=kind, src=src, tgt=tgt, maps=maps or {}, name=name, **kw)


def raw_pos(t, style="Replace", where=None):
    return dict(
        name=f"RAW_LOAD_{t}",
        desc=f"Land POS {t.lower()} into RAW",
        steps=[
            step(
                "Extract",
                [f"POSSRC.{t}"],
                ["@1"],
                {"@1": POS[t].split() + LOAD},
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


MENU_UW = """\
proc format;
   value $menucat
      'PZ' = 'Pizza'
      'SD' = 'Side'
      'DS' = 'Dessert'
      'DR' = 'Drink'
      other = 'Other';
run;

data &_OUTPUT (keep = MENU_ITEM_ID ITEM_NAME ITEM_CATEGORY CATEGORY_NAME
                      PIZZA_SIZE BASE_PRICE IS_VEGETARIAN);
   set &_INPUT;
   length CATEGORY_NAME $30;
   ITEM_NAME = propcase(strip(ITEM_NAME));
   CATEGORY_NAME = put(ITEM_CATEGORY, $menucat.);
   PIZZA_SIZE = upcase(PIZZA_SIZE);
   BASE_PRICE = round(BASE_PRICE, 0.01);
   if missing(IS_VEGETARIAN) then IS_VEGETARIAN = 'N';
run;"""

DATE_UW = """\
data &_OUTPUT;
   attrib DATE_SK     length = 8   format = 8.
          CALENDAR_DT length = 8   format = DATE9.
          CAL_YEAR    length = 8   format = 4.
          CAL_MONTH   length = 8   format = 2.
          YEAR_MONTH  length = $7
          DAY_NAME    length = $9
          IS_WEEKEND  length = $1;
   do CALENDAR_DT = '01JAN2020'd to '31DEC2030'd;
      DATE_SK = input(put(CALENDAR_DT, yymmddn8.), 8.);
      CAL_YEAR = year(CALENDAR_DT);
      CAL_MONTH = month(CALENDAR_DT);
      YEAR_MONTH = put(CALENDAR_DT, yymmd7.);
      DAY_NAME = strip(put(CALENDAR_DT, downame9.));
      IS_WEEKEND = ifc(weekday(CALENDAR_DT) in (1, 7), 'Y', 'N');
      output;
   end;
run;"""

JOBS = [
    # ---------------------------------------------------------------- RAW
    raw_pos("CUSTOMERS"),
    raw_pos("STORES"),
    raw_pos("MENU_ITEMS"),
    raw_pos(
        "ORDERS", "Append", where="ORDER_TS >= intnx('dtday', datetime(), -1)"
    ),
    raw_pos("ORDER_LINES", "Append"),
    dict(
        name="RAW_LOAD_DELIVERIES",
        desc="Land the courier deliveries file",
        precode="%let RUN_DATE = %sysfunc(today(), yymmddn8.);",
        steps=[
            step(
                "File Reader",
                ["FILE:DELIVERIES"],
                ["@1"],
                name="Read deliveries file",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["RAW.DELIVERIES"],
                {"RAW.DELIVERIES": LOAD},
                style="Append",
                name="Load RAW.DELIVERIES",
            ),
        ],
    ),
    dict(
        name="RAW_LOAD_POSTCODES",
        desc="Land postcode to town reference",
        steps=[
            step(
                "File Reader",
                ["FILE:POSTCODES"],
                ["@1"],
                name="Read postcode file",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["RAW.POSTCODE_TOWNS"],
                {"RAW.POSTCODE_TOWNS": LOAD},
                style="Replace",
                name="Load RAW.POSTCODE_TOWNS",
            ),
        ],
    ),
    # ---------------------------------------------------------------- STG
    dict(
        name="STG_CUSTOMERS",
        desc="Cleanse and de-duplicate customers",
        steps=[
            step(
                "Extract",
                ["RAW.CUSTOMERS"],
                ["@1"],
                {
                    "@1": [
                        "CUSTOMER_ID",
                        (
                            "CUSTOMER_NAME",
                            "catx(' ', propcase(strip(FIRST_NAME)), "
                            "propcase(strip(LAST_NAME)))",
                        ),
                        ("EMAIL", "lowcase(strip(EMAIL))"),
                        ("PHONE", "compress(PHONE, , 'kd')"),
                        ("ADDRESS_LINE1", "propcase(strip(ADDRESS_LINE1))"),
                        ("POSTCODE", "upcase(compress(POSTCODE))"),
                        "SIGNUP_DT",
                        (
                            "MARKETING_OPT_IN",
                            "coalescec(MARKETING_OPT_IN, 'N')",
                        ),
                    ]
                },
                where="CUSTOMER_ID is not missing",
                name="Cleanse customers",
            ),
            step(
                "Sort",
                ["@1"],
                ["@2"],
                by="CUSTOMER_ID",
                nodupkey=True,
                name="Dedupe customers",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["STG.CUSTOMERS"],
                style="Replace",
                name="Load STG.CUSTOMERS",
            ),
        ],
    ),
    dict(
        name="STG_POSTCODES",
        desc="Standardise postcodes and towns",
        steps=[
            step(
                "Extract",
                ["RAW.POSTCODE_TOWNS"],
                ["@1"],
                {
                    "@1": [
                        ("POSTCODE", "upcase(compress(POSTCODE))"),
                        ("TOWN", "propcase(strip(TOWN))"),
                        ("COUNTY", "propcase(strip(COUNTY))"),
                        ("REGION", "propcase(strip(REGION))"),
                    ]
                },
                name="Standardise postcodes",
            ),
            step(
                "Sort",
                ["@1"],
                ["@2"],
                by="POSTCODE",
                nodupkey=True,
                name="Dedupe postcodes",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["STG.POSTCODES"],
                style="Replace",
                name="Load STG.POSTCODES",
            ),
        ],
    ),
    dict(
        name="STG_MENU_ITEMS",
        desc="Decode menu categories",
        steps=[
            step(
                "User Written",
                ["RAW.MENU_ITEMS"],
                ["@1"],
                {
                    "@1": [
                        "MENU_ITEM_ID",
                        ("ITEM_NAME", "propcase(strip(ITEM_NAME))"),
                        "ITEM_CATEGORY",
                        ("CATEGORY_NAME", "put(ITEM_CATEGORY, $menucat.)"),
                        ("PIZZA_SIZE", "upcase(PIZZA_SIZE)"),
                        ("BASE_PRICE", "round(BASE_PRICE, 0.01)"),
                        ("IS_VEGETARIAN", "coalescec(IS_VEGETARIAN, 'N')"),
                    ]
                },
                code=MENU_UW,
                name="Decode categories",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.MENU_ITEMS"],
                style="Replace",
                name="Load STG.MENU_ITEMS",
            ),
        ],
    ),
    dict(
        name="STG_DELIVERIES",
        desc="Split delivered from failed",
        steps=[
            step(
                "Splitter",
                ["RAW.DELIVERIES"],
                ["@1", "@2"],
                conds=["DELIVERY_STATUS = 'DELIVERED'", None],
                name="Split by status",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.DELIVERIES_OK"],
                {
                    "STG.DELIVERIES_OK": [
                        (
                            "DELIVERY_MINS",
                            "intck('minute', DISPATCHED_TS, DELIVERED_TS)",
                        )
                    ]
                },
                style="Replace",
                name="Load STG.DELIVERIES_OK",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["STG.DELIVERIES_FAILED"],
                style="Replace",
                name="Load STG.DELIVERIES_FAILED",
            ),
        ],
    ),
    dict(
        name="STG_ORDERS",
        desc="Yesterday's orders with delivery outcome",
        steps=[
            step(
                "Join",
                [("RAW.ORDERS", "o"), ("STG.DELIVERIES_OK", "d")],
                ["@1"],
                {
                    "@1": [
                        ("ORDER_ID", "o.ORDER_ID"),
                        ("CUSTOMER_ID", "o.CUSTOMER_ID"),
                        ("STORE_ID", "o.STORE_ID"),
                        ("ORDER_TS", "o.ORDER_TS"),
                        ("ORDER_CHANNEL", "upcase(o.ORDER_CHANNEL)"),
                        ("PAYMENT_METHOD", "o.PAYMENT_METHOD"),
                        ("ORDER_STATUS", "o.ORDER_STATUS"),
                        ("ORDER_TOTAL", "o.ORDER_TOTAL"),
                        ("DELIVERED_TS", "d.DELIVERED_TS"),
                        ("DELIVERY_MINS", "d.DELIVERY_MINS"),
                        (
                            "DELIVERED_FLAG",
                            "case when d.ORDER_ID is not "
                            "missing then 'Y' else 'N' end",
                        ),
                    ]
                },
                join="{0} as o\n      left join {1} as d\n"
                "         on o.ORDER_ID = d.ORDER_ID",
                where="o.ORDER_STATUS ne 'CANCELLED' and "
                "datepart(o.LOAD_DTTM) = today()",
                name="Join orders to deliveries",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.ORDERS"],
                style="Replace",
                name="Load STG.ORDERS",
            ),
        ],
    ),
    dict(
        name="STG_ORDER_LINES",
        desc="Price order lines from the menu",
        steps=[
            step(
                "Lookup",
                ["RAW.ORDER_LINES", "STG.MENU_ITEMS"],
                ["@1", "STG.ORDER_LINE_REJECTS"],
                {
                    "@1": [
                        "ORDER_ID",
                        "LINE_NO",
                        "MENU_ITEM_ID",
                        "QTY",
                        ("UNIT_PRICE", "coalesce(UNIT_PRICE, BASE_PRICE)"),
                        ("LINE_AMT", "QTY * coalesce(UNIT_PRICE, BASE_PRICE)"),
                    ],
                    "STG.ORDER_LINE_REJECTS": [
                        "ORDER_ID",
                        "LINE_NO",
                        "MENU_ITEM_ID",
                        "QTY",
                        "UNIT_PRICE",
                        ("ERROR_REASON", "'MENU_ITEM_ID not on menu'"),
                    ],
                },
                key="MENU_ITEM_ID",
                ret=["BASE_PRICE"],
                name="Lookup menu price",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["STG.ORDER_LINES"],
                style="Replace",
                name="Load STG.ORDER_LINES",
            ),
        ],
    ),
    # ---------------------------------------------------------------- ODS
    dict(
        name="ODS_POSTCODE",
        desc="Upsert postcode reference",
        steps=[
            step(
                "Table Loader",
                ["STG.POSTCODES"],
                ["ODS.POSTCODE"],
                {"ODS.POSTCODE": LOAD},
                style="Update/Insert",
                keys=["POSTCODE"],
                name="Upsert ODS.POSTCODE",
            ),
        ],
    ),
    dict(
        name="ODS_STORE",
        desc="Upsert stores with their town",
        steps=[
            step(
                "Join",
                [("RAW.STORES", "s"), ("ODS.POSTCODE", "p")],
                ["@1"],
                {
                    "@1": [
                        ("STORE_ID", "s.STORE_ID"),
                        ("STORE_NAME", "propcase(strip(s.STORE_NAME))"),
                        (
                            "STORE_POSTCODE",
                            "upcase(compress(s.STORE_POSTCODE))",
                        ),
                        ("STORE_TOWN", "coalescec(p.TOWN, 'Unknown')"),
                        ("STORE_REGION", "coalescec(p.REGION, 'Unknown')"),
                        ("OPENED_DT", "s.OPENED_DT"),
                        ("LOAD_DTTM", "datetime()"),
                    ]
                },
                join="{0} as s\n      left join {1} as p\n         on "
                "upcase(compress(s.STORE_POSTCODE)) = p.POSTCODE",
                name="Attach town to store",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["ODS.STORE"],
                style="Update/Insert",
                keys=["STORE_ID"],
                name="Upsert ODS.STORE",
            ),
        ],
    ),
    dict(
        name="ODS_CUSTOMER",
        desc="Customer history (type 2)",
        steps=[
            step(
                "Lookup",
                ["STG.CUSTOMERS", "ODS.POSTCODE"],
                ["@1"],
                {
                    "@1": [
                        "CUSTOMER_ID",
                        "CUSTOMER_NAME",
                        "EMAIL",
                        "PHONE",
                        "ADDRESS_LINE1",
                        "POSTCODE",
                        ("TOWN", "coalescec(TOWN, 'Unknown')"),
                        ("REGION", "coalescec(REGION, 'Unknown')"),
                        "SIGNUP_DT",
                        "MARKETING_OPT_IN",
                    ]
                },
                key="POSTCODE",
                ret=["TOWN", "REGION"],
                name="Lookup customer town",
            ),
            step(
                "SCD Type 2 Loader",
                ["@1"],
                ["ODS.CUSTOMER"],
                bk="CUSTOMER_ID",
                vkey="CUSTOMER_VERSION_ID",
                type2=[
                    "CUSTOMER_NAME",
                    "EMAIL",
                    "PHONE",
                    "ADDRESS_LINE1",
                    "POSTCODE",
                    "TOWN",
                    "REGION",
                    "MARKETING_OPT_IN",
                ],
                name="SCD2 ODS.CUSTOMER",
            ),
        ],
    ),
    dict(
        name="ODS_MENU_ITEM",
        desc="Menu item history (type 2)",
        steps=[
            step(
                "SCD Type 2 Loader",
                ["STG.MENU_ITEMS"],
                ["ODS.MENU_ITEM"],
                bk="MENU_ITEM_ID",
                vkey="MENU_ITEM_VERSION_ID",
                type2=[
                    "ITEM_NAME",
                    "CATEGORY_NAME",
                    "PIZZA_SIZE",
                    "BASE_PRICE",
                    "IS_VEGETARIAN",
                ],
                name="SCD2 ODS.MENU_ITEM",
            ),
        ],
    ),
    dict(
        name="ODS_ORDERS",
        desc="Upsert orders and order lines",
        steps=[
            step(
                "Extract",
                ["STG.ORDERS"],
                ["@1"],
                {"@1": TABLES["STG.ORDERS"]["cols"] + LOAD},
                name="Extract orders",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["ODS.PIZZA_ORDER"],
                style="Update/Insert",
                keys=["ORDER_ID"],
                name="Upsert ODS.PIZZA_ORDER",
            ),
            step(
                "Extract",
                ["STG.ORDER_LINES"],
                ["@2"],
                {"@2": TABLES["STG.ORDER_LINES"]["cols"] + LOAD},
                name="Extract order lines",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["ODS.ORDER_LINE"],
                style="Update/Insert",
                keys=["ORDER_ID", "LINE_NO"],
                name="Upsert ODS.ORDER_LINE",
            ),
        ],
    ),
    # --------------------------------------------------------------- MART
    dict(
        name="MART_DIM_DATE",
        desc="Calendar dimension",
        steps=[
            step(
                "User Written",
                [],
                ["@1"],
                {"@1": [(c, None) for c in TABLES["MART.DIM_DATE"]["cols"]]},
                code=DATE_UW,
                name="Generate calendar",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.DIM_DATE"],
                style="Replace",
                name="Load MART.DIM_DATE",
            ),
        ],
    ),
    dict(
        name="MART_DIM_CUSTOMER",
        desc="Customer dimension",
        steps=[
            step(
                "Extract",
                ["ODS.CUSTOMER"],
                ["@1"],
                {
                    "@1": [
                        ("CUSTOMER_SK", "CUSTOMER_VERSION_ID"),
                        "CUSTOMER_ID",
                        "CUSTOMER_NAME",
                        ("CUSTOMER_TOWN", "TOWN"),
                        ("CUSTOMER_REGION", "REGION"),
                        "MARKETING_OPT_IN",
                        "VALID_FROM_DTTM",
                        "VALID_TO_DTTM",
                        "CURRENT_IND",
                    ]
                },
                name="Shape customer dimension",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.DIM_CUSTOMER"],
                style="Replace",
                name="Load MART.DIM_CUSTOMER",
            ),
        ],
    ),
    dict(
        name="MART_DIM_STORE",
        desc="Store dimension",
        steps=[
            step(
                "Extract",
                ["ODS.STORE"],
                ["@1"],
                {
                    "@1": [
                        "STORE_ID",
                        "STORE_NAME",
                        "STORE_TOWN",
                        "STORE_REGION",
                    ]
                },
                name="Shape store dimension",
            ),
            step(
                "Surrogate Key Generator",
                ["@1", "MART.DIM_STORE"],
                ["@2"],
                skey="STORE_SK",
                bk="STORE_ID",
                name="Assign STORE_SK",
            ),
            step(
                "Table Loader",
                ["@2"],
                ["MART.DIM_STORE"],
                style="Update/Insert",
                keys=["STORE_ID"],
                name="Upsert MART.DIM_STORE",
            ),
        ],
    ),
    dict(
        name="MART_DIM_PRODUCT",
        desc="Product dimension",
        steps=[
            step(
                "Extract",
                ["ODS.MENU_ITEM"],
                ["@1"],
                {
                    "@1": [
                        ("PRODUCT_SK", "MENU_ITEM_VERSION_ID"),
                        "MENU_ITEM_ID",
                        ("PRODUCT_NAME", "ITEM_NAME"),
                        "CATEGORY_NAME",
                        "PIZZA_SIZE",
                        "IS_VEGETARIAN",
                        "VALID_FROM_DTTM",
                        "VALID_TO_DTTM",
                    ]
                },
                name="Shape product dimension",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.DIM_PRODUCT"],
                style="Replace",
                name="Load MART.DIM_PRODUCT",
            ),
        ],
    ),
    dict(
        name="MART_FACT_ORDER_LINE",
        desc="Order line fact",
        steps=[
            step(
                "Join",
                [
                    ("ODS.ORDER_LINE", "l"),
                    ("ODS.PIZZA_ORDER", "o"),
                    ("MART.DIM_CUSTOMER", "c"),
                    ("MART.DIM_STORE", "s"),
                    ("MART.DIM_PRODUCT", "p"),
                    ("MART.DIM_DATE", "d"),
                ],
                ["@1"],
                {
                    "@1": [
                        ("DATE_SK", "coalesce(d.DATE_SK, -1)"),
                        ("CUSTOMER_SK", "coalesce(c.CUSTOMER_SK, -1)"),
                        ("STORE_SK", "coalesce(s.STORE_SK, -1)"),
                        ("PRODUCT_SK", "coalesce(p.PRODUCT_SK, -1)"),
                        ("ORDER_ID", "l.ORDER_ID"),
                        ("LINE_NO", "l.LINE_NO"),
                        ("ORDER_CHANNEL", "o.ORDER_CHANNEL"),
                        ("QTY", "l.QTY"),
                        ("LINE_AMT", "l.LINE_AMT"),
                        ("DELIVERED_FLAG", "o.DELIVERED_FLAG"),
                        ("DELIVERY_MINS", "o.DELIVERY_MINS"),
                    ]
                },
                join="{0} as l\n      inner join {1} as o\n"
                "         on l.ORDER_ID = o.ORDER_ID\n"
                "      left join {2} as c\n"
                "         on o.CUSTOMER_ID = c.CUSTOMER_ID\n"
                "        and o.ORDER_TS between c.VALID_FROM_DTTM "
                "and c.VALID_TO_DTTM\n"
                "      left join {3} as s\n"
                "         on o.STORE_ID = s.STORE_ID\n"
                "      left join {4} as p\n"
                "         on l.MENU_ITEM_ID = p.MENU_ITEM_ID\n"
                "        and o.ORDER_TS between p.VALID_FROM_DTTM "
                "and p.VALID_TO_DTTM\n"
                "      left join {5} as d\n"
                "         on datepart(o.ORDER_TS) = d.CALENDAR_DT",
                where="o.ORDER_STATUS = 'COMPLETED'",
                name="Join lines to dimensions",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.FACT_ORDER_LINE"],
                style="Replace",
                name="Load MART.FACT_ORDER_LINE",
            ),
        ],
    ),
    dict(
        name="MART_ORDERS_BY_CUSTOMER_TOWN",
        desc="Pizza orders by customer town, month and category",
        steps=[
            step(
                "Join",
                [
                    ("MART.FACT_ORDER_LINE", "f"),
                    ("MART.DIM_CUSTOMER", "c"),
                    ("MART.DIM_DATE", "d"),
                    ("MART.DIM_PRODUCT", "p"),
                ],
                ["@1"],
                {
                    "@1": [
                        ("CUSTOMER_TOWN", "c.CUSTOMER_TOWN"),
                        ("CUSTOMER_REGION", "c.CUSTOMER_REGION"),
                        ("YEAR_MONTH", "d.YEAR_MONTH"),
                        ("CATEGORY_NAME", "p.CATEGORY_NAME"),
                        ("ORDER_COUNT", "count(distinct f.ORDER_ID)"),
                        (
                            "PIZZA_QTY",
                            "sum(case when p.CATEGORY_NAME = "
                            "'Pizza' then f.QTY else 0 end)",
                        ),
                        ("REVENUE", "sum(f.LINE_AMT)"),
                        (
                            "AVG_ORDER_VALUE",
                            "calculated REVENUE / calculated ORDER_COUNT",
                        ),
                    ]
                },
                join="{0} as f\n      inner join {1} as c\n"
                "         on f.CUSTOMER_SK = c.CUSTOMER_SK\n"
                "      inner join {2} as d\n"
                "         on f.DATE_SK = d.DATE_SK\n"
                "      inner join {3} as p\n"
                "         on f.PRODUCT_SK = p.PRODUCT_SK",
                group="c.CUSTOMER_TOWN, c.CUSTOMER_REGION, d.YEAR_MONTH, "
                "p.CATEGORY_NAME",
                name="Aggregate by town",
            ),
            step(
                "Table Loader",
                ["@1"],
                ["MART.ORDERS_BY_CUSTOMER_TOWN"],
                style="Replace",
                name="Load ORDERS_BY_CUSTOMER_TOWN",
            ),
        ],
    ),
]
LAYER = {"RAW": "01 RAW", "STG": "02 STG", "ODS": "03 ODS", "MART": "04 MART"}

# --------------------------------------------------------------------------
# Expression -> input columns
# --------------------------------------------------------------------------
KW = set(
    "AS CASE WHEN THEN ELSE END AND OR NOT IN IS NULL LIKE BETWEEN "
    "DISTINCT MISSING NE EQ GT LT GE LE".split()
)


def idents(expr: str) -> list[tuple[str | None, str, bool]]:
    s = re.sub(r"'[^']*'\w*", " ", expr)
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
    s = f"attrib {col} length = {dollar}{ln} format = {fmt}"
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
        f"length = {ln}\n            format = {fmt}\n"
        f"            label = '{col}'"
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
        self.edges: list[dict] = []  # step-level column edges
        self.reads: list[str] = []
        self.writes: list[str] = []
        self.steps_meta: list[dict] = []
        self.step_kind: dict[str, str] = {}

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
        if tgt.startswith("@"):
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
            ins = []
            for a, c, calc in idents(expr) if expr else []:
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
        steps_txt = []
        for st in sp["steps"]:
            steps_txt.append(self.render_step(st))
        self.reads = [r for r in dict.fromkeys(self.reads) if r[0] != "@"]
        self.writes = [r for r in dict.fromkeys(self.writes) if r[0] != "@"]
        perf = self.layer in ("RAW", "MART")
        hdr = [
            "/" + "*" * W,
            bline("Job:", self.name, self.id),
            bline("Description:", sp["desc"]),
            bline(),
            bline("Metadata Server:", "meta.pizza.example"),
            bline("Port:", "8561"),
            bline("Location:", f"/Pizza Co/Jobs/{LAYER[self.layer]}"),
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
        pre = PRELUDE.format(jid=self.id, job=self.name)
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
        body, rc = getattr(
            self, "b_" + kind.replace(" ", "_").replace("/", "_").lower()
        )(st, srcs, mapsets)
        out.append(body)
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

    def skg_order(self, srcs, st):
        return srcs  # STORE_SK comes from the target itself (self-read)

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
                eng = "BASE" if not r.startswith("POSSRC") else "ORACLE"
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
        tgt = st["tgt"][0]
        t = self.sas(tgt)
        items = ",\n      ".join(sel(c, e) for c, e in ms[tgt])
        frm = st["join"].format(*[self.sas(s) for s in srcs])
        where = f"\n   where\n      {st['where']}" if st.get("where") else ""
        grp = f"\n   group by\n      {st['group']}" if st.get("group") else ""
        lib, mem = t.split(".")
        return (
            f"proc datasets lib = {lib} nolist nowarn memtype = "
            f"(data view);\n   delete {mem};\nquit;\n\n"
            f"proc sql;\n   create table {t} as\n   select\n      "
            f"{items}\n   from\n      {frm}{where}{grp}\n   ;\nquit;",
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
            ins = [b for _, b, _ in idents(e)] if e else []
            out += [
                f"{p}_name = {c};",
                f"{p}_table = {self.sas(tgt)};",
                f"{p}_length = {ln};",
                f"{p}_type = {t};",
                f"{p}_format = {fmt};",
            ]
            for j, x in enumerate(dict.fromkeys(ins)):
                out.append(f"{p}_input{j if j else ''} = {x};")
            out.append(f"{p}_input_count = {len(set(ins))};")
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
%let metaServer     = %nrquote(meta.pizza.example);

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
    <XMLSelect search="JFJob[@PublicType='DeployedFlow'][@Name='FL_PIZZA_DAILY']"/>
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
            f"/sas/pizza/logs/{j.name}_#Y.#m.#d_#H.#M.#s.log -batch "
            f"-noterminal -logparm &quot;rollover=session&quot; -sysin "
            f"/sas/pizza/jobs/{j.name}.sas"
        )
        steps.append(f"""\
              <TransformationStep Id="{sid}" Name="{j.name}">
                <Transformations>
                  <JFJob Id="{oid("C5")}" Name="{j.name}" PublicType="DeployedJob" Desc="{j.spec["desc"]}" MetadataCreated="{ts}" MetadataUpdated="{ts}">
                    <SourceCode>
                      <File Id="{oid("CA")}" Name="{j.name}.sas" FileName="{j.name}.sas">
                        <Directories>
                          <Directory Id="{REPO}.CB000001" Name="Pizza Deployment" DirectoryName="/sas/pizza/jobs"/>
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
    <JFJob Id="{flow_id}" Name="FL_PIZZA_DAILY" PublicType="DeployedFlow" Desc="Pizza warehouse daily load RAW to MART" MetadataCreated="{ts}" MetadataUpdated="{ts}">
      <JobActivities>
        <TransformationActivity Id="{act_id}" Name="FL_PIZZA_DAILY">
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
    "CUSTOMERS": "Registered customers from the till and app",
    "STORES": "Pizza shops",
    "MENU_ITEMS": "Menu as sold",
    "ORDERS": "Order headers",
    "ORDER_LINES": "Items on each order",
    "DELIVERIES": "Courier delivery outcomes",
    "POSTCODE_TOWNS": "Postcode to town reference",
    "POSTCODES": "Cleansed postcode to town reference",
    "DELIVERIES_OK": "Delivered orders",
    "DELIVERIES_FAILED": "Deliveries that did not complete",
    "ORDER_LINE_REJECTS": "Order lines whose menu item is unknown",
    "POSTCODE": "Postcode to town, integrated",
    "STORE": "Store, integrated",
    "CUSTOMER": "Customer history, one row per version",
    "MENU_ITEM": "Menu item history, one row per version",
    "PIZZA_ORDER": "Order, integrated",
    "ORDER_LINE": "Order line, integrated",
    "DIM_DATE": "Calendar dimension",
    "DIM_CUSTOMER": "Customer dimension",
    "DIM_STORE": "Store dimension",
    "DIM_PRODUCT": "Product dimension",
    "FACT_ORDER_LINE": "One row per order line sold",
    "ORDERS_BY_CUSTOMER_TOWN": "Orders, pizzas and revenue by customer town, month and category",
}
COL_DESC = {
    "CUSTOMER_ID": "Customer number from the till system",
    "FIRST_NAME": "Customer first name",
    "LAST_NAME": "Customer surname",
    "CUSTOMER_NAME": "Customer full name, proper case",
    "EMAIL": "Contact email",
    "PHONE": "Contact phone, digits only",
    "ADDRESS_LINE1": "First line of delivery address",
    "POSTCODE": "Postcode, upper case, no spaces",
    "SIGNUP_DT": "Date the customer registered",
    "MARKETING_OPT_IN": "Y if the customer accepts marketing",
    "STORE_ID": "Store number",
    "STORE_NAME": "Store trading name",
    "STORE_POSTCODE": "Store postcode",
    "OPENED_DT": "Date the store opened",
    "MENU_ITEM_ID": "Menu item number",
    "ITEM_NAME": "Menu item name",
    "ITEM_CATEGORY": "Category code: PZ, SD, DS, DR",
    "CATEGORY_NAME": "Category: Pizza, Side, Dessert, Drink",
    "PIZZA_SIZE": "Size: SMALL, MEDIUM, LARGE",
    "BASE_PRICE": "List price in GBP",
    "IS_VEGETARIAN": "Y if suitable for vegetarians",
    "ORDER_ID": "Order number",
    "ORDER_TS": "When the order was placed",
    "ORDER_CHANNEL": "APP, WEB, PHONE or INSTORE",
    "PAYMENT_METHOD": "CARD, CASH or VOUCHER",
    "ORDER_STATUS": "COMPLETED, CANCELLED or REFUNDED",
    "ORDER_TOTAL": "Order value in GBP as charged",
    "LINE_NO": "Line number within the order",
    "QTY": "Quantity ordered",
    "UNIT_PRICE": "Price charged per unit in GBP",
    "LINE_AMT": "QTY times unit price in GBP",
    "DELIVERY_ID": "Courier delivery number",
    "DRIVER_ID": "Courier driver code",
    "DISPATCHED_TS": "When the driver left the store",
    "DELIVERED_TS": "When the order reached the customer",
    "DELIVERY_STATUS": "DELIVERED, FAILED or RETURNED",
    "DELIVERY_MINS": "Minutes from dispatch to delivery",
    "DELIVERED_FLAG": "Y if a successful delivery exists",
    "TOWN": "Town",
    "COUNTY": "County",
    "REGION": "Sales region",
    "STORE_TOWN": "Town of the store",
    "STORE_REGION": "Region of the store",
    "ERROR_REASON": "Why the row was rejected",
    "LOAD_DTTM": "When the row was loaded",
    "RECORD_DIGEST": "MD5 of the tracked columns, for change detection",
    "VALID_FROM_DTTM": "Version valid from",
    "VALID_TO_DTTM": "Version valid to; 31DEC9999 for the current version",
    "CURRENT_IND": "Y for the current version",
    "CUSTOMER_VERSION_ID": "Retained key of the customer version",
    "MENU_ITEM_VERSION_ID": "Retained key of the menu item version",
    "CUSTOMER_SK": "Customer surrogate key",
    "STORE_SK": "Store surrogate key",
    "PRODUCT_SK": "Product surrogate key",
    "DATE_SK": "Date key YYYYMMDD",
    "CALENDAR_DT": "Calendar date",
    "CAL_YEAR": "Calendar year",
    "CAL_MONTH": "Calendar month number",
    "YEAR_MONTH": "Year and month, YYYY-MM",
    "DAY_NAME": "Day of week",
    "IS_WEEKEND": "Y on Saturday and Sunday",
    "CUSTOMER_TOWN": "Customer's town",
    "CUSTOMER_REGION": "Customer's region",
    "PRODUCT_NAME": "Product name",
    "ORDER_COUNT": "Distinct orders",
    "PIZZA_QTY": "Pizzas sold",
    "REVENUE": "Sum of line amounts in GBP",
    "AVG_ORDER_VALUE": "Revenue divided by distinct orders",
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
        Engine="ORACLE" if lib == "POSSRC" else "BASE",
    )
    return table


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


def jobs_xml(jobs: list[Job], when: datetime) -> str:
    root, objs = _envelope("Job")
    ts = when.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    for j in jobs:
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
                fm = _el(fms, "FeatureMap", Id=oid("C1"), Name=col)
                fs = _el(fm, "FeatureSources")
                for p in e["from"]:
                    _col(fs, j, p)
                _col(_el(fm, "FeatureTargets"), j, e["to"])
                if (
                    e["expr"]
                    and e["expr"] != col
                    and not e["expr"].endswith("." + col)
                ):
                    _el(
                        _el(fm, "SourceCode"),
                        "TextStore",
                        Id=oid("CE"),
                        Name=f"{col} expression",
                        StoredText=e["expr"],
                    )
            if st.get("code"):
                _el(
                    _el(cm, "SourceCode"),
                    "TextStore",
                    Id=oid("CE"),
                    Name=f"{st['name']} code",
                    StoredText=st["code"],
                )
    return _tail(root)


RUN_ID = "0193a5c0-7e2b-7c3d-9a41-5f6e8d2b1c07"
RUN_SPLIT = 12


def _csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def run_folder(jobs: list[Job], deps: dict[str, list[str]], when: datetime):
    """Spec-shaped promoted run folder: copy CSV, requests, 2 responses."""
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
                        "/sas/pizza/etl/flow_job_table.sas7bdat",
                        stamp,
                        "FL_PIZZA_DAILY",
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
        eng = "ORACLE" if lib == "POSSRC" else "BASE"
        _el(
            _el(pe, "TablePackage"),
            "SASLibrary",
            Id=_lib_id(lib),
            Name=LIBS[lib][0],
            Libref=lib,
            Engine=eng,
        )
        _el(
            _el(pe, "Trees"),
            "Tree",
            Id=f"{REPO}.CF0000{len(lib)}",
            Name=LIBS[lib][2].rsplit("/", 1)[1],
        )
    return _tail(root)


# --------------------------------------------------------------------------
# Logs (simulated batch run of each deployed job)
# --------------------------------------------------------------------------
SEED_ROWS = {
    "POSSRC.CUSTOMERS": 48210,
    "POSSRC.STORES": 37,
    "POSSRC.MENU_ITEMS": 64,
    "POSSRC.ORDERS": 1873,
    "POSSRC.ORDER_LINES": 5104,
    "RAW.ORDERS": 641220,
    "RAW.ORDER_LINES": 1748311,
    "RAW.DELIVERIES": 402118,
    "ODS.CUSTOMER": 51877,
    "ODS.MENU_ITEM": 91,
    "ODS.PIZZA_ORDER": 639347,
    "ODS.ORDER_LINE": 1743207,
    "FILE:DELIVERIES": 1288,
    "FILE:POSTCODES": 2140,
    "MART.DIM_STORE": 37,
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
        data = re.search(r"data = (\S+)", text, re.I)[1].upper()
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
            "      Licensed to PIZZA CO (FICTIONAL), Site 70000000.",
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
        m = re.match(r"%put\s+(.*);$", s, re.I)
        if m:
            msg = re.sub(r"%str\((.*)\)", r"\1", m[1])
            out.append(_resolve(msg, mv))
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
        "target": "STG.CUSTOMERS.PHONE",
        "doc_source": "RAW.CUSTOMERS.MOBILE_NO",
        "code_source": "RAW.CUSTOMERS.PHONE",
    },
    {
        "kind": "missing from doc",
        "target": "MART.FACT_ORDER_LINE.DELIVERY_MINS",
    },
    {
        "kind": "different rule",
        "target": "MART.ORDERS_BY_CUSTOMER_TOWN.REVENUE",
        "doc_rule": "sum(QTY * UNIT_PRICE)",
        "doc_source": "ODS.ORDER_LINE.UNIT_PRICE",
    },
    {
        "kind": "planned, not built",
        "target": "MART.DIM_CUSTOMER.LOYALTY_TIER",
        "doc_source": "CRM.LOYALTY.TIER",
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


def mapping_xlsx(jobs: list[Job], path: Path) -> None:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mapping"
    head = ["source", "target", "job", "layer", "rule", "target_type", "notes"]
    ws.append(head)
    skip = {d["target"] for d in DRIFT if d["kind"] == "missing from doc"}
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
            for d in DRIFT:
                if d["target"] == tgt and d["kind"] == "renamed source":
                    srcs = [d["doc_source"]]
                    rule = "compress(MOBILE_NO, , 'kd')"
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
    ws.append(
        [
            "CRM.LOYALTY.TIER",
            "MART.DIM_CUSTOMER.LOYALTY_TIER",
            "MART_DIM_CUSTOMER",
            "MART",
            "Direct move",
            "Char(10)",
            "Phase 2",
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
    wb.save(path)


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
        "True column lineage of the Pizza Co estate, generated with the "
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
        "pizza_mapping_spec.xlsx is the analyst's doc and drifts on "
        "purpose; this workbook does not.",
    ):
        rd.append([line])
    for ws in wb.worksheets:
        for c in ws[1]:
            c.font = Font(bold=True)
        ws.freeze_panes = "A2"
    wb.save(path)


def _clean(text: str) -> str:
    return "\n".join(x.rstrip() for x in text.splitlines()) + "\n"


def main() -> None:
    (HERE / "jobs").mkdir(exist_ok=True)
    (HERE / "flow").mkdir(exist_ok=True)
    base = datetime(2026, 12, 11, 14, 0, 0)
    jobs = []
    for n, spec in enumerate(JOBS, 1):
        j = Job(spec, n)
        text = j.render(base + timedelta(minutes=3 * n, seconds=7 * n))
        (HERE / "jobs" / f"{j.name}.sas").write_text(_clean(text))
        jobs.append(j)

    writer = {}
    for j in jobs:
        for t in j.writes:
            writer.setdefault(t, j.name)
    deps = {
        j.name: sorted(
            {writer[t] for t in j.reads if t in writer and writer[t] != j.name}
        )
        for j in jobs
    }

    lineage = {
        "jobs": {},
        "flow": {"name": "FL_PIZZA_DAILY", "dependencies": deps},
    }
    for j in jobs:
        lineage["jobs"][j.name] = {
            "file": f"jobs/{j.name}.sas",
            "reads": j.reads,
            "writes": j.writes,
            "trigger": dict(
                zip(("text", "type"), trigger_of(deps[j.name]), strict=True)
            ),
            "columns": collapse(j),
            "steps": j.edges,
        }
    (HERE / "expected_lineage.json").write_text(
        json.dumps(lineage, indent=2) + "\n"
    )
    req, resp = flow_xml(jobs, deps)
    (HERE / "flow" / "FL_PIZZA_DAILY.request.xml").write_text(req)
    (HERE / "flow" / "FL_PIZZA_DAILY.response.xml").write_text(resp)

    md = HERE / "metadata"
    md.mkdir(exist_ok=True)
    (md / "jobs.request.xml").write_text(JOBS_REQUEST)
    (md / "jobs.response.xml").write_text(jobs_xml(jobs, base))
    (md / "tables.request.xml").write_text(TABLES_REQUEST)
    (md / "tables.response.xml").write_text(tables_xml(base))
    run_folder(jobs, deps, base)
    logs = HERE / "logs"
    logs.mkdir(exist_ok=True)
    for j in jobs:
        stamp = (RUN + timedelta(minutes=j.n)).strftime("%Y.%m.%d_%H.%M.%S")
        (logs / f"{j.name}_{stamp}.log").write_text(
            _clean(sim_log(j, (HERE / "jobs" / f"{j.name}.sas").read_text()))
        )
    mapping_xlsx(jobs, HERE / "pizza_mapping_spec.xlsx")
    lineage_xlsx(jobs, HERE / "pizza_column_lineage.xlsx")
    lineage["mapping_doc_drift"] = DRIFT
    (HERE / "expected_lineage.json").write_text(
        json.dumps(lineage, indent=2) + "\n"
    )

    # Self-check: end-to-end lineage reaches the sources it should.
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

    rev = up("MART.ORDERS_BY_CUSTOMER_TOWN.REVENUE")
    assert {
        "POSSRC.ORDER_LINES.QTY",
        "POSSRC.ORDER_LINES.UNIT_PRICE",
        "POSSRC.MENU_ITEMS.BASE_PRICE",
    } <= rev, rev
    town = up("MART.ORDERS_BY_CUSTOMER_TOWN.CUSTOMER_TOWN")
    assert "FILE:POSTCODES.TOWN" in town, town
    aov = up("MART.ORDERS_BY_CUSTOMER_TOWN.AVG_ORDER_VALUE")
    assert (
        "POSSRC.ORDERS.ORDER_ID" in aov or "POSSRC.ORDER_LINES.ORDER_ID" in aov
    ), aov
    assert deps["MART_ORDERS_BY_CUSTOMER_TOWN"] == [
        "MART_DIM_CUSTOMER",
        "MART_DIM_DATE",
        "MART_DIM_PRODUCT",
        "MART_FACT_ORDER_LINE",
    ], deps["MART_ORDERS_BY_CUSTOMER_TOWN"]
    print(
        f"{len(jobs)} jobs, flow and expected_lineage.json written; "
        "self-check passed"
    )


if __name__ == "__main__":
    main()
