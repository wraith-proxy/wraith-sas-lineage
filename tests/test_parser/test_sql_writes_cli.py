"""PROC SQL writes and pass-through SQL, traced through sas-parse.

Every expected hop is worked out by hand from the program.
"""

import pytest

# A step banner: without one the program reads as hand-written.
_GENERATED = "/*=====*\n * Step:   Load   A0000000.BZ000001 *\n *=====*/\n"


def _run(parse_jobs, body: str, head: str = "") -> tuple[set, list]:
    """The hops as ("LIB.TABLE.COL", source) pairs, and the flags."""
    parsed = parse_jobs(
        {"JOB_A": f"{_GENERATED}{head}proc sql;\n{body}\nquit;\n"}
    )
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    columns = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}"
        for c in parsed["columns"]
    }
    hops = {
        (columns[h["mart_column_id"]], columns[h["source_column_id"]])
        for h in parsed["lineage_chain"]
    }
    # The programs assign no librefs; that flag is beside the point.
    flags = [f for f in parsed["flags"] if f["reason"] != "unresolved_libref"]
    return hops, flags


def _said(flags: list) -> str:
    return " | ".join(f["context"] for f in flags)


def test_update_reads_subqueries_and_other_columns_only(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        insert into MART.T (ID, QTY, PRICE)
          select p.ID, p.QTY, p.PRICE from SRC.P as p;
        update MART.T as t
        set NAME = (select d.DNAME from SRC.D as d where d.ID = t.ID),
            AMT = t.AMT * 2,
            CODE = (select max(c.CODE) from SRC.C as c where c.ID = t.ID),
            TOT = t.QTY + PRICE
        where t.ID in (select x.ID from SRC.CHG as x);
        """,
    )
    assert hops == {
        ("MART.T.ID", "SRC.P.ID"),
        ("MART.T.QTY", "SRC.P.QTY"),
        ("MART.T.PRICE", "SRC.P.PRICE"),
        ("MART.T.NAME", "SRC.D.DNAME"),
        ("MART.T.CODE", "SRC.C.CODE"),
        ("MART.T.TOT", "MART.T.QTY"),
        ("MART.T.TOT", "MART.T.PRICE"),
    }
    # AMT changes in place, which no hop can show.
    assert [f["snippet"] for f in flags] == ["t.AMT * 2"]
    assert "MART.T.AMT" in _said(flags)


def test_update_subquery_with_bare_names(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        update MART.T
        set NAME = (select DNAME from SRC.D where D.ID = T.ID);
        """,
    )
    assert hops == {("MART.T.NAME", "SRC.D.DNAME")}


def test_merge_both_branches_give_a_column_both_sources(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        merge into MART.T as t using SRC.S as s on (t.ID = s.ID)
        when matched then update set X = s.A, N = t.N + 1
        when not matched then insert (ID, X) values (s.ID, B);
        """,
    )
    assert hops == {
        ("MART.T.X", "SRC.S.A"),
        ("MART.T.X", "SRC.S.B"),
        ("MART.T.ID", "SRC.S.ID"),
    }
    # N changes in place, which no hop can show.
    assert [f["snippet"] for f in flags] == ["t.N + 1"]
    assert "MART.T.N" in _said(flags)


def test_merge_insert_only_from_an_inline_view(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        merge into MART.T t
        using (select p.ID, p.A + p.B as AB from SRC.S as p) v
        on (t.ID = v.ID)
        when not matched then
          insert (t.ID, t.TOT) values (v.ID, coalesce(v.AB, 0));
        """,
    )
    assert hops == {
        ("MART.T.ID", "SRC.S.ID"),
        ("MART.T.TOT", "SRC.S.A"),
        ("MART.T.TOT", "SRC.S.B"),
    }
    assert flags == []


def test_merge_delete_fills_nothing(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        merge into MART.T t using SRC.S s on (t.ID = s.ID)
        when matched then delete;
        merge into MART.U u using SRC.S s on (u.ID = s.ID)
        when matched then update set X = s.A delete where (s.DEAD = 1);
        """,
    )
    assert hops == {("MART.U.X", "SRC.S.A")}
    assert flags == []


def test_insert_values_and_set(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        insert into MART.T (ID, KIND)
          values ((select max(a.ID) from SRC.A as a), 'x')
          values (2, 'y');
        insert into MART.U
          set ID = (select b.KEY from SRC.B as b), KIND = "01jan2026"d;
        """,
    )
    assert hops == {
        ("MART.T.ID", "SRC.A.ID"),
        ("MART.U.ID", "SRC.B.KEY"),
    }
    assert flags == []


