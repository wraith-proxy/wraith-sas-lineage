"""A person's answer to a Gap, through `sas-parse` (#241)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.ids import column_id, table_id
from sas_lineage.parser.cli import main
from sas_lineage.schema_mapper.cli import main as sas_map
from sas_lineage.trace import Tracer
from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _step,
)

# One step of the job calls a macro whose code is not supplied, so three
# columns of MART.PRICE have a Gap. `region` comes from WORK.REGION.
CODE = """\
%let rate = 2;
data work.region; set stg.region; keep id region_name; run;
data mart.price; set stg.price; keep id amount region;
  amount = amount * &rate; run;
%add_region(out=mart.price, rate=&rate,
            from=work.region);
"""
EVIDENCE = "            from=work.region);"
HOP = {"table": "WORK.REGION", "column": "region_name", "line": EVIDENCE}
REGION = column_id(table_id("mart", "price"), "region")


def _parse(folder: Path, code: str, answers: list | None = None, *more):
    (folder / "code").mkdir(exist_ok=True)
    (folder / "code" / "load_price.sas").write_text(code)
    args = [
        "--code-dir",
        str(folder / "code"),
        "--output",
        str(folder / "p.json"),
        "--report",
        str(folder / "r.json"),
        *more,
    ]
    if answers is not None:
        file = folder / "answers.json"
        file.write_text(json.dumps({"answers": answers}))
        args += ["--gap-answers", str(file)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    return result.output


def _document(folder: Path) -> dict:
    return json.loads((folder / "p.json").read_text())


def _gap(document: dict, column: str = REGION) -> dict | None:
    found = [g for g in document["gaps"] if g["column_id"] == column]
    return found[0] if found else None


def _shown(folder: Path, code: str) -> str:
    _parse(folder, code)
    gap = _gap(_document(folder))
    assert gap, "the run has no Gap on mart.price.region"
    return _parse(folder, code, None, "--show-gap", gap["id"])


def _answer(folder: Path, code: str = CODE, **changes) -> dict:
    """An answer as an agent writes it: the keys copied from the tool."""
    shown = _shown(folder, code)
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    answer = {
        **keys,
        "verdict": "accepted",
        "hops": [HOP],
        "date": "2026-12-22",
    }
    return {**answer, **changes}


def _confirmed(document: dict) -> list[dict]:
    """The hops into mart.price.region, and behind it, that rest on a
    person's answer. The step before the call gives it a hop of its own."""
    return [
        row
        for row in document["lineage_chain"]
        if row["mart_column_id"] == REGION
        and row["evidence"] == "person_confirmed"
    ]


def test_show_gap_prints_what_an_answer_needs(tmp_path: Path):
    shown = _shown(tmp_path, CODE)
    assert "    5  %add_region(out=mart.price, rate=&rate," in shown
    assert "    6              from=work.region);" in shown
    assert "&RATE = 2" in shown
    assert "MART.PRICE: id, amount, region" in shown
    assert "WORK.REGION: id, region_name" in shown


def test_an_accepted_answer_is_a_hop_a_person_confirmed(tmp_path: Path):
    _parse(tmp_path, CODE, [_answer(tmp_path)])
    document = _document(tmp_path)

    assert _gap(document) is None
    assert len(document["gaps"]) == 2, "the other Gaps stay"
    behind = {
        (r["chain_order"], r["evidence"])
        for r in document["lineage_chain"]
        if r["mart_column_id"] == REGION
    }
    assert {(1, "person_confirmed"), (2, "parsed_sql")} <= behind
    (row,) = _confirmed(document)
    stated = {s["id"]: s for s in document["statements"]}
    statement = stated[row["statement_id"]]
    assert statement["text"] == CODE[CODE.index("%add_region") :].rstrip()
    assert statement["location"]["start_line"] == 5
    trail = Tracer(document).trail(REGION)
    assert column_id(table_id("stg", "region"), "region_name") in (
        trail.source_column_ids
    )
    assert "person_confirmed" in {h.row["evidence"] for h in trail.hops}


