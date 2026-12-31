"""`not null` and primary keys in contracts and lineage.db (#221)."""

import json
import sqlite3
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.parser.constraints import ConstraintReader
from sas_lineage.schema_mapper.cli import main as sas_map
from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Stub

_LOAD = """\
proc sql;
  insert into mart.fare (zone_ref, band_ref, amount, note_text)
  select zone_ref, band_ref, amount, note_text from stg.fare;
quit;
"""


def _run(out, jobs: dict[str, str]):
    (out / "code").mkdir()
    for name, sas in jobs.items():
        (out / "code" / f"{name}.sas").write_text(sas)
    for command, args in (
        (
            sas_parse,
            ["--code-dir", out / "code", "--output", out / "p.json"]
            + ["--report", out / "r.json"],
        ),
        (
            sas_map,
            ["--provenance", out / "p.json", "--db", out / "l.db"]
            + ["--contracts-dir", out / "contracts"],
        ),
    ):
        result = CliRunner().invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    return out


def _stated(out, table="MART.FARE") -> dict:
    """Column name to what the contract says of nulls and the key."""
    path = out / "contracts" / f"{table}.yml"
    contract = yaml.safe_load(path.read_text())
    wanted = ("required", "primaryKey", "primaryKeyPosition")
    return {
        p["name"].lower(): {k: p[k] for k in wanted if k in p}
        for p in contract["schema"][0]["properties"]
    }


def _key(position: int) -> dict:
    return {
        "required": True,
        "primaryKey": True,
        "primaryKeyPosition": position,
    }


_REQUIRED = {"required": True}
_NOTHING = {"zone_ref": {}, "band_ref": {}, "amount": {}, "note_text": {}}


def test_table_constraints_of_create_table_keep_the_key_order(tmp_path):
    sas = (
        "proc sql;\n"
        "  create table mart.fare (zone_ref char(4), band_ref char(2),\n"
        "    amount num not null, note_text char(40) label='not null',\n"
        "    constraint fare_pk primary key (band_ref, zone_ref));\n"
        "quit;\n"
    )
    out = _run(tmp_path, {"load_fare": sas + _LOAD})

    assert _stated(out) == {
        "zone_ref": _key(2),
        "band_ref": _key(1),
        "amount": _REQUIRED,
        "note_text": {},
    }
    doc = json.loads((out / "p.json").read_text())
    mart = {t["id"] for t in doc["tables"] if t["libref"].upper() == "MART"}
    found = {
        c["name"].lower(): (c["nullable"], c.get("primary_key_position"))
        for c in doc["columns"]
        if c["table_id"] in mart
    }
    assert found == {
        "zone_ref": (False, 2),
        "band_ref": (False, 1),
        "amount": (False, None),
        "note_text": (True, None),
    }
    with sqlite3.connect(out / "l.db") as db:
        rows = db.execute(
            "SELECT lower(c.name), c.nullable, c.primary_key_position "
            "FROM columns c JOIN tables t ON t.id = c.table_id "
            "WHERE upper(t.libref) = 'MART'"
        ).fetchall()
    assert {n: (bool(u), p) for n, u, p in rows} == found


def test_column_constraints_named_or_not(tmp_path):
    sas = (
        "proc sql;\n"
        "  create table mart.fare (zone_ref char(4) primary key,\n"
        "    band_ref char(2) constraint need_band not null,\n"
        "    amount num format=8.2 not null, note_text char(40));\n"
        "quit;\n"
    )
    out = _run(tmp_path, {"load_fare": sas + _LOAD})

    assert _stated(out) == {
        "zone_ref": _key(1),
        "band_ref": _REQUIRED,
        "amount": _REQUIRED,
        "note_text": {},
    }


_PLAIN = (
    "proc sql;\n"
    "  create table mart.fare (zone_ref char(4), band_ref char(2),\n"
    "    amount num, note_text char(40));\n"
    "quit;\n"
) + _LOAD


def _ic(*statements: str) -> str:
    body = "".join(f"    {s};\n" for s in statements)
    return f"proc datasets lib=mart nolist;\n  modify fare;\n{body}quit;\n"


def _alter(clause: str) -> str:
    return f"proc sql;\n  alter table mart.fare {clause};\nquit;\n"


_BOTH = {**_NOTHING, "zone_ref": _key(1), "band_ref": _key(2)}
_KEYED = _ic("ic create fare_pk = primary key (zone_ref band_ref)")


