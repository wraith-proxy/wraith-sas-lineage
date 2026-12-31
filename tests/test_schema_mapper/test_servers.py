"""Where each library lives, from the `--servers` file (#223)."""

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.schema_mapper.cli import main as sas_map

_SAS = """\
data mart.service_day;
  length OPERATOR_CODE $ 4 RUN_DATE SEEN_AT LEAVES RIDERS PLAIN 8;
  format RUN_DATE date9. SEEN_AT dtdate9. LEAVES hhmm5. RIDERS 8.;
  set stg.service(keep=OPERATOR_CODE RUN_DATE SEEN_AT LEAVES RIDERS PLAIN);
run;
"""
_HEADER = "libref,server,type,project,dataset,database,schema\n"


@pytest.fixture(scope="module")
def provenance(tmp_path_factory):
    out = tmp_path_factory.mktemp("servers_estate")
    (out / "code").mkdir()
    (out / "code" / "service_day.sas").write_text(_SAS)
    args = ["--code-dir", out / "code", "--estate", "bus"]
    args += ["--output", out / "p.json", "--report", out / "r.json"]
    done = CliRunner().invoke(sas_parse, [str(a) for a in args])
    assert done.exit_code == 0, done.output
    return out / "p.json"


def _map(provenance, out, servers=None):
    args = ["--provenance", provenance, "--db", out / "l.db"]
    args += ["--contracts-dir", out / "contracts"]
    args += ["--gaps", out / "g.json", "--diff", out / "d.json"]
    if servers is not None:
        args += ["--servers", servers]
    return CliRunner().invoke(sas_map, [str(a) for a in args])


def _mapped(provenance, out, rows, encoding="utf-8"):
    """The run's contracts by name, with a servers file of these rows."""
    (out / "servers.csv").write_text(_HEADER + rows, encoding=encoding)
    done = _map(provenance, out, out / "servers.csv")
    assert done.exit_code == 0, done.output
    return _contracts(out)


def _contracts(out):
    return {
        (c := yaml.safe_load(path.read_text()))["name"]: c
        for path in (out / "contracts").glob("*.yml")
    }


def _types(contract):
    return {
        p["name"]: p.get("physicalType")
        for p in contract["schema"][0]["properties"]
    }


def test_a_mapped_library_has_its_bigquery_server(
    provenance, tmp_path, odcs_errors
):
    got = _mapped(
        provenance,
        tmp_path,
        "MART,warehouse,bigquery,example-project,marts,,\n",
    )["MART.SERVICE_DAY"]
    assert got["servers"] == [
        {
            "server": "warehouse",
            "type": "bigquery",
            "project": "example-project",
            "dataset": "marts",
        }
    ]
    assert _types(got) == {
        "OPERATOR_CODE": "STRING",
        "RUN_DATE": "DATE",
        "SEEN_AT": "DATETIME",
        "LEAVES": "TIME",
        "RIDERS": "FLOAT64",
        "PLAIN": None,
    }
    assert odcs_errors(got) == []


def test_duckdb_types(provenance, tmp_path, odcs_errors):
    got = _mapped(
        provenance, tmp_path, "mart,local,DuckDB,,,bus.duckdb,marts\n"
    )["MART.SERVICE_DAY"]
    assert got["servers"] == [
        {
            "server": "local",
            "type": "duckdb",
            "database": "bus.duckdb",
            "schema": "marts",
        }
    ]
    assert _types(got) == {
        "OPERATOR_CODE": "VARCHAR",
        "RUN_DATE": "DATE",
        "SEEN_AT": "TIMESTAMP",
        "LEAVES": "TIME",
        "RIDERS": "DOUBLE",
        "PLAIN": None,
    }
    assert odcs_errors(got) == []


@pytest.mark.parametrize(
    ("row", "entry"),
    [
        (
            "*,warehouse,bigquery,example-project,,,\n",
            {"project": "example-project", "dataset": "STG"},
        ),
        (
            "*,warehouse,bigquery,example-project,shared,,\n",
            {"project": "example-project", "dataset": "shared"},
        ),
        (
            "*,local,duckdb,,,bus.duckdb,\n",
            {"database": "bus.duckdb", "schema": "STG"},
        ),
    ],
)
def test_the_star_row_serves_every_other_library(
    provenance, tmp_path, row, entry
):
    own = "MART,warehouse,bigquery,example-project,marts,,\n"
    got = _mapped(provenance, tmp_path, row + own)
    assert got["MART.SERVICE_DAY"]["servers"][0]["dataset"] == "marts"
    (server,) = got["STG.SERVICE"]["servers"]
    assert {k: server[k] for k in entry} == entry


