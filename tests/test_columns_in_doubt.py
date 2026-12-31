"""A column in doubt has a Gap, and one that is settled has none."""

from .test_unsettled_names import run


def test_a_looked_up_column_the_main_table_may_not_have_has_a_gap(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data lib2.out; if _n_ = 1 then do; "
        'declare hash h(dataset: "lib1.look"); h.definekey("k"); '
        'h.definedata("rate"); h.definedone(); call missing(rate); end; '
        "set lib0.main; rc = h.find(); v = rate * 2; run;\n",
    )
    assert any(g[:2] == ("lib2.out", "rate") for g in gaps)


def test_a_name_only_the_unlisted_input_can_hold_has_no_gap(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data lib2.out; merge lib0.a lib0.b(keep=k v); by k; "
        "w = x * 2; run;\n",
    )
    assert not any(g[1] == "w" for g in gaps)


def test_a_name_the_unlisted_input_drops_keeps_its_gap(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data lib2.out; merge lib0.a(drop=x) lib0.b(keep=k v); by k; "
        "w = x * 2; run;\n",
    )
    assert any(g[1] == "w" for g in gaps)


def test_a_kept_name_the_unlisted_input_may_hold_too_has_a_gap(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data lib2.out; merge lib0.a lib0.b(keep=k v); by k; "
        "w = x + v; run;\n",
    )
    assert any(g[1] == "w" for g in gaps)


def test_a_later_step_s_column_named_like_a_marker_keeps_its_gap(tmp_path):
    _, gaps, _ = run(
        tmp_path,
        "data lib2.s; merge lib0.a(in=z) lib0.c; by k; run;\n"
        "data lib2.out; merge lib0.m lib0.n(keep=k in_a); by k; "
        "w = in_a; run;\n",
    )
    assert any(g[1] == "w" for g in gaps)
