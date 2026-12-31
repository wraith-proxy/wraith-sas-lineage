"""Types, lengths and formats from hand-written code (#219)."""

from sas_lineage.parser.column_types import Source, saw, settle
from sas_lineage.parser.extractors._factory import new_column
from tests.test_parser.test_log_listing import _columns, _facts

_PROGRAM = """\
libname mart "/data/mart";
%let day = date9.;
data mart.orders;
    set raw.orders;
    length code $ 4 amount 8;
    format placed &day ship ddmmyy10.;
    attrib note format=$char20. length=$20;
    format seen &unset..;
    seen = placed;
    keep code amount placed ship note seen;
run;
%let day = yymmdd10.;
proc sql;
    create table mart.items as
    select code format=$6. length=6,
           qty * 1 as total format=&day,
           placed as due,
           ship
    from mart.orders;
quit;
"""


def test_a_user_program_states_types_lengths_and_formats(tmp_path):
    columns = _columns(tmp_path, "", _PROGRAM)

    assert _facts(columns["ORDERS.CODE"]) == ("CHAR", 4, None)
    assert _facts(columns["ORDERS.AMOUNT"]) == ("NUM", 8, None)
    assert _facts(columns["ORDERS.PLACED"]) == ("UNKNOWN", None, "date9.")
    assert _facts(columns["ORDERS.SHIP"]) == ("UNKNOWN", None, "ddmmyy10.")
    assert _facts(columns["ORDERS.NOTE"]) == ("CHAR", 20, "$char20.")
    assert _facts(columns["ITEMS.CODE"]) == ("CHAR", 6, "$6.")
    assert _facts(columns["ITEMS.TOTAL"]) == ("UNKNOWN", None, "yymmdd10.")
    assert _facts(columns["ORDERS.SEEN"]) == ("UNKNOWN", None, "&unset..")
    assert columns["ITEMS.CODE"]["format_evidence"] == "code_statement"
    assert columns["ORDERS.AMOUNT"]["length_evidence"] == "code_statement"


def test_a_listing_is_surer_than_the_code(tmp_path):
    log = (
        " Data Set Name        MART.ORDERS\n"
        " #    Variable    Type    Len    Format\n"
        " 1    amount      Num       8    BEST12.\n"
    )
    columns = _columns(tmp_path, log, _PROGRAM)

    assert _facts(columns["ORDERS.AMOUNT"]) == ("NUM", 8, "BEST12.")


_USER_WRITTEN = """\
/*==========================================================================*
 * Step:            Shape                                   A5X.AAZ00001 *
 * Transform:       User Written                                            *
 * Source Table:    IN - raw.orders                         A5X.AAG00001 *
 * Target Table:    OUT - mart.orders                       A5X.AAG00002 *
 *==========================================================================*/
libname mart "/data/mart";
%let jobID = %quote(AA);
%let etls_jobName = %quote(AA);
/*---- Start of User Written Code  ----*/
data mart.orders;
    set raw.orders;
    format placed date9.;
    keep placed;
run;
/*---- End of User Written Code  ----*/
"""


def test_a_user_written_step_states_a_format(tmp_path):
    columns = _columns(tmp_path, "", _USER_WRITTEN)

    assert columns["ORDERS.PLACED"]["format"] == "date9."
    assert columns["ORDERS.PLACED"]["format_evidence"] == "code_statement"


def test_a_format_not_worked_out_does_not_beat_a_known_one():
    column = new_column("tbl_x", "d")
    saw(column, Source.CODE_STATEMENT, format="&f.")
    saw(column, Source.METADATA_RUN, format="DATE9.")
    settle([column])

    assert (column.format, column.format_evidence) == (
        "DATE9.",
        "metadata_run",
    )


def test_a_value_worked_out_later_replaces_the_macro_as_written():
    column = new_column("tbl_x", "d")
    saw(column, Source.CODE_STATEMENT, format="&f.")
    saw(column, Source.CODE_STATEMENT, format="date9.")
    settle([column])

    assert column.format == "date9."


_DEFINED = """\
proc sql;
    create table mart.t (d num format=date9., id char(10) label='Key');
    insert into mart.t select d, id from raw.s;
quit;
"""


def test_column_definitions_with_modifiers_are_not_options(tmp_path):
    columns = _columns(tmp_path, "", _DEFINED)

    assert _facts(columns["T.D"]) == ("NUM", None, "date9.")
    assert _facts(columns["T.ID"]) == ("CHAR", 10, None)
    assert columns["T.D"]["format_evidence"] == "code_statement"


_DI_USER_WRITTEN = """\
/*==========================================================================*
 * Step:            Shape                                   A5X.AAZ00001 *
 * Transform:       User Written                                            *
 * Source Table:    IN - raw.orders                         A5X.AAG00001 *
 * Target Table:    OUT - mart.orders                       A5X.AAG00002 *
 *==========================================================================*/
libname mart "/data/mart";
%let jobID = %quote(AA);
%let etls_jobName = %quote(AA);
%let _INPUT_count = 1;
%let _INPUT1 = raw.orders;
%let _OUTPUT_count = 1;
%let _OUTPUT1 = mart.orders;
%let _OUTPUT1_col_count = 2;
%let _OUTPUT1_col0_name = placed;
%let _OUTPUT1_col0_table = mart.orders;
%let _OUTPUT1_col0_type = N;
%let _OUTPUT1_col0_format = datetime20.;
%let _OUTPUT1_col0_length = 8;
%let _OUTPUT1_col1_name = id;
%let _OUTPUT1_col1_table = mart.orders;
%let _OUTPUT1_col1_type = C;
%let _OUTPUT1_col1_length = 10;
/*---- Start of User Written Code  ----*/
data mart.orders;
    set raw.orders;
    length id $ 20;
    format placed date9.;
    keep id placed;
run;
/*---- End of User Written Code  ----*/
"""


def test_user_written_code_stands_above_the_column_macros(tmp_path):
    columns = _columns(tmp_path, "", _DI_USER_WRITTEN)
    placed, key = columns["ORDERS.PLACED"], columns["ORDERS.ID"]

    assert (placed["format"], placed["format_evidence"]) == (
        "date9.",
        "code_statement",
    )
    assert (key["length"], key["length_evidence"]) == (20, "code_statement")
    # What the code does not state is still the macros'.
    assert (placed["length"], placed["length_evidence"]) == (8, "di_macro")
    assert (placed["data_type"], key["data_type"]) == ("NUM", "CHAR")


def test_an_append_left_as_a_stub_keeps_what_was_said(tmp_path):
    code = """\
data mart.t;
    length id $ 10;
    format d date9.;
    stop;
run;
proc append base=mart.t data=raw.s(keep=d id);
run;
"""

    columns = _columns(tmp_path, "", code)

    assert _facts(columns["T.D"]) == ("UNKNOWN", None, "date9.")
    assert _facts(columns["T.ID"]) == ("CHAR", 10, None)
