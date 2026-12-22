from __future__ import annotations

from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Relation, make_node
from .common import is_builtin_field, text

# Mapper entry that applies to every incident type rather than naming one.
_ALL_TYPES_KEY = "dbot_classification_incident_type_all"


def extract_classifier(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(ComponentType.CLASSIFIER, text(data.get("id")), text(data.get("name")), source.path, source.pack)
    targets: dict[str, str] = {}
    default = text(data.get("defaultIncidentType"))
    if default:
        targets[default] = "defaultIncidentType"
    key_type_map = data.get("keyTypeMap")
    if isinstance(key_type_map, dict):
        for key, incident_type in key_type_map.items():
            if text(incident_type):
                targets.setdefault(text(incident_type), f"keyTypeMap.{key}")
    edges = [
        Edge(node.key, Relation.CLASSIFIES_TO, (ComponentType.INCIDENT_TYPE,), name, location)
        for name, location in targets.items()
    ]
    return Extraction(nodes=[node], edges=edges)


def extract_mapper(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(ComponentType.MAPPER, text(data.get("id")), text(data.get("name")), source.path, source.pack)
    result = Extraction(nodes=[node])
    mapping = data.get("mapping")
    if not isinstance(mapping, dict):
        return result

    is_incoming = data.get("type") != "mapping-outgoing"
    fields: dict[str, str] = {}
    for incident_type, entry in mapping.items():
        if incident_type != _ALL_TYPES_KEY:
            result.edges.append(
                Edge(
                    node.key,
                    Relation.MAPS_TYPE,
                    (ComponentType.INCIDENT_TYPE,),
                    incident_type,
                    f"mapping.{incident_type}",
                )
            )
        if is_incoming:
            for field_name in _internal_mapping(entry):
                fields.setdefault(field_name, f"mapping.{incident_type}.internalMapping")
    result.edges.extend(
        Edge(
            node.key,
            Relation.MAPS_FIELD,
            (ComponentType.FIELD,),
            name,
            location,
            builtin=is_builtin_field(name),
        )
        for name, location in fields.items()
    )
    return result


def _internal_mapping(entry: Any) -> list[str]:
    internal = entry.get("internalMapping") if isinstance(entry, dict) else None
    return [key for key in internal if isinstance(key, str) and key.strip()] if isinstance(internal, dict) else []
