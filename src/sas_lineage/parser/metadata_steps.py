"""Steps, tables and column maps from a metadata run's response XML.

Pure parsing: no ids are minted here. A table's libref is not in the
response, so it is looked up in the existing output by direction.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

_WORK_TAG = "WorkTable"
_CUSTOM_ROLE = "User Written"


@dataclass(frozen=True)
class MetaTable:
    """A table or file that the metadata names in a step.

    It has the metadata id and name, whether it is a WORK table or a flat
    file, and the file name of a flat file.
    """

    meta_id: str
    name: str
    is_work: bool = False
    is_file: bool = False
    file_name: str = ""


@dataclass(frozen=True)
class MetaColumn:
    """A column that the metadata names, with the table it sits in.

    The table is None where the metadata gives none.
    """

    meta_id: str
    name: str
    table: MetaTable | None


@dataclass
class MetaMap:
    """One column map of a step.

    It holds the source columns, the target column, and the expression that
    joins them.
    """

    sources: list[MetaColumn]
    target: MetaColumn
    expression: str = ""


@dataclass
class MetaStep:
    """A transform step of a job, as the response gives it.

    It holds the step's tables, its column maps and its stored code. The
    transform type says whether the step is user-written code.
    """

    name: str
    transform_type: str
    sources: list[MetaTable] = field(default_factory=list)
    targets: list[MetaTable] = field(default_factory=list)
    maps: list[MetaMap] = field(default_factory=list)
    code: str = ""
    meta_id: str = ""

    @property
    def is_custom(self) -> bool:
        """Whether the step is user-written code.

        The transform type of a user-written step is User Written.
        """
        return self.transform_type == _CUSTOM_ROLE


_SAS_TYPES = {"C": "CHAR", "N": "NUM"}


def _table(el: ET.Element) -> MetaTable:
    """A table or file that a classifier element names.

    Args:
        el: The element of the table or file.

    Returns:
        The MetaTable, named by its SAS table name or else its Name.
    """
    name = el.get("SASTableName") or el.get("Name", "")
    return MetaTable(
        el.get("Id", ""),
        name,
        el.tag == _WORK_TAG,
        el.tag == "ExternalTable",
        el.get("FileName", ""),
    )


def _tables(parent: ET.Element | None) -> list[MetaTable]:
    """The tables under a classifier element.

    Args:
        parent: The classifier element, or None where there is none.

    Returns:
        One MetaTable for each child of the element; none for None.
    """
    if parent is None:
        return []
    return [_table(t) for t in parent]


def _column(el: ET.Element) -> MetaColumn:
    """A column that the metadata names, with the table it sits in.

    Args:
        el: The Column element.

    Returns:
        The MetaColumn, whose table is None where the metadata gives none.
    """
    holder = el.find("Table")
    owner = next(iter(holder), None) if holder is not None else None
    return MetaColumn(
        el.get("Id", ""),
        el.get("SASColumnName") or el.get("Name", ""),
        _table(owner) if owner is not None else None,
    )


def _stored_text(el: ET.Element) -> str:
    """The text stored under an element's SourceCode.

    Args:
        el: The element that may hold a SourceCode.

    Returns:
        The StoredText, or an empty string when there is none.
    """
    store = el.find("SourceCode/TextStore")
    return store.get("StoredText", "") if store is not None else ""


def _step(el: ET.Element) -> MetaStep:
    """Read one transform step of a job.

    The tables, the column maps and the first stored code are taken from
    each of the step's transformations.

    Args:
        el: The Step element.

    Returns:
        The MetaStep.
    """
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


class MetaFacts(NamedTuple):
    """What a tables response states of one column; None where nothing.

    The ordinal is the column's place in its table. The data type is CHAR or
    NUM, the format its SAS format, the length its length, and the label its
    description.
    """

    ordinal: int
    data_type: str | None
    format: str | None
    length: int | None
    label: str | None


def read_table_columns(
    run_dir: Path,
) -> dict[tuple[str, str], dict[str, MetaFacts]]:
    """The facts of each column, by its table and name.

    All names upper-case. The ordinal is the 1-based `<Column>` document
    order of a tables response in the run folder, the type CHAR or NUM. A
    run without a tables response gives {}.

    Args:
        run_dir: The promoted run folder.

    Returns:
        The facts of each column, by (libref, table) and then column name.
    """
    found: dict[tuple[str, str], dict[str, MetaFacts]] = {}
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
                    MetaFacts(
                        n,
                        _SAS_TYPES.get(c.get("SASColumnType", "")),
                        c.get("SASFormat") or None,
                        _length(c.get("SASColumnLength", "")),
                        c.get("Desc", "").strip() or None,
                    )
                )
                for n, c in enumerate(table.findall("Columns/Column"), 1)
            }
    return found


def read_table_descriptions(run_dir: Path) -> dict[tuple[str, str], str]:
    """The description the run gives each table, by its libref and name.

    Names are upper case. A table with no description is left out.

    Args:
        run_dir: The promoted run folder.

    Returns:
        The description of each table, by (libref, table).
    """
    found: dict[tuple[str, str], str] = {}
    for path in sorted(run_dir.glob("*_req[0-9][0-9][0-9].xml")):
        for table in ET.parse(path).getroot().findall("Objects/PhysicalTable"):
            lib = table.find("TablePackage/SASLibrary")
            said = table.get("Desc", "").strip()
            if lib is None or not said:
                continue
            name = table.get("SASTableName") or table.get("Name", "")
            found[lib.get("Libref", "").upper(), name.upper()] = said
    return found


def _length(stated: str) -> int | None:
    """The length a response states, if it is a number.

    Args:
        stated: The length as text.

    Returns:
        The length as an int, or None when the text is not all digits.
    """
    return int(stated) if stated.isdigit() else None


def read_steps(run_dir: Path) -> dict[str, list[MetaStep]]:
    """The steps of each job, by its metadata id.

    Each job keeps its steps in the order the response lists them.

    Args:
        run_dir: The promoted run folder.

    Returns:
        The steps of each job, by the job's metadata id.
    """
    steps: dict[str, list[MetaStep]] = {}
    for path in sorted(run_dir.glob("*_req[0-9][0-9][0-9].xml")):
        for job in ET.parse(path).getroot().findall("Objects/Job"):
            steps[job.get("Id", "")] = [
                _step(s) for s in job.findall("JobActivities/*/Steps/*")
            ]
    return steps
