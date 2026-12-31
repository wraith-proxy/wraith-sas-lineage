"""wraith_job and wraith_dataset facets: provenance OpenLineage lacks."""

from __future__ import annotations

from sas_lineage.flag_refs import parse_ref
from sas_lineage.ids import flag_id
from sas_lineage.models import FlagReason
from sas_lineage.trace import Tracer

PRODUCER = "https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage"
_SITE = "https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/"
JOB_SCHEMA_URL = _SITE + "schemas/wraith_job.json"
DATASET_SCHEMA_URL = _SITE + "schemas/wraith_dataset.json"
STATEMENTS_SCHEMA_URL = _SITE + "schemas/wraith_statements.json"
GAPS_SCHEMA_URL = _SITE + "schemas/wraith_gaps.json"


class FlagRouter:
    """Index the flags by the job, table and column they land on."""

    def __init__(self, provenance: dict) -> None:
        """Indexes each flag of the provenance by where it lands.

        A flag on a hop lands on the column that hop writes. A flag on a
        flow lands on each job of that flow.

        Args:
            provenance: The provenance document, with its flags and jobs.
        """
        columns = {c["id"]: c for c in provenance["columns"]}
        flow_jobs: dict[str, list[str]] = {}
        for job in provenance["jobs"]:
            flow_jobs.setdefault(job["flow_id"], []).append(job["id"])
        hop_target = {}
        for row in provenance["lineage_chain"]:
            hop_target[row["hop_id"]] = row["mart_column_id"]
            hop_target[row["id"]] = row["mart_column_id"]
        self.by_job: dict[str, list[dict]] = {}
        self.by_table: dict[str, list[str]] = {}
        self.by_column: dict[str, list[str]] = {}
        self.entries: dict[str, dict] = {}
        for flag in provenance["flags"]:
            ref = parse_ref(flag["ref_id"])
            fid = flag_id(flag["ref_id"], flag["reason"])
            entry = {
                "id": fid,
                "ref": flag["ref_id"],
                "reason": flag["reason"],
            }
            if flag["reason"] == FlagReason.KIND_CONFLICT:
                entry["context"] = flag["context"]
            self.entries[fid] = entry
            if ref.kind == "job":
                self.by_job.setdefault(ref.id, []).append(entry)
            elif ref.kind == "step" and ref.step:
                self.by_job.setdefault(ref.step.job_id, []).append(entry)
            elif ref.kind == "flow":
                for job_id in flow_jobs.get(ref.id, []):
                    self.by_job.setdefault(job_id, []).append(entry)
            elif ref.kind == "table":
                self.by_table.setdefault(ref.id, []).append(fid)
            else:
                column_id = (
                    hop_target.get(ref.id) if ref.kind == "edge" else ref.id
                )
                if column_id in columns:
                    self.by_column.setdefault(column_id, []).append(fid)


def job_facet(provenance: dict, job: dict, router: FlagRouter) -> dict:
    """The wraith_job facet of one job: its triggers, flows and flags.

    Args:
        provenance: The provenance document, with its meta and flows.
        job: The job the facet is for.
        router: The flags, indexed by the job they land on.

    Returns:
        The facet, with the run id, flow and meta id where known.
    """
    meta = provenance["meta"]
    flows = {f["id"]: f["name"] for f in provenance.get("flows", [])}
    facet = {
        "_producer": PRODUCER,
        "_schemaURL": JOB_SCHEMA_URL,
        "parser_version": meta["parser_version"],
        "estate": meta["estate"],
        "kind": "extraction",
        "triggers": job.get("triggers", []),
        "flow_names": job.get("flow_names", []),
        "flags": router.by_job.get(job["id"], []),
    }
    optional = {
        "run_id": (meta.get("metadata_run") or {}).get("run_id"),
        "flow": flows.get(job.get("flow_id")),
        "meta_id": job.get("meta_id"),
    }
    return facet | {k: v for k, v in optional.items() if v}


