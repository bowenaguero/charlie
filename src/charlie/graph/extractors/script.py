from __future__ import annotations

import re
from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import CALLABLE_TYPES, Edge, Extraction, Relation, make_node
from .common import data_ref_edge, text
from .playbook import BUILTIN_COMMANDS

_EXECUTE_COMMAND = re.compile(r"""(?:executeCommand|execute_command)\(\s*["']([^"']+)["']""")
_LIST_NAME_ARG = re.compile(r"""["']listName["']\s*:\s*["']([^"'{}$]+)["']""")


def extract(source: ContentFile) -> Extraction:
    data = source.data
    common = data.get("commonfields")
    common_id = text(common.get("id")) if isinstance(common, dict) else ""
    node = make_node(
        ComponentType.AUTOMATION,
        common_id or text(data.get("id")),
        text(data.get("name")),
        source.path,
        source.pack,
    )
    return Extraction(nodes=[node], edges=[*_declared_dependencies(node.key, data), *code_edges(node.key, source.code)])


def _declared_dependencies(source_key: str, data: dict[str, Any]) -> list[Edge]:
    depends = data.get("dependson")
    must = depends.get("must") if isinstance(depends, dict) else None
    if not isinstance(must, list):
        return []
    return [_callable_edge(source_key, text(item), "dependson.must") for item in must if text(item)]


def code_edges(source_key: str, code: str) -> list[Edge]:
    if not code:
        return []
    edges: dict[tuple[str, str], Edge] = {}
    for match in _EXECUTE_COMMAND.finditer(code):
        edges.setdefault(("call", match.group(1)), _callable_edge(source_key, match.group(1), "code"))
    for match in _LIST_NAME_ARG.finditer(code):
        name = match.group(1).strip()
        edges.setdefault(("list", name), data_ref_edge(source_key, "list", name, "code", "", Relation.USES_LIST))
    return list(edges.values())


def _callable_edge(source_key: str, reference: str, location: str) -> Edge:
    brand, _, name = reference.rpartition("|||")
    target = f"{brand}|||{name}" if brand else name
    builtin = brand == "Builtin" or (not brand and name in BUILTIN_COMMANDS)
    return Edge(
        source_key, Relation.CALLS, CALLABLE_TYPES, target, location, builtin=builtin, alt_ref=name if brand else ""
    )
