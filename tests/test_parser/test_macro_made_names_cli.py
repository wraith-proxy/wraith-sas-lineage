"""A name that a built-in macro function makes is a Gap at its place."""

import json
import re

import pytest

from tests.test_parser.conftest import column_sources

# What makes a job DI Studio's: a step header. Its code is not a person's.
_HEADER = "/*===*\n * Step:      Count the fares   *\n *===*/\n"

_PLACES = {
    "open code": "{}",
    "in a macro": "%macro work;\n{}%mend;\n%work\n",
    "DI code": _HEADER + "{}",
}

_SCAN = "%scan(&extras,1)"
_TODAY = "%sysfunc(today(),yymmddn8.)"


def _data(statements: str) -> str:
    return f"data MART.FARES;\n   {statements}\n   total = fare;\nrun;\n"


def _sql(query: str) -> str:
    return f"proc sql;\n   {query};\nquit;\n"


_SET = "set SRC.TRIPS;\n   "
# code, the function named, the columns that surely have a hop from a
# column of SRC.TRIPS, in hand code and in DI code
_NAMES = {
    "target": (
        _data(f"{_SET}{_SCAN} = fare;"),
        "%scan",
        {"TOTAL": "FARE"},
    ),
    "keep": (
        _data(f"{_SET}keep total route {_SCAN};"),
        "%scan",
        {"TOTAL": "FARE", "ROUTE": "ROUTE"},
    ),
    "keep option": (
        f"data MART.FARES(keep=total {_SCAN});\n   set SRC.TRIPS;\n"
        "   total = fare;\nrun;\n",
        "%scan",
        {"TOTAL": "FARE"},
    ),
    "drop": (
        _data(f"{_SET}drop {_SCAN};"),
        "%scan",
        {"TOTAL": "FARE"},
    ),
    "length": (
        _data(f"{_SET}length {_SCAN} $8;"),
        "%scan",
        {"TOTAL": "FARE"},
    ),
    "glued": (
        _data(f"{_SET}total_{_TODAY} = fare;"),
        "%sysfunc(today)",
        {"TOTAL": "FARE"},
    ),
    "set": (
        _data(f"set SRC.TRIPS_{_TODAY};"),
        "%sysfunc(today)",
        {},
    ),
    "set, whole name": (_data(f"set SRC.{_SCAN};"), "%scan", {}),
    "merge": (
        _data(f"merge SRC.TRIPS SRC.{_SCAN};\n   by route;"),
        "%scan",
        {},
    ),
    "from": (
        _sql(
            "create table MART.FARES as select fare as total, route "
            f"from SRC.TRIPS_{_TODAY}"
        ),
        "%sysfunc(today)",
        {},
    ),
    "select item": (
        _sql(
            f"create table MART.FARES as select {_SCAN}, fare as total "
            "from SRC.TRIPS"
        ),
        "%scan",
        {"TOTAL": "FARE"},
    ),
}


def _no_made_up_name(parsed: dict) -> None:
    text = json.dumps(parsed)
    assert not re.search(r"(?i)zq\d\dfn", text)
    # a `*` row is no table: it has no columns and only carries its Gap
    rows = {t["id"] for t in parsed["tables"] if t["name"] == "*"}
    assert rows <= {g["table_id"] for g in parsed["gaps"]}
    assert not [c for c in parsed["columns"] if c["table_id"] in rows]
    names = {t["name"].upper() for t in parsed["tables"]}
    assert names <= {"FARES", "TRIPS", "*"}
    for column in parsed["columns"]:
        assert re.fullmatch("(?i)total|fare|route|r", column["name"])


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("name", _NAMES)
def test_a_name_made_by_a_function_is_a_gap_at_its_place(
    parse_jobs, tmp_path, place, name
):
    code, function, hops = _NAMES[name]
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    for column, source in hops.items():
        found = column_sources(parsed, "MART.FARES", column)
        assert found == {f"SRC.TRIPS.{source}"}, column
    assert any(function in g["context"] for g in parsed["gaps"])
    _no_made_up_name(parsed)
    assert not re.search(r"(?i)zq\d\dfn", (tmp_path / "r.json").read_text())


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize(
    "code",
    [
        f"data MART.{_SCAN};\n   set SRC.TRIPS;\nrun;\n",
        _sql(f"insert into MART.{_SCAN} select fare from SRC.TRIPS"),
    ],
    ids=["data", "into"],
)
def test_a_written_table_made_by_a_function_is_not_listed(
    parse_jobs, tmp_path, place, code
):
    """No table is made for the name: only its pattern row, with a Gap."""
    other = "data MART.FARES;\n   set SRC.TRIPS;\n   total = fare;\nrun;\n"
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code + other)})

    assert column_sources(parsed, "MART.FARES", "TOTAL") == {"SRC.TRIPS.FARE"}
    _no_made_up_name(parsed)
    report = (tmp_path / "r.json").read_text()
    assert not re.search(r"(?i)zq\d\dfn", report)


