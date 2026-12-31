from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Stub


def test_a_modify_that_renames_stays_a_stub_for_sas_dbt():
    program = read_program(
        "j.sas",
        "data work.v; a = 1; run;\n"
        "proc datasets lib=work; modify v; rename a=b; quit;\n",
    )

    assert isinstance(program.steps[-1], Stub)
    assert "renames or reshapes" in program.steps[-1].reason
