"""The usual ways to write the block that loads a hash object, where the
columns of the tables are not known."""

import pytest

LOAD = (
    'declare hash h(dataset: "ref.rates"); h.defineKey("route");'
    ' h.defineData("rate"); h.defineDone();'
)
NEW = LOAD.replace("hash h(", "hash h; h = _new_ hash(")
TAIL = "set src.trips; rc = h.find(); net = fare * rate; run;\n"
NEVER = "if 0 then set ref.rates;"


def block(inside: str, before: str = "", tail: str = TAIL) -> str:
    return f"data mart.t; {before} if _n_ = 1 then do; {inside} end; {tail}"


HEADERS = {
    "length before": block(LOAD, "length rate 8;"),
    "length inside": block("length rate 8; " + LOAD),
    "call missing inside": block(LOAD + " call missing(rate);"),
    "call missing before set": block(LOAD, tail="call missing(rate); " + TAIL),
    "if 0 inside": block(NEVER + LOAD),
    "if 0 with keep=": block(
        "if 0 then set ref.rates(keep=route rate);" + LOAD
    ),
    "if 0 in a do block": block("if 0 then do; set ref.rates; end;" + LOAD),
    "if 0 before": block(LOAD, NEVER),
    "_new_": block(NEW, "length rate 8;"),
    "rc = defineKey": block(LOAD.replace(" h.d", " rc = h.d"), NEVER),
}


def traced(parsed: dict) -> dict[str, set[str]]:
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".lower() for t in parsed["tables"]
    }
    names = {
        c["id"]: (tables[c["table_id"]], c["name"].lower())
        for c in parsed["columns"]
    }
    found: dict[str, set[str]] = {}
    for hop in parsed["lineage_chain"]:
        table, column = names[hop["mart_column_id"]]
        if table == "mart.t":
            source = ".".join(names[hop["source_column_id"]])
            found.setdefault(column, set()).add(source)
    return found


def gaps(parsed: dict) -> list[str | None]:
    names = {c["id"]: c["name"].lower() for c in parsed["columns"]}
    return [names.get(g["column_id"]) for g in parsed["gaps"]]


BEFORE_SET = {"length before", "call missing before set"}


@pytest.mark.parametrize("name", HEADERS)
def test_a_look_up_is_traced_and_the_table_keeps_its_gap(parse_jobs, name):
    parsed = parse_jobs({"JOB_A": HEADERS[name]})

    found = traced(parsed)
    assert found["net"] >= {"src.trips.fare", "ref.rates.rate"}
    assert "ref.rates.rate" in found["rate"]
    assert found["fare"] == {"src.trips.fare"}
    assert found["route"] == {"src.trips.route"}
    # `src.trips` may hold no `rate`, so what takes it from there is in doubt
    # `rate` in the step's header before `set` draws no hop from there
    doubted = [] if name in BEFORE_SET else ["net", "rate"]
    assert sorted(gaps(parsed), key=str) == [None, *doubted]


def test_a_later_step_that_reads_a_column_not_named_has_a_gap(parse_jobs):
    code = block(NEVER + LOAD).replace("mart.t", "work.w")
    code += "data mart.t; set work.w; mine = extra; run;\n"

    assert "extra" in gaps(parse_jobs({"JOB_A": code}))


def test_a_hash_table_whose_name_is_not_known_is_no_source(parse_jobs):
    code = block(LOAD.replace("ref.rates", "ref.rates_&region"))
    parsed = parse_jobs({"JOB_A": code})

    assert not [t for t in parsed["tables"] if "RATES" in t["name"].upper()]
    assert None in gaps(parsed)


def test_a_keep_list_leaves_no_gap_on_the_table(parse_jobs):
    code = block(LOAD, "keep route net;")

    assert gaps(parse_jobs({"JOB_A": code})) == ["net"]


def test_two_tables_not_listed_leave_a_gap_on_what_is_found(parse_jobs):
    code = block(LOAD, tail="set src.fares; " + TAIL)
    parsed = parse_jobs({"JOB_A": code})

    assert "ref.rates.rate" in traced(parsed)["rate"]
    assert "rate" in gaps(parsed)