def test_a_column_made_in_the_step_ends_the_trail(tmp_path: Path):
    hop = {"made_in_step": True, "line": EVIDENCE}
    _parse(tmp_path, CODE, [_answer(tmp_path, hops=[hop])])
    document = _document(tmp_path)

    (column,) = [c for c in document["columns"] if c["id"] == REGION]
    assert _gap(document) is None
    assert column["generated_in"] == column["person_confirmed_in"]
    assert len(column["person_confirmed_in"]) == 1
    assert not _confirmed(document)


def test_a_rejected_answer_stays_a_gap_and_says_so(tmp_path: Path):
    answer = _answer(tmp_path, verdict="rejected")
    del answer["hops"]
    _parse(tmp_path, CODE, [answer])
    document = _document(tmp_path)

    assert "turned down on 2026-12-22" in _gap(document)["context"]
    assert not _confirmed(document)


def test_comments_and_white_space_do_not_count(tmp_path: Path):
    answer = _answer(tmp_path)
    changed = "/* new */\n" + CODE.replace(
        "%add_region(out=mart.price, rate=&rate,",
        "%add_region( out = mart.price,  rate=&rate, /* why */",
    )
    said = _parse(tmp_path, changed, [answer])

    assert "Gap answer" not in said
    assert _gap(_document(tmp_path)) is None


def test_a_changed_step_or_value_stops_the_answer(tmp_path: Path):
    answer = _answer(tmp_path)
    for change, why in (
        (("from=work.region", "from=work.region, keep=id"), "the step"),
        (("rate = 2", "rate = 3"), "a macro variable value"),
    ):
        said = _parse(tmp_path, CODE.replace(*change), [answer])
        document = _document(tmp_path)

        assert "Gap answer 1 no longer applies" in said
        assert "load_price.MART.PRICE.region" in said
        assert why in said
        assert _gap(document) and not _confirmed(document)
        report = json.loads((tmp_path / "r.json").read_text())
        assert [a["state"] for a in report["gap_answers"]] == ["stale"]


def test_a_supplied_macro_makes_the_answer_not_needed(tmp_path: Path):
    answer = _answer(tmp_path)
    macro = """\
%macro add_region(out=, rate=, from=);
  proc sql; create table &out as select p.id, p.amount, r.region_name
    as region from &out p, &from r where p.id = r.id; quit;
%mend;
"""
    said = _parse(tmp_path, macro + CODE, [answer])

    assert "Gap answer 1 is not needed" in said
    assert not [
        r
        for r in _document(tmp_path)["lineage_chain"]
        if r["evidence"] == "person_confirmed"
    ]


def test_a_wrong_name_or_line_is_refused(tmp_path: Path):
    good = _answer(tmp_path)
    wrong = [
        ({"column": "nothing"}, "there is no column MART.PRICE.nothing"),
        (
            {"hops": [{**HOP, "table": "STG.NONE"}]},
            "there is no table STG.NONE",
        ),
        (
            {"hops": [{**HOP, "column": "nothing"}]},
            "there is no column WORK.REGION.nothing",
        ),
        (
            {"hops": [{**HOP, "line": "from=work.other);"}]},
            "the line is not in the code: from=work.other);",
        ),
    ]
    for change, why in wrong:
        said = _parse(tmp_path, CODE, [{**good, **change}])

        assert "Gap answer 1 is refused" in said
        assert why in said
        assert _gap(_document(tmp_path))
        assert not _confirmed(_document(tmp_path))


def test_a_file_of_another_shape_stops_the_run(tmp_path: Path):
    file = tmp_path / "answers.json"
    file.write_text('{"answers": [{"verdict": "accepted", "who": "x"}]}')
    (tmp_path / "load_price.sas").write_text(CODE)
    result = CliRunner().invoke(
        main, ["--code-dir", str(tmp_path), "--gap-answers", str(file)]
    )
    assert result.exit_code == 1
    assert "answer 1 has no" in result.output


# `%name_region` is supplied, and called inside a step: what it writes into
# the step is not read, so the step has a Gap and the macro's code counts.
CALLING = """\
%macro name_region;
  set work.region point=_n_;
  region = region_name;
%mend;
data work.region; set stg.region; keep id region_name; run;
data mart.price; set stg.price; keep id amount region;
  %name_region;
run;
data mart.listed; set mart.price(keep=region); run;
"""


