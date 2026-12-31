"""Output tables of the statistics procedures, and of PROC FORMAT.

The tables are read from the step, with CNTLOUT= of PROC FORMAT.

A procedure is data (`_PROCEDURES`): which option names a table, and the
parts its columns are made of. One reader, `read_procedure`, serves them
all. What the data does not know (an option, a statement, a count that the
data decides) is said in `Report.more`, never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, NamedTuple

from sas_lineage.parser.extractors.proc_reshape import names_of
from sas_lineage.parser.extractors.var_lists import (
    has_prefix,
    written_out,
)
from sas_lineage.parser.procedure_step import (
    Name,
    ProcStep,
    Report,
    first_word,
    head_options,
    option_at,
    option_names,
    output_table,
    report_of,
    stops_at_by,
    typed_input,
)
from sas_lineage.parser.score_names import Scores, score_columns
from sas_lineage.parser.user_library import _outside_brackets
from sas_lineage.translator.statements import is_global

if TYPE_CHECKING:
    from sas_lineage.parser.extractors.proc_reshape import Options


class _Table:
    """One output table being put together.

    Its columns are read from the input, from the variables the statements
    list, or made up by the procedure. What is not known is kept as a note.
    """

    def __init__(self, step: ProcStep, source: Name, request: str) -> None:
        """Starts a table with no columns and no notes.

        Args:
            step: The procedure step that makes the table.
            source: The table the step reads its columns from.
            request: The statement that asks for the table, or empty where
                the PROC statement asks for it.
        """
        self.step = step
        self.source = source
        self.request = request  # the statement that asks for the table
        self.columns: dict[str, list[tuple[str, str]]] = {}
        self.notes: list[str] = []
        self.beside: list = []  # as in `Report`
        self.stops = ""

    def add(self, name: str, reads: list[str] = [], logic: str = "") -> None:
        """Adds a column, computed from the columns ``reads``.

        Args:
            name: The column, which is named in upper case.
            reads: The input columns it is computed from.
            logic: What is done to them, where it is not a plain copy.
        """
        name = name.upper()
        self.columns[name] = [
            (column, logic or name.lower()) for column in dict.fromkeys(reads)
        ]

    def copy(self, names: list[str]) -> None:
        """Adds each column as a plain copy of the input column.

        Args:
            names: The columns, which are copied under the same name.
        """
        for name in names:
            self.columns[name.upper()] = [(name.upper(), name.upper())]

    def note(self, text: str) -> None:
        """Keeps a note of what the table may have that is not known.

        Args:
            text: The note, which is kept once.
        """
        if text not in self.notes:
            self.notes.append(text)

    def names(self, word: str) -> list[str]:
        """The variables the statements ``word`` list.

        Of several BY statements SAS takes the last one. Where a list cannot
        be written out, a note says so.

        Args:
            word: The statement word, such as ``var`` or ``by``.

        Returns:
            The variables, or none where the statements do not list them.
        """
        statements = self.step.statements
        # of several BY statements SAS takes the last
        if word == "by":
            statements = [s for s in statements if first_word(s) == "by"][-1:]
        found = names_of(statements, word)
        if found is None:
            self.note(
                f"the {word.upper()} list of PROC {self.step.proc} cannot be "
                "written out"
            )
        return found or []

    def variables(self, word: str = "var") -> list[str]:
        """The analysis variables; a note where no statement names them.

        Args:
            word: The statement that lists them.

        Returns:
            The variables, or none where no statement lists them.
        """
        found = self.names(word)
        if not found:
            self.note(
                f"without a {word.upper()} statement PROC {self.step.proc} "
                "takes variables that are not known"
            )
        return found

    def behind(self) -> list[str]:
        """The weight and frequency variables, which every column reads.

        Returns:
            The WEIGHT and FREQ variables, in that order.
        """
        return [*self.names("weight"), *self.names("freq")]

    def option(self, pattern: str, text: str = "") -> str | None:
        """The value the PROC statement, or ``text``, gives an option.

        Args:
            pattern: The option name, or names separated by ``|``.
            text: The statement to read; the PROC statement where empty.

        Returns:
            The value as written, or None where the option is not given.
        """
        text = text or self.step.statements[0]
        found = option_at(text, pattern)
        value = found and re.match(r"\s*([^\s/;]+)", text[found.end() :])
        return value[1] if value else None

    def flag(self, word: str, text: str = "") -> bool:
        """Tells whether an option is given without a value.

        Args:
            word: The option name.
            text: The statement to read; the PROC statement where empty.

        Returns:
            True where the option is given.
        """
        return word in option_names(text or self.step.statements[0])

    def statement(self, word: str) -> str:
        """The last statement ``word``, without its first word.

        Args:
            word: The first word of the statement.

        Returns:
            The rest of that statement, or empty where there is none.
        """
        return next(
            (
                s[len(word) :]
                for s in reversed(self.step.statements[1:])
                if first_word(s) == word
            ),
            "",
        )


Part = Callable[[_Table], None]


def _input(t: _Table) -> None:
    """Every column of the input, as it is.

    Args:
        t: The table being put together.
    """
    names = t.step.shape(t.source)
    if names is None:
        t.note(_unlisted_input(t))
        return
    t.copy([n for name in names if (n := t.step.given.written(name.upper()))])


def _unlisted_input(t: _Table) -> str:
    """The note for input columns that are not listed.

    Args:
        t: The table being put together.

    Returns:
        The note, which names the input table.
    """
    return f"the other columns of {'.'.join(t.source)}, which are not listed"


def _copy_kept(t: _Table, keep: set[str]) -> None:
    """Copies the input columns that a written-out KEEP= names.

    Where the input's columns are all the table may lack, KEEP= names the
    ones that come from it.

    Args:
        t: The table being put together.
        keep: The columns that the KEEP= option of the output names.
    """
    names = written_out(" ".join(sorted(keep)))
    if t.notes != [_unlisted_input(t)] or not names or has_prefix(names):
        return
    t.copy(
        [
            name
            for n in names
            if (name := n.upper()) not in t.columns and t.step.given.read(name)
        ]
    )
    t.notes.clear()


def _copy(*words: str) -> Part:
    """Copies the columns that the statements ``words`` list.

    Args:
        *words: The statement words, such as ``id`` or ``copy``.

    Returns:
        The part that copies them.
    """
    return lambda t: t.copy([n for word in words for n in t.names(word)])


def _fixed(names: str) -> Part:
    """Columns the procedure makes up, which no input feeds.

    Args:
        names: The column names, separated by spaces.

    Returns:
        The part that adds them.
    """

    def part(t: _Table) -> None:
        """Adds each of the columns, with nothing read for it.

        Args:
            t: The table being put together.
        """
        for name in names.split():
            t.add(name)

    return part


def _computed(names: str, word: str = "var") -> Part:
    """Columns computed from every analysis variable.

    Args:
        names: The column names, separated by spaces.
        word: The statement that lists the analysis variables.

    Returns:
        The part that adds them.
    """

    def part(t: _Table) -> None:
        """Adds each of the columns, read from every analysis variable.

        Args:
            t: The table being put together.
        """
        reads = [*t.variables(word), *t.behind()]
        for name in names.split():
            t.add(name, reads)

    return part


def _statistics(word: str = "var", partialled: bool = False) -> Part:
    """A table of statistics, with a column for each analysis variable.

    Where ``partialled`` and a PARTIAL statement is there, the column is
    the residual of the variable.

    Args:
        word: The statement that lists the analysis variables.
        partialled: Whether the residual is the column, given PARTIAL.

    Returns:
        The part that adds the columns.
    """

    def part(t: _Table) -> None:
        """Adds a column for each analysis variable, or its residual.

        Args:
            t: The table being put together.
        """
        names = t.variables(word)
        partial = t.names("partial") if partialled else []
        for name in names:
            made = _residual(t, name) if partial else name
            t.add(made, [name, *names, *partial, *t.behind()])

    return part


def _residual(t: _Table, name: str) -> str:
    """The name of what is left of a variable after PARTIAL.

    Args:
        t: The table being put together.
        name: The analysis variable.

    Returns:
        The name, with the prefix that the options give, or ``R_``.
    """
    return f"{t.option('parprefix|pprefix|rprefix') or 'R_'}{name}"


def _residuals(t: _Table) -> None:
    """With PARTIAL, OUT= holds a residual for each variable.

    Args:
        t: The table being put together.
    """
    if partial := t.names("partial"):
        for name in t.variables():
            t.add(_residual(t, name), [name, *partial, *t.behind()])


def _named(name: str, word: str = "var") -> Part:
    """A column that holds the names of the variables.

    Args:
        name: The column name.
        word: The statement that lists the variables.

    Returns:
        The part that adds the column.
    """
    return lambda t: t.add(name, t.names(word))


def _numbered(
    default: str,
    count: str,
    option: str = "prefix",
    counted: bool = True,
    criteria: str = "",
) -> Part:
    """Numbered columns, ``prefix``1 to ``prefix``N.

    N is what the option ``count`` gives, else the number of analysis
    variables, where ``counted``; never more than those. With one of the
    ``criteria`` the data decides.

    Args:
        default: The prefix, where the option ``option`` does not give one.
        count: The option that gives N.
        option: The option that gives the prefix.
        counted: Whether N is the number of analysis variables by default.
        criteria: The options whose presence leaves N to the data.

    Returns:
        The part that adds the columns, or notes that the data decides.
    """

    def part(t: _Table) -> None:
        """Adds the numbered columns, or a note where the data decides.

        Args:
            t: The table being put together.
        """
        names = t.variables()
        given = t.option(count)
        decided = criteria and t.option(criteria)
        if given and given.isdigit() and not decided:
            number = min(int(given), len(names))
        elif counted and not given and not decided:
            number = len(names)
        else:
            t.note(
                f"how many {default} columns PROC {t.step.proc} writes "
                "depends on the data"
            )
            return
        prefix = t.option(option) or default
        reads = [*names, *t.names("partial"), *t.behind()]
        for i in range(1, number + 1):
            t.add(f"{prefix}{i}", reads)

    return part


def _data_decides(what: str) -> Part:
    """A part that only notes what the data decides.

    Args:
        what: The note, which says which columns the data decides.

    Returns:
        The part that adds the note.
    """
    return lambda t: t.note(what)


# -- PROC REG

_MODEL = re.compile(r"model\s+([^=]*)=([^/]*)(?:/(.*))?$", re.I | re.S)
_LABEL = re.compile(r"^\s*\w+\s*:\s*")
# what a MODEL option may be and add nothing to a table
_REG_MODEL = frozenset(
    "noint noprint p r clm cli cl vif tol influence stb collin collinoint "
    "corrb covb i xpx spec dw dwprob acov hcc hccmethod white clb alpha "
    "partial scorr1 scorr2 pcorr1 pcorr2 ss1 ss2 seqb".split()
)


class _Models(NamedTuple):
    """What the MODEL statements of PROC REG name.

    The dependents and regressors are each listed once, in order. The
    intercept is fitted where any model does not say NOINT.
    """

    dependents: list[str]
    regressors: list[str]
    intercept: bool  # in any of them


def _models(t: _Table) -> _Models:
    """The variables and intercept of the MODEL statements of PROC REG.

    A MODEL statement that cannot be read, or an option that adds a column
    that is not known, is noted.

    Args:
        t: The table being put together.

    Returns:
        The dependents, the regressors, and whether an intercept is fitted.
    """
    dependents: list[str] = []
    regressors: list[str] = []
    intercept = False
    for statement in t.step.statements[1:]:
        statement = _LABEL.sub("", statement)
        if first_word(statement) != "model":
            continue
        found = _MODEL.match(statement)
        if (
            not found
            or (left := written_out(found[1])) is None
            or (right := written_out(found[2])) is None
        ):
            t.note("a MODEL statement of PROC REG cannot be read")
            continue
        options = option_names(found[3] or "")
        intercept = intercept or "noint" not in options
        dependents += [n.upper() for n in left]
        regressors += [n.upper() for n in right]
        for unknown in set(options) - _REG_MODEL:
            t.note(
                f"what the {unknown.upper()} option of MODEL adds to the "
                "columns is not known"
            )
    return _Models(
        list(dict.fromkeys(dependents)),
        list(dict.fromkeys(regressors)),
        intercept,
    )


def _reg_estimates(t: _Table) -> None:
    """OUTEST=: a column for each regressor and dependent.

    No value feeds the names, the parameter counts, or the column of a
    dependent, which holds -1 unless another model regresses on it.

    Args:
        t: The table being put together.
    """
    models = _models(t)
    every = [*models.regressors, *models.dependents, *t.behind()]
    t.add("_MODEL_")
    t.add("_TYPE_")
    t.add("_DEPVAR_")
    t.add("_RMSE_", every)
    if models.intercept:
        t.add("INTERCEPT", every)
    for name in dict.fromkeys(
        [*models.regressors, *models.dependents, *t.names("var")]
    ):
        fitted = name in models.dependents and name not in models.regressors
        t.add(name, [] if fitted else [name, *every])
    if t.flag("covout"):
        t.add("_NAME_")
    if t.flag("ridge") or t.flag("pcomit"):
        t.add("_RIDGE_")
        t.add("_PCOMIT_")
    fit = t.flag("rsquare") or t.flag("edf") or t.flag("adjrsq")
    if fit:
        t.add("_IN_")
        t.add("_P_")
        t.add("_EDF_", every)
        t.add("_RSQ_", every)
    if t.flag("adjrsq"):
        t.add("_ADJRSQ_", every)
    if t.flag("press"):
        t.add("_PRESS_", every)


def _reg_sscp(t: _Table) -> None:
    """The columns of OUTSSCP=, one for each variable of the models.

    Args:
        t: The table being put together.
    """
    models = _models(t)
    names = list(
        dict.fromkeys(
            [*models.regressors, *models.dependents, *t.names("var")]
        )
    )
    every = [*names, *t.behind()]
    t.add("_TYPE_")
    t.add("_NAME_", names)
    t.add("INTERCEPT", every)
    for name in names:
        t.add(name, [name, *every])


def _keywords(known: str, every: Callable[[_Table], list[str]]) -> Part:
    """`output out=o keyword=names ...`: the names the statement gives.

    Args:
        known: The OUTPUT keywords that the procedure has.
        every: The input columns that the keyword columns read.

    Returns:
        The part that adds a column for each name a keyword gives.
    """

    def part(t: _Table) -> None:
        """Adds the columns that each known OUTPUT keyword names.

        A keyword that is not known, or whose names cannot be written out,
        is noted.

        Args:
            t: The table being put together.
        """
        reads = every(t)
        text = _outside_brackets(t.request).split("/")[0]
        keys = list(re.finditer(r"([A-Za-z_]\w*)\s*=", text))
        ends = [*(k.start() for k in keys[1:]), len(text)]
        for found, end in zip(keys, ends):
            key = found[1].lower()
            if key == "out":
                continue
            if key not in known.split():
                t.note(
                    f"the OUTPUT keyword {key.upper()} of PROC {t.step.proc} "
                    "is not known"
                )
                continue
            names = written_out(text[found.end() : end])
            if names is None or has_prefix(names):
                t.note(
                    f"the names of the OUTPUT keyword {key.upper()}= of PROC "
                    f"{t.step.proc} cannot be written out"
                )
                continue
            for name in names:
                t.add(name, reads, key)

    return part


def _reg_reads(t: _Table) -> list[str]:
    """The input columns that the output columns of PROC REG read.

    Args:
        t: The table being put together.

    Returns:
        The regressors, the dependents, and the weight and frequency.
    """
    models = _models(t)
    return [*models.regressors, *models.dependents, *t.behind()]


# -- PROC LOGISTIC

# the response options of MODEL, which have an `=` of their own
_RESPONSE = re.compile(
    r"""^(model\s+[^=(]+?)\s*\((?:'[^']*'|"[^"]*"|[^()'"])*\)""", re.I
)
_PREDICTIONS = "p pred prob predicted xbeta stdxbeta l lower u upper"


def _logistic_model(t: _Table) -> tuple[list[str], list[str], bool]:
    """Reads the response, the effect and offset variables of MODEL.

    Also tells whether the response is events/trials.

    A MODEL statement that cannot be read is noted.

    Args:
        t: The table being put together.

    Returns:
        The response, the effect and offset variables, and whether the
        response is events/trials. Empty where the MODEL cannot be read.
    """
    for statement in t.step.statements[1:]:
        statement = _LABEL.sub("", statement)
        if first_word(statement) != "model":
            continue
        left, _, right = _RESPONSE.sub(r"\1", statement).partition("=")
        effects, _, options = right.partition("/")
        response = written_out(left[len("model") :].replace("/", " "))
        effects = written_out(re.sub(r"[*|()]|@\s*\d+", " ", effects))
        if response is None or effects is None:
            break
        offset = t.option("offset", options) if options else None
        return (
            [n.upper() for n in response],
            list(
                dict.fromkeys(
                    n.upper()
                    for n in [*effects, *([offset] if offset else [])]
                )
            ),
            "/" in left,
        )
    t.note("the MODEL statement of PROC LOGISTIC cannot be read")
    return [], [], False


def _logistic_reads(t: _Table) -> list[str]:
    """The input columns that the output columns of PROC LOGISTIC read.

    Args:
        t: The table being put together.

    Returns:
        The effects, the response, and the weight and frequency.
    """
    response, effects, _ = _logistic_model(t)
    return [*effects, *response, *t.behind()]


def _logistic_level(t: _Table) -> None:
    """Adds _LEVEL_, the response level that a predicted value is for.

    It is added only where the response is not events/trials and a
    prediction is asked for.

    Args:
        t: The table being put together.
    """
    asked = re.findall(r"([A-Za-z_]\w*)\s*=", _outside_brackets(t.request))
    if not _logistic_model(t)[2] and any(
        key.lower() in _PREDICTIONS.split() for key in asked
    ):
        t.add("_LEVEL_")


def _logistic_roc(t: _Table) -> None:
    """The columns of the ROC table of PROC LOGISTIC.

    _STEP_ is added only where SELECTION= is asked for.

    Args:
        t: The table being put together.
    """
    reads = _logistic_reads(t)
    if t.flag("selection", t.request.partition("/")[2]):
        t.add("_STEP_", reads)
    for name in "PROB POS NEG FALPOS FALNEG SENSIT 1MSPEC".split():
        t.add(f"_{name}_", reads)


def _logistic_estimates(t: _Table) -> None:
    """OUTEST=.

    A CLASS variable is held as columns the data names.

    Args:
        t: The table being put together.
    """
    response, effects, _ = _logistic_model(t)
    every = [*effects, *response, *t.behind()]
    classes = {
        word.upper()
        for s in t.step.statements[1:]
        if first_word(s) == "class"
        for word in re.sub(r"\([^)]*\)", " ", s.split("/")[0]).split()[1:]
    }
    for name in ("_LINK_", "_TYPE_", "_STATUS_", "_NAME_"):
        t.add(name)
    for name in ["INTERCEPT", *(n for n in effects if n not in classes)]:
        t.add(name, every)
    t.add("_LNLIKE_", every)
    if classes:
        t.note("the columns of a CLASS variable are named from its values")
    t.note(
        "with more than two levels of the response the intercepts are named "
        "from them"
    )


def _logistic_scored(t: _Table) -> None:
    """The OUT= table of SCORE, read from the input it names.

    Args:
        t: The table being put together.
    """
    given = t.option("data", t.request)
    if given and (found := output_table(given)):
        t.source = found[0]
    _input(t)
    t.note(
        "the F_, I_ and P_ columns are named from the levels of the response"
    )


# -- PROC GLMMOD


def _glmmod_passes(t: _Table) -> None:
    """With several dependents SAS may add _YPASS_.

    Args:
        t: The table being put together.
    """
    found = re.match(r"\s*([^=]*)=", t.statement("model"))
    if found and len(found[1].split()) > 1:
        t.note("_YPASS_ is added where the dependents miss other values")


def _glmmod_design(t: _Table) -> None:
    """Adds OUTDESIGN=: the dependents, then a design column per term.

    The intercept and each effect get a column.

    A CLASS effect takes one for each level, which the data decides.

    Args:
        t: The table being put together.
    """
    statement = t.statement("model")
    found = re.match(r"\s*([^=]*)=([^/]*)(?:/(.*))?$", statement, re.S)
    dependents = found and written_out(found[1])
    if not found or dependents is None:
        t.note("the MODEL statement of PROC GLMMOD cannot be read")
        return
    t.copy([*dependents, *t.behind(), *t.names("id")])
    terms = found[2].split()
    classed = set(t.names("class"))
    plain = all(re.fullmatch(r"\w+(\*\w+)*", term) for term in terms)
    effects = [[n.upper() for n in w.split("*")] for w in terms]
    levels = _levels(t, [*dependents, *terms], classed, effects)
    if not plain or levels is None:
        t.note("how many design columns there are depends on the data")
        return
    prefix = t.option("prefix") or "COL"
    intercept = "noint" not in option_names(found[3] or "")
    columns = [[]] if intercept else []
    for reads in effects:
        columns += [reads] * levels.get(reads[0], 1)
    for i, reads in enumerate(columns, start=0 if t.flag("zerobased") else 1):
        t.add(f"{prefix}{i}", reads)


def _levels(
    t: _Table, words: list[str], classed: set[str], effects: list[list[str]]
) -> dict[str, int] | None:
    """How many levels each CLASS effect has, from the typed rows.

    A crossed CLASS effect, or a row that lacks a value, settles nothing.

    Args:
        t: The table being put together.
        words: The variables of the model, which the rows must hold.
        classed: The CLASS variables.
        effects: The variables of each effect, split at ``*``.

    Returns:
        The number of levels of each CLASS effect that a single variable
        makes, or None where the data is needed to tell.
    """
    used = [e for e in effects if classed & set(e)]
    if not used:
        return {}
    typed = _unformatted_rows(t)
    names = [w.upper() for w in words if "*" not in w]
    names += [n for e in effects for n in e]
    names += classed
    if (
        typed is None
        or any(len(e) > 1 for e in used)
        or t.names("freq")
        or t.names("weight")
        or t.names("by")
        or any(row.get(n) is None for row in typed for n in names)
    ):
        return None
    return {e[0]: len({row[e[0]] for row in typed}) for e in used}


def _unformatted_rows(t: _Table) -> list[dict[str, float | str | None]] | None:
    """The typed rows of the input, where no format joins their values.

    Args:
        t: The table being put together.

    Returns:
        The rows, or None where the step or the input does not allow them.
    """
    typed = typed_input(t.step)
    if typed is None or any(
        re.search(r"\bformat\b", s, re.I)
        for s in [*t.step.statements, typed.labelled]
    ):
        return None
    return typed.rows


def _glmmod_parameters(t: _Table) -> None:
    """The columns of OUTPARM=: _COLNUM_, EFFNAME, and each CLASS variable.

    Args:
        t: The table being put together.
    """
    classed = t.names("class")
    t.add("_COLNUM_")
    t.add("EFFNAME")
    for name in classed:
        t.add(name, [name])


# -- the others


def _score(t: _Table) -> None:
    """OUT=: the input, or the ID variables, and one column for each score.

    Each score is named by the values of _NAME_ or _MODEL_ in the SCORE=
    data set.

    Args:
        t: The table being put together.
    """
    if identified := t.names("id"):
        t.copy(identified)
    else:
        _input(t)
    scores = _scores(t)
    if scores is None:
        t.note("the score columns, which the rows of the SCORE= data set name")
        return
    listed = [n.upper() for n in t.names("var")]
    # without VAR, the variables of the coefficients that DATA= has
    held = None if listed else t.step.shape(t.source)
    if not listed and held is None:
        t.note("which columns each score reads is not known")
    among = listed or [n.upper() for n in held or []]
    by = {n.upper() for n in t.names("by")}
    for name, coefficients in scores.items():
        if name.upper() in t.columns:
            t.note(
                f"a score is named {name.upper()}, as a column of DATA= is, "
                "and what SAS then calls it is not stated"
            )
            continue
        used = {n.upper() for n in coefficients} - by
        t.add(name, [n for n in among if n in used])


def _score_table(t: _Table) -> str | None:
    """The SCORE= data set as the step names it, with what follows it.

    Args:
        t: The table being put together.

    Returns:
        The text from the data set name on, or None where SCORE= is absent.
    """
    given = option_at(t.step.statements[0], "score")
    return given and t.step.statements[0][given.end() :]


def _scores(t: _Table) -> Scores | None:
    """The score columns that the rows of the SCORE= data set name.

    Args:
        t: The table being put together.

    Returns:
        The scores, each with the variables whose coefficients it uses, or
        None where the SCORE= data set cannot be read.
    """
    text = _score_table(t)
    # options on the SCORE= table may leave rows out
    if not text:
        return None
    found = re.match(r"\s*(?:work\.)?(\w+)(?![\w.])", text, re.I)
    if not found or text[found.end() :].lstrip().startswith("("):
        return None
    kind = (t.option("type") or "").strip("'\"")
    return score_columns(t.step.before, found[1], kind, t.flag("predict"))


def _distance(t: _Table) -> None:
    """Adds OUT= of PROC DISTANCE: the copied columns and a distance column.

    There is one distance column for each observation or ID value.

    Args:
        t: The table being put together.
    """
    t.copy([n for word in ("copy", "id", "freq") for n in t.names(word)])
    t.copy(t.names("weight"))
    names, reads = _distance_names(t), _distance_reads(t)
    if names is None or reads is None:
        t.note("one distance column for each observation, or ID value")
        return
    for name in names:
        t.add(name, [*reads, *t.names("weight")])


def _distance_names(t: _Table) -> list[str] | None:
    """Dist1 to Distn, or the ID values, after PREFIX= where it is given.

    Args:
        t: The table being put together.

    Returns:
        The names of the distance columns, or None where they are not known.
    """
    rows = _unformatted_rows(t)
    ids = t.names("id")
    if rows is None or t.names("by") or t.names("freq") or t.flag("stdonly"):
        return None
    prefix = t.option("prefix")
    if not ids:
        return [f"{prefix or 'Dist'}{i}" for i in range(1, len(rows) + 1)]
    values = [row.get(ids[0].upper()) for row in rows]
    if len(ids) > 1 or not all(isinstance(v, str) for v in values):
        return None
    names = [f"{prefix or ''}{v}" for v in values]
    distinct = {n.upper() for n in names} - t.columns.keys()
    if len(distinct) != len(names) or not all(
        re.fullmatch(r"[A-Za-z_]\w{0,31}", n) for n in names
    ):
        return None
    return names


def _distance_reads(t: _Table) -> list[str] | None:
    """The variables of `var level(variables / options) ...`.

    Args:
        t: The table being put together.

    Returns:
        The variables the VAR statement names, or None where they cannot be
        written out or there are none.
    """
    reads: list[str] = []
    for statement in t.step.statements[1:]:
        if first_word(statement) != "var":
            continue
        for listed in re.findall(r"\w+\s*\(([^()/]*)[^()]*\)", statement):
            found = written_out(listed)
            if found is None:
                return None
            reads += [n.upper() for n in found]
    return reads or None


def _plan(t: _Table) -> None:
    """The factors of the last FACTORS statement, and the treatments.

    Args:
        t: The table being put together.
    """
    for word in ("factors", "treatments"):
        text = t.statement(word).split("/")[0]
        # `factor=levels of n <selection>`; the selection words are no factor
        for name in re.findall(r"([A-Za-z_]\w*)\s*=", text):
            t.add(name)
    if data := option_at(t.request, "data"):
        _plan_data(t, output_table(t.request[data.end() :]))


def _plan_data(t: _Table, table: tuple[Name, Options, str] | None) -> None:
    """With DATA=, OUT= has the columns of that data set.

    The plan gives new values to those named as a factor, or paired with
    one as ``variable=factor``.

    Args:
        t: The table being put together.
        table: The data set that DATA= names, as ``output_table`` reads it,
            or None where there is none.
    """
    factors = list(t.columns)
    renamed = {
        variable.upper(): factor.upper()
        for variable, factor in re.findall(
            r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)",
            _outside_brackets(t.request),
        )
        if factor.upper() in factors and variable.lower() != "out"
    }
    planned = [f for f in factors if f not in renamed.values()] + list(renamed)
    names = table and t.step.shape(table[0])
    t.columns = {}
    if not names:
        t.note("the columns of the DATA= of OUTPUT, which are not listed")
        for name in planned:
            t.add(name)
        return
    t.source = table[0]
    for name in names:
        if name.upper() in planned:
            t.add(name, [name.upper()], "plan")
        else:
            t.copy([name])


