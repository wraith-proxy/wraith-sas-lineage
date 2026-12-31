"""PROC SCORE's score columns: the `_NAME_` values of the rows asked for.

The values are `_NAME_`, or `_MODEL_` where there is no `_NAME_`. They sit in
the rows of the SCORE= table whose `_TYPE_` is the one asked for. The variables
whose coefficients each of them uses are listed too. They are known where the
last step to make that table types the rows in, or is a PROC REG or FACTOR
whose rows are named by the step itself, and nothing later can have changed it.
"""

from __future__ import annotations

import re

from sas_lineage.parser.extractors.var_lists import written_out
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.typed_values import ROWS_LEFT_OUT, only_read

_STATEMENT = re.compile(r"""(?:'[^']*'|"[^"]*"|[^;'"])+""")
_STEP = re.compile(r"(?:data|proc)\b(?!\s*=)", re.I)
# statements that may set the width of a name; only `length` is followed
_WIDENS = frozenset("format informat attrib".split())
_LENGTHS = re.compile(r"((?:[A-Za-z_]\w*\s+)+)(\$\s*)?(\d+)\.?\s*")
# rows of these types score where TYPE= is not given
_DEFAULT_TYPES = frozenset({"SCORE", "USCORE"})
_NAME = re.compile(r"[A-Za-z_]\w*")
_LITERAL = re.compile(
    r"""([A-Za-z_]\w*)\s*=\s*('[^']*'|"[^"%&]*"|-?\d*\.?\d+|\.)"""
)


Scores = dict[str, list[str]]
"""Each score column, with the variables whose coefficients it uses."""


def score_columns(
    program: str, name: str, kind: str, predict: bool
) -> Scores | None:
    """Variables that PROC SCORE takes from a WORK table.

    Gives None where rows are left out, the table's making step is not found,
    or later code may change the table.

    Args:
        program: the SAS code of the job, as it stands, with comments blanked.
        name: the name of the WORK table, without its WORK. libref.
        kind: the TYPE= value, or empty where none is given.
        predict: whether the PREDICT option is set, which treats a coefficient
            of -1 as 0.

    Returns:
        the variables each score takes, keyed by score name, or None where the
        code does not settle them.
    """
    code = blank_comments(program, statement_start=True)
    if ROWS_LEFT_OUT.search(code):
        return None
    steps: list[list[str]] = [[]]
    for found in _STATEMENT.finditer(code):
        if statement := found[0].strip():
            if _STEP.match(statement):
                steps.append([])
            steps[-1].append(statement)
    table = rf"(?:work\.)?{re.escape(name)}(?![\w.])"
    makes = re.compile(
        rf"\A\s*data\b[^/]*?(?<![\w.=]){table}"
        rf"|\bout\w*\s*=\s*{table}|\bcreate\s+table\s+{table}",
        re.I,
    )
    last = next(
        (
            i
            for i in reversed(range(len(steps)))
            if any(makes.search(s) for s in steps[i])
        ),
        None,
    )
    if last is None:
        return None
    # to be the SCORE= table of a step is to be read
    scored = re.compile(rf"\bscore\s*=\s*{table}", re.I)
    later = [scored.sub("", s) for step in steps[last + 1 :] for s in step]
    step = steps[last]
    if any("%" in s for s in [*step, *later]) or not only_read(later, name):
        return None
    head = step[0].lower().split()
    kinds = {kind.upper()} if kind else _DEFAULT_TYPES
    if head[0] == "data":
        return _typed(step, kinds, predict)
    if head[:2] == ["proc", "reg"] and re.search(
        rf"\boutest\s*=\s*{table}", step[0], re.I
    ):
        estimates = {"PARMS"}  # codespell:ignore
        return _regression(step, predict) if kinds == estimates else None
    if head[:2] == ["proc", "factor"] and re.search(
        rf"\boutstat\s*=\s*{table}", step[0], re.I
    ):
        return _factors(step) if "SCORE" in kinds else None
    return None


def _regression(step: list[str], predict: bool) -> Scores | None:
    """Reads the scores a PROC REG OUTEST table gives.

    Args:
        step: the statements of the PROC REG step, the first being the PROC
            statement.
        predict: whether the PREDICT option is set, which leaves the dependent
            variable out.

    Returns:
        the variables each model's scores use, keyed by model label, or None.
    """
    # with COVOUT the table has a _NAME_, which names the scores instead
    if re.search(r"\bcovout\b", step[0], re.I):
        return None
    scores: Scores = {}
    for statement in step:
        found = re.match(
            r"(?:([A-Za-z_]\w*)\s*:\s*)?model\b([^=]*)=([^/]*)",
            statement,
            re.I,
        )
        if not found:
            continue
        label, dependents, regressors = found.groups()
        of = written_out(f"{'' if predict else dependents} {regressors}")
        if of is None or len(dependents.split()) != 1:
            return None
        scores[label or f"MODEL{len(scores) + 1}"] = list(dict.fromkeys(of))
    return scores or None


def _factors(step: list[str]) -> Scores | None:
    """Reads the scores a PROC FACTOR OUTSTAT table gives.

    Args:
        step: the statements of the PROC FACTOR step, the first being the PROC
            statement.

    Returns:
        the variables each factor's score uses, keyed by factor name, or None.
    """
    head = step[0]
    asked = re.sub(r"\w+\s*=\s*(\([^)]*\)|[^\s()]+)", " ", head)
    count = re.search(r"\b(?:nfactors|nfact|n)\s*=\s*(\d+)", head, re.I)
    other = re.search(
        r"\b(?:mineigen|min|proportion|percent|p)\s*=", head, re.I
    )
    stated = [s for s in step if s.lower().startswith("var ")]
    reads = written_out(stated[-1][3:]) if stated else None
    if (
        not re.search(r"\bscore\b", asked, re.I)
        or not count
        or other
        or reads is None
        or not 0 < int(count[1]) <= len(reads)
    ):
        return None
    prefix = re.search(r"\bprefix\s*=\s*(\w+)", head, re.I)
    stem = prefix[1] if prefix else "Factor"
    return {f"{stem}{i + 1}": reads for i in range(int(count[1]))}


