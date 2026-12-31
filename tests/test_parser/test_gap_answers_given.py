"""Answers that give a macro value or the columns of an imported table."""

import json
import re

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

MODE = """\
%macro m;
  data out.res; set r.base;
    %if &mode = Policy %then %do; y = x + 1; %end;
  run;
%mend;
%m
"""
PICKS = """\
proc import datafile="/in/picks.xlsx" out=work.picks dbms=xlsx replace; run;
data out.sales; set work.picks; run;
"""
UNKNOWN_FILE = """\
proc import datafile="&inp" out=picks (where=(shop > 1)) dbms=excelcs
  replace; sheet="Main sheet"; run;
data out.sales; set picks; run;
"""
SOURCE = "the program's public repository"


def _cli(tmp_path, code, *more, log=""):
    folder = tmp_path / "code"
    folder.mkdir(exist_ok=True)
    jobs = code if isinstance(code, dict) else {"load_shop": code}
    for name, text in jobs.items():
        (folder / f"{name}.sas").write_text(text)
    args = ["--code-dir", str(folder), *more]
    if log:
        logs = tmp_path / "log"
        logs.mkdir(exist_ok=True)
        (logs / "load_shop.log").write_text(log)
        args += ["--log-dir", str(logs)]
    result = CliRunner().invoke(main, args, catch_exceptions=False)
    assert result.exit_code == 0, result.output
    return result.output


class Found:
    def __init__(self, document, report, output):
        self.gaps, self.output = document["gaps"], output
        self.states = [a["state"] for a in report.get("gap_answers", ())]
        self.why = " ".join(a["why"] for a in report.get("gap_answers", ()))
        self.tables = {
            t["id"]: f"{t['libref']}.{t['name']}".upper()
            for t in document["tables"]
        }
        names = {
            c["id"]: f"{self.tables[c['table_id']]}.{c['name']}".upper()
            for c in document["columns"]
        }
        self.columns = set(names.values())
        self.hops = {
            (names.get(h["source_column_id"]), names[h["mart_column_id"]]): h
            for h in document["lineage_chain"]
        }

    @property
    def by_person(self):
        return {
            hop
            for hop, h in self.hops.items()
            if h["evidence"] == "person_confirmed"
        }


def _run(tmp_path, code, *answers, log=""):
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    more = ["--output", str(out), "--report", str(report)]
    if answers:
        path = tmp_path / "answers.json"
        path.write_text(json.dumps({"answers": list(answers)}))
        more += ["--gap-answers", str(path)]
    said = _cli(tmp_path, code, *more, log=log)
    return Found(
        json.loads(out.read_text()), json.loads(report.read_text()), said
    )


def _show(tmp_path, code, table, *before):
    """What `--show-gap` prints for the Gap of the whole table."""
    found = _run(tmp_path, code, *before)
    gap = next(
        g
        for g in found.gaps
        if found.tables[g["table_id"]] == table and not g["column_id"]
    )
    more = ["--show-gap", gap["id"]]
    if before:
        more += ["--gap-answers", str(tmp_path / "answers.json")]
    return _cli(tmp_path, code, *more)


def _pin(tmp_path, code, table="OUT.RES"):
    """The fingerprint for an answer that gives a macro value."""
    shown = _show(tmp_path, code, table)
    return re.findall(r"macro value: .*fingerprint (\S+)", shown)[0]


def _list_pin(tmp_path, code, *before, table="WORK.PICKS"):
    """The fingerprint for an answer that gives the columns."""
    shown = _show(tmp_path, code, table, *before)
    return re.findall(r'"fingerprint": "(\S+)"', shown)[0]


def _value(pin, value="Policy", name="mode", **changed):
    return {
        "job": "load_shop",
        "macro_variable": name,
        "value": value,
        "source": SOURCE,
        "verdict": "accepted",
        "fingerprint": pin,
        "date": "2026-12-29",
        **changed,
    }


def _columns(pin, *names, **changed):
    return {
        "job": "load_shop",
        "table": "WORK.PICKS",
        "columns": list(names or ("shop", "amount")),
        "source": SOURCE,
        "verdict": "accepted",
        "fingerprint": pin,
        "date": "2026-12-29",
        **changed,
    }


Y = ("R.BASE.X", "OUT.RES.Y")
AMOUNT = ("WORK.PICKS.AMOUNT", "OUT.SALES.AMOUNT")
SHOP = ("WORK.PICKS.SHOP", "OUT.SALES.SHOP")


# A macro value


def test_without_an_answer_the_gap_names_the_variable(tmp_path):
    found = _run(tmp_path, MODE)
    assert Y not in found.hops
    assert any("&mode" in g["context"] for g in found.gaps)


