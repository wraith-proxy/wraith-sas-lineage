"""The program data vector reader, on invented steps. Each answer is worked
out by hand from SAS's rules."""

import pytest

from sas_lineage.parser.pdv import Unknown, follow
from sas_lineage.translator.statements import split_statements


def run(code, **known):
    columns = {("work", n): c.split() for n, c in known.items()}
    return follow(
        split_statements("a.sas", code),
        lambda library, name: columns.get((library, name)),
    )


def sources(code, **known):
    """`{table: {column: "lib.table.col ..."}}`, work left out."""
    found = run(code, **known)
    assert not isinstance(found, Unknown), found
    return {
        _name(t.library, t.name): {
            c.name: " ".join(
                sorted(
                    f"{_name(s.library, s.table)}.{s.column}"
                    for s in c.sources
                )
            )
            for c in t.columns
        }
        for t in found
    }


def _name(library, table):
    return table if library == "work" else f"{library}.{table}"


def test_assignment_replaces_what_feeds_a_variable():
    code = "data t; set a; y = x + 1; x = z; w = 2; run;"
    assert sources(code, a="x z") == {
        "t": {"x": "a.z", "z": "a.z", "y": "a.x", "w": ""}
    }


def test_a_plain_copy_and_the_statements_that_fed_it():
    code = "data t; set a; y = x; z = x * 2; run;"
    (table,) = run(code, a="x")
    cols = {c.name: c for c in table.columns}
    assert cols["x"].copy and cols["y"].copy and not cols["z"].copy
    assert [s.text for s in cols["y"].statements] == ["set a;", "y = x;"]
    assert table.complete


def test_if_else_joins_the_branches_and_the_condition_feeds():
    code = """data t; set a; v = old;
    if c > 0 then v = p; else do; v = q; end; run;"""
    assert sources(code, a="old c p q")["t"]["v"] == "a.c a.p a.q"


def test_a_branch_not_taken_keeps_the_value():
    code = "data t; set a; v = old; if c then v = p; run;"
    assert sources(code, a="old c p")["t"]["v"] == "a.c a.old a.p"


def test_select_when():
    code = """data t; set a; select (k);
    when (1) v = p; when (2, 3) v = q; otherwise v = 0; end; run;"""
    assert sources(code, a="k p q")["t"]["v"] == "a.k a.p a.q"


@pytest.mark.parametrize(
    "rows", ["if c > 0;", "where c > 0;", "if c > 0 then delete;"]
)
def test_a_condition_that_only_chooses_rows_feeds_nothing(rows):
    code = f"data t; set a; {rows} v = p; run;"
    assert sources(code, a="c p")["t"] == {"c": "a.c", "p": "a.p", "v": "a.p"}


def test_a_deleted_row_reaches_no_table():
    code = """data t; set a; v = p;
    if c then do; v = q; delete; end; run;"""
    assert sources(code, a="c p q")["t"]["v"] == "a.p"


def test_keep_drop_and_rename_in_every_place():
    code = """data t(drop=m rename=(n2=n3));
    set a(keep=k m n rename=(n=n1) where=(n1 > 0));
    drop k; rename n1 = n2; run;"""
    assert sources(code, a="k m n o") == {"t": {"n3": "a.n"}}


def test_several_outputs_take_the_state_of_the_moment():
    code = """data one two(keep=v); set a;
    v = p; output one; v = q; output two; v = r; run;"""
    assert sources(code, a="p q r") == {
        "one": {"p": "a.p", "q": "a.q", "r": "a.r", "v": "a.p"},
        "two": {"v": "a.q"},
    }


def test_retain_carries_a_value_to_the_next_row():
    code = """data t(keep=prev); set a; retain held;
    prev = held; held = x; run;"""
    assert sources(code, a="x")["t"] == {"prev": "a.x"}


def test_a_value_that_is_not_retained_is_cleared():
    code = """data t(keep=prev); set a;
    prev = held; held = x; run;"""
    assert sources(code, a="x")["t"] == {"prev": ""}


def test_a_sum_statement():
    code = "data t; set a; total + amount; run;"
    assert sources(code, a="amount")["t"]["total"] == "a.amount"