@pytest.mark.parametrize("place", ["open code", "in a macro"])
def test_a_drop_of_an_unknown_name_puts_each_column_in_doubt(
    parse_jobs, place
):
    code = _NAMES["drop"][0]
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    doubted = {names[g["column_id"]] for g in parsed["gaps"] if g["column_id"]}
    assert "total" in doubted


@pytest.mark.parametrize("word", ["_numeric_", "_character_", "_all_"])
@pytest.mark.parametrize(
    "code",
    [
        "data MART.FARES(keep={});\n   set SRC.TRIPS;\n   total = fare;\n"
        "run;\n",
        "data MART.FARES;\n   set SRC.TRIPS(keep={} route);\n"
        "   total = fare;\nrun;\n",
        "data WORK.T;\n   set SRC.TRIPS;\n   keep fare route;\nrun;\n"
        "data MART.FARES(keep={});\n   set WORK.T;\nrun;\n",
    ],
    ids=["output", "input", "listed input"],
)
def test_a_list_by_type_is_never_a_column(parse_jobs, code, word):
    parsed = parse_jobs({"JOB_A": code.format(word)})

    assert word not in {c["name"].lower() for c in parsed["columns"]}


def test_keeping_all_leaves_no_column_out(parse_jobs):
    code = (
        "data MART.FARES(keep=_all_);\n   set SRC.TRIPS;\n"
        "   total = fare;\nrun;\n"
    )
    parsed = parse_jobs({"JOB_A": code})

    assert column_sources(parsed, "MART.FARES", "TOTAL") == {"SRC.TRIPS.FARE"}


def test_di_code_takes_no_column_from_a_call_without_brackets(parse_jobs):
    code = _HEADER + _data(f"{_SET}total = fare + %sysmexecdepth;")
    parsed = parse_jobs({"JOB_A": code})

    assert "SYSMEXECDEPTH" not in {c["name"] for c in parsed["columns"]}


def _gaps_naming(parsed: dict, function: str) -> set[str]:
    """The columns that have a Gap which names the function; "*" for a Gap
    on the table as a whole, which is all that DI code gives."""
    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    return {
        names[g["column_id"]] if g["column_id"] else "*"
        for g in parsed["gaps"]
        if function in g["context"]
    }


