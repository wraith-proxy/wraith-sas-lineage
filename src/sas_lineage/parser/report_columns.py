"""The columns that PROC UNIVARIATE and FREQ write to their output tables.

One table of data, read by `report_tables`. The columns were measured by
running generated programs in OpenSAS 0.9.2 (Apache-2.0), which is not SAS:
where the SAS documentation says otherwise, the documentation wins.
"""

from __future__ import annotations

# -- PROC UNIVARIATE

# the statistic keywords of `output out=`, each one column a variable
UNIVARIATE_STATISTICS = frozenset(
    "n nobs nmiss mean std stddev var sum sumwgt css uss cv skewness skew "
    "kurtosis kurt stderr stdmean min max range median q1 q2 q3 qrange "
    "mode p1 p5 "
    "p10 p25 p50 p75 p90 p95 p99 t probt msign probm signrank probs "
    "normaltest normal probn geomean harmean gini mad qn sn std_gini "
    "std_mad std_qn std_qrange std_sn".split()
)

# `outtable=`: each column after `_VAR_`, with the statistic it holds
UNIVARIATE_OUTTABLE = tuple(
    (column, column.strip("_").lower())
    for column in (
        "_NOBS_ _NMISS_ _SUMWGT_ _SUM_ _MEAN_ _STD_ _VARI_ _SKEW_ _KURT_ "
        "_MIN_ _P1_ _P5_ _P10_ _Q1_ _MEDIAN_ _Q3_ _P90_ _P95_ _P99_ _MAX_ "
        "_RANGE_ _QRANGE_ _MODE_ _SGNRNK_ _PROBS_ _T_ _PROBT_ _MSIGN_ "
        "_PROBM_ _NORMAL_ _PROBN_ _USS_ _CSS_ _CV_ _STDMEAN_ _GINI_ _MAD_ "
        "_SN_ _QN_ _STDQRANGE_ _STDGINI_ _STDMAD_ _STDSN_ _STDQN_ "
        "_GEOMEAN_ _HARMEAN_"
    ).split()
)

# the options of HISTOGRAM that fit a curve, which `outhistogram=` then has
CURVES = frozenset(
    "beta exponential gamma gumbel igauss lognormal normal pareto power "
    "rayleigh sb su weibull".split()
)
OUTKERNEL = "_TYPE_ _C_ _VALUE_ _PERCENT_ _DENSITY_".split()

# -- PROC FREQ, `output out=`


def _each(names: str, columns: str) -> dict[str, str]:
    """Build one group of columns for each name in a table.

    Writing each group out by hand would repeat the same pattern for every
    name, so this keeps the tables short and the pattern in one place.

    Args:
        names: The names, separated by spaces.
        columns: The columns of one name, with `{}` standing for the name.

    Returns:
        A mapping from each name to its columns.
    """
    return {name: columns.replace("{}", name) for name in names.split()}


# the measures whose confidence limits are written when CL is asked
_MEASURES = (
    "GAMMA KENTB STUTC SMDCR SMDRC PCORR SCORR LAMCR LAMRC LAMDAS UCR URC U"
)

