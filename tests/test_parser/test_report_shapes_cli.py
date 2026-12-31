"""The output tables of PROC CONTENTS, COMPARE and CORR. The columns are
worked out by hand from the SAS documentation of the three procedures, and
every program is an invented bus company one.
"""

import pytest

from tests.test_parser.test_report_tables_cli import run, table
from tests.test_parser.test_small_di_forms import job
from tests.test_parser.test_user_program_lineage import hops, parse

# the columns of `proc contents out=`: what describes a table and its columns
CONTENTS = set(
    "libname memname memlabel typemem name type length varnum label format "
    "formatl formatd informat informl informd just npos nobs engine crdate "
    "modate delobs idxusage memtype idxcount protect flags compress reuse "
    "sorted sortedby charset collate nodupkey noduprec encrypt pointobs "
    "genmax gennum gennext transcod".split()
)
UNSOURCED = {name: set() for name in CONTENTS}


@pytest.mark.parametrize(
    "step",
    [
        "proc contents data=src.trips out=mart.o; run;",
        "proc contents data=src.trips out=mart.o noprint; run;",
        "proc contents data=src.trips short order=varnum out=mart.o; run;",
        "proc contents data=src._all_ out=mart.o memtype=data nods; run;",
    ],
)
def test_contents_out_lists_the_fixed_columns(tmp_path, step):
    assert run(tmp_path, step) == (UNSOURCED, [])


def test_contents_out_data_set_options(tmp_path):
    step = (
        "proc contents data=src.trips noprint\n"
        "  out=mart.o(keep=memname name nobs rename=(name=column)); run;"
    )

    assert run(tmp_path, step) == (
        {"memname": set(), "column": set(), "nobs": set()},
        [],
    )


def test_contents_out2_is_not_listed(tmp_path):
    step = "proc contents data=src.trips out2=mart.o noprint; run;"

    columns, gaps = run(tmp_path, step)

    assert (columns, len(gaps)) == ({}, 1)


def test_an_option_of_contents_that_is_not_known_is_named(tmp_path):
    step = "proc contents data=src.trips out=mart.o details zap; run;"

    columns, gaps = run(tmp_path, step)

    assert set(columns) == CONTENTS
    assert len(gaps) == 1
    assert (
        "what ZAP of PROC CONTENTS does to the columns is not known"
        in gaps[0]["context"]
    )


def test_contents_in_proc_datasets(tmp_path):
    step = (
        "proc datasets lib=src nolist;\n"
        "  contents data=trips out=mart.o(drop=crdate modate);\n"
        "quit;"
    )

    columns, gaps = run(tmp_path, step)

    assert (set(columns), gaps) == (CONTENTS - {"crdate", "modate"}, [])


def test_a_job_the_etl_tool_wrote_lists_contents_too(tmp_path):
    step = "proc contents data=src.trips out=mart.o noprint; run;\n"

    found = parse(tmp_path, {"j.sas": job(step)})

    columns, gaps = table(found, "o")
    assert (set(columns), gaps) == (CONTENTS, [])


# -- PROC COMPARE

PLAN = "data work.plan; set stage.plan(keep=route fare stop zone); run;\n"
SEEN = "data work.seen; set stage.seen(keep=route fare stop km); run;\n"


def compared(tmp_path, step: str, before: str = PLAN + SEEN):
    """Each column of mart.o with the `table.column`s it reads, and the
    Gaps of mart.o."""
    found = parse(tmp_path, {"j.sas": before + step})
    tables = {t["id"]: t for t in found["tables"]}
    mine = next(i for i, t in tables.items() if t["name"].lower() == "o")
    columns = {
        c["name"].lower(): set()
        for c in found["columns"]
        if c["table_id"] == mine
    }
    for target, source in hops(found):
        if target.startswith("mart.o."):
            columns[target.removeprefix("mart.o.")].add(
                source.removeprefix("work.")
            )
    return columns, [g for g in found["gaps"] if g["table_id"] == mine]


def both(*names: str) -> dict[str, set[str]]:
    return {n: {f"plan.{n}", f"seen.{n}"} for n in names}


MADE_UP = {"_type_": set(), "_obs_": set()}


