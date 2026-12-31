"""Jobs for the DI transforms for history, dates and checks (#238).

The same shape as ``sql_jobs``: each step lists the columns it writes
(``partial``) and, by hand from the business rule, every input column that
can fill each one (``feeds``). A generated key, a constant and a column
only chosen by a condition have no input.
"""

COLS = """
OPERATOR_KEY N 8 8.
EFF_FROM_DT N 8 date9.
EFF_TO_DT N 8 date9.
DQ_STATUS C 8
"""

OPERATOR = "ODS.OPERATOR"
DAILY = "MART.LINE_PUNCTUALITY_DAILY"
CURRENT = "MART.OPERATOR_CURRENT"
PERIOD = "MART.LINE_ON_TIME_PERIOD"
CHECKED = "MART.OPERATOR_CHECKED"

NAMES = "NOC_CODE OPERATOR_NAME TRAFFIC_REGION"

TABLES = {
    CURRENT: f"OPERATOR_KEY {NAMES}",
    PERIOD: "LINE_NUMBER ON_TIME_PCT EFF_FROM_DT EFF_TO_DT",
    CHECKED: f"{NAMES} DQ_STATUS",
}

TABLE_DESC = {
    "OPERATOR_CURRENT": "Operators as they are now (type 1)",
    "LINE_ON_TIME_PERIOD": "When each on-time figure of a line applied",
    "OPERATOR_CHECKED": "Operators after the quality checks",
}

COL_DESC = {
    "OPERATOR_KEY": "Generated key of the operator",
    "EFF_FROM_DT": "First day the figure applies",
    "EFF_TO_DT": "Last day the figure applies",
    "DQ_STATUS": "Whether a check replaced a value",
}


def _of(ref: str, *cols: str) -> list:
    return [(ref, c) for c in cols]


def jobs(step) -> list[dict]:
    def job(name, desc, kind, src, tgt, step_name, rows, by=None, own=()):
        """``rows``: each column the step writes, as (name, expression as
        the code has it, the input columns it can be filled from). With
        ``by``, a Sort first orders the rows, after an Extract of the
        columns ``own`` if the step needs only those."""
        steps = []
        srcs = [src]
        if own:
            steps.append(
                step(
                    "Extract",
                    srcs,
                    ["@0"],
                    {"@0": list(own)},
                    name=f"Read for {step_name}",
                )
            )
            srcs = ["@0"]
        if by:
            steps.append(
                step(
                    "Sort", srcs, ["@1"], by=by, name=f"Order for {step_name}"
                )
            )
            srcs = ["@1"]
        if kind == "SCD Type 1 Loader":
            srcs.append(tgt)
        steps.append(
            step(
                kind,
                srcs,
                [tgt],
                {tgt: [(col, expr) for col, expr, _ in rows]},
                name=step_name,
                feeds={col: used for col, _, used in rows},
                partial=True,
            )
        )
        return dict(name=name, desc=desc, steps=steps)

    def copy(ref, col):
        return (col, col, _of(ref, col))

    return [
        job(
            "MART_OPERATOR_CURRENT",
            "Keep the latest details of each operator",
            "SCD Type 1 Loader",
            OPERATOR,
            CURRENT,
            "SCD1 operators",
            [
                # A row the source no longer has keeps what it held.
                ("OPERATOR_KEY", "etls_nextKey", _of(CURRENT, "OPERATOR_KEY")),
                *(
                    (c, c, _of("@1", c) + _of(CURRENT, c))
                    for c in NAMES.split()
                ),
            ],
            by="NOC_CODE",
        ),
        job(
            "MART_LINE_ON_TIME_PERIOD",
            "Date the span of each daily on-time figure",
            "Key Effective Date",
            DAILY,
            PERIOD,
            "Date the on-time figures",
            [
                copy("@1", "LINE_NUMBER"),
                copy("@1", "ON_TIME_PCT"),
                ("EFF_FROM_DT", "CALENDAR_DT", _of("@1", "CALENDAR_DT")),
                # `if first.LINE_NUMBER` chooses the value.
                (
                    "EFF_TO_DT",
                    "etls_nextDt - 1",
                    _of("@1", "CALENDAR_DT", "LINE_NUMBER"),
                ),
            ],
            by="LINE_NUMBER descending CALENDAR_DT",
            own=["LINE_NUMBER", "CALENDAR_DT", "ON_TIME_PCT"],
        ),
        job(
            "MART_OPERATOR_CHECKED",
            "Check the operators and fill what is missing",
            "Data Validation",
            OPERATOR,
            CHECKED,
            "Validate operators",
            [
                copy(OPERATOR, "NOC_CODE"),
                (
                    "OPERATOR_NAME",
                    "NOC_CODE",
                    _of(OPERATOR, "OPERATOR_NAME", "NOC_CODE"),
                ),
                (
                    "TRAFFIC_REGION",
                    "'Unknown'",
                    _of(OPERATOR, "TRAFFIC_REGION"),
                ),
                # Which value it gets is chosen by the two tests for a
                # missing name, so both columns are its sources.
                (
                    "DQ_STATUS",
                    "'REPLACED'",
                    _of(OPERATOR, "OPERATOR_NAME", "TRAFFIC_REGION"),
                ),
            ],
        ),
    ]