# what a group of columns is called, and the columns in SAS's order
FREQ_GROUPS = {
    "N": "N",
    "NMISS": "NMISS",
    "PHI": "_PHI_",
    "CONTGY": "_CONTGY_",
    "CRAMV": "_CRAMV_",
    **_each("PCHI LRCHI AJCHI MHCHI TSYMM", "_{}_ DF_{} P_{}"),
    **_each("EQKAP EQWKP COCHQ BDCHI", "_{}_ DF_{} P_{}"),
    "CMHCOR": "_CMHCOR_ DF_CMHCO P_CMHCOR",  # DF_ names are cut at 8
    "CMHRMS": "_CMHRMS_ DF_CMHRM P_CMHRMS",
    "CMHGA": "_CMHGA_ DF_CMHGA P_CMHGA",
    "FISH": "XPL_FISH XPR_FISH",
    "FISH2": "XP2_FISH",
    "MCNEM": "_MCNEM_ P_MCNEM",
    **_each(f"{_MEASURES} PLCORR", "_{}_ E_{}"),
    **_each("KAPPA WTKAP", "_{}_ E_{} L_{} U_{}"),
    **_each("RROR RRC1 RRC2 MHOR LGOR", "_{}_ L_{} U_{}"),
    **_each("MHRRC1 LGRRC1 MHRRC2 LGRRC2", "_{}_ L_{} U_{}"),
    **_each(
        "RSK1 RSK11 RSK12 RSK2 RSK21 RSK22", "_{}_ E_{} L_{} U_{} XL_{} XU_{}"
    ),
    **_each("RDIF1 RDIF2", "_{}_ E_{} L_{} U_{}"),
    "TREND": "_TREND_ DF_TREND PL_TREND PR_TREND P2_TREND",
    "JT": "_JT_ Z_JT PL_JT PR_JT P2_JT",
    "BIN": (
        "_BIN_ E_BIN L_BIN U_BIN XL_BIN XU_BIN E0_BIN Z_BIN PL_BIN PR_BIN "
        "P2_BIN"
    ),
}
FREQ_LIMITS = _each(f"{_MEASURES} PLCORR", "L_{} U_{}")

_RATIOS = "MHOR LGOR MHRRC1 LGRRC1 MHRRC2 LGRRC2"
_RISKS = "RSK11 RSK21 RSK1 RDIF1", "RSK12 RSK22 RSK2 RDIF2"

# Keyword -> the groups of a one-way table; of every table of two or more
# variables; and of such a table only where it is 2x2 or square, which the
# data decides.
FREQ_OUTPUT: dict[str, tuple[str, str, str]] = {
    "N": ("N", "N", ""),
    "NMISS": ("NMISS", "NMISS", ""),
    "CHISQ": (
        "N PCHI",
        "N PCHI LRCHI MHCHI PHI CONTGY CRAMV",
        "AJCHI FISH FISH2",
    ),
    "PCHI": ("N PCHI", "PCHI", ""),
    "ALL": (
        "N PCHI",
        f"N PCHI LRCHI MHCHI PHI CONTGY CRAMV {_MEASURES} CMHCOR CMHRMS CMHGA",
        f"AJCHI FISH FISH2 RROR RRC1 RRC2 {_RATIOS}",
    ),
    "MEASURES": ("", f"N {_MEASURES}", "RROR RRC1 RRC2"),
    "AGREE": ("", "N", "MCNEM KAPPA TSYMM WTKAP"),
    "KAPPA": ("", "", "KAPPA"),
    **{k: ("", "", "WTKAP") for k in ("WTKAP", "WTKAPPA")},
    "MCNEM": ("", "", "MCNEM"),
    **{k: ("", "", "TSYMM") for k in ("TSYMM", "BOWKER")},
    **{k: ("N BIN", "", "") for k in ("BIN", "BINOMIAL")},
    "RISKDIFF": ("", "N", " ".join(_RISKS)),
    "RISKDIFF1": ("", "N", _RISKS[0]),
    "RISKDIFF2": ("", "N", _RISKS[1]),
    **{k: ("", "", k.upper()) for k in ("RSK1", "RSK11", "RSK12", "RSK2")},
    **{k: ("", "", k) for k in ("RSK21", "RSK22", "RDIF1", "RDIF2")},
    **{f"RISK{n}": ("", "", f"RSK{n}") for n in "1 11 12 2 21 22".split()},
    **{k: ("", "", "RROR") for k in ("OR", "ODDSRATIO", "RROR")},
    "RELRISK": ("", "", "RROR RRC1 RRC2"),
    **{k: ("", "", "RRC1") for k in ("RELRISK1", "RRC1")},
    **{k: ("", "", "RRC2") for k in ("RELRISK2", "RRC2")},
    **{k: ("", "", "MHOR") for k in ("MHOR", "COMOR")},
    **{
        k: ("", "", k)
        for k in ("LGOR", "MHRRC1", "MHRRC2", "LGRRC1", "LGRRC2")
    },
    "CMH": ("", "N CMHCOR CMHRMS CMHGA", _RATIOS),
    "CMH1": ("", "N CMHCOR", _RATIOS),
    "CMH2": ("", "N CMHCOR CMHRMS", _RATIOS),
    "AJCHI": ("", "", "AJCHI"),
    "FISHER": ("", "FISH2", "FISH"),
    **{
        k: ("", k, "") for k in ("CMHCOR", "CMHGA", "CMHRMS", "LRCHI", "MHCHI")
    },
    **{k: ("", k, "") for k in ("PHI", "CONTGY", "CRAMV", "TREND", "JT")},
    **{k: ("", k, "") for k in f"{_MEASURES} PLCORR".split()},
    **{k: ("", "KENTB", "") for k in ("TAUB",)},
    "TAUC": ("", "STUTC", ""),
    **{k: ("", "", "") for k in ("COCHQ", "EQKAP", "EQOR", "EQWKP", "BDCHI")},
}
# Of the groups the data decides for a table of two variables, those only a
# 2x2 table has, those of a square one, and those of a square one larger
# than 2x2 (OUTPUT statement and agreement statistics documentation).
FREQ_2X2 = frozenset(
    "AJCHI FISH FISH2 MCNEM RROR RRC1 RRC2 MHOR LGOR MHRRC1 LGRRC1 MHRRC2 "
    "LGRRC2 RSK1 RSK11 RSK12 RSK2 RSK21 RSK22 RDIF1 RDIF2".split()
)
FREQ_SQUARE = frozenset({"KAPPA"})
FREQ_LARGER = frozenset({"TSYMM", "WTKAP"})

