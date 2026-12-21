from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from ..core.config import Config
from .setup import run_index

_console = Console()


def index(
    path: Annotated[
        Path,
        typer.Argument(exists=True, file_okay=False, resolve_path=True, help="Content repo or Packs folder to index"),
    ] = Path(),
) -> None:
    """Index a content folder you already have (no clone or download needed)."""
    cfg = Config()
    cfg.set_local_path(path)
    _console.print(f"Indexing [bold]{path}[/bold]")
    run_index(cfg)
    _console.print("\nTry [bold]charlie impact <name>[/bold] or [bold]charlie show <name>[/bold]")