def test_a_given_value_decides_the_condition(tmp_path):
    pin = _pin(tmp_path, MODE)
    found = _run(tmp_path, MODE, _value(pin))
    assert found.states == ["applied"]
    assert found.hops[Y]["evidence"] == "person_confirmed"
    assert found.hops[Y]["answer_source"] == f"&mode = Policy: {SOURCE}"


def test_another_value_does_not_draw_the_branch(tmp_path):
    pin = _pin(tmp_path, MODE)
    assert Y not in _run(tmp_path, MODE, _value(pin, "Claims")).hops


def test_a_hop_found_without_the_answer_is_not_the_persons(tmp_path):
    code = MODE + "data out.plain; set r.base; z = q; run;\n"
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    plain = found.hops["R.BASE.Q", "OUT.PLAIN.Z"]
    assert plain["evidence"] == "parsed_sql"
    assert "answer_source" not in plain
    assert Y in found.by_person


def test_a_given_value_settles_a_table_name(tmp_path):
    code = MODE + "data out.t_&mode; set r.base; z = q; run;\n"
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert ("R.BASE.Q", "OUT.T_POLICY.Z") in found.by_person


SET_BY_DATA = "data _null_; set r.p; call symputx('mode', v); run;\n"


@pytest.mark.parametrize(
    "code",
    [
        pytest.param(SET_BY_DATA + MODE + SET_BY_DATA, id="set twice"),
        pytest.param(
            f"%macro s;\n{SET_BY_DATA}%mend;\n%s\n{MODE}%s\n%m\n",
            id="set in a macro called twice",
        ),
        pytest.param(
            f"%macro s;\n%do i=1 %to 2;\n{SET_BY_DATA}%end;\n%mend;\n%s\n"
            + MODE,
            id="set in a loop",
        ),
        pytest.param(MODE + SET_BY_DATA, id="read before it is set"),
        pytest.param(
            MODE + "%macro o(mode);\n%put &mode;\n%mend;\n%o(A)\n",
            id="also a parameter",
        ),
        pytest.param(
            MODE + "%macro o;\n%local a mode;\n%mend;\n%o\n",
            id="also local",
        ),
        pytest.param(
            MODE + "%macro o;\n%do mode=1 %to 2;\n%end;\n%mend;\n%o\n",
            id="also an index",
        ),
        pytest.param(
            SET_BY_DATA + MODE + "%let n=mode;\n%let &n=Claims;\n",
            id="set again under a computed name",
        ),
        pytest.param(
            MODE + "%let mode=Claims;\n", id="set only after it is read"
        ),
    ],
)
def test_a_name_with_more_than_one_value_takes_no_answer(tmp_path, code):
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert found.states == ["refused"], found.why
    assert Y not in found.hops


LIBRARY = "data out.a; set &lib..t; run;\n"
AGAIN = "data out.b; set &lib..u; z = q; run;\n"


@pytest.mark.parametrize(
    "code",
    [
        pytest.param(
            f"%init(north);\n{LIBRARY}%init(south);\n{AGAIN}",
            id="a macro that is not supplied runs between two reads",
        ),
        pytest.param(
            f"{LIBRARY}%include '/in/prod.sas';\n{AGAIN}",
            id="a file that is not read runs between two reads",
        ),
        pytest.param(
            f"{LIBRARY}%let m=x;\n%&m\n{AGAIN}",
            id="a call by a computed name runs between two reads",
        ),
        pytest.param(
            "%macro s;\n%do i=1 %to 2;\n%init(&i);\n"
            f"{LIBRARY}%end;\n%mend;\n%s\n",
            id="a macro that is not supplied runs in the loop of the read",
        ),
        pytest.param(f"%let lib=&lib._h;\n{LIBRARY}", id="set from itself"),
        pytest.param(
            f"%macro s;\n%let lib=&sysparm;\n{LIBRARY}%mend;\n%s\n{AGAIN}",
            id="local to the macro that sets it",
        ),
        pytest.param(
            f"%let lib=&sysparm;\n{LIBRARY}* %let lib=&other; ;\n{AGAIN}",
            id="set again in a comment",
        ),
    ],
)
def test_a_value_that_may_not_hold_everywhere_is_refused(tmp_path, code):
    found = _run(tmp_path, code)
    pins = set()
    for gap in found.gaps:
        shown = _cli(tmp_path, code, "--show-gap", gap["id"])
        pins |= {*re.findall(r"value: .*&LIB.*fingerprint (\S+)", shown)}
    assert pins
    for pin in pins:
        found = _run(tmp_path, code, _value(pin, "raw", "lib"))
        assert found.states == ["refused"], found.why
        assert not found.by_person


