from __future__ import annotations

import json
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, field
from typing import Any

from rich.console import Console
from rich.markup import escape
from rich.tree import Tree

from ..core.models import ComponentType
from ..core.vocabulary import type_name
from ..graph.model import Relation
from ..graph.store import Link, NodeDetails, Reach, Target

_TYPE_STYLES: dict[ComponentType, str] = {
    ComponentType.PLAYBOOK: "cyan",
    ComponentType.AUTOMATION: "green",
    ComponentType.INTEGRATION_COMMAND: "yellow",
    ComponentType.INTEGRATION: "yellow",
    ComponentType.FIELD: "magenta",
    ComponentType.INCIDENT_TYPE: "bold red",
}
_TYPE_ORDER = {component_type: position for position, component_type in enumerate(ComponentType)}
# "runs script X" already says what X is. A "calls" reference can be a script or a command, so it keeps the type.
_NAMES_ITS_TARGET = frozenset(Relation) - {Relation.CALLS, Relation.PROVIDED_BY, Relation.ASSOCIATED_WITH}
_CALL_RELATIONS = (Relation.RUNS_COMMAND, Relation.CALLS)

# In a terminal, a tree longer than a screen or two hides the summary above it.
_MAX_TREE_LINES = 50
_MAX_SIBLINGS = 8
_MAX_LINKS = 12
_MAX_NAMED = 5


def type_style(component_type: ComponentType) -> str:
    return _TYPE_STYLES.get(component_type, "default")


def label(target: Target, with_type: bool = True) -> str:
    name = target.xsoar_id if target.type == ComponentType.INTEGRATION_COMMAND and target.xsoar_id else target.name
    style = type_style(target.type)
    kind = f" [dim]({type_name(target.type)})[/dim]" if with_type else ""
    return f"[{style}]{escape(name)}[/{style}]{kind}"


@dataclass
class _Branch:
    """One line of the tree: a component, or one generic command that many integrations provide."""

    reach: Reach
    providers: int = 1
    children: list[_Branch] = field(default_factory=list)


def _plant(reaches: list[Reach]) -> list[_Branch]:
    by_parent: dict[str | None, list[Reach]] = defaultdict(list)
    for reach in reaches:
        by_parent[reach.via_key if reach.depth > 1 else None].append(reach)
    for siblings in by_parent.values():
        siblings.sort(key=lambda r: (_TYPE_ORDER[r.target.type], r.target.name.casefold()))

    roots: list[_Branch] = []
    pending: deque[tuple[str | None, list[_Branch]]] = deque([(None, roots)])
    while pending:
        parent_key, siblings = pending.popleft()
        generic: dict[tuple[Relation, str], _Branch] = {}
        names = Counter(_call_name(r) for r in by_parent.get(parent_key, []))
        for reach in by_parent.get(parent_key, []):
            call = _call_name(reach)
            if call and names[call] > 1:
                if call in generic:
                    generic[call].providers += 1
                    continue
                generic[call] = branch = _Branch(reach)
                siblings.append(branch)
                continue
            branch = _Branch(reach)
            siblings.append(branch)
            pending.append((reach.target.key, branch.children))
    return roots


def _call_name(reach: Reach) -> tuple[Relation, str] | None:
    is_call = reach.relation in _CALL_RELATIONS and reach.target.type == ComponentType.INTEGRATION_COMMAND
    return (reach.relation, reach.target.name) if is_call else None


def _flatten(branches: list[_Branch]) -> list[_Branch]:
    found: list[_Branch] = []
    pending = deque(branches)
    while pending:
        branch = pending.popleft()
        found.append(branch)
        pending.extend(branch.children)
    return found


