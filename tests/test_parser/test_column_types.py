import pytest

from sas_lineage.models import Column, Layer, Provenance, ProvenanceMeta
from sas_lineage.parser.column_types import Source, saw, settle, settled


def column() -> Column:
    return Column(
        id="lib.t.c",
        table_id="lib.t",
        name="c",
        layer=Layer.RAW,
        data_type="UNKNOWN",
        nullable=True,
    )


@pytest.mark.parametrize(
    ("sightings", "answer"),
    [
        ([], None),
        ([(Source.LOG_BY_NAME, None)], None),
        ([(Source.METADATA_RUN, "CHAR")], ("CHAR", Source.METADATA_RUN)),
        (
            [(Source.METADATA_RUN, "CHAR"), (Source.LOG_BY_NAME, "NUM")],
            ("NUM", Source.LOG_BY_NAME),
        ),
        (
            [(Source.LOG_BY_NAME, "NUM"), (Source.DI_MACRO, "CHAR")],
            ("CHAR", Source.DI_MACRO),
        ),
        (
            [(Source.DI_MACRO, None), (Source.LOG_BY_NAME, "NUM")],
            ("NUM", Source.LOG_BY_NAME),
        ),
        (
            [(Source.LOG_BY_NAME, "NUM"), (Source.LOG_BY_NAME, "CHAR")],
            ("NUM", Source.LOG_BY_NAME),
        ),
    ],
)
def test_one_answer_with_its_evidence_whatever_the_order(sightings, answer):
    seen = column()
    for source, said in sightings:
        saw(seen, source, said)

    assert settled(seen) == answer
    settle([seen])
    assert seen.data_type == (answer[0] if answer else "UNKNOWN")


def test_sightings_are_not_part_of_the_document():
    seen = column()
    saw(seen, Source.LOG_BY_NAME, "NUM")
    meta = ProvenanceMeta("2026-01-01", "0", "e", 0, 0)
    doc = Provenance(meta=meta, columns=[seen]).to_dict()

    assert "seen" not in doc["columns"][0]
    assert seen == column()