def test_a_macro_not_supplied_before_every_read_may_set_it(tmp_path):
    code = "%init(north);\n" + MODE
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert Y in found.by_person


def test_a_value_set_once_by_data_before_it_is_read(tmp_path):
    code = SET_BY_DATA + MODE
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert found.states == ["applied"]
    assert Y in found.by_person


def test_a_macro_defined_before_the_value_is_set(tmp_path):
    code = MODE.replace("%m\n", SET_BY_DATA + "%m\n")
    assert code != MODE
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert Y in found.by_person


@pytest.mark.parametrize(
    "value", ["", " ", "Policy; x", "&other", "%m", "'open", "a /* b", "(a"]
)
def test_a_value_that_would_change_the_code_is_refused(tmp_path, value):
    pin = _pin(tmp_path, MODE)
    found = _run(tmp_path, MODE, _value(pin, value))
    assert found.states == ["refused"]
    assert not found.by_person


def test_a_value_the_code_or_the_log_gives_is_not_overridden(tmp_path):
    pin = _pin(tmp_path, MODE)
    found = _run(tmp_path, "%let mode=Claims;\n" + MODE, _value(pin))
    assert found.states == ["not_needed"]
    assert Y not in found.hops
    log = "SYMBOLGEN:  Macro variable MODE resolves to Claims\n"
    found = _run(tmp_path, MODE, _value(pin), log=log)
    assert found.states != ["applied"]
    assert Y not in found.hops


def test_a_value_that_changes_nothing_is_not_applied(tmp_path):
    code = "%let mode=&other;\n" + MODE
    found = _run(tmp_path, code, _value(_pin(tmp_path, code)))
    assert found.states == ["refused"]
    assert not found.by_person


def test_a_password_is_never_taken(tmp_path):
    code = MODE.replace("&mode", "&db_password")
    pin = _pin(tmp_path, code)
    found = _run(tmp_path, code, _value(pin, "s3cret", "db_password"))
    assert found.states == ["refused"]
    assert "s3cret" not in found.output


def test_no_stale_and_foreign_values(tmp_path):
    pin = _pin(tmp_path, MODE)
    found = _run(
        tmp_path,
        MODE.replace("x + 1", "x + 2"),
        _value(pin),
        _value(pin, job="other"),
    )
    assert found.states == ["stale", "refused"]
    assert not found.by_person
    found = _run(tmp_path, MODE, _value(pin, verdict="rejected"))
    assert found.states == ["rejected"]
    assert not found.by_person


def test_two_values_that_disagree_are_both_refused(tmp_path):
    pin = _pin(tmp_path, MODE)
    found = _run(tmp_path, MODE, _value(pin), _value(pin, "Claims"))
    assert found.states == ["refused", "refused"]
    assert not found.by_person


# The columns of an imported table


def test_given_columns_are_copied(tmp_path):
    pin = _list_pin(tmp_path, PICKS)
    assert not {AMOUNT, SHOP} & _run(tmp_path, PICKS).hops.keys()
    found = _run(tmp_path, PICKS, _columns(pin))
    assert found.states == ["applied"]
    assert {AMOUNT, SHOP} <= found.by_person
    assert found.hops[SHOP]["answer_source"] == (
        f"columns of WORK.PICKS: {SOURCE}"
    )
    assert not [g for g in found.gaps if not g["column_id"]]


def test_columns_of_a_file_that_is_not_known(tmp_path):
    pin = _list_pin(tmp_path, UNKNOWN_FILE)
    found = _run(tmp_path, UNKNOWN_FILE, _columns(pin))
    assert {AMOUNT, SHOP} <= found.by_person
    # Where the import has them from stays a Gap.
    assert not [s for s, t in found.hops if t.startswith("WORK.PICKS")]
    assert "WORK.PICKS" in {found.tables[g["table_id"]] for g in found.gaps}


def test_each_table_of_an_import_loop_has_its_own_columns(tmp_path):
    code = """\
%macro lists;
  %do i = 1 %to 2;
    proc import datafile="&inp" out=inc&i dbms=excelcs replace; run;
    data out.inc&i; set inc&i; id = &i; run;
  %end;
%mend;
%lists
"""
    pin = _list_pin(tmp_path, code, table="WORK.INC1")
    found = _run(tmp_path, code, _columns(pin, table="WORK.INC1"))
    assert found.states == ["applied"], found.why
    assert ("WORK.INC1.SHOP", "OUT.INC1.SHOP") in found.by_person
    assert not [t for _, t in found.hops if t == "OUT.INC2.SHOP"]


