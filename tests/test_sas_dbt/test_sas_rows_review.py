"""About 150 small queries, each compared with the rows SAS gives.

The rows were worked out by hand from SAS's rules (a missing value is lower
than every other and equal to another missing one, a comparison is true or
false, a blank text is missing, trailing blanks do not count, a division by
zero gives a missing value), never from our output. One folder holds every
query as a target of one PROC SQL, builds once on DuckDB and each final table
is checked with `matches_sas`.
"""

import pytest

from .conftest import check_sas

T = """\
id,a,b,s,u,g,d,ts
1,1,2,x,X,A,2024-01-31,2024-03-01 10:00:00
2,,2,,,B,,
3,5,," x",y,A,2024-02-29,2024-03-01 09:59:59
4,,,abc,abc,B,2023-12-31,2024-03-01 10:00:01
5,0,0,X,x,A,2024-03-15,2024-03-02 00:00:00
6,-2,3,"x ",x,C,2024-02-10,2024-02-29 23:59:59
"""
U = """\
id,s,u,n
1,x,x,1
2,"   ",,2
3,,"   ",3
4,"ab ",ab,4
"""
LEFT = "k1,k2,lv\n1,a,L1\n,a,L2\n2,,L3\n3,b,L4\n"
RIGHT = "k1,k2,rv\n1,a,R1\n,a,R2\n2,,R3\n4,c,R4\n,a,R5\n"
NAMES = "ne,eq,contains,date\n1,2,3,2024-01-01\n0,0,0,2023-01-01\n"
DATA = {"t": T, "t2": U, "l": LEFT, "r": RIGHT, "w": NAMES}

CASES: dict[str, tuple[str, list[str]]] = {}


def case(name, query, expected):
    CASES[name] = (query, expected)


