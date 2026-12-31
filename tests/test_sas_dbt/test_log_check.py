"""With a SAS log, macro work is checked against what really ran. Logs are
invented from the documented MPRINT, MLOGIC and SYMBOLGEN formats."""

import re

from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.translator.log_check import WithLogs, read_log
from sas_lineage.translator.program import read_program

PROGRAM = """\
%let month = 202402;
%macro late_trips(route);
    proc sql;
        create table work.late_&route as
        select trip_id from ods.trip
        where route_id = "&route" and service_month = &month;
    quit;
%mend;
%late_trips(R1)
"""

AGREES = """\
1          %let month = 202402;
SYMBOLGEN:  Macro variable MONTH resolves to 202402
MLOGIC(LATE_TRIPS):  Beginning execution.
MLOGIC(LATE_TRIPS):  Parameter ROUTE has value R1
MPRINT(LATE_TRIPS):   proc sql;
MPRINT(LATE_TRIPS):   create table work.late_R1 as select trip_id from \
ods.trip where route_id = "R1" and service_month = 202402;
MPRINT(LATE_TRIPS):   quit;
MLOGIC(LATE_TRIPS):  Ending execution.
"""

DIFFERS = AGREES.replace("service_month = 202402", "service_month = 202403")

FROM_DATA = """\
data work.latest;
set ods.trip;
call symputx('cutoff', service_month);
run;
proc sql;
create table mi.recent as select trip_id from ods.trip
where service_month = &cutoff;
quit;
"""

DATA_LOG = """\
MPRINT:   proc sql noprint;
SYMBOLGEN:  Macro variable CUTOFF resolves to 202402
"""


def flags(program):
    return [f for step in program.steps for f in step.flags]


def run(text, source=PROGRAM):
    return WithLogs({"a.sas": text})("a.sas", source)


def test_nested_mprint_name_is_read():
    log = read_log("MPRINT(OUTER.INNER):   data a;\nMPRINT(OUTER.INNER): run;")
    assert log.statements == ("data a;", "run;")
    assert not log.unreadable


def test_documented_let_form_gives_a_name_and_no_value():
    log = read_log("MLOGIC(LATE_TRIPS):  %LET (variable name is MONTH)")
    assert log.lets == {"MONTH"}
    assert log.variables == {}


def test_numbered_and_include_lines_are_source_not_unreadable():
    text = (
        "1          %let month = 202402;\n"
        "2   +      %include 'shared.sas';\n"
        "13         data a; set b; run;\n"
    )
    log = read_log(text)
    assert not log.unreadable and not log.statements


def test_wrapped_mprint_line_is_flagged_not_guessed():
    log = read_log(
        "MPRINT(M):   create table work.a as select x from\n      ods.trip;\n"
    )
    assert [n for n, _ in log.unreadable] == [2]


def test_malformed_symbolgen_is_unreadable():
    log = read_log("SYMBOLGEN:  Macro variable MONTH resolves\n")
    assert [n for n, _ in log.unreadable] == [1]


def test_a_log_that_agrees_adds_no_flag():
    assert flags(run(AGREES)) == []


def test_a_log_that_disagrees_adds_one_flag():
    found = flags(run(DIFFERS))
    assert len(found) == 1 and found[0].code == "log-differs"
    assert "202403" in found[0].message


def test_a_changed_variable_is_flagged():
    changed = AGREES.replace("MONTH resolves to 202402", "MONTH resolves to 7")
    found = flags(run(changed))
    assert [f.code for f in found] == ["log-differs"]
    assert "MONTH" in found[0].message


def test_unreadable_line_is_flagged():
    found = flags(run(AGREES + "MPRINT(LATE_TRIPS):   data\n   x;\n"))
    assert "log-unreadable" in [f.code for f in found]


def test_value_from_data_is_evidence_in_the_stub_only():
    program = run(DATA_LOG, FROM_DATA)
    stub = program.steps[-1]
    assert "&cutoff" in stub.reason and "202402" in stub.reason
    assert "evidence" in stub.reason