def test_a_changed_macro_stops_the_answer(tmp_path: Path):
    hop = {**HOP, "line": "region = region_name;"}
    answer = _answer(tmp_path, CALLING, hops=[hop])
    _parse(tmp_path, CALLING, [answer])
    document = _document(tmp_path)
    (row,) = _confirmed(document)
    (statement,) = [
        s for s in document["statements"] if s["id"] == row["statement_id"]
    ]
    assert statement["text"].startswith("%macro name_region;")

    # A change to the step before the Gap's step does not count.
    before = CALLING.replace("keep id region_name", "keep region_name id")
    assert "Gap answer" not in _parse(tmp_path, before, [answer])

    changed = CALLING.replace("= region_name;", "= upcase(region_name);")
    said = _parse(tmp_path, changed, [answer])
    assert "the code of a macro it calls" in said


def test_a_password_is_not_printed(tmp_path: Path):
    code = CODE.replace(
        "from=work.region);", 'from=work.region, password="Hunter2x");'
    )
    shown = _shown(tmp_path, code)
    assert "Hunter2x" not in shown
    assert "password=" in shown


def test_lineage_db_tells_a_confirmed_hop_apart(tmp_path: Path):
    _parse(tmp_path, CODE, [_answer(tmp_path)])
    args = ["--provenance", str(tmp_path / "p.json")]
    for option, name in (
        ("--db", "lineage.db"),
        ("--contracts-dir", "contracts"),
        ("--gaps", "gaps.json"),
        ("--diff", "diff.json"),
    ):
        args += [option, str(tmp_path / name)]
    result = CliRunner().invoke(sas_map, args)
    assert result.exit_code == 0, result.output

    with closing(sqlite3.connect(tmp_path / "lineage.db")) as db:
        found = db.execute(
            "select evidence from lineage_chain where mart_column_id = ?"
            " and evidence = 'person_confirmed'",
            (REGION,),
        ).fetchall()
    assert found == [("person_confirmed",)]


# No column of MART.ZONE is known: only the call writes it. A later step
# reads it and names `area_name`.
NO_COLUMN = """\
data work.region; set stg.region; keep id region_name; run;
%add_zone(out=mart.zone,
          from=work.region);
proc print data=mart.zone;
  var area_name;
run;
"""


def _zone_answer(folder: Path, *hops: dict) -> dict:
    _parse(folder, NO_COLUMN)
    zone = table_id("mart", "zone")
    (gap,) = [g for g in _document(folder)["gaps"] if g["table_id"] == zone]
    assert gap["column_id"] is None
    shown = _parse(folder, NO_COLUMN, None, "--show-gap", gap["id"])
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    return {
        **keys,
        "verdict": "accepted",
        "hops": list(hops),
        "date": "2026-12-22",
    }


def _zone_hop(to: str) -> dict:
    return {
        "to": to,
        "table": "WORK.REGION",
        "column": "region_name",
        "line": "          from=work.region);",
    }


def test_a_later_reader_names_the_column_of_a_bare_table(tmp_path: Path):
    answer = _zone_answer(tmp_path, _zone_hop("area_name"))
    _parse(tmp_path, NO_COLUMN, [answer])

    document = _document(tmp_path)
    area = column_id(table_id("mart", "zone"), "area_name")
    (edge,) = [
        e
        for e in document["lineage_chain"]
        if e["evidence"] == "person_confirmed"
    ]
    assert edge["mart_column_id"] == area
    assert area in {c["id"] for c in document["columns"]}
    # The other columns of the table are still not known.
    (gap,) = [
        g
        for g in document["gaps"]
        if g["table_id"] == table_id("mart", "zone")
    ]
    assert "answered for area_name" in gap["context"]


def test_a_column_nothing_names_is_not_made_up(tmp_path: Path):
    # `region` is part of the table name on the cited line, not a column.
    answer = _zone_answer(tmp_path, _zone_hop("region"))
    output = _parse(tmp_path, NO_COLUMN, [answer])

    assert "no column of the Gap's table is known" in output
    hops = _document(tmp_path)["lineage_chain"]
    assert not [e for e in hops if e["evidence"] == "person_confirmed"]


