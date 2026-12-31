"""The output tables of the statistics procedures and of PROC FORMAT
CNTLOUT=. The columns are worked out by hand from the SAS documentation of
each procedure, and every program is an invented bus company one.
"""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse
from tests.test_sas_dbt.conftest import run_sas_dbt

BUS = (
    "data work.bus;\n"
    "  input depot $ fare miles seats id $;\n"
    "  datalines;\n"
    "north 2 3 40 a\n"
    ";\nrun;\n"
)
COPIED = {name: {name} for name in ("depot", "fare", "miles", "seats", "id")}


def run(tmp_path, step: str, name: str = "o"):
    """Each column of `name` with the columns of work.bus it reads, and the
    Gaps of the table."""
    p = parse(tmp_path, {"j.sas": BUS + step})
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    columns = {
        c["name"].lower(): set()
        for c in p["columns"]
        if found[c["table_id"]] == name
    }
    for target, source in hops(p):
        library, table, column = target.split(".")
        if table == name and source.startswith("work.bus."):
            columns[column].add(source.removeprefix("work.bus."))
    ident = {i for i, n in found.items() if n == name}
    gaps = [g["context"] for g in p["gaps"] if g["table_id"] in ident]
    return columns, gaps


def test_reg_estimates_names_and_counts_have_no_source(tmp_path):
    step = (
        "proc reg data=bus outest=mart.o rsquare covout noprint;\n"
        "  model fare = miles seats;\n"
        "run;\n"
    )

    columns, _ = run(tmp_path, step)

    assert {name for name, sources in columns.items() if not sources} == {
        "_model_",
        "_type_",
        "_depvar_",
        "_name_",
        "_in_",
        "_p_",
        "fare",
    }
    for name in "_rmse_ intercept miles seats _edf_ _rsq_".split():
        assert columns[name] >= {"fare", "miles", "seats"}


def test_reg_estimates_hold_the_variables_of_every_model(tmp_path):
    step = (
        "proc reg data=bus outest=mart.o noprint;\n"
        "  by depot; a: model fare = miles / noint; model fare = seats;\n"
        "run; quit;\n"
    )
    every = {"miles", "seats", "fare"}

    assert run(tmp_path, step) == (
        {
            "depot": {"depot"},
            "_model_": set(),
            "_type_": set(),
            "_depvar_": set(),
            "_rmse_": every,
            "intercept": every,
            "miles": every,
            "seats": every,
            "fare": set(),
        },
        [],
    )


def test_reg_sums_of_squares(tmp_path):
    step = "proc reg data=bus outsscp=mart.o; model fare = miles; run;\n"
    every = {"miles", "fare"}

    assert run(tmp_path, step) == (
        {
            "_type_": set(),
            "_name_": every,
            "intercept": every,
            "miles": every,
            "fare": every,
        },
        [],
    )


def test_reg_output_adds_the_statistics_to_the_input(tmp_path):
    step = (
        "proc reg data=bus noprint; model fare = miles;\n"
        "  output out=mart.o p=fitted r=residual;\n"
        "run;\n"
    )
    every = {"miles", "fare"}

    assert run(tmp_path, step) == (
        COPIED | {"fitted": every, "residual": every},
        [],
    )


def test_score_keeps_the_input_and_says_the_scores_are_not_listed(tmp_path):
    step = "proc score data=bus score=coef out=mart.o; var fare miles; run;\n"

    columns, gaps = run(tmp_path, step)

    assert columns == COPIED
    assert len(gaps) == 1
    assert "the score columns" in gaps[0]


def test_distance_lists_what_it_copies(tmp_path):
    step = (
        "proc distance data=bus out=mart.o method=euclid;\n"
        "  var interval(fare); copy seats; id id; freq miles;\n"
        "run;\n"
    )

    columns, gaps = run(tmp_path, step)

    assert columns == {"seats": {"seats"}, "id": {"id"}, "miles": {"miles"}}
    assert len(gaps) == 1
    assert "one distance column for each observation" in gaps[0]


@pytest.mark.parametrize(
    ("step", "columns"),
    [
        (
            "proc standard data=bus out=mart.o mean=0 std=1; var fare; run;",
            COPIED,
        ),
        (
            "proc stdize data=bus out=mart.o method=range; var fare; run;",
            COPIED,
        ),
        (
            "proc fastclus data=bus out=mart.o maxc=2; var fare miles; run;",
            COPIED
            | {
                "cluster": {"fare", "miles"},
                "distance": {"fare", "miles"},
            },
        ),
        (
            "proc aceclus data=bus out=mart.o p=0.02; var fare miles; run;",
            COPIED | {"can1": {"fare", "miles"}, "can2": {"fare", "miles"}},
        ),
        (
            "proc princomp data=bus out=mart.o n=1; var fare miles; run;",
            COPIED | {"prin1": {"fare", "miles"}},
        ),
        (
            "proc factor data=bus out=mart.o nfactors=1; var fare miles; run;",
            COPIED | {"factor1": {"fare", "miles"}},
        ),
        (
            "proc factor data=bus outstat=mart.o; var fare miles; run;",
            {
                "_type_": set(),
                "_name_": {"fare", "miles"},
                "fare": {"fare", "miles"},
                "miles": {"fare", "miles"},
            },
        ),
        (
            "proc varclus data=bus outstat=mart.o; var fare miles; run;",
            {
                "_ncl_": set(),
                "_type_": set(),
                "_name_": {"fare", "miles"},
                "fare": {"fare", "miles"},
                "miles": {"fare", "miles"},
            },
        ),
        (
            "proc surveyselect data=bus n=2 out=mart.o; strata depot; run;",
            COPIED
            | {
                "selectionprob": {"depot"},
                "samplingweight": {"depot"},
            },
        ),
        (
            "proc surveyselect data=bus n=2 seed=1 out=mart.o; run;",
            COPIED,
        ),
        (
            "proc tpspline data=bus; model fare = (miles seats);\n"
            "  output out=mart.o pred uclm; run;",
            COPIED
            | {
                "p_fare": {"fare", "miles", "seats"},
                "uclm_fare": {"fare", "miles", "seats"},
            },
        ),
        (
            "proc prinqual data=bus out=mart.o;\n"
            "  transform identity(fare miles); id depot; run;",
            {
                "_type_": set(),
                "_name_": set(),
                "fare": {"fare"},
                "miles": {"miles"},
                "tfare": {"fare", "miles"},
                "tmiles": {"fare", "miles"},
                "depot": {"depot"},
            },
        ),
        (
            "proc corresp data=bus out=mart.o; var fare miles seats; run;",
            {"_type_": set(), "_name_": {"fare", "miles", "seats"}}
            | {
                name: {"fare", "miles", "seats"}
                for name in "quality mass inertia best dim1 dim2 contr1 "
                "contr2 sqcos1 sqcos2 best1 best2".split()
            },
        ),
        (
            "proc sim2d data=bus outsim=mart.o;\n"
            "  coordinates xc=miles yc=seats; simulate var=fare numreal=2;\n"
            "  grid x=0,1 y=0,1; run;",
            {
                "label": set(),
                "varname": set(),
                "_iter_": set(),
                "gxc": set(),
                "gyc": set(),
                "svalue": {"fare"},
            },
        ),
        (
            "proc plan seed=1; factors depot=2 ordered;\n"
            "  factors day=3 trip=2 / noprint; output out=mart.o; run;",
            {"day": set(), "trip": set()},
        ),
        (
            "proc glmmod data=bus outdesign=mart.o noprint;\n"
            "  model fare = miles miles*seats; run;",
            {
                "fare": {"fare"},
                "col1": set(),
                "col2": {"miles"},
                "col3": {"miles", "seats"},
            },
        ),
        (
            "proc glmmod data=bus outparm=mart.o noprint; class depot;\n"
            "  model fare = depot; run;",
            {"_colnum_": set(), "effname": set(), "depot": {"depot"}},
        ),
        (
            "proc mi data=bus out=mart.o seed=1; var fare miles; run;",
            COPIED | {"_imputation_": set()},
        ),
    ],
)
def test_the_table_is_listed_in_full(tmp_path, step, columns):
    assert run(tmp_path, step + "\n") == (columns, [])


