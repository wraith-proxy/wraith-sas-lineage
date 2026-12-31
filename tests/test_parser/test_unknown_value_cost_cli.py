"""An unknown macro value costs only what it may change."""

import pytest

from tests.test_parser.conftest import column_sources

_SET = (
    "data _null_; set ref.run_control;\n"
    "  call symputx('from_dt', period_start);\n"
    "run;\n"
)


def _columns(parsed: dict, table: str) -> set[str]:
    (ident,) = [
        t["id"]
        for t in parsed["tables"]
        if f"{t['libref']}.{t['name']}".upper() == table
    ]
    return {
        c["name"].upper() for c in parsed["columns"] if c["table_id"] == ident
    }


def _gapped(parsed: dict, table: str) -> set[str | None]:
    """The columns of `table` with a Gap; None for a Gap on the table."""
    names = {c["id"]: c["name"].upper() for c in parsed["columns"]}
    tabs = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in parsed["tables"]
    }
    return {
        names.get(g["column_id"])
        for g in parsed["gaps"]
        if tabs[g["table_id"]] == table
    }


def _named(parsed: dict, name: str) -> bool:
    return any(f"&{name}" in f["context"] for f in parsed["flags"])


@pytest.mark.parametrize(
    "chooses",
    [
        "where shift_date > &from_dt;",
        "if shift_date ge &from_dt;",
        'where shift_date > "&from_dt"d;',
        "if shift_date > &from_dt and driver_id ne . then delete;",
    ],
)
def test_an_unknown_value_that_chooses_rows_costs_no_column(
    parse_jobs, chooses
):
    code = _SET + (
        "data mart.shifts;\n"
        "  set ods.shifts(keep=driver_id start_tm end_tm shift_date);\n"
        f"  {chooses}\n"
        "  hrs = (end_tm - start_tm) / 3600;\n"
        "run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.SHIFTS", "HRS") == {
        "ODS.SHIFTS.END_TM",
        "ODS.SHIFTS.START_TM",
    }
    assert column_sources(parsed, "MART.SHIFTS", "DRIVER_ID") == {
        "ODS.SHIFTS.DRIVER_ID"
    }
    assert _gapped(parsed, "MART.SHIFTS") == set()
    assert _named(parsed, "from_dt")


@pytest.mark.parametrize(
    "item",
    [
        "sum(worked) > &from_dt as over_limit",
        "(sum(worked) > &from_dt) as over_limit",
        "sum(worked) - &from_dt as over_limit",
    ],
)
def test_an_unknown_value_in_one_select_item_costs_that_column(
    parse_jobs, item
):
    code = _SET + (
        "proc sql;\n"
        "  create table mart.agg as\n"
        f"  select driver_id, sum(worked) as worked_hrs, {item}\n"
        "  from ods.shifts group by driver_id;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.AGG", "DRIVER_ID") == {
        "ODS.SHIFTS.DRIVER_ID"
    }
    assert column_sources(parsed, "MART.AGG", "WORKED_HRS") == {
        "ODS.SHIFTS.WORKED"
    }
    assert _gapped(parsed, "MART.AGG") == {"OVER_LIMIT"}


def test_an_unknown_value_in_an_assignment_costs_that_column(parse_jobs):
    code = _SET + (
        "data mart.shifts;\n"
        "  set ods.shifts(keep=driver_id worked);\n"
        "  over = worked - &from_dt;\n"
        "  twice = worked * 2;\n"
        "run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.SHIFTS", "TWICE") == {
        "ODS.SHIFTS.WORKED"
    }
    assert column_sources(parsed, "MART.SHIFTS", "DRIVER_ID") == {
        "ODS.SHIFTS.DRIVER_ID"
    }
    assert _gapped(parsed, "MART.SHIFTS") == {"OVER"}