# what a stratified table (three or more variables) adds: always, and only
# where the strata are 2x2 or square
FREQ_STRATA: dict[str, tuple[str, str]] = {
    "AGREE": ("EQKAP", "COCHQ EQWKP"),
    "ALL": ("", "BDCHI"),
    "CMH": ("", "BDCHI"),
    "CMH1": ("", "BDCHI"),
    "CMH2": ("", "BDCHI"),
    "BDCHI": ("", "BDCHI"),
    "COCHQ": ("", "COCHQ"),
    "EQKAP": ("EQKAP", ""),
    "EQWKP": ("", "EQWKP"),
}

# SAS writes a statistic of `output out=` only where the TABLES statement, or
# an EXACT or TEST statement, computes it (OUTPUT statement documentation).
# An option or word -> the keywords it computes.
_CHISQ = "CHISQ PCHI LRCHI MHCHI AJCHI PHI CONTGY CRAMV FISHER"
_OR = "OR ODDSRATIO RROR RELRISK RELRISK1 RELRISK2 RRC1 RRC2"
_MEASURE_KEYS = f"MEASURES {_MEASURES} TAUB TAUC {_OR}"
_CMH = f"CMHCOR BDCHI {_RATIOS} COMOR"
_CMH_ALL = f"{_CMH} CMH CMH1 CMH2 CMHRMS CMHGA"
_AGREE = "AGREE KAPPA WTKAP WTKAPPA MCNEM TSYMM BOWKER COCHQ EQKAP EQWKP"
_RISK_KEYS = " ".join(
    f"RISKDIFF{n} RSK{n}1 RSK{n}2 RSK{n} RISK{n}1 RISK{n}2 RISK{n} RDIF{n}"
    for n in "12"
)
FREQ_COMPUTES = {
    option: frozenset(keywords.split())
    for option, keywords in {
        "CHISQ": _CHISQ,
        "MEASURES": _MEASURE_KEYS,
        "CL": _MEASURE_KEYS,
        "CMH": _CMH_ALL,
        "CMH1": f"{_CMH} CMH1",
        "CMH2": f"{_CMH} CMH2 CMHRMS",
        "ALL": f"ALL {_CHISQ} {_MEASURE_KEYS} {_CMH_ALL}",
        "AGREE": _AGREE,
        "PRINTKWTS": _AGREE,  # the same as AGREE(PRINTKWTS)
        "OR": _OR,
        "RELRISK": _OR,
        "RISKDIFF": f"RISKDIFF {_RISK_KEYS}",
        "BINOMIAL": "BINOMIAL BIN",
        "BIN": "BINOMIAL BIN",
        "FISHER": "FISHER",
        "TREND": "TREND",
        "JT": "JT",
        "PLCORR": "PLCORR",
    }.items()
}