HEAD = """\
data work.region; set stg.region; keep id region_name; run;
data work.other; set stg.other; keep id region_name; run;
data mart.price; set stg.price; keep id amount region; run;
"""
ADD = """\
%add_region(out=mart.price,
            from=&src);
"""
SUPPLIED = {**HOP, "line": "            from=&src);"}
TWO_CALLS = (
    HEAD + "%let src = work.region;\n" + ADD + "%let src = work.other;\n" + ADD
)


def _gaps(folder: Path) -> list[dict]:
    found = [g for g in _document(folder)["gaps"] if g["column_id"] == REGION]
    return sorted(found, key=lambda g: g["location"]["start_line"])


def _keys(folder: Path, code: str, which: int = 0, *more) -> dict:
    """The answer to the `which`th Gap on mart.price.region."""
    _parse(folder, code, None, *more)
    shown = _parse(
        folder, code, None, *more, "--show-gap", _gaps(folder)[which]["id"]
    )
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    return {
        **keys,
        "verdict": "accepted",
        "hops": [SUPPLIED],
        "date": "2026-12-22",
    }


def test_an_answer_settles_only_the_gap_with_its_values(tmp_path: Path):
    answer = _keys(tmp_path, TWO_CALLS)
    _parse(tmp_path, TWO_CALLS, [answer])
    (left,) = _gaps(tmp_path)
    assert left["location"]["start_line"] == 8
    (row,) = _confirmed(_document(tmp_path))
    statements = {s["id"]: s for s in _document(tmp_path)["statements"]}
    assert statements[row["statement_id"]]["location"]["start_line"] == 5


def test_gaps_that_cannot_be_told_apart_take_no_answer(tmp_path: Path):
    code = HEAD + "%let src = work.region;\n" + ADD + ADD
    answer = _keys(tmp_path, code)
    output = _parse(tmp_path, code, [answer])
    assert "cannot be told apart" in output
    assert len(_gaps(tmp_path)) == 2
    assert not _confirmed(_document(tmp_path))


LET = "%let src = work.region;\n"
SYMPUT = "data _null_; call symput('src','work.region'); run;\n"
INDIRECT = "%let n=1;\n%let src1=work.region;\n"


VALUE = "a macro variable value it uses changed"
UNKNOWN = (
    "the job's macro code changed since 2026-12-22 (the answer depends on "
    "the job's macro code because &"
)


@pytest.mark.parametrize(
    "before, after",
    [
        (
            HEAD + LET + ADD + "%let src = work.other;\n",
            HEAD + "%let src = work.other;\n" + ADD + LET,
        ),
        (
            HEAD + SYMPUT + ADD,
            HEAD + SYMPUT.replace("work.region", "work.other") + ADD,
        ),
        (
            HEAD + INDIRECT + ADD.replace("&src", "&&src&n"),
            HEAD
            + INDIRECT.replace("work.region", "work.other")
            + ADD.replace("&src", "&&src&n"),
        ),
    ],
    ids=["swapped", "symput", "indirect"],
)
def test_a_changed_value_in_force_stops_the_answer(
    tmp_path: Path, before: str, after: str
):
    line = before.split("from=")[1].split("\n")[0]
    answer = _keys(tmp_path, before)
    answer["hops"] = [{**HOP, "line": f"            from={line}"}]
    _parse(tmp_path, before, [answer])
    assert _confirmed(_document(tmp_path))
    output = _parse(tmp_path, after, [answer])
    assert (UNKNOWN if "symput" in before else VALUE) in output
    assert not _confirmed(_document(tmp_path))


def test_a_let_after_the_step_does_not_count(tmp_path: Path):
    answer = _answer(tmp_path)
    _parse(tmp_path, CODE + "%let rate = 9;\n", [answer])
    assert _confirmed(_document(tmp_path))