def test_a_step_that_reads_no_rows_runs_once():
    code = "data t; retain b; a = b; b = 1; run;"
    assert sources(code)["t"] == {"b": "", "a": ""}


def test_columns_of_a_table_that_is_not_known():
    code = "data t; set a; y = x; run;"
    (table,) = run(code)
    assert not table.complete
    assert sources(code)["t"] == {"y": "a.x", "x": "a.x"}


def test_keep_makes_the_columns_complete():
    code = "data t; set a(keep=x); y = x; run;"
    assert run(code)[0].complete


def test_a_name_set_on_some_rows_keeps_what_the_one_table_holds():
    code = "data t; set a; if c then x = 1; run;"
    (table,) = run(code)
    assert not table.complete
    assert sources(code)["t"]["x"] == "a.c a.x"


def test_a_retained_name_the_step_writes_too_is_not_guessed():
    (table,) = run("data t; set a; retain x; if c then x = 1; run;")
    (x,) = [c for c in table.columns if c.name == "x"]
    assert "not known" in x.gap


def test_a_statement_it_does_not_know_and_nothing_else():
    found = run("data t; set a; y = 1; link far; run;", a="x")
    assert isinstance(found, Unknown)
    assert found.statement.text == "link far;"
    assert "link" in found.why


@pytest.mark.parametrize(
    "body",
    [
        "merge a b; by k;",
        "merge a(in=ina) b; by k; if ina;",
        "merge a b(in=inb); by k; if inb;",
        "merge a(in=ina) b(in=inb); by k; if ina and inb;",
        "merge a b;",
    ],
)
def test_a_variable_in_both_tables_of_a_merge(body):
    code = f"data t; {body} run;"
    assert sources(code, a="k v", b="k v")["t"] == {
        "k": "a.k b.k",
        "v": "a.v b.v",
    }


def test_a_merge_over_the_table_itself():
    code = "data a; merge a b; by k; run;"
    assert sources(code, a="k v", b="k v")["a"]["v"] == "a.v b.v"


def test_the_second_of_two_set_statements_wins():
    code = "data t; set a; set b; run;"
    assert sources(code, a="v x", b="v")["t"] == {"v": "b.v", "x": "a.x"}


def test_a_merge_on_one_line_keeps_the_by_variable():
    code = "data t; merge a b; by k; run;"
    assert sources(code, a="k", b="k w")["t"]["k"] == "a.k b.k"


def test_in_is_never_written_but_a_copy_of_it_is():
    code = "data t; merge a(in=x) b; by k; from_a = x; run;"
    assert sources(code, a="k", b="k")["t"] == {
        "k": "a.k b.k",
        "from_a": "",
    }


def test_first_and_last_count_as_the_by_variable():
    code = """data t; set a; by k; if first.k then total = 0;
    total + v; flag = last.k; run;"""
    cols = sources(code, a="k v")["t"]
    assert cols["total"] == "a.k a.v"
    assert cols["flag"] == "a.k"


def test_do_loop_that_surely_runs():
    code = "data t; set a; x = p; do i = 1 to 3; x = q; end; run;"
    assert sources(code, a="p q")["t"] == {
        "p": "a.p",
        "q": "a.q",
        "x": "a.q",
        "i": "",
    }


def test_do_loop_that_may_not_run():
    code = "data t; set a; x = p; do i = 1 to n; x = q; end; run;"
    assert sources(code, a="p q n")["t"]["x"] == "a.n a.p a.q"


def test_a_loop_runs_until_nothing_changes():
    code = """data t; set a; do while (n > 0); z = y; y = x; n = n - 1;
    end; run;"""
    assert sources(code, a="x y n")["t"]["z"] == "a.n a.x a.y"


def test_leave_and_continue():
    code = """data t; set a; do while (n > 0);
    if c then do; v = p; leave; end; v = q; end; run;"""
    assert sources(code, a="c n p q")["t"]["v"] == "a.c a.n a.p a.q"