# -- The options known to leave the columns of a table as they are listed.
# Any other option of the step or of the request is named in a Gap. Those
# that add or remove columns and are read for it are not all here.

UNIVARIATE_HARMLESS = frozenset(
    "data noprint print plot plots plotsize normal normaltest freq modes "
    "trimmed trim winsorized winsor robustscale cibasic mu0 location "
    "loccount alpha vardef round pctldef nobyplot outtable idout exclnpwgt "
    "exclnpwgts nextrobs nextrval gout annotate anno silent summarycontents "
    "contents all".split()
)
# they add columns to the ODS table Quantiles only
UNIVARIATE_LIMITS = frozenset(
    "cipctldf cipctlnormal ciquantdf ciquantnormal".split()
)
HISTOGRAM_HARMLESS = (
    frozenset(
        "outhistogram outkernel kernel endpoints midpoints to by nmidpoints "
        "nendpoints rtinclude vscale noplot nochart noprint nobars barwidth "
        "cfill color cframe coutline pfill cbarline fill vaxis haxis vref "
        "href "
        "vreflabels hreflabels vreflabpos hreflabpos name description font "
        "height grid lgrid hoffset voffset vminor hminor waxis wbarline "
        "turnvlabels vaxislabel odstitle odstitle2 midpercents barlabel "
        "nocurvelegend".split()
    )
    | CURVES
)
FREQ_HARMLESS = frozenset(
    "data noprint order page formchar compress nlevels out outcum outpct "
    "outexpect missing missprint list crosslist nocol norow nocum nopercent "
    "nofreq nowarn format sparse nosparse printkwt contents maxlevels plots "
    "scores exact alpha alterr".split()
) | {option.lower() for option in FREQ_COMPUTES}
# cells shown in the printed table, and the null proportions of a test
FREQ_SHOWN = frozenset("expected deviation cellchi2 totpct cumcol".split())
FREQ_TESTED = frozenset("testp testf".split())
CROSSTAB_ADDS = {
    "expected": "Expected",
    "deviation": "Deviation",
    "cellchi2": "CellChiSquare",
    "cumcol": "CumColPercent",
}
LIST_DROPS = {
    "nocum": ("CUMFREQUENCY", "CUMPERCENT"),
    "nopercent": ("PERCENT", "CUMPERCENT"),
}
CROSSTAB_DROPS = {
    "norow": "ROWPERCENT",
    "nocol": "COLPERCENT",
    "nopercent": "PERCENT",
}
MEANS_HARMLESS = frozenset(
    "data noprint print nway missing descendtypes descending completetypes "
    "chartype alpha vardef qmethod qntldef pctldef qmarkers notrap sumsize "
    "threads nothreads exclnpwgt exclnpwgts order classdata exclusive fw "
    "maxdec nolabels labels idmin printalltypes printidvars".split()
)
TABULATE_HARMLESS = frozenset(
    "data out noseps missing order format formchar vardef qmethod qntldef "
    "pctldef qmarkers alpha classdata exclusive exclnpwgt exclnpwgts notrap "
    "threads nothreads trap style contents".split()
)

# -- ODS OUTPUT, by the name of the ODS table (in lower case): the columns
# that read nothing, and the columns computed from the variables. BY and
# CLASS variables come before them. A table not here (Measures, CMH and the
# other tables OpenSAS could not write) keeps its Gap.