def test_without_a_log_nothing_changes():
    plain = read_program("a.sas", FROM_DATA)
    same = WithLogs({})("a.sas", FROM_DATA)
    assert [s.reason for s in same.steps] == [s.reason for s in plain.steps]
    assert [s.flags for s in same.steps] == [s.flags for s in plain.steps]


def build(
    tmp_path, log_dir=True, text=DATA_LOG, source=FROM_DATA, report=False
):
    code, logs = tmp_path / "code", tmp_path / "logs"
    code.mkdir()
    logs.mkdir()
    (code / "a.sas").write_text(source)
    (logs / "a.log").write_text(text)
    args = ["--code-dir", str(code), "--output", str(tmp_path / "out")]
    if log_dir:
        args += ["--log-dir", str(logs)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    out = tmp_path / "out"
    return {
        p.relative_to(out).as_posix(): p.read_text()
        for p in sorted(out.rglob("*"))
        if p.is_file() and (report or p.name != "report.md")
    }


def test_cli_shows_data_value_in_the_stub_never_in_a_model(tmp_path):
    files = build(tmp_path)
    stubs = {p: t for p, t in files.items() if p.startswith("models/stubs/")}
    assert any("202402" in t for t in stubs.values())
    others = {p: t for p, t in files.items() if p not in stubs}
    assert not any("202402" in t for t in others.values())


def test_cli_without_log_dir_is_the_old_output(tmp_path):
    files = build(tmp_path, log_dir=False)
    assert not any("202402" in t for t in files.values())


def test_resolver_reads_nested_mprint_names():
    resolver = LogResolver(None)
    resolver._parse("MPRINT(OUTER.INNER):   data a; set b; run;\n")
    assert resolver.mprint_statements() == ["data a; set b; run;"]


PW = "hunter2"  # pragma: allowlist secret


def test_a_secret_in_the_log_reaches_no_output_file(tmp_path):
    source = "%let dbpwd = abc;\n" + PROGRAM
    text = (
        AGREES.replace("service_month = 202402", f"password='{PW}'")
        + "SYMBOLGEN:  Macro variable DBPWD resolves to hunter2\n"
        + f"MPRINT(LATE_TRIPS):   data\n   password='{PW}' x;\n"
    )
    files = build(tmp_path, text=text, source=source, report=True)
    assert "log-differs" in files["report.md"]
    assert "log-unreadable" in files["report.md"]
    assert not any("hunter2" in t for t in files.values())
    for found in (run(text, source), run(text, "%let dbpwd = abc;\n")):
        assert "hunter2" not in "".join(f.message for f in flags(found))


def test_a_macro_statement_the_log_never_ran_is_flagged():
    extra = PROGRAM + "%macro more;\nproc sql;\ncreate table work.extra as "
    extra += "select 1 as x from ods.trip;\nquit;\n%mend;\n%more\n"
    found = {f for f in flags(run(AGREES, extra)) if f.code == "log-differs"}
    assert len(found) == 1
    assert "work.extra" in found.pop().message


def test_open_code_is_not_expected_in_the_log():
    open_code = PROGRAM + "data work.o; set ods.trip; run;\n"
    found = flags(run(AGREES, open_code))
    assert not [f for f in found if f.code.startswith("log-")]


RUN_PROGRAM = """\
%let today = %sysfunc(today());
%macro m;
proc sql;
create table work.t as select trip_id from ods.trip
where service_date = &today;
quit;
%mend;
%m
"""
RUN_LOG = """\
MPRINT(M):   proc sql;
MPRINT(M):   create table work.t as select trip_id from ods.trip \
where service_date = {};
MPRINT(M):   quit;
"""


def test_run_clock_matches_a_date_number_and_nothing_else():
    assert flags(run(RUN_LOG.format("23000"), RUN_PROGRAM)) == []
    found = flags(run(RUN_LOG.format("tomorrow"), RUN_PROGRAM))
    assert [f.code for f in found] == ["log-differs"]


def test_a_clock_text_with_a_time_or_a_short_year_is_not_a_difference():
    from sas_lineage.translator.log_check import _clock_shape

    shape = _clock_shape("run_date('datetime', [], '%y%m%d %H:%M:%S', False)")
    assert re.fullmatch(shape, "260105 13:04:59")
    assert not re.fullmatch(shape, "tomorrow")
    other = _clock_shape("run_date('date', [], '%A %d', False)")
    assert re.fullmatch(other, "monday 05")


def test_expansion_gives_hand_set_values():
    from sas_lineage.translator.macros import expand

    assert ("month", "202402") in expand(PROGRAM).values


def test_find_log_takes_the_newest_stamped_log(tmp_path):
    from sas_lineage.parser.walker import find_log

    for stamp in ("2026.12.12_02.21.05", "2026.12.13_02.21.05"):
        (tmp_path / f"JOB_{stamp}.log").write_text("")
    found = find_log(tmp_path / "JOB.log")
    assert found.name == "JOB_2026.12.13_02.21.05.log"


def test_a_secret_named_variable_value_is_in_no_file(tmp_path):
    source = FROM_DATA.replace("cutoff", "dbpw")
    text = "SYMBOLGEN:  Macro variable DBPW resolves to s3cretX9\n"
    files = build(tmp_path, text=text, source=source, report=True)
    assert any("evidence" in t for t in files.values())
    assert not any("s3cretX9" in t for t in files.values())


def test_a_value_equal_to_a_secret_let_is_blanked(tmp_path):
    source = "%let api_token = zq81vv;\n" + PROGRAM
    text = AGREES.replace("R1", "zq81vv") + "SYMBOLGEN: Macro variable X\n"
    files = build(tmp_path, text=text, source=source, report=True)
    assert "log-differs" in files["report.md"]
    assert not any("zq81vv" in t for t in files.values())


LATE = """\
%macro late(r);
proc sql;
create table work.late_&r as select trip_id from ods.trip
where route_id = "&r";
quit;
%mend;
%late(R1)
%late(R2)
"""
LATE_LOG = """\
MPRINT(LATE):   proc sql;
MPRINT(LATE):   create table work.late_R1 as select trip_id from ods.trip \
where route_id = "R1";
MPRINT(LATE):   quit;
"""


def test_a_call_the_run_never_made_is_flagged():
    found = {f for f in flags(run(LATE_LOG, LATE)) if f.code == "log-differs"}
    assert len(found) == 1
    assert "late_R2" in found.pop().message


NO_STEP = """\
%macro m;
proc sql;
create table work.late as select 1 as x from ods.trip;
quit;
%mend;
%if 0 %then %m;
"""
NO_STEP_LOG = """\
MPRINT(M):   proc sql;
MPRINT(M):   create table work.late as select 1 as x from ods.trip;
MPRINT(M):   quit;
"""


def test_a_program_with_no_step_shows_the_difference_in_the_report(
    tmp_path,
):
    files = build(tmp_path, text=NO_STEP_LOG, source=NO_STEP, report=True)
    assert "log-differs" in files["report.md"]


def test_macro_dir_and_log_dir_work_together(tmp_path):
    shared = tmp_path / "shared"
    code, logs = tmp_path / "code", tmp_path / "logs"
    for folder in (shared, code, logs):
        folder.mkdir()
    (shared / "late.sas").write_text(
        "%macro late(r);\nproc sql;\n"
        "create table work.late_&r as select trip_id from ods.trip\n"
        'where route_id = "&r";\nquit;\n%mend;\n'
    )
    (code / "a.sas").write_text("%include 'late.sas';\n%late(R1)\n")
    ran = LATE_LOG.replace('"R1"', '"R2"')
    (logs / "a.log").write_text(ran)
    args = ["--code-dir", str(code), "--output", str(tmp_path / "out")]
    args += ["--macro-dir", str(shared), "--log-dir", str(logs)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    report = (tmp_path / "out" / "report.md").read_text()
    assert "log-differs" in report and "R2" in report