@pytest.mark.parametrize("base", ["base", "data"])
@pytest.mark.parametrize("other", ["compare", "comp"])
def test_compare_reads_both_tables(tmp_path, base, other):
    step = (
        f"proc compare {base}=work.plan {other}=work.seen out=mart.o\n"
        "  outall noprint; by route; id stop; var fare; run;"
    )

    assert compared(tmp_path, step) == (
        MADE_UP | both("route", "stop", "fare"),
        [],
    )


def test_compare_without_var_takes_the_variables_of_both_tables(tmp_path):
    step = (
        "proc compare base=work.plan compare=work.seen out=mart.o noprint\n"
        "  outdif outnoequal criterion=0.1 method=absolute; id route; run;"
    )

    assert compared(tmp_path, step) == (
        MADE_UP | both("route", "fare", "stop"),
        [],
    )


def test_compare_with_names_each_column_after_the_var_variable(tmp_path):
    step = (
        "proc compare base=work.plan compare=work.seen out=mart.o noprint;\n"
        "  var fare zone; with km; run;"
    )

    assert compared(tmp_path, step) == (
        MADE_UP
        | {
            "fare": {"plan.fare", "seen.km"},
            "zone": {"plan.zone", "seen.zone"},
        },
        [],
    )


def test_compare_within_one_table(tmp_path):
    step = (
        "proc compare base=work.plan out=mart.o noprint;\n"
        "  var fare; with zone; run;"
    )

    assert compared(tmp_path, step) == (
        MADE_UP | {"fare": {"plan.fare", "plan.zone"}},
        [],
    )


def test_compare_data_set_options(tmp_path):
    step = (
        "proc compare base=work.plan(rename=(fare=price))\n"
        "  compare=work.seen(rename=(fare=price)) noprint\n"
        "  out=mart.o(drop=_obs_ rename=(price=cost)); var price; run;"
    )

    assert compared(tmp_path, step) == (
        {"_type_": set(), "cost": {"plan.fare", "seen.fare"}},
        [],
    )


@pytest.mark.parametrize(
    "before",
    [
        PLAN,
        SEEN,
        PLAN + "data work.seen; set stage.seen; extra = 1; run;\n",
        PLAN
        + "data work.seen; set stage.seen(keep=route); run;\n"
        + "proc frog data=work.plan out=work.seen; run;\n",
    ],
)
def test_compare_of_a_table_whose_columns_are_not_known(tmp_path, before):
    step = (
        "proc compare base=work.plan compare=work.seen out=mart.o noprint;\n"
        "  id route; run;"
    )

    columns, gaps = compared(tmp_path, step, before)

    assert set(columns) == {"_type_", "_obs_", "route"}
    assert len(gaps) == 1
    assert "columns of both tables" in gaps[0]["context"]


@pytest.mark.parametrize(
    ("option", "named"), [("zap", "ZAP"), ("outstats=mart.s", "OUTSTATS")]
)
def test_an_option_of_compare_that_is_not_known_is_named(
    tmp_path, option, named
):
    step = (
        "proc compare base=work.plan compare=work.seen out=mart.o\n"
        f"  {option}; var fare; run;"
    )

    _, gaps = compared(tmp_path, step)

    assert len(gaps) == 1
    assert f"what {named} of PROC COMPARE" in gaps[0]["context"]


# -- PROC CORR

HEADS = {"_type_": set(), "_name_": {"fare", "delay"}}


def corr(statements: str, head: str = "noprint outp=mart.o") -> str:
    return f"proc corr data=src.trips {head};\n{statements}\nrun;\n"


@pytest.mark.parametrize("option", ["outp", "outs", "outk", "outh", "out"])
def test_corr_data_sets_hold_the_var_variables(tmp_path, option):
    step = corr("var fare delay;", f"noprint {option}=mart.o")

    assert run(tmp_path, step) == (
        HEADS | {"fare": {"fare", "delay"}, "delay": {"fare", "delay"}},
        [],
    )