def test_format_cntlout_has_the_fixed_columns(tmp_path):
    step = "proc format cntlout=mart.o; value day 1='Mon'; run;\n"

    columns, gaps = run(tmp_path, step)

    assert set(columns) == set(
        "fmtname start end label min max default length fuzz prefix mult "
        "fill noedit type sexcl eexcl hlo decsep dig3sep datatype "
        "language".split()
    )
    assert not any(columns.values())
    assert gaps == []


@pytest.mark.parametrize(
    ("step", "said"),
    [
        (
            "proc standard data=bus out=mart.o zap; var fare; run;",
            "what ZAP of PROC STANDARD does",
        ),
        (
            "proc standard data=bus out=mart.o; var fare; zap seats; run;",
            "what the ZAP statement of PROC STANDARD does",
        ),
        (
            "proc factor data=bus out=mart.o; var fare miles; run;",
            "depends on the data",
        ),
        (
            "proc standard data=src.other out=mart.o; var fare; run;",
            "SRC.OTHER, which are not listed",
        ),
    ],
)
def test_what_is_not_known_is_a_gap(tmp_path, step, said):
    _, gaps = run(tmp_path, step + "\n")

    assert len(gaps) == 1
    assert said in gaps[0]


def test_a_table_a_macro_call_makes_is_listed(tmp_path):
    step = (
        "%macro fit;\n"
        "proc reg data=bus outsscp=mart.o; model fare = miles; run;\n"
        "%mend; %fit;\n"
    )

    columns, gaps = run(tmp_path, step)

    assert set(columns) == {"_type_", "_name_", "intercept", "miles", "fare"}
    assert gaps == []


def test_mean_of_fastclus_names_a_table(tmp_path):
    step = "proc fastclus data=bus mean=mart.o maxc=2; var fare miles; run;\n"

    columns, gaps = run(tmp_path, step)

    assert set(columns) == set(
        "cluster _freq_ _rmsstd_ _radius_ _near_ _gap_ fare miles".split()
    )
    assert gaps == []


@pytest.mark.parametrize(
    ("step", "columns"),
    [
        (
            "proc standard data=bus out=mart.o; by id; by depot; var fare;\n"
            "run;",
            COPIED,
        ),
        (
            "proc reg data=bus outest=mart.o ridge=0.1; model fare = miles;\n"
            "run;",
            {
                name: set()
                for name in "_model_ _type_ _ridge_ _pcomit_ _depvar_ "
                "fare".split()
            }
            | {
                name: {"fare", "miles"}
                for name in "_rmse_ intercept miles".split()
            },
        ),
        (
            "proc tpspline data=bus; model fare = (miles);\n"
            "  output out=mart.o; run;",
            COPIED | {"p_fare": {"fare", "miles"}},
        ),
        (
            "proc score data=bus out=mart.o score=coef; id depot; run;",
            {"depot": {"depot"}},
        ),
    ],
)
def test_the_columns_of_a_table(tmp_path, step, columns):
    assert run(tmp_path, step + "\n")[0] == columns


def test_simnorm_is_simnormal(tmp_path):
    step = (
        "proc simnorm data=bus outsim=mart.o numreal=2 seed=1 outseed;\n"
        "  var fare miles; run;\n"
    )

    columns, gaps = run(tmp_path, step)

    assert set(columns) == {"rnum", "fare", "miles", "seed"}
    assert gaps == []


def test_glmmod_with_two_dependents_may_add_a_pass_number(tmp_path):
    step = (
        "proc glmmod data=bus outparm=mart.o; class depot;\n"
        "  model fare miles = depot; run;\n"
    )

    _, gaps = run(tmp_path, step)

    assert len(gaps) == 1
    assert "_YPASS_" in gaps[0]


FM = {"fare", "miles"}
FMS = {"fare", "miles", "seats"}
CLUSTER_MEANS = {
    name: FM for name in "cluster _freq_ _rmsstd_ _radius_ _near_".split()
} | {"_gap_": FM, "fare": FM, "miles": FM}