def summarize(start: Target, branches: list[_Branch], upstream: bool) -> list[str]:
    if not branches:
        return [f"Nothing depends on {label(start)}." if upstream else f"{label(start)} does not use anything."]

    # Generic commands are counted once each, whichever integrations could end up running them.
    generic = {b.reach.target.name: b.providers for b in _flatten(branches) if b.providers > 1}
    specific = [b.reach.target for b in _flatten(branches) if b.providers == 1]
    counts = Counter(t.type for t in specific)
    counts[ComponentType.INTEGRATION_COMMAND] += len(generic)
    total = sum(counts.values())
    breakdown = ", ".join(f"{n} {type_name(t, n)}" for t, n in counts.most_common() if n)
    noun = "component" if total == 1 else "components"
    if upstream:
        lead = f"[bold]{total}[/bold] {noun} {'depends' if total == 1 else 'depend'} on {label(start)}"
    else:
        lead = f"{label(start)} uses [bold]{total}[/bold] {noun}"
    direct = "all" if len(branches) == total else len(branches)
    lines = [f"{lead}, {direct} directly: {breakdown}."]

    entry_types = (ComponentType.INCIDENT_TYPE, ComponentType.INTEGRATION) if upstream else (ComponentType.INTEGRATION,)
    for entry_type in entry_types:
        names = sorted((t.name for t in specific if t.type == entry_type), key=str.casefold)
        if names:
            verb = "Reaches" if upstream else "Needs"
            lines.append(f"{verb} {len(names)} {type_name(entry_type, len(names))}: {name_list(names)}.")
    if generic:
        names = sorted(generic, key=str.casefold)
        what = "Generic command" if len(names) == 1 else f"{len(names)} generic commands"
        lines.append(f"{what} that several integrations provide: {name_list(names)}.")
    return lines


def render_walk(console: Console, start: Target, reaches: list[Reach], upstream: bool, full: bool = True) -> None:
    branches = _plant(reaches)
    for line in summarize(start, branches, upstream):
        console.print(line)
    if not branches:
        return

    tree = Tree(label(start), guide_style="dim")
    fits = len(_flatten(branches)) <= _MAX_TREE_LINES
    hidden = _grow(tree, branches, upstream, None if full or fits else _MAX_TREE_LINES)
    console.print()
    console.print(tree)
    if hidden:
        console.print(
            f"\n[dim]{hidden} more not shown. Use --full for everything, or --depth 1 for direct links only.[/dim]"
        )


def _grow(tree: Tree, branches: list[_Branch], upstream: bool, budget: int | None) -> int:
    # Breadth first, so that a tight budget is spent on the closest components.
    hidden = 0
    pending = deque([(tree, branches)])
    used = 0
    while pending:
        parent, siblings = pending.popleft()
        shown = siblings
        if budget is not None:
            shown = _sample(siblings, max(budget - used, 0))
        for branch in shown:
            node = parent.add(_branch_label(branch, upstream))
            used += 1
            pending.append((node, branch.children))
        kept = {id(b) for b in shown}
        rest = [b for b in siblings if id(b) not in kept]
        if rest:
            counts = Counter(b.reach.target.type for b in rest)
            parent.add("[dim]… " + ", ".join(f"{n} more {type_name(t, n)}" for t, n in counts.most_common()) + "[/dim]")
            hidden += len(_flatten(rest))
    return hidden


def _sample(siblings: list[_Branch], room: int) -> list[_Branch]:
    taken: Counter[ComponentType] = Counter()
    shown = []
    for branch in siblings:
        component_type = branch.reach.target.type
        if len(shown) < room and taken[component_type] < _MAX_SIBLINGS:
            taken[component_type] += 1
            shown.append(branch)
    return shown


def _branch_label(branch: _Branch, upstream: bool) -> str:
    target = branch.reach.target
    if branch.providers > 1:
        name = f"[yellow]{escape(target.name)}[/yellow] [dim](from any of {branch.providers} integrations)[/dim]"
    else:
        name = label(target, with_type=upstream or branch.reach.relation not in _NAMES_ITS_TARGET)
    relation = f"[dim italic]{relation_text(branch.reach.relation)}[/dim italic]"
    # The relation always reads from the component that holds the reference to the one it points at.
    return f"{name} [dim]·[/dim] {relation}" if upstream else f"{relation} [dim]·[/dim] {name}"


def walk_json(start: Target, reaches: list[Reach], upstream: bool) -> str:
    payload: dict[str, Any] = {
        "target": target_json(start),
        "direction": "dependents" if upstream else "dependencies",
        "counts": {t.value: n for t, n in Counter(r.target.type for r in reaches).most_common()},
        "results": [
            {**target_json(r.target), "depth": r.depth, "via": r.via_key, "relation": r.relation.value} for r in reaches
        ],
    }
    return json.dumps(payload, indent=2)