@pytest.mark.parametrize(
    ("tail", "want"),
    [
        ("", _NOTHING),
        (_KEYED, _BOTH),
        (
            _ic("ic create not null (amount)", "ic create k = primary key(a)"),
            {**_NOTHING, "amount": _REQUIRED},
        ),
        (_KEYED + _ic("ic delete fare_pk"), _NOTHING),
        (_KEYED + _ic("ic delete _all_"), _NOTHING),
        (_alter("add primary key (zone_ref, band_ref)"), _BOTH),
        (
            _alter(
                "add constraint fare_pk primary key (zone_ref, band_ref),\n"
                "    not null (amount)"
            ),
            {**_BOTH, "amount": _REQUIRED},
        ),
        (_KEYED + _alter("drop constraint fare_pk"), _NOTHING),
        (_KEYED + _alter("drop primary key"), _NOTHING),
        # A later key wins.
        (
            _KEYED + _ic("ic create primary key (band_ref)"),
            {**_NOTHING, "band_ref": _key(1)},
        ),
        # Made again, so the constraints are gone.
        (
            _KEYED + "data mart.fare;\n  set mart.fare;\nrun;\n",
            _NOTHING,
        ),
        (
            _KEYED + "proc sql;\n  create table mart.fare as\n"
            "  select * from mart.fare;\nquit;\n",
            _NOTHING,
        ),
        (
            _KEYED + "data mart.fare;\n  modify mart.fare;\n"
            "  amount = amount + 1;\nrun;\n",
            _BOTH,
        ),
        # Neither a unique constraint nor an index is a primary key.
        (
            _ic("ic create unique (zone_ref)", "index create band_ref"),
            _NOTHING,
        ),
    ],
)
def test_the_last_statement_of_a_program_wins(tmp_path, tail, want):
    out = _run(tmp_path, {"load_fare": _PLAIN + tail})

    assert _stated(out) == want


@pytest.mark.parametrize(
    ("other", "want"),
    [
        (_KEYED, _BOTH),
        # Two keys for one table state none; `not null` still holds.
        (
            _ic(
                "ic create primary key (band_ref zone_ref)",
                "ic create not null (amount)",
            ),
            {**_NOTHING, "amount": _REQUIRED},
        ),
    ],
)
def test_two_jobs_that_state_keys_for_one_table(tmp_path, other, want):
    jobs = {"load_fare": _PLAIN + _KEYED, "check_fare": other}

    assert _stated(_run(tmp_path, jobs)) == want


_REMAKE = """\
data mart.fare;
  set stg.fare(keep=zone_ref band_ref amount note_text);
run;
"""


@pytest.mark.parametrize(
    ("other", "want"),
    [
        # Which of the two ran last is not known.
        (_REMAKE, _NOTHING),
        (_REMAKE + _alter("add constraint z not null (zone_ref)"), "zone_ref"),
        # It adds rows, or works on the table as it is.
        (_LOAD, _BOTH),
        ("data mart.fare;\n  modify mart.fare;\n  amount=1;\nrun;\n", _BOTH),
    ],
)
def test_a_table_that_another_job_makes_again(tmp_path, other, want):
    made = (
        "proc sql;\n  create table mart.fare (zone_ref char(4),\n"
        "    band_ref char(2), amount num, note_text char(40));\nquit;\n"
    )
    if want == "zone_ref":
        want = {**_NOTHING, "zone_ref": _REQUIRED}
    jobs = {"make_fare": made + _LOAD + _KEYED, "other": other}

    assert _stated(_run(tmp_path, jobs)) == want


def test_modify_of_alter_table_states_not_null(tmp_path):
    sas = _PLAIN + _alter("modify amount num not null, band_ref char(3)")

    assert _stated(_run(tmp_path, {"load_fare": sas})) == {
        **_NOTHING,
        "amount": _REQUIRED,
    }


def test_a_key_follows_a_table_that_is_given_another_name(tmp_path):
    sas = (
        _PLAIN
        + _KEYED
        + "proc datasets lib=mart nolist;\n  change fare=fares;\nquit;\n"
        + "data mart.other;\n  set mart.fares(keep=zone_ref);\nrun;\n"
    )
    assert "zone_ref" in _stated(_run(tmp_path, {"load": sas}), "MART.FARES")
    reader = ConstraintReader()
    for statement in sas.split(";"):
        reader.read(statement, str.lower)
    keys = {d.table_id: d.key for d in reader.declared() if d.key}
    assert keys == {"mart.fares": ("zone_ref", "band_ref")}