@pytest.mark.parametrize(
    ("step", "columns"),
    [
        # PARTIAL: the residuals are written too, and are what is analysed
        (
            "proc factor data=bus nfactors=1 out=mart.o;\n"
            "  var fare miles; partial seats; run;",
            COPIED
            | {"r_fare": {"fare", "seats"}, "r_miles": {"miles", "seats"}}
            | {"factor1": FMS},
        ),
        (
            "proc princomp data=bus n=1 parprefix=e_ out=mart.o;\n"
            "  var fare miles; partial seats; run;",
            COPIED
            | {"e_fare": {"fare", "seats"}, "e_miles": {"miles", "seats"}}
            | {"prin1": FMS},
        ),
        (
            "proc factor data=bus outstat=mart.o;\n"
            "  var fare miles; partial seats; run;",
            {
                "_type_": set(),
                "_name_": FM,
                "r_fare": FMS,
                "r_miles": FMS,
            },
        ),
        # never more components than variables
        (
            "proc princomp data=bus n=10 out=mart.o; var fare miles; run;",
            COPIED | {"prin1": FM, "prin2": FM},
        ),
        (
            "proc factor data=bus nfactors=5 out=mart.o; var fare miles; run;",
            COPIED | {"factor1": FM, "factor2": FM},
        ),
        (
            "proc reg data=bus outest=mart.o; var fare miles seats;\n"
            "  model fare = miles; run;",
            {name: set() for name in "_model_ _type_ _depvar_ fare".split()}
            | {name: FM for name in ("_rmse_", "intercept", "miles")}
            | {"seats": FMS},
        ),
        (
            "proc reg data=bus; model fare miles = seats;\n"
            "  output out=mart.o(keep=depot p1 p2 r1) p=p1-p2 r=r1-r2; run;",
            {"depot": {"depot"}, "p1": FMS, "p2": FMS, "r1": FMS},
        ),
        (
            "proc fastclus data=bus maxc=2 impute out=mart.o;\n"
            "  var fare miles; run;",
            COPIED
            | {name: FM for name in ("cluster", "distance", "_impute_")},
        ),
        (
            "proc fastclus data=bus maxc=2 mean=mart.o;\n"
            "  var fare miles; freq seats; run;",
            {k: FMS for k in CLUSTER_MEANS if k != "_freq_"}
            | {"fare": FMS, "miles": FMS, "seats": {"seats"}},
        ),
        (
            "proc fastclus data=bus maxc=2 least=1 outseed=mart.o;\n"
            "  var fare miles; weight seats; run;",
            {k: FMS for k in CLUSTER_MEANS if k != "_rmsstd_"}
            | {"_scale_": FMS, "seats": {"seats"}},
        ),
        (
            "proc surveyselect data=bus n=2 out=mart.o;\n"
            "  strata depot / alloc=prop; run;",
            COPIED
            | {
                name: {"depot"}
                for name in "selectionprob samplingweight total "
                "allocproportion samplesize actualproportion".split()
            },
        ),
        (
            "proc surveyselect data=bus n=2 method=pps certsize=5 minsize=2\n"
            "  out=mart.o; size miles; run;",
            COPIED
            | {
                name: {"miles"}
                for name in "selectionprob samplingweight certain "
                "adjustedsize".split()
            },
        ),
        (
            "proc mi data=bus nimpute=1 out=mart.o; var fare miles; run;",
            COPIED,
        ),
        (
            "proc plan; factors trip=3; output data=bus out=mart.o\n"
            "  depot=trip; run;",
            COPIED,
        ),
        (
            "proc tree data=bus ncl=2 out=mart.o; name depot; parent id;\n"
            "run;",
            {
                "depot": {"depot"},
                "cluster": {"depot", "id"},
                "clusname": {"depot", "id"},
            },
        ),
        (
            "proc modeclus data=bus method=1 k=3 density=heat cluster=grp\n"
            "  join=0.5 out=mart.o; var fare miles; run;",
            COPIED
            | {name: set() for name in ("_k_", "_method_", "_obs_")}
            | {name: FM for name in ("heat", "grp", "_njoin_")},
        ),
        (
            "proc sim2d data=bus outsim=mart.o narrow;\n"
            "  coordinates xc=miles yc=seats; simulate var=fare numreal=2;\n"
            "  grid x=0,1 y=0,1; run;",
            {
                "_iter_": set(),
                "gxc": set(),
                "gyc": set(),
                "svalue": {"fare"},
            },
        ),
    ],
)
def test_what_an_option_adds(tmp_path, step, columns):
    assert run(tmp_path, step + "\n") == (columns, [])


@pytest.mark.parametrize(
    ("step", "said"),
    [
        (
            "proc factor data=bus nfactors=2 mineigen=1 out=mart.o;\n"
            "  var fare miles; run;",
            "depends on the data",
        ),
        (
            "proc reg data=bus noprint; model fare = miles;\n"
            "  output out=mart.o p='pred x'n; run;",
            "OUTPUT keyword P= of PROC REG cannot be written out",
        ),
        (
            "proc reg data=bus noprint; model fare = miles;\n"
            "  output out=mart.o p=p1--p3; run;",
            "OUTPUT keyword P= of PROC REG cannot be written out",
        ),
        (
            "proc fastclus data=bus maxc=2 mean=mart.o; id id;\n"
            "  var fare miles; run;",
            "whether MEAN= and OUTSEED= hold the ID variable",
        ),
        (
            "proc surveyselect data=bus n=2 method=pps jtprobs out=mart.o;\n"
            "  size miles; run;",
            "how many joint probability columns",
        ),
        (
            "proc surveyselect data=bus n=2 out=mart.o;\n"
            "  strata depot / alloc=neyman var=(1); run;",
            "the options of STRATA",
        ),
        (
            "proc varclus data=bus outstat=mart.o; var fare miles;\n"
            "  partial seats; run;",
            "what the PARTIAL statement of PROC VARCLUS does",
        ),
        (
            "proc distance data=bus out=mart.o rannor; var interval(fare);\n"
            "run;",
            "what RANNOR of PROC DISTANCE does",
        ),
    ],
)
def test_an_option_that_is_not_followed_is_a_gap(tmp_path, step, said):
    _, gaps = run(tmp_path, step + "\n")

    assert any(said in gap for gap in gaps)