def test_left_out_columns_stay_left_out(tmp_path):
    code = PICKS.replace("set work.picks;", "set work.picks(drop=shop);")
    pin = _list_pin(tmp_path, code)
    found = _run(tmp_path, code, _columns(pin))
    assert AMOUNT in found.by_person
    assert "OUT.SALES.SHOP" not in found.columns


def test_a_table_made_again_does_not_have_them(tmp_path):
    code = PICKS.replace(
        "data out.sales", "data work.picks; set r.base; run;\ndata out.sales"
    )
    pin = _list_pin(tmp_path, code)
    found = _run(tmp_path, code, _columns(pin))
    assert not {AMOUNT, SHOP} & found.hops.keys()


@pytest.mark.parametrize(
    "code",
    [
        pytest.param(
            PICKS + PICKS.replace("/in/picks", "/in/other"),
            id="imported twice",
        ),
        pytest.param(
            f"%macro s;\n%do i=1 %to 2;\n{PICKS}%end;\n%mend;\n%s\n",
            id="imported in a loop",
        ),
        pytest.param(
            PICKS + "data out.b; set work.picks; z = qty * 2; run;\n",
            id="the code reads a column the list lacks",
        ),
        pytest.param(
            PICKS.replace("out=work.picks", "out=work.picks(rename=(a=shop))"),
            id="renamed by the import",
        ),
    ],
)
def test_columns_that_may_be_wrong_are_refused(tmp_path, code):
    found = _run(tmp_path, code, _columns(_list_pin(tmp_path, code)))
    assert found.states == ["refused"], found.why
    assert not found.by_person


@pytest.mark.parametrize("names", [["shop no"], ["shop", "SHOP"], ["1st"]])
def test_columns_that_are_no_names_are_refused(tmp_path, names):
    pin = _list_pin(tmp_path, PICKS)
    found = _run(tmp_path, PICKS, _columns(pin, *names))
    assert found.states == ["refused"]
    assert not found.by_person


def test_no_stale_and_foreign_columns(tmp_path):
    pin = _list_pin(tmp_path, PICKS)
    code = PICKS.replace("/in/picks", "/in/new")
    found = _run(tmp_path, code, _columns(pin), _columns(pin, table="WORK.X"))
    assert found.states == ["stale", "refused"]
    assert not found.by_person
    found = _run(tmp_path, PICKS, _columns(pin, verdict="rejected"))
    assert found.states == ["rejected"]
    assert not found.by_person


def test_a_table_no_import_makes_takes_no_columns(tmp_path):
    code = "data out.sales; set r.base; run;\n"
    pin = _list_pin(tmp_path, code, table="OUT.SALES")
    found = _run(tmp_path, code, _columns(pin, table="OUT.SALES"))
    assert found.states == ["refused"]
    assert not found.by_person


def test_another_jobs_table_of_that_name_is_another_table(tmp_path):
    jobs = {"load_shop": PICKS, "other": PICKS.replace("out.sales", "out.o")}
    pin = _list_pin(tmp_path, jobs)
    found = _run(tmp_path, jobs, _columns(pin))
    assert AMOUNT in found.hops
    assert "OUT.O.AMOUNT" not in found.columns


# Both


def test_a_value_opens_the_gap_that_takes_columns(tmp_path):
    code = """\
%macro m;
  %if &mode = Policy %then %do;
    proc import datafile="/in/picks.xlsx" out=work.picks dbms=xlsx replace;
    run;
    data out.sales; set work.picks; run;
  %end;
%mend;
%m
"""
    value = _value(_pin(tmp_path, code, "WORK.PICKS"))
    pin = _list_pin(tmp_path, code, value)
    found = _run(tmp_path, code, _columns(pin), value)
    assert found.states == ["applied", "applied"], found.why
    assert {AMOUNT, SHOP} <= found.by_person


def test_show_gap_says_what_the_gap_takes(tmp_path):
    assert "a macro value: &MODE" in _show(tmp_path, MODE, "OUT.RES")
    shown = _show(tmp_path, PICKS, "WORK.PICKS")
    assert "the columns of WORK.PICKS" in shown


@pytest.mark.parametrize(
    "changed", [{"source": None}, {"columns": []}, {"columns": "shop"}]
)
def test_a_column_answer_of_the_wrong_shape(tmp_path, changed):
    path = tmp_path / "answers.json"
    path.write_text(json.dumps({"answers": [_columns("x", **changed)]}))
    folder = tmp_path / "code"
    folder.mkdir()
    (folder / "a.sas").write_text(PICKS)
    result = CliRunner().invoke(
        main, ["--code-dir", str(folder), "--gap-answers", str(path)]
    )
    assert result.exit_code == 1
    assert "answer 1" in result.output
