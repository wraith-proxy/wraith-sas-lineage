"""Queries from an outside review of #158, each with the rows worked out by
hand from SAS's rules, never from our output. Each runs on DuckDB over
tables named as the dbt model's CTEs are, so a name we generate that is also
a table's hides it here as it would there. A text is NULL where blank, as
staging writes it. No dbt build here."""

import csv
import io
import math
import tempfile
from pathlib import Path

import duckdb
import pytest
from sqlglot import exp

from sas_lineage.translator.context import Context
from sas_lineage.translator.readers.proc_sql import _create
from sas_lineage.translator.steps import Statement, Step

BUS_TABLES = {
    "m": """\
id,g,n,s,d
1,A,10,x,2024-01-01
2,A,,y,
3,B,,,2024-01-05
4,B,,"  ",
5,C,7,abc,2024-02-01
6,C,3,"abc ",2024-01-01
7,C,3,ABC,2024-02-01
""",
    "l": """\
k1,k2,lv
1,a,L1
,a,L2
2,,L3
3,b,L4
""",
    "r": """\
k1,k2,rv
1,a,R1
,a,R2
2,,R3
4,c,R4
,a,R5
""",
}
BUS_CASES = [
    (
        "j01_inner",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 "
            "= r.k1"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j02_left",
        (
            "select l.lv, r.rv from ods.l as l left join ods.r as r on l.k1 "
            "= r.k1"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", "L4,"],
    ),
    (
        "j03_right",
        (
            "select l.lv, r.rv from ods.l as l right join ods.r as r on l.k1 "
            "= r.k1"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", ",R4"],
    ),
    (
        "j04_full_extra",
        (
            "select l.lv, r.rv from ods.l as l full join ods.r as r on l.k1 "
            "= r.k1 and l.k2 = r.k2 and r.rv ne 'R5'"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L3,R3", "L4,", ",R4", ",R5"],
    ),
    (
        "j05_or",
        (
            "select l.lv, r.rv from ods.l as l left join ods.r as r on l.k1 "
            "= r.k1 or l.k2 = r.k2"
        ),
        [
            "lv,rv",
            "L1,R1",
            "L1,R2",
            "L1,R5",
            "L2,R1",
            "L2,R2",
            "L2,R5",
            "L3,R3",
            "L4,",
        ],
    ),
    (
        "j06_not",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on not "
            "(l.k1 ne r.k1)"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j07_func",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on "
            "upcase(l.k2) = upcase(r.k2)"
        ),
        [
            "lv,rv",
            "L1,R1",
            "L1,R2",
            "L1,R5",
            "L2,R1",
            "L2,R2",
            "L2,R5",
            "L3,R3",
        ],
    ),
    (
        "j08_arith",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 "
            "+ 0 = r.k1"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j09_comma",
        (
            "select l.lv, r.rv from ods.l as l, ods.r as r where l.k1 = r.k1 "
            "and l.k2 = r.k2"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j10_three",
        (
            "select l.lv, r.rv, m.id as mid from ods.l as l inner join ods.r "
            "as r on l.k1 = r.k1 inner join ods.m as m on m.n = r.k1"
        ),
        [
            "lv,rv,mid",
            "L2,R2,2",
            "L2,R2,3",
            "L2,R2,4",
            "L2,R5,2",
            "L2,R5,3",
            "L2,R5,4",
        ],
    ),
    (
        "j11_self3",
        (
            "select x.id, y.id as yid from ods.m as x inner join ods.m as y "
            "on x.n = y.n and x.s = y.s and x.id < y.id"
        ),
        ["id,yid", "3,4"],
    ),
    (
        "j13_left_where",
        (
            "select l.lv from ods.l as l left join ods.r as r on l.k2 = r.k2 "
            "where r.rv is missing"
        ),
        ["lv", "L4"],
    ),
    (
        "j14_right2",
        (
            "select l.lv, r.rv from ods.l as l right join ods.r as r on l.k1 "
            "= r.k1 and l.k2 = r.k2"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", ",R4"],
    ),
    (
        "j16_comma_or",
        (
            "select l.lv, r.rv from ods.l as l, ods.r as r where l.k1 = r.k1 "
            "or l.k2 = r.k2"
        ),
        [
            "lv,rv",
            "L1,R1",
            "L1,R2",
            "L1,R5",
            "L2,R1",
            "L2,R2",
            "L2,R5",
            "L3,R3",
        ],
    ),
    (
        "j17_coal",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on "
            "coalesce(l.k1, -1) = coalesce(r.k1, -1)"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j19_mix",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 "
            "= r.k1 and l.k2 = 'a'"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5"],
    ),
    (
        "j20_mix2",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 "
            "= r.k1 and r.k2 < 'b'"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "j21_full_coal",
        (
            "select coalesce(l.k1, r.k1) as k, l.lv, r.rv from ods.l as l "
            "full join ods.r as r on l.k1 = r.k1"
        ),
        [
            "k,lv,rv",
            "1,L1,R1",
            ",L2,R2",
            ",L2,R5",
            "2,L3,R3",
            "3,L4,",
            "4,,R4",
        ],
    ),
    (
        "i02_notin_missing_list",
        (
            "select id from ods.m where n not in (select n from ods.m where "
            "g = 'A')"
        ),
        ["id", "5", "6", "7"],
    ),
    (
        "i03_in_nomiss",
        (
            "select id from ods.m where n in (select n from ods.m where g = "
            "'C')"
        ),
        ["id", "5", "6", "7"],
    ),
    (
        "i05a_in_empty",
        (
            "select id from ods.m where n in (select n from ods.m where id > "
            "100)"
        ),
        ["id"],
    ),
    (
        "i05b_notin_empty",
        (
            "select id from ods.m where n not in (select n from ods.m where "
            "id > 100)"
        ),
        ["id", "1", "2", "3", "4", "5", "6", "7"],
    ),
    (
        "i06_distinct",
        "select id from ods.m where id in (select distinct n from ods.m)",
        ["id", "3", "7"],
    ),
    (
        "i07_groupby",
        (
            "select id from ods.m where n in (select max(n) from ods.m group "
            "by g)"
        ),
        ["id", "1", "2", "3", "4", "5"],
    ),
    (
        "i08_join",
        (
            "select id from ods.m where n in (select x.n from ods.m as x "
            "inner join ods.m as y on x.id = y.id where y.g = 'B')"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "i10_corr",
        (
            "select id from ods.m as x where n in (select n from ods.m as y "
            "where y.id <> x.id)"
        ),
        ["id", "2", "3", "4", "6", "7"],
    ),
    (
        "i10b_corr_notin",
        (
            "select id from ods.m as x where n not in (select n from ods.m "
            "as y where y.id <> x.id)"
        ),
        ["id", "1", "5"],
    ),
    (
        "i11_two_or",
        (
            "select id from ods.m where n in (select n from ods.m where g = "
            "'C') or id in (select id from ods.m where g = 'A')"
        ),
        ["id", "1", "2", "5", "6", "7"],
    ),
    (
        "i11b_two_and",
        (
            "select id from ods.m where n in (select n from ods.m where g = "
            "'A') and s not in (select s from ods.m where g = 'B')"
        ),
        ["id", "1", "2"],
    ),
    (
        "i12_case",
        (
            "select id, case when n in (select n from ods.m where g = 'B') "
            "then 'y' else 'n' end as f from ods.m"
        ),
        ["id,f", "1,n", "2,y", "3,y", "4,y", "5,n", "6,n", "7,n"],
    ),
    (
        "i13_having",
        (
            "select g, count(*) as c from ods.m group by g having max(n) in "
            "(select n from ods.m where g = 'A')"
        ),
        ["g,c", "A,2", "B,2"],
    ),
    (
        "i14_not_in",
        (
            "select id from ods.m where not (n in (select n from ods.m where "
            "g = 'A'))"
        ),
        ["id", "5", "6", "7"],
    ),
    (
        "i14b_not_notin",
        (
            "select id from ods.m where not (n not in (select n from ods.m "
            "where g = 'A'))"
        ),
        ["id", "1", "2", "3", "4"],
    ),
    (
        "i17_text_in",
        (
            "select id from ods.m where s in (select s from ods.m where g = "
            "'B')"
        ),
        ["id", "3", "4"],
    ),
    (
        "i17b_text_notin",
        (
            "select id from ods.m where s not in (select s from ods.m where "
            "g = 'C')"
        ),
        ["id", "1", "2", "3", "4"],
    ),
    (
        "i20_qual",
        (
            "select x.id from ods.m as x where x.n in (select n from ods.m "
            "where g = 'C')"
        ),
        ["id", "5", "6", "7"],
    ),
    (
        "i21_union",
        (
            "select id from ods.m where n in (select n from ods.m where g = "
            "'C' union select n from ods.m where g = 'B')"
        ),
        ["id", "2", "3", "4", "5", "6", "7"],
    ),
    (
        "i22_func",
        (
            "select id from ods.m where coalesce(n, 0) in (select "
            "coalesce(n, 0) from ods.m where g = 'B')"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "i24_fromsub",
        (
            "select id from (select id, n from ods.m where id > 0) where n "
            "in (select n from ods.m where g = 'B')"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "i26_join_outer",
        (
            "select l.lv from ods.l as l inner join ods.r as r on l.k1 = "
            "r.k1 where l.k2 in (select k2 from ods.r where rv = 'R3')"
        ),
        ["lv", "L3"],
    ),
    (
        "i27_inner_user_names",
        (
            "select sas_in.id from ods.m as sas_in where sas_in.n in (select "
            "n from ods.m where g = 'B')"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "i28_cte_alias",
        (
            "select id from ods.m as sas_in_1 where n in (select n from "
            "ods.m where g = 'B')"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "i29_in_where_in",
        (
            "select id from ods.m where n in (select n from ods.m where id "
            "in (select id from ods.m where g = 'B'))"
        ),
        ["id", "2", "3", "4"],
    ),
    (
        "c01_where",
        "select id from ods.m where coalesce(s, '') = ''",
        ["id", "3", "4"],
    ),
    (
        "c02_ne",
        "select id from ods.m where coalesce(s, '') ne 'x'",
        ["id", "2", "3", "4", "5", "6", "7"],
    ),
    (
        "c03_on",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on "
            "coalesce(l.k2, '') = coalesce(r.k2, '')"
        ),
        [
            "lv,rv",
            "L1,R1",
            "L1,R2",
            "L1,R5",
            "L2,R1",
            "L2,R2",
            "L2,R5",
            "L3,R3",
        ],
    ),
    (
        "c04_group",
        (
            "select coalesce(s, '') as s2, count(*) as k from ods.m group by "
            "coalesce(s, '')"
        ),
        ["s2,k", "x,1", "y,1", ",2", "abc,2", "ABC,1"],
    ),
    (
        "c05_select",
        "select id, coalesce(s, '') as s2 from ods.m where id in (3, 4)",
        ["id,s2", "3,", "4,"],
    ),
    (
        "c06_case",
        (
            "select id, case when coalesce(s, '') = '' then 'blank' else "
            "'val' end as f from ods.m"
        ),
        [
            "id,f",
            "1,val",
            "2,val",
            "3,blank",
            "4,blank",
            "5,val",
            "6,val",
            "7,val",
        ],
    ),
    (
        "c07_in",
        "select id from ods.m where coalesce(s, '') in ('x', '')",
        ["id", "1", "3", "4"],
    ),
    (
        "c08_num",
        "select id from ods.m where coalesce(n, .) = .",
        ["id", "2", "3", "4"],
    ),
    (
        "c08b_lt",
        "select id from ods.m where coalesce(n, .) < 5",
        ["id", "2", "3", "4", "6", "7"],
    ),
    (
        "c09_group",
        (
            "select coalesce(n, .) as n2, count(*) as k from ods.m group by "
            "coalesce(n, .)"
        ),
        ["n2,k", "10,1", ",3", "7,1", "3,2"],
    ),
    (
        "c10_space",
        "select id from ods.m where coalesce(s, ' ') = ''",
        ["id", "3", "4"],
    ),
    (
        "c12_self",
        "select id from ods.m where coalesce(s, '') = coalesce(s, '')",
        ["id", "1", "2", "3", "4", "5", "6", "7"],
    ),
    (
        "c13_selfn",
        "select id from ods.m where coalesce(n, .) = coalesce(n, .)",
        ["id", "1", "2", "3", "4", "5", "6", "7"],
    ),
    (
        "c14_joinn",
        (
            "select l.lv, r.rv from ods.l as l inner join ods.r as r on "
            "coalesce(l.k1, .) = r.k1"
        ),
        ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
    ),
    (
        "c15_chain",
        "select id from ods.m where coalesce(s, s, '') = ''",
        ["id", "3", "4"],
    ),
    (
        "c16_notin",
        "select id from ods.m where coalesce(s, '') not in ('x', '')",
        ["id", "2", "5", "6", "7"],
    ),
    (
        "c17_having",
        (
            "select g, count(*) as k from ods.m group by g having "
            "coalesce(max(s), '') = ''"
        ),
        ["g,k", "B,2"],
    ),
    (
        "c18_isnull",
        "select id from ods.m where coalesce(s, '') is missing",
        ["id", "3", "4"],
    ),
    (
        "c19_nonmissing",
        "select id from ods.m where coalesce(s, '') is not missing",
        ["id", "1", "2", "5", "6", "7"],
    ),
    (
        "i10c_corr_ne",
        "select id from ods.m as x where n in "
        "(select n from ods.m as y where y.id ne x.id)",
        ["id", "2", "3", "4", "6", "7"],
    ),
    (
        "i10d_corr_notin_ne",
        "select id from ods.m as x where n not in "
        "(select n from ods.m as y where y.id ne x.id)",
        ["id", "1", "5"],
    ),
]

CLASH_TABLES = {
    "m": """\
id,n,sas_in_value
1,10,5
2,,
3,7,
4,3,3
""",
    "sas_in_1": """\
id,n
2,
4,3
9,7
""",
    "sas_in": """\
id,n
1,
2,10
""",
}
CLASH_CASES = [
    (
        "n01",
        (
            "select m.id from ods.m as m where m.n in (select n from "
            "ods.sas_in_1 where id < 5)"
        ),
        ["id", "2", "4"],
    ),
    (
        "n02",
        (
            "select m.id from ods.m as m inner join ods.sas_in_1 as q on "
            "m.id = q.id where m.n in (select n from ods.m where id = 4)"
        ),
        ["id", "4"],
    ),
    (
        "n03",
        (
            "select id from ods.m where sas_in_value in (select sas_in_value "
            "from ods.m where id = 2)"
        ),
        ["id", "2", "3"],
    ),
    (
        "n05",
        (
            "select a.id from ods.m as a inner join ods.sas_in as sas_in on "
            "a.id = sas_in.id where a.n in (select n from ods.sas_in_1 where "
            "id < 5)"
        ),
        ["id", "2"],
    ),
    (
        "n06",
        (
            "select id from ods.sas_in_1 where n in (select n from ods.m "
            "where id > 1) and id in (select id from ods.sas_in)"
        ),
        ["id", "2"],
    ),
    (
        "n07",
        (
            "select id from ods.m where n in (select n from ods.m where id > "
            "1) and n not in (select n from ods.sas_in_1 where id = 9)"
        ),
        ["id", "2", "4"],
    ),
]

CLASH_ONE_TABLES = {
    "m": """\
id,n
1,10
2,
3,7
""",
    "sas_in_1": """\
id,n
2,
4,3
9,7
""",
}
CLASH_ONE_CASES = [
    (
        "p03",
        "select id from ods.sas_in_1 where id in (select id from ods.m)",
        ["id", "2"],
    ),
]

HAVING_TABLES = {
    "m": """\
id,g,n
1,A,10
2,B,
3,B,7
""",
    "sas_in": """\
id,n
2,
4,3
9,7
""",
}
HAVING_CASES = [
    (
        "q01",
        "select g from ods.m group by g having n > 3",
        ["g", "A", "B"],
    ),
    (
        "q02",
        "select id from ods.m where n in (select n from ods.sas_in)",
        ["id", "2", "3"],
    ),
]


WORLDS = {
    "bus": (BUS_TABLES, BUS_CASES),
    "clash": (CLASH_TABLES, CLASH_CASES),
    "clash_one": (CLASH_ONE_TABLES, CLASH_ONE_CASES),
    "having": (HAVING_TABLES, HAVING_CASES),
}
CASES = [
    pytest.param(world, name, query, want, id=f"{world}-{name}")
    for world, (_, cases) in WORLDS.items()
    for name, query, want in cases
]


def connect(tables):
    con = duckdb.connect()
    for name, text in tables.items():
        con.execute(
            f"create table {name} as select * from read_csv(?, header=true)",
            [_file(name, text)],
        )
        columns = con.execute(f"describe {name}").fetchall()
        for column, kind, *_ in columns:
            if kind == "VARCHAR":
                con.execute(
                    f"update {name} set {column} = nullif(rtrim({column}), '')"
                )
    return con


def _file(name, text):
    folder = Path(tempfile.mkdtemp())
    path = folder / f"{name}.csv"
    path.write_text(text)
    return str(path)


def sql_of(query):
    statement = Statement("a.sas", 0, 1, 1, f"create table mi.x as {query}")
    step = _create(statement, Context())
    assert isinstance(step, Step), step
    tree = step.tree.copy()
    for table in tree.find_all(exp.Table):
        table.set("db", None)
    return tree.sql(dialect="duckdb")


def same(got, want):
    if want == "":
        return got is None
    if got is None:
        return False
    try:
        return math.isclose(float(got), float(want), rel_tol=1e-9)
    except ValueError:
        return str(got).rstrip() == want


@pytest.mark.parametrize("world, name, query, want", CASES)
def test_the_rows_are_the_rows_sas_gives(world, name, query, want):
    con = connect(WORLDS[world][0])
    got = con.execute(sql_of(query)).fetchall()
    con.close()
    expected = list(csv.reader(io.StringIO("\n".join(want[1:]))))
    if not want[1:]:
        expected = []
    assert len(got) == len(expected), (got, expected)
    left = list(expected)
    for row in got:
        for candidate in left:
            if len(candidate) == len(row) and all(
                same(g, w) for g, w in zip(row, candidate)
            ):
                left.remove(candidate)
                break
        else:
            raise AssertionError(f"{row} is not in {expected}")
    for row in got:
        assert "" not in row, row
        assert not any(
            isinstance(v, float) and not math.isfinite(v) for v in row
        )
