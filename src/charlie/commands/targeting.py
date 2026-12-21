from __future__ import annotations

import logging
import shutil
from pathlib import Path

import typer
from rich.console import Console

from ..core.models import ComponentType
from ..graph.store import StaleIndexError, Target, check_schema
from ..services.resolver import resolve

log = logging.getLogger(__name__)


def require_ripgrep(console: Console) -> None:
    if shutil.which("rg") is None:
        console.print(
            "[red]error:[/red] --text needs ripgrep (rg). Install it from "
            "[bold]https://github.com/BurntSushi/ripgrep#installation[/bold]."
        )
        raise typer.Exit(1)


def require_index(db_path: Path, console: Console) -> None:
    if not db_path.exists():
        console.print("[red]error:[/red] no index found. Run [bold]charlie setup[/bold] first.")
        raise typer.Exit(1)
    try:
        check_schema(db_path)
    except StaleIndexError as exc:
        console.print(f"[red]error:[/red] {exc}. Run [bold]charlie reindex[/bold] to rebuild it.")
        raise typer.Exit(1) from exc


def resolve_target(
    target: str,
    component_type: ComponentType | None,
    db_path: Path,
    console: Console,
    command: str = "scan",
) -> Target:
    require_index(db_path, console)
    resolution = resolve(db_path, target, component_type)
    if len(resolution.matches) == 1:
        match = resolution.matches[0]
        log.debug("resolved %r to %s", target, match.key or match.name)
        return match

    if resolution.matches:
        _report_ambiguous(target, resolution.matches, console, command)
    else:
        _report_not_found(target, component_type, resolution.suggestions, console)
    raise typer.Exit(1)


def _report_ambiguous(target: str, matches: list[Target], console: Console, command: str) -> None:
    console.print(f"[yellow]'{target}' matches more than one component.[/yellow] Pick one:")
    name_flag = "--target " if command == "scan" else ""
    for match in matches:
        name = _quote(_unique_name(match, matches))
        console.print(f"  charlie {command} {name_flag}{name} --type {match.type.value}", markup=False, highlight=False)


def _unique_name(match: Target, matches: list[Target]) -> str:
    # Commands share bare names across integrations, so qualify them with their brand.
    if match.type == ComponentType.INTEGRATION_COMMAND and match.xsoar_id:
        return match.xsoar_id
    same_name = [m for m in matches if m.type == match.type and m.name == match.name]
    return match.xsoar_id if len(same_name) > 1 and match.xsoar_id else match.name


def _report_not_found(
    target: str,
    component_type: ComponentType | None,
    suggestions: list[Target],
    console: Console,
) -> None:
    type_hint = f" of type [bold]{component_type.value}[/bold]" if component_type else ""
    console.print(f"[red]error:[/red] nothing named [bold]{target}[/bold]{type_hint} in the index.")
    if suggestions:
        console.print("Did you mean:")
        for suggestion in suggestions:
            console.print(f"  {suggestion.name} [dim]({suggestion.type.value})[/dim]")


def _quote(name: str) -> str:
    return f'"{name}"' if any(ch in name for ch in " |&;") else name
