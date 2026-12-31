"""A condition that chooses a value is a source of it, in both readers."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

SET = "set src.t(keep=a b c d k l w r)"


def _into_z(tmp_path, reader, body, data_set=SET):
    head = HEADER if reader == "di" else ""
    doc, _ = _parse(tmp_path, f"{head}data mart.x; {data_set}; {body} run;\n")
    return sorted(s.split(".")[-1] for s, m in _hops(doc) if m == "MART.X.Z")


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    ("body", "sources"),
    [
        ("if a then z = b; else z = c;", "ABC"),
        ("if missing(a) then z = 'R';", "A"),
        ("if a then do; z = c; end;", "AC"),
        ("do; z = c; end;", "C"),
        ("if a then z = 1; else if b then z = 2; else z = 3;", "AB"),
        ("select (a); when ('x') z = c; otherwise z = d; end;", "ACD"),
        (
            "select; when (a='x') z = c; when (b=1) z = d; otherwise; end;",
            "ABCD",
        ),
        ("z = ifn(a, b, c);", "ABC"),
        ("z = ifc(a, b, c);", "ABC"),
        ("by k l; if first.k then z = c;", "CK"),
        ("by k l; if last.l then do; z = c; end;", "CL"),
        ("where w > 0; if r > 1; if a then delete; z = c;", "C"),
    ],
)
def test_the_sources_of_a_value_chosen_by_a_condition(
    tmp_path, reader, body, sources
):
    assert _into_z(tmp_path, reader, body) == list(sources)


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_setting_a_new_column_in_a_do_block_gives_no_hop_to_itself(
    tmp_path, reader
):
    body = "if a then do; z = c; end;"
    assert "Z" not in _into_z(tmp_path, reader, body)


def test_the_key_of_a_look_up_is_no_source(tmp_path):
    body = (
        "declare hash h(dataset: 'src.u'); h.defineKey('a'); "
        "h.defineData('b'); h.defineDone(); "
        "rc = h.find(key: a); if rc ne 0 then z = 'none';"
    )
    assert _into_z(tmp_path, "di", body, "set src.t") == []


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "body",
    [
        "if a then delete; else z = c;",
        "if a then do; delete; end; else z = c;",
        "select; when (a='') z = c; otherwise delete; end;",
        "select; when (a='') delete; otherwise z = c; end;",
    ],
)
def test_a_condition_that_only_drops_rows_chooses_no_value(
    tmp_path, reader, body
):
    assert _into_z(tmp_path, reader, body) == ["C"]


PICK = "if a then do; z = c; output; end;"


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "body",
    [
        PICK,
        f"do i = 1 to 2; {PICK} end;",
        f"if b then do; {PICK} end;",
        "if a then do; y = d; z = c; output; end; v = 1;",
        "if a then k = 1; else do; z = c; output; end;",
    ],
)
def test_a_condition_around_the_only_output_is_no_source(
    tmp_path, reader, body
):
    assert _into_z(tmp_path, reader, body) == ["C"]


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    ("body", "sources"),
    [
        (f"{PICK} output;", "AC"),
        (f"output; {PICK}", "AC"),
        (
            "if a then do; z = c; output; end; else do; z = d; output; end;",
            "ACD",
        ),
        (f"retain z; {PICK}", "AC"),
        ("if a then do; z + c; output; end;", "AC"),
        (f"retain y; {PICK} y = z;", "AC"),
        (f"{PICK} y = lag(z);", "AC"),
        (f"do i = 1 to 2; y = z; {PICK} end;", "AC"),
        (
            "do i = 1 to 2; if a then do; z = sum(z, c); output; end; end;",
            "AC",
        ),
        (
            "do i = 1 to 2; if a then do; if b then z = c; output; end; end;",
            "ABC",
        ),
        ("if a then do; z = c; output; return; end; z = d;", "AC"),
    ],
)
def test_a_condition_that_still_chooses_the_value_of_a_written_row(
    tmp_path, reader, body, sources
):
    assert _into_z(tmp_path, reader, body) == list(sources)


# the other reader draws nothing for a value set after the OUTPUT
def test_a_value_left_by_an_earlier_turn_keeps_the_condition(tmp_path):
    body = "do i = 1 to 2; if a then do; output; z = c; end; end;"
    assert _into_z(tmp_path, "hand", body) == ["A", "C"]


@pytest.mark.parametrize("keep", [" keep b z;", ""])
def test_the_only_output_with_unlisted_columns_shows_no_condition(
    tmp_path, keep
):
    body = PICK + keep
    assert _into_z(tmp_path, "hand", body, "set raw.crew;") == ["C"]


@pytest.mark.parametrize("names", ["_numeric_", "_ALL_", "z:"])
def test_a_list_that_may_keep_a_value_keeps_the_condition(tmp_path, names):
    body = f"if a then do; z = sum(z, c); output; end; retain {names}; keep z;"
    sources = _into_z(tmp_path, "hand", body, "set raw.crew;")
    assert {"A", "C"} <= set(sources)


def _blocks(first="z = c;", second="z = d;", to=("", "")):
    return (
        f"if a then do; {first} output {to[0]}; end; "
        f"if b then do; {second} output {to[1]}; end;"
    )


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "body",
    [
        _blocks(),
        _blocks("y = 1; z = c;", "y = 2; z = d;"),
        _blocks(to=("mart.x", "mart.x")),
    ],
)
def test_a_condition_around_each_output_is_no_source(tmp_path, reader, body):
    assert _into_z(tmp_path, reader, body) == ["C", "D"]


# the other reader does not follow this macro
def test_blocks_a_macro_loop_writes(tmp_path):
    body = (
        "%macro m; %do i = 1 %to 2; %if &i = 1 %then %do; "
        "if a then do; z = c; output; end; %end; %else %do; "
        "if b then do; z = d; output; end; %end; %end; %mend; %m;"
    )
    assert _into_z(tmp_path, "hand", body) == ["C", "D"]


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_blocks_that_write_different_tables(tmp_path, reader):
    head = HEADER if reader == "di" else ""
    body = _blocks(to=("mart.x", "mart.y"))
    sas = f"{head}data mart.x mart.y; {SET}; {body} run;\n"
    doc, _ = _parse(tmp_path, sas)
    for table, source in (("MART.X.Z", "C"), ("MART.Y.Z", "D")):
        got = [s.split(".")[-1] for s, m in _hops(doc) if m == table]
        # the di reader gives a table what every block writes
        assert source in got and set(got) <= {"C", "D"}


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    ("body", "sources"),
    [
        # one block leaves what the earlier one set
        (_blocks(second="y = d;"), "AC"),
        (_blocks(second="if d then z = d;"), "ABCD"),
        (f"{_blocks()} output;", "ABCD"),
        (f"output; {_blocks()}", "ABCD"),
        (
            "if a then do; z = c; output; end; "
            "else do; z = d; output; end; "
            "if b then do; z = d; output; end;",
            "ABCD",
        ),
        (f"retain z; {_blocks()}", "ABCD"),
        (f"{_blocks()} y = lag(c);", "ABCD"),
        (_blocks(second="y = z; z = d;"), "ABCD"),
        (f"y = z; {_blocks()}", "ABCD"),
        (f"do i = 1 to 2; {_blocks()} end;", "ABCD"),
    ],
)
def test_blocks_that_still_choose_a_value(tmp_path, reader, body, sources):
    assert _into_z(tmp_path, reader, body) == list(sources)


BOTH = (
    "if a1 > 0 then do; pid = 1; v = v1; output; end; "
    "if a2 > 0 then do; pid = 2; v = v2; output; end; keep hh pid v;"
)


def _columns_read(tmp_path, reader, body, data_set="set base"):
    """The columns of WORK.BASE, a copy of L.VISITS, and those the
    columns of WORK.FAM come from."""
    head = HEADER if reader == "di" else ""
    sas = (
        f'{head}libname l "x"; data base; set l.visits; run;\n'
        f"data fam; {data_set}; {body} run;\n"
    )
    doc, _ = _parse(tmp_path, sas)
    hops = [(s.split("."), m.split(".")) for s, m in _hops(doc)]
    base = {
        t["id"]
        for t in doc["tables"]
        if (t["libref"], t["name"]) == ("WORK", "BASE")
    }
    copied = {
        c["name"].lower() for c in doc["columns"] if c["table_id"] in base
    }
    used = {s[-1].lower() for s, m in hops if m[:2] == ["WORK", "FAM"]}
    return copied, used


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_a_copy_carries_what_only_chooses_rows(tmp_path, reader):
    copied, used = _columns_read(tmp_path, reader, BOTH)
    assert copied == {"hh", "v1", "v2", "a1", "a2"}
    assert used == {"hh", "v1", "v2"}


def test_a_copy_carries_the_condition_of_a_single_block(tmp_path):
    body = "if a then do; z = c; output; end; keep z;"
    assert _columns_read(tmp_path, "hand", body) == ({"a", "c"}, {"c"})


@pytest.mark.parametrize(
    ("condition", "data_set"),
    [
        ("made", "set base"),
        ("flag", "set base(in=flag)"),
        ("flag", "set base end=flag"),
        ("_n_ = 1", "set base"),
        ("old > 0", "set base(rename=(old=new))"),
        ("a1 > 0", "set base(drop=a1)"),
        ("a1 > 0", "set base other"),
        ("flags(1) = 'zz'", "array flags{2} f1-f2; set base"),
        ("x = '01jan2020'd", "x = 1; set base"),
    ],
)
@pytest.mark.parametrize("reader", ["di", "hand"])
def test_a_condition_name_that_is_no_input_column(
    tmp_path, reader, condition, data_set
):
    body = f"made = 1; if {condition} then do; z = c; output; end; keep z;"
    copied, _ = _columns_read(tmp_path, reader, body, data_set)
    # f1 and f2 are what the array names
    assert copied <= {"c", "f1", "f2"}


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_a_renamed_input_column_is_carried_by_its_old_name(tmp_path, reader):
    body = "if new > 0 then do; z = c; output; end; keep z;"
    data_set = "set base(rename=(old=new))"
    copied, _ = _columns_read(tmp_path, reader, body, data_set)
    assert copied == {"c", "old"}


@pytest.mark.parametrize(
    ("condition", "names"),
    [
        ("sum(of x1-x3) > 0", {"x1", "x2", "x3"}),
        ("a and sum(of q:) > 0", set()),
        ("n(of a b) > 1", {"a", "b"}),
        ("a in ('u' 'v') and put(b, $f8.) = 'w'", {"a", "b"}),
    ],
)
def test_a_copy_carries_the_variables_of_a_condition_only(
    tmp_path, condition, names
):
    body = f"if {condition} then do; z = c; output; end; keep z;"
    copied, _ = _columns_read(tmp_path, "hand", body)
    assert copied - {"a"} == (names | {"c"}) - {"a"}


@pytest.mark.parametrize(
    "first", ["file 'x'; put q;", "if q then goto skip; skip: ;"]
)
def test_a_copy_carries_the_conditions_of_a_step_only_traced(tmp_path, first):
    copied, used = _columns_read(tmp_path, "hand", f"{first} {BOTH}")
    assert {"hh", "v1", "v2", "a1", "a2"} <= copied
    assert used == {"hh", "v1", "v2"}
