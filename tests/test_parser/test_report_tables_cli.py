"""The output tables of PROC UNIVARIATE and FREQ. The columns are worked out
by hand from the SAS documentation of the two procedures, and every program
is an invented bus company one.
"""

import pytest

from tests.test_parser.test_small_di_forms import job
from tests.test_parser.test_user_program_lineage import hops, parse

TRIPS = "src.trips"


def table(p: dict, name: str) -> tuple[dict[str, set[str]], list[dict]]:
    """Each column of mart.`name` with the columns of src.trips it reads,
    and the Gaps of the table."""
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    columns = {
        c["name"].lower(): set()
        for c in p["columns"]
        if found[c["table_id"]] == name
    }
    prefix = f"mart.{name}."
    for target, source in hops(p):
        if target.startswith(prefix):
            column = source.removeprefix(f"{TRIPS}.")
            columns[target.removeprefix(prefix)].add(column)
    ident = next(i for i, n in found.items() if n == name)
    return columns, [g for g in p["gaps"] if g["table_id"] == ident]


def all_hops(p: dict) -> list[tuple[str, str]]:
    tables = {t["id"]: t for t in p["tables"]}

    def label(i):
        c = next(c for c in p["columns"] if c["id"] == i)
        t = tables[c["table_id"]]
        return f"{t['libref']}.{t['name']}.{c['name']}".lower()

    return [
        (label(h["mart_column_id"]), label(h["source_column_id"]))
        for h in p["lineage_chain"]
    ]


def run(tmp_path, code: str, name: str = "o"):
    return table(parse(tmp_path, {"j.sas": code}), name)


def univariate(statements: str, head: str = "noprint") -> str:
    return f"proc univariate data={TRIPS} {head};\n{statements}\nrun;\n"


def test_output_names_match_the_var_list_by_place(tmp_path):
    step = univariate(
        "by depot; class route; id trip;\n"
        "var fare delay; weight riders;\n"
        "output out=mart.o mean=mf md n=trips;"
    )

    assert run(tmp_path, step) == (
        {
            "depot": {"depot"},
            "route": {"route"},
            "mf": {"fare", "riders"},
            "md": {"delay", "riders"},
            "trips": {"fare"},
        },
        [],
    )


def test_percentiles_are_named_by_prefix_and_point(tmp_path):
    step = univariate(
        "var fare delay;\noutput out=mart.o pctlpts=2.5 97.5 pctlpre=f_ d_;"
    )

    assert run(tmp_path, step) == (
        {
            "f_2_5": {"fare"},
            "f_97_5": {"fare"},
            "d_2_5": {"delay"},
            "d_97_5": {"delay"},
        },
        [],
    )


def test_percentile_names_and_a_range_of_points(tmp_path):
    step = univariate(
        "var fare;\n"
        "output out=mart.o pctlpts=10 to 30 by 10 pctlpre=p pctlname=lo;"
    )

    columns, gaps = run(tmp_path, step)

    assert (set(columns), gaps) == ({"plo", "p20", "p30"}, [])


def test_output_data_set_options_rename_and_drop(tmp_path):
    step = univariate(
        "by depot; var fare;\n"
        "output out=mart.o(drop=depot rename=(m=avg)) mean=m std=s;"
    )

    assert run(tmp_path, step) == ({"avg": {"fare"}, "s": {"fare"}}, [])


