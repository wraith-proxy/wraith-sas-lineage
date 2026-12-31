"""The passwords that a project's programs state.

They are learned the way `sas-parse` learns those of a job. A project mixes
its programs in shared files, so `sas-dbt` blanks them all everywhere.
"""

from pathlib import Path

from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.walker import find_log
from sas_lineage.secrets import KnownPasswords
from sas_lineage.translator.shared import Library


def learn(
    programs: dict[str, str],
    code_dir: Path,
    macro_dirs: tuple[Path, ...],
    log_dir: Path | None,
) -> KnownPasswords:
    """Learn every password the project's programs state.

    The code, the log, and the shared macro and `%include` files of each
    program are read together, so a password stated in any of them is
    blanked in all of them.

    Args:
        programs: A mapping from program file to its SAS code.
        code_dir: The folder that holds the programs and their includes.
        macro_dirs: The folders that hold the shared macro files.
        log_dir: The folder that holds each program's log, or None when
            the project has no logs.

    Returns:
        The passwords learned from the programs, their logs and includes.
    """
    shared = Library(code_dir, macro_dirs)
    texts: list[str] = []
    macros: list[tuple[str, str]] = []
    for file, code in programs.items():
        log = log_dir and find_log((log_dir / file).with_suffix(".log"))
        resolver = LogResolver(log)
        resolver.load_code_macros(code)
        macros += resolver.macro_values()
        texts += [code, resolver.executed_code()]
        texts += shared.texts_used(code, (code_dir / file).parent)
    return KnownPasswords.learn(texts, macros)
