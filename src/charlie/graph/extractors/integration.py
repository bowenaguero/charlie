from __future__ import annotations

from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import Edge, Extraction, Node, Relation, make_node, node_key
from .common import text
from .script import code_edges

_DEFAULT_LINKS = (
    ("defaultclassifier", Relation.USES_CLASSIFIER, ComponentType.CLASSIFIER),
    ("defaultClassifier", Relation.USES_CLASSIFIER, ComponentType.CLASSIFIER),
    ("defaultmapperin", Relation.USES_MAPPER, ComponentType.MAPPER),
    ("defaultmapperout", Relation.USES_MAPPER, ComponentType.MAPPER),
)


def extract(source: ContentFile) -> Extraction:
    data = source.data
    common = data.get("commonfields")
    integration_id = text(common.get("id")) if isinstance(common, dict) else ""
    name = text(data.get("name"))
    display = text(data.get("display"))
    node = make_node(ComponentType.INTEGRATION, integration_id, name, source.path, source.pack, (display,))

    result = Extraction(nodes=[node])
    for command in _commands(data):
        command_node = _command_node(node, command)
        result.nodes.append(command_node)
        result.edges.append(
            Edge(command_node.key, Relation.PROVIDED_BY, (ComponentType.INTEGRATION,), node.xsoar_id, "script.commands")
        )
    result.edges.extend(_default_links(node.key, data))
    result.edges.extend(code_edges(node.key, source.code))
    return result


def _commands(data: dict[str, Any]) -> list[str]:
    script = data.get("script")
    commands = script.get("commands") if isinstance(script, dict) else None
    if not isinstance(commands, list):
        return []
    return [text(c.get("name")) for c in commands if isinstance(c, dict) and text(c.get("name"))]


def _command_node(integration: Node, command: str) -> Node:
    brands = sorted(a for a in integration.aliases if a)
    return Node(
        key=node_key(ComponentType.INTEGRATION_COMMAND, f"{integration.xsoar_id}/{command}"),
        type=ComponentType.INTEGRATION_COMMAND,
        xsoar_id=f"{integration.xsoar_id}|||{command}",
        name=command,
        file=integration.file,
        pack=integration.pack,
        aliases=frozenset({command, *(f"{brand}|||{command}" for brand in brands)}),
    )


def _default_links(source_key: str, data: dict[str, Any]) -> list[Edge]:
    return [
        Edge(source_key, relation, (target_type,), text(data.get(key)), key)
        for key, relation, target_type in _DEFAULT_LINKS
        if text(data.get(key))
    ]
