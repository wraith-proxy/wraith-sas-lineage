"""Every class and function in `src` says what it takes and gives.

ruff's `D` rules skip private names and do not ask them for sections.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _own_nodes(function: ast.AST) -> Iterator[ast.AST]:
    """Walks a function's body without the functions and classes in it.

    Args:
        function: A function.

    Yields:
        Each node of the body.
    """
    left = list(ast.iter_child_nodes(function))
    while left:
        node = left.pop()
        if isinstance(node, (*FUNCTIONS, ast.ClassDef, ast.Lambda)):
            continue
        yield node
        left += ast.iter_child_nodes(node)


def _section(doc: str, *names: str) -> str | None:
    """The text of a Google section of a docstring.

    Args:
        doc: The docstring, dedented.
        names: The headings that can open the section.

    Returns:
        The lines under the heading, or None where there is no heading.
    """
    heading = "|".join(names)
    found = re.search(rf"^(?:{heading}):\n((?:[ \t]+.*\n?|\n)*)", doc, re.M)
    return found[1] if found else None


def _missing(node: ast.AST) -> Iterator[str]:
    """What the docstring of one function lacks.

    Args:
        node: A function.

    Yields:
        Each thing that is missing.
    """
    doc = ast.get_docstring(node)
    if not doc:
        yield "docstring"
        return
    given = node.args
    args = [
        a.arg
        for a in [
            *given.posonlyargs,
            *given.args,
            given.vararg,
            *given.kwonlyargs,
            given.kwarg,
        ]
        if a and a.arg not in ("self", "cls")
    ]
    listed = _section(doc, "Args") or ""
    for name in args:
        if not re.search(rf"^\s+\*{{0,2}}{name}(?: \(.*\))?:", listed, re.M):
            yield f"Args: {name}"
    body = list(_own_nodes(node))
    decorators = {ast.unparse(d) for d in node.decorator_list}
    returns = any(
        isinstance(n, ast.Return)
        and n.value is not None
        and not (isinstance(n.value, ast.Constant) and n.value.value is None)
        for n in body
    )
    yields = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in body)
    is_property = decorators & {"property", "cached_property"}
    if yields and _section(doc, "Yields") is None:
        yield "Yields:"
    elif returns and not is_property and _section(doc, "Returns") is None:
        yield "Returns:"
    # ponytail: any handler counts as catching; match types if that hides one
    caught = {
        inner
        for n in body
        if isinstance(n, ast.Try) and n.handlers
        for statement in n.body
        for inner in ast.walk(statement)
    }
    raises = any(
        isinstance(n, ast.Raise) and n.exc and n not in caught for n in body
    )
    if raises and _section(doc, "Raises") is None:
        yield "Raises:"


def problems(paths: list[Path]) -> list[str]:
    """What the docstrings of some files lack.

    Args:
        paths: Python files.

    Returns:
        One line for each thing missing, as `file:line name: what`.
    """
    found = []
    for path in paths:
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, FUNCTIONS):
                lacks = list(_missing(node))
            elif isinstance(node, ast.ClassDef):
                lacks = [] if ast.get_docstring(node) else ["docstring"]
            else:
                continue
            found += [
                f"{path}:{node.lineno} {node.name}: {what}" for what in lacks
            ]
    return found


def test_every_class_and_function_has_its_google_sections():
    assert not problems(sorted(SRC.rglob("*.py")))