def test_a_loop_of_rows_until_the_last_of_a_group():
    code = """data t(keep=k total); do until (last.k); set a; by k;
    total = sum(total, v); end; run;"""
    assert sources(code, a="k v")["t"] == {"k": "a.k", "total": "a.k a.v"}


def test_an_array_in_a_loop_keeps_each_element():
    code = """data t(drop=i); set a; array n{2} x y;
    do i = 1 to dim(n); n{i} = n{i} * 2; end; run;"""
    assert sources(code, a="x y")["t"] == {"x": "a.x", "y": "a.y"}


def test_an_array_element_that_is_not_known():
    code = """data t; set a; array n{2} x y; got = n(k);
    n[k] = z; run;"""
    cols = sources(code, a="x y z k")["t"]
    assert cols["got"] == "a.k a.x a.y"
    assert cols["x"] == "a.k a.x a.z"
    assert cols["y"] == "a.k a.y a.z"


def test_variable_lists():
    code = """data t(keep=s m); set a; array n{*} x1-x3; s = sum(of x1-x3);
    m = max(of n{*}); run;"""
    assert sources(code, a="x1 x2 x3")["t"] == {
        "s": "a.x1 a.x2 a.x3",
        "m": "a.x1 a.x2 a.x3",
    }


def test_a_name_prefix():
    code = "data t(drop=p:); set a; s = sum(of p:); run;"
    assert sources(code, a="p1 p2 q")["t"] == {"q": "a.q", "s": "a.p1 a.p2"}


def test_a_temporary_array_is_not_written():
    code = """data t; set a; array w{2} _temporary_ (1 2); v = w{1}; run;"""
    assert sources(code, a="x")["t"] == {"x": "a.x", "v": ""}


def test_set_that_never_runs_only_defines():
    code = "data t; if 0 then set b; set a; run;"
    assert sources(code, a="x", b="y x")["t"] == {"y": "", "x": "a.x"}


def test_set_of_the_first_row_only_is_kept():
    code = "data t; set a; if _n_ = 1 then set p; run;"
    assert sources(code, a="x", p="rate")["t"] == {
        "x": "a.x",
        "rate": "p.rate",
    }


def test_two_tables_in_one_set():
    code = "data t; set a b(rename=(w=v)); run;"
    assert sources(code, a="v", b="w")["t"] == {"v": "a.v b.w"}


def test_update():
    code = "data t; update m u; by k; run;"
    assert sources(code, m="k v o", u="k v")["t"] == {
        "k": "m.k u.k",
        "v": "m.v u.v",
        "o": "m.o",
    }


def test_modify_adds_no_column():
    code = "data m; modify m; y = v; v = p; run;"
    assert sources(code, m="v p")["m"] == {"v": "m.p", "p": "m.p"}


def test_modify_of_some_rows():
    code = "data m; modify m; if c then v = p; run;"
    assert sources(code, m="v p c")["m"]["v"] == "m.c m.p m.v"


def test_a_self_overwrite_reads_the_table_as_it_was():
    code = "data a; set a; v = v + w; run;"
    assert sources(code, a="v w")["a"] == {"v": "a.v a.w", "w": "a.w"}


def test_where_adds_no_source_and_the_end_variable_none():
    code = "data t; set a end=done; if done then v = x; where c > 0; run;"
    assert sources(code, a="x c")["t"] == {"x": "a.x", "c": "a.c", "v": "a.x"}


def test_stop_ends_the_step_before_the_implicit_output():
    code = "data t; if 0 then set a; stop; run;"
    assert sources(code, a="x")["t"] == {"x": ""}


def test_call_routines():
    code = """data t; set a; y = p; call missing(y);
    call symputx('n', p); call cats(out, p, q); run;"""
    cols = sources(code, a="p q")["t"]
    assert (cols["y"], cols["out"]) == ("", "a.p a.q")


def test_lag_reads_what_earlier_rows_put_in():
    code = "data t; set a; v = lag(x); x = y; run;"
    assert sources(code, a="x y")["t"]["v"] == "a.x"