def test_corr_with_by_weight_and_partial(tmp_path):
    step = corr(
        "by depot; var fare delay; with km; partial zone; weight w; freq f;",
        "outp=mart.o cov nomiss alpha nosimple",
    )

    every = {"km", "zone", "w", "f"}
    assert run(tmp_path, step) == (
        {
            "depot": {"depot"},
            "_type_": set(),
            "_name_": {"km"},
            "fare": {"fare"} | every,
            "delay": {"delay"} | every,
        },
        [],
    )


def test_corr_without_var_does_not_know_the_variables(tmp_path):
    columns, gaps = run(tmp_path, corr("by depot;"))

    assert columns == {"depot": {"depot"}, "_type_": set(), "_name_": set()}
    assert len(gaps) == 1
    assert "every numeric variable" in gaps[0]["context"]


def test_corr_outpls_is_not_listed(tmp_path):
    step = corr("var fare delay;", "noprint outpls=mart.o")

    columns, gaps = run(tmp_path, step)

    assert (columns, [g["reason"] for g in gaps]) == ({}, ["step_not_read"])


def test_an_option_of_corr_that_is_not_known_is_named(tmp_path):
    columns, gaps = run(tmp_path, corr("var fare delay;", "outp=mart.o zap"))

    assert set(columns) == {"_type_", "_name_", "fare", "delay"}
    assert len(gaps) == 1
    assert "what ZAP of PROC CORR" in gaps[0]["context"]


def ods(name: str, statements: str = "var fare delay;", head: str = "") -> str:
    return f"ods output {name}=mart.o;\n" + corr(statements, head)


PAIRED = {"fare", "delay"}
SIMPLE = dict.fromkeys("nobs mean stddev sum min max".split(), PAIRED)


@pytest.mark.parametrize(
    "name", ["PearsonCorr", "SpearmanCorr", "KendallCorr", "HoeffdingCorr"]
)
def test_an_ods_correlation_table(tmp_path, name):
    columns, gaps = run(tmp_path, ods(name, head="nomiss"))

    assert columns == {
        "variable": PAIRED,
        "fare": PAIRED,
        "delay": PAIRED,
        "pfare": PAIRED,
        "pdelay": PAIRED,
    }
    # labels are not seen in the code, so the Label column may be there
    assert len(gaps) == 1
    assert "Label" in gaps[0]["context"]
    assert "missing" not in gaps[0]["context"]


@pytest.mark.parametrize("name", ["Cov", "SSCP", "CSSCP"])
def test_an_ods_covariance_table_with_a_with_statement(tmp_path, name):
    step = ods(name, "by depot; var fare delay; with km;")

    columns, gaps = run(tmp_path, step)

    assert columns == {
        "depot": {"depot"},
        "variable": {"km"},
        "fare": {"fare", "km"},
        "delay": {"delay", "km"},
    }
    assert "missing values" in gaps[0]["context"]


@pytest.mark.parametrize(
    ("name", "columns"),
    [
        ("SimpleStats", {"variable": PAIRED} | SIMPLE),
        ("CronbachAlpha", {"variables": set(), "alpha": PAIRED}),
        (
            "CronbachAlphaDel",
            {"variable": PAIRED}
            | dict.fromkeys(
                ["rawcorr", "rawalpha", "stdcorr", "stdalpha"], PAIRED
            ),
        ),
        ("VarInformation", {"nvars": set(), "variables": set()}
         | {"varnames": PAIRED}),
    ],
)  # fmt: skip
def test_the_other_ods_tables_of_corr(tmp_path, name, columns):
    assert run(tmp_path, ods(name, head="alpha"))[0] == columns


@pytest.mark.parametrize(
    ("name", "first", "second", "computed"),
    [
        (
            "FisherPearsonCorr",
            "var",
            "withvar",
            "nobs corr zval biasadj correst lcl ucl pvalue",
        ),
        (
            "PolychoricCorr",
            "var",
            "withvar",
            "nobs corr stderr waldchisq probwaldchisq lrchisq problrchisq",
        ),
        (
            "PolyserialCorr",
            "contvar",
            "ordvar",
            "nobs corr stderr waldchisq probwaldchisq lrchisq problrchisq",
        ),
    ],
)
def test_an_ods_table_of_pairs(tmp_path, name, first, second, computed):
    step = ods(name, "var fare; with km;", "fisher polychoric")

    both_read = {"fare", "km"}
    assert run(tmp_path, step) == (
        {first: both_read, second: both_read}
        | dict.fromkeys(computed.split(), both_read),
        [],
    )