@pytest.mark.parametrize("order", [1, -1], ids=["yes-no", "no-yes"])
@pytest.mark.parametrize(
    "second",
    [
        {"verdict": "rejected", "hops": None},
        {"hops": [{"made_in_step": True, "line": EVIDENCE}]},
    ],
    ids=["no", "another-yes"],
)
def test_answers_that_disagree_write_nothing(
    tmp_path: Path, order: int, second: dict
):
    first = _answer(tmp_path)
    other = {k: v for k, v in {**first, **second}.items() if v is not None}
    output = _parse(tmp_path, CODE, [first, other][::order])
    assert output.count("disagree: none") == 1
    assert not _confirmed(_document(tmp_path))
    assert "turned down" not in _gap(_document(tmp_path))["context"]


def test_a_mistyped_reason_is_named(tmp_path: Path):
    output = _parse(tmp_path, CODE, [_answer(tmp_path, reason="no_code")])
    assert "no_code is not a known reason" in output
    assert "not needed" not in output


def test_a_rejected_answer_with_hops_is_refused(tmp_path: Path):
    output = _parse(tmp_path, CODE, [_answer(tmp_path, verdict="rejected")])
    assert "a rejected answer has no hops" in output
    assert "turned down" not in _gap(_document(tmp_path))["context"]


INCLUDED = "%include 'set_src.sas';\n"


@pytest.mark.parametrize(
    "setter",
    [
        LET + SYMPUT.replace("work.region", "{}"),
        LET + INCLUDED,
    ],
    ids=["symput-after-let", "include-after-let"],
)
def test_a_value_changed_behind_a_let_stops_the_answer(
    tmp_path: Path, setter: str
):
    (tmp_path / "code").mkdir()
    included = tmp_path / "code" / "set_src.sas"
    answer = None
    for value in ("work.region", "work.other"):
        code = HEAD + setter.replace("{}", value) + ADD
        included.write_text(f"%let src = {value};\n")
        if answer is None:
            answer = {**_keys(tmp_path, code), "hops": [SUPPLIED]}
            _parse(tmp_path, code, [answer])
            assert _confirmed(_document(tmp_path))
    output = _parse(tmp_path, code, [answer])
    assert (VALUE if INCLUDED in setter else UNKNOWN) in output


def test_a_value_set_by_an_included_file_stops_the_answer(tmp_path: Path):
    (tmp_path / "code").mkdir()
    included = tmp_path / "code" / "set_src.sas"
    code = HEAD + INCLUDED + ADD
    included.write_text(LET)
    answer = _keys(tmp_path, code)
    included.write_text(LET.replace("work.region", "work.other"))
    output = _parse(tmp_path, code, [answer])
    assert VALUE in output


