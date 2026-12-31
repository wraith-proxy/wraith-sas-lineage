"""An `%include` whose path this machine does not have is read by its file
name, and each hop of the job says so."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main as parse_main
from tests.test_parser.test_macro_known_values_cli import _hops, _parse

_PAY = "pay = base * 2;\n"
_HOP = ("WORK.A.BASE", "WORK.B.PAY")
_STEP = 'data work.b;\n  set work.a;\n  %include "{}";\nrun;\n'
_KNOWN = (
    "%let folder = \\\\server\\share\\setup\\;\n"
    "%let init = &folder.init.sas;\n"
)


def _by_name(doc):
    return {f["ref_id"] for f in doc["flags"] if f["reason"] == _REASON}


_REASON = "include_by_name"


def _edges(doc):
    return {f"edge:{h['hop_id']}" for h in doc["lineage_chain"]}


@pytest.mark.parametrize(
    "code",
    [
        _KNOWN + _STEP.format("&init"),
        _STEP.format("&folder.init.sas"),
        _STEP.format("&drive.\\setup\\INIT.sas"),
    ],
)
def test_it_is_read_and_each_hop_is_flagged(tmp_path, code):
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    assert _HOP in _hops(doc)
    assert _by_name(doc) == _edges(doc)
    assert not [g for g in doc["gaps"] if g["reason"] == "step_not_read"]
    assert not [n for t in doc["tables"] for n in t["name"] if n == "&"]


def test_the_calls_of_a_macro_it_defines_are_flagged(tmp_path):
    code = '%include "&folder.init.sas";\n%pay;\n'
    macro = (
        "%macro pay; data work.b; set work.a; pay = base * 2; run; %mend;\n"
    )
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": macro})
    assert _HOP in _hops(doc)
    assert _by_name(doc) == _edges(doc)


@pytest.mark.parametrize(
    "code", [_KNOWN + _STEP.format("&init"), _STEP.format("&f.init.sas")]
)
def test_two_files_of_the_name_give_a_gap_naming_both(tmp_path, code):
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {"macros/one/init.sas": _PAY, "macros/two/init.sas": _PAY}
    doc, _ = _parse(tmp_path, code, files=files)
    assert _HOP not in _hops(doc)
    assert any(
        "one/init.sas" in g["context"] and "two/init.sas" in g["context"]
        for g in doc["gaps"]
    )


def test_a_path_that_is_found_is_not_flagged(tmp_path):
    code = _STEP.format("init.sas")
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    assert _HOP in _hops(doc)
    assert not _by_name(doc)


@pytest.mark.parametrize("other", ["&other", "&folder.none.sas", "&f.sas"])
def test_another_include_still_unread_has_its_gap(tmp_path, other):
    code = _STEP.format("&folder.init.sas") + _STEP.format(other).replace(
        "work.b", "work.c"
    )
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    gaps = [g for g in doc["gaps"] if g["reason"] == "step_not_read"]
    assert [g["step_name"] for g in gaps] == ["data_1"]


def test_the_same_file_read_twice_has_no_gap(tmp_path):
    step = _STEP.format("&folder.init.sas")
    code = step + step.replace("work.b", "work.c")
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    assert not [g for g in doc["gaps"] if g["reason"] == "step_not_read"]


def test_an_unread_include_on_the_same_line_has_its_gap(tmp_path):
    code = _STEP.format('&folder.init.sas"; %include "&other')
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    assert [g for g in doc["gaps"] if g["reason"] == "step_not_read"]


@pytest.mark.parametrize(
    "path",
    [
        "&dir/&env.init.sas",
        "/setup/&env.init.sas",
        "&dir/init&env..sas",
        "&root.&sub.init.sas",
    ],
)
def test_a_name_that_holds_an_unknown_variable_is_not_guessed(tmp_path, path):
    doc, _ = _parse(
        tmp_path, _STEP.format(path), files={"macros/init.sas": _PAY}
    )
    assert _HOP not in _hops(doc)
    assert not _by_name(doc)
    assert [g for g in doc["gaps"] if g["reason"] == "step_not_read"]


_PLAIN = "data work.b;\n  set work.a;\n  pay = base;\nrun;\n"


@pytest.mark.parametrize(
    "after",
    [
        '/* %include "/x/init.sas"; */\n',
        '* %include "C:\\old\\init.sas";\n',
        'endsas;\n%include "/x/init.sas";\n',
        '%macro m;\n%if 0 %then %do;\n%include "/x/init.sas";\n%end;\n'
        "%mend;\n%m;\n",
    ],
)
def test_a_file_the_job_does_not_read_flags_nothing(tmp_path, after):
    doc, _ = _parse(
        tmp_path, _PLAIN + after, files={"macros/init.sas": "%let a=1;\n"}
    )
    assert _hops(doc)
    assert not _by_name(doc)


def test_hops_of_earlier_steps_are_not_flagged(tmp_path):
    code = _PLAIN.replace("work.b", "work.z") + _STEP.format("&f.init.sas")
    doc, _ = _parse(tmp_path, code, files={"macros/init.sas": _PAY})
    flagged = _by_name(doc)
    early = {
        f"edge:{h['hop_id']}"
        for h in doc["lineage_chain"]
        if h["step_name"] == "data_0"
    }
    assert early and flagged and not early & flagged
    assert flagged | early == _edges(doc)


@pytest.mark.parametrize(
    "include",
    ['%include "&f.init.sas";\n', "%include '/x/init.sas';\n"],
)
def test_two_files_between_steps_give_a_gap_naming_both(tmp_path, include):
    step = "data mart.q;\n  set mart.p;\n  pay = base;\nrun;\n"
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {"macros/one/init.sas": step, "macros/two/init.sas": step}
    code = include + "data mart.r;\n  set mart.q;\nrun;\n"
    doc, _ = _parse(tmp_path, code, files=files)
    assert any(
        "one/init.sas" in g["context"] and "two/init.sas" in g["context"]
        for g in doc["gaps"]
    )


def _two_setups(tmp_path, code):
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {
        "macros/one/init.sas": "%let cut = 5;\n",
        "macros/two/init.sas": "options obs=7;\n",
    }
    doc, _ = _parse(tmp_path, code, files=files)
    names = {t["id"]: t["name"] for t in doc["tables"]}
    return [
        names[g["table_id"]]
        for g in doc["gaps"]
        if "one/init.sas" in g["context"] and "two/init.sas" in g["context"]
    ]


_AFTER = _PLAIN.replace("work.b", "work.c")


@pytest.mark.parametrize(
    "include",
    [
        '%include "&f.init.sas";\n',
        "%include '/x/init.sas';\n",
        'data _null_;\n  %include "&f.init.sas";\nrun;\n',
        '%macro m;\n%include "&f.init.sas";\n%mend;\n%m;\n',
    ],
)
def test_two_files_that_write_nothing_leave_a_gap_after(tmp_path, include):
    early = _PLAIN.replace("work.b", "work.z")
    assert _two_setups(tmp_path, early + include + _AFTER) == ["C"]


def test_a_macro_written_before_the_include_has_the_gap(tmp_path):
    macro = "%macro m;\n" + _AFTER + "%mend;\n"
    code = macro + '%include "&f.init.sas";\n%m;\n'
    assert _two_setups(tmp_path, code) == ["C"]


def test_an_include_in_a_step_leaves_no_second_gap(tmp_path):
    code = _STEP.format("&f.init.sas") + _AFTER
    assert _two_setups(tmp_path, code) == ["B"]


def test_two_macro_folders_are_told_apart(tmp_path):
    (tmp_path / "job.sas").write_text(_STEP.format("&f.init.sas"))
    args = ["--code-dir", str(tmp_path)]
    for name in ("first", "second"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "init.sas").write_text(_PAY)
        args += ["--macro-dir", str(tmp_path / name)]
    out = tmp_path / "p.json"
    args += ["--output", str(out), "--report", str(tmp_path / "r.json")]
    result = CliRunner().invoke(parse_main, args)
    assert result.exit_code == 0, result.output
    said = " ".join(g["context"] for g in json.loads(out.read_text())["gaps"])
    assert "first/init.sas" in said and "second/init.sas" in said


def test_two_includes_on_a_line_tell_their_own(tmp_path):
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {"macros/one/init.sas": _PAY, "macros/two/init.sas": _PAY}
    code = _STEP.format("&f.init.sas").replace("\n", " ") + _STEP.format(
        "&other"
    ).replace("work.b", "work.c").replace("\n", " ")
    doc, _ = _parse(tmp_path, code, files=files)
    said = {g["step_name"]: g["context"] for g in doc["gaps"]}
    assert "one/init.sas" not in said["data_1"]


@pytest.mark.parametrize(
    "path", ["&folder.init.sas", "&init", "\\\\srv\\setup\\init.sas"]
)
def test_a_password_stated_in_the_file_is_never_shown(tmp_path, path):
    secret = "Zq9vTopSecret"  # pragma: allowlist secret
    stated = f"libname x oracle user=a password={secret};\n"
    code = _KNOWN + f'%include "{path}";\n'
    code += "data work.b;\n  set work.a;\n  pay = base * 2;\n"
    code += f'  note = "{secret}";\nrun;\n'
    doc, out = _parse(tmp_path, code, files={"macros/init.sas": stated})
    assert _HOP in _hops(doc)
    assert secret not in json.dumps(doc) + str(out)


_C_AND_D = _AFTER + _PLAIN.replace("work.b", "work.d")


def _set_up_gaps(tmp_path, code, files):
    doc, _ = _parse(tmp_path, code, files=files)
    return _step_gaps(doc)


def _step_gaps(doc):
    names = {t["id"]: t["name"] for t in doc["tables"]}
    return [
        (names[g["table_id"]], g["context"])
        for g in doc["gaps"]
        if g["reason"] == "step_not_read"
    ]


@pytest.mark.parametrize("inner", [1, 11, 31])
def test_a_nested_include_is_placed_by_the_outermost_one(tmp_path, inner):
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {
        "macros/one/init.sas": "%let cut = 5;\n",
        "macros/two/init.sas": "options obs=7;\n",
        "macros/outer.sas": "\n" * (inner - 1) + '%include "&f.init.sas";\n',
    }
    early = _PLAIN.replace("work.b", "work.z")
    code = early + '%include "outer.sas";\n' + _C_AND_D
    gaps = _set_up_gaps(tmp_path, code, files)
    assert sorted(table for table, _ in gaps) == ["C", "D"]


def test_a_password_in_the_path_of_an_unread_include_is_blanked(tmp_path):
    secret = "Zq9vTopSecret"  # pragma: allowlist secret
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {"macros/one/init.sas": "", "macros/two/init.sas": ""}
    code = f"libname q oracle user=u password='{secret}';\n"
    code += f"%include '/x/{secret}/init.sas';\n" + _PLAIN
    doc, _ = _parse(tmp_path, code, files=files)
    assert [g for g in doc["gaps"] if g["reason"] == "step_not_read"]
    assert secret not in json.dumps(doc)


@pytest.mark.parametrize(
    "include",
    [
        "%include '/x/nothere.sas';\n",
        '%macro m;\n%include "/x/nothere.sas";\n%mend;\n%m;\n',
        '%include "outer.sas";\n',
    ],
)
def test_a_file_found_nowhere_leaves_a_gap_after(tmp_path, include):
    files = {"macros/outer.sas": "\n" * 20 + "%include 'nothere.sas';\n"}
    early = _PLAIN.replace("work.b", "work.z")
    gaps = _set_up_gaps(tmp_path, early + include + _C_AND_D, files)
    assert sorted(table for table, _ in gaps) == ["C", "D"]
    assert all("nothere.sas" in why for _, why in gaps)


def test_a_file_found_nowhere_in_a_step_leaves_no_second_gap(tmp_path):
    code = _STEP.format("nothere.sas") + _AFTER
    assert [t for t, _ in _set_up_gaps(tmp_path, code, {})] == ["B"]


def test_a_file_that_is_never_read_owes_no_gap(tmp_path):
    code = "/* %include 'nothere.sas'; */\n" + _PLAIN
    code += "endsas;\n%include 'nothere.sas';\n"
    assert not _set_up_gaps(tmp_path, code, {})


def test_a_macro_written_before_a_by_name_include_is_flagged(tmp_path):
    macro = "%macro pay;\n" + _PLAIN + "%mend;\n"
    code = macro + '%include "&folder.init.sas";\n%pay;\n'
    doc, _ = _parse(
        tmp_path, code, files={"macros/init.sas": "%let cut = 5;\n"}
    )
    assert _hops(doc)
    assert _by_name(doc) == _edges(doc)


def test_a_table_one_candidate_writes_leaves_the_later_gaps(tmp_path):
    for name in ("one", "two"):
        (tmp_path / "macros" / name).mkdir(parents=True)
    files = {
        "macros/one/init.sas": "data work.x;\n  y = 1;\nrun;\n",
        "macros/two/init.sas": "%let cut = 5;\n",
    }
    code = '%include "&f.init.sas";\n' + _AFTER
    gaps = _set_up_gaps(tmp_path, code, files)
    assert sorted(table for table, _ in gaps) == ["C", "X"]


def test_the_same_unread_include_twice_has_one_gap_a_table(tmp_path):
    include = '%include "&f.init.sas";\n'
    assert _two_setups(tmp_path, include + include + _AFTER) == ["C"]


def test_a_file_outside_the_folders_leaves_a_gap_after(tmp_path):
    outside = tmp_path / "outside.sas"
    outside.write_text("%let cut = 5;\n")
    (tmp_path / "code").mkdir()
    code = f"%include '{outside}';\n" + _AFTER
    gaps = _set_up_gaps(tmp_path / "code", code, {})
    assert [t for t, _ in gaps] == ["C"]


_NOWHERE = '%include "/x/nothere.sas";'
_UNSURE = "%if &sysparm = 1 %then "


def _in_macro(body):
    return f"%macro m;\n{body}\n{_PLAIN}%mend;\n%m;\n"


@pytest.mark.parametrize(
    "code",
    [
        f"{_UNSURE}%do; {_NOWHERE} %end;\n" + _PLAIN,
        _in_macro(f"{_UNSURE}%do; {_NOWHERE} %end;"),
        _in_macro(_UNSURE + _NOWHERE),
        _in_macro(f"{_UNSURE}%put a;\n%else {_NOWHERE}"),
        _in_macro(f"%do i = 1 %to &sysparm; {_NOWHERE} %end;"),
        _in_macro(f"{_UNSURE}%do; %if 1 %then {_NOWHERE} %end;"),
    ],
)
def test_one_under_an_unsure_condition_leaves_a_gap_after(tmp_path, code):
    doc, _ = _parse(tmp_path, code)
    assert ("WORK.A.BASE", "WORK.B.PAY") in _hops(doc)
    gaps = _step_gaps(doc)
    assert [table for table, _ in gaps] == ["B"]
    assert "nothere.sas" in gaps[0][1]


def test_one_outside_the_folders_under_an_unsure_condition(tmp_path):
    outside = tmp_path / "outside.sas"
    outside.write_text("%let cut = 5;\n")
    (tmp_path / "code").mkdir()
    code = _in_macro(f"{_UNSURE}%include '{outside}';")
    gaps = _set_up_gaps(tmp_path / "code", code, {})
    assert [t for t, _ in gaps] == ["B"]


def test_two_candidates_under_an_unsure_condition(tmp_path):
    include = f'{_UNSURE}%include "&f.init.sas";'
    assert sorted(_two_setups(tmp_path, _in_macro(include) + _AFTER)) == [
        "B",
        "C",
    ]


@pytest.mark.parametrize(
    "code",
    [
        f"%if 0 %then %do; {_NOWHERE} %end;\n" + _PLAIN,
        _in_macro(f"%if 0 %then {_NOWHERE}"),
        _in_macro(f"{_UNSURE}%put {_NOWHERE[1:-1]};"),
        _in_macro(f"{_UNSURE}%do; /* {_NOWHERE} */ %end;"),
    ],
)
def test_one_that_cannot_run_owes_no_gap(tmp_path, code):
    assert not _set_up_gaps(tmp_path, code, {})


_WRITES = "data mart.q;\n  set work.k;\n  y = z;\nrun;\n"
_C = "data mart.c;\n  set work.a;\n  d = base;\nrun;\n"


@pytest.mark.parametrize(
    "code",
    [
        f'{_UNSURE}%include "setup.sas";\n',
        f'{_UNSURE}%do; %include "setup.sas"; %end;\n',
        _in_macro(f'{_UNSURE}%include "setup.sas";'),
        _in_macro(f'{_UNSURE}%include "&f.setup.sas";'),
        f'{_UNSURE}%include "outer.sas";\n',
    ],
)
def test_one_found_under_an_unsure_condition_leaves_gaps(tmp_path, code):
    files = {
        "macros/setup.sas": _WRITES,
        "macros/outer.sas": '%include "setup.sas";\n',
    }
    doc, _ = _parse(tmp_path, code + _C, files=files)
    assert not [h for h in _hops(doc) if h[1].startswith("MART.Q.")]
    gaps = _step_gaps(doc)
    assert {"C", "Q"} <= {table for table, _ in gaps}
    assert all(".sas" in said for _, said in gaps)


@pytest.mark.parametrize(
    "body",
    [
        '%let p=/x/nothere.sas; %include "&p";',
        '%include "&p";',
        f"* don't stop;\n{_NOWHERE}\n* can't;",
        f"%put it's;\n{_NOWHERE}\n%put it's;",
    ],
)
@pytest.mark.parametrize("macro", [True, False])
def test_one_hard_to_see_under_an_unsure_condition(tmp_path, body, macro):
    code = f"{_UNSURE}%do;\n{body}\n%end;\n"
    code = _in_macro(code) if macro else code + _PLAIN
    doc, _ = _parse(tmp_path, code)
    gaps = _step_gaps(doc)
    assert [table for table, _ in gaps] == ["B"]
    assert "%include" in gaps[0][1]


def test_a_commented_one_under_an_unsure_condition(tmp_path):
    code = _in_macro(f"{_UNSURE}%do; * {_NOWHERE} %end;")
    assert not _set_up_gaps(tmp_path, code, {})