@pytest.mark.parametrize(
    "step",
    [
        "proc stdize data=bus; var fare miles; run;\n",
        "proc distance data=bus method=euclid; var interval(fare); run;\n",
        "proc score data=bus score=coef; var fare; run;\n",
        "proc surveyselect data=bus method=srs n=1; run;\n",
        "proc standard data=bus mean=0; var fare; run;\n",
    ],
)
def test_a_procedure_with_no_out_writes_the_next_datan(tmp_path, step):
    p = parse(tmp_path, {"j.sas": BUS + step + step + "data; run;\n"})

    named = {t["name"].lower() for t in p["tables"]}
    assert {"data1", "data2", "data3"} <= named


def test_a_datan_a_procedure_writes_lists_its_columns(tmp_path):
    step = (
        "proc stdize data=bus; var fare miles; run;\n"
        "data work.o; set data1; run;\n"
    )

    columns, gaps = run(tmp_path, step, "data1")

    assert set(columns) >= {"depot", "fare", "miles", "seats", "id"}


TYPED_COEFFICIENTS = (
    "data c;\n"
    "  input _type_ $ _name_ $ fare miles;\n"
    "  datalines;\n"
    "MEAN . 2 4\n"
    "SCORE long_haul_ticket 1 -1\n"
    "SCORE cheap 0 1\n"
    ";\nrun;\n"
)
ASSIGNED_COEFFICIENTS = (
    "data c; length _type_ _name_ $8;\n"
    "  _type_='SCORE'; _name_='cheap'; fare=1; miles=0; run;\n"
)
TYPE_ESTIMATES = " type=PARMS"  # codespell:ignore
BY_ESTIMATES = "proc score data=bus score=c out=mart.o" + TYPE_ESTIMATES
REGRESSION = (
    "proc reg data=bus outest=c noprint; yield: model fare = miles;\n"
    "model fare = seats; run; quit;\n"
)


@pytest.mark.parametrize(
    "step, scores",
    [
        # list input cuts a text value at 8 characters
        (
            TYPED_COEFFICIENTS
            + "proc score data=bus score=c out=mart.o; run;\n",
            {"long_hau": {"fare", "miles"}, "cheap": {"fare", "miles"}},
        ),
        (
            TYPED_COEFFICIENTS
            + "proc score data=bus score=c out=mart.o; var miles; run;\n",
            {"long_hau": {"miles"}, "cheap": {"miles"}},
        ),
        (
            ASSIGNED_COEFFICIENTS
            + "proc score data=bus score=c out=mart.o; run;\n",
            {"cheap": {"fare", "miles"}},
        ),
        # a blank name gives no score
        (
            "data c; input _type_ $ _name_ $ _model_ $ fare;\n"
            "datalines;\nSCORE cheap cheap 1\nSCORE . . 0\n;\nrun;\n"
            "proc score data=bus score=c out=mart.o; run;\n",
            {"cheap": {"fare"}},
        ),
        (
            REGRESSION + BY_ESTIMATES + "; run;\n",
            {"yield": {"fare", "miles"}, "model2": {"fare", "seats"}},
        ),
        (
            "proc factor data=bus outstat=c n=2 score; var fare miles seats;\n"
            "run;\nproc score data=bus score=c out=mart.o; run;\n",
            {
                "factor1": {"fare", "miles", "seats"},
                "factor2": {"fare", "miles", "seats"},
            },
        ),
    ],
)
def test_score_names_its_columns_from_the_coefficient_rows(
    tmp_path, step, scores
):
    columns, gaps = run(tmp_path, step)

    assert columns == {**COPIED, **scores}
    assert gaps == []


@pytest.mark.parametrize(
    "step",
    [
        # rows from a file or another table are not in the program
        "data c; set mart.coef; run;\n",
        # a later step may change the rows
        TYPED_COEFFICIENTS + "data c; set c; _name_='other'; run;\n",
        TYPED_COEFFICIENTS + "proc datasets; modify c; quit;\n",
        # how many factors the data gives
        "proc factor data=bus outstat=c score; var fare miles; run;\n",
    ],
)
def test_score_says_when_the_names_are_not_known(tmp_path, step):
    columns, gaps = run(
        tmp_path, step + "proc score data=bus score=c out=mart.o; run;\n"
    )

    assert columns == COPIED
    assert "the score columns" in gaps[0]


def test_outsim_names_the_output_of_simnormal(tmp_path):
    step = "proc simnormal data=bus outsim=mart.o nr=2; var fare; run;\n"

    p = parse(tmp_path, {"j.sas": BUS + step})

    assert "data1" not in {t["name"].lower() for t in p["tables"]}


def test_a_by_variable_only_the_coefficients_have_is_not_read(tmp_path):
    step = (
        "data c; input region $ _type_ $ _name_ $ fare; datalines;\n"
        "n SCORE s 1\n;\nrun;\n"
        "proc score data=bus score=c out=mart.o; by region; var fare; run;\n"
    )

    p = parse(tmp_path, {"j.sas": BUS + step})

    held = {
        t["name"].lower(): {
            c["name"].lower() for c in p["columns"] if c["table_id"] == t["id"]
        }
        for t in p["tables"]
    }
    assert held["bus"] == set(COPIED)
    assert held["o"] == {*COPIED, "region", "s"}


def test_a_by_variable_only_one_side_of_compare_has_is_not_read(tmp_path):
    step = (
        "data work.plan; input depot $ fare; datalines;\n"
        "north 3\n;\nrun;\n"
        "data work.act; input fare; datalines;\n4\n;\nrun;\n"
        "proc compare base=plan compare=act out=mart.o outall noprint;\n"
        "  by depot; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    held = {
        t["name"].lower(): {
            c["name"].lower() for c in p["columns"] if c["table_id"] == t["id"]
        }
        for t in p["tables"]
    }
    assert held["act"] == {"fare"}
    assert held["plan"] == {"depot", "fare"}
    assert held["o"] == {"_type_", "_obs_", "depot", "fare"}


# PROC SCORE, the review of the rules above


def _coefficients(header: str, *rows: str, describe: str = "") -> str:
    lines = "".join(f"{row}\n" for row in rows)
    head = f"data c; {describe}\n  input {header};\n  datalines;\n"
    return f"{head}{lines};\nrun;\n"


SCORE = "proc score data=bus score=c out=mart.o; run;\n"
HEADER = "_type_ $ _name_ $ fare miles"