# basic
case("c01_lt", "select id from ods.t where a < 1", ["id", "2", "4", "5", "6"])
case("c02_le", "select id from ods.t where a <= 0", ["id", "2", "4", "5", "6"])
case("c03_gt", "select id from ods.t where a > 0", ["id", "1", "3"])
case("c04_ge", "select id from ods.t where a >= 1", ["id", "1", "3"])
case("c05_eqcols", "select id from ods.t where a = b", ["id", "4", "5"])
case(
    "c06_necols",
    "select id from ods.t where a ne b",
    ["id", "1", "2", "3", "6"],
)
case("c07_ltcols", "select id from ods.t where a < b", ["id", "1", "2", "6"])
case("c08_gecols", "select id from ods.t where a >= b", ["id", "3", "4", "5"])
case(
    "c09_between",
    "select id from ods.t where a between -2 and 1",
    ["id", "1", "5", "6"],
)
case(
    "c10_notbetween",
    "select id from ods.t where a not between -2 and 1",
    ["id", "2", "3", "4"],
)
case("c11_in", "select id from ods.t where a in (1,5)", ["id", "1", "3"])
case(
    "c12_notin",
    "select id from ods.t where a not in (1,5)",
    ["id", "2", "4", "5", "6"],
)
case("c13_not", "select id from ods.t where not (a < 1)", ["id", "1", "3"])
case(
    "c14_or",
    "select id from ods.t where a < 1 or b > 2",
    ["id", "2", "4", "5", "6"],
)
case(
    "c15_nest",
    ("select id from ods.t where (a < 1 and b > 0) or not (b = .)"),
    ["id", "1", "2", "5", "6"],
)
case(
    "c16_case_noelse",
    "select id, case when a < 1 then 1 end as f from ods.t",
    ["id,f", "1,", "2,1", "3,", "4,1", "5,1", "6,1"],
)
case(
    "c17_case_text_noelse",
    ("select id, case when a > 0 then 'pos' end as f from ods.t"),
    ["id,f", "1,pos", "2,", "3,pos", "4,", "5,", "6,"],
)
case(
    "c18_case_missing_first",
    (
        "select id, case when a is missing then 0 when a < 1 then"
        " 1 else 2 end as f from ods.t"
    ),
    ["id,f", "1,2", "2,0", "3,2", "4,0", "5,1", "6,1"],
)
case(
    "c19_case_text",
    (
        "select id, case when s = 'x' then 'one' when s = '' then"
        " 'blank' else 'other' end as f from ods.t"
    ),
    ["id,f", "1,one", "2,blank", "3,other", "4,other", "5,other", "6,one"],
)
case("c20_text_eq", "select id from ods.t where s = 'x'", ["id", "1", "6"])
case(
    "c21_text_cols", "select id from ods.t where s = u", ["id", "2", "4", "6"]
)
case(
    "c21b_text_ne_cols",
    "select id from ods.t where s ne u",
    ["id", "1", "3", "5"],
)
case("c22_blank", "select id from ods.t where s = ' '", ["id", "2"])
case(
    "c23_text_lt",
    "select id from ods.t where s < 'b'",
    ["id", "2", "3", "4", "5"],
)
case(
    "c24_text_gt", "select id from ods.t where s > 'a'", ["id", "1", "4", "6"]
)
case(
    "c25_text_in",
    "select id from ods.t where s in ('x','abc')",
    ["id", "1", "4", "6"],
)
case(
    "c26_text_notin",
    "select id from ods.t where s not in ('x','abc')",
    ["id", "2", "3", "5"],
)
case("c27_like", "select id from ods.t where s like 'x%'", ["id", "1", "6"])
case(
    "c28_notlike",
    "select id from ods.t where s not like 'x%'",
    ["id", "2", "3", "4", "5"],
)
case(
    "c29_contains",
    "select id from ods.t where s contains 'x'",
    ["id", "1", "3", "6"],
)
case(
    "c30_upcase",
    "select id from ods.t where upcase(s) = 'X'",
    ["id", "1", "5", "6"],
)
case(
    "c31_between_text",
    "select id from ods.t where s between 'a' and 'b'",
    ["id", "4"],
)
case(
    "c32_text_ne",
    "select id from ods.t where s ne 'x'",
    ["id", "2", "3", "4", "5"],
)
case(
    "c33_mixed",
    "select id from ods.t where a < 1 and s ne 'x'",
    ["id", "2", "4", "5"],
)
case("c34_like_us", "select id from ods.t where s like 'a_c'", ["id", "4"])
case(
    "c35_plus",
    "select id, a + b as t from ods.t",
    ["id,t", "1,3", "2,", "3,", "4,", "5,0", "6,1"],
)
case(
    "c36_isnotmissing",
    "select id from ods.t where a is not missing and a > 0",
    ["id", "1", "3"],
)
case(
    "c37_notin_paren",
    "select id from ods.t where not (a in (1, 5))",
    ["id", "2", "4", "5", "6"],
)
case(
    "c40_aggs",
    (
        "select count(a) as n, count(*) as m, count(distinct a) "
        "as dn, sum(a) as sm, avg(a) as av, min(a) as mn, max(a) "
        "as mx from ods.t"
    ),
    ["n,m,dn,sm,av,mn,mx", "4,6,4,4,1,-2,5"],
)
case(
    "c41_groupmissing",
    (
        "select g, sum(a) as sm, count(a) as n, avg(a) as av, "
        "min(a) as mn, max(a) as mx from ods.t group by g"
    ),
    ["g,sm,n,av,mn,mx", "A,6,3,2,0,5", "B,,0,,,", "C,-2,1,-2,-2,-2"],
)
case(
    "c42_norows",
    (
        "select count(*) as n, count(a) as k, sum(a) as sm, "
        "max(a) as mx from ods.t where a > 100"
    ),
    ["n,k,sm,mx", "0,0,,"],
)
case(
    "c43_having_gt",
    ("select g, count(*) as n from ods.t group by g having sum(a) > 3"),
    ["g,n", "A,3"],
)
case(
    "c43b_having_lt",
    ("select g, count(*) as n from ods.t group by g having sum(a) < 3"),
    ["g,n", "B,2", "C,1"],
)
case(
    "c44_rowfn",
    ("select id, max(a,b) as hi, min(a,b) as lo, sum(a,b) as t from ods.t"),
    [
        "id,hi,lo,t",
        "1,2,1,3",
        "2,2,2,2",
        "3,5,5,5",
        "4,,,",
        "5,0,0,0",
        "6,3,-2,1",
    ],
)
case(
    "c44b_rowfn3",
    "select id, max(a,b,0) as hi, min(a,b,0) as lo from ods.t",
    ["id,hi,lo", "1,2,0", "2,2,0", "3,5,0", "4,0,0", "5,0,0", "6,3,-2"],
)
case(
    "c45_remerge",
    "select id, a - avg(a) as dev from ods.t",
    ["id,dev", "1,0", "2,", "3,4", "4,", "5,-1", "6,-3"],
)
case(
    "c46_remerge_grp",
    "select id, g, sum(a) as sm from ods.t group by g",
    ["id,g,sm", "1,A,6", "2,B,", "3,A,6", "4,B,", "5,A,6", "6,C,-2"],
)
case(
    "c47_calc",
    (
        "select g, sum(a) as sa, calculated sa * 2 as d from "
        "ods.t group by g having calculated sa > 3"
    ),
    ["g,sa,d", "A,6,12"],
)
case(
    "c47b_calc_where",
    (
        "select id, a * 2 as dbl, calculated dbl + 1 as e from "
        "ods.t where calculated dbl < 1"
    ),
    ["id,dbl,e", "2,,", "4,,", "5,0,1", "6,-4,-3"],
)
case(
    "c48_distinct",
    "select distinct a from ods.t",
    ["a", "1", "", "5", "0", "-2"],
)
case(
    "c48b_distinct_text",
    "select distinct s from ods.t where id <> 3",
    ["s", "x", "", "abc", "X"],
)
case(
    "c49_countdistinct_text",
    (
        "select count(distinct s) as dn, count(s) as n, count(*) "
        "as m from ods.t where id <> 3"
    ),
    ["dn,n,m", "3,4,5"],
)
case(
    "c50_div",
    (
        "select id, a / b as q, a / 0 as z, 1 / (b - b) as w from"
        " ods.t where id <> 6"
    ),
    ["id,q,z,w", "1,0.5,,", "2,,,", "3,,,", "4,,,", "5,,,"],
)
case(
    "c51_pow",
    (
        "select id, a ** 2 as sq, -a ** 2 as ng, a ** 0.5 as r, a"
        " ** -1 as inv from ods.t where a is not missing"
    ),
    [
        "id,sq,ng,r,inv",
        "1,1,-1,1,1",
        "3,25,-25,2.23606797749979,0.2",
        "5,0,0,0,",
        "6,4,-4,,-0.5",
    ],
)
case(
    "c60_date_lt",
    "select id from ods.t where d < '01FEB2024'd",
    ["id", "1", "2", "4"],
)
case(
    "c61_date_ge",
    "select id from ods.t where d >= '29FEB2024'd",
    ["id", "3", "5"],
)
case(
    "c62_date_ne",
    "select id from ods.t where d ne '31JAN2024'd",
    ["id", "2", "3", "4", "5", "6"],
)
case(
    "c63_date_arith",
    "select id, d + 30 as p, d - '01JAN2024'd as n from ods.t",
    [
        "id,p,n",
        "1,2024-03-01,30",
        "2,,",
        "3,2024-03-30,59",
        "4,2024-01-30,-1",
        "5,2024-04-14,74",
        "6,2024-03-11,40",
    ],
)
case(
    "c64_ym",
    "select id, year(d) as y, month(d) as m from ods.t",
    [
        "id,y,m",
        "1,2024,1",
        "2,,",
        "3,2024,2",
        "4,2023,12",
        "5,2024,3",
        "6,2024,2",
    ],
)
case(
    "c64b_month_lt",
    "select id from ods.t where month(d) < 2",
    ["id", "1", "2"],
)
case(
    "c65_intnx_b",
    "select id, intnx('month', d, 1) as x from ods.t",
    [
        "id,x",
        "1,2024-02-01",
        "2,",
        "3,2024-03-01",
        "4,2024-01-01",
        "5,2024-04-01",
        "6,2024-03-01",
    ],
)
case(
    "c65_intnx_e",
    "select id, intnx('month', d, 1, 'e') as x from ods.t",
    [
        "id,x",
        "1,2024-02-29",
        "2,",
        "3,2024-03-31",
        "4,2024-01-31",
        "5,2024-04-30",
        "6,2024-03-31",
    ],
)
case(
    "c65_intnx_s",
    "select id, intnx('month', d, 1, 's') as x from ods.t",
    [
        "id,x",
        "1,2024-02-29",
        "2,",
        "3,2024-03-29",
        "4,2024-01-31",
        "5,2024-04-15",
        "6,2024-03-10",
    ],
)
case(
    "c65_intnx_ys",
    (
        "select id, intnx('year', d, 1, 's') as x, intnx('year', "
        "d, 1) as y, intnx('year', d, 0, 'e') as z from ods.t "
        "where id in (3,4)"
    ),
    [
        "id,x,y,z",
        "3,2025-02-28,2025-01-01,2024-12-31",
        "4,2024-12-31,2024-01-01,2023-12-31",
    ],
)
case(
    "c65_intnx_q",
    (
        "select id, intnx('qtr', d, 0, 'b') as x, intnx('qtr', d,"
        " 0, 'e') as y from ods.t where d is not missing"
    ),
    [
        "id,x,y",
        "1,2024-01-01,2024-03-31",
        "3,2024-01-01,2024-03-31",
        "4,2023-10-01,2023-12-31",
        "5,2024-01-01,2024-03-31",
        "6,2024-01-01,2024-03-31",
    ],
)
case(
    "c65_intnx_back",
    (
        "select id, intnx('month', d, -1, 'e') as x from ods.t "
        "where d is not missing"
    ),
    [
        "id,x",
        "1,2023-12-31",
        "3,2024-01-31",
        "4,2023-11-30",
        "5,2024-02-29",
        "6,2024-01-31",
    ],
)
case(
    "c65_intnx_day",
    ("select id, intnx('day', d, 5) as x from ods.t where id = 1"),
    ["id,x", "1,2024-02-05"],
)
case(
    "c66_intck",
    (
        "select id, intck('month', '31JAN2024'd, d) as m, "
        "intck('year', '31DEC2023'd, d) as y, intck('qtr', "
        "'31DEC2023'd, d) as q, intck('day', '31DEC2023'd, d) as "
        "dd from ods.t where d is not missing"
    ),
    [
        "id,m,y,q,dd",
        "1,0,1,1,31",
        "3,1,1,1,60",
        "4,-1,0,0,0",
        "5,2,1,1,75",
        "6,1,1,1,41",
    ],
)
case(
    "c67_today",
    "select id from ods.t where d < today()",
    ["id", "1", "2", "3", "4", "5", "6"],
)
case(
    "c68_dt",
    "select id from ods.t where ts >= '01MAR2024:10:00:00'dt",
    ["id", "1", "4", "5"],
)
case(
    "c68b_dt_lt",
    "select id from ods.t where ts < '01MAR2024:10:00:00'dt",
    ["id", "2", "3", "6"],
)
case("c69_date_missing", "select id from ods.t where d = .", ["id", "2"])
case(
    "c69b_date_ismissing",
    "select id from ods.t where d is not missing",
    ["id", "1", "3", "4", "5", "6"],
)
case(
    "j1_inner2",
    (
        "select l.lv, r.rv from ods.l as l inner join ods.r as r "
        "on l.k1 = r.k1 and l.k2 = r.k2"
    ),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
)
case(
    "j2_left",
    (
        "select l.lv, r.rv from ods.l as l left join ods.r as r "
        "on l.k1 = r.k1 and l.k2 = r.k2"
    ),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", "L4,"],
)
case(
    "j3_right",
    (
        "select l.lv, r.rv from ods.l as l right join ods.r as r "
        "on l.k1 = r.k1 and l.k2 = r.k2"
    ),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", ",R4"],
)
case(
    "j4_full",
    (
        "select l.lv, r.rv from ods.l as l full join ods.r as r "
        "on l.k1 = r.k1 and l.k2 = r.k2"
    ),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3", "L4,", ",R4"],
)
case(
    "j5_one_key",
    ("select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 = r.k1"),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
)
case(
    "j6_ltjoin",
    ("select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k1 < r.k1"),
    ["lv,rv", "L1,R3", "L1,R4", "L2,R1", "L2,R3", "L2,R4", "L3,R4", "L4,R4"],
)
case(
    "j7_text_key",
    ("select l.lv, r.rv from ods.l as l inner join ods.r as r on l.k2 = r.k2"),
    ["lv,rv", "L1,R1", "L1,R2", "L1,R5", "L2,R1", "L2,R2", "L2,R5", "L3,R3"],
)
case(
    "j8_full_coalesce",
    (
        "select coalesce(l.k1, r.k1) as k, l.lv, r.rv from ods.l "
        "as l full join ods.r as r on l.k1 = r.k1"
    ),
    ["k,lv,rv", "1,L1,R1", ",L2,R2", ",L2,R5", "2,L3,R3", "3,L4,", "4,,R4"],
)
case(
    "j9_where_after",
    (
        "select l.lv, r.rv from ods.l as l left join ods.r as r "
        "on l.k1 = r.k1 where r.rv is missing"
    ),
    ["lv,rv", "L4,"],
)
case(
    "j10_comma",
    ("select l.lv, r.rv from ods.l as l, ods.r as r where l.k1 = r.k1"),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
)
case(
    "j11_comma_two_keys",
    (
        "select l.lv, r.rv from ods.l as l, ods.r as r "
        "where l.k1 = r.k1 and l.k2 = r.k2"
    ),
    ["lv,rv", "L1,R1", "L2,R2", "L2,R5", "L3,R3"],
)
case(
    "j12_three_tables",
    (
        "select l.lv, r.rv, w.rv as rv2 from ods.l as l inner join ods.r "
        "as r on l.k1 = r.k1 inner join ods.r as w on r.k1 = w.k1"
    ),
    [
        "lv,rv,rv2",
        "L1,R1,R1",
        "L2,R2,R2",
        "L2,R2,R5",
        "L2,R5,R2",
        "L2,R5,R5",
        "L3,R3,R3",
    ],
)
case(
    "j13_text_key_left",
    ("select l.lv, r.rv from ods.l as l left join ods.r as r on l.k2 = r.k2"),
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
)
case(
    "n1_names",
    "select ne, eq, contains, date from ods.w where ne > 0",
    ["ne,eq,contains,date", "1,2,3,2024-01-01"],
)
case(
    "n2_names_q",
    (
        "select w.ne, w.date from ods.w as w where w.date >= "
        "'01JAN2024'd and w.eq = 2"
    ),
    ["ne,date", "1,2024-01-01"],
)
case(
    "s1_strings",
    (
        "select id, 'a ne b' as t1, \"x | y\" as t2, 'it''s' as t3,"
        " \"it's\" as t4, 'it\"s' as t5, '100%' as t6 from ods.t "
        "where id = 1"
    ),
    ["id,t1,t2,t3,t4,t5,t6", '1,a ne b,x | y,it\'s,it\'s,"it""s",100%'],
)
case(
    "s2_amp",
    ("select id, '&sysdate' as t1, '%str(x)' as t2 from ods.t where id = 1"),
    ["id,t1,t2", "1,&sysdate,%str(x)"],
)
case(
    "s3_comment",
    "select id /* a ne b */ from ods.t where /* x */ id = 2",
    ["id", "2"],
)
case(
    "p01_prec_and",
    "select id from ods.t where a < 1 and b > 0",
    ["id", "2", "6"],
)
case(
    "p02_prec_and2", "select id from ods.t where b = 2 and a < 1", ["id", "2"]
)
case(
    "p03_prec_not",
    "select id from ods.t where not a < 1 and b = 2",
    ["id", "1"],
)
case(
    "p04_prec_case",
    (
        "select id, case when a < 1 and b > 0 then 'y' else 'n' "
        "end as f from ods.t"
    ),
    ["id,f", "1,n", "2,y", "3,n", "4,n", "5,n", "6,y"],
)
case(
    "p05_prec_having",
    ("select g from ods.t group by g having sum(a) < 3 and count(*) > 1"),
    ["g", "B"],
)
case(
    "p06_prec_or_and",
    "select id from ods.t where a > 3 or a < 1 and b = 3",
    ["id", "3", "6"],
)
case(
    "p07_join_prec",
    (
        "select x.id, y.id as y from ods.t as x inner join ods.t "
        "as y on x.a < 1 and x.id = y.id"
    ),
    ["id,y", "2,2", "4,4", "5,5", "6,6"],
)
case(
    "p08_not_and",
    "select id from ods.t where not (a < 1 and b = 2)",
    ["id", "1", "3", "4", "5", "6"],
)
case(
    "q01_div_col",
    "select id, a / b as q from ods.t where id in (1,6)",
    ["id,q", "1,0.5", "6,-0.6666666666666666"],
)
case(
    "q02_pow_col",
    "select id, a ** b as r from ods.t",
    ["id,r", "1,1", "2,", "3,", "4,", "5,1", "6,-8"],
)
case(
    "q03_pow_neg",
    ("select id, 2 ** -1 as r, a ** 2 ** 2 as s from ods.t where id = 6"),
    ["id,r,s", "6,0.5,16"],
)
case(
    "q04_div_missing_lit",
    "select id, a / . as r from ods.t where id = 1",
    ["id,r", "1,"],
)
case("q05_eq_missing_date", "select id from ods.t where d <= .", ["id", "2"])
case(
    "q06_ge_missing",
    "select id from ods.t where d >= .",
    ["id", "1", "2", "3", "4", "5", "6"],
)
case(
    "q07_gt_missing",
    "select id from ods.t where d > .",
    ["id", "1", "3", "4", "5", "6"],
)
case(
    "q10_time",
    "select id from ods.t where a * 3600 >= '01:00't",
    ["id", "1", "3"],
)
case(
    "q11_calc_shadow",
    ("select id, a * 2 as b, calculated b + 1 as c from ods.t where b > 0"),
    ["id,b,c", "1,2,3", "2,,", "6,-4,-3"],
)
case(
    "q12_value_cmp",
    "select id, a = b as e from ods.t",
    ["id,e", "1,0", "2,0", "3,0", "4,1", "5,1", "6,0"],
)
case(
    "q13_in_text_blank",
    "select id from ods.t where s in ('x', ' ')",
    ["id", "1", "2", "6"],
)
case(
    "q14_str_ops",
    (
        "select id, 'a ** b' as t1, 'x is missing' as t2, "
        "'calculated x' as t3, 'what?' as t4 from ods.t where id "
        "= 1"
    ),
    ["id,t1,t2,t3,t4", "1,a ** b,x is missing,calculated x,what?"],
)
case(
    "q15_str_comment_ops",
    (
        "select id /* ne ** calculated */ from ods.t where id = 1"
        " /* is missing */"
    ),
    ["id", "1"],
)
case(
    "q16_names",
    "select ne, eq, date from ods.w where ne > 0",
    ["ne,eq,date", "1,2,2024-01-01"],
)
case(
    "q17_names_q",
    (
        "select w.ne, w.date from ods.w as w where w.date >= "
        "'01JAN2024'd and w.eq = 2"
    ),
    ["ne,date", "1,2024-01-01"],
)
case("q18_names_cmp", "select ne from ods.w where ne ne eq", ["ne", "1"])
case(
    "q19_remerge_where",
    "select id, avg(a) as m from ods.t where id > 2",
    ["id,m", "3,1", "4,1", "5,1", "6,1"],
)
case(
    "q20_rowsum_text",
    "select id, sum(a, b, 10) as t from ods.t where id <= 2",
    ["id,t", "1,13", "2,12"],
)
case(
    "q21_distinct_multi",
    "select distinct g, a from ods.t",
    ["g,a", "A,1", "B,", "A,5", "A,0", "C,-2"],
)
case(
    "q22_order_calc",
    ("select id, a * 2 as dbl from ods.t order by calculated dbl"),
    ["id,dbl", "1,2", "2,", "3,10", "4,", "5,0", "6,-4"],
)
case(
    "q23_group_calc",
    ("select a * 2 as dbl, count(*) as n from ods.t group by calculated dbl"),
    ["dbl,n", "2,1", ",2", "10,1", "0,1", "-4,1"],
)
case(
    "q24_text_ne_missing",
    "select id from ods.t where u ne 'x'",
    ["id", "1", "2", "3", "4"],
)
case("q25_text_lt_cols", "select id from ods.t where s < u", ["id", "3", "5"])
case(
    "q26_not_missing_text_cmp",
    "select id from ods.t where s > ''",
    ["id", "1", "3", "4", "5", "6"],
)
case(
    "q27_not_in_blank",
    "select id from ods.t where s not in ('x', ' ')",
    ["id", "3", "4", "5"],
)
case(
    "q28_sum_distinct",
    ("select sum(distinct a) as s, count(distinct g) as n from ods.t"),
    ["s,n", "4,3"],
)
case(
    "q29_unary_minus",
    ("select id, -a as n, a - -1 as m from ods.t where id in (2,3)"),
    ["id,n,m", "2,,", "3,-5,6"],
)
case(
    "q30_mod",
    "select id, mod(a, 2) as m from ods.t where id = 3",
    ["id,m", "3,1"],
)
case(
    "e1_blank_eq",
    "select id from ods.t2 where s = u",
    ["id", "1", "2", "3", "4"],
)
case(
    "e2_blank_group",
    "select s, count(*) as n from ods.t2 group by s",
    ["s,n", "x,1", ",2", "ab,1"],
)
case(
    "e3_blank_distinct",
    "select distinct s from ods.t2",
    ["s", "x", '""', "ab"],
)
case(
    "e4_blank_join",
    (
        "select a.id, b.id as bid from ods.t2 as a inner join "
        "ods.t2 as b on a.s = b.u"
    ),
    ["id,bid", "1,1", "2,2", "2,3", "3,2", "3,3", "4,4"],
)
case(
    "e5_concat_trim",
    "select id, trim(s) || '-' || trim(u) as j from ods.t2",
    ["id,j", "1,x-x", '2," - "', '3," - "', "4,ab-ab"],
)
case("e6_blank_ne", "select id from ods.t2 where s ne u", ["id"])
case(
    "e7_count",
    ("select count(s) as n, count(distinct s) as dn from ods.t2"),
    ["n,dn", "2,2"],
)
case(
    "r01_date_col",
    "select date from ods.w",
    ["date", "2024-01-01", "2023-01-01"],
)
case("r02_eq_col", "select eq from ods.w where eq > 0", ["eq", "2"])
case("r03_ne_col", "select w.ne from ods.w as w where w.ne > 0", ["ne", "1"])
case(
    "r04_date_between",
    ("select id from ods.t where d between '01JAN2024'd and '29FEB2024'd"),
    ["id", "1", "3", "6"],
)
case(
    "r05_date_notbetween",
    ("select id from ods.t where d not between '01JAN2024'd and '29FEB2024'd"),
    ["id", "2", "4", "5"],
)
case(
    "r06_sub_gt",
    ("select id from ods.t where a > (select avg(a) from ods.t)"),
    ["id", "3"],
)
case(
    "r07_sub_lt",
    ("select id from ods.t where a < (select min(a) from ods.t)"),
    ["id", "2", "4"],
)
case(
    "r09_coalesce_text",
    "select id, coalesce(s, 'none') as c from ods.t2",
    ["id,c", "1,x", "2,none", "3,none", "4,ab"],
)
case(
    "r10_coalesce_cmp",
    "select id from ods.t where coalesce(a, 0) < 1",
    ["id", "2", "4", "5", "6"],
)
case(
    "r12_count_remerge",
    "select id, count(*) as n from ods.t",
    ["id,n", "1,6", "2,6", "3,6", "4,6", "5,6", "6,6"],
)
case(
    "r13_sum_over_count",
    ("select sum(a) / count(a) as m, sum(a) / count(s) as k from ods.t"),
    ["m,k", "1,0.8"],
)
case(
    "r14_div_in_sum",
    "select sum(a / b) as t from ods.t",
    ["t", "-0.1666666666666666"],
)
case(
    "r15_substr_blank",
    "select id from ods.t where substr(s, 1, 1) = 'x'",
    ["id", "1", "6"],
)
case(
    "r16_or_text",
    "select id from ods.t where s = 'x' or s = ''",
    ["id", "1", "2", "6"],
)
case("r17_neg_cmp", "select id from ods.t where -a > 0", ["id", "6"])
case(
    "r18_a_plus",
    "select id from ods.t where a + 1 < 2",
    ["id", "2", "4", "5", "6"],
)
case(
    "r20_case_in_where",
    ("select id from ods.t where case when a < 1 then 1 else 0 end = 1"),
    ["id", "2", "4", "5", "6"],
)
case(
    "r21_between_cols",
    "select id from ods.t where a between b - 3 and b",
    ["id", "1", "4", "5"],
)
case(
    "r22_in_missing_text",
    "select id from ods.t where s in ('x', '')",
    ["id", "1", "2", "6"],
)
case(
    "r23_group_alias",
    ("select a * 2 as dbl, count(*) as n from ods.t group by dbl"),
    ["dbl,n", "2,1", ",2", "10,1", "0,1", "-4,1"],
)
case(
    "r24_group_plain",
    ("select a * 2 as dbl, count(*) as n from ods.t group by a * 2"),
    ["dbl,n", "2,1", ",2", "10,1", "0,1", "-4,1"],
)
case(
    "r25_group_ordinal",
    "select a * 2 as dbl, count(*) as n from ods.t group by 1",
    ["dbl,n", "2,1", ",2", "10,1", "0,1", "-4,1"],
)

