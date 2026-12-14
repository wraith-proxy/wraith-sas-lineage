"""A hop made by a non-SQL PROC block takes the whole block as Statement."""

_SORT = "proc sort data = WORK.T\n  out = STG.OUT;\n  by A;\nrun;"
_APPEND = (
    "proc append base = MART.OUT\n  data = WORK.T (keep = A B)\n  force;\nrun;"
)
_READ = 'data WORK.R;\n  infile "/landing/in.csv" dsd;\n  input A B;\nrun;'
_SEED = (
    "proc sql;\n"
    "  create table WORK.T as select s.A, s.B from SRC.S as s;\n"
    "quit;\n"
)


def _hops(parsed: dict, step_type: str) -> list[dict]:
    return [r for r in parsed["lineage_chain"] if r["step_type"] == step_type]


def _texts(parsed: dict, hops: list[dict]) -> set[str]:
    by_id = {s["id"]: s for s in parsed["statements"]}
    return {by_id[h["statement_id"]]["text"] for h in hops}


def test_sort_hops_take_the_proc_sort_block(parse_jobs):
    parsed = parse_jobs({"J": f"\n{_SEED}\n{_SORT}\n"})
    hops = _hops(parsed, "PROC_SORT")
    assert hops
    assert _texts(parsed, hops) == {_SORT}
    (statement,) = [s for s in parsed["statements"] if s["text"] == _SORT]
    assert statement["location"]["start_line"] == 6
    assert statement["location"]["end_line"] == 9


def test_append_hops_take_the_proc_append_block(parse_jobs):
    parsed = parse_jobs({"J": f"{_SEED}\n{_APPEND}\n"})
    hops = [
        h
        for h in _hops(parsed, "OTHER")
        if h["chain_order"] == 1 and h["transformation_logic"] in ("A", "B")
    ]
    assert hops
    assert _texts(parsed, hops) == {_APPEND}


def test_file_reader_hops_take_the_data_step(parse_jobs):
    load = _APPEND.replace("WORK.T", "WORK.R")
    parsed = parse_jobs({"J": f"{_READ}\n\n{load}\n"})
    hops = [h for h in parsed["lineage_chain"] if h["chain_order"] == 2]
    assert hops
    assert _texts(parsed, hops) == {_READ}