def test_a_library_with_no_row_has_no_server_and_is_named(
    provenance, tmp_path
):
    (tmp_path / "servers.csv").write_text(
        _HEADER + "MART,warehouse,bigquery,example-project,marts,,\n"
    )
    done = _map(provenance, tmp_path, tmp_path / "servers.csv")
    assert done.exit_code == 0, done.output
    assert "no server for library STG" in done.output
    source = _contracts(tmp_path)["STG.SERVICE"]
    assert "servers" not in source
    assert set(_types(source).values()) == {None}


def test_no_option_means_no_server_and_no_physical_type(provenance, tmp_path):
    done = _map(provenance, tmp_path)
    assert done.exit_code == 0, done.output
    for contract in _contracts(tmp_path).values():
        assert "servers" not in contract
        assert set(_types(contract).values()) == {None}
    assert "no server for" not in done.output


def test_a_file_as_excel_saves_it(provenance, tmp_path):
    """A byte order mark, capitals in the header and a row of commas."""
    (tmp_path / "servers.csv").write_bytes(
        b"\xef\xbb\xbfLibref,Server,Type,Project,Dataset,Database,Schema\r\n"
        b"MART, warehouse ,BigQuery,example-project,marts,,\r\n"
        b",,,,,,\r\n"
    )
    done = _map(provenance, tmp_path, tmp_path / "servers.csv")
    assert done.exit_code == 0, done.output
    (server,) = _contracts(tmp_path)["MART.SERVICE_DAY"]["servers"]
    assert server["server"] == "warehouse"


_ROW = "MART,warehouse,bigquery,example-project,marts,,\n"


@pytest.mark.parametrize(
    ("written", "said"),
    [
        (_HEADER + "NOSUCH,w,bigquery,p,d,,\n", "not in the run: NOSUCH"),
        (_HEADER + "MART,w,snowflake,,,,\n", "'snowflake' is not supported"),
        (_HEADER + _ROW + "mart" + _ROW[4:], "a second row for one libref"),
        (_HEADER + ",w,bigquery,p,d,,\n", "row 2 has no libref"),
        (_HEADER + "MART,,bigquery,p,d,,\n", "server is blank"),
        (_HEADER + "MART,w,bigquery,,d,,\n", "project is blank"),
        (_HEADER + "MART,w,bigquery,p,,,\n", "dataset is blank"),
        (_HEADER + "*,w,duckdb,,,,\n", "database is blank"),
        (_HEADER + "MART,w,duckdb,,,x.duckdb,\n", "schema is blank"),
        (_HEADER + "MART,w,duckdb,p,,x.duckdb,s\n", "project is filled"),
        (_HEADER + "*,w,duckdb,,,C:\\a,b.db,,x\n", "row 2 has more cells"),
        (_HEADER, "the file has no rows"),
        ("", "column 'libref' is missing"),
        (_HEADER.replace(",dataset", ""), "column 'dataset' is missing"),
        (
            _HEADER.replace("schema", "server"),
            "column 'server' is there twice",
        ),
        (_HEADER.replace(",", ";"), "separated by semicolons"),
        ((_HEADER + _ROW).encode("utf-16"), "not UTF-8"),
    ],
)
def test_a_file_that_cannot_be_used_is_refused_by_name(
    provenance, tmp_path, written, said
):
    path = tmp_path / "servers.csv"
    path.write_bytes(
        written if isinstance(written, bytes) else written.encode()
    )
    done = _map(provenance, tmp_path, path)
    assert done.exit_code == 2, done.output
    assert said in done.output
    assert str(path) in done.output
    # refused before anything is written
    assert not (tmp_path / "contracts").exists()
    assert not (tmp_path / "l.db").exists()


def test_a_file_that_is_not_there_is_reported(provenance, tmp_path):
    done = _map(provenance, tmp_path, tmp_path / "nosuch.csv")
    assert done.exit_code == 2
    assert "nosuch.csv' does not exist" in done.output