def test_a_label_in_the_code_is_a_column_of_an_ods_table(tmp_path):
    step = "data src.trips; set src.all; label fare='Fare'; run;\n" + ods(
        "SimpleStats"
    )

    columns, gaps = run(tmp_path, step)

    assert (columns["label"], gaps) == (PAIRED, [])


def test_a_name_too_long_for_its_p_column(tmp_path):
    long = "a" * 32
    columns, gaps = run(tmp_path, ods("PearsonCorr", f"var fare {long};"))

    assert set(columns) == {"variable", "fare", long, "pfare"}
    assert "32" in gaps[0]["context"]


@pytest.mark.parametrize(
    ("head", "named"),
    [
        ("noprob", "NOPROB"),
        ("rank", "RANK"),
        ("fisher(biasadj=no)", "FISHER"),
    ],
)
def test_an_option_that_reshapes_an_ods_table(tmp_path, head, named):
    _, gaps = run(tmp_path, ods("PearsonCorr", head=head))

    assert named in gaps[0]["context"]


def test_an_ods_table_of_corr_that_is_not_measured(tmp_path):
    columns, gaps = run(tmp_path, ods("PearsonCov"))

    assert (columns, [g["reason"] for g in gaps]) == ({}, ["step_not_read"])


def test_ods_output_inside_a_corr_step_leaves_outp(tmp_path):
    step = (
        "proc corr data=src.trips outp=mart.o;\n"
        "  ods output CronbachAlpha=mart.a; var fare delay; run;"
    )
    found = parse(tmp_path, {"j.sas": step})

    assert set(table(found, "o")[0]) == {"_type_", "_name_", "fare", "delay"}
    assert set(table(found, "a")[0]) == {"variables", "alpha"}


def test_an_etl_job_lists_contents_of_proc_datasets(tmp_path):
    step = (
        "proc datasets lib=src nolist;\n"
        "  contents data=trips out=mart.o;\nquit;\n"
    )

    found = parse(tmp_path, {"j.sas": job(step)})

    columns, gaps = table(found, "o")
    assert (set(columns), gaps) == (CONTENTS, [])


def test_compare_in_a_job_the_etl_tool_wrote(tmp_path):
    step = (
        "data work.plan; set stage.plan(keep=route fare); run;\n"
        "proc compare base=work.plan compare=work.plan out=mart.o noprint;\n"
        "run;\n"
    )

    assert compared(tmp_path, job(step), "") == (
        MADE_UP | {"route": {"plan.route"}, "fare": {"plan.fare"}},
        [],
    )


@pytest.mark.parametrize("option", ["outp", "out"])
def test_sscp_adds_an_intercept_column(tmp_path, option):
    step = corr("var fare delay;", f"noprint sscp csscp {option}=mart.o")

    columns, gaps = run(tmp_path, step)

    assert (columns["intercept"], gaps) == (PAIRED, [])
    assert set(columns) == {"_type_", "_name_", "fare", "delay", "intercept"}


def test_sscp_beside_a_rank_correlation_data_set(tmp_path):
    step = corr("var fare delay;", "noprint sscp outs=mart.o")

    columns, gaps = run(tmp_path, step)

    assert set(columns) == {"_type_", "_name_", "fare", "delay"}
    assert "Intercept" in gaps[0]["context"]


@pytest.mark.parametrize(
    "given",
    ["where=(c=d)", "where=(k='out=m.z')"],
)
def test_an_option_inside_brackets_or_quotes_names_no_table(tmp_path, given):
    step = (
        f"proc compare base=work.plan({given})\n"
        "  compare=work.seen out=mart.o; var route; run;"
    )

    assert compared(tmp_path, step) == (MADE_UP | both("route"), [])


