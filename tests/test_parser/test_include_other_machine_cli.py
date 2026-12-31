"""`%include` of another machine's path reads the file of that name that
`--macro-dir` holds."""

from pathlib import Path

import pytest

from tests.test_parser.test_macro_known_values_cli import _hops, _parse

_MOD = "data out.tgt; set out.src; y = val; keep y; run;\n"
_HOP = ("OUT.SRC.VAL", "OUT.TGT.Y")


@pytest.mark.parametrize(
    "written",
    [
        r"C:\jobs\mod.sas",
        r"C:\Jobs\MOD.SAS",
        "/srv/jobs/mod.sas",
        r"\\server\share\mod.sas",
    ],
)
def test_the_file_of_that_name_is_read(tmp_path, written):
    job = f'%include "{written}";\n'
    doc, _ = _parse(tmp_path, job, files={"macros/mod.sas": _MOD})
    assert _HOP in _hops(doc)


def _folders(tmp_path, *names):
    for name in names:
        path = tmp_path / "macros" / name / "mod.sas"
        path.parent.mkdir(parents=True)
        path.write_text(_MOD.replace("val", name.rsplit("/")[-1]))


def test_the_folders_of_the_path_settle_which_file(tmp_path):
    _folders(tmp_path, "old", "live/etl")
    doc, _ = _parse(tmp_path, '%include "D:\\prod\\etl\\mod.sas";\n')
    assert _hops(doc) == {("OUT.SRC.ETL", "OUT.TGT.Y")}


def test_two_files_that_fit_alike_are_told_and_not_read(tmp_path):
    _folders(tmp_path, "one", "two")
    doc, _ = _parse(tmp_path, '%include "C:\\jobs\\mod.sas";\n')
    assert not _hops(doc)
    assert any("2 files of that name" in f["context"] for f in doc["flags"])


def test_a_relative_path_is_not_matched_by_name(tmp_path):
    doc, _ = _parse(
        tmp_path,
        '%include "jobs/mod.sas";\n',
        files={"macros/mod.sas": _MOD},
    )
    assert not _hops(doc)


_PAY = "%macro pay; data work.b; set work.a; pay = {} * 2; run; %mend;\n"
_LATER = "data out.final; set work.b(keep=pay); run;\n"


def _candidates(
    tmp_path: Path, names: tuple[str, ...], columns: tuple[str, ...]
) -> None:
    """Writes `%pay` into macro-folder files.

    Args:
        tmp_path: The test's folder.
        names: The files, from `macros`.
        columns: The column each file's `%pay` reads.

    Returns:
        None.
    """
    for name, column in zip(names, columns):
        path = tmp_path / "macros" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_PAY.format(column))


def _from_either(doc: dict) -> set[tuple[str, str]]:
    """The hops from the table `%pay` reads.

    Args:
        doc: The provenance.

    Returns:
        Each as (source, target).
    """
    return {h for h in _hops(doc) if h[0].startswith("WORK.A.")}


@pytest.mark.parametrize(
    "names, job",
    [
        (
            ("one/init.sas", "two/init.sas"),
            '%include "&folder.init.sas";\n%pay;\n',
        ),
        (
            ("one.sas", "two.sas"),
            "%macro load;\n"
            '%if &env = 1 %then %include "one.sas";\n'
            '%else %include "two.sas";\n'
            "%pay;\n%mend;\n%load;\n",
        ),
        (
            ("one.sas", "two.sas"),
            '%if &env = 1 %then %do; %include "one.sas"; %end;\n'
            '%else %do; %include "two.sas"; %end;\n'
            "%pay;\n",
        ),
    ],
)
def test_candidates_that_differ_on_a_macro_give_it_no_hop(
    tmp_path, names, job
):
    _candidates(tmp_path, names, ("base", "bonus"))
    doc, _ = _parse(tmp_path, job + _LATER)
    assert not _from_either(doc)
    assert "WORK.B" in _not_read(doc)


def _not_read(doc: dict) -> set[str]:
    """The tables a Gap for an unread `%include` is on.

    Args:
        doc: The provenance.

    Returns:
        Their names, as `LIBREF.NAME`.
    """
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    return {
        tables[g["table_id"]]
        for g in doc["gaps"]
        if g["reason"] == "step_not_read" and "%include" in g["context"]
    }


def test_each_table_a_disputed_macro_would_write_has_a_gap(tmp_path):
    _candidates(tmp_path, ("one/init.sas", "two/init.sas"), ("base",) * 2)
    two = tmp_path / "macros" / "two" / "init.sas"
    two.write_text(two.read_text().replace("data work.b", "data mart.c"))
    doc, _ = _parse(tmp_path, '%include "&folder.init.sas";\n%pay;\n')
    assert not _hops(doc)
    assert _not_read(doc) == {"WORK.B", "MART.C"}


