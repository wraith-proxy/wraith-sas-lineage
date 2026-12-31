"""A SAS data set as written in code, read once for every reader.

The forms are `lib.name(where=(...) keep=a b)` and the `where` statement.

    ds = dataset_options.parse("work.trips(where=(delay > 5) keep=a b)")
    source = ds.relation(["a", "b"], where_statement=cond)
    out = ds.shape(select)      # options written on an output data set

`parse` raises `Refused` naming an option it cannot translate. `relation`
gives what a `FROM` reads: the table itself when no option changes it, or
a subquery that applies `keep=`/`drop=`, `rename=` and `where=` in this
order, as SAS's page for RENAME= says (the same page for an output data
set): "If you use RENAME= with WHERE processing such as a WHERE statement
or a WHERE= data set option, the new name is applied before the data is
processed. You must use the new name in the WHERE expression." and "The
DROP= and KEEP= data set options are applied before RENAME=. You must use
the old name in the DROP= and KEEP= data set options."
https://support.sas.com/documentation/cdl/en/ledsoptsref/69751/HTML/default/p09ikb01zz9knnn16y401utyq4un.htm
A `where` on an old, renamed name is not valid SAS and is refused.
A `rename=` on a table whose columns the code does not name is written as
`select * rename (old as new)`, which keeps each column's place. DuckDB
reads it; BigQuery has no `RENAME` in a star. Columns of the result are
referred to as `<alias>.<name>`, with the new names.

A `where=` and a where statement on one table: the DATA step takes the
option (the WHERE statement page, a000202951); a PROC has no stated rule,
so `relation` refuses unless called with `data_step=True`.

Options that change no column and no source (`label=`, `index=`, ...) are
read and dropped. `harmless()` says which; the reading for lineage takes
more of them than `sas-dbt` does. `obs=` and `firstobs=` need a row order
that SQL does not have, so they are refused, except `obs=max`. The reading
for lineage passes over them: they pick rows and change no column.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace

import sqlglot
from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import covers, has_prefix
from sas_lineage.secrets import cut
from sas_lineage.translator import column_text, sas_rows
from sas_lineage.translator.refused import Refused, for_lineage
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.steps import library_of

ALIAS = "src"
RAW = "raw"
OUT = "out"
HARMLESS = {
    "label",
    "compress",
    "index",
    "sortedby",
    "bufsize",
    "reuse",
    "encoding",
    "outrep",
    "genmax",
}
# The rest of the Dictionary of SAS Data Set Options that says how a data
# set is stored, guarded, locked or searched. `gennum=` is not one: it
# reads another generation of the data set.
# https://support.sas.com/documentation/cdl/en/ledsoptsref/69751/HTML/default/n03k13diwk36x1n1az3mpixdfbfp.htm
LINEAGE_HARMLESS = HARMLESS | set(
    # the last three say how rows reach a database (SAS/ACCESS)
    "alter bufno cntllev dldmgaction encrypt encryptkey extendobscounter "
    "fileclose idxname idxwhere maxtablemem obsbuf pointobs pw pwreq read "
    "repempty replace role spill tobsno type usedirectio whereup write "
    "bulkload dbcommit insertbuff".split()
)
WORD = re.compile(r"[A-Za-z_]\w*")
NAME = re.compile(
    r"\s*(?:([A-Za-z_]\w*)\s*\.\s*)?([A-Za-z_]\w*)\s*(?:\((.*)\))?\s*$",
    re.DOTALL,
)
PAIR = re.compile(r"([A-Za-z_]\w*)\s*=\s*([A-Za-z_]\w*)")
# `rename=old=new`, one pair written with no brackets of its own
_BARE_PAIR = re.compile(r"\s*([A-Za-z_]\w*\s*=\s*[A-Za-z_]\w*)")


@dataclass(frozen=True)
class DataSet:
    """The table and what its options do, with `keep` and `where`.

    `keep` is None when the option is not given. `where` is the condition as
    SAS's rows, written with the names the step sees, after `rename=`.
    """

    table: exp.Table
    where: exp.Expression | None = None
    keep: tuple[str, ...] | None = None
    drop: tuple[str, ...] = ()
    rename: tuple[tuple[str, str], ...] = ()
    text: str = field(default="", compare=False)

    @property
    def library(self) -> str:
        """The SAS library name of the step's table.

        Returns:
            The library name that the table's database maps to.
        """
        return library_of(self.table.db)

    @property
    def name(self) -> str:
        """The lower-case name of the step's table.

        Returns:
            The table name in lower case.
        """
        return self.table.name.lower()

    def known_columns(self) -> tuple[str, ...] | None:
        """Column names the step sees, when keep= lists them.

        Returns:
            The new names of the keep= columns, or None without keep=.
        """
        if self.keep is None:
            return None
        return tuple(self._new(c) for c in self.keep)

    def _new(self, name: str) -> str:
        """The new name of a column after rename=.

        Args:
            name: The column name as written, matched without regard to case.

        Returns:
            The renamed name, or the name unchanged when rename= does not set
            one.
        """
        names = {old.lower(): new for old, new in self.rename}
        return names.get(name.lower(), name)

    def _old(self, name: str) -> str:
        """The original name of a column that rename= renames.

        Args:
            name: The column name as the step sees it, matched without regard
                to case.

        Returns:
            The name before rename=, or the name unchanged.
        """
        names = {new.lower(): old for old, new in self.rename}
        return names.get(name.lower(), name)

    def columns_after(self, columns: tuple[str, ...]) -> tuple[str, ...]:
        """Names left after keep=, drop= and rename= apply.

        SAS itself refuses a rename= that gives two columns one name, so that
        case is refused here.

        Args:
            columns: The column names of the input table, in order.

        Returns:
            The surviving column names in their new spelling, in order.

        Raises:
            Refused: rename= gives two columns the same new name.
        """
        keep = {k.lower() for k in self.keep or ()}
        drop = {d.lower() for d in self.drop}
        kept = [
            c
            for c in columns
            if (self.keep is None or c.lower() in keep)
            and c.lower() not in drop
        ]
        self._no_clash(kept)
        return tuple(self._new(c) for c in kept)

    def _no_clash(self, olds: list[str]) -> None:
        """Refuses a rename= that gives two columns one name.

        Args:
            olds: The old names of the columns that survive the options.

        Raises:
            Refused: rename= gives two columns the same new name.
        """
        news = [self._new(o).lower() for o in olds]
        if len(set(news)) < len(news):
            name = next(n for n in news if news.count(n) > 1)
            raise Refused(
                f"rename= on {self.text} gives {name}, a name another "
                "column has"
            )

    def hidden(self) -> set[str]:
        """Names the options take away from the step.

        Returns:
            Lower-case names the step cannot use.
        """
        return self._hidden()

    def _hidden(self) -> set[str]:
        """Names the step cannot use after drop= and rename=.

        A name that another column now has after rename= is not hidden.

        Returns:
            The lower-case dropped names and old renamed names, minus any name
            a column now has.
        """
        new = {n.lower() for _, n in self.rename}
        gone = {d.lower() for d in self.drop} | {
            o.lower() for o, _ in self.rename
        }
        return gone - new

    def check(self, names: list[str]) -> None:
        """Refuses a name the options leave out of the step.

        Args:
            names: The column names the step uses, in any case.

        Raises:
            Refused: a name is outside keep=, or is dropped or renamed away.
        """
        seen = {n.lower() for n in self.known_columns() or ()}
        hidden = self._hidden()
        for name in names:
            low = name.lower()
            if self.keep is not None and low not in seen:
                raise Refused(f"{name} is not in keep= of {self.text}")
            if low in hidden:
                raise Refused(f"{name} is dropped or renamed in {self.text}")

    def relation(
        self,
        columns: list[str] | None = None,
        where_statement: exp.Expression | None = None,
        data_step: bool = False,
    ) -> exp.Expression:
        """Builds the read of the table with options applied.

        None for columns means every column. The options apply in SAS's order:
        keep= and drop=, then rename=, then where= and the where statement,
        which therefore use the new names. With both a where= and a where
        statement in a DATA step, the option wins; a PROC has no stated rule,
        so it is refused.

        Args:
            columns: The names the step uses; None means every column.
            where_statement: The where statement of the step, if it has one.
            data_step: True when a DATA step reads the table, so where= wins
                over a where statement.

        Returns:
            The table itself, or a subquery that applies the options and
            condition.

        Raises:
            Refused: a PROC reader has both a where= option and a where
                statement.
        """
        if self.where is not None and where_statement is not None:
            if not data_step:
                raise Refused(
                    f"{self.text} has a where= and the step a where "
                    "statement: SAS's page for the WHERE statement says "
                    "which one wins only for the DATA step, not for a PROC"
                )
            where_statement = None
        condition = self.where if self.where is not None else where_statement
        if columns is None:
            olds = None
        else:
            self.check(columns)
            olds = [self._old(c) for c in dict.fromkeys(columns)]
        changed = bool(self.keep is not None or self.drop or self.rename)
        table = self.table.copy()
        if not (changed or condition is not None):
            return _aliased(table)
        projections = self._project(RAW, olds)
        table.set("alias", exp.TableAlias(this=exp.to_identifier(RAW)))
        inner = exp.select(*projections).from_(table)
        if condition is not None:
            inner = inner.where(self._where(condition, RAW, self._seen()))
        return exp.Subquery(this=inner, alias=exp.TableAlias(this=_ident()))

    def _seen(self) -> set[str] | None:
        """Lower-case names the step sees, or None if unknown.

        Returns:
            The lower-case known column names, or None when they are unknown.
        """
        known = self.known_columns()
        return None if known is None else {n.lower() for n in known}

    def _project(
        self, alias: str, olds: list[str] | None
    ) -> list[exp.Expression]:
        """Builds the select list over the old column names.

        Args:
            alias: The table alias the columns are read from.
            olds: The old names of the columns to select, or None for all of
                them.

        Returns:
            The select expressions, with renamed columns aliased to their new
            names.
        """
        if olds is None:
            if self.keep is not None:
                olds = list(self.keep)
            else:
                return [self._star()]
        return [
            exp.alias_(exp.column(o, table=alias), self._new(o))
            if self._new(o) != o
            else exp.column(o, table=alias)
            for o in olds
        ]

    def _star(self) -> exp.Expression:
        """A star select that applies drop= and rename=.

        Returns:
            A star expression with the drop= columns excepted and rename=
            applied.
        """
        args: dict = {}
        if self.drop:
            args["except_"] = [exp.column(d) for d in self.drop]
        if self.rename:
            args["rename"] = [
                exp.alias_(exp.column(o), n) for o, n in self.rename
            ]
        return exp.Star(**args)

    def _where(
        self, condition: exp.Expression, alias: str, seen: set[str] | None
    ) -> exp.Expression:
        """Rewrites a where condition onto the table's old names.

        SAS reads the condition on the new names, and a name the options have
        hidden is refused.

        Args:
            condition: The where condition, written on the new names.
            alias: The table alias each column is qualified with.
            seen: Lower-case names the step sees, or None when unknown.

        Returns:
            A copy of the condition with its columns on the old names and the
            alias.

        Raises:
            Refused: the condition uses a column that keep=, drop= or rename=
                hides.
        """
        condition = condition.copy()
        hidden = self._hidden()
        for column in list(condition.find_all(exp.Column)):
            if column.table or column.find_ancestor(exp.Select) is not None:
                continue
            low = column.name.lower()
            if seen is not None and low not in seen:
                raise Refused(
                    f"the where of {self.text} uses {column.name}, which "
                    "keep= leaves out; the SAS pages do not say that a where "
                    "sees a column keep= has removed"
                )
            if low in hidden:
                raise Refused(self._old_name_text(column.name))
            column.set("this", exp.to_identifier(self._old(column.name)))
            column.set("table", exp.to_identifier(alias))
        return condition

    def _old_name_text(self, name: str) -> str:
        """Explains why a hidden name in a where is refused.

        Args:
            name: The column name the where condition uses.

        Returns:
            The refusal text for the hidden name.
        """
        new = self._new(name)
        if new.lower() == name.lower():
            return (
                f"the where of {self.text} uses {name}, which drop= leaves "
                "out; the SAS pages do not say that a where sees a column "
                "drop= has removed"
            )
        return (
            f"the where of {self.text} uses {name}, the old name; SAS "
            f"applies rename= before where, so it needs the new name {new} "
            "and the old name is not valid SAS"
        )

    def _written_out(
        self, select: exp.Select, columns: tuple[str, ...] | None
    ) -> DataSet:
        """Replaces prefix lists in the options by named columns.

        Refused where not every column is known.

        Args:
            select: The select the options shape, whose items name columns.
            columns: The columns of a star select, where they are known.

        Returns:
            A copy of these options with each prefix list replaced by the names
            it covers.

        Raises:
            Refused: a prefix list cannot be written out in full from the known
                columns.
        """
        items = select.expressions
        names = [i.alias_or_name for i in items]
        if any(isinstance(i, exp.Star) for i in items):
            names = list(columns or ()) if len(items) == 1 else []
        listed = [*(self.keep or ()), *self.drop]
        keep, drop = self.keep, self.drop
        if names and not any(unknown_call(n) for n in names):
            if keep is not None:
                wanted = [k.lower() for k in keep]
                keep = tuple(n for n in names if covers(wanted, n.lower()))
            gone = [d.lower() for d in drop]
            drop = tuple(n for n in names if covers(gone, n.lower()))
            if keep != ():
                return replace(self, keep=keep, drop=drop)
        option = "drop" if self.keep is None else "keep"
        raise Refused(_not_plain(option, " ".join(listed)))

    def shape(
        self, select: exp.Select, columns: tuple[str, ...] | None = None
    ) -> exp.Select:
        """Shapes a select as an OUTPUT data set would.

        The options apply in the order of an input data set: keep= and drop=,
        then rename=, then where= on the new names. A select of * is shaped
        without its column names; a select of named columns is checked against
        them.

        Args:
            select: The select the output data set is built from.
            columns: The columns of a star select, where known, for prefix
                lists to apply to.

        Returns:
            The select over the shaped output, or select unchanged when no
            option is set.

        Raises:
            Refused: a named option is not a column of the select, or a rename=
                clashes.
        """
        if not (
            self.where is not None
            or self.keep is not None
            or self.drop
            or self.rename
        ):
            return select
        if has_prefix([*(self.keep or ()), *self.drop]):
            self = self._written_out(select, columns)
        items = select.expressions
        seen: set[str] | None = None
        olds: list[str] | None = None
        if not any(isinstance(i, exp.Star) for i in items):
            names = [i.alias_or_name for i in items]
            low = [n.lower() for n in names]
            wanted = self.keep or ()
            for n in (*wanted, *self.drop, *(o for o, _ in self.rename)):
                if n.lower() not in low and not unknown_call(n):
                    raise Refused(
                        f"{n} in {self.text} is no column of the table"
                    )
            keep = {w.lower() for w in wanted}
            drop = {d.lower() for d in self.drop}
            olds = [
                n
                for n in names
                if (self.keep is None or n.lower() in keep)
                and n.lower() not in drop
            ]
            self._no_clash(olds)
            seen = {self._new(n).lower() for n in olds}
        elif self.keep is not None:
            seen = self._seen()
        outer = exp.select(*self._project(OUT, olds)).from_(
            exp.Subquery(
                this=select, alias=exp.TableAlias(this=exp.to_identifier(OUT))
            )
        )
        if self.where is not None:
            outer = outer.where(self._where(self.where, OUT, seen))
        return outer


def _ident() -> exp.Identifier:
    """Returns the identifier used for every query alias.

    Returns:
        An identifier named by the module's alias constant.
    """
    return exp.to_identifier(ALIAS)


def _aliased(table: exp.Table) -> exp.Table:
    """Gives a table the shared query alias.

    The alias is set on the table itself, so the caller keeps the same object.

    Args:
        table: The table to alias; it is changed in place.

    Returns:
        The same table, now carrying the alias.
    """
    table.set("alias", exp.TableAlias(this=_ident()))
    return table


def parse(text: str, prefixes: bool = False) -> DataSet:
    """Reads a SAS data set name and its options.

    Only a caller that hands the result to shape may set prefixes, because the
    reading for lineage otherwise cannot honour the x: form.

    Args:
        text: The data set name, optionally followed by an option group.
        prefixes: Whether x: prefixes are accepted in keep= and drop=.

    Returns:
        The data set with its options applied.

    Raises:
        Refused: The name is not a plain table, or an option has no certain SQL
            form.
    """
    found = NAME.match(text)
    if not found:
        raise Refused(f"the data set name {text.strip()} is not read")
    library, name, options = found.groups()
    table = exp.table_(name, db=library or None)
    ds = DataSet(table, text=_label(library, name))
    if options is None:
        return ds
    return _options(ds, options, prefixes)


def _label(library: str | None, name: str) -> str:
    """Joins a library and a name for display.

    Args:
        library: The library name, or None when none was given.
        name: The data set name.

    Returns:
        The name with its library in front, when there is one.
    """
    return f"{library}.{name}" if library else name


def _options(ds: DataSet, text: str, prefixes: bool) -> DataSet:
    """Applies the data set options to a table.

    Args:
        ds: The data set that the options apply to.
        text: The option text found inside the brackets.
        prefixes: Whether x: prefixes are accepted in keep= and drop=.

    Returns:
        A data set with its where, keep, drop and rename applied.

    Raises:
        Refused: An option changes rows, both keep= and drop= are given, or an
            option is not translated.
    """
    where = None
    keep: tuple[str, ...] | None = None
    drop: tuple[str, ...] = ()
    rename: tuple[tuple[str, str], ...] = ()
    for option, value in split_options(text):
        low = option.lower()
        if low == "where":
            where = condition(_unwrap(value))
        elif low == "keep":
            keep = _names(low, value, prefixes)
        elif low == "drop":
            drop = _names(low, value, prefixes)
        elif low == "rename":
            rename = tuple(PAIR.findall(_unwrap(value)))
            _check_pairs(value, rename)
        elif low == "obs" and value.strip().lower() in {
            "max",
            "9223372036854775807",
        }:
            continue
        elif low in {"obs", "firstobs"}:
            # which rows are read changes no column and no source
            if for_lineage():
                continue
            raise Refused(
                f"{low}= on {ds.text} takes rows by their place in the "
                "table; SQL tables have no order"
            )
        elif not harmless(low, value, for_lineage()):
            raise Refused(f"the data set option {low}= is not translated")
    # as with the statement, it leaves nothing out
    if for_lineage() and "_all_" in {w.lower() for w in keep or ()}:
        keep = None
    if keep is not None and drop:
        raise Refused(f"keep= and drop= together on {ds.text}")
    _check_rename(ds.text, keep, drop, rename)
    return DataSet(ds.table, where, keep, drop, rename, ds.text)


def _check_rename(
    text: str,
    keep: tuple[str, ...] | None,
    drop: tuple[str, ...],
    rename: tuple[tuple[str, str], ...],
) -> None:
    """Refuses a rename= that SAS itself would reject.

    It checks for a name given twice, a renamed column that drop= removes, a
    renamed column outside keep=, and a new name that a kept column already
    has.

    Args:
        text: The name of the data set, for the message.
        keep: The columns kept by keep=, or None when keep= is absent.
        drop: The columns removed by drop=.
        rename: The old and new name pairs.

    Raises:
        Refused: The rename= would fail in SAS.
    """
    olds = [o.lower() for o, _ in rename]
    news = [n.lower() for _, n in rename]
    if len(set(olds)) < len(olds) or len(set(news)) < len(news):
        raise Refused(f"rename= on {text} names a column twice")
    gone = {d.lower() for d in drop}
    for old in olds:
        if covers(gone, old):
            raise Refused(
                f"rename= on {text} renames {old}, which drop= removes"
            )
    if keep is None:
        return
    kept = {k.lower() for k in keep}
    for old in olds:
        if not covers(kept, old):
            raise Refused(f"rename= on {text} renames {old}, not in keep=")
    for new in news:
        if new in kept - set(olds):
            raise Refused(
                f"rename= on {text} gives {new}, a name a kept column has"
            )


def _check_pairs(value: str, pairs: list) -> None:
    """Checks that rename text is a plain list of pairs.

    Args:
        value: The raw text of the rename= option.
        pairs: The old and new name pairs parsed from that text.

    Raises:
        Refused: The text is not a plain list of old=new pairs.
    """
    left = re.sub(r"[\s()]", "", value)
    if left != "".join(f"{a}={b}" for a, b in pairs):
        raise Refused(f"rename={value.strip()} is not a list of old=new")


def _not_plain(option: str, value: str) -> str:
    """Builds the message for a list that is not plain.

    Args:
        option: The name of the option.
        value: The text of the option that failed.

    Returns:
        The refusal text naming the option and its value.
    """
    return f"{option}={value.strip()} is not a plain list of names"


def _names(option: str, value: str, prefixes: bool) -> tuple[str, ...]:
    """Reads a plain list of names from keep= or drop=.

    A trailing colon on each name is allowed only when prefixes are accepted
    and the reading is for lineage.

    Args:
        option: The name of the option, used in the refusal message.
        value: The text of the list.
        prefixes: Whether a trailing colon on each name is accepted.

    Returns:
        The names as written, in their order.

    Raises:
        Refused: A word in the list is not a plain name.
    """
    words = value.split()
    colon = ":" if prefixes and for_lineage() else ""
    bare = [w.removesuffix(colon) for w in words]
    if not words or not all(WORD.fullmatch(w) for w in bare):
        raise Refused(_not_plain(option, value))
    return tuple(words)


def _unwrap(value: str) -> str:
    """Removes one pair of outer brackets, if present.

    Args:
        value: The option text, possibly wrapped in brackets.

    Returns:
        The text without its outer brackets, stripped of blanks.
    """
    value = value.strip()
    if value.startswith("(") and value.endswith(")"):
        return value[1:-1]
    return value


def harmless(name: str, value: str, lineage: bool) -> bool:
    """Tells whether an option changes no column or source.

    With replace=no a table that already exists is not written, so that option
    is never harmless.

    Args:
        name: The option name.
        value: The option value.
        lineage: Whether the reading is for lineage.

    Returns:
        True when the option is harmless for that reading.
    """
    if (name.lower(), value.strip().lower()) == ("replace", "no"):
        return False
    return name.lower() in (LINEAGE_HARMLESS if lineage else HARMLESS)


def telling_options(text: str) -> list[tuple[str, str]]:
    """Lists the data set options that change the read.

    This is split_options without the options that are harmless.

    Args:
        text: The option text inside the brackets.

    Returns:
        The name and value pairs of the options that are not harmless.
    """
    return [
        (name, value)
        for name, value in split_options(text)
        if not (value and harmless(name, value, for_lineage()))
    ]


def split_options(text: str) -> list[tuple[str, str]]:
    """Splits data set options into name and value pairs.

    Every rename= is kept, so repeated rename= options come back as one list.

    Args:
        text: The option text, such as a=1 b=(x y) keep=p q.

    Returns:
        Each option with its value, with repeated rename= joined.

    Raises:
        Refused: Text is left over that is not a read option.
    """
    items: list[tuple[str, str]] = []
    pos = 0
    while True:
        found = re.compile(r"\s*([A-Za-z_]\w*)\s*(=)?").match(text, pos)
        if not found or found.end() == pos:
            break
        name, equals = found.groups()
        pos = found.end()
        if not equals:
            items.append((name, ""))
            continue
        bare = name.lower() == "rename" and _BARE_PAIR.match(text, pos)
        if bare:
            value, pos = f"({bare[1]})", bare.end()
        else:
            value, pos = _value(text, pos, name.lower() in {"keep", "drop"})
        items.append((name, value))
    if text[pos:].strip():
        raise Refused(f"the data set options {text.strip()} are not read")
    return _one_rename(items)


def _one_rename(items: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Joins repeated rename= options into one.

    Args:
        items: The option name and value pairs, in order.

    Returns:
        The pairs with every rename= merged into a single option.
    """
    renames = [i for i in items if i[0].lower() == "rename"]
    if len(renames) < 2:
        return items
    pairs = " ".join(_unwrap(value) for _, value in renames)
    others = [i for i in items if i[0].lower() != "rename"]
    return [*others, ("rename", f"({pairs})")]