_PRINTED = ("Table Name1 Label1", "cValue1 nValue1")
# the Monte Carlo estimate of an agreement statistic
_SIMULATED = ("Table Label", "Estimate LowerCL UpperCL Samples Seed")
_KAPPA = ("Table", "Estimate Null StdErr Z Prob1 Prob2")
_RISK = (
    "Table Row Control",
    "Risk ASE LowerCL UpperCL ExactLowerCL ExactUpperCL",
)
# the tables with a name and a value in each row, by the ODS name
_PRINTED_TABLES = """onewaychisq onewaylrchisq onewaychisqmc
onewaylrchisqmc fishersexact fishersexactmc trendtest trendtestmc
commonoddsratiocl commonoddsratiotest equaloddsratios oddsratioexactcl
relrisk1exactcl relrisk2exactcl barnardstest jttest jttestmc pearsonchisq
pearsonchisqmc lrchisq lrchisqmc mhchisq mhchisqmc pearsoncorrmc
spearmancorrmc somersdcrmc somersdrcmc taubmc taucmc""".split()
# the ODS tables that a table of one variable makes
ODS_ONE_WAY = frozenset(
    "onewayfreqs onewaychisq onewaylrchisq onewaychisqmc onewaylrchisqmc "
    "nlevels".split()
)
# the ODS tables that AGREE(TABLES=RESTORE) lays out another way, which is
# not listed; those of EXACT_ADDS have more columns after an EXACT statement
AGREEMENT = frozenset(
    "mcnemarstest symmetrytest kappatest wtkappatest kappamc wtkappamc "
    "symmetrymc".split()
)
EXACT_ADDS = frozenset(
    "mcnemarstest symmetrytest kappatest wtkappatest".split()
)
_TRIMMED = ("", "HalfP HalfN Mean StdMean LCLMean UCLMean DF tValue Probt")

ODS_FREQ: dict[str, tuple[str, str]] = {
    "onewayfreqs": ("Table", "Frequency Percent CumFrequency CumPercent"),
    "list": ("Table", "Frequency Percent CumFrequency CumPercent"),
    "crosstabfreqs": (
        "Table",
        "_TYPE_ _TABLE_ Frequency Percent RowPercent ColPercent Missing",
    ),
    "chisq": ("Table Statistic", "DF Value Prob"),
    **dict.fromkeys(_PRINTED_TABLES, _PRINTED),
    "mcnemarstest": ("Table", "ChiSquare DF Prob"),
    "symmetrytest": ("Table", "ChiSquare DF Prob"),
    "kappatest": _KAPPA,
    "wtkappatest": _KAPPA,
    "kappamc": _SIMULATED,
    "wtkappamc": _SIMULATED,
    "symmetrymc": _SIMULATED,
    "nlevels": ("TableVar", "NLevels NMissLevels NNonMissLevels"),
    "riskdiffcol1": _RISK,
    "riskdiffcol2": _RISK,
}

# every other table and graph PROC FREQ names; their columns are not listed
_FREQ_UNLISTED = (
    "Binomial BinomialCLs BinomialEquiv BinomialEquivLimits BinomialEquivTest "
    "BinomialNoninf BinomialProp BinomialPropTest BinomialSup BinomialTest "
    "BnMeasure BreslowDayTest CMH CochransQ ColScores CommonPdiff "
    "CommonPdiffTests CommonRelRisks CrossList EqualKappaTest EqualKappaTests "
    "GailSimon GailSimonTest Gamma GammaTest I2 Kappa KappaDetails "
    "KappaStatistics KappaWeight KappaWeights MantelFleiss Measures "
    "OddsRatioCL OddsRatioCLs OverallKappa OverallKappas PdiffCLs PdiffEquiv "
    "PdiffEquivLimits PdiffEquivTest PdiffNoninf PdiffSup PdiffTest "
    "PearsonCorr PearsonCorrTest PlCorr PlCorrTest QOR RelativeRiskCLs "
    "RelativeRisks RelriskEquiv RelriskEquivTest RelriskNoninf RelriskSup "
    "RelriskTest RowScores SenSpec SimpleKappa SimpleKappaMC SimpleKappaTest "
    "SomersDCR SomersDCRTest SomersDRC SomersDRCTest SpearmanCorr "
    "SpearmanCorrTest StratumWeights TauB TauBTest TauC TauCTest "
    "WeightedKappa WeightedKappaMC WeightedKappaTest WtKappa WtKappaDetails "
    "AgreePlot CumFreqPlot DeviationPlot FreqPlot KappaPlot MosaicPlot ORPlot "
    "RelRiskPlot RiskDiffPlot WtKappaPlot"
)
FREQ_NAMES = frozenset(ODS_FREQ) | frozenset(_FREQ_UNLISTED.lower().split())