_TPSPLINE_PREFIXES = {
    "pred": "P",
    "std": "STD",
    "resid": "R",
    "r": "R",
    "lclm": "LCLM",
    "uclm": "UCLM",
    "adiag": "ADIAG",
    "coef": "COEF",
}


def _tpspline_model(t: _Table) -> tuple[list[str], list[str]] | None:
    """The dependents, and the regression and smoothing variables.

    Args:
        t: The table being put together.

    Returns:
        The dependents, and the variables that the model reads; None where
        the MODEL statement cannot be read.
    """
    found = re.match(
        r"\s*([^=]*)=\s*(?:([^()/]*))?(?:\(([^)]*)\))?",
        t.statement("model"),
    )
    dependents = found and written_out(found[1])
    if not found or not dependents:
        t.note("the MODEL statement of PROC TPSPLINE cannot be read")
        return None
    reads = f"{found[2] or ''} {found[3] or ''}".upper().split()
    return [n.upper() for n in dependents], reads


def _tpspline_made(t: _Table, known: str) -> Iterator[tuple[str, str]]:
    """Each statistic column the statement asks for, with its dependent.

    Args:
        t: The table being put together.
        known: The keywords that the statement may ask for.

    Yields:
        The column name, and the dependent it is a statistic of.
    """
    model = _tpspline_model(t)
    if model is None:
        return
    asked = [
        w
        for w in option_names(t.request)
        if w not in ("output", "score", "out", "data")
    ]
    for word in asked or ["pred"]:
        if word not in known.split():
            t.note(f"the keyword {word.upper()} is not known")
        elif word == "coef" and len(model[0]) > 1:
            t.note("COEF takes one dependent variable")
        else:
            for name in model[0]:
                yield f"{_TPSPLINE_PREFIXES[word]}_{name}", name


