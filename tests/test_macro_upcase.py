"""%UPCASE of a settled value decides an %IF condition."""

import pytest

from sas_lineage.translator.macros import expand

_MACRO = """%macro m(type=);
  %if %upcase(&type) eq SAS %then %do;
    data out.tgt; set out.src; y = val; keep y; run;
  %end;
%mend;
"""


@pytest.mark.parametrize("call, runs", [("sas", True), ("csv", False)])
def test_upcase_in_a_condition_is_worked_out(call, runs):
    text = expand(f"{_MACRO}%m(type={call});\n", for_columns=True).text
    assert ("set out.src;" in text) is runs
