"""What one statement or SELECT item states of each column it names."""

import pytest

from sas_lineage.parser.stored_attributes import Stored, read_stored


def _s(data_type=None, length=None, format=None):
    return Stored(data_type, length, format)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "length a b $20 c 8;",
            {
                "a": _s("CHAR", 20),
                "b": _s("CHAR", 20),
                "c": _s("NUM", 8),
            },
        ),
        ("LENGTH A $ 5 ;", {"a": _s("CHAR", 5)}),
        ("length default=4 a 8;", {"a": _s("NUM", 8)}),
        (
            "label a=Day of trip, mid-day b='x' c= d=Seats in &year;",
            {
                "a": Stored(label="Day of trip, mid-day"),
                "b": Stored(label="x"),
                "c": Stored(label=""),
                "d": Stored(label="Seats in &year"),
            },
        ),
        ("x 'Day'", {"x": Stored(label="Day")}),
        ('k.x as y "Day"', {"y": Stored(label="Day")}),
        (
            "sum(q) as y format=8. 'Total'",
            {"y": Stored(format="8.", label="Total")},
        ),
        ("case when x='a' then 'b' else 'c' end as y", {}),
        ("x = 'a'", {}),
        ("not 'a'", {}),
        ("length a $&n.;", {"a": _s("CHAR")}),
        (
            "format a b date9. c;",
            {
                "a": _s(format="date9."),
                "b": _s(format="date9."),
                "c": _s(format=""),
            },
        ),
        (
            "format a $ b $CHAR20. c yesno. d comma12.2 e 8.1;",
            {
                "a": _s(format="$"),
                "b": _s(format="$CHAR20."),
                "c": _s(format="yesno."),
                "d": _s(format="comma12.2"),
                "e": _s(format="8.1"),
            },
        ),
        ("format a &x.;", {"a": _s(format="&x.")}),
        ("format a &name..;", {"a": _s(format="&name..")}),
        (
            "x format=comma&w..2 length=8",
            {"x": _s(length=8, format="comma&w..2")},
        ),
        ("format &dates. date9.;", {}),
        (
            "attrib a length=$8 format=$8. label='x = y' b length=8;",
            {
                "a": _s("CHAR", 8, "$8.")._replace(label="x = y"),
                "b": _s("NUM", 8),
            },
        ),
        (
            "attrib a b informat=date9. format = date9.;",
            {"a": _s(format="date9."), "b": _s(format="date9.")},
        ),
        ("length a1-a3 $8 x 8;", {"x": _s("NUM", 8)}),
        ("format _numeric_ 8.2 a--c date9.;", {}),
        ("length pre: $8;", {}),
        ("/* length z 8; */ length a 8;", {"a": _s("NUM", 8)}),
        (
            "t.TRIP_ID length = 40 format = $40. label = 'TRIP_ID'",
            {
                "trip_id": _s(length=40, format="$40.")._replace(
                    label="TRIP_ID"
                )
            },
        ),
        (
            "(min(s.T)) as DEP length = 8 format=&fmt.",
            {"dep": _s(length=8, format="&fmt.")},
        ),
        ("sum(x) total format=comma12.", {"total": _s(format="comma12.")}),
        ("a + b format=8.", {}),
        ("a eq b format=8.", {}),
        ("format a &fmt;", {}),
        ("format a date9. b &fmt;", {"a": _s(format="date9.")}),
        ("case when x then 1 else 0 end format=8.", {}),
        ("put(x, format.) as y", {}),
        ("if length = 8 then x = 1;", {}),
        ("x = length(y);", {}),
        (
            "create table w.t (a char(8), b decimal(10,2) format=8.2,"
            " c num, d date not null, e character);",
            {
                "a": _s("CHAR", 8),
                "b": _s("NUM", None, "8.2"),
                "c": _s("NUM"),
                "d": _s("NUM"),
                "e": _s("CHAR"),
            },
        ),
        ("create table w.t as select a format=date9. from x;", {}),
        ("insert into t (a, b) values (1, 2);", {}),
    ],
)
def test_read_stored(text, expected):
    assert read_stored(text) == expected