def _tpspline_output(t: _Table) -> None:
    """The OUT= table of PROC TPSPLINE: the input, and each statistic.

    Args:
        t: The table being put together.
    """
    _input(t)
    for made, dependent in _tpspline_made(t, " ".join(_TPSPLINE_PREFIXES)):
        model = _tpspline_model(t)
        assert model, "a statistic comes only from a MODEL that was read"
        reads = model[1]
        t.add(made, [dependent, *reads, *t.behind()])


def _tpspline_score(t: _Table) -> None:
    """Adds SCORE OUT=: the SCORE data set, and the statistics of the model.

    The model is the one that DATA= of the PROC statement fitted.

    Args:
        t: The table being put together.
    """
    fitted = t.source
    given = t.option("data", t.request)
    scored = output_table(given) if given else None
    if not scored:
        t.note("the DATA= of the SCORE statement cannot be read")
        return
    t.source = scored[0]
    _input(t)
    beside = {}
    for made, dependent in _tpspline_made(t, "pred std uclm lclm"):
        model = _tpspline_model(t)
        assert model, "a statistic comes only from a MODEL that was read"
        reads = model[1]
        t.add(made, reads)
        beside[made.upper()] = [
            (column, made.split("_")[0].lower())
            for column in dict.fromkeys([dependent, *reads, *t.behind()])
        ]
    t.beside = [(fitted, beside)]


