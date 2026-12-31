"""Several programs, one project.

A table that a program of the folder writes is made by a model, and a read
of it in any other program is a `ref()` to that model; any other table is a
source. Nothing here looks at the order of the files: the programs are put
in an order of their own text first, so renaming files changes nothing.

Before anything is written, this settles three things that would stop dbt
(two models of one name, a loop) or give wrong rows without a word:

- a program that reads a table before it writes it, when another program
  writes it too, reads a version the code does not settle: a Stub;
- a table with several writers is the rows of all of them added together
  when every writer appends and none has a key, and otherwise one Stub that
  names every writer;
- tables that read each other in a loop are each a Stub that names the loop.

It changes the programs it is given: reads are rebound across programs,
and a step that reads an unsettled version is replaced by a Stub.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field, replace

from sqlglot import exp

from sas_lineage.translator.steps import (
    Flag,
    Program,
    Step,
    Stub,
    TableRef,
)

ONLY_ADDED = (
    "reads a table that no program makes and that is only appended to, so "
    "its rows are only the added rows; the rows already in the table are "
    "not in them"
)
Key = tuple[str, str]
Made = Step | Stub


@dataclass(eq=False)
class Added(Step):
    """The rows of every writer of a table, added together.

    No writer matches rows on a key, so the rows of all of them make up the
    table.
    """

    writers: tuple[Made, ...] = ()

    @property
    def place(self) -> str:
        """The places of the writers, joined with a semicolon.

        Each place is the program file and line the writer comes from.
        """
        return _places(self.writers)


@dataclass(eq=False)
class WritersStub(Stub):
    """The one Stub for a table written by several programs, or in a loop.

    It names every writer.
    """

    writers: tuple[Made, ...] = ()

    @property
    def place(self) -> str:
        """The places of the writers, joined with a semicolon.

        Each place is the program file and line the writer comes from.
        """
        return _places(self.writers)


@dataclass(frozen=True)
class Note:
    """One line of the report's part on several writers and loops.

    `kind` says which part; `table` names the table; `text` is the line.
    """

    kind: str
    table: str
    text: str


@dataclass
class Joined:
    """What `fold` needs from the joining.

    `resolved` says what makes each permanent table, in the order the
    tables first appear; `extra` are the steps made here, which no program
    holds; `retired` are writers that no longer have a model of their own,
    with the reason; `rank` is an order in which a model comes after every
    model it refs.
    """

    programs: list[Program]
    resolved: dict[Key, Made] = field(default_factory=dict)
    extra: list[Made] = field(default_factory=list)
    retired: dict[Made, str] = field(default_factory=dict)
    stubbed: set[Made] = field(default_factory=set)
    rank: dict[Made, int] = field(default_factory=dict)
    notes: list[Note] = field(default_factory=list)


def join(programs: list[Program]) -> Joined:
    """Settle how each permanent table is made, across the programs.

    Args:
        programs: The programs of the folder. They are changed in place.

    Returns:
        The joining: what makes each table, the extra steps, the retired
        writers, the order of the models and the notes for the report.
    """
    ordered = sorted(
        programs,
        key=lambda p: (tuple(s.text for s in p.statements), p.file),
    )
    joined = Joined(ordered)
    _settle_reads(joined)
    writers = _writers(ordered)
    _resolve(joined, writers)
    _rebind(joined)
    _flag_readers_of_appended(joined)
    for obj in joined.resolved.values():
        if isinstance(obj, WritersStub):
            obj.inputs = _reads_of(list(obj.writers), joined.programs)
    _loops(joined, writers)
    joined.extra = [
        o
        for o in joined.resolved.values()
        if isinstance(o, Added | WritersStub)
    ]
    _rank(joined, writers)
    return joined


def _key(ref: TableRef | Made) -> Key:
    """The library and name that identify a table.

    Args:
        ref: A read of a table, or a step that makes one.

    Returns:
        The library and the table name.
    """
    out = ref if isinstance(ref, TableRef) else ref.output
    return (out.library, out.name)


def _places(writers: tuple[Made, ...]) -> str:
    """Write the places of several writers as one text.

    Args:
        writers: The writing steps.

    Returns:
        Each writer's place, joined with a semicolon.
    """
    return "; ".join(w.place for w in writers)


def _all_steps(joined: Joined) -> list[Made]:
    """Collect every step of every program.

    Args:
        joined: The joining whose programs are read.

    Returns:
        The steps, in program order.
    """
    return [s for p in joined.programs for s in p.steps]


def _writers(ordered: list[Program]) -> dict[Key, list[Made]]:
    """Find the last step of each program that writes each permanent table.

    Args:
        ordered: The programs, in the order they are joined.

    Returns:
        For each table, the writing step of each program that writes it, in
        program order.
    """
    found: dict[Key, list[Made]] = {}
    for program in ordered:
        last: dict[Key, Made] = {}
        for step in program.steps:
            if not step.output.working:
                last[_key(step)] = step
        for key, step in last.items():
            found.setdefault(key, []).append(step)
    return found


def _rewrite(steps: list[Made], mapping: dict[Made, Made]) -> None:
    """Point the reads of steps at the steps that replace their writers.

    Args:
        steps: The steps whose reads are rewritten, in place.
        mapping: The step each replaced step is swapped for.
    """
    if not mapping:
        return
    for step in steps:
        if any(r.writer in mapping for r in step.inputs):
            step.inputs = tuple(
                replace(r, writer=mapping[r.writer])
                if r.writer in mapping
                else r
                for r in step.inputs
            )


def _settle_reads(joined: Joined) -> None:
    """Replace each read of a table that is not settled with a Stub.

    A step that reads a table its program has not made (it writes it
    later, or only appends to it), while another program writes it too, is
    a Stub.

    Args:
        joined: The joining, whose programs are changed in place.
    """
    ordered = joined.programs
    writes = [
        {_key(s) for s in p.steps if not s.output.working} for p in ordered
    ]
    who: dict[Key, list[int]] = {}
    for i, keys in enumerate(writes):
        for key in keys:
            who.setdefault(key, []).append(i)
    final = _writers(ordered)
    mapping: dict[Made, Made] = {}
    for i, program in enumerate(ordered):
        for n, step in enumerate(program.steps):
            for read in step.inputs:
                key = _key(read)
                if (
                    (read.writer is not None and not _appends(read.writer))
                    or (_appends(step) and key == _key(step))
                    or read.working
                    or key not in writes[i]
                    or who[key] == [i]
                ):
                    continue
                others = tuple(w for w in final[key] if w not in program.steps)
                stub = _unsettled(step, read, others)
                mapping[step] = stub
                program.steps[n] = stub
                joined.notes.append(
                    Note("read", read.label, f"{step.place}: {stub.reason}")
                )
                break
    _rewrite(_all_steps(joined), mapping)


def _appends(writer: Made) -> bool:
    """Tell whether a step only adds rows to its table.

    Args:
        writer: The step to check.

    Returns:
        True when the step is a plain step that appends.
    """
    return isinstance(writer, Step) and writer.appends


def _unsettled(step: Made, read: TableRef, others: tuple[Made, ...]) -> Stub:
    """Make the Stub that replaces a step reading an unsettled version.

    Args:
        step: The step that reads the table.
        read: The read of the table that is not settled.
        others: The other writers of the table, from other programs.

    Returns:
        The Stub, with the reason it cannot be settled.
    """
    reason = (
        f"reads {read.label} when its program has not made it, and "
        f"{_places(others)} also write it; the code does not say which "
        "version it reads"
    )
    return Stub(
        step.output,
        step.inputs,
        reason,
        step.statements,
        getattr(step, "siblings", ()),
        step.flags,
        getattr(step, "unknown_reads", ()),
    )


def _resolve(joined: Joined, writers: dict[Key, list[Made]]) -> None:
    """Decide what makes each table that has writers.

    A table with one writer is made by it. A table with several is the rows
    of them added together, or one Stub that names them all.

    Args:
        joined: The joining, whose resolved tables and notes are filled in.
        writers: The writing steps of each table, from `_writers`.
    """
    moved: dict[Made, Made] = {}
    for key, found in writers.items():
        if len(found) == 1:
            joined.resolved[key] = found[0]
            continue
        why = _not_a_union(found)
        if why is None:
            obj: Made = _added(key, found)
            how = "rows added together"
        else:
            obj = _several(key, found, why)
            how = f"Stub, {obj.reason}"
        joined.resolved[key] = obj
        joined.notes.append(
            Note(
                "writers",
                obj.output.label,
                f"{how}; written by {_places(tuple(found))}",
            )
        )
        moved.update(
            {w: obj for w in found if why is not None or isinstance(w, Stub)}
        )
        for w in found:
            joined.retired[w] = f"{obj.output.label} has several writers"
            if why is not None:
                joined.stubbed.add(w)
    _rewrite(_all_steps(joined), moved)


def _not_a_union(found: list[Made]) -> str | None:
    """Why the writers' rows cannot just be added together, or None.

    Args:
        found: The writing steps of one table.

    Returns:
        The reason the rows cannot be added together, or None when they can.
    """
    stubs = [w for w in found if isinstance(w, Stub)]
    if stubs:
        named = "; ".join(f"{w.place}: {w.reason}" for w in stubs)
        return f"a writer is itself a Stub ({named})"
    if not all(w.appends for w in found):  # ty: ignore[unresolved-attribute]
        return "not every writer only adds rows"
    if any(w.key for w in found):  # ty: ignore[unresolved-attribute]
        return "a writer matches rows on a key"
    columns = [w.tree.named_selects for w in found]  # ty: ignore[unresolved-attribute]
    if any("*" in names or not names for names in columns):
        return "the columns of the writers are not all named"
    lowered = [sorted(n.lower() for n in names) for names in columns]
    if any(len(set(c)) != len(c) for c in lowered) or any(
        c != lowered[0] for c in lowered
    ):
        return "the writers do not make the same columns"
    return None


def _several(key: Key, found: list[Made], why: str) -> WritersStub:
    """Make the Stub for a table whose writers cannot be added together.

    Args:
        key: The library and name of the table.
        found: The writing steps of the table.
        why: The reason the rows cannot be added together.

    Returns:
        The Stub, which names every writer.
    """
    first = found[0].output
    reason = (
        f"{len(found)} programs write {first.label}, and their rows are "
        f"not just added together: {why}"
    )
    return WritersStub(
        TableRef(first.library, first.name, first.written),
        (),
        reason,
        tuple(s for w in found for s in w.statements),
        writers=tuple(found),
    )


def _added(key: Key, found: list[Made]) -> Added:
    """Make the step that adds together the rows of several writers.

    Args:
        key: The library and name of the table.
        found: The writing steps of the table, each adding rows.

    Returns:
        The step whose query unions the rows of each writer's part.
    """
    first = found[0].output
    parts = tuple(
        TableRef("work", f"{key[1]}_part_{i}", writer=w)
        for i, w in enumerate(found, 1)
    )
    wanted = found[0].tree.named_selects  # ty: ignore[unresolved-attribute]
    branches = []
    for part, w in zip(parts, found):
        own = {n.lower(): n for n in w.tree.named_selects}  # ty: ignore[unresolved-attribute]
        branches.append(
            exp.select(*(exp.column(own[n.lower()]) for n in wanted)).from_(
                exp.to_table(part.name)
            )
        )
    tree = branches[0]
    for branch in branches[1:]:
        tree = exp.union(tree, branch, distinct=False)
    return Added(
        TableRef(first.library, first.name, first.written),
        parts,
        tree,
        tuple(s for w in found for s in w.statements),
        writers=tuple(found),
    )


def _reads_of(
    found: list[Made], programs: list[Program]
) -> tuple[TableRef, ...]:
    """What the writers read.

    A read of an earlier version of the table itself, which only a writer's
    own program made and no model holds, is followed back to what that
    version read, so a Stub never reads the table it replaces.

    Args:
        found: The writing steps of the table.
        programs: The programs of the folder.

    Returns:
        The reads of the writers, each unique by table and writer.
    """
    seen: dict[tuple[Key, int], TableRef] = {}
    todo = list(found)
    visited = set(found)
    own = {
        s
        for p in programs
        if any(w in p.steps for w in found)
        for s in p.steps
    }
    while todo:
        for read in todo.pop(0).inputs:
            earlier = read.writer
            if earlier in own and _key(read) == _key(found[0]):
                if earlier not in visited:
                    visited.add(earlier)
                    todo.append(earlier)
                continue
            seen.setdefault((_key(read), id(read.writer)), read)
    return tuple(seen.values())


def _rebind(joined: Joined) -> None:
    """Point a read of a table another program writes at what makes it.

    Args:
        joined: The joining, whose programs are changed in place.
    """
    for program in joined.programs:
        mine = {_key(s) for s in program.steps if not s.output.working}
        for step in program.steps:
            if any(_bindable(r, mine, joined) for r in step.inputs):
                step.inputs = tuple(
                    replace(r, writer=joined.resolved[_key(r)])
                    if _bindable(r, mine, joined)
                    else r
                    for r in step.inputs
                )


def _flag_readers_of_appended(joined: Joined) -> None:
    """Flag each step that reads a table only appended to, never made.

    Such a step sees just the added rows.

    Args:
        joined: The joining, whose step flags are changed in place.
    """
    for step in _all_steps(joined):
        if isinstance(step, Step) and any(
            _appends(r.writer) or isinstance(r.writer, Added)
            for r in step.inputs
            if r.writer is not None
            and not r.working
            and not (_appends(step) and _key(r) == _key(step))
        ):
            step.flags = (*step.flags, Flag("read-of-appended", ONLY_ADDED))


def _bindable(read: TableRef, mine: set[Key], joined: Joined) -> bool:
    """Tell whether a read is of a table another program makes.

    Args:
        read: The read to check.
        mine: The tables the read's own program writes.
        joined: The joining, with the tables resolved so far.

    Returns:
        True when the read has no writer yet and the table is resolved by
        another program.
    """
    key = _key(read)
    return (
        read.writer is None
        and not read.working
        and key not in mine
        and key in joined.resolved
    )


def _model_reads(start: Made, made_by: dict[Made, Key]) -> set[Key]:
    """Find the tables whose models the start's model refs.

    Reads are followed through every step that has no model of its own.

    Args:
        start: The step whose model is searched.
        made_by: The table each model makes, by its step.

    Returns:
        The tables read by the model, directly or through steps.
    """
    found: set[Key] = set()
    seen: set[Made] = {start}
    todo: list[Made] = [start]
    while todo:
        for read in todo.pop().inputs:
            writer = read.writer
            if writer is None or isinstance(writer, Stub):
                continue
            if writer in made_by:
                found.add(made_by[writer])
            elif writer not in seen:
                seen.add(writer)
                todo.append(writer)
    return found


def _graph(joined: Joined) -> dict[Key, set[Key]]:
    """Map each model's table to the tables whose models it refs.

    Args:
        joined: The joining, with the tables resolved.

    Returns:
        For each table made by a step, the tables it reads.
    """
    made_by = {obj: key for key, obj in joined.resolved.items()}
    return {
        key: _model_reads(obj, made_by)
        for key, obj in joined.resolved.items()
        if isinstance(obj, Step)
    }


def _components(graph: dict[Key, set[Key]]) -> list[list[Key]]:
    """Find the strongly connected sets of tables.

    Uses Tarjan's algorithm, without recursion.

    Args:
        graph: The tables each table reads.

    Returns:
        Each set of tables that reads itself through a loop, sorted.
    """
    index: dict[Key, int] = {}
    low: dict[Key, int] = {}
    on: set[Key] = set()
    stack: list[Key] = []
    found: list[list[Key]] = []
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, iter(sorted(graph[root] & graph.keys())))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on.add(root)
        while work:
            node, children = work[-1]
            for child in children:
                if child not in index:
                    index[child] = low[child] = len(index)
                    stack.append(child)
                    on.add(child)
                    work.append(
                        (child, iter(sorted(graph[child] & graph.keys())))
                    )
                    break
                if child in on:
                    low[node] = min(low[node], index[child])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    part = []
                    while True:
                        top = stack.pop()
                        on.discard(top)
                        part.append(top)
                        if top == node:
                            break
                    found.append(sorted(part))
    return found


def _cycle(part: list[Key], graph: dict[Key, set[Key]]) -> list[Key]:
    """Find the shortest way round a loop, back to its first table.

    Each table in the way reads the next.

    Args:
        part: The tables of the loop, sorted.
        graph: The tables each table reads.

    Returns:
        The tables of the shortest loop, in the order they read each other.
    """
    start = part[0]
    inside = set(part)
    parent: dict[Key, Key | None] = {start: None}
    queue = [start]
    for node in queue:
        for child in sorted(graph[node] & inside):
            if child == start:
                path = [node]
                while parent[path[-1]] is not None:  # ty: ignore[invalid-argument-type]
                    path.append(parent[path[-1]])  # ty: ignore[invalid-argument-type]
                return path[::-1]  # ty: ignore[invalid-return-type]
            if child not in parent:
                parent[child] = node
                queue.append(child)
    return part


def _loops(joined: Joined, writers: dict[Key, list[Made]]) -> None:
    """Make each table in a loop of programs a Stub naming the loop.

    Args:
        joined: The joining, whose resolved tables, retired writers and
            notes are changed in place.
        writers: The writing steps of each table, from `_writers`.
    """
    graph = _graph(joined)
    mapping: dict[Made, Made] = {}
    for part in _components(graph):
        if len(part) < 2 and part[0] not in graph[part[0]]:
            continue
        way = _cycle(part, graph)
        label = {k: joined.resolved[k].output.label for k in part}
        steps = [
            f"{label[a]} reads {label[b]}"
            for a, b in zip(way, [*way[1:], way[0]])
        ]
        reason = (
            f"loop between programs: {', '.join(steps)}; dbt cannot order "
            "a loop, so every table in it is a Stub"
        )
        extra = [label[k] for k in part if k not in way]
        if extra:
            reason += f" (also tied into it: {', '.join(extra)})"
        made = []
        for key in part:
            found = writers[key]
            old = joined.resolved[key]
            first = found[0].output
            stub = WritersStub(
                TableRef(first.library, first.name, first.written),
                _reads_of(found, joined.programs),
                reason,
                tuple(s for w in found for s in w.statements),
                writers=tuple(found),
            )
            mapping[old] = stub
            joined.resolved[key] = stub
            made.append(f"{label[key]}: {stub.place}")
            for w in found:
                joined.retired[w] = (
                    f"{label[key]} is in a loop between programs"
                )
                joined.stubbed.add(w)
            joined.notes = [
                n
                for n in joined.notes
                if not (n.kind == "writers" and n.table == label[key])
            ]
        joined.notes.append(
            Note(
                "loop",
                ", ".join(label.values()),
                f"{reason}; written by {'; '.join(made)}",
            )
        )
    mapping = {k: v for k, v in mapping.items() if k is not v}
    _rewrite([*_all_steps(joined), *joined.resolved.values()], mapping)


def _rank(joined: Joined, writers: dict[Key, list[Made]]) -> None:
    """Give each model an order after the models it refs.

    Ties go to the order of the programs.

    Args:
        joined: The joining, whose rank is filled in.
        writers: The writing steps of each table, from `_writers`.
    """
    position = {s: i for i, s in enumerate(_all_steps(joined))}
    graph = _graph(joined)
    waiting = {k: set(d & graph.keys()) for k, d in graph.items()}
    users: dict[Key, list[Key]] = {}
    for key, deps in waiting.items():
        for dep in deps:
            users.setdefault(dep, []).append(key)

    def place(key: Key) -> int:
        """Find the latest position of a table's writers.

        Args:
            key: The library and name of the table.

        Returns:
            The position of the table's last writer in program order.
        """
        return max(position[w] for w in writers[key])

    ready = [(place(k), k) for k, d in waiting.items() if not d]
    heapq.heapify(ready)
    while ready:
        _, key = heapq.heappop(ready)
        joined.rank[joined.resolved[key]] = len(joined.rank)
        for user in users.get(key, []):
            waiting[user].discard(key)
            if not waiting[user]:
                heapq.heappush(ready, (place(user), user))
