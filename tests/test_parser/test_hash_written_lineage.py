"""A table that a hash object writes (#289). Every answer is worked out by
hand from SAS's rules."""

import pytest

from tests.test_parser.test_pdv_sas_parse import of
from tests.test_parser.test_user_program_lineage import parse

# the fares of the bus company: one row for each route
FARES = """\
libname raw '/r'; libname mart '/m';
data work.fare; set raw.fare(keep=route price); run;
"""


def read(tmp_path, code, before=FARES):
    return parse(tmp_path, {"j.sas": before + code})


def columns(p: dict, table: str) -> set[str]:
    tables = {t["id"]: t for t in p["tables"]}
    return {
        c["name"].lower()
        for c in p["columns"]
        if tables[c["table_id"]]["name"].lower() == table
    }


def trail(p: dict) -> set[tuple[str, str]]:
    """(target column, any column behind it)."""
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    named = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in p["columns"]
    }
    return {
        (named[h["mart_column_id"]], named[h["source_column_id"]])
        for h in p["lineage_chain"]
    }


FILLED_BY_HAND = """\
data _null_;
  length route total 8;
  declare hash h();
  rc = h.definekey('route');
  rc = h.definedata('route', 'total');
  rc = h.definedone();
  do until (e);
    set work.fare end=e;
    total = price;
    rc = h.add();
  end;
  rc = h.output(dataset: 'totals');
run;
data mart.report; set totals; run;
"""


def test_a_hash_written_to_a_table_of_work(tmp_path):
    p = read(tmp_path, FILLED_BY_HAND)

    assert trail(p) == {
        ("mart.report.route", "work.totals.route"),
        ("mart.report.route", "work.fare.route"),
        ("mart.report.route", "raw.fare.route"),
        ("mart.report.total", "work.totals.total"),
        ("mart.report.total", "work.fare.price"),
        ("mart.report.total", "raw.fare.price"),
    }
    assert p["gaps"] == []


TOTALLED = """\
data work.fare; set raw.fare(keep=id amt); run;
data _null_;
  length id total 8;
  declare hash h(ordered: 'a');
  h.definekey('id'); h.definedata('id', 'total'); h.definedone();
  do until (e);
    set work.fare(keep=id amt) end=e;
    if h.find() ne 0 then total = 0;
    total = total + amt;
    h.replace();
  end;
  h.output(dataset: 'mart.tot');
  stop;
run;
"""


def test_totals_kept_in_a_hash(tmp_path):
    p = read(tmp_path, TOTALLED, "libname raw '/r'; libname mart '/m';\n")

    assert of(p, "mart.tot") == {
        "id": {"work.fare.id"},
        "total": {"work.fare.amt"},
    }
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "data, held",
    [
        ("", {"route"}),
        ("h.definedata(all:'yes');", {"route", "price"}),
        ("h.definedata('price');", {"price"}),
    ],
)
@pytest.mark.parametrize("declare", ["declare", "dcl"])
def test_the_columns_are_those_of_definedata(tmp_path, data, held, declare):
    code = f"""data _null_;
  if 0 then set work.fare;
  {declare} hash h(dataset: 'work.fare');
  h.definekey('route'); {data} h.definedone();
  h.output(dataset: 'mart.out');
  stop;
run;
"""
    p = read(tmp_path, code)

    assert of(p, "mart.out") == {c: {f"work.fare.{c}"} for c in held}
    assert p["gaps"] == []


def test_the_options_of_the_table_written(tmp_path):
    code = """data _null_;
  if 0 then set work.fare;
  declare hash h(dataset: 'work.fare');
  h.definekey('route'); h.definedata('route', 'price'); h.definedone();
  h.output(dataset: 'mart.out(where=(price>1) rename=(price=fee)
                             keep=route price)');
  stop;
run;
"""
    p = read(tmp_path, code)

    assert of(p, "mart.out") == {
        "route": {"work.fare.route"},
        "fee": {"work.fare.price"},
    }
    assert p["gaps"] == []


def test_a_name_made_at_run_time_is_not_guessed(tmp_path):
    code = """data _null_;
  if 0 then set work.fare;
  declare hash h(dataset: 'work.fare');
  h.definekey('route'); h.definedata('route'); h.definedone();
  id = 1;
  h.output(dataset: 'work.t' || strip(put(id, 8.)));
  stop;
run;
data mart.out; set work.t1; run;
"""
    p = read(tmp_path, code)

    assert not of(p, "work.t1")
    assert p["gaps"]


def test_an_iterator_walks_what_the_hash_holds(tmp_path):
    code = """data mart.out;
  if 0 then set work.fare;
  declare hash h(dataset: 'work.fare', ordered: 'a');
  h.definekey('route'); h.definedata('route', 'price'); h.definedone();
  declare hiter i('h');
  rc = i.setcur(key: 'n1');
  do while (rc = 0);
    output;
    rc = i.next();
  end;
  stop;
  drop rc;
run;
"""
    p = read(tmp_path, code)

    assert of(p, "mart.out") == {
        "route": {"work.fare.route"},
        "price": {"work.fare.price"},
    }
    assert p["gaps"] == []


def test_a_method_not_known_gives_a_gap(tmp_path):
    code = """data mart.out;
  if 0 then set work.fare;
  declare hash h(dataset: 'work.fare');
  h.definekey('route'); h.definedata('price'); h.definedone();
  set work.fare(keep=route);
  rc = h.sum(sum: price);
run;
"""
    p = read(tmp_path, code)

    assert p["gaps"]