SETIT = "%macro setit(v); %global src; %let src=&v; %mend;\n"
PICK = (
    "%macro pick(env); %global src;\n"
    "  %if &env = PROD %then %let src=work.other;\n"
    "  %else %let src=work.region;\n"
    "%mend;\n"
)
# The code, with {} where the value behind `&src` is written.
PASSED = {
    "parameter": (SETIT + "%setit({})\n", "work.region", "work.other"),
    "reference": (
        "%let t = {};\n" + SETIT + "%setit(&t)\n",
        "work.region",
        "work.other",
    ),
    "keyword": (
        SETIT.replace("(v)", "(v=work.region)") + "%setit({})\n",
        "",
        "v=work.other",
    ),
    "symput": (
        "%macro setit(v); data _null_; call symputx('src', \"&v\"); run;"
        " %mend;\n%setit({})\n",
        "work.region",
        "work.other",
    ),
    "if": (PICK + "%pick({})\n", "DEV", "PROD"),
    "handed-on": (
        SETIT + "%macro outer(x); %setit(&x) %mend;\n%outer({});\n",
        "work.region",
        "work.other",
    ),
    "global-if": (
        "%let env = {};\n"
        + PICK.replace("pick(env)", "pick")
        + "%pick\n%let env = DEV;\n",
        "DEV",
        "PROD",
    ),
    "open-if": (
        "data _null_; call symput('env','{}'); run;\n"
        "%if &env = PROD %then %do;\n"
        "  %let src=work.other;\n%end;\n",
        "DEV",
        "PROD",
    ),
}
A = "%macro a(p); %global src; %let src=&p; %mend;\n"
NM = "%macro nm; {} %mend;\n"
# Each job with what is changed in it, and what it is changed to.
ORDER = {
    "value-from-macro": (NM + A + "%a(%nm)\n", "work.region", "work.other"),
    "let-from-macro": (
        NM + "%let src=%nm;\n",
        "work.region",
        "work.other",
    ),
    "symput-from-macro": (
        NM + "data _null_; call symputx('src', \"%nm\"); run;\n",
        "work.region",
        "work.other",
    ),
    "if-on-macro": (
        "%macro env; {} %mend;\n%macro pick; %global src;\n"
        "  %if %env=PROD %then %let src=work.other;\n"
        "  %else %let src=work.region;\n%mend;\n%pick\n",
        "DEV",
        "PROD",
    ),
    "computed-call": (
        A + "%let n=a;\n%&n({})\n",
        "work.region",
        "work.other",
    ),
    "computed-suffix": (
        A.replace("a(p)", "do_a(p)") + "%let x=a;\n%do_&x({})\n",
        "work.region",
        "work.other",
    ),
    "computed-after-static": (
        A + A.replace("a(p)", "do_a(p)") + "%a(work.price)\n"
        "%let x=a;\n%do_&x({})\n",
        "work.region",
        "work.other",
    ),
    "calls-swapped": (
        A + "{}\n",
        "%a(work.other) %a(work.region)",
        "%a(work.region) %a(work.other)",
    ),
    "repeat-removed": (
        A + "{}\n",
        "%a(work.region) %a(work.other) %a(work.region)",
        "%a(work.region) %a(work.other)",
    ),
    "symputs-swapped": (
        "{}",
        SYMPUT.replace("work.region", "work.other") + SYMPUT,
        SYMPUT + SYMPUT.replace("work.region", "work.other"),
    ),
    "symput-over-let": (
        "%let t=work.region;\n"
        "data _null_; call symput('t','{}'); run;\n%let src=&t;\n",
        "work.region",
        "work.other",
    ),
    "symdel": (
        LET + "{}",
        "",
        "data _null_; call symdel('src'); run;\n",
    ),
    "sysrput": (LET + "%sysrput src={};\n", "work.region", "work.other"),
    "input": (LET + "{}", "", "%input src;\n"),
    "return": (
        "%macro s(f); %global src; %let src=work.region;\n"
        "  %if &f %then %return;\n"
        "  %let src=work.other; %mend;\n%s({})\n",
        "1",
        "0",
    ),
    "goto": (
        "%macro s(f); %global src; %let src=work.region;\n"
        "  %if &f %then %goto out;\n"
        "  %let src=work.other; %out: %mend;\n%s({})\n",
        "1",
        "0",
    ),
}
# Ordinary code, a comment and spacing: none of it is macro code.
PLAIN = "data work.extra; set stg.price; keep id; run;\n/* why */\n\n"


@pytest.mark.parametrize("case", [*PASSED, *ORDER])
def test_a_value_handed_to_a_macro_stops_the_answer(tmp_path: Path, case: str):
    setup, was, now = {**PASSED, **ORDER}[case]

    def job(value: str, plain: str = "") -> str:
        return HEAD + plain + setup.replace("{}", value) + ADD

    answer = _keys(tmp_path, job(was))
    _parse(tmp_path, job(was), [answer])
    assert _confirmed(_document(tmp_path))
    _parse(tmp_path, job(was, PLAIN), [answer])
    assert _confirmed(_document(tmp_path))

    output = _parse(tmp_path, job(now), [answer])
    said = [r for r in output.splitlines() if "Gap answer" in r]
    assert len(said) == 1
    # The run works the value of `global-if` out; the others it cannot.
    assert (VALUE if case == "global-if" else UNKNOWN) in said[0]
    assert not _confirmed(_document(tmp_path))


