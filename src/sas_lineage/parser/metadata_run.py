"""Read a promoted metadata run folder (spec #68 section 2).

Only a promoted `<run_id>/` folder is accepted: the folder rename is the
completeness signal, so a loose response has no way to prove it is whole.
"""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from sas_lineage.flag_refs import flow_ref, job_ref
from sas_lineage.ids import flow_id, job_id
from sas_lineage.models import Flag, FlagReason, Trigger
from sas_lineage.parser.extractors.libname import infer_layer
from sas_lineage.parser.table_identity import Library

_RESPONSE = re.compile(r"(?P<run>.+)_req\d{3}\.xml")


_TRIGGER_TYPES = frozenset({"time", "file", "dependency"})
_STALE_AFTER = timedelta(days=30)


class MetadataRunError(Exception):
    """The run folder cannot be used; no provenance.json is written.

    Raised for a partial run, a missing file, or files that disagree.
    """


@dataclass
class MetaJob:
    """One job of a promoted run, as the run names it.

    The id is the job id of the deployed file stem, the meta_id is the id
    the metadata gives the job, and folder_path is its Tree path there.
    """

    id: str
    name: str
    meta_id: str
    folder_path: str


@dataclass
class JobTables:
    """The (libref, name) tables one source says a job reads and writes.

    The librefs are kept by table name, upper-cased, so that a table can be
    given the libref it was read or written under.
    """

    inputs: set[tuple[str, str]] = field(default_factory=set)
    outputs: set[tuple[str, str]] = field(default_factory=set)
    input_librefs: dict[str, str] = field(default_factory=dict)
    output_librefs: dict[str, str] = field(default_factory=dict)

    def add(self, direction: str, libref: str, name: str) -> bool:
        """Union one row into the job's inputs or outputs.

        Args:
            direction: Either `input` or `output`.
            libref: The libref of the table.
            name: The name of the table.

        Returns:
            True when the row was added; False when the direction is unknown.
        """
        sides = {
            "input": (self.inputs, self.input_librefs),
            "output": (self.outputs, self.output_librefs),
        }.get(direction)
        if sides is None:
            return False
        sides[0].add((libref, name))
        sides[1][name.upper()] = libref
        return True


@dataclass
class ExistingJob(JobTables):
    """What the copy of the existing output says about one job.

    Its flow names and triggers come on top of the tables it reads and
    writes.
    """

    flow_names: list[str] = field(default_factory=list)
    triggers: list[Trigger] = field(default_factory=list)


