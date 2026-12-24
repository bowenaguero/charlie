from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from rich.console import Console
from rich.markup import escape

from ..core.vocabulary import type_name
from ..graph.store import Target
from ..services.comparison import Comparison, Difference, OneSided
from .report import label, shown_name

_MAX_NAMED = 5
_Item = TypeVar("_Item")


def render_comparison(console: Console, result: Comparison, limit: int = 0) -> None:
    console.print(escape(_headline(result)))
    left, right = escape(result.left), escape(result.right)
    _section(console, f"Only in {left}", result.only_left, limit, lambda c: _one_sided(c, right))
    _section(console, f"Only in {right}", result.only_right, limit, lambda c: _one_sided(c, left))
    _section(console, "Different", result.different, limit, lambda c: _different(c, left, right))


def compare_markdown(result: Comparison) -> str:
    left, right = result.left, result.right
    lines = [f"### Charlie comparison: `{left}` and `{right}`", "", _headline(result)]
    rows = [
        *[(c.target, f"only in {left}", _one_sided_notes(c, right)) for c in result.only_left],
        *[(c.target, f"only in {right}", _one_sided_notes(c, left)) for c in result.only_right],
        *[(c.left, "different", _difference_notes(c, left, right)) for c in result.different],
    ]
    if rows:
        lines += ["", "| Component | Type | Status | Notes |", "|---|---|---|---|"]
        lines += [
            f"| {_md(shown_name(target))} | {type_name(target.type)} | {_md(status)} | {_md('; '.join(notes))} |"
            for target, status, notes in rows
        ]
    return "\n".join(lines)


def _headline(result: Comparison) -> str:
    left, right = result.left, result.right
    total = len(result.only_left) + len(result.only_right) + len(result.different)
    if result.component is not None:
        return f"{result.component} is {'not ' if total else ''}the same in {left} and {right}."
    if not total:
        return f"{left} and {right} have the same content ({result.same:,} components)."
    return (
        f"{len(result.only_left):,} only in {left}, {len(result.only_right):,} only in {right}, "
        f"{len(result.different):,} different."
    )


def _section(
    console: Console, title: str, items: list[_Item], limit: int, lines_of: Callable[[_Item], list[str]]
) -> None:
    if not items:
        return
    console.print(f"\n[bold]{title}[/bold] ({len(items):,})")
    shown = items[:limit] if limit else items
    for item in shown:
        for line in lines_of(item):
            console.print(f"  {line}")
    if len(shown) < len(items):
        console.print(f"  [dim]… and {len(items) - len(shown):,} more. Show all with --full[/dim]")


def _one_sided(item: OneSided, other: str) -> list[str]:
    return [label(item.target), *_dim(_one_sided_notes(item, other))]


def _different(item: Difference, left: str, right: str) -> list[str]:
    return [label(item.left), *_dim(_difference_notes(item, left, right))]


def _dim(notes: list[str]) -> list[str]:
    return [f"  [dim]{escape(note)}[/dim]" for note in notes]


def _one_sided_notes(item: OneSided, other: str) -> list[str]:
    notes = [f"{other} also lacks what it needs: {_names(item.needs)}"] if item.needs else []
    if item.wanted_by:
        notes.append(f"still used in {other} by {_names(item.wanted_by)}")
    return notes


def _difference_notes(item: Difference, left: str, right: str) -> list[str]:
    notes = [f"named {item.right.name} in {right}"] if item.renamed else []
    if item.added:
        notes.append(f"only {left} uses {_names(item.added)}")
    if item.removed:
        notes.append(f"only {right} uses {_names(item.removed)}")
    if item.needs:
        notes.append(f"{right} lacks what it needs: {_names(item.needs)}")
    return notes


def _names(targets: tuple[Target, ...]) -> str:
    names = [shown_name(t) for t in targets[:_MAX_NAMED]]
    more = len(targets) - len(names)
    return ", ".join(names) + (f" and {more} more" if more else "")


def _md(text: str) -> str:
    return text.replace("|", "\\|")