@pytest.mark.parametrize(
    "step, scores",
    [
        # _MODEL_ names the scores where there is no _NAME_
        (
            _coefficients("_type_ $ _model_ $ fare", "SCORE bymodel 1")
            + SCORE,
            {"bymodel": {"fare"}},
        ),
        # with no TYPE=, USCORE rows score too
        (
            _coefficients(HEADER, "USCORE s1 1 2") + SCORE,
            {"s1": {"fare", "miles"}},
        ),
        # a missing coefficient is not used, a zero one is
        (
            _coefficients(HEADER, "SCORE s1 1 .", "SCORE s2 0 2") + SCORE,
            {"s1": {"fare"}, "s2": {"fare", "miles"}},
        ),
        # PREDICT treats a coefficient of -1 as 0
        (
            _coefficients(HEADER, "SCORE s1 -1 2")
            + "proc score data=bus score=c out=mart.o predict; run;\n",
            {"s1": {"miles"}},
        ),
        # a text variable is no coefficient
        (
            _coefficients("_type_ $ _name_ $ depot $ fare", "SCORE s1 north 1")
            + SCORE,
            {"s1": {"fare"}},
        ),
        # nor is a BY variable
        (
            _coefficients("_type_ $ _name_ $ seats fare", "SCORE s1 40 1")
            + "proc score data=bus score=c out=mart.o; by seats; run;\n",
            {"s1": {"fare"}},
        ),
        # each MODEL reads its own variables
        (
            "proc reg data=bus outest=c noprint; a: model fare = miles;\n"
            "b: model miles = seats; run; quit;\n" + BY_ESTIMATES + "; run;\n",
            {"a": {"fare", "miles"}, "b": {"miles", "seats"}},
        ),
        (
            "proc reg data=bus outest=c noprint; a: model fare = miles;\n"
            "run; quit;\n" + BY_ESTIMATES + " predict;\n"
            "var fare miles; run;\n",
            {"a": {"miles"}},
        ),
        # a length before the input statement holds the whole name
        (
            _coefficients(
                HEADER,
                "SCORE revenue_score 1 2",
                describe="length _name_ $ 20;",
            )
            + SCORE,
            {"revenue_score": {"fare", "miles"}},
        ),
    ],
)
def test_each_score_reads_what_its_own_coefficients_say(
    tmp_path, step, scores
):
    assert run(tmp_path, step) == ({**COPIED, **scores}, [])


@pytest.mark.parametrize(
    "before",
    [
        # the score columns are in OUTSTAT= only with the SCORE option
        "proc factor data=bus n=2 outstat=c; var fare miles seats; run;\n",
        "proc factor data=bus n=2 method=score outstat=c;\n"
        "var fare miles seats; run;\n",
        # another criterion, however it is written, may keep fewer
        "proc factor data=bus N=2 MINEIGEN=1 score outstat=c;\n"
        "var fare miles seats; run;\n",
        # the COVOUT rows give the data set a _NAME_
        "proc reg data=bus outest=c covout; a: model fare = miles; run;\n",
        # the documentation takes _NAME_, another source says _MODEL_
        _coefficients(
            "_type_ $ _name_ $ _model_ $ fare", "SCORE byname bymodel 1"
        ),
        # SCORE and USCORE rows in one table: which is used is not known
        _coefficients(HEADER, "SCORE s1 1 2", "USCORE s2 1 2"),
        # what sets the width of a name and is not followed
        _coefficients(
            HEADER, "SCORE revenue_score 1 2", describe="informat _name_ $20.;"
        ),
        _coefficients(
            HEADER,
            "SCORE revenue_score 1 2",
            describe="attrib _name_ length=$20;",
        ),
        _coefficients(
            HEADER,
            "SCORE revenue_score 1 2",
            describe="format _name_ $20.;",
        ),
        "data c; input _type_ $ _name_ $ fare; length _name_ $ 20;\n"
        "datalines;\nSCORE revenue_score 1\n;\nrun;\n",
        # an option on the DATA statement may leave rows or variables out
        _coefficients(HEADER, "SCORE s1 1 2").replace(
            "data c;", "data c(where=(_name_='s1'));"
        ),
    ],
)
def test_score_columns_that_are_not_certain_are_a_gap(tmp_path, before):
    kind = TYPE_ESTIMATES if "outest" in before else ""
    step = before + SCORE.replace("; run", f"{kind}; run")

    columns, gaps = run(tmp_path, step)

    assert columns == COPIED
    assert gaps


def test_a_score_named_as_an_input_column_is_a_gap(tmp_path):
    step = _coefficients(HEADER, "SCORE seats 1 2") + SCORE

    columns, gaps = run(tmp_path, step)

    assert columns == COPIED
    assert gaps


def test_a_by_column_of_the_score_table_alone_comes_from_it(tmp_path):
    step = (
        _coefficients("region $ _type_ $ _name_ $ fare", "north SCORE s1 1")
        + "proc score data=bus score=c out=mart.o; by region; run;\n"
    )
    p = parse(tmp_path, {"j.sas": BUS + step})

    assert ("mart.o.region", "work.c.region") in hops(p)


@pytest.mark.parametrize(
    "step",
    [
        _coefficients(
            "region $ depot $ _type_ $ _name_ $ fare", "a north SCORE s1 1"
        )
        + "proc score data=bus score=c out=mart.o; by depot region; run;\n",
        "data work.other; depot='north'; region='a'; fare=1; run;\n"
        "proc compare base=work.other compare=bus out=mart.o noprint;\n"
        "by depot region; run;\n",
    ],
)
def test_a_step_that_stops_at_a_by_variable_makes_no_table(tmp_path, step):
    p = parse(tmp_path, {"j.sas": BUS + step})

    assert "o" not in {t["name"].lower() for t in p["tables"]}
    assert any("BY variables" in f["context"] for f in p["flags"])


def test_logistic_output_adds_the_statistics_to_the_input(tmp_path):
    step = (
        "proc logistic data=bus;\n"
        "  class depot (ref='north') / param=ref;\n"
        "  model id(event='a') = depot miles|seats / link=logit;\n"
        "  output out=mart.o p=chance xbeta=score / alpha=0.1;\n"
        "run;\n"
    )
    every = {"depot", "miles", "seats", "id"}

    assert run(tmp_path, step) == (
        COPIED | {"chance": every, "score": every, "_level_": set()},
        [],
    )