def test_every_method_is_read(tmp_path):
    code = """data _null_;
  length route price 8;
  declare hash h();
  h.definekey('route'); h.definedata('route', 'price'); h.definedone();
  do until (e);
    set work.fare end=e;
    if h.check() ne 0 then rc = h.add();
    rc = h.find(key: route);
    rc = h.ref();
    rc = h.replace();
    rc = h.remove();
    rc = h.add();
  end;
  declare hiter i('h');
  rc = i.first(); rc = i.next(); rc = i.prev(); rc = i.last();
  h.output(dataset: 'mart.out');
  stop;
run;
"""
    p = read(tmp_path, code)

    assert of(p, "mart.out") == {
        "route": {"work.fare.route"},
        "price": {"work.fare.price"},
    }
    assert p["gaps"] == []


def test_a_loaded_hash_that_the_step_adds_to(tmp_path):
    code = """data _null_;
  if 0 then set work.fare;
  declare hash h(dataset: 'work.fare');
  h.definekey('route'); h.definedata('route', 'price'); h.definedone();
  do until (e);
    set work.extra end=e;
    price = surcharge;
    rc = h.replace();
  end;
  h.output(dataset: 'mart.out');
  stop;
run;
"""
    more = "data work.extra; set raw.extra(keep=route surcharge); run;\n"
    p = read(tmp_path, code, FARES + more)

    assert of(p, "mart.out") == {
        "route": {"work.fare.route", "work.extra.route"},
        "price": {"work.fare.price", "work.extra.surcharge"},
    }
    assert p["gaps"] == []


BEFORE_THE_LOOP = """data _null_;
  length id v 8;
  declare hash h();
  h.definekey('id'); h.definedata('id', 'v'); h.definedone();
  v = 1; id = 1; h.add();
  h.output(dataset: 'mart.first');
  do until (e);
    set work.fare(keep=route price) end=e;
    v = price; h.replace();
  end;
  h.output(dataset: 'mart.last');
  stop;
run;
"""


def test_a_table_written_before_anything_is_read_has_no_source(tmp_path):
    p = read(tmp_path, BEFORE_THE_LOOP)

    assert columns(p, "first") == {"id", "v"}
    assert not of(p, "mart.first")
    assert of(p, "mart.last")["v"] == {"work.fare.price"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "loop",
    [
        "do until (e);\n    set work.fare(keep=route price) end=e;",
        "do k = 1 to n;\n    set work.fare(keep=route price) point=k nobs=n;",
    ],
)
def test_what_a_loop_adds_is_found_in_its_next_turn(tmp_path, loop):
    code = f"""data mart.out;
  length route last 8;
  declare hash h();
  h.definekey('route'); h.definedata('last'); h.definedone();
  {loop}
    if h.find() = 0 then output;
    last = price; h.replace();
  end;
  stop;
run;
"""
    p = read(tmp_path, code)

    assert "work.fare.price" in of(p, "mart.out")["last"]


def written_under(name: str, later: str, before: str = "") -> str:
    """A hash written to `name`, between the steps `before` and `later`."""
    return f"""{before}data _null_;
  length route price 8;
  declare hash h();
  h.definekey('route'); h.definedata('route', 'price'); h.definedone();
  do until (e);
    set work.fare end=e;
    price = price * 2; h.add();
  end;
  h.output(dataset: {name});
  stop;
run;
{later}"""


def gapped_of(p: dict) -> set[str]:
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    named = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in p["columns"]
    }
    return {named[g["column_id"]] for g in p["gaps"] if g["column_id"]}


READ_G1 = "data mart.u; set mart.g1(keep=route price); run;\n"


@pytest.mark.parametrize(
    "name",
    [
        "cats('mart.g', 1)",
        "'mart.' || 'g1'",
        "catt('mart.g  ', '1')",
        "cats('mart.', strip(' g1 '))",
    ],
)
def test_a_name_made_of_constants_is_worked_out(tmp_path, name):
    p = read(tmp_path, written_under(name, READ_G1))

    assert of(p, "mart.g1")["price"] == {"work.fare.price"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "name", ["cats('mart.g', price)", "'mart.g' || put(1, 1.)", "route"]
)
def test_a_reader_of_what_a_run_time_name_may_be_has_a_gap(tmp_path, name):
    p = read(tmp_path, written_under(name, READ_G1))

    assert {"mart.g1.route", "mart.g1.price"} <= gapped_of(p)


@pytest.mark.parametrize(
    "later, before",
    [
        # the constant start of the name does not fit
        ("data mart.u; set mart.stop(keep=route); run;\n", ""),
        # the job writes it
        (
            "data mart.u; set mart.g1(keep=route); run;\n",
            "data mart.g1; set work.fare; run;\n",
        ),
        # read before the hash writes anything
        ("", "data mart.u; set mart.g1(keep=route); run;\n"),
    ],
)
def test_a_table_the_run_time_name_cannot_have_made(tmp_path, later, before):
    p = read(tmp_path, written_under("cats('mart.g', price)", later, before))

    assert not {n for n in gapped_of(p) if n.startswith("mart.")}


RUN_TIME = "a hash object writes a table whose name is made at run time"


def test_a_reader_that_lists_no_column_has_a_gap(tmp_path):
    later = "data mart.u; set mart.g1; run;\n"
    p = read(tmp_path, written_under("cats('mart.g', price)", later))

    assert any(g["context"].startswith(RUN_TIME) for g in p["gaps"])


def test_a_reader_in_generated_code_has_the_gap_too(tmp_path):
    banner = "/*\n * Step: Make out   A5XXXXXX.BV000001\n */\n"
    code = written_under("cats('mart.g', price)", READ_G1)
    p = read(tmp_path, code, banner + FARES)

    assert {"mart.g1.route", "mart.g1.price"} <= gapped_of(p)