_DI_JOB = """\
/*=====
 * Step:          Table Loader          A1.B1
 * Source Table:  takings - stg.takings  A1.C1
 * Target Table:  daily - mart.daily     A1.C2
 *=====*/
%let _OUTPUT = mart.daily;
data &_OUTPUT;
    set stg.takings(keep=route_ref day_no fare);
run;
proc sql;
    alter table &_OUTPUT add constraint need_fare not null (fare);
quit;
proc datasets library=mart nolist;
    modify daily;
    ic create daily_pk = primary key (day_no route_ref);
quit;
"""


def test_a_job_keeps_the_key_of_a_table_its_user_written_code_makes(
    tmp_path,
):
    begin, end = (
        f"/*---- {word} of User Written Code  ----*/\n"
        for word in ("Start", "End")
    )
    code = _DI_JOB.replace("data &_OUTPUT", begin + "data &_OUTPUT")
    code = code.replace("proc sql;", end + "proc sql;", 1)
    stated = _stated(_run(tmp_path, {"load_daily": code}), "MART.DAILY")

    assert stated == {
        "route_ref": _key(2),
        "day_no": _key(1),
        "fare": _REQUIRED,
    }


def test_di_job_code_states_constraints(tmp_path):
    out = _run(tmp_path, {"load_daily": _DI_JOB})

    assert _stated(out, "MART.DAILY") == {
        "route_ref": _key(2),
        "day_no": _key(1),
        "fare": _REQUIRED,
    }


def test_an_added_column_may_be_stated_not_null(tmp_path):
    sas = (
        "proc sql;\n"
        "  create table mart.fare (zone_ref char(4), band_ref char(2),\n"
        "    note_text char(40));\n"
        "  alter table mart.fare add amount num not null;\n"
        "quit;\n"
    )
    out = _run(tmp_path, {"load_fare": sas + _LOAD})

    assert _stated(out) == {**_NOTHING, "amount": _REQUIRED}


def test_the_dataset_facet_states_the_key(tmp_path):
    out = _run(tmp_path, {"load_fare": _PLAIN + _KEYED})

    args = ["--input", out / "p.json", "--output", out / "e.json"]
    result = CliRunner().invoke(sas_openlineage, [str(a) for a in args])
    assert result.exit_code == 0, result.output

    facets = [
        dataset["facets"]["wraith_dataset"]
        for event in json.loads((out / "e.json").read_text())
        for dataset in event["outputs"]
    ]
    root = Path(__file__).parents[2]
    schema = root / "docs" / "schemas" / "wraith_dataset.json"
    validator = Draft202012Validator(json.loads(schema.read_text()))
    assert not [e for f in facets for e in validator.iter_errors(f)]
    fields = {
        name.lower(): (f.get("nullable"), f.get("primary_key_position"))
        for facet in facets
        for name, f in facet["fields"].items()
    }
    assert fields == {
        "zone_ref": (False, 1),
        "band_ref": (False, 2),
        "amount": (None, None),
        "note_text": (None, None),
    }


@pytest.mark.parametrize(
    "constraint", ["a num not null", "a num, primary key (a)"]
)
def test_dbt_keeps_a_stub_for_a_table_that_refuses_rows(constraint):
    code = (
        f"proc sql; create table mart.t ({constraint}); "
        "insert into mart.t values (1); quit;"
    )
    steps = read_program("job.sas", code).steps
    assert {type(s) for s in steps} == {Stub}


def test_a_condition_of_a_query_is_no_constraint(tmp_path):
    sas = (
        "proc sql;\n"
        "  create table mart.fare(compress=yes) as\n"
        "  select coalesce(zone_ref, amount) as zone_ref, band_ref, amount,\n"
        "    note_text from stg.fare\n"
        "  where note_text is not null and band_ref in ('a', 'b');\n"
        "quit;\n"
    )
    out = _run(tmp_path, {"load_fare": sas})

    assert _stated(out) == _NOTHING


def test_a_library_that_is_not_known_gives_no_constraint():
    reader = ConstraintReader()
    for statement in (
        "proc datasets lib=&tgt;",
        "modify fare;",
        "ic create not null (amount);",
    ):
        reader.read(statement, lambda ref: None if "&" in ref else ref)

    assert reader.declared() == []