@pytest.mark.parametrize(
    "step",
    [
        "proc contents data=src.trips(rename=(out=c)) out=mart.o; run;",
        "proc contents data=src.trips(where=(k='out=m.z')) out=mart.o; run;",
        "proc freq data=src.trips(rename=(out=c)); tables fare / out=mart.o;",
        "proc tabulate data=src.trips(rename=(out=c)) out=mart.o;\n"
        "  class fare; table fare; run;",
    ],
    ids=["rename", "quoted", "freq", "tabulate"],
)
def test_an_out_inside_brackets_makes_no_table(tmp_path, step):
    found = parse(tmp_path, {"j.sas": step})

    names = {t["name"].lower() for t in found["tables"]}
    assert names <= {"trips", "o"} and "o" in names


def test_contents_out2_in_proc_datasets_has_a_gap(tmp_path):
    step = (
        "proc datasets lib=src nolist;\n"
        "  contents data=trips out2=mart.o;\nquit;\n"
    )

    columns, gaps = run(tmp_path, step)

    assert (columns, len(gaps)) == ({}, 1)


def test_contents_spells_its_columns_as_the_output_options_do(tmp_path):
    step = (
        "proc contents data=src.trips out=mart.o(keep=name) order=varnum\n"
        "  short; run;\nproc contents data=src.trips out=mart.p order=varnum;"
    )

    found = parse(tmp_path, {"j.sas": step})

    assert {"name", "VARNUM"} <= {c["name"] for c in found["columns"]}


@pytest.mark.parametrize("option", ["spearman", "nosimple"])
def test_simple_statistics_that_are_not_measured_keep_their_gap(
    tmp_path, option
):
    step = corr("var fare; ods output SimpleStats=mart.o;", option)

    columns, gaps = run(tmp_path, step)

    assert (columns, len(gaps)) == ({}, 1)


def test_a_partly_listed_table_is_not_taken_as_whole(tmp_path):
    """The ETL tool's job: `stats` may hold more than is listed."""
    step = (
        "data work.plan; set stage.plan(keep=route fare); run;\n"
        "proc corr data=stage.trips outp=work.stats; run;\n"
        "proc compare base=work.stats compare=work.plan out=mart.o; run;\n"
    )

    assert len(compared(tmp_path, job(step), "")[1]) == 1


@pytest.mark.parametrize("option", ["outplc", "outpls"])
def test_corr_writes_the_latent_correlations_like_outp(tmp_path, option):
    method = "polychoric" if option == "outplc" else "polyserial"
    step = corr("var fare; with km;", f"noprint {method} {option}=mart.o")

    columns, gaps = run(tmp_path, step)

    assert (columns, gaps) == (
        {
            "_type_": set(),
            "_name_": {"km"},
            "fare": {"fare", "km"},
        },
        [],
    )


def in_a_macro(step: str) -> str:
    return f"%macro fit(limit);\n{step}\n%mend;\n%fit(4);\n%fit(8);\n"


@pytest.mark.parametrize(
    ("head", "statements", "names"),
    [
        (
            "noprint outpls=mart.o polyserial(converge=1e-8 maxiter=&limit)",
            "",
            "_type_ _name_ fare",
        ),
        (
            "polychoric(maxiter=&limit)",
            "ods output PolychoricCorr=mart.o;\n",
            "var withvar nobs corr stderr waldchisq probwaldchisq lrchisq "
            "problrchisq",
        ),
    ],
)
def test_a_corr_table_a_macro_makes_is_listed(
    tmp_path, head, statements, names
):
    step = in_a_macro(statements + corr("var fare; with km;", head))

    columns, gaps = run(tmp_path, step)

    assert (set(columns), gaps) == (set(names.split()), [])


def test_a_fisher_option_from_a_macro_call_is_not_guessed(tmp_path):
    step = in_a_macro(
        "ods output FisherPearsonCorr=mart.o;\n"
        + corr("var fare; with km;", "fisher(biasadj=&limit)")
    )

    columns, gaps = run(tmp_path, step)

    assert columns == {}
    assert gaps


@pytest.mark.parametrize(
    ("name", "columns"),
    [
        ("PartialSpearmanCorr", "variable fare delay pfare pdelay"),
        ("PartialKendallCorr", "variable fare delay"),
        ("PartialCov", "variable fare delay"),
        ("PartialCSSCP", "variable fare delay"),
    ],
)
def test_the_partial_ods_tables_of_corr(tmp_path, name, columns):
    step = ods(name, "var fare delay; partial km;", "nomiss")

    found = run(tmp_path, step)[0]

    assert set(found) == set(columns.split())
    assert found["fare"] >= {"fare", "km"}