def test_insert_union_without_a_column_list(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        create table MART.T
          (ID num, NAME char(20) format=$20., constraint p primary key(ID));
        insert into MART.T
          select ID, NAME from SRC.A
          union all
          select KEY, TITLE from SRC.B;
        """,
    )
    assert hops == {
        ("MART.T.ID", "SRC.A.ID"),
        ("MART.T.NAME", "SRC.A.NAME"),
        ("MART.T.ID", "SRC.B.KEY"),
        ("MART.T.NAME", "SRC.B.TITLE"),
    }
    assert flags == []


def test_insert_query_into_an_unknown_shape_is_flagged(parse_jobs):
    hops, flags = _run(
        parse_jobs, "insert into MART.T select A, B from SRC.S;"
    )
    assert hops == set()
    assert "MART.T" in _said(flags)


def test_insert_values_into_an_unknown_shape_is_flagged(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        "insert into MART.T values ((select s.A from SRC.S as s));",
    )
    assert hops == set()
    assert "MART.T" in _said(flags)


def test_create_like_gives_the_shape_to_a_later_insert(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        create table WORK.SHAPE (A num, B num);
        create table MART.T like WORK.SHAPE;
        insert into MART.T select P, Q from SRC.S;
        create table MART.V as select t.A as A2 from MART.T as t;
        """,
    )
    assert hops == {
        ("MART.T.A", "SRC.S.P"),
        ("MART.T.B", "SRC.S.Q"),
        ("MART.V.A2", "MART.T.A"),
    }
    assert flags == []


