"""DATA-step hops carry their Statement, seen through sas-parse."""

_STEP = (
    "data MART.OUT;\n"
    "  set SRC.ORDERS;\n"
    "  /* net of tax */\n"
    "  NET = GROSS / 1.2;\n"
    "run;\n"
)


def _data_hops(parsed: dict) -> list[dict]:
    return [r for r in parsed["lineage_chain"] if r["step_type"] == "DATA"]


def test_data_hops_link_to_a_verbatim_statement(parse_jobs):
    parsed = parse_jobs({"JOB_A": f"%let x = 1;\n\n{_STEP}"})
    hops = _data_hops(parsed)
    assert hops
    statements = {s["id"]: s for s in parsed["statements"]}
    assert {h["statement_id"] for h in hops} <= set(statements)
    (statement,) = statements.values()
    assert statement["text"] == _STEP.rstrip("\n")
    assert statement["job_id"] == hops[0]["job_id"]
    assert statement["location"] == {
        "kind": "file",
        "path": "JOB_A.sas",
        "start_line": 3,
        "end_line": 7,
    }


def test_comments_before_a_statement_do_not_move_its_lines(parse_jobs):
    lead = "/* a\n   two-line\n   comment */\n* star comment;\n"
    parsed = parse_jobs({"JOB_A": lead + _STEP})
    (statement,) = parsed["statements"]
    assert statement["location"]["start_line"] == 5
    assert statement["location"]["end_line"] == 9
    assert "/* net of tax */" in statement["text"]


def test_macro_references_stay_unexpanded(parse_jobs):
    code = (
        "%let src = SRC.ORDERS;\n"
        "data MART.OUT;\n  set &src;\n  NET = GROSS;\nrun;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    (statement,) = parsed["statements"]
    assert "set &src;" in statement["text"]


def test_rsubmit_statement_is_located_by_absolute_lines(parse_jobs):
    code = (
        "%let a = 1;\n"
        "\n"
        "rsubmit PROD;\n"
        "   * remark;\n"
        "   data MART.OUT;\n"
        "      set SRC.ORDERS;\n"
        "      NET = GROSS;\n"
        "   run;\n"
        "endrsubmit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    (statement,) = parsed["statements"]
    assert statement["location"]["start_line"] == 5
    assert statement["location"]["end_line"] == 8
    assert statement["text"].startswith("data MART.OUT;")
    assert statement["text"].endswith("run;")


def test_statement_ids_are_stable_and_unique_per_job(tmp_path, parse_jobs):
    jobs = {"JOB_A": _STEP, "JOB_B": _STEP}
    one, two = tmp_path / "one", tmp_path / "two"
    one.mkdir()
    two.mkdir()
    first = parse_jobs(jobs, workdir=one)
    again = parse_jobs(jobs, workdir=two)
    ids = sorted({s["id"]: s for s in first["statements"]})
    assert ids == sorted({s["id"]: s for s in again["statements"]})
    assert len(ids) == 2
    assert {s["job_id"] for s in first["statements"]} == {
        j["id"] for j in first["jobs"]
    }


def test_the_hops_of_a_sort_link_to_its_statement(parse_jobs):
    code = "proc sort data=SRC.A out=WORK.B; by K; run;\n"
    parsed = parse_jobs({"JOB_A": code})
    (statement,) = parsed["statements"]
    assert statement["text"] == code.strip()
    assert parsed["lineage_chain"]
    assert {r["statement_id"] for r in parsed["lineage_chain"]} == {
        statement["id"]
    }


def test_identical_steps_in_one_job_are_two_statements(parse_jobs):
    parsed = parse_jobs({"JOB_A": _STEP + "\n" + _STEP})
    statements = {s["id"]: s for s in parsed["statements"]}
    assert len(statements) == 2
    spans = sorted(
        (s["location"]["start_line"], s["location"]["end_line"])
        for s in statements.values()
    )
    assert spans == [(1, 5), (7, 11)]
    assert {h["statement_id"] for h in _data_hops(parsed)} == set(statements)
