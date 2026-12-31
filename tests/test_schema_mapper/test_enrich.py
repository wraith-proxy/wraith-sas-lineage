"""Tests for the manual Tool 2 inputs (owner/domain, quality params)."""

from pathlib import Path

from sas_lineage.schema_mapper.enrich import load_owners, load_quality_rules

_JOBS = [{"id": "job_123", "name": "SALES_LOAD"}]


def test_load_owners(tmp_path: Path):
    p = tmp_path / "owners.csv"
    p.write_text("job,owner,domain\nSALES_LOAD,Sales Team,Retail\n")
    owners, _ = load_owners(p, _JOBS)
    assert owners["SALES_LOAD"]["owner"] == "Sales Team"
    assert owners["SALES_LOAD"]["domain"] == "Retail"


def test_load_owners_blank_domain_is_none(tmp_path: Path):
    p = tmp_path / "owners.csv"
    p.write_text("job,owner,domain\nSALES_LOAD,Sales Team,\n")
    owners, _ = load_owners(p, _JOBS)
    assert owners["SALES_LOAD"]["domain"] is None


def test_load_quality_rules_keys_by_job_name(tmp_path: Path):
    p = tmp_path / "params.csv"
    p.write_text(
        "job,rule_name,rule_definition,column_id\n"
        "SALES_LOAD,NON_NEG,EXP >= 0,col_abc\n"
    )
    rules, skipped = load_quality_rules(p, _JOBS)
    assert skipped == []
    assert len(rules) == 1
    assert rules[0]["job_id"] == "job_123"
    assert rules[0]["rule_name"] == "NON_NEG"
    assert rules[0]["applies_to_column_id"] == "col_abc"


def test_a_file_with_the_wrong_headers_reports_every_row(tmp_path: Path):
    p = tmp_path / "wrong.csv"
    p.write_text("Job;Owner;Domain\nSALES_LOAD;Sales Team;Retail\n")

    owners, skipped_owners = load_owners(p, _JOBS)
    rules, skipped_rules = load_quality_rules(p, _JOBS)

    assert (owners, len(skipped_owners)) == ({}, 1)
    assert (rules, len(skipped_rules)) == ([], 1)


def test_a_csv_saved_by_excel_as_utf_8_is_read(tmp_path: Path):
    p = tmp_path / "owners.csv"
    p.write_text(
        "job,owner,domain\nSALES_LOAD,Sales Team,Retail\n",
        encoding="utf-8-sig",
    )

    owners, skipped = load_owners(p, _JOBS)

    assert owners["SALES_LOAD"]["owner"] == "Sales Team"
    assert skipped == []
