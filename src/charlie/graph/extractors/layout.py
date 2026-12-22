from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Relation, make_node
from .common import is_builtin_field, text
from .playbook import BUILTIN_BRAND


def extract(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(ComponentType.LAYOUT, text(data.get("id")), text(data.get("name")), source.path, source.pack)
    edges: dict[tuple[str, str], Edge] = {}
    for key, value, location in _walk(data, ""):
        if key == "fieldId":
            edges.setdefault((key, value), _field_edge(node.key, value, location))
        elif key == "scriptId":
            edges.setdefault((key, value), _script_edge(node.key, value, location))
    return Extraction(nodes=[node], edges=list(edges.values()))


def _script_edge(source_key: str, script_id: str, location: str) -> Edge:
    builtin = script_id.startswith(f"{BUILTIN_BRAND}|||")
    return Edge(source_key, Relation.RUNS_SCRIPT, (ComponentType.AUTOMATION,), script_id, location, builtin=builtin)


def _field_edge(source_key: str, field_id: str, location: str) -> Edge:
    bare = field_id.split("_", 1)[1] if field_id.startswith(("incident_", "indicator_")) else field_id
    return Edge(
        source_key,
        Relation.SHOWS_FIELD,
        (ComponentType.FIELD, ComponentType.GENERIC_FIELD),
        field_id,
        location,
        builtin=is_builtin_field(bare),
        alt_ref=bare if bare != field_id else "",
    )


def _walk(value: Any, location: str) -> Iterator[tuple[str, str, str]]:
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{location}.{key}" if location else str(key)
            if key in ("fieldId", "scriptId") and text(child):
                yield key, text(child), location
            else:
                yield from _walk(child, path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk(child, f"{location}[{index}]")