def _typed(step: list[str], kinds: set[str], predict: bool) -> Scores | None:
    """Reads the scores typed into a DATA step's rows.

    Args:
        step: the statements of the DATA step, the first being the DATA
            statement.
        kinds: the _TYPE_ values whose rows hold scores.
        predict: whether the PREDICT option is set, which treats a coefficient
            of -1 as unused.

    Returns:
        the variables each score uses, keyed by score name, or None where the
        rows do not settle them.
    """
    # options on the DATA statement may leave rows or variables out
    if "(" in step[0] or "/" in step[0]:
        return None
    rows: list[dict[str, str]] = []
    row: dict[str, str] = {}
    widths: dict[str, int] = {}
    order: list[str] = []
    text: set[str] = set()
    listed = None
    wrote = False
    for statement in step[1:]:
        word = statement.split()[0].lower()
        if word == "length":
            # the first mention of a variable settles its length
            if order or listed or not _lengths(statement[6:], widths):
                return None
        elif word in _WIDENS:
            if "$" in statement:
                return None
        elif word in ("label", "run"):
            continue
        elif word == "input":
            listed = _listed(statement[5:])
            if listed is None:
                return None
        elif word in ("datalines", "cards") and listed:
            lines = step[step.index(statement) + 1 :][:1]
            values = [line.split() for line in "".join(lines).splitlines()]
            if "@@" in step[step.index(statement) - 1]:
                values = [sum(values, [])]
                values = [
                    values[0][i : i + len(listed)]
                    for i in range(0, len(values[0]), len(listed))
                ]
            for record in filter(None, values):
                if len(record) != len(listed):
                    return None
                rows.append(
                    {
                        n: ("" if v == "." else v[: widths.get(n, 8)])
                        if is_text
                        else v
                        for (n, is_text), v in zip(listed, record)
                    }
                )
            order = [n for n, _ in listed]
            text = {n for n, is_text in listed if is_text}
            wrote = True
            break
        elif found := _LITERAL.fullmatch(statement):
            name, value = found[1].upper(), found[2]
            if value[0] in "'\"":
                value = value[1:-1]
                value = value[: widths.setdefault(name, len(value))]
                text.add(name)
            row[name] = value
            order.append(name)
        elif statement.lower() == "output":
            rows.append(dict(row))
            wrote = True
        else:
            return None
    if not wrote and not listed and row:
        rows.append(row)
    if "_TYPE_" not in order:
        return None
    rows = [r for r in rows if r.get("_TYPE_", "").upper() in kinds]
    # rows of both SCORE and USCORE: which are used is not known
    if len({r["_TYPE_"].upper() for r in rows}) > 1:
        return None
    # The documentation names the scores by _NAME_, and by _MODEL_ only
    # without it. What is measured with both takes _MODEL_: a Gap.
    if {"_NAME_", "_MODEL_"} <= set(order) and any(
        r.get("_NAME_", "").upper() != r.get("_MODEL_", "").upper()
        for r in rows
    ):
        return None
    named = next((n for n in ("_NAME_", "_MODEL_") if n in order), None)
    # a row with a blank name gives no score
    names = {n.upper(): n for r in rows if (n := r.get(named, "").strip())}
    if not names or not all(map(_NAME.fullmatch, names.values())):
        return None
    coefficients = [
        n
        for n in dict.fromkeys(order)
        if n not in text and not (n[0] == "_" and n[-1] == "_")
    ]
    return {
        name: [
            n
            for n in coefficients
            if any(
                _used(r.get(n, "."), predict)
                for r in rows
                if r.get(named, "").strip().upper() == upper
            )
        ]
        for upper, name in names.items()
    }


def _used(value: str, predict: bool) -> bool:
    """Tells whether scoring uses a typed coefficient.

    Args:
        value: the coefficient as the code writes it, as text.
        predict: whether the PREDICT option is set, which leaves out a value of
            -1.

    Returns:
        False for a missing value, or for -1 under PREDICT, otherwise True.
    """
    if value.startswith(".") and not value[1:].isdigit():
        return False
    return not (predict and value in ("-1", "-1.0"))


def _lengths(body: str, widths: dict[str, int]) -> bool:
    """Records the widths a LENGTH statement gives.

    Args:
        body: the text after the LENGTH keyword, stripped of surrounding space.
        widths: the widths found so far by variable name, updated in place.

    Returns:
        True when every part of the statement is read, otherwise False.
    """
    body = body.strip()
    if _LENGTHS.sub("", body).strip():
        return False
    for names, dollar, width in _LENGTHS.findall(body):
        if dollar:
            widths.update(dict.fromkeys(names.upper().split(), int(width)))
    return True


def _listed(body: str) -> list[tuple[str, bool]] | None:
    """Lists the variables of an INPUT statement's list.

    Args:
        body: the text after the INPUT keyword, with $ and @@ still present.

    Returns:
        each variable name with whether it is text, or None where the list is
        not read.
    """
    found: list[tuple[str, bool]] = []
    for word in body.replace("$", " $ ").replace("@@", " ").split():
        if word == "$" and found:
            found[-1] = (found[-1][0], True)
        elif _NAME.fullmatch(word):
            found.append((word.upper(), False))
        else:
            return None
    return found or None