def test_hash_find_gives_the_data_columns():
    code = """data t; if 0 then set d(rename=(n=name)); set a;
    if _n_ = 1 then do; declare hash h(dataset: 'd(rename=(n=name))');
    h.definekey('k'); h.definedata('name'); h.definedone(); end;
    rc = h.find(); run;"""
    cols = sources(code, a="k x", d="k n")["t"]
    assert cols["name"] == "d.n"
    assert cols["rc"] == ""


def test_hash_find_keeps_the_value_where_nothing_is_found():
    code = """data t; set a; if _n_ = 1 then do;
    declare hash h(dataset: 'd'); h.definekey('k'); h.definedata('v');
    h.definedone(); end; if h.find() = 0 then flag = 1; run;"""
    assert sources(code, a="k v", d="k v")["t"]["v"] == "a.v d.v"


def test_hash_output():
    code = """data _null_; if 0 then set a; declare hash h();
    h.definekey('k'); h.definedata('k', 'total'); h.definedone();
    do until (eof); set a end=eof; total = v; h.add(); end;
    h.output(dataset: 'out.sums'); stop; run;"""
    assert sources(code, a="k v")["out.sums"] == {"k": "a.k", "total": "a.v"}


def test_a_hash_column_that_nothing_defines():
    code = """data t; set a; declare hash h(dataset: 'd'); h.definekey('k');
    h.definedata('v'); h.definedone(); rc = h.find(); run;"""
    assert isinstance(run(code, a="k", d="k v"), Unknown)


@pytest.mark.parametrize(
    "body",
    [
        "set a; goto far;",
        "set a; array n _numeric_;",
        "set a; y = symget('m');",
        "set a; call vname(x, y);",
        "set a key=k;",
        "set a; x + 1; do over q; end;",
        "set a x:;",
    ],
)
def test_nothing_but_the_statement(body):
    assert isinstance(run(f"data t; {body} run;", a="x k"), Unknown)


def test_a_long_step_ends():
    body = "do i = 1 to 99; do j = 1 to 99; do k = 1 to 99; x = y; end; end; "
    found = run(f"data t; set a; {body} end; run;", a="y")
    assert isinstance(found, Unknown)


@pytest.mark.parametrize(
    "code, known",
    [
        ("data t; merge a b; by k; y = v; run;", {"a": "k v"}),
        ("data t; set a; set b; y = x; run;", {}),
        ("data t; set a; n + 1; run;", {}),
    ],
)
def test_two_tables_that_may_hold_a_name(code, known):
    (table,) = run(code, **known)
    assert any(c.gap for c in table.columns)


def test_typed_in_rows_have_no_source():
    code = "data t; input a $ @@; datalines;\nx y\n;\nrun;"
    assert sources(code)["t"] == {"a": ""}


@pytest.mark.parametrize(
    "items",
    [
        "@1 a date9. b : comma8.2 c $ 10-14 / d $char4. e",
        "#1 a $6. #2 b +3 c 1-4 .1 d & $ e ??",
        "(a b) ($5.) @'key:' c d @(n) e @;",
    ],
)
def test_the_names_of_an_input_statement(items):
    code = f"data t; n = 1; infile 'f.txt'; input {items}; run;"
    assert list(sources(code)["t"]) == ["n", "a", "b", "c", "d", "e"]


def test_a_name_put_to_the_log_is_a_variable():
    code = "data t; x = 1; put 'a b' q= x best8. @20 _all_; run;"
    assert list(sources(code)["t"]) == ["x", "q"]


def test_special_lists_and_missing_values_name_no_variable():
    code = """data t; retain x .A u ._; format _numeric_ 8.; y = 1;
    attrib _all_ label='l'; run;"""
    assert list(sources(code)["t"]) == ["x", "u", "y"]


def test_a_call_over_a_whole_array():
    code = "data t; set a; array n{2} x y; call sortn(of n{*}); run;"
    assert sources(code, a="x y")["t"] == {"x": "a.x a.y", "y": "a.x a.y"}


def test_the_error_flag_has_no_source():
    code = "data t(type=corr); set a(type=corr); e = _error_; run;"
    assert sources(code, a="x")["t"] == {"x": "a.x", "e": ""}


