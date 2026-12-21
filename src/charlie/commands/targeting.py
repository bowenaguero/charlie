from __future__ import annotations

import logging
import shutil
from pathlib import Path

import typer
from rich.console import Console

from ..core.models import ComponentType
from ..services.resolver import Candidate, resolve

log = logging.getLogger(__name__)


def require_ripgrep(console: Console) -> None:
    if shutil.which("rg") is None:
        console.print(
            "[red]error:[/red] --text needs ripgrep (rg). Install it from "
            "[bold]https://github.com/BurntSushi/ripgrep#installation[/bold]."
        )
        raise typer.Exit(1)


def resolve_target(
    target: str,
    component_type: ComponentType | None,
    db_path: Path,
    console: Console,
) -> Candidate:
    if not db_path.exists():
        if component_type is None:
            console.print(
                "[red]error:[/red] no index found. Run [bold]charlie setup[/bold] or pass [bold]--type[/bold]."
            )
            raise typer.Exit(1)
        return target, component_type

    resolution = resolve(db_path, target, component_type)
    if len(resolution.matches) == 1:
        name, ct = resolution.matches[0]
        log.debug("resolved %r to %r (%s)", target, name, ct.value)
        return name, ct

    if resolution.matches:
        _report_ambiguous(target, resolution.matches, console)
    else:
        _report_not_found(target, component_type, resolution.suggestions, console)
    raise typer.Exit(1)


def _report_ambiguous(target: str, matches: list[Candidate], console: Console) -> None:
    console.print(f"[yellow]'{target}' matches more than one component.[/yellow] Add [bold]--type[/bold] to pick one:")
    for name, ct in matches:
        console.print(f"  charlie scan --target {_quote(name)} --type {ct.value}")


def _report_not_found(
    target: str,
    component_type: ComponentType | None,
    suggestions: list[Candidate],
    console: Console,
) -> None:
    type_hint = f" of type [bold]{component_type.value}[/bold]" if component_type else ""
    console.print(f"[red]error:[/red] nothing named [bold]{target}[/bold]{type_hint} in the index.")
    if suggestions:
        console.print("Did you mean:")
        for name, ct in suggestions:
            console.print(f"  {name} [dim]({ct.value})[/dim]")


def _quote(name: str) -> str:
    return f'"{name}"' if any(ch in name for ch in " |&;") else name