_SELECTIONS = {"srs", "sys", "seq", "urs", "pps"}


def _surveyselect(t: _Table) -> None:
    """The OUT= table of PROC SURVEYSELECT, with the columns its options add.

    Args:
        t: The table being put together.
    """
    method = (t.option("method|m") or "srs").lower()
    strata = bool(t.names("strata"))
    size = t.names("size")
    reads = [*t.names("strata"), *size]
    if method not in _SELECTIONS:
        t.note(f"the columns METHOD={method.upper()} adds are not known")
    if t.names("id"):
        t.copy([*t.names("id"), *t.names("strata"), *size])
        t.copy(t.names("control"))
    else:
        _input(t)
    if method == "urs":
        t.add("NumberHits", reads)
    weighted = strata or method == "pps" or t.flag("stats")
    if weighted:
        hits = "ExpectedHits" if method == "urs" else "SelectionProb"
        t.add(hits, reads)
        t.add("SamplingWeight", reads)
    if t.flag("outseed"):
        t.add("InitialSeed")
    if t.flag("outall"):
        t.add("Selected", reads)
    if t.option("reps|rep"):
        t.add("Replicate")
    if t.flag("certsize"):
        t.add("Certain", reads)
    if t.flag("minsize") or t.flag("maxsize"):
        t.add("AdjustedSize", reads)
    if t.flag("jtprobs"):
        t.add("Unit", reads)
        t.note("how many joint probability columns depends on the data")
    _allocation(t, reads)