def test_logistic_roc_points_come_from_the_model(tmp_path):
    step = (
        "proc logistic data=bus;\n"
        "  model id(event='a') = miles / outroc=mart.o;\n"
        "run;\n"
    )
    every = {"miles", "id"}
    names = "_prob_ _pos_ _neg_ _falpos_ _falneg_ _sensit_ _1mspec_"

    assert run(tmp_path, step) == (dict.fromkeys(names.split(), every), [])


def test_logistic_estimates_tell_what_the_data_names(tmp_path):
    step = (
        "proc logistic data=bus outest=mart.o;\n"
        "  class depot; model id = depot miles;\n"
        "run;\n"
    )
    every = {"depot", "miles", "id"}

    columns, gaps = run(tmp_path, step)

    assert columns["miles"] == columns["intercept"] == every
    assert "depot" not in columns
    assert "CLASS variable" in gaps[0]


def test_logistic_score_copies_the_scored_table(tmp_path):
    step = (
        "proc logistic data=bus;\n"
        "  model id(event='a') = miles;\n"
        "  score data=work.bus out=mart.o;\n"
        "run;\n"
    )

    columns, gaps = run(tmp_path, step)

    assert columns == COPIED
    assert "levels of the response" in gaps[0]


STOPS = (
    "data work.stops;\n"
    "  input stop $ zone $ fare miles;\n"
    "  datalines;\n"
    "Depot north 2 3\n"
    "Quay south 4 5\n"
    "Mill north 6 7\n"
    ";\nrun;\n"
)


def typed(tmp_path, step: str, before: str = STOPS):
    """Each column of mart.o with the columns of work.stops it reads, and
    the Gaps of the table."""
    p = parse(tmp_path, {"j.sas": before + step})
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    columns = {
        c["name"].lower(): set()
        for c in p["columns"]
        if found[c["table_id"]] == "o"
    }
    for target, source in hops(p):
        _, table, column = target.split(".")
        if table == "o" and source.startswith("work.stops."):
            columns[column].add(source.removeprefix("work.stops."))
    gaps = [g["context"] for g in p["gaps"] if found[g["table_id"]] == "o"]
    return columns, gaps


@pytest.mark.parametrize(
    ("asked", "names"),
    [
        ("", ["dist1", "dist2", "dist3"]),
        ("prefix=gap", ["gap1", "gap2", "gap3"]),
    ],
)
def test_distance_has_a_column_for_each_typed_row(tmp_path, asked, names):
    step = (
        f"proc distance data=stops out=mart.o method=euclid {asked};\n"
        "  var interval(fare miles / std=std); copy zone;\nrun;\n"
    )

    assert typed(tmp_path, step) == (
        {"zone": {"zone"}} | {n: {"fare", "miles"} for n in names},
        [],
    )


def test_distance_names_its_columns_from_the_typed_id(tmp_path):
    step = (
        "proc distance data=stops out=mart.o method=euclid;\n"
        "  var interval(fare); id stop;\nrun;\n"
    )

    assert typed(tmp_path, step) == (
        {"stop": {"stop"}} | {n: {"fare"} for n in ("depot", "quay", "mill")},
        [],
    )


@pytest.mark.parametrize(
    "before",
    [
        STOPS + "data stops; set stops; if fare>2; run;\n",
        STOPS.replace("Mill", "Quay"),
        STOPS.replace("Mill", "3rd"),
    ],
)
def test_distance_keeps_its_gap_where_the_names_are_not_known(
    tmp_path, before
):
    step = (
        "proc distance data=stops out=mart.o method=euclid;\n"
        "  var interval(fare); id stop;\nrun;\n"
    )

    columns, gaps = typed(tmp_path, step, before)

    assert set(columns) == {"stop"}
    assert "one distance column for each observation" in gaps[0]


@pytest.mark.parametrize(
    "before",
    [
        "%let line = night;\n%put started;\n" + STOPS,
        STOPS + "title 'fares up 5%';\n",
    ],
)
def test_a_percent_that_runs_nothing_leaves_the_rows_typed(tmp_path, before):
    step = (
        "proc distance data=stops out=mart.o method=euclid;\n"
        "  var interval(fare);\nrun;\n"
    )

    assert typed(tmp_path, step, before)[1] == []


def test_a_macro_call_leaves_the_typed_rows_unknown(tmp_path):
    step = (
        "%rebuild;\nproc distance data=stops out=mart.o method=euclid;\n"
        "  var interval(fare);\nrun;\n"
    )

    assert typed(tmp_path, step)[0] == {}


def test_glmmod_has_a_column_for_each_typed_class_level(tmp_path):
    step = (
        "proc glmmod data=stops outdesign=mart.o noprint;\n"
        "  class zone; model fare = zone miles;\nrun;\n"
    )

    assert typed(tmp_path, step) == (
        {
            "fare": {"fare"},
            "col1": set(),
            "col2": {"zone"},
            "col3": {"zone"},
            "col4": {"miles"},
        },
        [],
    )


def test_glmmod_keeps_its_gap_where_a_row_lacks_a_value(tmp_path):
    step = (
        "proc glmmod data=stops outdesign=mart.o noprint;\n"
        "  class zone; model fare = zone;\nrun;\n"
    )

    gaps = typed(tmp_path, step, STOPS.replace("south 4", "south ."))[1]

    assert "depends on the data" in gaps[0]


def test_glmmod_keeps_its_gap_where_a_class_left_out_lacks_a_value(
    tmp_path,
):
    step = (
        "proc glmmod data=stops outdesign=mart.o noprint;\n"
        "  class zone miles; model fare = zone;\nrun;\n"
    )

    gaps = typed(tmp_path, step, STOPS.replace("4 5", "4 ."))[1]

    assert "depends on the data" in gaps[0]


def test_tpspline_writes_its_short_keyword_and_coefficients(tmp_path):
    step = (
        "proc tpspline data=stops; model fare = (miles);\n"
        "  output out=mart.o r coef;\nrun;\n"
    )

    columns, gaps = typed(tmp_path, step)

    assert gaps == []
    assert columns["r_fare"] == columns["coef_fare"] == {"fare", "miles"}