@pytest.mark.parametrize(
    "name", ["FisherPearsonPartialCorr", "FisherSpearmanPartialCorr"]
)
def test_the_partial_ods_tables_of_fisher(tmp_path, name):
    step = ods(name, "var fare delay; partial km;", "fisher")

    found, gaps = run(tmp_path, step)

    assert set(found) == set(
        "var withvar nobs npartial corr zval biasadj correst lcl ucl "
        "pvalue".split()
    )
    assert gaps == [] and found["npartial"] == {"fare", "delay", "km"}


def typed_corr(
    rows: str,
    labels: str = "",
    between: str = "",
    head: str = "",
    name: str = "PearsonCorr",
) -> str:
    return (
        f"data work.t;\n{labels}input fare delay;\ndatalines;\n{rows}\n;\n"
        f"{between}ods output {name}=mart.o;\n"
        f"proc corr data=work.t {head}; var fare delay; run;\n"
    )


def listed(tmp_path, code: str) -> tuple[list[str], list[str]]:
    p = parse(tmp_path, {"j.sas": code})
    ident = next(t["id"] for t in p["tables"] if t["name"].lower() == "o")
    columns = [
        c["name"].lower() for c in p["columns"] if c["table_id"] == ident
    ]
    return columns, [g["context"] for g in p["gaps"] if g["table_id"] == ident]


ALL_THERE = "1 2\n3 5\n4 4"
ONE_MISSING = "1 2\n3 .\n4 4\n5 7"
MATRIX = ["variable", "fare", "delay", "pfare", "pdelay"]


def test_typed_rows_without_a_label_or_a_gap_in_them_settle_the_table(
    tmp_path,
):
    assert listed(tmp_path, typed_corr(ALL_THERE)) == (MATRIX, [])


def test_a_label_of_the_typed_table_is_a_column_after_variable(tmp_path):
    code = typed_corr(ALL_THERE, "label delay='Minutes late';\n")

    assert listed(tmp_path, code) == (
        ["variable", "label", *MATRIX[1:]],
        [],
    )


def test_a_missing_value_gives_the_pair_counts(tmp_path):
    columns, gaps = listed(tmp_path, typed_corr(ONE_MISSING))

    assert (columns, gaps) == ([*MATRIX, "nfare", "ndelay"], [])


def test_simple_statistics_have_the_label_last(tmp_path):
    code = typed_corr(
        ALL_THERE, "attrib fare label='Fare';\n", name="SimpleStats"
    )

    assert listed(tmp_path, code) == (
        "variable nobs mean stddev sum min max label".split(),
        [],
    )


def test_nomiss_gives_no_pair_counts(tmp_path):
    code = typed_corr(ONE_MISSING, head="nomiss")

    assert listed(tmp_path, code) == (MATRIX, [])


@pytest.mark.parametrize(
    "between",
    [
        "data work.t; set work.t; if fare>2 then delay=.; run;\n",
        "proc sort data=work.t nodupkey; by fare; run;\n",
        "options obs=2;\n",
    ],
)
def test_typed_rows_a_step_changed_settle_nothing(tmp_path, between):
    gaps = listed(tmp_path, typed_corr(ALL_THERE, between=between))[1]

    assert len(gaps) == 1
    assert "Label" in gaps[0] and "missing" in gaps[0]


def test_rows_missing_as_a_whole_keep_the_gap_of_the_pair_counts(tmp_path):
    columns, gaps = listed(tmp_path, typed_corr("1 2\n. .\n4 4\n5 7"))

    assert columns == MATRIX
    assert len(gaps) == 1 and "missing" in gaps[0]


def test_by_groups_of_full_rows_have_no_pair_counts(tmp_path):
    code = (
        "data work.t; input depot fare delay; datalines;\n"
        "1 1 2\n1 3 5\n2 4 4\n2 6 9\n;\n"
        "ods output PearsonCorr=mart.o;\n"
        "proc corr data=work.t; by depot; var fare delay; run;\n"
    )

    assert listed(tmp_path, code) == (["depot", *MATRIX], [])