def _allocation(t: _Table, reads: list[str]) -> None:
    """What the options of STRATA add.

    Args:
        t: The table being put together.
        reads: The input columns that the added columns read.
    """
    options = t.statement("strata").partition("/")[2].strip()
    if re.fullmatch(r"alloc\s*=\s*prop(ortional)?", options, re.I):
        for (
            name
        ) in "Total AllocProportion SampleSize ActualProportion".split():
            t.add(name, reads)
    elif options:
        t.note("what the options of STRATA add to the columns is not known")


def _corresp(t: _Table) -> None:
    """The OUT= or OUTC= table of PROC CORRESP.

    Args:
        t: The table being put together.
    """
    identified = t.names("id")
    names = t.names("var")
    t.add("_TYPE_")
    if identified:
        t.copy(identified)
    else:
        t.add("_NAME_", names)
    reads = [*names, *identified, *t.behind()]
    for name in ("Quality", "Mass", "Inertia", "Best"):
        t.add(name, reads)
    given = t.option("dimens")
    if not names:
        t.note("how many dimensions there are depends on the data")
        return
    number = min(
        int(given) if given and given.isdigit() else 2, len(names) - 1
    )
    for i in range(1, number + 1):
        for prefix in ("Dim", "Contr", "SqCos", "Best"):
            t.add(f"{prefix}{i}", reads)


def _fastclus_out(t: _Table) -> None:
    """The OUT= table of PROC FASTCLUS: the input, and the cluster columns.

    Args:
        t: The table being put together.
    """
    _input(t)
    reads = [*t.variables(), *t.behind()]
    t.add(t.option("cluster") or "CLUSTER", reads)
    t.add("DISTANCE", reads)
    if t.flag("impute"):
        t.add("_IMPUTE_", reads)