def test_one_candidate_that_is_read_keeps_its_hops(tmp_path):
    _candidates(tmp_path, ("init.sas",), ("base",))
    doc, _ = _parse(tmp_path, '%include "&folder.init.sas";\n%pay;\n')
    assert ("WORK.A.BASE", "WORK.B.PAY") in _hops(doc)


def test_candidates_that_agree_on_a_macro_keep_its_hops(tmp_path):
    _candidates(tmp_path, ("one/init.sas", "two/init.sas"), ("base",) * 2)
    doc, _ = _parse(tmp_path, '%include "&folder.init.sas";\n%pay;\n')
    assert ("WORK.A.BASE", "WORK.B.PAY") in _hops(doc)


@pytest.mark.parametrize(
    "names", [("one.sas", "two.sas"), ("a/pay.sas", "b/pay.sas")]
)
def test_folder_files_no_order_ranks_give_the_macro_no_hop(tmp_path, names):
    _candidates(tmp_path, names, ("base", "bonus"))
    doc, _ = _parse(tmp_path, "%pay;\n" + _LATER)
    assert not _from_either(doc)
    assert any("define it differently" in g["context"] for g in doc["gaps"])


def test_a_clashing_macro_leaves_a_gap_on_each_table_it_would_write(tmp_path):
    _candidates(tmp_path, ("one.sas", "two.sas"), ("base",) * 2)
    two = tmp_path / "macros" / "two.sas"
    two.write_text(two.read_text().replace("data work.b", "data mart.c"))
    doc, _ = _parse(tmp_path, "%pay;\n")
    assert not _hops(doc)
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    assert {
        tables[g["table_id"]]
        for g in doc["gaps"]
        if "define it differently" in g["context"]
    } == {"WORK.B", "MART.C"}


@pytest.mark.parametrize(
    "names, columns",
    [
        (("one.sas", "two.sas"), ("base", "base")),
        # the autocall member of the macro's own name is the one SAS runs
        (("a.sas", "pay.sas"), ("bonus", "base")),
    ],
)
def test_folder_files_that_settle_the_macro_keep_its_hops(
    tmp_path, names, columns
):
    _candidates(tmp_path, names, columns)
    doc, _ = _parse(tmp_path, "%pay;\n" + _LATER)
    hops = _from_either(doc)
    assert ("WORK.A.BASE", "OUT.FINAL.PAY") in hops
    assert "WORK.A.BONUS" not in {source for source, _ in hops}
    assert not any("differently" in g["context"] for g in doc["gaps"])


@pytest.mark.parametrize(
    "other, member",
    [
        ("a/other.sas", "b/pay.sas"),
        ("a/other.sas", "a/sub/pay.sas"),
        ("a/pay.sas", "b/pay.sas"),
    ],
)
def test_the_file_of_the_macros_name_beats_another_files_definition(
    tmp_path, other, member
):
    # for two files of the name, the first folder's is the one SAS runs
    first, second = (
        ("base", "bonus") if other == "a/pay.sas" else ("bonus", "base")
    )
    _candidates(tmp_path, (other, member), (first, second))
    for folder in "ab":
        (tmp_path / "macros" / folder).mkdir(exist_ok=True)
    folders = ("macros/a", "macros/b")
    doc, _ = _parse(tmp_path, "%pay;\n" + _LATER, macro_dirs=folders)
    assert {source for source, _ in _from_either(doc)} == {"WORK.A.BASE"}


def test_a_file_of_the_macros_name_that_lacks_it_gives_no_hop(tmp_path):
    _candidates(tmp_path, ("other.sas",), ("base",))
    (tmp_path / "macros" / "pay.sas").write_text("%macro old; %mend;\n")
    doc, _ = _parse(tmp_path, "%pay;\n" + _LATER)
    assert not _from_either(doc)
    assert any("does not define %pay" in f["context"] for f in doc["flags"])


_BY_NAME = '%include "&folder.init.sas";\n'
_EITHER = '%if &env = 1 %then %include "one.sas";\n%else %include "two.sas";\n'
_IN_MACRO = f"%macro load;\n{_EITHER}%mend;\n%load;\n"


def _gapped(doc: dict) -> set[str]:
    """The tables a `step_not_read` Gap is on.

    Args:
        doc: The provenance.

    Returns:
        Their names, as `LIBREF.NAME`.
    """
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    return {
        tables[g["table_id"]]
        for g in doc["gaps"]
        if g["reason"] == "step_not_read"
    }


