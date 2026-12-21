from __future__ import annotations

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Relation, make_node
from .common import text


def extract(source: ContentFile) -> Extraction:
    data = source.data
    node = make_node(
        ComponentType.INCIDENT_TYPE, text(data.get("id")), text(data.get("name")), source.path, source.pack
    )
    result = Extraction(nodes=[node])

    playbook = text(data.get("playbookId")) or text(data.get("playbookName"))
    if playbook:
        result.edges.append(
            Edge(node.key, Relation.DEFAULT_PLAYBOOK, (ComponentType.PLAYBOOK,), playbook, "playbookId")
        )
    layout = text(data.get("layout"))
    if layout:
        result.edges.append(Edge(node.key, Relation.USES_LAYOUT, (ComponentType.LAYOUT,), layout, "layout"))
    return result
