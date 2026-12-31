"""One owner per block: a User program and the text between DI's User
Written markers go to the user reader; DI-generated blocks keep the
extractors. No extractor sees a block it does not own."""

from pathlib import Path

from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractor import ExtractResult

DI_JOB = """\
/*****************************************************
 * Step:        Load trips             A5BUSCO1.BQ000001 *
 * Transform:   Table Loader                              *
 *****************************************************/
proc sql;
  create table mart.generated_part as select trip_id from ods.trip;
quit;
/*****************************************************
 * Step:        Hand coded             A5BUSCO1.BQ000002 *
 * Transform:   User Written                              *
 *****************************************************/
/*---- Start of User Written Code  ----*/
proc sql;
  create table mart.hand_part as select trip_id from ods.trip;
quit;
/*---- End of User Written Code  ----*/
proc sql;
  create table mart.after_part as select trip_id from ods.trip;
quit;
"""


class Spy:
    def __init__(self):
        self.seen: list[str] = []

    def can_extract(self, code_block: str) -> bool:
        self.seen.append(code_block)
        return False

    def extract(self, *args) -> ExtractResult:
        raise AssertionError


def run(tmp_path: Path, name: str, text: str) -> tuple[Spy, dict]:
    code = tmp_path / "code"
    code.mkdir()
    (code / name).write_text(text)
    builder = ProvenanceBuilder(code, None, estate="bus")
    spy = Spy()
    builder.register(spy)
    return spy, builder.build()


def test_a_user_program_never_reaches_an_extractor(tmp_path):
    spy, _ = run(
        tmp_path,
        "prog.sas",
        "proc sql; create table mart.x as select a from ods.t; quit;\n",
    )
    assert spy.seen == []


def test_a_di_job_keeps_its_generated_blocks_and_gives_up_the_user_text(
    tmp_path,
):
    spy, _ = run(tmp_path, "di.sas", DI_JOB)
    text = "\n".join(spy.seen)
    assert "generated_part" in text
    assert "after_part" in text
    assert "hand_part" not in text
