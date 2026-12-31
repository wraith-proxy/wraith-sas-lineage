"""What `proc import` writes is in the file, which is not read: the Gap
says so, and the columns that later steps read are still listed. Invented
bus company program.
"""

from tests.test_parser.test_user_program_lineage import parse


def test_the_gap_says_the_columns_are_in_the_file(tmp_path):
    code = (
        'proc import datafile="/in/stops.csv" out=stops dbms=csv replace;\n'
        "run;\n"
        "data mart.o; set stops; named = route; run;\n"
    )

    p = parse(tmp_path, {"j.sas": code})

    stops = next(t["id"] for t in p["tables"] if t["name"] == "STOPS")
    listed = {c["name"] for c in p["columns"] if c["table_id"] == stops}
    said = [g["context"] for g in p["gaps"] if g["table_id"] == stops]
    assert "route" in listed
    assert any("in the file" in context for context in said)
