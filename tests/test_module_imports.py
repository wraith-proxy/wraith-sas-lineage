"""Each module can be the first one imported, and no parser module imports
one that imports it back."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SOURCE = Path(__file__).parent.parent / "src"

ALONE = """
import importlib, pkgutil, sys, sas_lineage
names = [
    m.name for m in pkgutil.walk_packages(
        sas_lineage.__path__, "sas_lineage.", onerror=lambda name: None
    )
    if not m.name.endswith("__main__")
][int(sys.argv[1])::4]
failed = []
for name in names:
    for loaded in [m for m in sys.modules if m.startswith("sas_lineage")]:
        del sys.modules[loaded]
    try:
        importlib.import_module(name)
    except ImportError as error:
        failed.append(f"{name}: {error}")
print(len(names))
sys.exit("\\n".join(failed) or 0)
"""


@pytest.mark.parametrize("part", range(4))
def test_every_module_imports_without_another_first(part):
    done = subprocess.run(
        [sys.executable, "-c", ALONE, str(part)],
        capture_output=True,
        text=True,
    )
    assert done.stderr == ""
    assert int(done.stdout) > 10


def _imports(tree: ast.AST) -> set[str]:
    """The names a module imports when it runs, inside functions too.

    Args:
        tree: The parsed module, or a node of it.

    Returns:
        The full names. Of `from package import name` it is `package.name`
        and, unless that is itself a module, `package`. An import for the
        type checker only is left out.
    """
    if isinstance(tree, ast.If) and ast.unparse(tree.test) == "TYPE_CHECKING":
        return set()
    if isinstance(tree, ast.Import):
        return {alias.name for alias in tree.names}
    if isinstance(tree, ast.ImportFrom):
        found = set()
        for alias in tree.names:
            name = f"{tree.module}.{alias.name}"
            path = SOURCE / name.replace(".", "/")
            is_module = path.is_dir() or path.with_suffix(".py").is_file()
            found.add(name if is_module else str(tree.module))
        return found
    return set().union(*map(_imports, ast.iter_child_nodes(tree)))


def test_no_parser_module_imports_one_that_imports_it_back() -> None:
    """No chain of imports among the parser modules returns to its start."""
    graph = {}
    for file in (SOURCE / "sas_lineage" / "parser").rglob("*.py"):
        parts = file.relative_to(SOURCE).with_suffix("").parts
        name = ".".join(parts).removesuffix(".__init__")
        graph[name] = _imports(ast.parse(file.read_text()))
    cyclic = []
    for start in graph:
        seen: set[str] = set()
        todo = [start]
        while todo:
            for name in graph[todo.pop()] & graph.keys() - seen:
                seen.add(name)
                todo.append(name)
        if start in seen:
            cyclic.append(start)
    assert sorted(cyclic) == []