@pytest.mark.parametrize(
    "statement",
    [
        "where &from_dt;",
        "keep &from_dt;",
        "x = &from_dt;",
        "set &from_dt;",
        "rename driver_id=&from_dt;",
    ],
)
def test_an_unknown_value_that_may_be_more_than_one_keeps_the_gap(
    parse_jobs, statement
):
    if statement == "x = &from_dt;":
        statement = "x = &from_dt worked;"
    code = _SET + (
        "data mart.shifts;\n"
        "  set ods.shifts(keep=driver_id worked);\n"
        f"  {statement}\n"
        "run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert None in _gapped(parsed, "MART.SHIFTS")


_LIST = (
    "proc sql noprint;\n"
    "  select route_id into :night separated by ',' from ref.routes;\n"
    "quit;\n"
    "data work.base; set ods.trips(keep=route_id d); run;\n"
    "proc sql;\n"
    "  create table mart.e as\n"
    "  select s.* from work.base as s where s.route_id in (&night);\n"
    "quit;\n"
)


def _unknown(parsed: dict, name: str) -> bool:
    """Whether a flag says that the value of `name` is not known."""
    said = f"the value of {name} is not known"
    return any(said in f["context"] for f in parsed["flags"])


def _append(base: str, param: str = "", call: str = "") -> str:
    return (
        f"%macro m({param});\n"
        f"  proc append base={base} data=work.base; run;\n"
        "%mend;\n"
        f"%m({call})\n"
    )


@pytest.mark.parametrize(
    "writer",
    [
        _append("&out", "out=work.all"),
        _append("&out", "out=work.all", "out=mart.night"),
        _append("mart.&name", "name"),
        _append("&lib..history", "lib"),
        _append("ref.hist_&yr", "yr"),
        _append("ref.&yr._old", "yr"),
    ],
)
def test_a_written_name_that_cannot_be_the_table_leaves_a_list_known(
    parse_jobs, writer
):
    parsed = parse_jobs({"JOB_A": _LIST + writer})
    assert "WORK.BASE.D" in column_sources(parsed, "MART.E", "D")
    assert not _unknown(parsed, "&night")


@pytest.mark.parametrize(
    "writer",
    [
        _append("&out", "out=work.all", "out=ref.routes"),
        _append("&out", "out=work.all", "out=&target"),
        _append("&out", "out=ref.routes"),
        _append("&out", "out"),
        _append("ref.&name", "name"),
        _append("&lib..routes", "lib"),
        _append("ref.rou&end", "end"),
        _append("&out", "out=work.all") + "%let out = ref.routes;\n",
    ],
)
def test_a_written_name_that_may_be_the_table_leaves_a_list_unknown(
    parse_jobs, writer
):
    parsed = parse_jobs({"JOB_A": _LIST + writer})
    assert _unknown(parsed, "&night")


_TRIPS = "data work.a; set ods.a(keep=k jdate km old); run;\n"


@pytest.mark.parametrize(
    "source",
    [
        "ods.a(where=(month(jdate)<=3))",
        "ods.a(where=(month(jdate)<=3) obs=10)",
        "ods.a(keep=k km) as t",
        "ods.a(drop=old)",
        "ods.a(keep=k old rename=(old=km))",
    ],
)
def test_data_set_options_in_sql_are_read(parse_jobs, source):
    renamed = "rename" in source
    code = (
        "proc sql;\n"
        "  create table mart.q as\n"
        f"  select k, sum(km) as km from {source} group by k;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.Q", "K") == {"ODS.A.K"}
    assert column_sources(parsed, "MART.Q", "KM") == {
        "ODS.A.OLD" if renamed else "ODS.A.KM"
    }
    assert _gapped(parsed, "MART.Q") == set()


@pytest.mark.parametrize(
    "options, expected",
    [
        ("(drop=old)", {"K", "JDATE", "KM"}),
        ("(rename=(old=miles))", {"K", "JDATE", "KM", "MILES"}),
        ("(keep=k km where=(km > 0))", {"K", "KM"}),
    ],
)
def test_data_set_options_shape_a_star(parse_jobs, options, expected):
    code = _TRIPS + (
        "proc sql;\n"
        f"  create table mart.q as select * from work.a{options};\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert _columns(parsed, "MART.Q") == expected
    assert _gapped(parsed, "MART.Q") == set()
    if "MILES" in expected:
        assert column_sources(parsed, "MART.Q", "MILES") >= {"WORK.A.OLD"}


def test_data_set_options_on_a_joined_table_are_read(parse_jobs):
    code = (
        "proc sql;\n"
        "  create table mart.q as\n"
        "  select a.k, b.name\n"
        "  from ods.a(where=(k > 0)) as a\n"
        "  left join ref.b(keep=k name) on a.k = b.k;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.Q", "K") == {"ODS.A.K"}
    assert column_sources(parsed, "MART.Q", "NAME") == {"REF.B.NAME"}


_CODES = (
    "proc sql noprint;\n"
    "  select code into :codes separated by ',' from ref.codes;\n"
    "quit;\n"
)


def _visits(body: str, head: str = _CODES) -> dict[str, str]:
    return {
        "JOB_A": head
        + "data mart.a;\n  set ods.visits(keep=drug dose);\n"
        + f"  {body}\nrun;\n"
    }


@pytest.mark.parametrize(
    "chooses",
    [
        "if drug in (&codes) then flag = 1; else flag = 0;",
        "if drug not in (&codes) then flag = 1;",
        "flag = drug in (&codes);",
        "if drug in (&codes) then do; flag = 1; end;",
        "select; when (drug in (&codes)) flag = 1; otherwise flag = 0; end;",
    ],
)
def test_a_list_read_from_a_table_is_a_gap_where_it_chooses_a_value(
    parse_jobs, chooses
):
    parsed = parse_jobs(_visits(chooses))
    assert column_sources(parsed, "MART.A", "FLAG") == {"ODS.VISITS.DRUG"}
    assert column_sources(parsed, "MART.A", "DOSE") == {"ODS.VISITS.DOSE"}
    assert "FLAG" in _gapped(parsed, "MART.A")
    assert _named(parsed, "codes")


@pytest.mark.parametrize(
    "head,body",
    [
        ("%let codes = 'a','b';\n", "if drug in (&codes) then flag = 1;"),
        (_CODES, "where drug in (&codes); flag = 1;"),
        (_CODES, "if drug in (&codes); flag = 1;"),
        (_CODES, "if drug in ('a') then flag = 1;"),
    ],
)
def test_a_known_list_and_a_list_that_chooses_rows_are_no_gap(
    parse_jobs, head, body
):
    parsed = parse_jobs(_visits(body, head))
    assert column_sources(parsed, "MART.A", "DRUG") == {"ODS.VISITS.DRUG"}
    assert column_sources(parsed, "MART.A", "DOSE") == {"ODS.VISITS.DOSE"}
    assert _gapped(parsed, "MART.A") == set()


@pytest.mark.parametrize(
    "query",
    [
        "select drug, case when drug in (&codes) then 1 else 0 end as flag "
        "from ods.visits;",
        "select drug, drug as flag from ods.visits where drug in (&codes);",
    ],
)
def test_a_list_in_a_query_is_traced_and_is_no_gap(parse_jobs, query):
    parsed = parse_jobs(
        {"JOB_A": _CODES + f"proc sql; create table mart.a as {query} quit;\n"}
    )
    assert "ODS.VISITS.DRUG" in column_sources(parsed, "MART.A", "FLAG")
    assert _gapped(parsed, "MART.A") == set()


_UNDER = (
    "data mart.o; set ods.a(keep=x y);\n"
    "  do i = 1 to 3;\n"
    '    if x = "&v" then flag = 1;\n'
    "    {body}\n"
    "    if res > 0 then leave;\n"
    "  end;\n"
    "run;\n"
)


@pytest.mark.parametrize(
    "body",
    [
        "if flag = 1 then res = y;",
        "if flag = 1 then k = 1; else res = y;",
        "if flag = 1 then do; res = y; end;",
        "if flag = 1 then do; k = 1; end; else do; res = y; end;",
        "if flag = 1 then k = 1; else if y then k = 2; else res = y;",
        "if y then do; if flag = 1 then do; k = 1; end; res = y; end;"
        " else k = 2;\n    if k then res = y;",
    ],
)
def test_a_doubt_travels_through_a_condition_that_tests_it(parse_jobs, body):
    """#462"""
    parsed = parse_jobs({"JOB_A": _UNDER.format(body=body)})
    assert {"FLAG", "RES"} <= _gapped(parsed, "MART.O")
    assert column_sources(parsed, "MART.O", "RES") <= {
        "ODS.A.X",
        "ODS.A.Y",
    }


@pytest.mark.parametrize(
    "body",
    [
        "if y then res = y;",
        "if flag = 1 then k = 1; res = y;",
        "if flag = 1 then do; k = 1; end; res = y;",
        "if flag = 1 then k = 1; if y then k = 2; else res = y;",
    ],
)
def test_a_column_not_set_under_that_condition_has_no_gap(parse_jobs, body):
    parsed = parse_jobs({"JOB_A": _UNDER.format(body=body)})
    assert "RES" not in _gapped(parsed, "MART.O")