def test_input_with_a_pointer_step_is_no_sum_statement():
    code = "data t; infile f length=l; input +99 _type_ x 1-3 y; k = l; run;"
    assert list(sources(code)["t"]) == ["_type_", "x", "y", "k"]


def test_a_numbered_range_in_a_length_statement():
    code = "data t; length a $ 8 d1-d3 8; run;"
    assert list(sources(code)["t"]) == ["a", "d1", "d2", "d3"]


def test_modify_keeps_the_columns_of_the_table():
    code = "data m; modify m; drop y; rename x = z; x = y; run;"
    assert sources(code, m="x y")["m"] == {"x": "m.y", "y": "m.y"}


def test_an_array_of_two_dimensions():
    code = "data t; set a; array m{1,2} x y; v = m{i,j}; run;"
    assert sources(code, a="x y i j")["t"]["v"] == "a.i a.j a.x a.y"


def test_a_do_list_of_values_and_ranges():
    code = "data t; do j = 1, 2, 10 to 12; x = j; end; run;"
    assert sources(code)["t"] == {"j": "", "x": ""}


def test_a_long_chain_of_else_if():
    chain = "else ".join(f"if k = {i} then v = x; " for i in range(400))
    code = f"data t; set a; {chain} run;"
    assert sources(code, a="k x")["t"]["v"] == "a.k a.x"


def test_a_long_select():
    whens = " ".join(f"when ({i}) v = x;" for i in range(400))
    code = f"data t; set a; select (k); {whens} otherwise; end; run;"
    assert sources(code, a="k x")["t"]["v"] == "a.k a.x"


def test_the_file_line_in_an_else_if():
    code = """data t; infile 'f'; input k $; if k = 'a' then v = k;
    else if _infile_ =: 'S' then v = k; run;"""
    assert list(sources(code)["t"]) == ["k", "v"]


def test_a_select_with_no_otherwise_stops_where_nothing_matches():
    code = "data t; set a; v = old; select (k); when (1) v = p; end; run;"
    assert sources(code, a="k old p")["t"]["v"] == "a.k a.p"


def test_the_input_line_given_a_value_is_not_followed():
    code = "data t; set a; infile 'f'; input; _infile_ = x; y = _infile_; run;"
    assert isinstance(run(code, a="x"), Unknown)


def test_a_where_that_is_not_read_only_chooses_rows():
    code = "data t; set a(where=(x =< 5)); where x =< 9; run;"
    assert sources(code, a="x")["t"] == {"x": "a.x"}
    assert isinstance(run(code), Unknown)


@pytest.mark.parametrize(
    "loop",
    [
        "do i = 1 to n; k + 1; end;",
        "do i = n to 10; k + 1; end;",
        "do i = 1 to 10 by n; k + 1; end;",
        "do while (n > k); k + 1; end;",
        "do until (k > n); k + 1; end;",
        "do i = 1 to 9; k + 1; if n then leave; end;",
    ],
)
def test_what_decides_how_often_a_loop_runs_feeds_it(loop):
    code = f"data t; set a; k = 0; {loop} run;"
    assert sources(code, a="n")["t"]["k"] == "a.n"


def test_the_index_is_fed_by_what_ends_the_loop():
    code = "data t; set a; do i = 1 to n; x = q; end; run;"
    cols = sources(code, a="q n")["t"]
    assert (cols["i"], cols["x"]) == ("a.n", "a.n a.q")


def test_a_loop_until_the_last_of_a_group_feeds_the_group():
    code = """data t(keep=total); do until (last.k); set a; by k;
    total = sum(total, v); end; run;"""
    assert sources(code, a="k v")["t"] == {"total": "a.k a.v"}


def test_a_skipped_rest_of_a_loop_is_chosen_by_its_condition():
    code = """data t; set a; do i = 1 to 3; y = q; if c then continue;
    v = p; end; run;"""
    cols = sources(code, a="c p q")["t"]
    assert (cols["v"], cols["y"]) == ("a.c a.p", "a.q")


def test_each_element_of_an_array_under_the_index_of_the_loop():
    code = """data t(drop=i); set a; array n{2} x y;
    do i = 1 to m; n{i} = n{i} * 2; end; run;"""
    cols = sources(code, a="x y m")["t"]
    assert (cols["x"], cols["y"]) == ("a.m a.x", "a.m a.y")