# -------------------------------------------------------------------------
# Generated code, in our own words. SAS does not document what Key
# Effective Date and Data Validation generate.
# -------------------------------------------------------------------------
def b_scd_type_1_loader(job, st, srcs, maps, cols):
    tgt, incoming = st["tgt"][0], job.sas(srcs[0])
    names = " ".join(c for c, _ in maps if c != "OPERATOR_KEY")
    return (
        "%let etls_maxKey = 0;\n"
        "proc sql noprint;\n"
        "   select coalesce(max(OPERATOR_KEY), 0) into :etls_maxKey\n"
        f"   from {tgt};\n"
        "quit;\n\n"
        f"data {tgt};\n"
        f"   merge {tgt} (keep = OPERATOR_KEY {names})\n"
        f"         {incoming} (keep = {names});\n"
        "   by NOC_CODE;\n"
        "   retain etls_nextKey &etls_maxKey;\n"
        "   if missing(OPERATOR_KEY) then do;\n"
        "      etls_nextKey + 1;\n"
        "      OPERATOR_KEY = etls_nextKey;\n"
        "   end;\n"
        "   drop etls_nextKey;\n"
        "run;",
        "&syserr",
    )


def b_key_effective_date(job, st, srcs, maps, cols):
    tgt = st["tgt"][0]
    return (
        f"data {tgt} (keep = {' '.join(c for c, _ in maps)});\n"
        f"   set {job.sas(srcs[0])}\n"
        "          (keep = LINE_NUMBER CALENDAR_DT ON_TIME_PCT);\n"
        "   by LINE_NUMBER;\n"
        "   EFF_FROM_DT = CALENDAR_DT;\n"
        "   etls_nextDt = lag(CALENDAR_DT);\n"
        "   if first.LINE_NUMBER then EFF_TO_DT = '31DEC9999'd;\n"
        "   else EFF_TO_DT = etls_nextDt - 1;\n"
        "run;",
        "&syserr",
    )


def b_data_validation(job, st, srcs, maps, cols):
    tgt, src = st["tgt"][0], srcs[0]
    names = " ".join(c for c, _ in maps if c != "DQ_STATUS")
    return (
        f"data {tgt};\n"
        f"   set {src} (keep = {names});\n"
        "   length DQ_STATUS $8;\n"
        "   if missing(NOC_CODE) then delete;\n"
        "   DQ_STATUS = 'OK';\n"
        "   if missing(OPERATOR_NAME) then do;\n"
        "      OPERATOR_NAME = NOC_CODE;\n"
        "      DQ_STATUS = 'REPLACED';\n"
        "   end;\n"
        "   if missing(TRAFFIC_REGION) then do;\n"
        "      TRAFFIC_REGION = 'Unknown';\n"
        "      DQ_STATUS = 'REPLACED';\n"
        "   end;\n"
        "run;",
        "&syserr",
    )


BODIES = {
    "SCD Type 1 Loader": b_scd_type_1_loader,
    "Key Effective Date": b_key_effective_date,
    "Data Validation": b_data_validation,
}
STATEMENTS = {
    "SCD Type 1 Loader": r"data .*?\nrun;",
    "Key Effective Date": r"data .*?\nrun;",
    "Data Validation": r"data .*?\nrun;",
}
LINEAGE_CHECKS = {
    f"{CURRENT}.OPERATOR_NAME": {"FILE:OPERATORS.OPERATOR_NAME"},
    f"{PERIOD}.EFF_TO_DT": {
        "MART.DIM_DATE.CALENDAR_DT",
    },
    f"{CHECKED}.OPERATOR_NAME": {"FILE:OPERATORS.OPERATOR_NAME"},
}
KIND_FLOOR = {
    "SCD Type 1 Loader": 1,
    "Key Effective Date": 1,
    "Data Validation": 1,
}