def test_update_and_merge_with_options_functions_and_case(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        update MART.T(where=(ID > 0))
          set D = today(), N = ., W = 'set where', F = "01jan2026:00:00"dt;
        merge into MART.U using SRC.S on (U.ID = S.ID)
          when matched and S.K = 1 then
            update set X = case when S.A > 0 then put(S.B, z5.) else 'no' end
          when matched then update set X = S.C where S.D = 1;
        """,
    )
    assert hops == {
        ("MART.U.X", "SRC.S.A"),
        ("MART.U.X", "SRC.S.B"),
        ("MART.U.X", "SRC.S.C"),
    }
    assert flags == []


def test_an_alias_nothing_binds_is_flagged(parse_jobs):
    hops, flags = _run(parse_jobs, "update MART.T set X = z.A;")
    assert hops == set()
    assert "Z.A" in _said(flags)


_DB = "libname MARTDB oracle path=busrpt schema=RPT;\n"
_CONNECT = "connect to oracle as db (path=busrpt);\n"


def test_passed_insert_with_quoted_names_and_comments(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        _CONNECT
        + """
        execute (
          /* first; then second */
          insert into RPT."T" ("ID", NAME)
          select "s".ID, s."NAME" from "RPT".S s -- not this one; nor 'this
        ) by db;
        disconnect from db;
        """,
        head=_DB,
    )
    assert hops == {
        ("MARTDB.T.ID", "MARTDB.S.ID"),
        ("MARTDB.T.NAME", "MARTDB.S.NAME"),
    }
    assert flags == []


def test_passed_merge_shows_both_branches(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        _CONNECT
        + """
        execute (merge into RPT.T t using RPT.S s on (t.ID = s.ID)
          when matched then update set t.X = s.A
          when not matched then insert (X) values (s.B)) by db;
        """,
        head=_DB,
    )
    assert hops == {
        ("MARTDB.T.X", "MARTDB.S.A"),
        ("MARTDB.T.X", "MARTDB.S.B"),
    }
    assert flags == []


def test_select_from_connection(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        _CONNECT
        + """
        create table MART.OUT as
          select * from connection to db
            (select s.ID, s.A as ALPHA from RPT.S s);
        """,
        head=_DB,
    )
    assert hops == {
        ("MART.OUT.ID", "MARTDB.S.ID"),
        ("MART.OUT.ALPHA", "MARTDB.S.A"),
    }
    assert flags == []


def test_passed_table_with_no_libref_is_named_not_guessed(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        _CONNECT
        + """
        execute (update OTHER.T set X = 1, Y = (select A from OTHER.S))
          by db;
        """,
        head=_DB,
    )
    assert hops == set()
    assert "OTHER.T (X, Y)" in _said(flags)


def test_a_name_literal_column_is_flagged_not_read_as_n(parse_jobs):
    for body in (
        'update MART.T set X = "My Col"n;',
        'create table MART.O as select "my col"n as X from SRC.S;',
    ):
        hops, flags = _run(parse_jobs, body)
        assert hops == set()
        assert "my col" in _said(flags).lower()


_COPY = "insert into MART.T (X) select s.A from SRC.S as s;\n"


@pytest.mark.parametrize(
    ("later", "verb", "dropped"),
    [
        (
            "merge into MART.T as t using SRC.S as s on (t.ID=s.ID)\n"
            "when matched then update set X = s.A*100;",
            "MERGE",
            "s.A*100",
        ),
        (
            "update MART.T set X = (select upcase(s.A) from SRC.S as s);",
            "UPDATE",
            "(select upcase(s.A) from SRC.S as s)",
        ),
        (
            "update MART.T set X = (select s.A from SRC.S as s "
            "union select s.A*2 from SRC.S as s);",
            "UPDATE",
            "(select s.A from SRC.S as s union select s.A*2 from SRC.S as s)",
        ),
        ("update MART.T set X = X*100;", "UPDATE", "X*100"),
        # The later INSERT's hop is kept, so the first copy is flagged.
        (
            "insert into MART.T (X) select s.A*100 from SRC.S as s;",
            "INSERT",
            "s.A",
        ),
    ],
)
def test_a_later_transform_of_a_drawn_column_is_flagged(
    parse_jobs, later, verb, dropped
):
    hops, flags = _run(parse_jobs, _COPY + later)
    assert ("MART.T.X", "SRC.S.A") in hops
    (flag,) = [f for f in flags if "MART.T.X" in f["context"]]
    assert flag["snippet"] == dropped
    assert f"{verb} at line" in flag["context"]


def test_a_second_merge_transform_is_flagged(parse_jobs):
    merge = (
        "merge into MART.T as t using SRC.S as s on (t.ID=s.ID)\n"
        "when matched then update set X = {};\n"
    )
    hops, flags = _run(
        parse_jobs, merge.format("s.A") + merge.format("s.A*100")
    )
    assert hops == {("MART.T.X", "SRC.S.A")}
    assert "MART.T.X" in _said(flags)
    assert "MERGE at line" in _said(flags)


def test_a_self_change_alone_is_flagged(parse_jobs):
    hops, flags = _run(parse_jobs, "update MART.T set a = a + 1;")
    assert hops == set()
    assert "MART.T.A" in _said(flags)


@pytest.mark.parametrize(
    "into",
    [
        "insert into MART.T (X) select s.A from SRC.S as s",
        "create table MART.T as select s.A as X from SRC.S as s",
    ],
)
def test_union_branches_that_differ_on_one_source_are_flagged(
    parse_jobs, into
):
    body = f"{into}\nunion select s.A*100 from SRC.S as s;"
    hops, flags = _run(parse_jobs, body)
    assert hops == {("MART.T.X", "SRC.S.A")}
    # The later branch's hop is the one kept; the first is flagged.
    assert [f["snippet"] for f in flags] == ["s.A"]
    assert "MART.T.X" in _said(flags)


@pytest.mark.parametrize(
    "later",
    [
        _COPY,
        "insert into MART.T (X) select p.A from SRC.S as p;",
        "update MART.T set X = X;",
        "update MART.T as t set X = (select s.A from SRC.S as s\n"
        "where s.ID = t.ID);",
        "update MART.T as t set X = t.X;",
        "merge into MART.T as t using SRC.S as s on (t.ID=s.ID)\n"
        "when not matched then insert (X) values (s.A);",
        "merge into MART.T as t using SRC.S as s on (t.ID=s.ID)\n"
        "when matched then update set X = s.A;",
    ],
)
def test_a_plain_or_repeated_copy_is_not_flagged(parse_jobs, later):
    hops, flags = _run(parse_jobs, _COPY + later)
    assert hops == {("MART.T.X", "SRC.S.A")}
    assert flags == []


def test_the_same_transform_in_both_merge_branches_is_not_flagged(parse_jobs):
    hops, flags = _run(
        parse_jobs,
        """
        merge into MART.T as t using SRC.S as s on (t.ID = s.ID)
        when matched then update set X = upcase(s.A)
        when not matched then insert (X) values (upcase(s.A));
        """,
    )
    assert hops == {("MART.T.X", "SRC.S.A")}
    assert flags == []


@pytest.mark.parametrize("value", ["seq.nextval", "own.seq.currval"])
def test_a_passed_sequence_value_is_not_an_unknown_column(parse_jobs, value):
    hops, flags = _run(
        parse_jobs,
        f"""
        connect to oracle (path=db);
        execute (insert into RPT.T (ID, N) values ({value}, 1)) by oracle;
        """,
        head="libname RPT oracle path=db schema=RPT;\n",
    )
    assert hops == set()
    assert flags == []


def test_update_of_a_table_nothing_else_writes_keeps_its_source(parse_jobs):
    hops, flags = _run(parse_jobs, "update MART.T set a = b + 1;")
    assert hops == {("MART.T.A", "MART.T.B")}
    assert flags == []