@pytest.mark.parametrize("call", ["%nm", "%do_&x()"])
def test_a_changed_macro_of_a_folder_stops_the_answer(
    tmp_path: Path, call: str
):
    (tmp_path / "macros").mkdir()
    name = "nm" if call == "%nm" else "do_a"
    file = tmp_path / "macros" / f"{name}.sas"
    folder = ["--macro-dir", str(tmp_path / "macros")]
    if call == "%nm":
        code = HEAD + A + "%a(%nm)\n" + ADD
        body = "%macro nm; {} %mend;\n"
    else:
        code = HEAD + "%let x=a;\n%do_&x()\n" + ADD
        body = "%macro do_a; %global src; %let src={}; %mend;\n"
    file.write_text(body.replace("{}", "work.region"))
    _parse(tmp_path, code, None, *folder)
    gap = _gaps(tmp_path)[0]["id"]
    shown = _parse(tmp_path, code, None, "--show-gap", gap, *folder)
    assert "depends on the job's macro code because &" in shown
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    answer = {
        **keys,
        "verdict": "accepted",
        "hops": [SUPPLIED],
        "date": "2026-12-22",
    }
    _parse(tmp_path, code, [answer], *folder)
    assert _confirmed(_document(tmp_path))
    file.write_text(body.replace("{}", "work.other"))
    assert UNKNOWN in _parse(tmp_path, code, [answer], *folder)


def test_with_values_known_other_macro_code_does_not_count(tmp_path: Path):
    other = "%macro noted(a); %put &a; %mend;\n%noted({})\n"
    code = HEAD + "%let src = work.region;\n" + other + ADD
    answer = _keys(tmp_path, code.replace("{}", "1"))
    _parse(tmp_path, code.replace("{}", "2"), [answer])
    assert _confirmed(_document(tmp_path))


def test_an_unrelated_symput_leaves_a_known_value_applied(tmp_path: Path):
    code = HEAD + LET + ADD
    answer = _keys(tmp_path, code)
    other = "data _null_; call symput('rows', '1'); run;\n"
    _parse(tmp_path, HEAD + other + LET + ADD, [answer])
    assert _confirmed(_document(tmp_path))


@pytest.mark.parametrize(
    "setter",
    [
        "data _null_; call symput('src', 'work.other'); run;\n",
        "data _null_; set stg.price; call symput(region, '1'); run;\n",
    ],
    ids=["named", "computed"],
)
def test_a_value_only_the_log_gives_pins_the_macro_code(
    tmp_path: Path, setter: str
):
    logs = _logged(tmp_path)
    code = HEAD + setter + ADD
    answer = _keys(tmp_path, code, 0, *logs)
    _parse(tmp_path, code, [answer], *logs)
    assert _confirmed(_document(tmp_path))
    changed = code.replace("'work.other'", "'work.new'")
    changed = changed.replace("'1'", "'2'")
    output = _parse(tmp_path, changed, [answer], *logs)
    assert UNKNOWN in output
    assert "&SRC is not certain" in output


def _logged(folder: Path) -> tuple[str, str]:
    """A log of an earlier run, in which &src was work.region."""
    (folder / "logs").mkdir()
    (folder / "logs" / "load_price.log").write_text(
        "SYMBOLGEN:  Macro variable SRC resolves to work.region\n"
    )
    return ("--log-dir", str(folder / "logs"))


def test_a_logged_value_before_a_new_unsupplied_macro_is_asked_again(
    tmp_path: Path,
):
    logs = _logged(tmp_path)
    answer = _keys(tmp_path, HEAD + LET + ADD, 0, *logs)
    _parse(tmp_path, HEAD + LET + ADD, [answer], *logs)
    assert _confirmed(_document(tmp_path))
    changed = HEAD + LET + "%error_check;\n" + ADD
    output = _parse(tmp_path, changed, [answer], *logs)
    assert "the job's macro code changed" in output


@pytest.mark.parametrize(
    "unfollowed",
    [
        "%let m=setit;\n%&m({});\n",
        "data _null_; rc=dosubl('%let src={};'); run;\n",
    ],
    ids=["computed-call", "dosubl"],
)
def test_code_that_is_not_followed_pins_the_macro_code(
    tmp_path: Path, unfollowed: str
):
    code = HEAD + LET + unfollowed + ADD
    answer = _keys(tmp_path, code.replace("{}", "work.region"))
    _parse(tmp_path, code.replace("{}", "work.region"), [answer])
    assert _confirmed(_document(tmp_path))
    output = _parse(tmp_path, code.replace("{}", "work.other"), [answer])
    assert "&SRC is not certain" in output