def _fastclus_means(t: _Table) -> None:
    """The MEAN= and OUTSEED= tables of PROC FASTCLUS, with their statistics.

    Args:
        t: The table being put together.
    """
    if t.names("id"):
        t.note("whether MEAN= and OUTSEED= hold the ID variable is not known")
    reads = [*t.variables(), *t.behind()]
    t.add(t.option("cluster") or "CLUSTER", reads)
    if frequency := t.names("freq"):
        t.copy(frequency)
    else:
        t.add("_FREQ_", reads)
    t.copy(t.names("weight"))
    # least squares is LEAST=2, and the default
    scale = t.option("least|l") not in (None, "2")
    spread = "_SCALE_" if scale else "_RMSSTD_"
    for name in (spread, "_RADIUS_", "_NEAR_", "_GAP_"):
        t.add(name, reads)
    _statistics()(t)


def _fastclus_statistics(t: _Table) -> None:
    """The OUTSTAT= table of PROC FASTCLUS.

    Args:
        t: The table being put together.
    """
    t.add("_TYPE_")
    t.add(t.option("cluster") or "CLUSTER", [*t.variables(), *t.behind()])
    _statistics()(t)
    t.add("OVER_ALL", [*t.variables(), *t.behind()])


def _stdize_out(t: _Table) -> None:
    """The OUT= table of PROC STDIZE: the input, with notes on its prefixes.

    Args:
        t: The table being put together.
    """
    _input(t)
    if t.flag("oprefix") or t.flag("sprefix"):
        t.note("the names that OPREFIX= and SPREFIX= give are not listed")


def _prinqual(t: _Table) -> None:
    """The OUT= table of PROC PRINQUAL: a column for each TRANSFORM variable.

    Args:
        t: The table being put together.
    """
    names: list[str] = []
    for statement in t.step.statements[1:]:
        if first_word(statement) != "transform":
            continue
        for listed in re.findall(r"\w+\s*\(([^()/]*)[^()]*\)", statement):
            found = written_out(listed)
            if found is None:
                t.note("a TRANSFORM list of PROC PRINQUAL cannot be read")
            names += [n.upper() for n in found or []]
    t.add("_TYPE_")
    t.add("_NAME_")
    for name in names:
        t.add(name, [name, *t.behind()])
    if not t.flag("replace"):
        prefix = t.option("tprefix") or "T"
        for name in names:
            t.add(f"{prefix}{name}", [name, *names, *t.behind()])
    t.copy(t.names("id"))
    for word in ("mdpref", "scores", "cor", "correlations"):
        if t.flag(word):
            t.note(f"what {word.upper()} adds to the columns is not known")


def _tree(t: _Table) -> None:
    """The OUT= table of PROC TREE: the node and parent columns.

    Args:
        t: The table being put together.
    """
    node = t.names("name") or ["_NAME_"]
    parent = t.names("parent") or ["_PARENT_"]
    t.copy([*(t.names("id") or node), *t.names("copy")])
    t.add("CLUSTER", [*node, *parent])
    t.add("CLUSNAME", [*node, *parent])


def _krige_variables(t: _Table) -> tuple[list[str], list[str], list[str]]:
    """The VAR= of the predictions, and the x and y coordinates.

    Args:
        t: The table being put together.

    Returns:
        The predicted variables, and the x and then the y coordinates.
    """
    predicted, x, y = (
        [
            n.upper()
            for s in t.step.statements[1:]
            if first_word(s) in words
            for n in re.findall(rf"\b(?:{option})\s*=\s*(\w+)", s, re.I)
        ]
        for words, option in (
            (("predict", "pred", "p"), "var"),
            (("coordinates", "coord"), "xc|xcoord"),
            (("coordinates", "coord"), "yc|ycoord"),
        )
    )
    return predicted, x, y


def _krige2d(t: _Table) -> None:
    """The OUTEST= table of PROC KRIGE2D.

    Args:
        t: The table being put together.
    """
    predicted, x, y = _krige_variables(t)
    for name in ("GXC", "GYC", "LABEL", "VARNAME"):
        t.add(name)
    for name in ("ESTIMATE", "STDERR", "NPOINTS"):
        t.add(name, [*predicted, *x, *y])


def _krige2d_neighbours(t: _Table) -> None:
    """OUTNBHD=: a row for each data point near each grid point.

    Without an ID statement, ID is the observation number.

    Args:
        t: The table being put together.
    """
    predicted, x, y = _krige_variables(t)
    for name in ("GXC", "GYC", "LABEL", "VARNAME"):
        t.add(name)
    t.add("ID", t.names("id"))
    for name in ("NPOINTS", "RADIUS"):
        t.add(name, [*predicted, *x, *y])
    for name, reads in (("VALUE", predicted), ("XC", x), ("YC", y)):
        t.add(name, reads)


def _sim2d(t: _Table) -> None:
    """The OUTSIM= table of PROC SIM2D.

    Args:
        t: The table being put together.
    """
    simulated = re.findall(r"\bvar\s*=\s*(\w+)", t.statement("simulate"), re.I)
    labels = [] if t.flag("narrow") else ["LABEL", "VARNAME"]
    for name in (*labels, "_ITER_", "GXC", "GYC"):
        t.add(name)
    t.add("SVALUE", [n.upper() for n in simulated])


# the column that holds the value of an option, by the option
_SOLUTION = {
    "k": "_K_",
    "dk": "_DK_",
    "ck": "_CK_",
    "r": "_R_",
    "dr": "_DR_",
    "cr": "_CR_",
    "cascade|casc": "_CASCAD_",
    "method|met|m": "_METHOD_",
}


def _modeclus(t: _Table) -> None:
    """The OUT= table of PROC MODECLUS.

    Args:
        t: The table being put together.
    """
    _input(t)
    reads = [*t.variables(), *t.behind()]
    for option, name in _SOLUTION.items():
        if t.option(option):
            t.add(name)
    for option, name in (("join", "_NJOIN_"), ("local", "_LOCAL_")):
        if t.flag(option):
            t.add(name, reads)
    if not t.names("id"):
        t.add("_OBS_")
    t.add(t.option("density") or "DENSITY", reads)
    t.add(t.option("cluster") or "CLUSTER", reads)


def _imputed(t: _Table) -> None:
    """Adds the OUT= table of PROC MI: the input, and _Imputation_.

    _Imputation_ is left out unless NIMPUTE= is 0 or 1.

    Args:
        t: The table being put together.
    """
    given = t.option("nimpute")
    if given == "0":
        t.note("whether PROC MI writes OUT= with NIMPUTE=0 is not known")
    if given not in ("0", "1"):
        t.add("_Imputation_")
    _input(t)


_FORMAT_COLUMNS = (
    "FMTNAME START END LABEL MIN MAX DEFAULT LENGTH FUZZ PREFIX MULT FILL "
    "NOEDIT TYPE SEXCL EEXCL HLO DECSEP DIG3SEP DATATYPE LANGUAGE"
)


class _Procedure(NamedTuple):
    """The output tables of one procedure, and what changes no column.

    The tables are keyed by a PROC option, or by ``statement.option``.
    ``harmless`` lists PROC options that change no column; ``statements``
    lists statements that change none.
    """

    # `option` of the PROC statement, or `statement.option` -> the parts
    tables: dict[str, tuple[Part, ...]]
    harmless: str = ""  # PROC options that change no column
    statements: str = ""  # statements that change no column