def test_a_later_step_reads_the_listed_columns(tmp_path):
    step = univariate("var fare; output out=work.s mean=m;") + (
        "data mart.o; set work.s; twice=m*2; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    # the trail goes on through work.s to what m was computed from
    assert {
        ("mart.o.m", "src.trips.fare"),
        ("mart.o.twice", "src.trips.fare"),
    } <= set(all_hops(p))
    assert not p["gaps"]


def test_outtable_has_one_column_for_each_statistic(tmp_path):
    step = univariate("var fare; weight riders;", "noprint outtable=mart.o")

    columns, gaps = run(tmp_path, step)

    # no label is seen, but the data may have one
    (gap,) = gaps
    assert "_LABEL_" in gap["context"]
    assert len(columns) == 47
    assert columns["_var_"] == {"fare"}
    assert columns["_mean_"] == {"fare", "riders"}
    assert columns["_stdqn_"] == {"fare", "riders"}
    assert columns["_max_"] == {"fare"}


def test_the_bins_and_the_fitted_curve_of_a_histogram(tmp_path):
    step = univariate(
        "class route; var fare;\n"
        "histogram fare / normal(noprint) kernel outhistogram=mart.o\n"
        "  outkernel=mart.k endpoints=0 to 9 by 3;"
    )

    p = parse(tmp_path, {"j.sas": step})

    columns, gaps = table(p, "o")
    assert set(columns) == set(
        "route _var_ _minpt_ _obspct_ _count_ _curve_ _exppct_".split()
    )
    assert (columns["_count_"], gaps) == ({"fare"}, [])
    columns, gaps = table(p, "k")
    assert set(columns) == set(
        "route _var_ _type_ _c_ _value_ _percent_ _density_".split()
    )
    assert (columns["_density_"], gaps) == ({"fare"}, [])


def test_a_keyword_that_is_no_statistic_keeps_the_gap(tmp_path):
    step = univariate("var fare; output out=mart.o middle=m;")

    columns, gaps = run(tmp_path, step)

    assert columns == {}
    assert [g["reason"] for g in gaps] == ["step_not_read"]


def test_a_step_of_a_job_the_etl_tool_wrote_is_read_the_same(tmp_path):
    step = univariate("var fare; output out=mart.o mean=m;")

    assert run(
        tmp_path, job(step).replace("User Written", "Summary Stats")
    ) == ({"m": {"fare"}}, [])


def freq(statements: str) -> str:
    return f"proc freq data={TRIPS} noprint;\n{statements}\nrun;\n"


@pytest.mark.parametrize(
    "request_, options, columns",
    [
        ("route", "outcum", "route count percent cum_freq cum_pct"),
        ("route", "outpct outexpect", "route count percent"),
        (
            "route*late",
            "outcum outpct outexpect",
            "route late count expected percent pct_row pct_col",
        ),
        (
            "depot*route*late",
            "outpct",
            "depot route late count percent pct_tabl pct_row pct_col",
        ),
    ],
)
def test_the_options_of_tables_out(tmp_path, request_, options, columns):
    step = freq(f"tables {request_} / out=mart.o {options};")

    found, gaps = run(tmp_path, step)

    assert (set(found), gaps) == (set(columns.split()), [])


def test_each_count_reads_the_request_and_the_weight(tmp_path):
    step = freq(
        "by depot; weight riders;\n"
        "tables zone*(route late) / out=mart.o outpct;"
    )

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert found["pct_row"] == {"zone", "late", "riders"}
    assert (found["zone"], found["depot"]) == ({"zone"}, {"depot"})
    assert "route" not in found


def test_output_of_a_one_way_table_is_listed_in_full(tmp_path):
    step = freq("tables route late / chisq; output out=mart.o n chisq;")

    assert run(tmp_path, step) == (
        {name: {"late"} for name in ("n", "_pchi_", "df_pchi", "p_pchi")},
        [],
    )


def test_output_names_what_only_some_shapes_have(tmp_path):
    step = freq(
        "by depot; tables zone*route*late / cmh chisq relrisk;\n"
        "output out=mart.o n lrchi relrisk;"
    )

    found, gaps = run(tmp_path, step)

    assert set(found) == set("depot zone n _lrchi_ df_lrchi p_lrchi".split())
    assert found["p_lrchi"] == {"zone", "route", "late"}
    (gap,) = gaps
    assert not gap.get("column_id")
    for name in "_RROR_ L_RROR _RRC1_ U_RRC2".split():
        assert name in gap["context"]


def test_a_later_step_that_names_one_of_them_lists_it(tmp_path):
    step = freq("tables route*late / or; output out=work.s or;") + (
        "data mart.o; set work.s; odds=_rror_; keep odds; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    assert "_rror_" in {c["name"].lower() for c in p["columns"]}
    assert p["gaps"]


def test_limits_of_a_measure_are_listed_with_cl(tmp_path):
    step = freq("tables route*late / cl; output out=mart.o gamma;")

    found, gaps = run(tmp_path, step)

    assert (set(found), gaps) == (
        {"_gamma_", "e_gamma", "l_gamma", "u_gamma"},
        [],
    )


ODS = {
    "OneWayFreqs": (
        "proc freq data=src.trips; tables route late; run;",
        "table route f_route late f_late frequency percent cumfrequency "
        "cumpercent",
    ),
    "ChiSq": (
        "proc freq data=src.trips; tables route*late / chisq; run;",
        "table statistic df value prob",
    ),
    "Quantiles": (
        "proc univariate data=src.trips; class route; var fare; run;",
        "route varname quantile estimate",
    ),
    "ExtremeObs": (
        "proc univariate data=src.trips; id trip; var fare; run;",
        "varname low high lowobs highobs trip_low trip_high",
    ),
}


@pytest.mark.parametrize("name", ODS)
def test_an_ods_table_the_code_settles_is_listed(tmp_path, name):
    step, columns = ODS[name]

    found, gaps = run(tmp_path, f"ods output {name}=mart.o;\n{step}\n")

    assert (set(found), gaps) == (set(columns.split()), [])


def test_an_ods_statement_inside_the_step(tmp_path):
    step = univariate("ods output Moments=mart.o; var fare;", "")

    found, gaps = run(tmp_path, step)

    assert (found["nvalue1"], found["label1"], gaps) == ({"fare"}, set(), [])


def test_an_ods_table_that_is_not_known_keeps_its_gap(tmp_path):
    step = (
        "ods output Measures=mart.o;\n"
        "proc freq data=src.trips; tables route*late / measures; run;\n"
    )

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


def test_the_summary_table_of_proc_means(tmp_path):
    step = (
        "ods output Summary=mart.o;\n"
        "proc means data=src.trips mean std; class route; var fare; run;\n"
    )

    found, gaps = run(tmp_path, step)

    assert set(found) == set(
        "route nobs vname_fare fare_mean fare_stddev".split()
    )
    assert found["fare_stddev"] == {"fare"}
    (gap,) = gaps
    assert "Label_" in gap["context"]


def tabulate(statements: str) -> str:
    return f"proc tabulate data={TRIPS} out=mart.o;\n{statements}\nrun;\n"


def test_tabulate_names_each_statistic_after_its_variable(tmp_path):
    step = tabulate(
        "class depot route; var fare riders;\n"
        "table depot all, route*fare*(mean sum n)*f=8.2 riders;"
    )

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert set(found) == set(
        "depot route _type_ _page_ _table_ fare_mean fare_sum fare_n "
        "riders_sum".split()
    )
    assert found["riders_sum"] == {"riders"}


def test_tabulate_counts_and_names_what_is_not_confirmed(tmp_path):
    step = tabulate("class route; table route, n pctn;")

    found, gaps = run(tmp_path, step)

    assert found["n"] == {"route"}
    (gap,) = gaps
    assert "pctn" in gap["context"]


def test_names_beyond_the_var_list_are_ignored(tmp_path):
    step = univariate("var fare delay; output out=mart.o std=s1-s3;")

    assert run(tmp_path, step) == ({"s1": {"fare"}, "s2": {"delay"}}, [])


def test_idout_writes_the_id_variables_too(tmp_path):
    step = univariate(
        "var fare; id trip; output out=mart.o mean=m;", "noprint idout"
    )

    assert run(tmp_path, step) == ({"trip": {"trip"}, "m": {"fare"}}, [])


def test_the_vertical_scale_names_the_kernel_column(tmp_path):
    step = univariate(
        "var fare;\n"
        "histogram fare / kernel vscale=count outkernel=mart.o noplot;"
    )

    found, gaps = run(tmp_path, step)

    assert ("_count_" in found, "_percent_" in found, gaps) == (
        True,
        False,
        [],
    )


def test_a_label_statement_gives_outtable_a_label_column(tmp_path):
    step = univariate(
        "var fare; label fare='Fare paid';", "noprint outtable=mart.o"
    )

    assert "_label_" in run(tmp_path, step)[0]


def test_one_sided_basic_intervals(tmp_path):
    step = univariate(
        "ods output BasicIntervals=mart.o; var fare;", "cibasic(type=lower)"
    )

    found = run(tmp_path, step)[0]

    assert ("lowercl" in found, "uppercl" in found) == (True, False)


def test_limits_asked_by_name_are_in_the_gap(tmp_path):
    step = freq(
        "tables late / binomial(cl=wilson); output out=mart.o binomial;"
    )

    found, gaps = run(tmp_path, step)

    assert "l_bin" not in found and "e_bin" in found
    (gap,) = gaps
    assert "CL=" in gap["context"]


def test_a_label_given_earlier_is_an_outtable_column(tmp_path):
    step = (
        f"data work.t; set {TRIPS}; label fare='Fare paid'; run;\n"
        "proc univariate data=work.t noprint outtable=mart.o; var fare; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    assert "_label_" in table(p, "o")[0]


def test_a_likelihood_ratio_test_asked_of_a_one_way_table(tmp_path):
    step = freq("tables late / chisq(lrchi); output out=mart.o lrchi;")

    found, gaps = run(tmp_path, step)

    assert (set(found), gaps) == ({"_lrchi_", "df_lrchi", "p_lrchi"}, [])


FREQ_HEAD = "proc freq data=src.trips; "
ONE_WAY = set(
    "table route f_route frequency percent cumfrequency cumpercent".split()
)


@pytest.mark.parametrize(
    "step",
    [
        "ods output OneWayFreqs=mart.o; tables route; run;",
        "tables route; ods output OneWayFreqs=mart.o; run;",
    ],
)
def test_ods_output_inside_a_freq_step(tmp_path, step):
    found, gaps = run(tmp_path, FREQ_HEAD + step)

    assert (set(found), gaps) == (ONE_WAY, [])


def test_ods_output_inside_a_summary_step(tmp_path):
    step = (
        "proc summary data=src.trips print; var fare;\n"
        "ods output summary=mart.o; run;\n"
    )

    found = run(tmp_path, step)[0]

    assert "fare_mean" in found


@pytest.mark.parametrize(
    "statements, names",
    [
        ("var fare; output out=work.m mean=mx;", {"mx", "_type_", "_freq_"}),
        (
            "class route; var fare; output out=work.m mean=mx;",
            {"route", "mx", "_type_", "_freq_"},
        ),
    ],
)
@pytest.mark.parametrize("wrap", [str, lambda s: job(s)])
def test_ods_output_leaves_the_output_table_of_means(
    tmp_path, statements, names, wrap
):
    step = (
        f"proc means data={TRIPS}; {statements}\n"
        "ods output summary=work.p; run;\n"
    )
    if wrap is not str:
        step = wrap(step).replace("User Written", "Summary Stats")

    p = parse(tmp_path, {"j.sas": step})

    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    listed = {
        name: {
            c["name"].lower()
            for c in p["columns"]
            if found[c["table_id"]] == name
        }
        for name in ("m", "p")
    }
    assert listed["m"] >= names
    assert "fare_mean" in listed["p"]


@pytest.mark.parametrize(
    "statement", ["mean=mm", "mean=mm n=trips"], ids=["one", "two"]
)
def test_statistics_without_a_var_statement(tmp_path, statement):
    step = univariate(f"by depot; output out=mart.o {statement};")

    found, gaps = run(tmp_path, step)

    assert found["mm"] == set() and found["depot"] == {"depot"}
    (gap,) = gaps
    assert "VAR" in gap["context"]


@pytest.mark.parametrize(
    "step, option",
    [
        (
            "ods output OneWayFreqs=mart.o;\n"
            + FREQ_HEAD
            + "tables route / testp=(50 50); run;",
            "TESTP",
        ),
        (
            "ods output List=mart.o;\n"
            + FREQ_HEAD
            + "tables route*late / list expected; run;",
            "EXPECTED",
        ),
        (
            "ods output Quantiles=mart.o;\n"
            "proc univariate data=src.trips cipctldf; var fare; run;",
            "CIPCTLDF",
        ),
        (
            "proc univariate data=src.trips noprint newthing;\n"
            "var fare; output out=mart.o mean=m; run;",
            "NEWTHING",
        ),
        (
            "ods output OneWayFreqs(persist=run)=mart.o;\n"
            + FREQ_HEAD
            + "tables route; run;",
            "PERSIST",
        ),
        (
            "ods output OneWayFreqs(match_all=names)=mart.o;\n"
            + FREQ_HEAD
            + "tables route; run;",
            "MATCH_ALL",
        ),
    ],
)
def test_an_option_that_is_not_known_is_named_in_a_gap(tmp_path, step, option):
    p = parse(tmp_path, {"j.sas": step + "\n"})

    found, gaps = table(p, "o")

    assert found
    (gap,) = gaps
    assert option in gap["context"]
    names = {t["name"].lower() for t in p["tables"]}
    assert not names & {"run", "names"}


@pytest.mark.parametrize(
    "options, added, removed",
    [
        (
            "expected deviation cellchi2",
            "expected deviation cellchisquare",
            "",
        ),
        ("totpct cumcol", "cumcolpercent", ""),
        ("norow nocol nopercent", "", "rowpercent colpercent percent"),
    ],
)
def test_the_options_of_a_crosstab_table(tmp_path, options, added, removed):
    step = (
        "ods output CrossTabFreqs=mart.o;\n"
        f"{FREQ_HEAD}tables route*late / {options}; run;\n"
    )

    found, gaps = run(tmp_path, step)

    base = set(
        "table route late _type_ _table_ frequency percent rowpercent "
        "colpercent missing".split()
    )
    assert gaps == []
    assert set(found) == base - set(removed.split()) | set(added.split())


def test_a_proc_option_value_is_no_statistic(tmp_path):
    step = (
        "ods output summary=mart.o;\n"
        "proc means data=src.trips vardef=n maxdec=2; var fare; run;\n"
    )

    found = run(tmp_path, step)[0]

    assert set(found) == set(
        "vname_fare fare_n fare_mean fare_stddev fare_min fare_max".split()
    )


@pytest.mark.parametrize(
    "statistics, columns",
    [
        ("mean clm lclm uclm kurt skew", "vname_fare fare_mean"),
        ("mode range var nmiss", "vname_fare"),
    ],
)
def test_statistics_without_a_column_name_are_named(
    tmp_path, statistics, columns
):
    step = (
        "ods output summary=mart.o;\n"
        f"proc means data=src.trips {statistics}; var fare; run;\n"
    )

    found, gaps = run(tmp_path, step)

    assert set(found) == set(columns.split())
    (gap,) = gaps
    for word in statistics.split():
        assert word == "mean" or word.upper() in gap["context"]


def test_the_stacked_summary_table_is_not_listed(tmp_path):
    step = (
        "ods output summary=mart.o;\n"
        "proc means data=src.trips stackods; var fare; run;\n"
    )

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


@pytest.mark.parametrize("name", ["_numeric_", "_character_", "_all_"])
@pytest.mark.parametrize(
    "step",
    [
        "{head}tables {name} / out=mart.o; run;",
        "ods output OneWayFreqs=mart.o;\n{head}tables {name}; run;",
    ],
)
def test_a_variable_list_name_is_no_variable(tmp_path, name, step):
    step = step.format(head=FREQ_HEAD, name=name)

    found, gaps = run(tmp_path, step + "\n")

    assert found == {} and gaps


@pytest.mark.parametrize(
    "step",
    [
        "tables; output out=mart.o n; run;",
        "ods output OneWayFreqs=mart.o; tables; run;",
        "table; tables route / out=mart.o; run;",
    ],
)
def test_an_empty_tables_statement_does_not_stop_the_run(tmp_path, step):
    assert parse(tmp_path, {"j.sas": FREQ_HEAD + step + "\n"})


@pytest.mark.parametrize(
    "tables, output",
    [
        ("tables route;", "n"),
        ("tables route*late;", "or n nmiss"),
        ("tables route*late / chisq;", "gamma"),
        ("tables route*late / chisq; tables late;", "pchi"),
        ("tables route*late;", "pchi"),
    ],
)
def test_no_column_without_a_statistic_that_was_asked(
    tmp_path, tables, output
):
    step = freq(f"{tables} output out=mart.o {output};")

    found, gaps = run(tmp_path, step)

    assert found == {}
    (gap,) = gaps
    assert "no column of the table" in gap["context"]


def test_output_leaves_out_the_statistic_that_was_not_asked(tmp_path):
    step = freq("tables route*late / chisq; output out=mart.o pchi gamma;")

    found, gaps = run(tmp_path, step)

    assert (set(found), gaps) == ({"_pchi_", "df_pchi", "p_pchi"}, [])


@pytest.mark.parametrize(
    "asked, count",
    [("chisq", 13), ("measures", 27), ("cmh", 10), ("all", 48)],
)
def test_output_all_is_what_was_asked_for(tmp_path, asked, count):
    step = freq(f"tables route*late / {asked}; output out=mart.o all;")

    assert len(run(tmp_path, step)[0]) == count


@pytest.mark.parametrize(
    "statements",
    [
        "tables route*late; exact fisher; output out=mart.o fisher;",
        "tables route*late; test gamma; output out=mart.o gamma;",
    ],
)
def test_exact_and_test_ask_for_their_statistics(tmp_path, statements):
    found, gaps = run(tmp_path, freq(statements))

    assert found and gaps


@pytest.mark.parametrize(
    "option, dropped",
    [
        ("nocum", {"cumfrequency", "cumpercent"}),
        ("nopercent", {"percent", "cumpercent"}),
        ("nocum nopercent", {"percent", "cumfrequency", "cumpercent"}),
    ],
)
@pytest.mark.parametrize("table", ["OneWayFreqs", "List"])
def test_freq_leaves_out_the_columns_an_option_drops(
    tmp_path, table, option, dropped
):
    names, request = ONE_WAY, "route /"
    if table == "List":
        names, request = ONE_WAY | {"late", "f_late"}, "route*late / list"
    step = f"tables {request} {option}; ods output {table}=mart.o; run;"

    found, gaps = run(tmp_path, FREQ_HEAD + step)

    assert (set(found), gaps) == (names - dropped, [])


@pytest.mark.parametrize("keyword", ["cmh1", "all"])
def test_freq_output_of_the_correlation_statistics_alone(tmp_path, keyword):
    step = f"tables route*late / cmh1; output out=mart.o {keyword}; run;"

    found = run(tmp_path, FREQ_HEAD + step)[0]

    assert {"n", "_cmhcor_", "df_cmhco", "p_cmhcor"} <= set(found)
    assert not {"_cmhga_", "_cmhrms_"} & set(found)


@pytest.mark.parametrize(
    "option, keyword", [("cmh", "eqor"), ("cmh1", "cmh"), ("cmh2", "cmh")]
)
def test_freq_output_lists_nothing_the_option_does_not_give(
    tmp_path, option, keyword
):
    step = f"tables route*late / {option}; output out=mart.o {keyword}; run;"

    found, gaps = run(tmp_path, FREQ_HEAD + step)

    assert not found
    assert "no column of the table" in gaps[0]["context"]


def of_tables(name: str, tables: str, statements: str = "") -> str:
    return (
        f"ods output {name}=mart.o;\n{FREQ_HEAD}by depot; "
        f"tables {tables}; weight riders; {statements} run;\n"
    )


@pytest.mark.parametrize(
    ("names", "tables"),
    [
        (
            "CommonOddsRatioTest CommonOddsRatioCL EqualOddsRatios",
            "garage*route*late / cmh",
        ),
        (
            "RelRisk1ExactCL RelRisk2ExactCL OddsRatioExactCL BarnardsTest "
            "PearsonChiSq LRChiSq MHChiSq JTTest",
            "route*late / chisq relrisk",
        ),
        (
            "FishersExactMC JTTestMC LRChiSqMC MHChiSqMC PearsonChiSqMC "
            "PearsonCorrMC SpearmanCorrMC SomersDCRMC SomersDRCMC TauBMC "
            "TauCMC TrendTestMC",
            "route*late / chisq measures",
        ),
        (
            "OneWayLRChiSq OneWayChiSqMC OneWayLRChiSqMC",
            "route / chisq testp=(50 50)",
        ),
    ],
)
def test_the_tables_of_name_and_value_rows(tmp_path, names, tables):
    for name in names.split():
        (folder := tmp_path / name).mkdir()
        columns, gaps = run(folder, of_tables(name, tables))

        assert (set(columns), gaps) == (
            set("depot table name1 label1 cvalue1 nvalue1".split()),
            [],
        ), name
        assert columns["depot"] == {"depot"}
        assert columns["table"] == set()
        assert "riders" in columns["nvalue1"]


@pytest.mark.parametrize(
    ("name", "columns"),
    [
        ("KappaTest", "estimate null stderr z prob1 prob2"),
        ("WtKappaTest", "estimate null stderr z prob1 prob2"),
        ("SymmetryTest", "chisquare df prob"),
        ("KappaMC", "label estimate lowercl uppercl samples seed"),
        ("WtKappaMC", "label estimate lowercl uppercl samples seed"),
        ("SymmetryMC", "label estimate lowercl uppercl samples seed"),
    ],
)
def test_the_tables_of_agreement(tmp_path, name, columns):
    found, gaps = run(tmp_path, of_tables(name, "am*pm / agree"))

    assert (set(found), gaps) == (
        {"depot", "table"} | set(columns.split()),
        [],
    )


def test_a_second_column_of_risk_differences(tmp_path):
    found, gaps = run(
        tmp_path, of_tables("RiskDiffCol2", "route*late / riskdiff")
    )

    assert {"risk", "control", "exactuppercl"} <= set(found) and gaps == []


@pytest.mark.parametrize("name", ["KappaTest", "McNemarsTest"])
def test_exact_statistics_of_agreement_are_not_listed(tmp_path, name):
    step = of_tables(name, "am*pm / agree", "exact kappa mcnem;")

    _, gaps = run(tmp_path, step)

    assert "EXACT" in gaps[0]["context"]


@pytest.mark.parametrize(
    "name", ["KappaTest", "McNemarsTest", "SymmetryTest", "KappaMC"]
)
def test_the_old_layout_of_agreement_keeps_its_gap(tmp_path, name):
    step = of_tables(name, "am*pm / agree(tables=restore)")

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


def test_a_null_ratio_of_mcnemar_is_named(tmp_path):
    step = of_tables("McNemarsTest", "am*pm / agree(nullratio=2)")

    _, gaps = run(tmp_path, step)

    assert "null ratio" in gaps[0]["context"]


@pytest.mark.parametrize(
    "classed",
    [
        "class depot(order=data missing) route;",
        "class depot route / keylevel=('A' 'B');",
    ],
)
def test_the_options_of_a_class_statement_name_no_column(tmp_path, classed):
    step = univariate(f"{classed} var fare; output out=mart.o sum=s;")

    assert run(tmp_path, step) == (
        {"depot": {"depot"}, "route": {"route"}, "s": {"fare"}},
        [],
    )


@pytest.mark.parametrize(
    ("name", "statements", "columns"),
    [
        ("MissingValues", "", "missvalue count countnobs countnmiss"),
        ("LocationCounts", "", "count value"),
        (
            "ExtremeValues",
            "",
            "loworder low lowfreq highorder high highfreq",
        ),
        (
            "GoodnessOfFit",
            "histogram fare / normal(midpercents) noplot;",
            "histogram distribution test testlab stat ptype psign pvalue",
        ),
        (
            "ParameterEstimates",
            "histogram / gamma;",
            "histogram distribution parameter symbol estimate",
        ),
        (
            "FitQuantiles",
            "histogram / normal;",
            "histogram distribution percent obsquantile estquantile",
        ),
        (
            "Bins",
            "histogram / normal(midpercents);",
            "histogram distribution midpoint obspercent estpercent",
        ),
        (
            "HistogramBins",
            "histogram / midpercents;",
            "histogram midpoint obspercent",
        ),
        (
            "HistogramBins",
            "histogram / midpercents endpoints=0 to 9;",
            "histogram minpoint obspercent",
        ),
        (
            "Bins",
            "histogram / normal(midpercents) endpoints=0 to 9 rtinclude;",
            "histogram distribution maxpoint obspercent estpercent",
        ),
    ],
)
def test_the_ods_tables_of_fits_and_counts(
    tmp_path, name, statements, columns
):
    step = univariate(f"ods output {name}=mart.o; var fare; {statements}", "")

    found, gaps = run(tmp_path, step)

    assert (set(found), gaps) == ({"varname"} | set(columns.split()), [])


@pytest.mark.parametrize(
    ("name", "statements"),
    [
        ("GoodnessOfFit", ""),
        ("GoodnessOfFit", "histogram / midpercents;"),
    ],
)
def test_a_fit_table_that_no_histogram_makes(tmp_path, name, statements):
    step = univariate(f"ods output {name}=mart.o; var fare; {statements}", "")

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


def test_a_weight_and_a_freq_statement_add_columns(tmp_path):
    step = univariate(
        "ods output Frequencies=mart.o; var fare; weight riders;", "freq"
    )
    other = univariate(
        "ods output ExtremeObs=mart.p; var fare; freq trips;", ""
    )

    found = parse(tmp_path, {"j.sas": step + other})

    assert "wgtcount" in table(found, "o")[0]
    assert {"lowfreq", "highfreq"} <= set(table(found, "p")[0])


def typed(
    rows: str, request: str = "am*pm / chisq agree", extra: str = ""
) -> str:
    return (
        f"data work.t; input am pm n; datalines;\n{rows}\n;\n{extra}"
        f"proc freq data=work.t noprint; weight n; tables {request};\n"
        "output out=mart.o chisq agree; run;\n"
    )


def statistics(tmp_path, code: str) -> tuple[set[str], list[str]]:
    p = parse(tmp_path, {"j.sas": code})
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    columns = {
        c["name"].lower() for c in p["columns"] if found[c["table_id"]] == "o"
    }
    gaps = [g["context"] for g in p["gaps"] if found[g["table_id"]] == "o"]
    return columns, gaps


SQUARE = "1 1 4\n1 2 2\n2 1 3\n2 2 5"


def test_a_typed_two_by_two_table_settles_its_columns(tmp_path):
    columns, gaps = statistics(tmp_path, typed(SQUARE))

    assert {"_ajchi_", "xpl_fish", "_mcnem_", "_kappa_"} <= columns
    assert not {"_tsymm_", "_wtkap_"} & columns
    assert gaps == []


def test_a_typed_three_by_three_table_settles_its_columns(tmp_path):
    rows = "1 1 4\n2 2 2\n3 3 3\n1 3 1"

    columns, gaps = statistics(tmp_path, typed(rows))

    assert {"_kappa_", "_tsymm_", "_wtkap_"} <= columns
    assert not {"_ajchi_", "xpl_fish", "_mcnem_"} & columns
    assert gaps == []


def test_a_cell_of_zero_weight_is_no_level(tmp_path):
    rows = SQUARE + "\n3 3 0"

    columns, gaps = statistics(tmp_path, typed(rows))

    assert "_mcnem_" in columns and gaps == []


@pytest.mark.parametrize(
    "code",
    [
        typed(SQUARE, extra="data work.t; set work.t; am=am+n; run;\n"),
        typed(SQUARE, "am*pm / missing chisq"),
        typed("a b 4"),
    ],
)
def test_a_shape_the_code_does_not_settle_keeps_its_gap(tmp_path, code):
    gaps = statistics(tmp_path, code)[1]

    assert any("shape of the table" in gap for gap in gaps)


def test_chisq_warn_output_adds_the_warning_column(tmp_path):
    code = typed(SQUARE, "am*pm / chisq(warn=output)")

    columns, gaps = statistics(tmp_path, code)

    assert "warn_pchi" in columns and gaps == []


@pytest.mark.parametrize(
    "between",
    [
        "proc sort data=work.t nodupkey; by am; run;\n",
        "proc sort data=work.t noduprec; by am; run;\n",
        "proc sort data=work.t(where=(pm=1)); by am; run;\n",
        "proc sort data=work.t out=work.t nodupkey; by am; run;\n",
        "proc sort nodupkey; by am; run;\n",
        "options obs=2;\n",
        "options firstobs=3;\n",
    ],
)
def test_a_typed_table_changed_in_place_settles_no_shape(tmp_path, between):
    gaps = statistics(tmp_path, typed(SQUARE, extra=between))[1]

    assert any("shape of the table" in gap for gap in gaps)


def test_options_obs_before_the_typed_rows_settles_no_shape(tmp_path):
    code = "options obs=2;\n" + typed(SQUARE)

    gaps = statistics(tmp_path, code)[1]

    assert any("shape of the table" in gap for gap in gaps)


@pytest.mark.parametrize(
    "between",
    [
        "proc print data=work.t; run;\n",
        "proc sort data=work.t out=work.s; by am; run;\n",
        "options obs=max;\n",
    ],
)
def test_a_typed_table_only_read_still_settles_its_shape(tmp_path, between):
    assert statistics(tmp_path, typed(SQUARE, extra=between))[1] == []


@pytest.mark.parametrize("option", ["mnullratio=2", "nullratio=2"])
def test_both_spellings_of_the_null_ratio_are_named(tmp_path, option):
    step = of_tables("McNemarsTest", f"am*pm / agree({option})")

    gaps = run(tmp_path, step)[1]

    assert "null ratio" in gaps[0]["context"]


def test_the_null_kappa_adds_no_column_to_mcnemar(tmp_path):
    step = of_tables("McNemarsTest", "am*pm / agree(nullkappa=0.5)")

    assert run(tmp_path, step)[1] == []


@pytest.mark.parametrize("name", ["RiskDiffCol2", "OneWayFreqs"])
def test_binomial_outlevel_has_a_gap(tmp_path, name):
    request = "am*pm" if name == "RiskDiffCol2" else "am"
    step = of_tables(name, f"{request} / riskdiff binomial(outlevel)")

    gaps = run(tmp_path, step)[1]

    assert "OUTLEVEL" in gaps[0]["context"]


def unmade(tmp_path, code: str, name: str = "o") -> list[str]:
    """The flags of a program that makes no table mart.`name`."""
    home = tmp_path / f"{len(list(tmp_path.iterdir()))}"
    home.mkdir()
    p = parse(home, {"j.sas": code})
    assert name not in {t["name"].lower() for t in p["tables"]}
    return [
        f["context"] for f in p["flags"] if "writes nothing" in f["context"]
    ]


def corr(statements: str, head: str) -> str:
    return f"proc corr data={TRIPS} {head};\n{statements}\nrun;\n"


def sent(name: str, step: str, out: str = "mart.o") -> str:
    return f"ods output {name}={out};\n{step}"


@pytest.mark.parametrize(
    ("name", "step", "why"),
    [
        (
            "CommonOddsRatioTest",
            freq("tables am*pm*route / cmh; exact comor;"),
            "NOPRINT",
        ),
        ("ChiSq", freq("tables am*pm / chisq;"), "NOPRINT"),
        ("Moments", univariate("var fare;"), "NOPRINT"),
        (
            "GoodnessOfFit",
            univariate("var fare; histogram / normal(noprint);", ""),
            "NOPRINT",
        ),
        (
            "ParameterEstimates",
            univariate("var fare; histogram / normal noprint;", ""),
            "NOPRINT",
        ),
        (
            "Bins",
            univariate("var fare; histogram / normal;", ""),
            "MIDPERCENTS",
        ),
        (
            "Bins",
            univariate("var fare; histogram / midpercents normal;", ""),
            "MIDPERCENTS",
        ),
        (
            "HistogramBins",
            univariate("var fare; histogram;", ""),
            "MIDPERCENTS",
        ),
        (
            "HistogramBins",
            univariate("var fare; histogram / normal;", ""),
            "MIDPERCENTS",
        ),
        ("FisherPearsonPartialCorr", corr("var fare delay;", ""), "PARTIAL"),
        ("PearsonCorr", corr("var fare delay;", "noprint"), "NOPRINT"),
        (
            "Summary",
            f"proc means data={TRIPS} noprint; var fare; run;",
            "NOPRINT",
        ),
        ("Summary", f"proc summary data={TRIPS}; var fare; run;", "PRINT"),
    ],
)
def test_a_table_the_step_does_not_make_is_not_listed(
    tmp_path, name, step, why
):
    for code in (
        sent(name, step),
        step.replace("run;", f"{sent(name, '')}run;"),
    ):
        flags = unmade(tmp_path, code)

        assert len(flags) == 1
        assert f"{name}=mart.o" in flags[0] and why in flags[0]


def test_an_older_table_stays_where_the_step_makes_none(tmp_path):
    code = f"data mart.o; set {TRIPS}(keep=fare); run;\n" + sent(
        "ChiSq", freq("tables am*pm / chisq;")
    )

    assert run(tmp_path, code) == ({"fare": {"fare"}}, [])


def test_the_other_table_of_the_statement_is_still_made(tmp_path):
    step = univariate("var fare; histogram / normal;", "")
    code = f"ods output Bins=mart.b ParameterEstimates=mart.o;\n{step}"

    assert unmade(tmp_path, code, "b")
    assert "estimate" in run(tmp_path, code)[0]


@pytest.mark.parametrize(
    "step",
    [
        univariate("var fare; histogram / normal;"),
        univariate("var fare; histogram / normal(noprint) gamma;", ""),
    ],
)
def test_noprint_leaves_the_fit_tables_of_a_histogram(tmp_path, step):
    columns = run(tmp_path, sent("GoodnessOfFit", step))[0]

    assert "stat" in columns


def test_a_table_of_a_macro_that_the_step_does_not_make(tmp_path):
    code = (
        "%macro t(v);\n"
        + sent("ChiSq", freq("tables &v*pm / chisq;"))
        + "%mend;\n%t(am);\n"
    )

    assert unmade(tmp_path, code)


def test_the_options_of_an_ods_output_table_name_no_table(tmp_path):
    options = "(keep=variable fare delay rename=(fare=paid))"
    code = sent("Cov", corr("var fare delay;", "cov"), f"mart.o{options}")

    found = parse(tmp_path, {"j.sas": code})

    assert {t["name"].lower() for t in found["tables"]} == {"trips", "o"}


def test_percentile_limits_are_named_by_their_own_prefixes(tmp_path):
    step = univariate(
        "var fare delay;\n"
        "output out=mart.o pctlpts=10 90 pctlpre=f_ d_\n"
        "  cipctldf=(lowerpre=fl_ dl_ upperpre=fu_ du_ alpha=.1)\n"
        "  ciquantnormal(lowerpre=nl upperpre=nu);"
    )
    points = ("10", "90")

    assert run(tmp_path, step) == (
        {
            f"{prefix}{point}": {variable}
            for prefix, variable in [
                ("f_", "fare"),
                ("d_", "delay"),
                ("fl_", "fare"),
                ("dl_", "delay"),
                ("fu_", "fare"),
                ("du_", "delay"),
                ("nl", "fare"),
                ("nu", "fare"),
            ]
            for point in points
        },
        [],
    )


@pytest.mark.parametrize(
    "asked, listed, said",
    [
        # one side only is asked for
        ("cipctldf=(type=lower lowerpre=l upperpre=u)", "p50 l50", "u"),
        # the prefixes SAS would pick are not known
        ("cipctldf", "p50", "CIPCTLDF"),
    ],
)
def test_percentile_limits_that_are_not_known_are_a_gap(
    tmp_path, asked, listed, said
):
    step = univariate(
        f"var fare;\noutput out=mart.o pctlpts=50 pctlpre=p {asked};"
    )

    columns, (gap,) = run(tmp_path, step)

    assert set(columns) == set(listed.split())
    assert said.lower() in gap["context"].lower()


def test_a_long_percentile_point_with_no_suffix_is_a_gap(tmp_path):
    step = univariate(
        "var fare;\noutput out=mart.o mean=m pctlpts=12.345 50 pctlpre=p;"
    )

    columns, (gap,) = run(tmp_path, step)

    assert set(columns) == {"m", "p50"}
    assert "12.345" in gap["context"]


def test_the_short_spellings_of_output_statistics(tmp_path):
    step = univariate("var fare; output out=mart.o skew=s kurt=k q2=m;")

    columns, gaps = run(tmp_path, step)

    assert (columns, gaps) == ({n: {"fare"} for n in "skm"}, [])


@pytest.mark.parametrize(
    "output, columns",
    [
        # PCTLNDEC= places, two where it is not given: how SAS rounds a
        # longer point into the name is not stated
        ("pctlpts=50 97.55 pctlpre=p pctlndec=0;", {"p50"}),
        ("pctlpts=97.555 97.55 pctlpre=p pctlndec=3;", {"p97_555", "p97_55"}),
        # a name of over 32 characters loses the end of its prefix
        (
            "pctlpts=97.5 pctlpre=percentile_of_fares_of_all_trips;",
            {"percentile_of_fares_of_all_t97_5"},
        ),
    ],
)
def test_a_percentile_name_follows_its_decimals_and_length(
    tmp_path, output, columns
):
    step = univariate(f"var fare; output out=mart.o {output}")

    assert set(run(tmp_path, step)[0]) == columns


def test_the_percentile_limits_with_a_weight_are_a_gap(tmp_path):
    step = univariate(
        "var fare; weight delay;\n"
        "output out=mart.o pctlpts=50 pctlpre=p\n"
        "  cipctldf=(lowerpre=l upperpre=u);"
    )

    columns, gaps = run(tmp_path, step)

    assert set(columns) == {"p50"}
    assert "WEIGHT" in str(gaps)


def test_a_histogram_with_no_var_statement_analyses_what_it_names(tmp_path):
    step = "ods output GoodnessOfFit=mart.o;\n" + univariate(
        "histogram fare / gumbel(sigma=1) noplot;"
    )

    found, gaps = run(tmp_path, step)

    assert (found["varname"], found["stat"], gaps) == (
        {"fare"},
        {"fare"},
        [],
    )


@pytest.mark.parametrize(
    "request_, columns",
    [
        ("(x1-x2)*late", "x2 late"),
        ("(x1 - x3) * late", "x3 late"),
        ("late*(x1-x2)", "late x2"),
        ("(x1-x2)", "x2"),
        ("x1-x3", "x3"),
        ("late (x1-x2)", "x2"),
        ("zone*(route x1-x2)", "zone x2"),
    ],
)
def test_the_last_request_of_a_numbered_range(tmp_path, request_, columns):
    step = freq(f"tables {request_} / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert set(found) == {*columns.split(), "count", "percent"}


TRIPS_READ = "data src.trips; infile 'x'; input zone s2 late s1 fare; run;\n"


@pytest.mark.parametrize(
    "request_, columns",
    [
        ("(zone--late)*fare", "late fare"),
        ("zone -- late", "late"),
        ("s:", "s1"),
        ("(s:)*zone", "s1 zone"),
    ],
)
def test_the_last_request_of_a_list_by_position(tmp_path, request_, columns):
    step = TRIPS_READ + freq(f"tables {request_} / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert set(found) == {*columns.split(), "count", "percent"}


@pytest.mark.parametrize(
    "request_",
    ["(zone--late)*fare", "s:", "late--zone", "q:", "zone*s1-s2", "_all_"],
)
def test_a_list_not_written_out_names_no_column(tmp_path, request_):
    # the columns are unknown for the first two, wrong or empty for the rest
    read = "" if request_ in ("(zone--late)*fare", "s:") else TRIPS_READ
    step = read + freq(f"tables {request_} / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


def test_each_request_of_a_grouped_list_is_one_way_in_ods(tmp_path):
    step = TRIPS_READ + (
        f"{FREQ_HEAD}ods output OneWayFreqs=mart.o;\n"
        "tables (zone--late) (s1-s2); run;\n"
    )

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert {"zone", "s2", "late", "s1"} <= set(found)


def sources_of(p: dict, name: str) -> set[tuple[str, str]]:
    """The hops into mart.`name`, as (column, column read)."""
    prefix = f"mart.{name}."
    return {
        (target.removeprefix(prefix), source)
        for target, source in all_hops(p)
        if target.startswith(prefix)
    }


@pytest.mark.parametrize(
    "proc",
    [
        "proc freq; tables route / out=mart.o; run;",
        "proc univariate noprint; var route; output out=mart.o n=route;\nrun;",
    ],
)
def test_a_report_without_data_reads_the_table_made_last(tmp_path, proc):
    step = f"data work.x; set {TRIPS}; run;\n{proc}\n"

    p = parse(tmp_path, {"j.sas": step})

    assert ("route", "work.x.route") in sources_of(p, "o")


@pytest.mark.parametrize(
    "between", ["%make;\n", "proc import datafile='a.csv' out=work.y; run;\n"]
)
def test_a_report_after_a_table_not_known_has_a_gap(tmp_path, between):
    step = f"data work.x; set {TRIPS}; run;\n{between}" + (
        "proc freq; tables route / out=mart.o; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    assert sources_of(p, "o") == set()
    assert any("last table made" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize(
    "option", ["testp=(50 50)", "testf=(5 5)", "testp=work.p", "printkwts"]
)
def test_options_that_add_no_column_to_the_out_table(tmp_path, option):
    step = freq(f"tables route / out=mart.o {option};")

    found, gaps = run(tmp_path, step)

    assert gaps == []
    assert set(found) == {"route", "count", "percent"}


def test_printkwts_asks_for_the_agreement_statistics(tmp_path):
    step = freq("tables route*late / printkwts; output out=mart.o agree;")

    found, _ = run(tmp_path, step)

    assert "n" in found


@pytest.mark.parametrize("second", ["mart.o", "MART.O"])
def test_a_later_table_of_the_same_name_replaces_the_first(tmp_path, second):
    step = freq(f"tables zone / out=mart.o;\ntables route / out={second};")

    found, gaps = run(tmp_path, step)

    assert gaps == []
    (alone := tmp_path / "alone").mkdir()
    assert found == run(alone, freq("tables route / out=mart.o;"))[0]
    assert "zone" not in found


def test_a_later_table_not_written_out_still_replaces_the_first(tmp_path):
    step = freq("tables zone / out=mart.o;\ntables _all_ / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert found == {} and gaps


def test_brackets_in_brackets_are_named_in_the_gap(tmp_path):
    step = freq("tables (zone (route late))*fare / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert found == {}
    assert any("brackets inside brackets" in g["context"] for g in gaps)
    assert not any("several table requests" in g["context"] for g in gaps)


def test_two_requests_of_one_statement_give_the_last(tmp_path):
    step = freq("tables zone route / out=mart.o;")

    found, gaps = run(tmp_path, step)

    assert gaps == [] and set(found) == {"route", "count", "percent"}


MADE = f"data work.x; set {TRIPS}; run;\n"
FREQ_LAST = "proc freq; tables route / out=mart.o; run;\n"
OTHER = f"create table work.q as select route from {TRIPS}"


@pytest.mark.parametrize(
    "between, read",
    [
        (f"proc sql; {OTHER}; run; quit;\n", "work.q"),
        (f"proc sql; select * from {TRIPS}; run; {OTHER}; quit;\n", "work.q"),
        (f"proc sql; {OTHER}; select * from work.q; quit;\n", "work.q"),
        (f"proc sql; select * from {TRIPS}; quit;\n", "work.x"),
        (
            "proc sort data=work.x(rename=(zone=out)); by out; run;\n",
            "work.x",
        ),
        (
            "proc sort data=work.x(where=(out=work)) out=work.s;\n"
            "by route; run;\n",
            "work.s",
        ),
        ("title 'a';\nproc print data=work.x; run;\n%let a=1;\n", "work.x"),
    ],
)
def test_the_last_table_is_the_one_the_step_before_shows(
    tmp_path, between, read
):
    p = parse(tmp_path, {"j.sas": MADE + between + FREQ_LAST})

    assert ("route", f"{read}.route") in sources_of(p, "o")


@pytest.mark.parametrize(
    "between",
    [
        f"proc sql; {OTHER}; drop table work.q; quit;\n",
        f"proc sql; create table work.'a b'n as select route from {TRIPS};\n"
        "quit;\n",
        "proc sql; drop table work.x; quit;\n",
        f"proc sql noexec; {OTHER}; quit;\n",
        f"proc sql; reset noexec; {OTHER}; quit;\n",
        f"proc sql; {OTHER.replace('table', 'view')}; quit;\n",
        f"data work.y; set {TRIPS}; run cancel;\n",
        "ods output SQL_Results=work.res;\n"
        f"proc sql; select route from {TRIPS}; quit;\nods output close;\n",
        "ods output Summary=work.res;\n"
        "proc sort data=work.x; by route; run;\n",
        f"data _null_; set {TRIPS}; declare hash h(); h.definekey('route');\n"
        "h.definedone(); h.add(); h.output(dataset: 'work.h'); run;\n",
        "data work.y / view=work.y; set work.x; run;\n",
        "data 'some file'n; set work.x; run;\n",
        "proc sort data=work.x out=work.'a b'n; by route; run;\n",
        "proc sort data=work.x dupout=work.d nodupkey; by route; run;\n",
        "x 'some command';\n",
        "&step;\n",
    ],
)
def test_any_doubt_of_the_last_table_is_a_gap(tmp_path, between):
    p = parse(tmp_path, {"j.sas": MADE + between + FREQ_LAST})

    assert sources_of(p, "o") == set()
    assert any("last table made" in g["context"] for g in p["gaps"])


def made(tmp_path, code: str) -> set[str]:
    p = parse(tmp_path, {"j.sas": code})
    return {t["name"].lower() for t in p["tables"]}


def step_of(proc: str) -> str:
    body = {
        "means": "var fare;",
        "summary": "var fare;",
        "freq": "tables route;",
    }[proc.split()[0]]
    return f"proc {proc} data={TRIPS}; {body} run;\n"


@pytest.mark.parametrize("proc", ["means", "summary print", "freq"])
def test_an_ods_name_the_procedure_has_not_makes_no_table(tmp_path, proc):
    code = "ods output nosuch=mart.o;\n" + step_of(proc)

    p = parse(tmp_path, {"j.sas": code})

    assert "o" not in {t["name"].lower() for t in p["tables"]}
    assert "makes no ODS table of this name" in str(p["flags"])


def test_a_name_of_another_procedure_is_not_made_by_freq(tmp_path):
    code = "ods output Summary=mart.o OneWayFreqs=mart.p;\n" + step_of("freq")

    assert made(tmp_path, code) & {"o", "p"} == {"p"}


@pytest.mark.parametrize(
    "pair",
    [
        "SUMMARY=mart.o",
        "&obj=mart.o",
        "nosuch&n=mart.o",
        "Means.Nosuch=mart.o",
        "nosuch(persist=proc)=mart.o",
    ],
)
def test_a_name_that_is_not_judged_stays(tmp_path, pair):
    code = f"ods output {pair};\n" + step_of("means")

    assert "o" in made(tmp_path, code)


@pytest.mark.parametrize(
    "name", ["ChiSq", "kappastatistics", "Table1.OneWayFreqs", "FreqPlot"]
)
def test_a_name_of_proc_freq_stays(tmp_path, name):
    code = f"ods output {name}=mart.o;\n" + step_of("freq")

    assert "o" in made(tmp_path, code)


def test_a_quoted_pair_beside_an_unmade_one_stays(tmp_path):
    step = step_of("freq")
    alone = 'ods output "One-Way Frequencies"=mart.q;\n' + step
    beside = 'ods output "One-Way Frequencies"=mart.q nosuch=mart.o;\n' + step

    for folder in ("alone", "beside"):
        (tmp_path / folder).mkdir()

    assert made(tmp_path / "beside", beside) == made(tmp_path / "alone", alone)


MEANS = "proc means data=r.a; var x; run;\n"
FREQ = "proc freq data=r.a; tables x; run;\n"


@pytest.mark.parametrize(
    "code",
    [
        f"ods output Summary=mart.o;\n%tab(r.a)\n{MEANS}{FREQ}",
        f"%macro o; ods output Summary=mart.o; %mend;\n{FREQ}%o\n{MEANS}",
        f"%macro tab; {FREQ}%mend;\n"
        f"ods output OneWayFreqs=mart.o;\n%tab;\n{MEANS}",
        f"ods output OneWayFreqs=mart.o;\n%include 'x.sas';\n{MEANS}",
    ],
    ids=["call", "ods in a macro", "proc in a macro", "include"],
)
def test_a_name_is_not_judged_across_a_macro_border(tmp_path, code):
    p = parse(tmp_path, {"j.sas": "libname r 'r'; libname mart 'm';\n" + code})

    assert "makes no ODS table of this name" not in str(p["flags"])


def test_a_call_before_the_statement_leaves_the_name_judged(tmp_path):
    code = f"%tab;\nods output OneWayFreqs=mart.o;\n%let n=1;\n{MEANS}"

    assert "o" not in made(tmp_path, code)


# -- PROC TABULATE

BUSES = f"""proc tabulate data={TRIPS} out=mart.o;
class route day; var fare; weight riders;
"""
KEPT = {
    "route": {"route"},
    "day": {"day"},
    "_type_": set(),
    "_page_": set(),
    "_table_": set(),
}
MEAN = "route='R' all, (day='D' all)*fare*mean;"


@pytest.mark.parametrize("word", ["table", "tables", "TABLES"])
def test_a_table_statement_draws_the_statistic_with_no_gap(tmp_path, word):
    columns, gaps = run(tmp_path, f"{BUSES}{word} {MEAN}\nrun;\n")

    assert columns == KEPT | {"fare_mean": {"fare", "riders"}}
    assert gaps == []


# SAS reads TABLES as TABLE, with a note
def test_a_tables_statement_beside_table_is_read_too(tmp_path):
    code = f"{BUSES}table route, fare*sum;\ntables day, fare*mean;\nrun;\n"
    columns, gaps = run(tmp_path, code)

    assert columns == KEPT | {
        "fare_sum": {"fare", "riders"},
        "fare_mean": {"fare", "riders"},
    }
    assert gaps == []


def test_a_crossing_that_is_not_read_leaves_a_gap(tmp_path):
    columns, gaps = run(tmp_path, f"{BUSES}table route-day, fare;\nrun;\n")

    assert columns == {}
    assert gaps


def estimates(statements: str, proc: str = "reg", head: str = "") -> str:
    return (
        "ods output ParameterEstimates=mart.o;\n"
        f"proc {proc} data={TRIPS} {head};\n{statements}\nrun;\n"
    )


FITTED = {
    "logistic": ("logistic", "model late = fare age;", "late fare age"),
    "reg": ("reg", "model late = fare age;", "late fare age"),
    "weight and freq": (
        "logistic",
        "model late(event='1') = fare; weight w; freq n;",
        "late fare w n",
    ),
    "by": ("reg", "by route; model late = fare;", "late fare"),
    "class and interaction": (
        "logistic",
        "class route; model late = route|fare age*fare;",
        "late route fare age",
    ),
    "two models": (
        "reg",
        "a: model late = fare; b: model delay = age;",
        "late fare delay age",
    ),
    "no selection": (
        "logistic",
        "model late = fare / selection=none;",
        "late fare",
    ),
}


@pytest.mark.parametrize("name", FITTED)
def test_estimates_read_the_model_variables(tmp_path, name):
    proc, statements, reads = FITTED[name]

    found, _ = run(tmp_path, estimates(statements, proc))

    assert found["estimate"] == found["df"] == set(reads.split())
    assert found["variable"] == set()
    assert set(found) - {"route"} == {"variable", "df", "estimate"}


OPEN = {
    "selection": ("logistic", "model late = fare age / selection=stepwise;"),
    "selection of reg": ("reg", "model late = fare age / selection=forward;"),
    "delete": ("reg", "model late = fare age; delete age; refit;"),
    "add": ("reg", "model late = fare; add age; refit;"),
    "effect": (
        "logistic",
        "effect s = spline(fare); model late = s;",
    ),
    "two logistic models": (
        "logistic",
        "model late = fare; model late = age;",
    ),
}


@pytest.mark.parametrize("name", OPEN)
def test_estimates_where_the_regressors_are_open(tmp_path, name):
    proc, statements = OPEN[name]

    found, gaps = run(tmp_path, estimates(statements, proc))

    assert found["estimate"] == found["df"] == {"late"}
    assert any("feed" in g["context"] for g in gaps)


NO_TABLE = {
    "noprint": ("reg", "model late = fare;", "noprint"),
    "model noprint": ("reg", "model late = fare / noprint;", ""),
    "nofit": ("logistic", "model late = fare / nofit;", ""),
    "inmodel": ("logistic", "model late = fare;", "inmodel=src.m"),
    "exactonly": ("logistic", "model late = fare; exact fare;", "exactonly"),
    **{
        method: ("reg", f"model late = fare age / selection={method};", "")
        for method in ("rsquare", "adjrsq", "cp")
    },
}


@pytest.mark.parametrize("name", NO_TABLE)
def test_no_estimates_where_nothing_is_fitted(tmp_path, name):
    proc, statements, head = NO_TABLE[name]

    found, gaps = run(tmp_path, estimates(statements, proc, head))

    assert not any(found.values()) and gaps


def test_estimates_of_a_prefix_list_are_not_a_column(tmp_path):
    found, gaps = run(tmp_path, estimates("model late = fare: ;"))

    assert not any("fare:" in reads for reads in found.values()) and gaps


def test_a_later_step_reads_the_estimates(tmp_path):
    code = (
        f"data work.t; set {TRIPS}; run;\n"
        "proc logistic data=work.t;\n"
        "  ods output ParameterEstimates=work.pe;\n"
        "  model late = fare age;\n"
        "run;\n"
        "data mart.o; set work.pe(keep=variable df estimate); run;\n"
    )

    found = all_hops(parse(tmp_path, {"j.sas": code}))

    assert {
        ("mart.o.estimate", f"work.t.{n}") for n in ("late", "fare", "age")
    } <= set(found)


@pytest.mark.parametrize(
    "cancel", ["ods output close", "ods output clear", "ods _all_ close"]
)
def test_an_ods_request_that_is_cancelled_makes_no_table(tmp_path, cancel):
    code = (
        f"ods output ParameterEstimates=mart.o;\n{cancel};\n"
        f"proc reg data={TRIPS}; model late = fare; run;\n"
    )

    found = all_hops(parse(tmp_path, {"j.sas": code}))

    assert not [t for t, _ in found if t.startswith("mart.o.")]
