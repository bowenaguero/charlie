from __future__ import annotations

import json
from collections import Counter
from typing import Any

from rich.console import Console
from rich.markup import escape

from ..core.vocabulary import type_name
from ..graph.health import HealthReport, MissingRef
from .report import label, target_json

_MAX_REFERRERS = 3


def render_check(console: Console, report: HealthReport, limit: int) -> None:
    scope = f" in {escape(', '.join(report.packs))}" if report.packs else ""
    console.print(_headline(report, scope))
    _render_missing(console, report, limit)
    _render_unreferenced(console, report, limit)


def check_json(report: HealthReport) -> str:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "packs": list(report.packs),
        "missing": [
            {
                "name": m.name,
                "type": m.type.value,
                "referenced_by": [
                    {**target_json(r.source), "relation": r.relation.value, "location": r.location} for r in m.referrers
                ],
            }
            for m in report.missing
        ],
        "unreferenced": [
            {**target_json(u.target), "pack": u.pack, "file": str(u.file_path)} for u in report.unreferenced
        ],
    }
    return json.dumps(payload, indent=2)


def _headline(report: HealthReport, scope: str) -> str:
    if not report.missing and not report.unreferenced:
        return f"[green]No problems found{scope}.[/green]"
    return (
        f"[bold]{len(report.missing)}[/bold] missing references and "
        f"[bold]{len(report.unreferenced)}[/bold] unreferenced components{scope}."
    )


def _render_missing(console: Console, report: HealthReport, limit: int) -> None:
    if not report.missing:
        return
    console.print("\n[bold red]Missing[/bold red] [dim]referenced, but not defined in this repo or built in[/dim]")
    for missing in _head(report.missing, limit):
        console.print(f"  {_label_missing(missing)}")
        console.print(f"    [dim]used by {_referrer_list(missing)}[/dim]")
    _more(console, len(report.missing), limit)


def _render_unreferenced(console: Console, report: HealthReport, limit: int) -> None:
    if not report.unreferenced:
        return
    counts = Counter(u.target.type for u in report.unreferenced)
    breakdown = ", ".join(f"{n} {type_name(t, n)}" for t, n in counts.most_common())
    console.print(f"\n[bold yellow]Unreferenced[/bold yellow] [dim]nothing in the repo calls these: {breakdown}[/dim]")
    for item in _head(report.unreferenced, limit):
        console.print(f"  {label(item.target)} [dim]{escape(item.pack)}[/dim]")
    _more(console, len(report.unreferenced), limit)
    console.print("[dim]They may still run by hand, from a job or from another repo.[/dim]")


def _label_missing(missing: MissingRef) -> str:
    return f"[bold]{escape(missing.name)}[/bold] [dim]({type_name(missing.type)})[/dim]"


def _referrer_list(missing: MissingRef) -> str:
    names = [escape(r.source.name) for r in missing.referrers[:_MAX_REFERRERS]]
    extra = len(missing.referrers) - _MAX_REFERRERS
    return ", ".join(names) + (f" and {extra} more" if extra > 0 else "")


def _head(items: list, limit: int) -> list:
    return items if limit <= 0 else items[:limit]


def _more(console: Console, total: int, limit: int) -> None:
    if 0 < limit < total:
        console.print(f"  [dim]… and {total - limit} more (use --full to list all)[/dim]")
