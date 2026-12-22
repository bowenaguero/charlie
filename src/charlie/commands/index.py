from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import Config
from ..graph.builder import IndexStats
from ..services.content import ContentError, refresh, use_folder
from ..utils.console import err, fail, out

_MAX_UNREADABLE = 5


def index(
    path: Annotated[
        Path | None,
        typer.Argument(
            exists=True,
            file_okay=False,
            resolve_path=True,
            help="A content repo, Packs folder or demisto-sdk download. Leave it out to refresh the current one.",
            show_default=False,
        ),
    ] = None,
    pull: Annotated[
        bool, typer.Option("--pull", help="Get the latest content first (git pull, or download from XSOAR again)")
    ] = False,
) -> None:
    """Index a folder, or refresh the index you have.

    Examples: charlie index ~/src/content, charlie index --pull
    """
    cfg = Config()
    try:
        if path is not None and not pull:
            stats = use_folder(cfg, path)
        elif path is not None:
            fail("--pull refreshes the current content, so it does not take a path.", code=2)
        elif not cfg.is_configured:
            stats = use_folder(cfg, Path.cwd())
        else:
            stats = refresh(cfg, pull)
    except ContentError as exc:
        fail(
            f"{escape(str(exc))}.",
            "Give the folder that holds your Packs, or run [bold]charlie setup[/bold] to be guided through it.",
        )
    print_stats(stats)


def reindex() -> None:
    """Refresh the index. Kept for scripts; charlie index does the same."""
    index(path=None, pull=Config().get_content_source() == "xsoar")


def print_stats(stats: IndexStats) -> None:
    root = Config().repo_local_path
    out.print(
        f"[green]✓[/green] Indexed [bold]{stats.nodes:,}[/bold] components from {stats.files_indexed:,} files "
        f"in {stats.duration_s:.1f}s [dim]({escape(str(root))})[/dim]"
    )
    out.print(
        f"  {stats.edges:,} references: {stats.resolved:,} linked, {stats.builtin:,} to platform built-ins, "
        f"{stats.dangling:,} to content not in this repo"
    )
    if stats.unreadable:
        warn_unreadable(list(stats.unreadable), root)


def warn_unreadable(paths: list[Path], root: Path) -> None:
    noun = "file is not valid YAML or JSON and was" if len(paths) == 1 else "files are not valid YAML or JSON and were"
    err.print(f"[yellow]![/yellow] {len(paths)} {noun} skipped:")
    for path in paths[:_MAX_UNREADABLE]:
        err.print(f"    {escape(str(path.relative_to(root) if path.is_relative_to(root) else path))}")
    if len(paths) > _MAX_UNREADABLE:
        err.print(f"    … and {len(paths) - _MAX_UNREADABLE} more")
