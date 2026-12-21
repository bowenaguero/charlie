from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.tree import Tree

from ..core.models import ComponentType
from ..graph.model import Relation
from ..graph.store import Link, NodeDetails, Reach, Target

# Plural labels read better in a summary than enum values do.
_PLURALS: dict[ComponentType, str] = {
    ComponentType.PLAYBOOK: "playbooks",
    ComponentType.AUTOMATION: "scripts",
    ComponentType.INTEGRATION_COMMAND: "integration commands",
    ComponentType.INTEGRATION: "integrations",
    ComponentType.FIELD: "fields",
    ComponentType.LAYOUT: "layouts",
    ComponentType.LIST: "lists",
    ComponentType.CLASSIFIER: "classifiers",
    ComponentType.MAPPER: "mappers",
    ComponentType.INCIDENT_TYPE: "incident types",
}

_TYPE_STYLES: dict[ComponentType, str] = {
    ComponentType.PLAYBOOK: "cyan",
    ComponentType.AUTOMATION: "green",
    ComponentType.INTEGRATION_COMMAND: "yellow",
    ComponentType.INTEGRATION: "yellow",
    ComponentType.FIELD: "magenta",
    ComponentType.INCIDENT_TYPE: "bold red",
}

_ENTRY_POINTS = (ComponentType.INCIDENT_TYPE, ComponentType.INTEGRATION)
_MAX_NAMED = 5


def label(target: Target) -> str:
    name = target.xsoar_id if target.type == ComponentType.INTEGRATION_COMMAND and target.xsoar_id else target.name
    style = _TYPE_STYLES.get(target.type, "white")
    return f"[{style}]{escape(name)}[/{style}] [dim]({target.type.value})[/dim]"


def summarize(start: Target, reaches: list[Reach], upstream: bool) -> list[str]:
    if not reaches:
        verb = "Nothing in the index depends on" if upstream else "Nothing in the index is used by"
        return [f"{verb} {label(start)}."]

    counts = Counter(r.target.type for r in reaches)
    direct = sum(1 for r in reaches if r.depth == 1)
    breakdown = ", ".join(f"{n} {_plural(t, n)}" for t, n in counts.most_common())
    lead = "depend on" if upstream else "are used by"
    lines = [
        f"[bold]{len(reaches)}[/bold] components {lead} {label(start)} ({direct} directly): {breakdown}.",
    ]
    for entry_type in _ENTRY_POINTS:
        names = sorted(r.target.name for r in reaches if r.target.type == entry_type)
        if names:
            lines.append(f"Reaches {len(names)} {_plural(entry_type, len(names))}: {_name_list(names)}.")
    return lines


def render_walk(console: Console, start: Target, reaches: list[Reach], upstream: bool) -> None:
    for line in summarize(start, reaches, upstream):
        console.print(line)
    if not reaches:
        return

    children: dict[str | None, list[Reach]] = defaultdict(list)
    for reach in reaches:
        children[reach.via_key if reach.depth > 1 else None].append(reach)

    tree = Tree(label(start))
    _grow(tree, children, None)
    console.print()
    console.print(tree)


def _grow(branch: Tree, children: dict[str | None, list[Reach]], parent_key: str | None) -> None:
    for reach in children.get(parent_key, []):
        node = branch.add(f"{label(reach.target)} [dim italic]{_relation_text(reach.relation)}[/dim italic]")
        _grow(node, children, reach.target.key)


def walk_json(start: Target, reaches: list[Reach], upstream: bool) -> str:
    payload: dict[str, Any] = {
        "target": _target_json(start),
        "direction": "dependents" if upstream else "dependencies",
        "counts": {t.value: n for t, n in Counter(r.target.type for r in reaches).most_common()},
        "results": [
            {**_target_json(r.target), "depth": r.depth, "via": r.via_key, "relation": r.relation.value}
            for r in reaches
        ],
    }
    return json.dumps(payload, indent=2)


def render_details(console: Console, details: NodeDetails) -> None:
    target = details.target
    console.print(label(target))
    if target.key is None:
        console.print("[dim]Not defined in this repo: a platform built-in or content from another pack.[/dim]")
    else:
        console.print(f"  id:      {escape(target.xsoar_id)}")
        console.print(f"  pack:    {escape(details.pack or '-')}")
        console.print(f"  file:    {escape(str(details.file_path))}")
        other_aliases = [a for a in details.aliases if a not in (target.name, target.xsoar_id)]
        if other_aliases:
            console.print(f"  aliases: {escape(', '.join(other_aliases))}")

    _render_links(console, f"Used by ({len(details.incoming)})", details.incoming)
    if target.key is not None:
        _render_links(console, f"Uses ({len(details.outgoing)})", details.outgoing)


def _render_links(console: Console, title: str, links: list[Link]) -> None:
    console.print(f"\n[bold]{title}[/bold]")
    if not links:
        console.print("  [dim]none[/dim]")
        return
    by_relation: dict[Relation, list[Link]] = defaultdict(list)
    for link in links:
        by_relation[link.relation].append(link)
    for relation, group in by_relation.items():
        console.print(f"  [dim]{_relation_text(relation)}[/dim]")
        seen: set[str] = set()
        for link in group:
            ident = link.other.key or link.other.name
            if ident in seen:
                continue
            seen.add(ident)
            suffix = (
                " [dim](built-in)[/dim]" if link.builtin else ("" if link.other.key else " [dim](not in repo)[/dim]")
            )
            console.print(f"    {label(link.other)}{suffix}")


def details_json(details: NodeDetails) -> str:
    def link_json(link: Link) -> dict[str, Any]:
        return {
            **_target_json(link.other),
            "relation": link.relation.value,
            "location": link.location,
            "builtin": link.builtin,
        }

    return json.dumps(
        {
            **_target_json(details.target),
            "pack": details.pack,
            "file": str(details.file_path) if details.file_path else None,
            "aliases": details.aliases,
            "used_by": [link_json(link) for link in details.incoming],
            "uses": [link_json(link) for link in details.outgoing],
        },
        indent=2,
    )


def _target_json(target: Target) -> dict[str, Any]:
    return {"key": target.key, "name": target.name, "type": target.type.value, "id": target.xsoar_id or None}


def _relation_text(relation: Relation) -> str:
    return relation.value.replace("_", " ")


def _plural(component_type: ComponentType, count: int) -> str:
    plural = _PLURALS.get(component_type, component_type.value)
    return plural if count != 1 else plural.removesuffix("s")


def _name_list(names: list[str]) -> str:
    shown = ", ".join(escape(n) for n in names[:_MAX_NAMED])
    return f"{shown} and {len(names) - _MAX_NAMED} more" if len(names) > _MAX_NAMED else shown
