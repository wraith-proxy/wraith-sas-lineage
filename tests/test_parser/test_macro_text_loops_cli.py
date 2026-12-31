"""A macro loop over a list in a macro variable is run, and one that cannot
be run does not leave its tables out in silence."""

import pytest

from tests.test_parser.conftest import column_sources


def _tables(parsed: dict) -> set[str]:
    return {f"{t['libref']}.{t['name']}".upper() for t in parsed["tables"]}


@pytest.mark.parametrize(
    "bound",
    [
        "%sysfunc(countw(&months))",
        "%sysfunc(countw(&months, %str( )))",
        "%sysfunc(countw(&months,.))-0",
        "%eval(%sysfunc(countw(&months)) + 0)",
    ],
)
def test_a_loop_over_the_words_of_a_list_is_run(parse_jobs, bound):
    months = "jan.feb" if ",.)" in bound else "jan feb"
    code = (
        f"%let months = {months};\n"
        "%macro a;\n"
        f"  %do i = 1 %to {bound};\n"
        "    %let m = %scan(jan feb, &i);\n"
        "    data mart.y&i; set ods.trips_&m(keep=a); run;\n"
        "  %end;\n"
        "%mend; %a\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    for target, source in [("MART.Y1", "JAN"), ("MART.Y2", "FEB")]:
        assert column_sources(parsed, target, "A") == {f"ODS.TRIPS_{source}.A"}


@pytest.mark.parametrize(
    "value",
    [
        # every default delimiter counts, and `_` and `~` are none
        "%sysfunc(countw(a.b-c_d))-1",
        "%sysfunc(countw(&empty))+2",
        "%sysfunc(length(%sysfunc(scan(x.ab.c, 2))))",
        "%sysfunc(length(%sysfunc(substr(abcdef, 2, 2))))",
        "%sysfunc(length(%sysfunc(compress(a.b, .))))",
        "%sysfunc(length(%sysfunc(compress(a b))))",
        "%sysfunc(length(%sysfunc(tranwrd(a_b, _b, z))))",
        "%sysfunc(length(%sysfunc(cats(a, b))))",
        "%sysfunc(length(%sysfunc(lowcase(AB))))",
        "%sysfunc(length(%sysfunc(upcase(ab))))",
        "%sysfunc(length(%sysfunc(strip( ab ))))",
        "%sysfunc(length(%sysfunc(trim(ab))))",
    ],
)
def test_a_text_function_of_sysfunc_is_worked_out(parse_jobs, value):
    """Each value is 2."""
    code = (
        "%let empty = ;\n"
        "%macro a;\n"
        f"  %do i = 1 %to {value};\n"
        "    data mart.y&i; set ods.t&i(keep=a); run;\n"
        "  %end;\n"
        "%mend; %a\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert {"MART.Y1", "MART.Y2"} <= _tables(parsed)
    assert "MART.Y3" not in _tables(parsed)


def _gapped(parsed: dict) -> set[str]:
    tabs = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in parsed["tables"]
    }
    return {tabs[g["table_id"]] for g in parsed["gaps"]}


@pytest.mark.parametrize(
    "header",
    ["i = 1 %to %sysfunc(countn(&months))", "%while (&n < 2)"],
)
def test_a_loop_not_run_leaves_a_gap_or_a_flag_for_what_it_makes(
    parse_jobs, header
):
    code = (
        "%let months = jan feb;\n"
        "data mart.all; set ods.first(keep=a); run;\n"
        "%macro b;\n"
        f"  %do {header};\n"
        "    data mart.y&i; set ods.trips_%scan(&months,&i)(keep=a); run;\n"
        "    data mart.latest; set ods.trips_%scan(&months,&i)(keep=a); run;\n"
        "    proc append base=mart.all data=mart.latest; run;\n"
        "    proc sql;\n"
        "      create table mart.q_&i as select a from mart.latest;\n"
        "    quit;\n"
        "  %end;\n"
        "%mend; %b\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert {"MART.LATEST", "MART.ALL"} <= _gapped(parsed)
    # no table is guessed: only the pattern row, a target for its Gap
    made = {t for t in _tables(parsed) if t.startswith("MART.Y")}
    assert made == {"MART.Y*"} and made <= _gapped(parsed)
    (row,) = [t["id"] for t in parsed["tables"] if t["name"].upper() == "Y*"]
    assert not [c for c in parsed["columns"] if c["table_id"] == row]
    said = " ".join(f["context"] for f in parsed["flags"])
    assert "data mart.y&i" in said
    assert "create table mart.q_&i as select a from mart.latest" in said


@pytest.mark.parametrize(
    "value, delimiter",
    [
        ("aa-bb", "'-'"),
        ("aa-bb", "-"),
        ("aa|bb", "'|'"),
        ("aa bb", "%str( )"),
        ("--aa--bb", " -"),
    ],
)
@pytest.mark.parametrize("function", ["scan", "qscan"])
def test_a_word_is_scanned_with_the_delimiters_given(
    parse_jobs, function, value, delimiter
):
    code = (
        f"%let l = {value};\n"
        f"%let v = %{function}(&l, 2, {delimiter});\n"
        "data out.tgt; set out.src; y = &v; keep y; run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "OUT.TGT", "Y") == {"OUT.SRC.BB"}
    assert parsed["gaps"] == []


@pytest.mark.parametrize("bound", ["2", "%sysfunc(countw(&l, -))"])
def test_a_loop_over_a_delimited_list_is_traced(parse_jobs, bound):
    code = (
        "%let l = jan-feb;\n"
        "%macro a;\n"
        f"  %do i = 1 %to {bound};\n"
        "    %let m = %scan(&l, &i, -);\n"
        "    data mart.y&i; set ods.trips_&m(keep=a); run;\n"
        "  %end;\n"
        "%mend; %a\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    for target, source in [("MART.Y1", "JAN"), ("MART.Y2", "FEB")]:
        assert column_sources(parsed, target, "A") == {f"ODS.TRIPS_{source}.A"}


@pytest.mark.parametrize(
    "value, call",
    [
        # whether a blank written before the delimiter counts decides this
        ("aa x-bb", "2, -"),
        ("aa-bb", "2, -, m"),
        ("aa-bb", "-1, -"),
    ],
)
def test_a_word_that_is_not_certain_is_not_guessed(parse_jobs, value, call):
    code = (
        f"%let l = {value};\n"
        f"%let v = %scan(&l, {call});\n"
        "data out.tgt; set out.src; y = &v; keep y; run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "OUT.TGT", "Y") == set()
    assert parsed["gaps"]


@pytest.mark.parametrize(
    "procedure, output",
    [
        ("means", "output out=out.tgt sum={names_only};"),
        ("summary", "output out=out.tgt {each_named};"),
    ],
)
def test_output_names_made_by_a_loop_over_a_list_are_traced(
    parse_jobs, procedure, output
):
    loop = "%do i = 1 %to %sysfunc(countw(&l)); {} %end;"
    output = output.format(
        names_only=loop.format("s_%scan(&l, &i)"),
        each_named=loop.format("sum(%scan(&l, &i))=s_%scan(&l, &i)"),
    )
    code = (
        "%let l = aa bb;\n"
        "%macro a;\n"
        "  %local i;\n"
        f"  proc {procedure} data=ods.src nway; class k; var &l;\n"
        f"  {output}\n"
        "  run;\n"
        "%mend; %a\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    for source in ["AA", "BB"]:
        assert column_sources(parsed, "OUT.TGT", f"S_{source}") == {
            f"ODS.SRC.{source}"
        }
    assert parsed["gaps"] == []


def _list_loop(value: str, bound: str, word: str, made: bool = False) -> str:
    """A loop that names a column by each word of a list."""
    name = "v&j" if made else "v"
    held = "&&v&j." if made else "&v."
    return (
        f"%let list={value};\n"
        "%macro m;\n"
        "  data out.tgt;\n"
        "    set ods.src;\n"
        f"    %do j=1 %to {bound};\n"
        f"      %let {name}={word};\n"
        f"      {held}_n = {held} + 1;\n"
        "    %end;\n"
        "  run;\n"
        "%mend;\n"
        "%m;\n"
    )


QUOTED = ("%sysfunc(countw( &list , '-' ))", "%scan( &list , &j , '-' )")


@pytest.mark.parametrize("made", [False, True], ids=["plain", "made_name"])
@pytest.mark.parametrize(
    "value, bound, word",
    [
        ("a -\n   b -\n   ", *QUOTED),
        ("a -\r\nb -\r\n", *QUOTED),
        ("a-b-", "%sysfunc(countw(&list, -))", "%scan( &list , &j , -)"),
        ("a-b-", QUOTED[0], "%qscan( &list , &j , '-' )"),
        ("--a--b--", *QUOTED),
        ("\n  a\n  b\n", "%sysfunc(countw(&list))", "%scan( &list , &j )"),
        ("a- b.", "%sysfunc(countw(&list))", "%scan(&list, &j)"),
    ],
)
def test_countw_and_scan_give_the_words_of_a_list_over_lines(
    parse_jobs, value, bound, word, made
):
    parsed = parse_jobs({"JOB_A": _list_loop(value, bound, word, made)})
    for name in "AB":
        assert column_sources(parsed, "OUT.TGT", f"{name}_N") == {
            f"ODS.SRC.{name}"
        }
    # the input's own columns are not listed; no step is left unread
    assert [g["reason"] for g in parsed["gaps"]] == ["no_source_found"]


@pytest.mark.parametrize(
    "value, bound, word",
    [
        # a blank round the arguments is, or is not, one more delimiter
        ("a x-b-", *QUOTED),
        ("a x-b-", "2", QUOTED[1]),
        # ... and, kept after the last delimiter, one more word
        ("a-b-", "%sysfunc(countw( &list ,-))", "%scan(&list, &j, -)"),
    ],
)
def test_blanks_that_decide_the_words_leave_a_gap(
    parse_jobs, value, bound, word
):
    parsed = parse_jobs({"JOB_A": _list_loop(value, bound, word)})
    assert not column_sources(parsed, "OUT.TGT", "B_N")
    assert parsed["gaps"]


def test_a_blank_within_a_word_stays_where_blanks_do_not_delimit(parse_jobs):
    code = _list_loop(
        "toll a-b",
        "%sysfunc(countw(&list,-))",
        "%scan(&list,&j,-)",
    ).replace("&v._n = &v. + 1;", "keep &v.;")
    parsed = parse_jobs({"JOB_A": code})
    for name in ["TOLL", "A", "B"]:
        assert column_sources(parsed, "OUT.TGT", name) == {f"ODS.SRC.{name}"}


@pytest.mark.parametrize(
    "call",
    [
        # outside a `%let`, the blanks SAS may keep part the name
        "%scan( a -b , 1 , -)_n",
        "x%scan( aa-bb ,1,-)",
    ],
)
def test_a_word_scanned_in_open_text_keeps_its_blanks(parse_jobs, call):
    code = f"data out.tgt; set ods.src; {call} = fare; run;\n"
    parsed = parse_jobs({"JOB_A": code})
    assert not column_sources(parsed, "OUT.TGT", "A_N")
    assert not column_sources(parsed, "OUT.TGT", "XAA")
    assert parsed["gaps"]


@pytest.mark.parametrize(
    "value",
    ["x%scan( aa-bb ,1,-)", "%length(%scan( aa-bb ,1,-))"],
)
def test_only_a_whole_let_value_loses_the_blanks_of_a_word(parse_jobs, value):
    code = (
        f"%let v = {value};\n"
        "data out.tgt; set ods.src; y = v_&v; keep y; run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "OUT.TGT", "Y") == set()
    assert parsed["gaps"]


def test_a_qscan_word_keeps_its_blank_in_a_let(parse_jobs):
    code = (
        "data out.tgt; set ods.src;\n"
        "%let v=%qscan(a- b,2,-); x&v = fare; run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert not column_sources(parsed, "OUT.TGT", "XB")
    assert parsed["gaps"]
