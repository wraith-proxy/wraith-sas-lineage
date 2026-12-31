"""Where a Column family is shown, it is marked and is no real column."""

import openpyxl
import yaml

from sas_lineage.openlineage.events import build_job_events
from sas_lineage.schema_mapper.odcs import write_contracts
from sas_lineage.trace_export.rows import Export
from sas_lineage.viewer.data import build_viewer_data
from tests.test_parser.test_user_program_lineage import parse

FAMILY = "one_new_column_for_each_value_of_sensor"
CODE = (
    "data mart.o; run;\n"
    "proc transpose data=raw.readings out=mart.wide prefix=s_;\n"
    "by route; id sensor; var amount;\nrun;\n"
)


def test_a_column_family_is_marked_and_is_no_real_column(tmp_path):
    book = openpyxl.Workbook()
    book.active.append(["source", "target", "job"])
    book.active.append(["RAW.READINGS.route", "MART.WIDE.route", "j"])
    book.save(tmp_path / "mapping.xlsx")
    p = parse(
        tmp_path, {"j.sas": CODE}, extra=["--excel", tmp_path / "mapping.xlsx"]
    )

    listed = p["reconciliation"]["parser_only"]
    assert not [e for e in listed if FAMILY in str(e).lower()]

    written = write_contracts(p, tmp_path / "contracts")
    [wide] = [x for x in written.paths if x.name == "MART.WIDE.yml"]
    [table] = yaml.safe_load(wide.read_text())["schema"]
    assert FAMILY not in [c["name"].lower() for c in table["properties"]]
    [families] = [
        e["value"]
        for e in table["customProperties"]
        if e["property"] == "columnFamilies"
    ]
    [family] = families
    assert family["name"].lower() == FAMILY
    assert family["namingColumns"] == ["sensor"]
    assert family["prefix"] == "s_"
    assert len(family["hops"]) == 2

    export = Export(p)
    finals = export.finals((), (), ())
    said = [
        export.final_row(c, export._tracer.trail(c))[0].lower() for c in finals
    ]
    [final] = [name for name in said if FAMILY in name]
    assert final.endswith("(column family: other names not known)")

    data = build_viewer_data(build_job_events(p), provenance=p)
    fields = data["columns"]["ds:MART.WIDE"]
    [field] = [f for n, f in fields.items() if n.lower() == FAMILY]
    assert field["family"]["naming"] == ["sensor"]
    assert field["inputs"]