# each also has `VarName`, which holds the name of the analysis variable
ODS_UNIVARIATE: dict[str, tuple[str, str]] = {
    "moments": ("Label1 Label2", "cValue1 nValue1 cValue2 nValue2"),
    "basicmeasures": ("LocMeasure VarMeasure", "LocValue VarValue"),
    "quantiles": ("Quantile", "Estimate"),
    "testsforlocation": ("Test Testlab pType Mu0", "Stat pValue"),
    "testsfornormality": ("Test TestLab pType", "Stat pSign pValue"),
    "extremeobs": ("LowObs HighObs", "Low High"),
    "modes": ("", "Mode Count"),
    "frequencies": ("", "Value Count Cell Cum"),
    "trimmedmeans": _TRIMMED,
    "winsorizedmeans": _TRIMMED,
    "robustscale": ("Measure", "Value Sigma"),
    "basicintervals": ("Parameter", "Estimate LowerCL UpperCL"),
    "missingvalues": ("", "MissValue Count CountNobs CountNMiss"),
    "locationcounts": ("", "Count Value"),
    "extremevalues": ("", "LowOrder Low LowFreq HighOrder High HighFreq"),
}

# those a HISTOGRAM statement makes, all but `histogrambins` only where it
# fits a curve; the two of bins have the point of each bin too
ODS_HISTOGRAM: dict[str, tuple[str, str]] = {
    "goodnessoffit": (
        "Histogram Distribution Test TestLab pType pSign",
        "Stat pValue",
    ),
    "parameterestimates": (
        "Histogram Distribution Parameter Symbol",
        "Estimate",
    ),
    "fitquantiles": (
        "Histogram Distribution Percent",
        "ObsQuantile EstQuantile",
    ),
    "bins": ("Histogram Distribution", "ObsPercent EstPercent"),
    "histogrambins": ("Histogram", "ObsPercent"),
}

# -- PROC MEANS and SUMMARY `ods output Summary=`, in SAS's one wide row:
# `VName_x`, then `x_Mean` and so on (PROC MEANS documentation; SUGI 31
# paper 059-31). Keyword -> the suffix of the column.
MEANS_SUMMARY = {
    "n": "N",
    "mean": "Mean",
    "std": "StdDev",
    "stddev": "StdDev",
    "min": "Min",
    "max": "Max",
    "sum": "Sum",
    "median": "Median",
}
MEANS_DEFAULT = ("n", "mean", "std", "min", "max")

# -- PROC TABULATE `out=`: BY, CLASS, `_TYPE_ _PAGE_ _TABLE_` (the OUT= page
# of the TABULATE documentation), then `x_Sum` and the like, and `N`.
TABULATE_STATISTICS = {
    "n": "N",
    "sum": "Sum",
    "mean": "Mean",
    "min": "Min",
    "max": "Max",
}
# statistics TABULATE has whose column names are not confirmed
TABULATE_UNNAMED = frozenset(
    "nmiss pctn pctsum colpctn colpctsum rowpctn rowpctsum pagepctn "
    "pagepctsum reppctn reppctsum std stddev stderr var cv css uss range "
    "median qrange q1 q3 p1 p5 p10 p25 p50 p75 p90 p95 p99 mode skew "
    "skewness kurt kurtosis lclm uclm t probt prt sumwgt".split()
)
# every statistic keyword of PROC MEANS
MEANS_STATISTICS = (
    UNIVARIATE_STATISTICS
    | TABULATE_UNNAMED
    | frozenset(MEANS_SUMMARY)
    | frozenset("clm p20 p30 p40 p60 p70 p80".split())
)

