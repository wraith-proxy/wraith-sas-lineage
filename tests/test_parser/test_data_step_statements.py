"""Every DATA step statement is typed from one closed table; one no row
describes, or a closer with nothing to close, is flagged."""

from sas_lineage.flag_refs import StepRef
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.extractors.data_step_statements import Kind, split
from sas_lineage.parser.log_resolver import LogResolver

_STEP = StepRef("j1", position=1)


def _run(code: str):
    _, cols, _, flags = DataStepExtractor().extract(
        code, LogResolver(None), _STEP, "d1"
    )
    return {c.name for c in cols}, flags


def _kinds(code: str) -> list[Kind]:
    return [s.kind for s in split(code) if s.kind != Kind.NULL]


def test_modify_step_statements_are_typed():
    code = "data m; modify m t; by id; replace; remove; run;"
    assert Kind.UNKNOWN not in _kinds(code)


def test_unknown_statement_is_flagged():
    _, flags = _run("data o; set i; frobnicate the thing; y = x; run;")
    assert any("frobnicate" in (f.snippet or "") for f in flags)


def test_unmatched_end_is_flagged():
    _, flags = _run("data o; set i; y = x; end; run;")
    assert any((f.snippet or "").strip() == "end" for f in flags)


def test_run_inside_macro_do_is_not_flagged():
    code = "data o; %do i=1 %to 2; set i; y = x; run; %end;"
    _, flags = _run(code)
    assert not flags


def test_automatic_variable_assignment_is_not_a_column():
    code = (
        "data o; modify m t; by id; if _iorc_=0 then replace;"
        " _iorc_=0; _error_=0; y = x; run;"
    )
    names, _ = _run(code)
    assert not {"_IORC_", "_ERROR_"} & {n.upper() for n in names}


def _sources(code: str) -> dict[str, set[str]]:
    _, cols, lineage, _ = DataStepExtractor().extract(
        code, LogResolver(None), _STEP, "d1"
    )
    names = {c.id: c.name for c in cols}
    found: dict[str, set[str]] = {}
    for e in lineage:
        found.setdefault(names[e.mart_column_id], set()).add(
            names[e.source_column_id]
        )
    return found


def test_apostrophe_in_star_comment_opens_no_string():
    code = "data w.o; set w.i; z = a; * don't; y = b; run;"
    assert _sources(code) == {"Z": {"A"}, "Y": {"B"}}


def test_apostrophe_in_multiline_star_comment():
    code = "data w.o;\n set w.i;\n * don't use this;\n z = a;\n run;"
    assert _sources(code) == {"Z": {"A"}}


def test_double_quote_in_star_comment():
    code = 'data w.o; set w.i; * say "hi; z = a; run;'
    assert _sources(code) == {"Z": {"A"}}


def test_star_mid_statement_is_multiplication():
    code = "data w.o; set w.i; z = a * b; run;"
    assert _sources(code) == {"Z": {"A", "B"}}


def test_apostrophe_in_macro_star_comment():
    code = "data w.o; set w.i; %* don't; z = a; run;"
    assert _sources(code) == {"Z": {"A"}}


def test_run_inside_macro_do_with_statements_after_is_flagged():
    code = "data a; set b; %if &x %then %do; y=1; run; %end; z=2; run;"
    _, flags = _run(code)
    assert any("run" in (f.context or "").lower() for f in flags)