_BESIDE = f"SRC.{_SCAN}"
# code whose hops from SRC.TRIPS are all there, beside a table that is not
# known, and the columns that table may feed
_BESIDE_KNOWN = {
    "union": (
        _sql(
            "create table MART.FARES as select fare as total from SRC.TRIPS"
            f" union all select fare from {_BESIDE}"
        ),
        {"total"},
    ),
    "join, no alias": (
        _sql(
            "create table MART.FARES as select fare as total from SRC.TRIPS"
            f" a left join {_BESIDE} b on a.r=b.r"
        ),
        {"total"},
    ),
    "join, each alias": (
        _sql(
            "create table MART.FARES as select a.fare as total, b.route "
            f"from SRC.TRIPS a left join {_BESIDE} b on a.r=b.r"
        ),
        {"route"},
    ),
    "set": (
        _data(f"set SRC.TRIPS(keep=fare) {_BESIDE};"),
        {"total", "fare"},
    ),
    "merge": (
        _data(f"merge SRC.TRIPS(keep=r fare) {_BESIDE};\n   by r;"),
        {"total", "fare"},
    ),
}


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize("name", _BESIDE_KNOWN)
def test_a_table_that_may_feed_a_column_beside_its_hops_is_a_gap(
    parse_jobs, place, name
):
    code, fed = _BESIDE_KNOWN[name]
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    found = column_sources(parsed, "MART.FARES", "TOTAL")
    # with no alias, and no columns known, `fare` is of neither table
    ambiguous = name == "join, no alias"
    assert found == (set() if ambiguous else {"SRC.TRIPS.FARE"})
    doubted = _gaps_naming(parsed, "%scan")
    if ambiguous and place != "in a macro":
        # its Gap says that `fare` has no table; the function is in a Flag
        assert any(g["column_id"] for g in parsed["gaps"])
        assert any("%scan" in f["context"] for f in parsed["flags"])
    else:
        assert ("*" in doubted) if place == "DI code" else (fed <= doubted)
    if name == "join, each alias":
        assert "total" not in doubted
    _no_made_up_name(parsed)


@pytest.mark.parametrize("place", ["open code", "in a macro"])
def test_a_table_that_only_chooses_rows_is_a_flag_and_no_gap(
    parse_jobs, place
):
    code = _sql(
        "create table MART.FARES as select fare as total from SRC.TRIPS "
        f"where r in (select r from {_BESIDE})"
    )
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    assert column_sources(parsed, "MART.FARES", "TOTAL") == {"SRC.TRIPS.FARE"}
    assert not _gaps_naming(parsed, "%scan")
    assert any("%scan" in f["context"] for f in parsed["flags"])
    _no_made_up_name(parsed)


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize(
    "code",
    [
        _data(f"set {_SCAN}.TRIPS;"),
        f"data {_SCAN}.FARES;\n   set SRC.TRIPS;\nrun;\n",
        f"proc append base=MART.FARES data=SRC.{_SCAN};\nrun;\n",
    ],
    ids=["input library", "output library", "append"],
)
def test_a_library_or_appended_table_of_no_known_name_is_said(
    parse_jobs, tmp_path, place, code
):
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    said = parsed["gaps"] + parsed["flags"]
    assert any("%scan" in s["context"] for s in said)
    assert not re.search(r"(?i)zq\d\dfn", json.dumps(parsed))
    assert not re.search(r"(?i)zq\d\dfn", (tmp_path / "r.json").read_text())


@pytest.mark.parametrize("place", _PLACES)
def test_an_output_drop_of_an_unknown_name_keeps_each_hop(parse_jobs, place):
    code = (
        f"data MART.FARES(drop={_SCAN});\n   set SRC.TRIPS(keep=fare r);\n"
        "   total = fare;\nrun;\n"
    )
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(code)})

    assert column_sources(parsed, "MART.FARES", "TOTAL") == {"SRC.TRIPS.FARE"}
    assert column_sources(parsed, "MART.FARES", "FARE") == {"SRC.TRIPS.FARE"}
    assert {"total", "fare", "r"} <= _gaps_naming(parsed, "%scan")
    _no_made_up_name(parsed)


def test_an_insert_list_with_an_unknown_name_keeps_the_others(parse_jobs):
    """DI code: hand code has no hop of an `insert` into a table that the
    program does not make."""
    code = _sql(
        f"insert into MART.FARES(total,{_SCAN}) "
        "select fare, route from SRC.TRIPS"
    )
    parsed = parse_jobs({"JOB_A": _HEADER + code})

    assert column_sources(parsed, "MART.FARES", "TOTAL") == {"SRC.TRIPS.FARE"}
    said = parsed["gaps"] + parsed["flags"]
    assert any("%scan" in s["context"] for s in said)
    _no_made_up_name(parsed)