def render_details(console: Console, details: NodeDetails, locations: bool = False, full: bool = True) -> None:
    target = details.target
    console.print(label(target))
    if target.key is None:
        console.print("[dim]Not defined in this repo: a platform built-in, or content from somewhere else.[/dim]")
    else:
        other_aliases = [a for a in details.aliases if a not in (target.name, target.xsoar_id)]
        rows = (
            ("id", target.xsoar_id),
            ("pack", details.pack),
            ("file", details.display_path),
            ("aliases", ", ".join(other_aliases)),
        )
        for title, value in rows:
            if value:
                console.print(f"  [dim]{title + ':':<9}[/dim]{escape(value)}")

    hidden = _render_links(console, "Used by", details.incoming, locations, full, incoming=True)
    if target.key is not None:
        hidden += _render_links(console, "Uses", details.outgoing, locations, full, incoming=False)
    if hidden:
        console.print(f"\n[dim]{hidden} more not shown. Use --full for everything.[/dim]")


def _render_links(console: Console, title: str, links: list[Link], locations: bool, full: bool, incoming: bool) -> int:
    by_relation: dict[Relation, dict[str, list[Link]]] = defaultdict(lambda: defaultdict(list))
    for link in links:
        by_relation[link.relation][_link_identity(link, incoming)].append(link)
    others = {ident for group in by_relation.values() for ident in group}
    console.print(f"\n[bold]{title}[/bold] [dim]({len(others)})[/dim]")
    if not links:
        console.print("  [dim]nothing[/dim]")
        return 0

    hidden = 0
    for relation, group in by_relation.items():
        console.print(f"  [dim italic]{relation_text(relation)}[/dim italic]")
        shown = list(group.values()) if full else list(group.values())[:_MAX_LINKS]
        for same in shown:
            console.print(f"    {_link_label(same, with_type=incoming or relation not in _NAMES_ITS_TARGET)}")
            if locations:
                for location in dict.fromkeys(link.location for link in same if link.location):
                    console.print(f"      [dim]{escape(location)}[/dim]")
        rest = len(group) - len(shown)
        if rest:
            console.print(f"    [dim]… {rest} more[/dim]")
        hidden += rest
    return hidden


def _link_identity(link: Link, incoming: bool) -> str:
    # Going out, one bare command links to every integration that provides it; show that as one line.
    if not incoming and link.relation in _CALL_RELATIONS and link.other.type == ComponentType.INTEGRATION_COMMAND:
        return f"command:{link.reference}"
    return link.other.key or link.other.name


def _link_label(links: list[Link], with_type: bool) -> str:
    first = links[0]
    providers = len({link.other.key for link in links})
    if providers > 1:
        return f"[yellow]{escape(first.other.name)}[/yellow] [dim](from any of {providers} integrations)[/dim]"
    name = label(first.other, with_type)
    if first.other.key:
        return name
    return f"{name} [dim]({'built-in' if first.builtin else 'not in this repo'})[/dim]"


def details_json(details: NodeDetails) -> str:
    def link_json(link: Link) -> dict[str, Any]:
        return {
            **target_json(link.other),
            "relation": link.relation.value,
            "location": link.location,
            "builtin": link.builtin,
        }

    return json.dumps(
        {
            **target_json(details.target),
            "pack": details.pack,
            "file": str(details.file_path) if details.file_path else None,
            "aliases": details.aliases,
            "used_by": [link_json(link) for link in details.incoming],
            "uses": [link_json(link) for link in details.outgoing],
        },
        indent=2,
    )


def target_json(target: Target) -> dict[str, Any]:
    return {"key": target.key, "name": target.name, "type": target.type.value, "id": target.xsoar_id or None}


def relation_text(relation: Relation) -> str:
    return relation.value.replace("_", " ")


def name_list(names: list[str]) -> str:
    shown = ", ".join(escape(n) for n in names[:_MAX_NAMED])
    return f"{shown} and {len(names) - _MAX_NAMED} more" if len(names) > _MAX_NAMED else shown
