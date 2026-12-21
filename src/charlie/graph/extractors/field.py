from __future__ import annotations

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Relation, make_node
from .common import text


def extract(source: ContentFile) -> Extraction:
    data = source.data
    field_id = text(data.get("id"))
    cli_name = text(data.get("cliName"))
    node = make_node(
        ComponentType.FIELD, field_id or cli_name, text(data.get("name")), source.path, source.pack, (cli_name,)
    )
    result = Extraction(nodes=[node])

    # Indicator fields associate with indicator types, which are not modelled yet.
    is_incident_field = not field_id.startswith("indicator_")
    associated = data.get("associatedTypes")
    if is_incident_field and not data.get("associatedToAll") and isinstance(associated, list):
        result.edges.extend(
            Edge(node.key, Relation.ASSOCIATED_WITH, (ComponentType.INCIDENT_TYPE,), text(t), "associatedTypes")
            for t in associated
            if text(t)
        )
    for key in ("script", "fieldCalcScript"):
        script = text(data.get(key))
        if script:
            result.edges.append(Edge(node.key, Relation.RUNS_SCRIPT, (ComponentType.AUTOMATION,), script, key))
    return result