# A missing text is NULL: read, and made by the query.
case(
    "m1_made_text",
    "select id, ' ' as blank, substr(s, 2, 1) as ch, trim(s) as tr, "
    "trim(s) || trim(u) as j, coalesce(s, ' ') as c, "
    "case when a < 1 then ' ' else s end as k from ods.t",
    [
        "id,blank,ch,tr,j,c,k",
        "1,,,x,xX,x,x",
        "2,,,,,,",
        '3,,x," x"," xy"," x"," x"',
        "4,,b,abc,abcabc,abc,",
        "5,,,X,Xx,X,",
        "6,,,x,xx,x,",
    ],
)
case(
    "m2_read_all",
    "select * from ods.t2",
    ["id,s,u,n", "1,x,x,1", "2,,,2", "3,,,3", "4,ab,ab,4"],
)
case(
    "m3_read_unproven",
    "select id, s from ods.t2",
    ["id,s", "1,x", "2,", "3,", "4,ab"],
)
case(
    "m4_read_text",
    "select id, s from ods.t2 where s ne 'q'",
    ["id,s", "1,x", "2,", "3,", "4,ab"],
)

# `in (select ...)` with a missing value in the list or on the left.
case(
    "i1_not_in_same_name",
    "select id from ods.t where a not in "
    "(select a from ods.t where id in (1, 3))",
    ["id", "2", "4", "5", "6"],
)
case(
    "i2_not_in_missing_member",
    "select id from ods.t where a not in (select b from ods.t)",
    ["id", "1", "3", "6"],
)
case(
    "i3_in_missing_member",
    "select id from ods.t where a in (select b from ods.t)",
    ["id", "2", "4", "5"],
)
case(
    "i4_text_not_in_select",
    "select id from ods.t where s not in (select u from ods.t2)",
    ["id", "3", "4", "5"],
)
case(
    "i5_text_in_select",
    "select id from ods.t where s in (select u from ods.t2)",
    ["id", "1", "2", "6"],
)
case(
    "i6_not_not_in_select",
    "select id from ods.t where not (a not in (select b from ods.t))",
    ["id", "2", "4", "5"],
)

