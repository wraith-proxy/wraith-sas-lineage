"""Models, DDL CHECK lists and JSON-schema enums must not drift apart."""

import json
import re
from enum import StrEnum
from pathlib import Path

import sas_lineage
from sas_lineage import models
from sas_lineage.schema_mapper.loader import _DEFAULT_DDL

_ROOT = Path(__file__).parents[1]
_SCHEMA_DIR = _ROOT / "schema"
_ENUMS = [
    v
    for v in vars(models).values()
    if isinstance(v, type) and issubclass(v, StrEnum) and v is not StrEnum
]
# Every JSON schema in the repo: ours, the facet schemas, the vendored spec.
_JSON_SCHEMAS = sorted(
    [
        *_SCHEMA_DIR.rglob("*.json"),
        *(_ROOT / "docs" / "schemas").glob("*.json"),
    ]
)
# Enums each schema must carry; a value list sharing two or more values
# with a model enum is taken to be that enum (one shared value, like
# OpenLineage's eventType "OTHER", is a coincidence).
_REQUIRED = {
    "provenance.schema.json": {e.__name__ for e in _ENUMS},
    "wraith_dataset.json": {"Evidence", "Kind"},
    "wraith_job.json": {"FlagReason"},
    "wraith_gaps.json": {"GapReason"},
}
_SHARED_MIN = 2


def _ddl_check_lists() -> list[frozenset[str]]:
    ddl = _DEFAULT_DDL.read_text()
    lists = []
    for body in re.findall(r"\bIN\s*\(([^)]*)\)", ddl):
        values = re.findall(r"'([^']*)'", body)
        if values:
            lists.append(frozenset(values))
    return lists


def _schema_enums(node) -> list[frozenset[str]]:
    found = []
    if isinstance(node, dict):
        if "enum" in node:
            found.append(frozenset(v for v in node["enum"] if v is not None))
        for child in node.values():
            found.extend(_schema_enums(child))
    elif isinstance(node, list):
        for child in node:
            found.extend(_schema_enums(child))
    return found


def _drift(
    lists: list[frozenset[str]],
    enums: list[type[StrEnum]],
    where: str,
    required: set[str],
    min_shared: int = 1,
) -> list[str]:
    """Every way `lists` and `enums` disagree, as readable problems."""
    known = {frozenset(e.value for e in enum): enum for enum in enums}
    problems = []
    for values in lists:
        if values in known:
            continue
        shared = [v for v in known if len(v & values) >= min_shared]
        if shared or min_shared == 1:
            problems.append(
                f"{where} list {sorted(values)} matches no StrEnum"
            )
    present = {known[v].__name__ for v in lists if v in known}
    problems += [
        f"{name} is missing from (or edited out of sync in) {where}"
        for name in sorted(required - present)
    ]
    return problems


def _problems(enums: list[type[StrEnum]]) -> list[str]:
    problems = _drift(
        _ddl_check_lists(),
        enums,
        "turso.sql",
        {e.__name__ for e in enums},
    )
    for path in _JSON_SCHEMAS:
        problems += _drift(
            _schema_enums(json.loads(path.read_text())),
            enums,
            path.name,
            _REQUIRED.get(path.name, set()),
            _SHARED_MIN,
        )
    return problems


def test_every_enum_matches_its_ddl_check_lists_both_ways():
    assert [p for p in _problems(_ENUMS) if "turso.sql" in p] == []


def test_every_json_schema_enum_matches_a_model_enum_both_ways():
    assert [p for p in _problems(_ENUMS) if "turso.sql" not in p] == []


def test_the_drift_check_catches_a_value_added_only_to_the_model():
    grown = StrEnum(
        "Evidence", [*(e.name for e in models.Evidence), "NEW_VALUE"]
    )
    others = [e for e in _ENUMS if e is not models.Evidence]
    problems = _problems([*others, grown])
    assert any("wraith_dataset.json" in p for p in problems)
    assert any("provenance.schema.json" in p for p in problems)
    assert any("turso.sql" in p for p in problems)


def test_the_reference_lists_every_kind_and_no_other():
    text = (_ROOT / "docs" / "reference.md").read_text()
    table = text.split("#### Kinds", 1)[1].split("\n## ", 1)[0]
    kinds = {k.value for k in models.Kind}

    assert set(re.findall(r"\| `(\w+)` \|$", table, re.M)) == kinds
    row = re.search(r"^\| `kind` \| enum \|.*$", text, re.M).group()
    assert set(re.findall(r"`([a-z]+)`", row)) - {"kind"} == kinds
    mapping = re.search(r"^\| Kind of the column \|.*$", text, re.M).group()
    assert set(re.findall(r"`(\w+)` is `", mapping)) == kinds


def test_the_table_definitions_ship_with_the_package():
    package = Path(sas_lineage.__file__).parent

    assert _DEFAULT_DDL.is_relative_to(package)
