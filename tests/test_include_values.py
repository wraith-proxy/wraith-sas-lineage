"""An %include that is not supplied takes nothing from a later macro."""

from sas_lineage.translator.macros import expand

_MACRO = """%macro p(inset=, lib=);
  %let raw = &lib..&inset;
  data out.tgt; set &raw; y = val; keep y; run;
%mend;
%p(inset=src, lib=out);
"""


def _read(before: str) -> str:
    return expand(before + _MACRO, for_columns=True).text


def test_a_macro_keeps_its_parameters_after_a_missing_include():
    assert "set out.src;" in _read('%include "rc.sas";\n')


def test_a_macro_keeps_its_parameters_after_a_missing_macro():
    assert "set out.src;" in _read("%missing(x)\n")


def test_a_value_the_missing_include_could_change_stays_in_doubt():
    code = '%let t = a;\n%include "rc.sas";\ndata w; set d.&t; run;\n'
    assert "d.a;" not in expand(code, for_columns=True).text
