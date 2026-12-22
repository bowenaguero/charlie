from __future__ import annotations

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Node, Relation, make_node
from .common import text


def extract(source: ContentFile) -> Extraction:
    data = source.data
    field_id = text(data.get("id"))
    cli_name = text(data.get("cliName"))
    node = make_node(
        ComponentType.FIELD, field_id or cli_name, text(data.get("name")), source.path, source.pack, (cli_name,)
    )
    if source.type == ComponentType.GENERIC_FIELD:
        return Extraction(nodes=[_generic_field(source, field_id or cli_name, cli_name)])
    result = Extraction(nodes=[node])

    owner_type = ComponentType.INDICATOR_TYPE if field_id.startswith("indicator_") else ComponentType.INCIDENT_TYPE
    associated = data.get("associatedTypes")
    if not data.get("associatedToAll") and isinstance(associated, list):
        result.edges.extend(
            Edge(node.key, Relation.ASSOCIATED_WITH, (owner_type,), text(t), "associatedTypes")
            for t in associated
            if text(t)
        )
    for key in ("script", "fieldCalcScript"):
        script = text(data.get(key))
        if script:
            result.edges.append(Edge(node.key, Relation.RUNS_SCRIPT, (ComponentType.AUTOMATION,), script, key))
    return result


def _generic_field(source: ContentFile, identity: str, cli_name: str) -> Node:
    name = text(source.data.get("name"))
    return make_node(ComponentType.GENERIC_FIELD, identity, name, source.path, source.pack, (cli_name,))
