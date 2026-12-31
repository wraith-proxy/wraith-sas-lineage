"""A doubtful value that names a table, or stands in a keep, drop or rename
list: the hop is drawn with a Gap beside it."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

DOUBT = "may have been changed by %error_check, whose code is not supplied"
_LETS = "%let t = ONE; %let l = SRC; %let v = amt; %let\n"


def _doubted(doc):
    names = {f"column:{c['id']}": c["name"].lower() for c in doc["columns"]}
    return {names[f["ref_id"]] for f in doc["flags"] if DOUBT in f["context"]}


@pytest.mark.parametrize(
    "step, gaps",
    [
        ("data MART.X; set SRC.&t; z = amt; keep z; run;", {"z"}),
        (
            "proc sql; create table MART.X as select amt, qty\n"
            "from &l..ONE; quit;",
            {"amt", "qty"},
        ),
        ("data MART.X; set SRC.ONE; keep &v; run;", {"amt"}),
        ("data MART.X(keep=&v qty); set SRC.ONE; run;", {"amt", "qty"}),
        ("data MART.X; set SRC.ONE(keep=&v); run;", {"amt"}),
        (
            "data MART.X; set SRC.ONE(keep=amt qty); drop &v.x; run;",
            {"amt", "qty"},
        ),
        ("data MART.X; set SRC.ONE; if &v > 0; z = qty; keep z; run;", set()),
        ("data MART.X; set SRC.ONE(where=(&v > 0)); keep qty; run;", set()),
    ],
)
def test_a_gap_stands_beside_each_hop_a_doubtful_name_leads_to(
    tmp_path, step, gaps
):
    doc, _ = _parse(tmp_path, f"{_LETS}%error_check;\n{HEADER}{step}\n")
    assert _hops(doc)
    assert _doubted(doc) == gaps


def test_no_gap_without_a_macro_that_is_not_supplied(tmp_path):
    doc, _ = _parse(
        tmp_path, f"{_LETS}{HEADER}data MART.X; set SRC.&t; keep &v; run;"
    )
    assert _hops(doc) == {("SRC.ONE.AMT", "MART.X.AMT")}
    assert not _doubted(doc)