CONTENTS_OUT = """LIBNAME MEMNAME MEMLABEL TYPEMEM NAME TYPE LENGTH VARNUM
LABEL FORMAT FORMATL FORMATD INFORMAT INFORML INFORMD JUST NPOS NOBS ENGINE
CRDATE MODATE DELOBS IDXUSAGE MEMTYPE IDXCOUNT PROTECT FLAGS COMPRESS REUSE
SORTED SORTEDBY CHARSET COLLATE NODUPKEY NODUPREC ENCRYPT POINTOBS GENMAX
GENNUM GENNEXT TRANSCOD"""
"""Every column of `out=` of PROC CONTENTS."""

CONTENTS_HARMLESS = frozenset(
    "data out out2 noprint print short order varnum position details "
    "nodetails nods directory memtype centiles fmtlen nowarn".split()
)

COMPARE_HARMLESS = frozenset(
    "base data compare comp c out outall outbase outcomp outdif outpercent "
    "outnoequal noprint print brief briefsummary transpose nosummary "
    "novalues list listall listbase listbaseobs listbasevar listcomp "
    "listcompobs listcompvar listequalvar listobs listvar criterion method "
    "fuzz maxprint stats allstats allobs allvars printall nodate note "
    "warning error nomiss nomissbase nomisscomp nomissing".split()
)
"""Options of PROC COMPARE that change the rows of `out=`, or the report,
and no column."""

# PROC CORR
CORR_HARMLESS = frozenset(
    "data outp outs outk outh out outpls outplc noprint print nosimple "
    "noprob nocorr rank best nomiss pearson spearman kendall hoeffding cov "
    "sscp csscp alpha vardef singular exclnpwgt plots fisher polychoric "
    "polyserial".split()
)
"""Options of PROC CORR that change no column of its output data sets."""

CORR_ODS_HARMLESS = CORR_HARMLESS - {"noprint", "noprob", "rank", "best"}
"""Those that change no column of an ODS table: NOPRINT leaves none, and
the others print another shape."""

CORR_MATRIX = frozenset(
    "pearsoncorr spearmancorr kendallcorr hoeffdingcorr "
    "partialpearsoncorr partialspearmancorr".split()
)
"""`Variable`, then a column and a p-value column for each VAR variable."""

CORR_CROSS = frozenset(
    "cov sscp csscp partialcov partialcsscp partialkendallcorr".split()
)
"""`Variable`, then a column for each VAR variable."""

CORR_BY_VARIABLE = {
    "simplestats": "NObs Mean StdDev Sum Min Max",
    "cronbachalphadel": "RawCorr RawAlpha StdCorr StdAlpha",
}
"""`Variable`, then fixed statistics of it."""

_TESTS = "NObs Corr StdErr WaldChiSq ProbWaldChiSq LRChiSq ProbLRChiSq"
CORR_PAIRS = {
    **dict.fromkeys(
        ("fisherpearsoncorr", "fisherspearmancorr"),
        ("Var WithVar", "NObs Corr ZVal BiasAdj CorrEst Lcl Ucl pValue"),
    ),
    **dict.fromkeys(
        ("fisherpearsonpartialcorr", "fisherspearmanpartialcorr"),
        (
            "Var WithVar",
            "NObs NPartial Corr ZVal BiasAdj CorrEst Lcl Ucl pValue",
        ),
    ),
    "polychoriccorr": ("Var WithVar", _TESTS),
    "polyserialcorr": ("ContVar OrdVar", _TESTS),
}
"""The two names of a pair, then its statistics."""

CORR_ODS = frozenset(
    CORR_MATRIX
    | CORR_CROSS
    | CORR_BY_VARIABLE.keys()
    | CORR_PAIRS.keys()
    | {"cronbachalpha", "varinformation"}
)