def test_tpspline_scores_another_table(tmp_path):
    step = (
        "data work.ask; input miles other; datalines;\n1 2\n;\nrun;\n"
        "proc tpspline data=stops; model fare = (miles);\n"
        "  score data=ask out=mart.o pred std;\nrun;\n"
    )

    p = parse(tmp_path, {"j.sas": STOPS + step})
    found = {
        (target.split(".")[2], source.removeprefix("work."))
        for target, source in hops(p)
        if target.startswith("mart.o.")
    }

    assert found == {
        ("miles", "ask.miles"),
        ("other", "ask.other"),
        *(
            (name, source)
            for name in ("p_fare", "std_fare")
            for source in ("ask.miles", "stops.miles", "stops.fare")
        ),
    }


def test_krige2d_predicts_from_the_coordinates_too(tmp_path):
    step = (
        "proc krige2d data=stops outest=mart.o;\n"
        "  coordinates xc=miles yc=zone; predict var=fare;\n"
        "  model form=exp scale=1 range=1; grid x=1 y=2;\nrun;\n"
    )

    columns, gaps = typed(tmp_path, step)

    assert gaps == []
    assert columns["estimate"] == {"fare", "miles", "zone"}


def test_krige2d_writes_its_neighbourhoods(tmp_path):
    step = (
        "proc krige2d data=stops outnbhd=mart.o;\n"
        "  coordinates xc=miles yc=zone; predict var=fare radius=5;\n"
        "  id stop; model form=exp scale=1 range=1; grid x=1 y=2;\nrun;\n"
    )

    assert typed(tmp_path, step) == (
        {
            "gxc": set(),
            "gyc": set(),
            "label": set(),
            "varname": set(),
            "id": {"stop"},
            "npoints": {"miles", "zone", "fare"},
            "radius": {"miles", "zone", "fare"},
            "value": {"fare"},
            "xc": {"miles"},
            "yc": {"zone"},
        },
        [],
    )


LOAD = "libname l 'x';\ndata a; set l.src; run;\n"


def outputs(tmp_path, step: str):
    """The columns of work.num, the hops into work.num and work.m, and the
    columns of work.num that have a Gap."""
    p = parse(tmp_path, {"j.sas": LOAD + step})
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    listed = {
        c["name"].lower()
        for c in p["columns"]
        if tables[c["table_id"]] == "num"
    }
    lost = {
        names.get(g["column_id"])
        for g in p["gaps"]
        if tables[g["table_id"]] == "num"
    }
    into = {
        (target, source)
        for target, source in hops(p)
        if target.split(".")[1] in ("num", "m")
    }
    return listed, into, lost


@pytest.mark.parametrize(
    "procedure",
    [
        "proc logistic data=a; model y = x;",
        "proc reg data=a; model y = x;",
    ],
)
def test_keep_on_a_model_output_says_all_its_columns(tmp_path, procedure):
    step = (
        f"{procedure} output out=num (keep=id p1) p=p1; run;\n"
        "proc sort data=num; by id; run;\n"
        "data m; merge a num; by id; z = x + p1; run;\n"
    )

    listed, into, lost = outputs(tmp_path, step)

    assert listed == {"id", "p1"}
    assert ("work.m.id", "work.a.id") in into
    assert ("work.m.x", "work.a.x") in into
    assert ("work.m.p1", "work.num.p1") in into
    assert ("work.m.z", "work.a.x") in into
    assert ("work.m.z", "work.num.p1") in into
    assert not lost


def test_keep_is_applied_before_rename_on_a_procedure_output(tmp_path):
    step = (
        "proc reg data=a; model y = x;\n"
        "  output out=num (keep=id p1 rename=(p1=q)) p=p1;\nrun;\n"
    )

    listed, into, lost = outputs(tmp_path, step)

    assert listed == {"id", "q"}
    assert ("work.num.id", "work.a.id") in into
    assert ("work.num.q", "work.a.x") in into
    assert not lost


@pytest.mark.parametrize(
    "step",
    [
        "proc nosuch data=a out=num(keep=id p1); run;\n",
        "proc glm data=a; model y = x;\n"
        "  output out=num (keep=id p1) p=p1;\nrun;\n",
        "proc means data=a noprint; var x;\n"
        "  output out=num(keep=id p1) mean=q;\nrun;\n",
    ],
)
def test_a_kept_name_with_no_known_source_has_a_gap(tmp_path, step):
    listed, into, lost = outputs(
        tmp_path, step + "data m; merge a num; by id; z = x; run;\n"
    )

    assert {"id", "p1"} <= listed
    assert "x" not in listed
    assert {"id", "p1"} <= lost
    assert ("work.m.x", "work.a.x") in into


@pytest.mark.parametrize("kept", ["id p:", "id--p1", "_all_", "id &more"])
def test_a_keep_list_that_is_not_written_out_closes_nothing(tmp_path, kept):
    step = (
        f"proc reg data=a; model y = x; output out=num(keep={kept}) p=p1; "
        "run;\n"
        "data m; merge a num; by id; z = x + p1; run;\n"
    )

    _, into, lost = outputs(tmp_path, step)

    assert ("work.m.x", "work.a.x") not in into
    assert None in lost


_DI_BANNER = "/*\n * Step: Make out   A5XXXXXX.BV000001\n */\n"
_NULL_OUTPUTS = """\
data r.a; x=1; run;
proc distance data=r.a out=work.d outstat=_null_; var interval(x); run;
proc means data=r.a noprint; var x;
  output out=_null_ sum=s; output out=work.b sum=t; run;
proc freq data=r.a; tables x / out=_null_; tables x / out=work.f; run;
proc sort data=r.a out=_null_ dupout=work.dup nodupkey; by x; run;
proc append base=_null_ data=r.a; run;
"""


# SAS writes no data set for `_NULL_`, and the step's other outputs stay
@pytest.mark.parametrize("banner", ["", _DI_BANNER], ids=["user", "di"])
def test_null_as_a_procedure_output_is_no_table(parse_jobs, banner):
    parsed = parse_jobs({"J": banner + _NULL_OUTPUTS})
    tables = {t["id"]: t["name"].upper() for t in parsed["tables"]}
    columns = {c["id"]: tables[c["table_id"]] for c in parsed["columns"]}

    assert "_NULL_" not in tables.values()
    assert {"B", "F"} <= {
        columns[h["mart_column_id"]] for h in parsed["lineage_chain"]
    }
    gapped = {tables[g["table_id"]] for g in parsed["gaps"] if g["table_id"]}
    assert "D" in gapped