# A DI step with a hop drawn from &col, which %error_check may have changed,
# its Gap, and a certain hop from qty.
DOUBTFUL = _step("z = sum(qty, &col);")


@pytest.mark.parametrize(
    "verdict, hops",
    [
        ("accepted", {("amt", "person_confirmed"), ("qty", "parsed_sql")}),
        ("rejected", {("qty", "parsed_sql")}),
    ],
)
def test_an_answer_settles_a_gap_beside_a_hop(
    tmp_path: Path, verdict: str, hops: set
):
    code = f"%let col = amt;\n%error_check;\n{DOUBTFUL}"
    _parse(tmp_path, code)
    (gap,) = _document(tmp_path)["gaps"]
    shown = _parse(tmp_path, code, None, "--show-gap", gap["id"])
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    answer = {**keys, "verdict": verdict, "date": "2026-12-22"}
    if verdict == "accepted":
        hop = {
            "table": "SRC.ONE",
            "column": "amt",
            "line": DOUBTFUL.splitlines()[-1],
        }
        answer["hops"] = [hop]
    _parse(tmp_path, code, [answer])

    document = _document(tmp_path)
    names = {c["id"]: c["name"].lower() for c in document["columns"]}
    drawn = {
        (names[r["source_column_id"]], r["evidence"])
        for r in document["lineage_chain"]
    }
    assert drawn == hops
    assert len(_document(tmp_path)["gaps"]) == (verdict == "rejected")


FROM_NM = "%add_region(out=mart.price,\n            from=%nm);\n"
FIRST = NM.replace("{}", "work.region")
SECOND = NM.replace("{}", "work.other")


@pytest.mark.parametrize(
    "before, after",
    [
        (FIRST + SECOND + FROM_NM, SECOND + FIRST + FROM_NM),
        (FIRST + FROM_NM + SECOND, FIRST + SECOND + FROM_NM),
    ],
    ids=["swapped", "moved-before-the-call"],
)
def test_a_macro_defined_twice_is_pinned_in_order_and_place(
    tmp_path: Path, before: str, after: str
):
    line = "            from=%nm);"
    answer = _keys(tmp_path, HEAD + before)
    answer["hops"] = [{**HOP, "line": line}]
    _parse(tmp_path, HEAD + before, [answer])
    assert _confirmed(_document(tmp_path))
    output = _parse(tmp_path, HEAD + after, [answer])
    assert "no longer applies" in output
    assert not _confirmed(_document(tmp_path))


DOUBT = "%let col = amt;\n%error_check;\n"
JOINED = (
    f"{HEADER}proc sql; create table MART.X as select a.amt + b.&col as z\n"
    "from SRC.ONE a, SRC.TWO b; quit;\n"
)


@pytest.mark.parametrize(
    "code, left",
    [
        (DOUBT + _step("z = sum(amt, &col);"), {"SRC.ONE.AMT"}),
        (
            "%let flag = qty;\n"
            + DOUBT
            + _step('z = sum(qty, &col, "&flag");'),
            {"SRC.ONE.QTY"},
        ),
        (DOUBT + JOINED, {"SRC.ONE.AMT", "SRC.TWO.AMT"}),
        (
            "%let sfx = amt;\n%error_check;\n"
            + _step("z = sum(qty, x_&sfx);"),
            {"SRC.ONE.QTY"},
        ),
    ],
    ids=["also-written", "quoted", "two-tables", "part-of-a-name"],
)
def test_a_no_removes_only_the_doubtful_hop(
    tmp_path: Path, code: str, left: set
):
    _parse(tmp_path, code)
    (gap,) = _document(tmp_path)["gaps"]
    shown = _parse(tmp_path, code, None, "--show-gap", gap["id"])
    keys, _ = json.JSONDecoder().raw_decode(shown[shown.index("{") :])
    answer = {**keys, "verdict": "rejected", "date": "2026-12-22"}
    _parse(tmp_path, code, [answer])

    document = _document(tmp_path)
    assert len(document["gaps"]) == 1
    assert {source for source, _ in _hops(document)} == left
