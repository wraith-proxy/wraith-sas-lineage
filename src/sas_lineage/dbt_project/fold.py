"""Fold steps into models.

Decides which tables become staging views and marts, and what each mart
reads.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from sqlglot import exp

from sas_lineage.dbt_project.describe import candidates
from sas_lineage.dbt_project.join import Note, join
from sas_lineage.dbt_project.names import RESERVED, Claims, plain
from sas_lineage.dbt_project.text import fault
from sas_lineage.translator.steps import (
    Flag,
    Program,
    Step,
    Stub,
    TableRef,
    library_of,
)


@dataclass(frozen=True)
class Import:
    """A CTE at the top of a model.

    It reads one table from outside the model, as
    `<cte> as (select * from <ref>)`.
    """

    cte: str
    table: TableRef
    ref: str


@dataclass(frozen=True)
class Cte:
    """A step folded into a mart.

    It is one CTE, with the SAS comment written just above the step.
    """

    name: str
    tree: exp.Select
    comment: str = ""


@dataclass
class Model:
    """One mart, one per target.

    `imports` are read from outside, `ctes` are the working steps it needs
    in program order, and `final` is the target's own step.
    """

    name: str
    step: Step
    imports: tuple[Import, ...]
    ctes: tuple[Cte, ...]
    final: exp.Select
    alias: str | None = None
    comment: str = ""
    run_dates: frozenset[int] = frozenset()


class Kind(Enum):
    """The fate a step can have in the plan.

    Each member is one fate; its value says in words what the fate is.
    """

    TARGET = "a model's own step"
    FOLDED = "a CTE inside a model"
    SEED = "typed-in rows read by several models, a seed"
    STUB = "a Stub of its own"
    STUBBED = "held in a Stub: several writers, or a loop"
    SKIPPED = "not built, with a reason"
    UNREAD = "a working step nothing reads"
    UNUSED = "a working step only a model that was not built reads"


MODEL_KINDS = frozenset({Kind.TARGET, Kind.FOLDED, Kind.SEED})
STUB_KINDS = frozenset({Kind.STUB, Kind.STUBBED})


@dataclass(frozen=True)
class Fate:
    """What became of one step.

    `model` is the mart of a TARGET.
    """

    kind: Kind
    reason: str = ""
    model: Model | None = None


@dataclass
class Staging:
    """One staging view over one source table.

    `steps` are the steps that read the table, and `columns` are the
    columns they read, or None when one of them reads all of them.
    """

    library: str
    table: str
    written: str
    name: str
    source_name: str
    steps: list[Step | Stub] = field(default_factory=list)
    columns: tuple[str, ...] | None = ()
    text_columns: frozenset[str] = frozenset()

    @property
    def viewed(self) -> bool:
        """Whether a view is made for the table.

        A table only Stubs read is declared as a source and has no view:
        the scan can name a table that is not one.
        """
        return any(not isinstance(s, Stub) for s in self.steps)

    @property
    def identifier(self) -> str | None:
        """The table's name in the warehouse, when `source_name` is not it.

        None means the warehouse uses the source name unchanged.
        """
        return self.written if self.written != self.source_name else None


@dataclass
class Plan:
    """The plan the writer turns into a project.

    It holds everything the writer needs, and nothing of SAS.
    """

    name: str
    programs: list[Program]
    steps: list[Step | Stub] = field(default_factory=list)
    fates: dict[Step | Stub, Fate] = field(default_factory=dict)
    staging: dict[tuple[str, str], Staging] = field(default_factory=dict)
    latest: set[Step | Stub] = field(default_factory=set)
    names: dict[Step | Stub, str] = field(default_factory=dict)
    aliases: dict[Step, str] = field(default_factory=dict)
    unformatted: dict[str, str] = field(default_factory=dict)
    blanked: dict[str, list[str]] = field(default_factory=dict)
    faults: dict[str, str] = field(default_factory=dict)
    claims: Claims = field(default_factory=Claims)
    source_claims: dict[str, Claims] = field(default_factory=dict)
    extra: list[Step | Stub] = field(default_factory=list)
    notes: list[Note] = field(default_factory=list)
    seeds: dict[Step, str] = field(default_factory=dict)
    skipped_jobs: list[tuple[str, str]] = field(default_factory=list)
    job_notes: list[str] = field(default_factory=list)
    job_forms: list[tuple[str, dict[str, int]]] = field(default_factory=list)

    def settle(
        self, step: Step | Stub, kind: Kind, **more: str | Model
    ) -> None:
        """Record the one fate of a step.

        A step folded into several models is settled again with the same
        kind; any other change is a step in two places.

        Args:
            step: The step whose fate is recorded.
            kind: The fate the step has.
            **more: The other fields of the Fate, such as `reason` or `model`.

        Raises:
            AssertionError: The step already has a different fate.
        """
        old = self.fates.get(step)
        if old is not None and old.kind is not kind:
            raise AssertionError(
                f"{step.output.label} is {old.kind.name} and {kind.name}"
            )
        if old is None:
            self.fates[step] = Fate(kind, **more)  # ty: ignore[invalid-argument-type]

    def checkpoint(
        self,
    ) -> tuple[
        dict[
            tuple[str, str],
            tuple[list[Step | Stub], tuple[str, ...] | None, frozenset[str]],
        ],
        int,
        dict[str, int],
    ]:
        """Note where a build can roll back to.

        The checkpoint holds the staging views, name claims and source claims
        a build may add to, so `rollback` can hand them back if it fails.

        Returns:
            The staging views, the name claims and the source claims, as
            `rollback` takes them.
        """
        return (
            {
                key: (list(s.steps), s.columns, s.text_columns)
                for key, s in self.staging.items()
            },
            self.claims.mark(),
            {lib: c.mark() for lib, c in self.source_claims.items()},
        )

    def rollback(
        self,
        checkpoint: tuple[
            dict[
                tuple[str, str],
                tuple[
                    list[Step | Stub], tuple[str, ...] | None, frozenset[str]
                ],
            ],
            int,
            dict[str, int],
        ],
    ) -> None:
        """Undo the changes a failed build made since its checkpoint.

        Staging views, name claims and source claims go back to the
        checkpoint.

        Args:
            checkpoint: The state from `checkpoint`, before the build.
        """
        views, claims, sources = checkpoint
        self.claims.undo(claims)
        self.source_claims = {
            lib: c for lib, c in self.source_claims.items() if lib in sources
        }
        for lib, mark in sources.items():
            self.source_claims[lib].undo(mark)
        self.staging = {
            key: s for key, s in self.staging.items() if key in views
        }
        for key, (steps, columns, text) in views.items():
            staging = self.staging[key]
            staging.steps = steps
            staging.columns = columns
            staging.text_columns = text

    def _with(self, *kinds: Kind) -> list[Step | Stub]:
        """Find the steps whose fate is one of `kinds`.

        Args:
            *kinds: The fates to look for.

        Returns:
            The matching steps, in program order.
        """
        return [s for s in self.steps if self.fates[s].kind in kinds]

    @property
    def models(self) -> list[Model]:
        """Every mart that was built, in program order.

        Each target step has a model, so the list has no gaps.
        """
        return [self.fates[s].model for s in self._with(Kind.TARGET)]  # ty: ignore[invalid-return-type]

    @property
    def stubs(self) -> list[Step | Stub]:
        """Every Stub in the plan, in program order.

        A Stub stands in for a step whose output is not built here.
        """
        return self._with(Kind.STUB)

    @property
    def skipped(self) -> list[tuple[Step | Stub, str]]:
        """Each skipped step with the reason it was skipped.

        The reason is what the output shows in place of the step.
        """
        return [(s, self.fates[s].reason) for s in self._with(Kind.SKIPPED)]

    @property
    def unread(self) -> list[Step | Stub]:
        """The working steps that nothing reads.

        Such steps are left out of the output unless a Gap says why.
        """
        return self._with(Kind.UNREAD)

    def written(self, step: Step | Stub) -> bool:
        """Say whether a model, seed or Stub exists for a step.

        A model can read the step only when one of these exists for it.

        Args:
            step: The step to look up.

        Returns:
            True when the step has a model, seed or Stub.
        """
        fate = self.fates.get(step)
        return fate is not None and fate.kind in {
            Kind.TARGET,
            Kind.SEED,
            Kind.STUB,
        }


def fold(name: str, programs: list[Program]) -> Plan:
    """Fold the programs into one model per target table.

    The last step to write a target is its model. Every working step it
    needs, followed back through the table versions it reads, becomes a CTE
    inside it. Earlier writes of a target that nothing reads and steps that
    read a model not built are skipped, with the reason.

    Args:
        name: The name of the dbt project.
        programs: The programs read from the SAS files.

    Returns:
        The plan with the fate of every step.
    """
    joined = join(programs)
    plan = Plan(
        name,
        joined.programs,
        extra=joined.extra,
        notes=joined.notes,
    )
    steps = [s for p in plan.programs for s in p.steps] + joined.extra
    plan.steps = steps
    order = {step: i for i, step in enumerate(steps)}
    last = joined.resolved
    plan.latest = set(last.values())
    _name_models(plan, list(last.values()))
    retired = {s for s in joined.retired if isinstance(s, Stub)}
    for step in steps:
        if isinstance(step, Stub) and step not in plan.names:
            if step not in retired:
                plan.names[step] = plan.claims.claim(
                    plain(step.output.written)
                )
    for step in steps:
        if step in joined.stubbed or step in retired:
            plan.settle(step, Kind.STUBBED)
    last_targets = [
        s
        for s in steps
        if isinstance(s, Step)
        and not s.output.working
        and last[(s.output.library, s.output.name)] is s
    ]
    seeded = _seeded(last_targets, last, order)
    for step in seeded:
        plan.seeds[step] = plan.claims.claim(plain(step.output.written))
        plan.names[step] = plan.seeds[step]
        plan.settle(step, Kind.SEED)
    older: list[Step] = []
    targets: list[Step] = []
    for step in steps:
        if isinstance(step, Stub):
            if step in retired:
                continue
            plan.settle(step, Kind.STUB)
            for read in step.inputs:
                if read.writer is None and not read.working:
                    _stage(plan, step, read)
        elif step.output.working:
            continue
        elif last[(step.output.library, step.output.name)] is not step:
            older.append(step)
        else:
            targets.append(step)
    for step in sorted(targets, key=joined.rank.__getitem__):
        chain = _chain(step, last, order, seeded)
        reason = _reads_a_stub_writer(chain, plan) or _cannot_write(
            step, chain, plan
        )
        if reason:
            plan.settle(step, Kind.SKIPPED, reason=reason)
            continue
        before = plan.checkpoint()
        try:
            model = _model(step, chain, plan)
        except Exception as error:
            plan.rollback(before)
            reason = f"not built, {fault(error)}"
            plan.settle(step, Kind.SKIPPED, reason=reason)
        else:
            plan.settle(step, Kind.TARGET, model=model)
            for member in chain:
                plan.settle(member, Kind.FOLDED)
    unread = set(_unread(steps))
    for step in steps:
        if step in plan.fates:
            continue
        if step in unread:
            plan.settle(step, Kind.UNREAD)
        elif step.output.working:
            plan.settle(step, Kind.UNUSED)
        else:
            why = joined.retired.get(
                step, "written again later, and nothing reads this version"
            )
            plan.settle(step, Kind.SKIPPED, reason=why)
    return plan


def _seeded(
    targets: list[Step],
    last: dict[tuple[str, str], Step | Stub],
    order: dict[Step | Stub, int],
) -> dict[Step, None]:
    """Find the typed-in rows that more than one model reads.

    Those rows become a seed.

    Args:
        targets: The last writers of the permanent tables.
        last: The last writer of each table, by library and name.
        order: The program position of each step.

    Returns:
        The steps to seed, as the keys of a dict.
    """
    uses: dict[Step, int] = {}
    for target in targets:
        for step in _chain(target, last, order, set()):
            if step.tree.meta.get("typed_rows"):
                uses[step] = uses.get(step, 0) + 1
    return dict.fromkeys(s for s, count in uses.items() if count > 1)


def _is_model(
    step: Step | Stub, last: dict[tuple[str, str], Step | Stub]
) -> bool:
    """Say whether a step is the last writer of its table.

    Such a step is a model of its own, which the others read with a `ref`.

    Args:
        step: The step to check.
        last: The last writer of each table, by library and name.

    Returns:
        True when the step is the last writer of its table.
    """
    return last.get((step.output.library, step.output.name)) is step


def _chain(
    step: Step,
    last: dict[tuple[str, str], Step | Stub],
    order: dict[Step | Stub, int],
    seeds: set[Step] | dict[Step, None],
) -> list[Step]:
    """Find the steps folded into the model of `step`.

    These are every step that wrote a version of a table it reads, unless
    that is a model of its own (or a Stub), which the model reads through a
    `ref`.

    Args:
        step: The step whose model is being made.
        last: The last writer of each table, by library and name.
        order: The program position of each step.
        seeds: The steps that became seeds, which are read, not folded.

    Returns:
        The folded steps, in program order.
    """
    found: set[Step] = set()
    todo = [step]
    while todo:
        for read in todo.pop().inputs:
            writer = read.writer
            if (
                isinstance(writer, Step)
                and writer not in found
                and writer not in seeds
                and not _is_model(writer, last)
            ):
                found.add(writer)
                todo.append(writer)
    return sorted(found, key=order.__getitem__)


def _unread(steps: list[Step | Stub]) -> list[Step]:
    """Find the working steps that nothing uses.

    A working step is used when a target, a Stub or a step that one of
    them reads uses it.

    Args:
        steps: Every step in the plan.

    Returns:
        The working steps that no target, Stub or used step reads.
    """
    todo = [s for s in steps if isinstance(s, Stub) or not s.output.working]
    seen = set(todo)
    while todo:
        for read in todo.pop().inputs:
            writer = read.writer
            if writer is not None and writer not in seen:
                seen.add(writer)
                todo.append(writer)
    return [s for s in steps if isinstance(s, Step) and s not in seen]


def _name_models(plan: Plan, steps: list[Step | Stub]) -> None:
    """Name each model for its table, spelled as a dbt name.

    See `names.plain`. The warehouse table keeps the SAS spelling through an
    alias. Tables that become the same name are flagged: in one library the
    later ones get `_2`, `_3` and keep their alias; across libraries each is
    prefixed with its library and has no alias, so two tables never share a
    name in one dataset.

    Args:
        plan: The plan whose names, aliases and flags are set.
        steps: The last writer of each table.
    """
    groups: dict[str, list[Step | Stub]] = {}
    for step in steps:
        groups.setdefault(plain(step.output.name), []).append(step)
    for group in groups.values():
        libraries = {s.output.library for s in group}
        for step in group:
            out = step.output
            base = plain(out.written)
            if len(libraries) > 1:
                name = plan.claims.claim(f"{plain(out.library)}_{base}")
            else:
                name = plan.claims.claim(base)
                if name != out.written and isinstance(step, Step):
                    plan.aliases[step] = out.written
            plan.names[step] = name
            if len(group) > 1:
                how = (
                    "the models are named <library>_<name>"
                    if len(libraries) > 1
                    else "the later ones get _2, _3"
                )
                step.flags = (
                    *step.flags,
                    Flag(
                        "same-name",
                        f"{out.label} becomes the same dbt name as another "
                        f"table; {how}; this one is {name}",
                    ),
                )


def _reads_a_stub_writer(chain: list[Step], plan: Plan) -> str | None:
    """Say why a chain reads a writer that went into a Stub.

    Such a writer has no model and cannot be folded into another. No read
    should reach one, but a model that did would claim a step twice.

    Args:
        chain: The steps folded into a model.
        plan: The plan with the fate of each step.

    Returns:
        The reason the model cannot be built, or None when it can.
    """
    for s in chain:
        fate = plan.fates.get(s)
        if fate is not None and fate.kind is Kind.STUBBED:
            return (
                f"reads {s.output.label} through a writer that went into "
                "a Stub"
            )
    return None


def _cannot_write(step: Step, chain: list[Step], plan: Plan) -> str | None:
    """Say why a chain reads a table that is not a model.

    A read of a table that has no model, and is not folded into the chain,
    means the model cannot be built.

    Args:
        step: The target step the model is for.
        chain: The steps folded into the model.
        plan: The plan with the fate of each step.

    Returns:
        The reason the model cannot be built, or None when it can.
    """
    for member in (*chain, step):
        for read in member.inputs:
            if read.writer is None or read.writer in chain:
                continue
            if not plan.written(read.writer):
                return f"reads {read.label}, which is not a model"
    return None


def _model(step: Step, chain: list[Step], plan: Plan) -> Model:
    """Build the mart for a target step.

    The chain becomes CTEs, and the tables it reads become imports or
    further CTEs.

    Args:
        step: The target step whose mart is built.
        chain: The steps folded into the mart, in program order.
        plan: The plan the mart is part of.

    Returns:
        The mart for the target.

    Raises:
        AssertionError: The chain does not end with the target step.
    """
    members = [*chain, step]
    inside = set(chain)
    refs: dict[str, TableRef] = {}
    ref_of: dict[tuple[Step, TableRef], str] = {}
    for member in members:
        for read in member.inputs:
            if read.writer not in inside:
                ref_of[member, read] = _ref(read, member, plan)
                refs.setdefault(ref_of[member, read], read)
    imported = _import_names(refs)
    imports = tuple(Import(imported[r], t, r) for r, t in refs.items())
    taken = Claims(
        [*imported.values(), "final", *RESERVED, *_columns(members)]
    )
    cte_of: dict[Step, str] = {}
    ctes = []
    for member in members:
        tree = member.tree.copy()
        tables = {
            (read.library, read.name): (
                cte_of[read.writer]  # ty: ignore[invalid-argument-type]
                if read.writer in inside
                else imported[ref_of[member, read]]
            )
            for read in member.inputs
        }
        _follow_tables(tree, tables)
        _keep_column_spelling(tree)
        ctes += _stages(tree, taken, ctes)
        if member is step:
            return Model(
                plan.names[step],
                step,
                imports,
                tuple(ctes),
                tree,
                plan.aliases.get(step),
                _comment(step),
            )
        if _is_copy(tree):
            cte_of[member] = next(iter(tables.values()))
            continue
        if not tree.args.get("limit"):
            tree.set("order", None)
        names = _candidates(member, members)
        if tree.meta.get("data_step"):
            # named for the SAS table it makes, where that name is free
            out = member.output
            names = [
                plain(out.name),
                plain(f"{out.library}_{out.name}"),
            ] + names
        name = taken.claim(*names)
        cte_of[member] = name
        ctes.append(Cte(name, tree, _comment(member)))
    raise AssertionError("a chain ends with its step")


def _stages(tree: exp.Select, taken: Claims, made: list[Cte]) -> list[Cte]:
    """Move each marked subquery of `tree` out to a CTE.

    The subqueries move innermost first. A query already in `made` is read
    again rather than written twice.

    Args:
        tree: The query whose marked subqueries are moved.
        taken: The names already used in the model.
        made: The CTEs already written for the model.

    Returns:
        The new CTEs, innermost first.
    """
    found: list[Cte] = []
    for node in reversed(list(tree.find_all(exp.Subquery))):
        hint = node.meta.get("stage")
        if not hint:
            continue
        same = [c.name for c in [*made, *found] if c.tree == node.this]
        if same:
            name = same[0]
        else:
            name = taken.claim(plain(hint), f"{plain(hint)}_rows")
            found.append(Cte(name, node.this, ""))
        table = exp.Table(this=exp.to_identifier(name))
        if node.meta.get("keep_alias") and node.alias.lower() != name.lower():
            table.set(
                "alias", exp.TableAlias(this=exp.to_identifier(node.alias))
            )
        node.replace(table)
    return found


def _candidates(member: Step, members: list[Step]) -> list[str]:
    """Name a step's CTE.

    Working tables of one name in two libraries are told apart by library;
    a version of a target that is written again later is named as earlier.

    Args:
        member: The step whose CTE is named.
        members: The steps of the model, the step and the chain.

    Returns:
        The candidate names, plainest first.
    """
    out = member.output
    libraries = {
        m.output.library for m in members if m.output.name == out.name
    }
    return candidates(
        out.name,
        member.tree,
        library=out.library if len(libraries) > 1 else "",
        earlier=not out.working,
    )


def _comment(step: Step) -> str:
    """Find the SAS comment above the statement that holds the query.

    The comment is kept with the CTE or model, so the SQL says where the
    step came from.

    Args:
        step: The step whose comment is wanted.

    Returns:
        The comment, or "" when the step has none.
    """
    for statement in step.statements:
        if statement.keyword not in ("proc", "quit"):
            return statement.comment
    return ""


def _is_copy(tree: exp.Select) -> bool:
    """Say whether a query only reads a table, unchanged.

    Reading `select * from <table>` is the same as reading the table, so
    such a step is not made into a CTE.

    Args:
        tree: The query to check.

    Returns:
        True when the query is `select * from <table>` and nothing else.
    """
    kept = {key for key, value in tree.args.items() if value}
    return (
        kept == {"expressions", "from_"}
        and all(isinstance(e, exp.Star) for e in tree.expressions)
        and not any(tree.expressions[0].args.values())
        and isinstance(tree.args["from_"].this, exp.Table)
    )


def _columns(members: list[Step]) -> set[str]:
    """Collect the column names and aliases the queries use.

    No CTE may take one of these names.

    Args:
        members: The steps of the model.

    Returns:
        The lower-cased column names and aliases.
    """
    names: set[str] = set()
    for member in members:
        for node in member.tree.find_all(exp.Column, exp.Alias):
            names.add(node.alias_or_name.lower())
    return names


def _follow_tables(
    tree: exp.Select, tables: dict[tuple[str, str], str]
) -> None:
    """Point each table read at the CTE that holds it.

    A column written with the table's name (`trips.id`, `ods.trips.id`)
    follows it. A table with an alias keeps the alias.

    Args:
        tree: The query to rewrite in place.
        tables: The CTE that holds each table, by library and name.
    """
    plain_names: dict[tuple[str, str], str] = {}
    for table in tree.find_all(exp.Table):
        key = (library_of(table.db), table.name.lower())
        if key not in tables:
            continue
        if not table.alias:
            plain_names[key] = tables[key]
        table.set("db", None)
        table.set("this", exp.to_identifier(tables[key]))
    _requalify_columns(tree, plain_names)


def _requalify_columns(
    tree: exp.Select, plain_names: dict[tuple[str, str], str]
) -> None:
    """Move columns that name a table to the CTE that holds it.

    A column is moved by library and name where it has both, and by name
    alone where only one table of that name is read.

    Args:
        tree: The query to rewrite in place.
        plain_names: The CTE that holds each unaliased table read.
    """
    by_name = {}
    for (_library, name), cte in plain_names.items():
        by_name[name] = None if name in by_name else cte
    # a column written with a join's own alias stays with it
    aliases = {
        node.alias.lower()
        for node in tree.find_all(exp.Table, exp.Subquery)
        if node.alias
    }
    for column in tree.find_all(exp.Column):
        if not column.table or column.table.lower() in aliases:
            continue
        key = (column.db.lower(), column.table.lower())
        cte = plain_names.get(key) if column.db else by_name.get(key[1])
        if cte:
            column.set("db", None)
            column.set("catalog", None)
            column.set("table", exp.to_identifier(cte))


def _keep_column_spelling(final: exp.Select) -> None:
    """Keep a column's spelling through an alias.

    Staging names are lower case. A column the code spells otherwise keeps
    its spelling in the output through an alias.

    Args:
        final: The final query of the model, rewritten in place.
    """
    for i, item in enumerate(final.expressions):
        if isinstance(item, exp.Column) and item.name != item.name.lower():
            lowered = item.copy()
            lowered.this.set("this", item.name.lower())
            final.expressions[i] = exp.alias_(lowered, item.this.copy())


def _import_names(refs: dict[str, TableRef]) -> dict[str, str]:
    """Name each import CTE for its table.

    A table named like another import, or like a SQL word, is prefixed with
    its library.

    Args:
        refs: The table each ref reads.

    Returns:
        The CTE name for each ref.
    """
    bases = {r: plain(t.name) for r, t in refs.items()}
    taken = Claims(["final"])
    names = {}
    for ref, table in refs.items():
        base = bases[ref]
        crowded = list(bases.values()).count(base) > 1
        if crowded or base.lower() in RESERVED:
            base = f"{plain(table.library)}_{base}"
        names[ref] = taken.claim(base)
    return names


def _ref(read: TableRef, step: Step, plan: Plan) -> str:
    """Find the model a read refs.

    That is the mart that wrote the table, or the staging view over the
    source.

    Args:
        read: The table read.
        step: The step that reads it.
        plan: The plan with the models and staging views.

    Returns:
        The name the read refs.
    """
    if read.writer:
        return plan.names[read.writer]
    return _stage(plan, step, read).name


def _stage(plan: Plan, step: Step | Stub, read: TableRef) -> Staging:
    """Get the staging view for a read, making it when needed.

    Each source table has one view, which every step reading it shares.

    Args:
        plan: The plan the view is part of.
        step: The step that reads the table.
        read: The table read.

    Returns:
        The staging view over the table.
    """
    key = (read.library, read.name)
    if key not in plan.staging:
        table = plain(read.name).lower()
        plural = table if table.endswith("s") else table + "s"
        library = plain(read.library).lower()
        sources = plan.source_claims.setdefault(read.library, Claims())
        plan.staging[key] = Staging(
            read.library,
            read.name,
            read.written or read.name,
            plan.claims.claim(f"stg_{library}__{plural}"),
            sources.claim(table),
        )
    staging = plan.staging[key]
    staging.steps.append(step)
    staging.text_columns = staging.text_columns | read.text_columns
    if staging.columns is None or read.columns is None:
        staging.columns = None
    else:
        staging.columns = tuple(dict.fromkeys(staging.columns + read.columns))
    return staging