def _procedure(
    harmless: str = "", statements: str = "", **tables: tuple[Part, ...]
) -> _Procedure:
    """A procedure, from the parts of each table it writes.

    Args:
        harmless: The PROC options that change no column.
        statements: The statements that change no column, besides the BY,
            WEIGHT, FREQ and ID ones.
        **tables: The parts of each table, keyed by its option, or by
            ``statement__option`` where the statement names it.

    Returns:
        The procedure.
    """
    named = " ".join(key.rpartition("__")[2] for key in tables)
    return _Procedure(
        {key.replace("__", "."): parts for key, parts in tables.items()},
        f"data noprint short simple nosimple plot plots {named} {harmless}",
        f"by var weight freq id {statements}",
    )


_TYPE_NAME = (_fixed("_TYPE_"), _named("_NAME_"), _statistics())
_PARTIALLED = (*_TYPE_NAME[:2], _statistics(partialled=True))


def _seed(t: _Table) -> None:
    """Adds the Seed column where OUTSEED is asked for.

    Args:
        t: The table being put together.
    """
    if t.flag("outseed"):
        t.add("Seed")


_PROCEDURES: dict[str, _Procedure] = {
    "SCORE": _procedure("score type predict residual nostd", out=(_score,)),
    "REG": _procedure(
        "covout outsscp outest all corr simple usscp singular alpha "
        "lineprinter tableout outseb outstb outvif pcomit ridge rsquare "
        "adjrsq edf press",
        "model output code plot test restrict mtest add delete refit paint "
        "reweight print",
        outest=(_reg_estimates,),
        outsscp=(_reg_sscp,),
        output__out=(
            _input,
            _keywords(
                "p predicted r residual student rstudent stdp stdi stdr lclm "
                "uclm lcl ucl cookd h press dffits covratio",
                _reg_reads,
            ),
        ),
    ),
    "LOGISTIC": _procedure(
        "descending des order namelen simple outest covout outmodel inmodel "
        "alpha rorder nocov multipass",
        "model class output score code contrast effectplot estimate exact "
        "lsmeans nloptions oddsratio roc roccontrast strata test units",
        outest=(_logistic_estimates,),
        model__outroc=(_logistic_roc,),
        score__out=(_logistic_scored,),
        output__out=(
            _input,
            _keywords(
                f"{_PREDICTIONS} reschi resdev difchisq difdev c cbar h "
                "reslik resraw",
                _logistic_reads,
            ),
            _logistic_level,
        ),
    ),
    "GLMMOD": _procedure(
        "outparm outdesign prefix namelen zerobased order",
        "class model",
        outdesign=(_glmmod_design, _glmmod_passes),
        outparm=(_glmmod_parameters, _glmmod_passes),
    ),
    "DISTANCE": _procedure(
        "out method shape undef prefix nostd mult add nomiss replace reponly "
        "absent vardef fuzz initial norm rankscore snorm stdonly",
        "copy",
        out=(_distance,),
    ),
    "PLAN": _procedure(
        "seed ordered",
        "factors treatments output",
        output__out=(_plan,),
    ),
    "SIM2D": _procedure(
        "outsim narrow",
        "coordinates simulate mean grid restrict",
        outsim=(_sim2d,),
    ),
    "SIMNORMAL": _procedure(
        "numreal numr nr seed seedby outseed",
        "cond condition",
        out=(_fixed("Rnum"), _statistics(), _seed),
        outsim=(_fixed("Rnum"), _statistics(), _seed),
    ),
    "ACECLUS": _procedure(
        "out outstat proportion percent p threshold t metric n converge "
        "maxiter prefix method mpairs m absolute initial singular sing",
        "",
        out=(_input, _numbered("Can", "n")),
        outstat=_TYPE_NAME,
    ),
    "PRINCOMP": _procedure(
        "out outstat n prefix std standard cov covariance noint vardef "
        "singular sing parprefix pprefix rprefix",
        "partial",
        out=(_input, _residuals, _numbered("Prin", "n")),
        outstat=_PARTIALLED,
    ),
    "FACTOR": _procedure(
        "out outstat method m nfactors nfact n rotate r priors score corr "
        "scree ev residuals res reorder msa all mineigen min proportion "
        "percent p prefix cov covariance heywood ultraheywood flag fuzz "
        "nplots se nobs round preplot prerotate maxiter converge parprefix",
        "priors partial pathdiagram",
        out=(
            _input,
            _residuals,
            _numbered(
                "Factor",
                "nfactors|nfact|n",
                counted=False,
                criteria="mineigen|min|proportion|percent|p",
            ),
        ),
        outstat=_PARTIALLED,
    ),
    "VARCLUS": _procedure(
        "outstat outtree maxclusters maxc minclusters minc proportion "
        "percent maxeigen centroid hierarchy corr cov noint summary trace "
        "maxiter maxsearch random initial vardef",
        "seed",
        outstat=(
            _fixed("_NCL_ _TYPE_"),
            _named("_NAME_"),
            _statistics(),
        ),
        outtree=(_data_decides("the columns of OUTTREE= of PROC VARCLUS"),),
    ),
    "PRINQUAL": _procedure(
        "out n cov covariance tstandard tst replace method tprefix maxiter "
        "converge singular monotone standard correlations scores mdpref "
        "refresh",
        "transform",
        out=(_prinqual,),
    ),
    "FASTCLUS": _procedure(
        "out mean outseed outstat maxclusters maxc radius r replace random "
        "seed maxiter converge conv drift nomiss list distance dist delete "
        "strict least l impute summary cluster clusterlabel vardef instat "
        "bins hc hp irls",
        out=(_fastclus_out,),
        mean=(_fastclus_means,),
        outseed=(_fastclus_means,),
        outstat=(_fastclus_statistics,),
    ),
    "STDIZE": _procedure(
        "out outstat method add mult missing nomiss reponly replace pstat "
        "pctlmtd pctlpts pctldef vardef nmarkers norm snorm fuzz keeplen "
        "unstd unstdize oprefix sprefix",
        "location scale",
        out=(_stdize_out,),
        outstat=(_fixed("_TYPE_"), _statistics()),
    ),
    "STANDARD": _procedure(
        "out mean m std s replace vardef exclnpwgt print",
        out=(_input,),
    ),
    "TPSPLINE": _procedure(
        statements="model output score",
        output__out=(_tpspline_output,),
        score__out=(_tpspline_score,),
    ),
    "SURVEYSELECT": _procedure(
        "out method m seed n sampsize samprate rate stats outseed outall "
        "reps rep outsort outhits minsize maxsize certsize jtprobs",
        "strata size control",
        out=(_surveyselect,),
    ),
    "CORRESP": _procedure(
        "out outc dimens all cellchi2 deviation expected observed rp cp mca "
        "benzecri greenacre profile binary cross print",
        "",
        out=(_corresp,),
        outc=(_corresp,),
    ),
    "TREE": _procedure(
        "out nclusters ncl n level height dissimilar similar root sort "
        "descending spaces horizontal vertical",
        "name parent copy",
        out=(_tree,),
    ),
    "KRIGE2D": _procedure(
        "outest outnbhd singularmsg idglobal idnum",
        "coordinates coord predict pred p model grid restrict nlofit",
        outest=(_krige2d,),
        outnbhd=(_krige2d_neighbours,),
    ),
    "MODECLUS": _procedure(
        "out method met m r k cr dr ck dk all list neighbor cluster density "
        "dock join test early maxclusters maxc mode power standard std "
        "threshold thr cascade casc local",
        out=(_modeclus,),
    ),
    "MI": _procedure(
        "out seed nimpute simple minimum maximum round alpha mu0 theta0 "
        "singular minmaxiter",
        "em mcmc monotone fcs transform class mnar",
        out=(_imputed,),
        em__outem=(_fixed("_TYPE_"), _named("_NAME_"), _statistics()),
    ),
    "FORMAT": _procedure(
        "cntlout cntlin library lib fmtlib page maxlablen maxselen",
        "value invalue picture select exclude",
        cntlout=(_fixed(_FORMAT_COLUMNS),),
    ),
}