def _value(text: str, pos: int, listed: bool) -> tuple[str, int]:
    """Reads one option value from a position in the text.

    Args:
        text: The option text being read.
        pos: The position to start reading from.
        listed: Whether the value is a list of words.

    Returns:
        The value text and the position just after it.
    """
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if pos < len(text) and text[pos] == "(":
        end = _close(text, pos)
        return text[pos : end + 1], end + 1
    if pos < len(text) and text[pos] in "'\"":
        end = text.find(text[pos], pos + 1)
        end = len(text) - 1 if end < 0 else end
        return text[pos : end + 1], end + 1
    if listed:
        return _words(text, pos)
    found = re.compile(r"[^\s]+").match(text, pos)
    if not found:
        return "", pos
    return found.group(), found.end()


def _words(text: str, pos: int) -> tuple[str, int]:
    """Reads words up to the next option name.

    The words end where the next name= starts, or at the end of the text.

    Args:
        text: The option text being read.
        pos: The position to start reading from.

    Returns:
        The words and the position where they end.
    """
    rest = text[pos:]
    stop = re.search(r"[A-Za-z_]\w*\s*=", rest)
    end = pos + (stop.start() if stop else len(rest))
    return text[pos:end], end


def _close(text: str, start: int) -> int:
    """Finds the bracket that closes one opened earlier.

    Brackets inside quotes do not count.

    Args:
        text: The text being read.
        start: The position of the opening bracket.

    Returns:
        The position of the matching closing bracket.

    Raises:
        Refused: The bracket is never closed.
    """
    depth, quote = 0, ""
    for i in range(start, len(text)):
        c = text[i]
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
    raise Refused("a bracket is never closed")


