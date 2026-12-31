"""A program cut off after any statement is read without an error of the
tool (#291). The small fixtures, so it stays quick."""

from pathlib import Path

import pytest

from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.translator.statements import split_statements

_FIXTURES = Path(__file__).parent / "fixtures"
_PROGRAMS = sorted([_FIXTURES / "sample_job.sas", *_FIXTURES.glob("d*/*.sas")])


def _cuts(text):
    end = 0
    for statement in split_statements("p", text):
        end = text.index(statement.text, end) + len(statement.text)
        yield text[:end] + "\n"


@pytest.mark.parametrize("program", _PROGRAMS, ids=lambda p: p.stem)
def test_cut_off_after_each_statement(tmp_path, program):
    cut_file = tmp_path / program.name
    for cut in _cuts(program.read_text()):
        cut_file.write_text(cut)
        builder = ProvenanceBuilder.with_default_extractors(
            tmp_path, None, estate="cut"
        )

        flags = builder.build().flags

        assert not builder.failures, cut
        unread = [f for f in flags if "could not be read (" in f.context]
        assert not unread, cut