def statements_facet(provenance: dict, job: dict) -> dict | None:
    """The job's Statements, each stored once, or None when it has none.

    Transformations point at them by `statementId`, so the long text stays
    out of the column lineage. Each Query alias also names its table as
    SAS does, since a table id means nothing outside the provenance.

    Args:
        provenance: The provenance document, with its tables and statements.
        job: The job whose Statements are wanted.

    Returns:
        The facet with the job's Statements, or None when the job has none.
    """
    name = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in provenance["tables"]
    }
    mine = [
        {k: v for k, v in s.items() if k != "job_id"}
        | {
            "writes": [name[t] for t in s["writes"]],
            "query_aliases": [
                a
                | {
                    "table": name[a["table_id"]],
                    "resolves_to": [name[t] for t in a["resolves_to"]],
                }
                for a in s["query_aliases"]
            ],
        }
        for s in provenance["statements"]
        if s["job_id"] == job["id"]
    ]
    if not mine:
        return None
    return {
        "_producer": PRODUCER,
        "_schemaURL": STATEMENTS_SCHEMA_URL,
        "statements": mine,
    }


class JobTrails:
    """What the trails of the columns a job writes say, for its facets."""

    def __init__(self, provenance: dict) -> None:
        """Traces each column that a job writes to find its Gaps and trust.

        Only permanent columns are traced. Their trails tell which columns
        are generated, which rest on a person's answer, and which Gap breaks
        which column.

        Args:
            provenance: The provenance document, with its tables, columns,
                lineage_chain, gaps and flags.
        """
        self._tracer = Tracer(provenance)
        self._name = {
            t["id"]: f"{t['libref']}.{t['name']}" for t in provenance["tables"]
        }
        self._column = {
            c["id"]: {"table": self._name[c["table_id"]], "column": c["name"]}
            for c in provenance["columns"]
        }
        self._gaps: dict[str, list[dict]] = {}
        permanent = {
            t["id"] for t in provenance["tables"] if not t["is_intermediate"]
        }
        table_of = {c["id"]: c["table_id"] for c in provenance["columns"]}
        ends: dict[str, dict[str, None]] = {}
        for row in provenance["lineage_chain"]:
            ends.setdefault(row["job_id"], {})[row["mart_column_id"]] = None
        for gap in provenance.get("gaps", ()):
            self._gaps.setdefault(gap["job_id"], []).append(gap)
            if gap["column_id"]:
                ends.setdefault(gap["job_id"], {})[gap["column_id"]] = None
        for column in provenance["columns"]:
            for job_id in column.get("generated_in", ()):
                ends.setdefault(job_id, {})[column["id"]] = None
        self._breaks: dict[str, list[dict]] = {}
        self.generated: dict[str, set[str]] = {}
        # Columns with a made value behind them that rests on an answer.
        self.confirmed: dict[str, set[str]] = {}
        for job_id, columns in ends.items():
            for column in columns:
                if table_of[column] not in permanent:
                    continue
                trail = self._tracer.trail(column, job_id)
                for gap in {g.gap["id"]: None for g in trail.gaps}:
                    self._breaks.setdefault(gap, []).append(
                        self._column[column]
                    )
                if trail.confirmed_column_ids:
                    self.confirmed.setdefault(job_id, set()).add(column)
                if trail.complete and not trail.source_column_ids:
                    self.generated.setdefault(job_id, set()).add(column)

    def gaps_facet(self, job_id: str) -> dict | None:
        """The job's Gaps, or None when it has none.

        Temporary tables are no datasets of the event, so each Gap also says
        which permanent columns it breaks and which permanent tables are
        behind it.

        Args:
            job_id: The id of the job.

        Returns:
            The wraith_gaps facet, or None when the job has no Gaps.
        """
        gaps = self._gaps.get(job_id)
        if not gaps:
            return None
        return {
            "_producer": PRODUCER,
            "_schemaURL": GAPS_SCHEMA_URL,
            "gaps": [self._entry(gap) for gap in gaps],
        }

    def _entry(self, gap: dict) -> dict:
        """Describes one Gap for the wraith_gaps facet.

        Args:
            gap: The Gap, as the provenance holds it.

        Returns:
            The Gap with its step, column, reason, the permanent tables
            behind it, whether its end is unknown, and the columns it breaks.
        """
        tables, end_unknown = self._tracer.past(gap)
        column = self._column.get(gap["column_id"])
        return {
            "id": gap["id"],
            "step": gap["step_name"],
            "table": self._name[gap["table_id"]],
            "column": column and column["column"],
            "reason": gap["reason"],
            "context": gap["context"],
            "macro": gap["macro"],
            "location": gap["location"],
            "source_tables": sorted(self._name[t] for t in tables),
            "end_unknown": end_unknown,
            "breaks": sorted(
                self._breaks.get(gap["id"], []),
                key=lambda c: (c["table"], c["column"]),
            ),
        }