# No page says it of a libref or of SQL: those tables stay, and their hops
@pytest.mark.parametrize(
    "made",
    [
        "data mylib._null_; set r.a; run;",
        "proc sort data=r.a out=mylib._null_; by x; run;",
        "proc sql; create table mylib._null_ as select x from r.a; quit;",
        "proc sql; create table _null_ as select x from r.a; quit;",
    ],
    ids=["data", "sort", "sql-libref", "sql"],
)
def test_null_that_sas_may_write_stays_a_table(parse_jobs, made):
    parsed = parse_jobs({"J": "data r.a; x=1; run;\n" + made})
    tables = {t["id"]: t["name"].upper() for t in parsed["tables"]}
    columns = {c["id"]: tables[c["table_id"]] for c in parsed["columns"]}

    assert "_NULL_" in {
        columns[h["mart_column_id"]] for h in parsed["lineage_chain"]
    }


# SORT writes nothing to `_NULL_`, so the last table made is still the last
def test_sort_to_null_leaves_the_last_table(parse_jobs):
    parsed = parse_jobs(
        {
            "J": "data r.a; x=1; run;\ndata work.s; set r.a; run;\n"
            "proc sort data=work.s out=_null_; by x; run;\n"
            "data work.z; set; run;\n"
        }
    )
    tables = {t["id"]: t["name"].upper() for t in parsed["tables"]}
    columns = {c["id"]: tables[c["table_id"]] for c in parsed["columns"]}

    assert "_NULL_" not in tables.values()
    assert ("S", "Z") in {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in parsed["lineage_chain"]
    }


@pytest.mark.parametrize(
    "append",
    [
        "proc append out=num(keep=id) new=a; run;\n",
        "PROC APPEND DATA=a OUT=num(KEEP=id); run;\n",
        "proc datasets lib=work nolist;\n"
        "  append out=num(keep=id) new=a;\nquit;\n",
    ],
)
def test_keep_on_the_table_appended_to_closes_nothing(tmp_path, append):
    step = (
        "data num; set l.other; run;\n"
        + append
        + "data m; set num; z = extra; run;\n"
    )

    _, into, _ = outputs(tmp_path, step)

    assert ("work.m.z", "work.num.extra") in into


def test_keep_on_an_input_named_as_the_output_closes_nothing(tmp_path):
    step = (
        "data num; set l.other; run;\n"
        "proc score data=a score=num(keep=id) out=num; var x; run;\n"
        "data m; set num; z = x; run;\n"
    )

    listed, _, _ = outputs(tmp_path, step)

    assert listed != {"id"}


def test_an_unknown_proc_option_leaves_the_kept_names_without_a_hop(tmp_path):
    step = (
        "proc reg data=a nosuch; model y = x;\n"
        "  output out=num(keep=id p1) p=p1;\nrun;\n"
    )

    _, into, lost = outputs(tmp_path, step)

    assert ("work.num.id", "work.a.id") not in into
    assert "id" in lost


def shaped(tmp_path, step: str, name: str = "t"):
    """The hops into `name` from work.s, and the Gaps of the table."""
    program = "libname l 'x';\ndata s; set l.src; _x = a; y = b; run;\n" + step
    p = parse(tmp_path, {"j.sas": program})
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    read = {
        (target.split(".")[2].lower(), source.split(".")[2].lower())
        for target, source in hops(p)
        if target.split(".")[1] == name and source.startswith("work.s.")
    }
    gaps = [g["context"] for g in p["gaps"] if found[g["table_id"]] == name]
    return read, gaps


SUMMARY = "proc summary data=s nway; class y; var _x; output out=t"


@pytest.mark.parametrize(
    "step, expected",
    [
        ("(drop=_:) max=; run;", {("y", "y")}),
        ("(drop=_:) max=m; run;", {("y", "y"), ("m", "_x")}),
        ("(keep=_:) max=; run;", {("_x", "_x")}),
        ("(drop=_T: _F:) max=; run;", {("y", "y"), ("_x", "_x")}),
    ],
)
def test_a_prefix_list_on_a_summary_output_is_read(tmp_path, step, expected):
    read, gaps = shaped(tmp_path, SUMMARY + step)

    assert read == expected
    assert not gaps


@pytest.mark.parametrize(
    "option, expected",
    [
        ("drop=_:", {("a", "a"), ("b", "b"), ("y", "y")}),
        ("keep=_:", {("_x", "_x")}),
    ],
)
def test_a_prefix_list_on_a_sort_output_of_listed_columns(
    tmp_path, option, expected
):
    step = (
        "data k(keep=a b _x y); set s; run;\n"
        f"proc sort data=k out=t({option}); by y; run;\n"
    )
    program = "libname l 'x';\ndata s; set l.src; _x = a; y = b; run;\n"
    p = parse(tmp_path, {"j.sas": program + step})

    read = {
        (target.split(".")[2], source.split(".")[2])
        for target, source in hops(p)
        if target.startswith("work.t.")
    }

    assert read == expected


@pytest.mark.parametrize(
    "step",
    [
        "proc sort data=s out=t(drop=_:); by y; run;",
        "proc rank data=s out=t(drop=_:); var y; ranks r; run;",
    ],
)
def test_a_prefix_over_columns_not_listed_keeps_the_gap(tmp_path, step):
    read, gaps = shaped(tmp_path, step)

    assert not read
    assert any("drop=_:" in g for g in gaps)


def test_another_list_on_a_summary_output_is_still_refused(tmp_path):
    read, gaps = shaped(tmp_path, SUMMARY + "(drop=y--_x) max=; run;")

    assert not read
    assert any("not a plain list of names" in g for g in gaps)


def test_sas_dbt_still_refuses_a_prefix_list_on_an_output(tmp_path):
    program = (
        "data mi.s; set ods.src; run;\n"
        "proc sort data=mi.s out=mi.t(drop=_:); by y; run;\n"
    )

    _, project = run_sas_dbt({"a.sas": program}, tmp_path)

    stub = (project / "models/stubs/t.sql").read_text()
    assert "drop=_: is not a plain list of names" in stub