# Where SQL gives NaN, inf or an error, SAS gives a missing value.
case(
    "n5_no_answer",
    "select id, (-2) ** 0.5 as r, 0 ** -1 as i, sqrt(a) as sq, "
    "mod(a, 0) as m, a / 0 as z, a ** b as p from ods.t "
    "where id in (1, 3, 5, 6)",
    [
        "id,r,i,sq,m,z,p",
        "1,,,1,,,1",
        "3,,,2.23606797749979,,,",
        "5,,,0,,,1",
        "6,,,,,,-8",
    ],
)

case(
    "i7_qualified_not_in_select",
    "select x.id from ods.t as x where x.a not in (select b from ods.t)",
    ["id", "1", "3", "6"],
)

case(
    "i8_list_as_cte_not_in",
    (
        "select l.lv from ods.l as l where l.k1 not in "
        "(select r.k1 from ods.r as r)"
    ),
    ["lv", "L4"],
)
case(
    "i9_list_as_cte_in",
    "select l.lv from ods.l as l where l.k1 in (select r.k1 from ods.r as r)",
    ["lv", "L1", "L2", "L3"],
)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("review_folder")
    (folder / "code").mkdir()
    program = "libname ods '/data/ods';\nlibname mi '/data/mi';\n\nproc sql;\n"
    for name, (query, _) in CASES.items():
        program += f"create table mi.{name} as\n{query};\n"
    (folder / "code" / "main.sas").write_text(program + "quit;\n")
    inputs = folder / "sas_check" / "input"
    inputs.mkdir(parents=True)
    for name, text in DATA.items():
        (inputs / f"ods.{name}.csv").write_text(text)
    expected = folder / "sas_check" / "expected"
    expected.mkdir()
    for name, (_, lines) in CASES.items():
        (expected / f"{name}.csv").write_text("\n".join(lines) + "\n")
    work = tmp_path_factory.mktemp("review_work")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


