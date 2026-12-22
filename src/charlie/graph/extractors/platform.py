from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from ...core.models import ComponentType
from ..loader import ContentFile
from ..model import CALLABLE_TYPES, Edge, Extraction, Node, Relation, make_node
from .common import iter_data_refs, text

_QUERY_TERM = re.compile(r"""(?<![\w.])([A-Za-z_]\w*):(?:"([^"]+)"|([^\s()"]+))""")
_GROUP_BY_NAME = re.compile(r"^\w+")


def extract_indicator_type(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.INDICATOR_TYPE, data.get("id"), data.get("details"))
    edges = [
        *_scripts(node, data, ("reputationScriptName", "formatScript")),
        *_link(node, Relation.USES_LAYOUT, ComponentType.LAYOUT, data.get("layout"), "layout"),
    ]
    enhancements = data.get("enhancementScriptNames")
    for name in enhancements if isinstance(enhancements, list) else []:
        edges.extend(_link(node, Relation.RUNS_SCRIPT, ComponentType.AUTOMATION, name, "enhancementScriptNames"))
    command = text(data.get("reputationCommand"))
    if command:
        # Tentative because reputation commands also exist as platform commands with no integration behind them.
        edges.append(
            Edge(node.key, Relation.RUNS_COMMAND, CALLABLE_TYPES[::-1], command, "reputationCommand", tentative=True)
        )
    return Extraction(nodes=[node], edges=edges)


def extract_generic_type(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.GENERIC_TYPE, data.get("id"), data.get("name"))
    return Extraction([node], _link(node, Relation.USES_LAYOUT, ComponentType.LAYOUT, data.get("layout"), "layout"))


def extract_job(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.JOB, data.get("id"), data.get("name"))
    edges = [
        *_link(node, Relation.RUNS_PLAYBOOK, ComponentType.PLAYBOOK, data.get("playbookId"), "playbookId"),
        *_link(node, Relation.CREATES_TYPE, ComponentType.INCIDENT_TYPE, data.get("type"), "type", tentative=True),
    ]
    return Extraction(nodes=[node], edges=edges)


def extract_trigger(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.TRIGGER, data.get("trigger_id"), data.get("trigger_name"))
    edges = [
        *_link(node, Relation.RUNS_PLAYBOOK, ComponentType.PLAYBOOK, data.get("playbook_id"), "playbook_id"),
        *_link(
            node,
            Relation.RUNS_SCRIPT,
            ComponentType.AUTOMATION,
            data.get("automation_id"),
            "automation_id",
            tentative=True,
        ),
    ]
    return Extraction(nodes=[node], edges=edges)


def extract_layout_rule(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.LAYOUT_RULE, data.get("rule_id") or data.get("id"), data.get("rule_name"))
    return Extraction(
        [node], _link(node, Relation.USES_LAYOUT, ComponentType.LAYOUT, data.get("layout_id"), "layout_id")
    )


def extract_preprocess_rule(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, ComponentType.PREPROCESS_RULE, data.get("id"), data.get("name"))
    edges = _scripts(node, data, ("scriptName",))
    seen: set[str] = set()
    for key in ("newEventFilters", "existingEventsFilters"):
        for name, location in _filter_fields(data.get(key), key):
            if name not in seen:
                seen.add(name)
                edges.extend(_link(node, Relation.READS_FIELD, ComponentType.FIELD, name, location, tentative=True))
    return Extraction(nodes=[node], edges=edges)


def extract_visual(source: ContentFile) -> Extraction:
    data = source.data
    node = _node(source, source.type, data.get("id"), data.get("name"))
    edges: dict[tuple[Relation, str], Edge] = {}
    for widget, location in _widgets(data, ""):
        for edge in _widget_edges(node, widget, location):
            edges.setdefault((edge.relation, edge.target_ref), edge)
    return Extraction(nodes=[node], edges=list(edges.values()))


def _widget_edges(node: Node, widget: dict[str, Any], location: str) -> Iterator[Edge]:
    query = text(widget.get("query"))
    where = f"{location}.query" if location else "query"
    if node.type != ComponentType.WIDGET:
        yield from _link(
            node, Relation.USES_WIDGET, ComponentType.WIDGET, widget.get("id"), location or "widget", tentative=True
        )
    if widget.get("dataType") == "scripts":
        yield from _link(node, Relation.RUNS_SCRIPT, ComponentType.AUTOMATION, query, where)
        return
    if widget.get("dataType") not in ("incidents", "indicators"):
        return
    type_kind = ComponentType.INCIDENT_TYPE if widget["dataType"] == "incidents" else ComponentType.INDICATOR_TYPE
    # Qualified so that a term shared by incident and indicator fields links to the right one.
    prefix = "incident_" if widget["dataType"] == "incidents" else "indicator_"
    for name, quoted, bare in _QUERY_TERM.findall(query):
        if name == "type":
            yield from _link(node, Relation.QUERIES_TYPE, type_kind, quoted or bare, where, tentative=True)
        else:
            yield from _link(node, Relation.QUERIES_FIELD, ComponentType.FIELD, prefix + name, where, tentative=True)
    params = widget.get("params")
    group_by = params.get("groupBy") if isinstance(params, dict) else None
    for item in group_by if isinstance(group_by, list) else []:
        match = _GROUP_BY_NAME.match(text(item))
        if match:
            yield from _link(
                node, Relation.QUERIES_FIELD, ComponentType.FIELD, prefix + match.group(), "groupBy", tentative=True
            )


def _widgets(value: Any, location: str) -> Iterator[tuple[dict[str, Any], str]]:
    if isinstance(value, dict):
        if "dataType" in value:
            yield value, location
        for key, child in value.items():
            yield from _widgets(child, f"{location}.{key}" if location else str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _widgets(child, f"{location}[{index}]")


def _filter_fields(value: Any, location: str) -> Iterator[tuple[str, str]]:
    for kind, name, where in iter_data_refs(value, location):
        if kind == "field":
            yield name, where
    if isinstance(value, dict):
        operand = value.get("value")
        simple = text(operand.get("simple")) if isinstance(operand, dict) else ""
        if value.get("isContext") is True and simple and "${" not in simple:
            yield simple, location
        for key, child in value.items():
            yield from _filter_fields(child, f"{location}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _filter_fields(child, f"{location}[{index}]")


def _node(source: ContentFile, component_type: ComponentType, identity: Any, name: Any) -> Node:
    return make_node(component_type, text(identity), text(name), source.path, source.pack)


def _scripts(node: Node, data: dict[str, Any], keys: tuple[str, ...]) -> list[Edge]:
    return [
        edge for key in keys for edge in _link(node, Relation.RUNS_SCRIPT, ComponentType.AUTOMATION, data.get(key), key)
    ]


def _link(
    node: Node,
    relation: Relation,
    target_type: ComponentType,
    reference: Any,
    location: str,
    tentative: bool = False,
) -> list[Edge]:
    name = text(reference)
    return [Edge(node.key, relation, (target_type,), name, location, tentative=tentative)] if name else []