@pytest.mark.parametrize(
    "names, job",
    [
        (("a/init.sas", "b/init.sas"), _BY_NAME),
        (("one.sas", "two.sas"), _EITHER),
        (("one.sas", "two.sas"), _IN_MACRO),
    ],
)
@pytest.mark.parametrize("own, agrees", [("bonus", False), ("base", True)])
def test_the_autocall_file_is_one_more_candidate(
    tmp_path, names, job, own, agrees
):
    _candidates(tmp_path, (*names, "pay.sas"), ("base", "base", own))
    doc, _ = _parse(tmp_path, job + "%pay;\n" + _LATER)
    sources = {source for source, _ in _from_either(doc)}
    assert sources == ({"WORK.A.BASE"} if agrees else set())
    assert agrees or "WORK.B" in _gapped(doc)


_TAKES = "%macro pay(o); data &o; set work.a; pay = {}; run; %mend;\n"


@pytest.mark.parametrize(
    "names, job",
    [
        (("a/init.sas", "b/init.sas"), _BY_NAME),
        (("one.sas", "two.sas"), _EITHER),
        (("one.sas", "two.sas"), ""),
    ],
)
def test_a_disputed_macro_has_a_gap_on_the_table_passed_to_it(
    tmp_path, names, job
):
    for name, column in zip(names, ("base", "bonus")):
        path = tmp_path / "macros" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_TAKES.format(column))
    doc, _ = _parse(tmp_path, job + "%pay(mart.b);\n%pay(o=mart.c);\n")
    assert not _hops(doc)
    assert {"MART.B", "MART.C"} <= _gapped(doc)


@pytest.mark.parametrize("folders", [("",), ("first", "second")])
def test_a_definition_outside_the_macros_own_file_leaves_a_gap(
    tmp_path, folders
):
    util, own = folders[0], folders[-1]
    (tmp_path / "macros" / util).mkdir(parents=True, exist_ok=True)
    (tmp_path / "macros" / own).mkdir(exist_ok=True)
    (tmp_path / "macros" / util / "util.sas").write_text(_TAKES.format("x"))
    (tmp_path / "macros" / own / "pay.sas").write_text("%macro old; %mend;\n")
    macro_dirs = tuple(f"macros/{name}" for name in folders)
    doc, _ = _parse(tmp_path, "%pay(mart.b);\n", macro_dirs=macro_dirs)
    assert not _hops(doc)
    assert "MART.B" in _gapped(doc)


def test_the_last_definition_in_a_file_is_the_one_compared(tmp_path):
    _candidates(tmp_path, ("one.sas", "two.sas"), ("base",) * 2)
    two = tmp_path / "macros" / "two.sas"
    two.write_text(two.read_text() + _PAY.format("bonus"))
    doc, _ = _parse(tmp_path, "%pay;\n" + _LATER)
    assert not _from_either(doc)
    assert "WORK.B" in _gapped(doc)


@pytest.mark.parametrize(
    "body, job",
    [
        ("%inner(&o);", "%pay(mart.b);\n"),
        ("%let t=mart.&o; data &t; set work.a; {}; run;", "%pay(b);\n"),
        ("data &lib..&o; set work.a; {}; run;", "%let lib=mart;\n%pay(b);\n"),
        (
            "data &o; set work.a; {}; run;",
            "%do_all;\n",
        ),
        ("data &o; set work.a; {}; run;", "%w(mart.b); %w(mart.c);\n"),
    ],
)
@pytest.mark.parametrize("include", [False, True])
def test_a_disputed_macro_has_a_gap_on_each_table_it_would_write(
    tmp_path, body, job, include
):
    names = ("one.sas", "two.sas")
    for name, column in zip(names, ("base=1", "bonus=1")):
        path = tmp_path / "macros" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = body.replace("{}", column)
        if "{}" not in body:
            text += f" %let x_{column};"
        path.write_text(f"%macro pay(o); {text} %mend;\n")
    wanted = {"MART.B"}
    if job == "%do_all;\n":
        job = (
            "%macro do_all; %do i=1 %to 2; %pay(mart.b&i); %end; %mend;\n"
            "%do_all;\n"
        )
        wanted = {"MART.B1", "MART.B2"}
    if "%w(" in job:
        job = "%macro w(t); %pay(&t); %mend;\n" + job
        wanted = {"MART.B", "MART.C"}
    if include:
        job = _EITHER + job
    doc, _ = _parse(tmp_path, job)
    assert not _hops(doc)
    assert wanted <= _gapped(doc)
