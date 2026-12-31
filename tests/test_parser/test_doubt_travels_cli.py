"""A doubtful macro value is recorded where it is filled in, so the Gap
stands beside its hops in every reading and layout; and no code is dropped
with nothing said."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)
from tests.test_parser.test_two_readers_cli import _marked

SETUP = "%setup(x);\n"


def _read(tmp_path, reader, before, code):
    if reader == "marked":
        return _marked(tmp_path, before, code)[0]
    head = HEADER if reader == "di" else ""
    return _parse(tmp_path, f"{before}{head}{code}\n")[0]


def _layout(code, layout):
    return code.replace("; ", ";\n") if layout == "lines" else code


def _gapped(doc, by="setup"):
    """Target columns with a Gap whose text holds `by`."""
    ids = {c["id"]: c for c in doc["columns"]}
    tables = {t["id"]: t["name"] for t in doc["tables"]}
    return {
        f"{tables[ids[ref]['table_id']]}.{ids[ref]['name']}".upper()
        for g in doc["gaps"]
        if by in g["context"]
        for ref in [g["column_id"]]
        if ref in ids
    }


def _targets(doc):
    return {hop[1].removeprefix("MART.") for hop in _hops(doc)}


# each: the %lets, the code, the columns that must have a Gap
CASES = {
    "one line macro": (
        "%let c=a;\n",
        "%macro g; data mart.out; set src.one; z=&c; keep z; run; %mend; %g;",
        {"OUT.Z"},
    ),
    "one line macro with %do": (
        "%let c=a;\n",
        "%macro g; data mart.out; set src.one; %do i=1 %to 1; z=&c; %end; "
        "keep z; run; %mend; %g;",
        {"OUT.Z"},
    ),
    "one line macro table": (
        "%let t=one;\n",
        "%macro g; data mart.out; set src.&t(keep=a); run; %mend; %g;",
        {"OUT.A"},
    ),
    "libref in sql": (
        "%let l=src;\n",
        "proc sql; create table mart.out as select a from &l..one; quit;",
        {"OUT.A"},
    ),
    "libref in set": (
        "%let l=src;\n",
        "data mart.out; set &l..one(keep=a b); run;",
        {"OUT.A", "OUT.B"},
    ),
    "output table": (
        "%let o=out;\n",
        "data mart.&o; set src.one(keep=a); run;",
        {"OUT.A"},
    ),
    "new name": (
        "%let n=z;\n",
        "data mart.out; set src.one(keep=a); &n=a; keep &n; run;",
        {"OUT.Z"},
    ),
    "rename": (
        "%let n=z;\n",
        "data mart.out; set src.one(keep=a rename=(a=&n)); run;",
        {"OUT.Z"},
    ),
    "macro parameter": (
        "%let c=a;\n",
        "%macro g(x); data mart.out; set src.one; z=&x; keep z; run; "
        "%mend; %g(&c);",
        {"OUT.Z"},
    ),
    "macro table parameter": (
        "%let t=one;\n",
        "%macro g(ds); data mart.out; set src.&ds(keep=a); run; %mend; "
        "%g(&t);",
        {"OUT.A"},
    ),
    "a column made from a doubted one": (
        "%let c=a;\n",
        "data mart.out; set src.one; z=&c; y=z; keep y z; run;",
        {"OUT.Y", "OUT.Z"},
    ),
}


@pytest.mark.parametrize("layout", ["lines", "line"])
@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize("case", CASES)
def test_a_doubted_value_leaves_a_gap(tmp_path, case, reader, layout):
    lets, code, gapped = CASES[case]
    doc = _read(tmp_path, reader, lets + SETUP, _layout(code, layout))
    if reader == "di":
        # The DI reader may draw no hop, and words its Gaps its own way.
        # A table it takes for a temporary one has its Gap on that table.
        names = {name.split(".")[1] for name in _gapped(doc, "")}
        assert {t.split(".")[1] for t in gapped & _targets(doc)} <= names
        assert "%setup" in str(doc["flags"])
    else:
        assert gapped <= _targets(doc)
        assert gapped <= _gapped(doc)


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize(
    "code",
    [
        "data mart.out; set src.one; where &v > 1; keep b; run;",
        "data mart.out; set src.one(where=(&v > 1) keep=a b); run;",
        "data mart.out; set src.one; if &v > 1; keep b; run;",
        "data mart.out; set src.one(keep=a b); if b=&v then delete; run;",
        "data mart.out; set src.one(keep=a b); if a>1 then put 'x'; "
        "else if b=&v then output; run;",
        'data mart.out(label="Run &v"); set src.one(keep=b); '
        'label b="Sales &v"; format b &v..; put "&v"; run;',
        "proc sort data=src.one(keep=a b) out=mart.out; by &v; run;",
        "proc sql; create table mart.out as select b from src.one "
        "where &v = 1; quit;",
        "proc sql; create table mart.out as select o.b from src.one o "
        "left join src.two t on o.&v = t.k where t.k > 0 order by 1; quit;",
    ],
)
def test_a_doubted_filter_leaves_a_flag_and_no_gap(tmp_path, reader, code):
    """It chooses rows; where each value comes from stays the same."""
    doc = _read(tmp_path, reader, "%let v=a;\n" + SETUP, code)
    assert "OUT.B" in _targets(doc)
    assert "OUT.B" not in _gapped(doc, "" if reader == "di" else "setup")
    assert "%setup" in str(doc["flags"])


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize(
    "code",
    [
        "data mart.out; set src.one; if b=&v then do; x=a; end; "
        "else do; x=c; end; keep x; run;",
        "data mart.out; set src.one; select (&v); when (1) x=a; "
        "otherwise x=c; end; keep x; run;",
        "data mart.out; set src.one; select; when (b=&v) do; x=a; end; "
        "otherwise x=c; end; keep x; run;",
        "data mart.out; set src.one(keep=a b on); x=on+&v; keep x; run;",
        "data mart.out; set src.one(keep=a b on); if on=&v then x=a; "
        "keep x; run;",
    ],
)
def test_a_doubt_that_chooses_the_value_leaves_a_gap(tmp_path, reader, code):
    doc = _read(tmp_path, reader, "%let v=b;\n" + SETUP, code)
    assert "OUT.X" in _targets(doc)
    assert "OUT.X" in _gapped(doc, "" if reader == "di" else "setup")


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
def test_a_doubt_stays_in_its_own_query(tmp_path, reader):
    code = (
        "proc sql; create table mart.one as select a from src.&v; "
        "create table mart.two as select b from src.two; quit;"
    )
    doc = _read(tmp_path, reader, "%let v=one;\n" + SETUP, code)
    assert _targets(doc) == {"ONE.A", "TWO.B"}
    gapped = _gapped(doc, "" if reader == "di" else "setup")
    assert "ONE.A" in gapped
    assert "TWO.B" not in gapped


@pytest.mark.parametrize("reader", ["user", "marked"])
@pytest.mark.parametrize(
    "code",
    [
        "data mart.out; set src.one(where=(b > 1) keep=&v); run;",
        "proc sql; create table mart.out as select b from src.two "
        "where b > 1 union select b from src.&v; quit;",
    ],
)
def test_a_doubt_after_a_filter_still_leaves_a_gap(tmp_path, reader, code):
    doc = _read(tmp_path, reader, "%let v=b;\n" + SETUP, code)
    assert "OUT.B" in _gapped(doc)


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize(
    "code",
    [
        "data mart.out; set src.one(keep=a); z=&v; y=cats(a,'q'); run;",
        "proc sql; create table mart.out as select &v as z, a as y "
        "from src.one; quit;",
    ],
)
def test_only_the_item_that_used_it_has_the_gap(tmp_path, reader, code):
    doc = _read(tmp_path, reader, "%let v=a;\n" + SETUP, code)
    assert "OUT.Y" in _targets(doc)
    by = "" if reader == "di" else "setup"
    assert "OUT.Y" not in _gapped(doc, by)
    if "OUT.Z" in _targets(doc):
        assert "OUT.Z" in _gapped(doc, by)


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
def test_a_value_used_outside_the_steps_leaves_no_gap(tmp_path, reader):
    code = "%put &v; data mart.out; set src.one(keep=a); run;"
    doc = _read(tmp_path, reader, "%let v=a;\n" + SETUP, code)
    assert "OUT.A" in _targets(doc)
    assert "OUT.A" not in _gapped(doc, "" if reader == "di" else "setup")


@pytest.mark.parametrize("layout", ["lines", "line"])
@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize(
    "code,named",
    [
        (
            "proc sql; create table mart.&t as select a from src.one; quit;",
            "&t",
        ),
        (
            "proc sql; insert into mart.&t select a from src.one; quit;",
            "&t",
        ),
        ("data mart.&t; set src.one(keep=a); run;", "&t"),
        ("%macro lost; data mart.lost; set src.one(keep=a); run;", "lost"),
    ],
)
def test_code_that_is_not_traced_is_named(
    tmp_path, reader, layout, code, named
):
    doc = _read(tmp_path, reader, "", _layout(code, layout))
    said = [f["context"] for f in doc["flags"]]
    said += [g["context"] for g in doc["gaps"]]
    assert [s for s in said if named in s.lower()], said


@pytest.mark.parametrize("reader", ["user", "marked"])
@pytest.mark.parametrize(
    "code",
    [
        "%macro m; %mend; %m;",
        "libname x '/tmp/x';",
        "proc print data=mart.out; run;",
        "proc contents data=mart.out; run;",
        "run; quit;",
    ],
)
def test_a_statement_that_writes_no_table_is_not_flagged(
    tmp_path, reader, code
):
    doc = _read(
        tmp_path,
        reader,
        "",
        f"data mart.out; set src.one(keep=a); run;\n{code}",
    )
    assert not [f for f in doc["flags"] if "not traced" in f["context"]]
