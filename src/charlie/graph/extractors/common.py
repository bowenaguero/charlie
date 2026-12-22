from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from ...core.models import ComponentType
from ..model import Edge, Relation

# Fields the platform defines itself; references to them are expected to have no content file.
BUILTIN_FIELDS = frozenset({
    "id",
    "name",
    "type",
    "severity",
    "owner",
    "status",
    "details",
    "occurred",
    "created",
    "modified",
    "closed",
    "closereason",
    "closenotes",
    "closinguserid",
    "labels",
    "playbookid",
    "phase",
    "roles",
    "sourcebrand",
    "sourceinstance",
    "dueDate",
    "duedate",
    "reason",
    "investigationId",
    "attachment",
    "category",
    "dbotcreatedby",
    "dbotMirrorId",
    "dbotMirrorDirection",
    "dbotMirrorInstance",
    "dbotMirrorTags",
    "dbotMirrorLastSync",
    "isPlayground",
    "runStatus",
    "rawJSON",
    "CustomFields",
    "value",
    "indicator_type",
    "score",
    "timestamp",
    "expiration",
    "indicatortype",
    "investigationids",
    "firstseen",
    "lastseen",
    "comment",
    "tags",
    "dbotscore",
    "dbotcreated",
    "dbotclosed",
    "dbotmodified",
    "dbotduedate",
    "dbotstatus",
    "dbottotaltime",
    "dbotsource",
    "source",
    "sla",
    "reminder",
    "aggregatedreliability",
})
_BUILTIN_FIELDS_FOLDED = frozenset(f.casefold() for f in BUILTIN_FIELDS)


def is_builtin_field(name: str) -> bool:
    bare = name.split("_", 1)[1] if name.startswith(("incident_", "indicator_")) else name
    return bare.casefold() in _BUILTIN_FIELDS_FOLDED


_DQ = re.compile(r"\$\{\s*(incident|indicator|alert|lists|CustomFields)\.([^}]+?)\s*\}")
_CONTEXT_PATH = re.compile(r"^(incident|indicator|alert|lists)\.([A-Za-z0-9_.\-\[\]() ]+)$")
_ROOT_TO_KIND = {"incident": "field", "indicator": "field", "alert": "field", "customfields": "field", "lists": "list"}


def iter_data_refs(value: Any, location: str) -> Iterator[tuple[str, str, str]]:
    if isinstance(value, str):
        yield from _refs_in_text(value, location)
    elif isinstance(value, dict):
        yield from _refs_in_mapping(value, location)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from iter_data_refs(item, f"{location}[{index}]")


def _refs_in_mapping(value: dict[str, Any], location: str) -> Iterator[tuple[str, str, str]]:
    complex_value = value.get("complex")
    if isinstance(complex_value, dict):
        ref = _ref_from_complex(complex_value)
        if ref:
            yield (*ref, location)

    # Condition operands mark context paths with iscontext rather than ${...}.
    if value.get("iscontext") is True:
        inner = value.get("value")
        path = inner.get("simple") if isinstance(inner, dict) else value.get("simple")
        ref = _ref_from_context_path(path) if isinstance(path, str) else None
        if ref:
            yield (*ref, location)

    for key, child in value.items():
        yield from iter_data_refs(child, f"{location}.{key}")


def _refs_in_text(text: str, location: str) -> Iterator[tuple[str, str, str]]:
    for match in _DQ.finditer(text):
        root, path = match.group(1).lower(), match.group(2)
        ref = _ref_from_root(root, path)
        if ref:
            yield (*ref, location)


def _ref_from_complex(complex_value: dict[str, Any]) -> tuple[str, str] | None:
    root = complex_value.get("root")
    if not isinstance(root, str):
        return None
    accessor = complex_value.get("accessor")
    head, _, rest = root.partition(".")
    if rest:
        return _ref_from_root(head.lower(), rest)
    if isinstance(accessor, str) and accessor:
        return _ref_from_root(head.lower(), accessor)
    return None


def _ref_from_context_path(path: str) -> tuple[str, str] | None:
    match = _CONTEXT_PATH.match(path.strip())
    return _ref_from_root(match.group(1).lower(), match.group(2)) if match else None


def _ref_from_root(root: str, path: str) -> tuple[str, str] | None:
    kind = _ROOT_TO_KIND.get(root)
    if kind is None:
        return None
    segments = [s for s in re.split(r"[.\[]", path) if s]
    if root in ("incident", "indicator", "alert") and segments and segments[0] == "CustomFields":
        segments = segments[1:]
    if not segments:
        return None
    name = segments[0].strip()
    return (kind, name) if name else None


def data_ref_edge(source_key: str, kind: str, name: str, location: str, context: str, relation: Relation) -> Edge:
    if kind == "list":
        return Edge(source_key, Relation.USES_LIST, (ComponentType.LIST,), name, location, context)
    return Edge(
        source_key,
        relation,
        (ComponentType.FIELD,),
        name,
        location,
        context,
        builtin=is_builtin_field(name),
    )


def text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""
