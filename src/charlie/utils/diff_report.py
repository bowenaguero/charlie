from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.markup import escape

from ..core.models import ComponentType
from ..core.vocabulary import type_name
from ..graph.store import Reach
from ..services.changes import ChangeImpact
from .report import label, name_list, target_json


def render_diff(console: Console, impact: ChangeImpact) -> None:
    console.print(_headline(impact))
    for component in impact.components:
        console.print(f"\n{label(component.target)}")
        console.print(f"  [dim]{escape(_rel(component.files[0], impact.repo))}[/dim]")
        console.print(f"  {_impact_line(component.dependents)}")

    if impact.components:
        console.print(f"\n[bold]Total:[/bold] {_impact_line(impact.affected)}")
        console.print("[dim]Run charlie impact NAME to see the full chain for one component.[/dim]")
    if impact.unmatched:
        noun = "file is" if len(impact.unmatched) == 1 else "files are"
        console.print(f"[dim]{len(impact.unmatched)} other changed {noun} not content components.[/dim]")
    if impact.deleted:
        console.print("\n[bold]Deleted[/bold] [dim]run charlie check to find what still points at them[/dim]")
        for path in impact.deleted:
            console.print(f"  {escape(_rel(path, impact.repo))}")
    if impact.stale:
        console.print(
            f"\n[yellow]{len(impact.stale)} changed files are newer than the index.[/yellow] "
            "Run [bold]charlie index[/bold] for up-to-date results."
        )


def diff_json(impact: ChangeImpact) -> str:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "base": impact.base,
        "head": impact.head,
        "changed": [
            {
                **target_json(c.target),
                "files": [_rel(p, impact.repo) for p in c.files],
                "dependents": [_reach_json(r) for r in c.dependents],
            }
            for c in impact.components
        ],
        "affected": [_reach_json(r) for r in impact.affected],
        "deleted": [_rel(p, impact.repo) for p in impact.deleted],
        "unmatched": [_rel(p, impact.repo) for p in impact.unmatched],
        "stale": [_rel(p, impact.repo) for p in impact.stale],
    }
    return json.dumps(payload, indent=2)


def diff_markdown(impact: ChangeImpact) -> str:
    lines = [f"### Charlie impact report: `{impact.base}`{f'...`{impact.head}`' if impact.head else ''}", ""]
    if not impact.components and not impact.deleted:
        lines.append("No content components changed.")
        return "\n".join(lines)

    lines += ["| Changed | Type | Dependents | Incident types reached |", "|---|---|---:|---|"]
    for c in impact.components:
        lines.append(
            f"| {_md(c.target.name)} | {type_name(c.target.type)} | {len(c.dependents)} | {_md(_entry_names(c.dependents))} |"
        )
    affected = impact.affected
    lines += ["", f"**{len(affected)}** components are affected in total."]
    entry = _entry_names(affected)
    if entry != "-":
        lines.append(f"Incident types reached: {_md(entry)}.")
    if impact.deleted:
        lines += ["", "Deleted files:", *[f"- `{_rel(p, impact.repo)}`" for p in impact.deleted]]
    if impact.stale:
        lines += ["", f"> {len(impact.stale)} changed files are newer than the index; results may be out of date."]
    return "\n".join(lines)


def _headline(impact: ChangeImpact) -> str:
    span = f"{impact.base}...{impact.head}" if impact.head else f"{impact.base} and the working tree"
    if not impact.components and not impact.deleted:
        return f"No content components changed between {escape(span)}."
    noun = "component" if len(impact.components) == 1 else "components"
    return f"[bold]{len(impact.components)}[/bold] {noun} changed between {escape(span)}."


def _impact_line(reaches: list[Reach]) -> str:
    if not reaches:
        return "[dim]nothing depends on it[/dim]"
    counts = Counter(r.target.type for r in reaches)
    breakdown = ", ".join(f"{n} {type_name(t, n)}" for t, n in counts.most_common())
    noun = "dependent" if len(reaches) == 1 else "dependents"
    line = f"[bold]{len(reaches)}[/bold] {noun}: {breakdown}"
    incident_types = sorted(r.target.name for r in reaches if r.target.type == ComponentType.INCIDENT_TYPE)
    if incident_types:
        line += f". Reaches {name_list(incident_types)}"
    return line + "."


def _entry_names(reaches: list[Reach]) -> str:
    names = sorted(r.target.name for r in reaches if r.target.type == ComponentType.INCIDENT_TYPE)
    return ", ".join(names) or "-"


def _reach_json(reach: Reach) -> dict[str, Any]:
    return {**target_json(reach.target), "depth": reach.depth, "via": reach.via_key, "relation": reach.relation.value}


def _rel(path: Path, repo: Path) -> str:
    return str(path.relative_to(repo)) if path.is_relative_to(repo) else str(path)


def _md(text: str) -> str:
    return text.replace("|", "\\|")