def test_a_value_outlives_the_rows_of_a_table_that_lacks_it():
    code = "data t; set a b; m = y + x; x = v * 2; run;"
    cols = sources(code, a="v x", b="v y")["t"]
    assert cols["m"] == "a.v a.x b.v b.y"


def test_the_key_of_a_look_up_is_no_source_of_what_it_chooses():
    code = """data t; set a; if _n_ = 1 then do;
    declare hash h(dataset: 'd'); h.definekey('k'); h.definedata('v');
    h.definedone(); end; if h.find() = 0 then flag = 'Y'; run;"""
    cols = sources(code, a="k v", d="k v")["t"]
    assert cols["flag"] == ""
    assert cols["v"] == "a.v d.v"


def test_hash_check_with_a_key_written_out():
    code = """data t; set a; declare hash h(dataset: 'd'); h.definekey('k');
    h.definedone(); rc = h.check(key: other); if rc = 0 then flag = 1;
    run;"""
    cols = sources(code, a="other", d="k")["t"]
    assert cols["flag"] == ""


@pytest.mark.parametrize(
    "code, column, expected",
    [
        ("set a; if missing(x) then x = 0;", "x", "a.x"),
        ("set a; y = x; x = 2;", "y", "a.x"),
    ],
)
def test_a_name_read_before_it_is_set_is_the_inputs(code, column, expected):
    (table,) = run(f"data t; {code} run;")
    cols = {c.name: c for c in table.columns}
    assert [f"{s.table}.{s.column}" for s in cols[column].sources] == [
        expected
    ]
    assert not table.complete


@pytest.mark.parametrize(
    "body",
    [
        "if c then delete; else v = p;",
        "if c = 1 then v = p; else do; delete; end;",
        "select; when (c) v = p; otherwise delete; end;",
    ],
)
def test_a_condition_whose_other_arm_drops_the_row_feeds_nothing(body):
    assert sources(f"data t; set a; {body} run;", a="c p")["t"]["v"] == "a.p"


def test_a_total_under_a_condition_that_then_drops_the_row():
    code = "data t; set a; if c then do; n + 1; delete; end; run;"
    assert sources(code, a="c")["t"]["n"] == "a.c"


@pytest.mark.parametrize(
    "body, expected", [("", "m.k"), ("output;", "m.k u.k")]
)
def test_modify_takes_the_by_variable_only_into_a_row_it_adds(body, expected):
    code = f"data m; modify m u; by k; {body} run;"
    assert sources(code, m="k v", u="k v")["m"]["k"] == expected


def test_a_variable_called_end_does_not_close_a_select():
    found = run("data t; set a; select (k); end = w; end; run;", a="k w")
    assert isinstance(found, Unknown)
    assert found.statement.text == "end = w;"


@pytest.mark.parametrize(
    "code",
    [
        # refused where it is declared: nothing is made
        "array q{1000,1000} _temporary_; t = x;",
        "array q{1000000000} _temporary_; t = x;",
        "array q q1-q1000000000; t = x;",
        "array a{6000} _temporary_; array b{6000} _temporary_; t = x;",
        # within the size, and too much work: each may touch every element
        "array q{10000} _temporary_; " + "q{x} = x; " * 20,
        "array q{10000} _temporary_; " + "t = q{x}; " * 20,
    ],
)
def test_more_elements_than_can_be_followed_leave_the_step(code):
    assert isinstance(run(f"data t; set a; {code} run;", a="x"), Unknown)


def test_a_large_array_within_the_budget_is_followed():
    code = (
        "data t; set a; array q{10000} _temporary_; q{x} = x; t = q{x}; run;"
    )
    assert sources(code, a="x")["t"]["t"] == "a.x"


def test_a_long_chain_of_assignments_is_left():
    # each value has come through every statement before it
    chain = " ".join(f"v{i} = v{i - 1} + x;" for i in range(1, 2001))
    assert isinstance(run(f"data t; set a; {chain} run;", a="x"), Unknown)
