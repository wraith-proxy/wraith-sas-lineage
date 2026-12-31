"""Macro words that nobody has to supply.

The macro words that are not a person's code to supply: SAS's own
statements and functions, and the macros SAS and DI Studio ship.
"""

from collections.abc import Callable

# SAS macro-language statements and stock functions: control flow / utility,
# never a data transform, so never flagged.
_MACRO_BUILTINS = {
    "let",
    "put",
    "do",
    "end",
    "mend",
    "macro",
    "if",
    "then",
    "else",
    "global",
    "local",
    "return",
    "goto",
    "abort",
    "include",
    "inc",
    "list",
    "run",
    "window",
    "display",
    "sysrput",
    "syslput",
    "symput",
    "symget",
    "sysfunc",
    "sysevalf",
    "eval",
    "str",
    "nrstr",
    "quote",
    "nrquote",
    "bquote",
    "nrbquote",
    "qsysfunc",
    "qupcase",
    "qsubstr",
    "symexist",
    "symdel",
    "sysmacexist",
    "superq",
    "unquote",
    "scan",
    "qscan",
    "substr",
    "upcase",
    "lowcase",
    "index",
    "length",
    "trim",
    "left",
    "sysget",
    "syscall",
    "sysexec",
    "sysrc",
    "sysmacexec",
    "cmpres",
    "qcmpres",
    "qleft",
    "qtrim",
    "qlowcase",
    "datatyp",
    "verify",
    "while",
    "until",
    "copy",
    "input",
    "symglobl",
    "symlocl",
    "sysmacdelete",
    "sysmexecname",
    "sysmexecdepth",
    "sysprod",
    # The rest of SAS's documented autocall and DBCS macros.
    "kcmpres",
    "qkcmpres",
    "kleft",
    "qkleft",
    "ktrim",
    "qktrim",
    "klowcase",
    "qklowcase",
    "kupcase",
    "qkupcase",
    "ksubstr",
    "qksubstr",
    "kscan",
    "qkscan",
    "kindex",
    "klength",
    "kverify",
    "tslit",
    "compstor",
    # SAS-supplied autocall: ARM performance and logging macros.
    "perfinit",
    "perfstrt",
    "perfstop",
    "perfend",
    "log4sas",
}


# Macro functions whose result is their argument, quoted, trimmed or in
# another case: a column named inside one is still that column.
PASSING_FUNCTIONS = frozenset(
    "str nrstr quote nrquote bquote nrbquote unquote upcase qupcase "
    "lowcase qlowcase left qleft trim qtrim cmpres qcmpres kcmpres "
    "qkcmpres kleft qkleft ktrim qktrim klowcase qklowcase kupcase "
    "qkupcase tslit".split()
)
# Macro functions whose result is a number: it never names a column.
COUNTING_FUNCTIONS = frozenset(
    "length klength index kindex eval sysevalf verify kverify datatyp "
    "symexist symglobl symlocl sysmacexist sysprod sysmacexec sysmexecdepth "
    "sysrc".split()
)
# Macro functions whose result is a text the parser does not work out.
TEXT_FUNCTIONS = frozenset(
    "substr qsubstr ksubstr qksubstr scan qscan kscan qkscan "
    "sysfunc qsysfunc sysget symget superq sysmexecname".split()
)
# Every macro function built into SAS, the autocall ones with it.
FUNCTIONS = PASSING_FUNCTIONS | COUNTING_FUNCTIONS | TEXT_FUNCTIONS


def nothing_supplied(name: str) -> bool:
    """Report that no macro was supplied, so every name is unsupplied.

    Args:
        name: The macro name, in lower case.

    Returns:
        Always False.
    """
    return False


def is_sas_own(name: str, supplied: Callable[[str], bool]) -> bool:
    """Return whether `%name` is SAS's or DI Studio's.

    Such a macro has nothing to look into. `supplied` says whether we were
    given a macro of a (lower case) name: one we were given is judged by its
    body, whatever it is called.

    Args:
        name: The macro name, in any case.
        supplied: Tells whether a macro of the given lower case name was
            supplied.

    Returns:
        True when the macro is SAS's or DI Studio's and was not supplied.
    """
    name = name.lower()
    # DI Studio writes these into the jobs it generates (return codes, setup,
    # record checks, surrogate keys): plumbing, even when the job defines it.
    if name == "rcset" or name.startswith("etls_"):
        return True
    return name in _MACRO_BUILTINS and not supplied(name)