# statements that are no part of the procedure
_GLOBAL = frozenset(
    "proc run quit ods label format informat where attrib length".split()
)


_PROCEDURES["SIMNORM"] = _PROCEDURES["SIMNORMAL"]
# the options that name a table, by procedure
TABLE_OPTIONS = {
    name: {key.rpartition(".")[2] for key in procedure.tables}
    for name, procedure in _PROCEDURES.items()
}


def _by(t: _Table) -> None:
    """The BY variables.

    Where the input of PROC SCORE lacks all of them they come from the
    SCORE= data set, and where it lacks some SAS stops.

    Args:
        t: The table being put together.
    """
    names = t.names("by")
    held = t.step.shape(t.source) if t.step.proc == "SCORE" else None
    has = None if held is None else {n.upper() for n in held}
    absent = [] if has is None else [n for n in names if n not in has]
    if not absent:
        t.copy(names)
    elif len(absent) < len(names):
        t.stops = stops_at_by(t.step.proc, "DATA=")
    elif found := output_table(_score_table(t) or ""):
        for name in names:
            t.add(name)
        t.beside = [(found[0], {n.upper(): [(n, n)] for n in names})]


# -- PROC REG and LOGISTIC, `ods output ParameterEstimates=`


def _strangers(step: ProcStep, procedure: _Procedure) -> list[str]:
    """The statements of the step that are not known.

    Args:
        step: The procedure step.
        procedure: The procedure, which says which statements change nothing.

    Returns:
        The first word of each statement that is not known, in order.
    """
    statements = procedure.statements.split()
    return [
        word
        for s in step.statements[1:]
        if (word := first_word(_LABEL.sub("", s) or s)) not in statements
        and word not in _GLOBAL
        and not is_global(s)
        and word[:1].isalpha()
    ]


def _estimates(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """Reads ParameterEstimates: the effects, then `DF` and `Estimate`.

    The effects come from the variables of MODEL.

    Where the data or a later statement may choose the regressors, only the
    response and the weights are sure.

    Args:
        step: The procedure step, which may ask for ParameterEstimates.

    Yields:
        The table that ParameterEstimates names, with its report.
    """
    text = step.ods.get("parameterestimates")
    found = output_table(text) if text else None
    if not found or step.proc not in ("REG", "LOGISTIC"):
        return
    table = _Table(step, step.source, "")
    models = [
        statement
        for s in step.statements[1:]
        if first_word(statement := _LABEL.sub("", s)) == "model"
    ]
    options = [
        _RESPONSE.sub(r"\1", s).partition("=")[2].partition("/")[2]
        for s in models
    ]
    selections = [
        (table.option("selection", o) or "none").lower() for o in options if o
    ]
    # no table is made from a fit of this data
    if (
        table.option("inmodel")
        or table.flag("exactonly")
        or {"rsquare", "adjrsq", "cp"} & set(selections)
    ) or any(
        table.flag(word, text)
        for word in ("noprint", "nofit")
        for text in [step.statements[0], *options]
        if text
    ):
        return
    words = {first_word(_LABEL.sub("", s) or s) for s in step.statements[1:]}
    chosen = (
        words & {"add", "delete", "effect"}
        or (step.proc == "LOGISTIC" and len(models) > 1)
        or set(selections) - {"n", "none"}
    )
    if step.proc == "REG":
        fitted = _models(table)
        response, effects = fitted.dependents, fitted.regressors
    else:
        response, effects, _ = _logistic_model(table)
    if chosen:
        effects = []
        table.note("which regressors feed the estimates is not known")
    for word in sorted(words & {"strata", "reweight"}):
        table.note(f"the {word.upper()} statement may feed the estimates too")
    reads = [*effects, *response, *table.behind()]
    if has_prefix(reads):
        table.note("the variables of MODEL cannot be written out")
        return
    table.add("Variable")
    table.add("DF", reads)
    table.add("Estimate", reads)
    procedure = _PROCEDURES[step.proc]
    if "by" in words:
        _by(table)
    for stranger in dict.fromkeys(_strangers(step, procedure)):
        table.note(
            f"what the {stranger.upper()} statement of PROC {step.proc} "
            "does to the columns is not known"
        )
    table.note("the other columns of ParameterEstimates are not listed")
    report = report_of(
        step,
        table.columns,
        found[1],
        frozenset(procedure.harmless.split()),
        step.qualified.get("parameterestimates", ""),
        "; ".join(table.notes),
    )
    if report:
        yield found[0], report


def read_procedure(step: ProcStep) -> Iterator[tuple[Name, Report]]:
    """The output tables that one procedure step writes, each with its report.

    A procedure that is not known writes none.

    Args:
        step: The procedure step.

    Yields:
        Each output table, with the report of the columns it has.
    """
    procedure = _PROCEDURES.get(step.proc)
    if procedure is None:
        return
    yield from _estimates(step)
    statements = procedure.statements.split()
    strangers = _strangers(step, procedure)
    for key, parts in procedure.tables.items():
        word, _, option = key.rpartition(".")
        asking = (
            [s for s in step.statements[1:] if first_word(s) == word]
            if word
            else step.statements[:1]
        )
        for statement in asking:
            out = option_at(statement, option)
            found = out and output_table(statement[out.end() :])
            if not found:
                continue
            table = _Table(step, step.source, statement if word else "")
            for part in parts:
                part(table)
            if "by" in statements:
                _by(table)
            for stranger in dict.fromkeys(strangers):
                table.note(
                    f"what the {stranger.upper()} statement of PROC "
                    f"{step.proc} does to the columns is not known"
                )
            read = step._replace(source=table.source)
            known = frozenset(procedure.harmless.split())
            # an option that is not known may make the name that is kept
            if known.issuperset(head_options(read)):
                _copy_kept(table, found[1].keep)
            report = report_of(
                read,
                table.columns,
                found[1],
                known,
                more="; ".join(table.notes),
            )
            if report:
                report.beside, report.stops = table.beside, table.stops
                yield found[0], report
