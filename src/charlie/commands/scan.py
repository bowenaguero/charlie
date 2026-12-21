from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from ..core.config import Config
from ..core.models import ComponentType
from ..services.scanner import scan as scan_repo
from ..utils.display import OutputFormat, render_result
from .targeting import require_ripgrep, resolve_target

_console = Console()


def scan(
    target: str = typer.Option(..., "--target", "-t", help="Name of the component to trace (case-insensitive)"),
    component_type: Annotated[
        ComponentType | None,
        typer.Option("--type", help="Component type, needed only when a name matches several types"),
    ] = None,
    repo: Annotated[Path | None, typer.Option("--repo", "-r", help="Override repo path (skips managed clone)")] = None,
    output: OutputFormat = typer.Option(OutputFormat.TREE, "--output", "-o", help="Output format"),
    text: bool = typer.Option(False, "--text", help="Also include raw text matches (needs ripgrep; noisy)"),
    html_out: Path = typer.Option(Path("charlie_output.html"), "--html-out", help="HTML output path"),
    dot_out: Path = typer.Option(Path("charlie_output.dot"), "--dot-out", help="DOT output path"),
    open_browser: bool = typer.Option(True, "--open/--no-open", help="Open HTML in browser after writing"),
) -> None:
    """Scan the content repo for all components that depend on TARGET."""
    cfg = Config()
    resolved_repo = _resolve_repo(repo, cfg)
    if text:
        require_ripgrep(_console)

    target_name, target_type = resolve_target(target, component_type, cfg.db_path, _console)
    _console.print(f"Scanning for references to [bold]{target_name}[/bold] [dim]({target_type.value})[/dim]…")

    result = scan_repo(resolved_repo, target_name, target_type, db_path=cfg.db_path, include_text=text)
    render_result(result, output, _console, html_out, dot_out, open_browser)


def _resolve_repo(repo: Path | None, cfg: Config) -> Path:
    if repo is None and not cfg.repo_local_path.exists():
        _console.print("[red]error:[/red] no repo found. Run [bold]charlie setup[/bold] first.")
        raise typer.Exit(1)

    resolved = repo if repo is not None else cfg.repo_local_path
    if not resolved.exists():
        _console.print(f"[red]error:[/red] repo path does not exist: {resolved}")
        raise typer.Exit(1)
    return resolved
