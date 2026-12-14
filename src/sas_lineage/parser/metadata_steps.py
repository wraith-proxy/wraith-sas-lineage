"""Steps, tables and column maps from a metadata run's response XML.

Pure parsing: no ids are minted here. A table's libref is not in the
response, so it is looked up in the existing output by direction.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

_WORK_TAG = "WorkTable"
_CUSTOM_ROLE = "User Written"


@dataclass(frozen=True)
class MetaTable:
    meta_id: str
    name: str
    is_work: bool = False
    is_file: bool = False
    file_name: str = ""


@dataclass(frozen=True)
class MetaColumn:
    meta_id: str
    name: str
    table: MetaTable | None


@dataclass
class MetaMap:
    sources: list[MetaColumn]
    target: MetaColumn
    expression: str = ""


@dataclass
class MetaStep:
    name: str
    transform_type: str
    sources: list[MetaTable] = field(default_factory=list)
    targets: list[MetaTable] = field(default_factory=list)
    maps: list[MetaMap] = field(default_factory=list)
    code: str = ""
    meta_id: str = ""

    @property
    def is_custom(self) -> bool:
        return self.transform_type == _CUSTOM_ROLE


_SAS_TYPES = {"C": "CHAR", "N": "NUM"}


def _table(el: ET.Element) -> MetaTable | None:
    name = el.get("SASTableName") or el.get("Name", "")
    return MetaTable(
        el.get("Id", ""),
        name,
        el.tag == _WORK_TAG,
        el.tag == "ExternalTable",
        el.get("FileName", ""),
    )


def _tables(parent: ET.Element | None) -> list[MetaTable]:
    if parent is None:
        return []
    return [_table(t) for t in parent]


def _column(el: ET.Element) -> MetaColumn:
    holder = el.find("Table")
    owner = next(iter(holder), None) if holder is not None else None
    return MetaColumn(
        el.get("Id", ""),
        el.get("SASColumnName") or el.get("Name", ""),
        _table(owner) if owner is not None else None,
    )


def _stored_text(el: ET.Element) -> str:
    store = el.find("SourceCode/TextStore")
    return store.get("StoredText", "") if store is not None else ""


def _step(el: ET.Element) -> MetaStep:
    role = el.get("TransformRole") or el.get("PublicType", "")
    step = MetaStep(el.get("Name", ""), role, meta_id=el.get("Id", ""))
    for cm in el.findall("Transformations/*"):
        step.sources += _tables(cm.find("ClassifierSources"))
        step.targets += _tables(cm.find("ClassifierTargets"))
        if not step.code:
            step.code = _stored_text(cm)
        for fm in cm.findall("FeatureMaps/FeatureMap"):
            targets = fm.findall("FeatureTargets/Column")
            if not targets:
                continue
            step.maps.append(
                MetaMap(
                    [_column(c) for c in fm.findall("FeatureSources/Column")],
                    _column(targets[0]),
                    _stored_text(fm),
                )
            )
    return step


def read_table_columns(
    run_dir: Path,
) -> dict[tuple[str, str], dict[str, tuple[int, str | None]]]:
    """(libref, table) -> column name -> (1-based ordinal, SAS type).

    All names upper-case. The ordinal is the `<Column>` document order of a
    tables response in the run folder, the type CHAR or NUM (None if the
    response gives none). A run without a tables response gives {}.
    """
    found: dict[tuple[str, str], dict[str, tuple[int, str | None]]] = {}
    for path in sorted(run_dir.glob("*_req[0-9][0-9][0-9].xml")):
        for table in ET.parse(path).getroot().findall("Objects/PhysicalTable"):
            lib = table.find("TablePackage/SASLibrary")
            if lib is None:
                continue
            key = (
                lib.get("Libref", "").upper(),
                (table.get("SASTableName") or table.get("Name", "")).upper(),
            )
            found[key] = {
                (c.get("SASColumnName") or c.get("Name", "")).upper(): (
                    n,
                    _SAS_TYPES.get(c.get("SASColumnType", "")),
                )
                for n, c in enumerate(table.findall("Columns/Column"), 1)
            }
    return found


def read_steps(run_dir: Path) -> dict[str, list[MetaStep]]:
    """Job meta id -> its steps in the order the response lists them."""
    steps: dict[str, list[MetaStep]] = {}
    for path in sorted(run_dir.glob("*_req[0-9][0-9][0-9].xml")):
        for job in ET.parse(path).getroot().findall("Objects/Job"):
            steps[job.get("Id", "")] = [
                _step(s) for s in job.findall("JobActivities/*/Steps/*")
            ]
    return steps