@dataclass
class MetadataRun:
    """What a promoted run folder holds once it is read.

    It holds the run id, the jobs, the flows, the existing output, the
    libraries, and the Flags raised while the folder was read.
    """

    run_id: str
    jobs: list[MetaJob] = field(default_factory=list)
    flow_names: list[str] = field(default_factory=list)
    existing: dict[str, ExistingJob] = field(default_factory=dict)
    extracted_at: str | None = None
    existing_output_modified_at: str | None = None
    libraries: list[Library] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV file of the run folder as rows keyed by column name.

    Args:
        path: The CSV file, which must be in the run folder.

    Returns:
        One dict per row, keyed by the column names.

    Raises:
        MetadataRunError: When the file is missing.
    """
    if not path.is_file():
        raise MetadataRunError(f"run folder lacks {path.name}")
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def _check_run_ids(
    run_dir: Path, responses: list[Path], *tables: list[dict[str, str]]
) -> str:
    """Check that every file of the run names the same run, and give it.

    The folder name, the run_id of each table row and the run named in each
    response file name must all agree.

    Args:
        run_dir: The promoted run folder.
        responses: The response XML files of the run.
        tables: The rows of each CSV table, each with a run_id column.

    Returns:
        The run id.

    Raises:
        MetadataRunError: When the files disagree on the run id.
    """
    found = {run_dir.name}
    for rows in tables:
        found.update(r["run_id"] for r in rows)
    for path in responses:
        found.add(_RESPONSE.fullmatch(path.name)["run"])
    if len(found) != 1:
        raise MetadataRunError(
            f"files disagree on run id: {', '.join(sorted(found))}"
        )
    return found.pop()


def _libraries(root: ET.Element) -> list[Library]:
    """The SAS libraries that a response declares.

    Args:
        root: The root element of a response XML.

    Returns:
        Each library with a Libref, its Engine, and its layer worked out
        from the Libref.
    """
    return [
        Library(
            libref=el.get("Libref", "").upper(),
            engine=el.get("Engine", "BASE").upper() or "BASE",
            layer=infer_layer(el.get("Libref", ""), ""),
        )
        for el in root.iter("SASLibrary")
        if el.get("Libref")
    ]


def _folder_path(job: ET.Element) -> str:
    """The folder path of a job, from its Tree elements.

    Args:
        job: A Job element of a response XML.

    Returns:
        The names of the job's Trees, joined with slashes.
    """
    trees = job.findall("Trees/Tree")
    return "/".join(t.get("Name", "") for t in trees)


def join_flow(
    job_flows: list[str], all_flows: list[str], flow_name: str
) -> None:
    """Put a job in a flow.

    Each list keeps first-seen order, with no repeats.

    Args:
        job_flows: The flow names of the job; added to.
        all_flows: The flow names of the run; added to.
        flow_name: The flow the job is in.
    """
    if flow_name not in job_flows:
        job_flows.append(flow_name)
    if flow_name not in all_flows:
        all_flows.append(flow_name)


def _read_existing(run: MetadataRun, rows: list[dict[str, str]]) -> None:
    """Read the existing output rows into the run and its jobs.

    The first row gives the extract time and the time the existing output
    was last modified. Each row adds a flow, a trigger and a table to its
    job.

    Args:
        run: The run to fill; its jobs and flows are added to.
        rows: The rows of the existing output file.

    Raises:
        MetadataRunError: For an unknown trigger type or direction.
    """
    if rows:
        run.extracted_at = rows[0]["extracted_at"]
        run.existing_output_modified_at = rows[0]["source_modified_at"]
    for r in rows:
        ident = job_id(r["job_name"])
        job = run.existing.setdefault(ident, ExistingJob())
        join_flow(job.flow_names, run.flow_names, r["flow_name"])
        if r["trigger_text"]:
            if r["trigger_type"] not in _TRIGGER_TYPES:
                raise MetadataRunError(
                    f"unknown trigger type {r['trigger_type']!r}"
                )
            trigger = Trigger(r["trigger_type"], r["trigger_text"])
            if trigger not in job.triggers:
                job.triggers.append(trigger)
        if not job.add(r["direction"], r["table_libref"], r["table_name"]):
            raise MetadataRunError(f"unknown direction {r['direction']!r}")


def _stale_flags(run: MetadataRun) -> list[Flag]:
    """Flag the flows whose existing output was modified too long before.

    The output is stale when the extract is more than thirty days after its
    last modification. Nothing is flagged when the times are missing.

    Args:
        run: The run to check.

    Returns:
        One SOURCE_STALE Flag for each flow of the run, or none.
    """
    if not (run.extracted_at and run.existing_output_modified_at):
        return []
    extracted = datetime.fromisoformat(run.extracted_at)
    modified = datetime.fromisoformat(run.existing_output_modified_at)
    if extracted - modified <= _STALE_AFTER:
        return []
    return [
        Flag(
            ref_id=flow_ref(flow_id(name)),
            reason=FlagReason.SOURCE_STALE,
            context=(
                f"existing output last modified "
                f"{run.existing_output_modified_at}; "
                f"extracted {run.extracted_at}"
            ),
            snippet="",
        )
        for name in run.flow_names
    ]


def two_flow_flags(flows_by_job: dict[str, list[str]]) -> list[Flag]:
    """Flag each job that sits in more than one flow.

    Args:
        flows_by_job: The flow names of each job, by job id.

    Returns:
        One JOB_IN_TWO_FLOWS Flag for each such job.
    """
    return [
        Flag(
            ref_id=job_ref(ident),
            reason=FlagReason.JOB_IN_TWO_FLOWS,
            context=f"flows: {', '.join(flows)}",
            snippet="",
        )
        for ident, flows in flows_by_job.items()
        if len(flows) > 1
    ]


def load_run(run_dir: Path) -> MetadataRun:
    """Read a promoted run folder into a MetadataRun.

    A folder whose name ends in `.partial` did not finish, and is refused.

    Args:
        run_dir: The promoted run folder.

    Returns:
        The run, with its jobs, flows, existing output and Flags.

    Raises:
        MetadataRunError: For a partial run, a missing file, no response
            XML, or files that disagree on the run id.
    """
    if run_dir.name.endswith(".partial"):
        raise MetadataRunError(
            f"{run_dir.name} is a .partial run: the extract did not finish"
        )
    responses = sorted(
        p for p in run_dir.iterdir() if _RESPONSE.fullmatch(p.name)
    )
    existing = _read_csv(run_dir / "existing_output.csv")
    requested = _read_csv(run_dir / "requested_jobs.csv")
    if not responses:
        raise MetadataRunError("run folder holds no response XML")
    run = MetadataRun(_check_run_ids(run_dir, responses, existing, requested))
    _read_existing(run, existing)
    run.flags.extend(_stale_flags(run))
    run.flags.extend(
        two_flow_flags({i: j.flow_names for i, j in run.existing.items()})
    )

    stems = {r["job_meta_id"]: r["job_name"] for r in existing}
    returned: set[str] = set()
    for path in responses:
        root = ET.parse(path).getroot()
        run.libraries.extend(_libraries(root))
        for el in root.findall("Objects/Job"):
            meta_id, meta_name = el.get("Id", ""), el.get("Name", "")
            returned.add(meta_id)
            stem = stems.get(meta_id, meta_name)
            ident = job_id(stem)
            if stem != meta_name:
                run.flags.append(
                    Flag(
                        ref_id=job_ref(ident),
                        reason=FlagReason.JOB_NAME_MISMATCH,
                        context=(
                            f"deployed file stem {stem}; "
                            f"metadata Job name {meta_name}"
                        ),
                        snippet="",
                    )
                )
            run.jobs.append(MetaJob(ident, stem, meta_id, _folder_path(el)))

    names = {r["job_meta_id"]: r["job_name"] for r in existing}
    names.update({j.meta_id: j.name for j in run.jobs})
    in_copy = {r["job_meta_id"] for r in existing}
    in_request = {r["job_meta_id"] for r in requested}
    for meta_id in sorted(in_copy ^ in_request):
        name = names.get(meta_id)
        run.flags.append(
            Flag(
                ref_id=job_ref(job_id(name) if name else meta_id),
                reason=FlagReason.MEMBERSHIP_MISMATCH,
                context=(
                    f"job {meta_id} is in the "
                    + (
                        "existing output only"
                        if meta_id in in_copy
                        else "requested jobs only"
                    )
                ),
                snippet="",
            )
        )

    for meta_id in dict.fromkeys(r["job_meta_id"] for r in requested):
        if meta_id in returned:
            continue
        name = stems.get(meta_id)
        run.flags.append(
            Flag(
                ref_id=job_ref(job_id(name) if name else meta_id),
                reason=FlagReason.JOB_NOT_RETURNED,
                context=f"requested job {meta_id} absent from the responses",
                snippet="",
            )
        )
    return run