def take_dataset(text: str, pos: int) -> tuple[str, int]:
    """Reads a data set name and its options at a position.

    A bracket group may follow the name after blanks.

    Args:
        text: The text being read.
        pos: The position where the data set name starts.

    Returns:
        The name and options as written, and the position where they end.

    Raises:
        Refused: No data set name is at that position.
    """
    found = re.compile(r"\s*[\w.&%]+").match(text, pos)
    if not found:
        raise Refused("a data set name is missing")
    end = found.end()
    after = re.compile(r"\s*\(").match(text, end)
    if after:
        end = _close(text, after.end() - 1) + 1
    return text[pos:end].strip(), end


def condition(text: str) -> exp.Expression:
    """Turns a SAS where condition into an SQL expression.

    The expression keeps SAS's row rules.

    Args:
        text: The text of the where condition.

    Returns:
        The condition as an SQL expression.

    Raises:
        Refused: The condition has no certain SQL form.
    """
    try:
        sql = column_text.to_sql(f"select 1 from t where {text}")
        tree = _parse(sql)
    except sqlglot.errors.SqlglotError:
        raise Refused(
            f"the condition `{cut(' '.join(text.split()), 60)}` is not read"
        ) from None
    where = tree.args.get("where") if isinstance(tree, exp.Select) else None
    if where is None:
        raise Refused(
            f"the condition `{cut(' '.join(text.split()), 60)}` is not read"
        )
    return sas_rows.apply(where).this


def _parse(sql: str) -> exp.Expression:
    """Parses SQL text into a tree without sqlglot noise.

    The sqlglot logger is silenced only while the text is parsed.

    Args:
        sql: The SQL text to parse.

    Returns:
        The parsed expression tree.

    Raises:
        Refused: The SQL is only a command that cannot be read in full.
    """
    logger = logging.getLogger("sqlglot")
    level, logger.level = logger.level, logging.CRITICAL
    try:
        tree = sqlglot.parse_one(sql)
    finally:
        logger.level = level
    if isinstance(tree, exp.Command):
        raise Refused("the condition is only partly read")
    return tree