def _known_type(data_type: str | None) -> str | None:
    """Drops the UNKNOWN placeholder that SAS gives a type nobody set.

    Args:
        data_type: The data type of a column, as the provenance holds it.

    Returns:
        The data type, or None when it is UNKNOWN or missing.
    """
    return None if data_type == "UNKNOWN" else data_type


class DatasetFacets:
    """The wraith_dataset facet of any table, as seen from one job."""

    def __init__(
        self,
        provenance: dict,
        job_id: str,
        router: FlagRouter,
        generated: frozenset[str] | set[str] = frozenset(),
        confirmed: frozenset[str] | set[str] = frozenset(),
    ) -> None:
        """Gathers the columns, evidence and flags that the job's tables show.

        Args:
            provenance: The provenance document, with its tables, columns and
                lineage_chain.
            job_id: The id of the job the facets are seen from.
            router: The flags, indexed by the table and column they land on.
            generated: The ids of the columns the job makes from nothing.
            confirmed: The ids of the columns whose value rests on a person's
                answer.
        """
        self._router = router
        self._generated = generated
        self._confirmed = confirmed
        self._tables = {t["id"]: t for t in provenance["tables"]}
        self._cols: dict[str, list[dict]] = {}
        for col in provenance["columns"]:
            self._cols.setdefault(col["table_id"], []).append(col)
        self._evidence: dict[str, set[str]] = {}
        for row in provenance["lineage_chain"]:
            if row["job_id"] == job_id and row["evidence"]:
                self._evidence.setdefault(row["mart_column_id"], set()).update(
                    [row["evidence"], *row["confirmed_by"]]
                )

    def for_table(self, table_id: str, written: bool = False) -> dict:
        """The wraith_dataset facet of one table, as seen from this job.

        Written tables list every column, the generated ones with no evidence.

        Args:
            table_id: The id of the table.
            written: Whether the job writes the table.

        Returns:
            The facet, with the table's flags, its fields and what is known
            of the table itself.
        """
        table = self._tables[table_id]
        fields = {}
        for col in self._cols.get(table_id, []):
            evidence = sorted(self._evidence.get(col["id"], ()))
            flag_ids = self._router.by_column.get(col["id"], [])
            known = {
                "ordinal": col.get("ordinal"),
                "type": _known_type(col.get("data_type")),
                "format": col.get("format"),
                "format_evidence": col.get("format_evidence"),
                "length": col.get("length"),
                "length_evidence": col.get("length_evidence"),
                "label": col.get("label"),
                "label_evidence": col.get("label_evidence"),
                "kind": col.get("kind"),
                "kind_evidence": col.get("kind_evidence"),
                # Said only where a constraint says it.
                "nullable": None if col.get("nullable", True) else False,
                "primary_key_position": col.get("primary_key_position"),
                "stated_by_job": col.get("stated_by_job"),
                "family": col.get("family"),
            }
            known = {k: v for k, v in known.items() if v is not None}
            if written and col["id"] in self._generated:
                known["generated"] = True
            if written and col["id"] in self._confirmed:
                known["confirmed_by_person"] = True
                evidence = sorted({*evidence, "person_confirmed"})
            if written or evidence or flag_ids or known:
                fields[col["name"]] = {
                    "evidence": evidence,
                    "flag_ids": flag_ids,
                } | known
        table_flags = self._router.by_table.get(table_id, [])
        used = list(
            dict.fromkeys(
                [
                    *table_flags,
                    *(i for f in fields.values() for i in f["flag_ids"]),
                ]
            )
        )
        facet = {
            "_producer": PRODUCER,
            "_schemaURL": DATASET_SCHEMA_URL,
            "flag_ids": table_flags,
            "flags": [self._router.entries[i] for i in used],
            "fields": fields,
        }
        said = ("meta_id", "description", "description_evidence")
        for name in (*said, "grain", "grain_evidence"):
            if table.get(name):
                facet[name] = table[name]
        if table.get("is_exported"):
            facet["exported"] = True
        return facet