def _passes(built, name):
    return built.results.get(name, ("no model", ""))[0] == "pass"


@pytest.mark.parametrize("name", list(CASES))
def test_the_rows_are_the_rows_sas_gives(built, name):
    assert _passes(built, name), built.message


def test_no_table_holds_a_blank_text(built, monkeypatch):
    """A missing text is NULL in every table a step writes and every view of
    a source, whatever made it."""
    import duckdb

    monkeypatch.chdir(built.project)
    con = duckdb.connect(str(built.project / "dev.duckdb"), read_only=True)
    try:
        columns = con.execute(
            "select table_name, column_name from information_schema.columns "
            "where table_schema = 'main' and data_type = 'VARCHAR'"
        ).fetchall()
        blank = [
            f"{table}.{column}"
            for table, column in columns
            if con.execute(
                f'select count(*) from main."{table}" '
                f"where trim(\"{column}\") = ''"
            ).fetchone()[0]
        ]
    finally:
        con.close()
    assert columns
    assert blank == []


def test_sqlfluff_finds_nothing_in_what_these_changes_write(built):
    """The `exists` for `in (select ...)`, the guards on `**` and `sqrt`
    and the texts a query makes."""
    import subprocess
    import sys

    names = [
        f"models/marts/{name}.sql"
        for name in CASES
        if name[0] in "imnj" and name[1].isdigit()
    ]
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", *names],
        cwd=built.project,
        capture_output=True,
        text=True,
        timeout=110,
    )
    assert names
    assert done.returncode == 0, done.stdout[:3000]
