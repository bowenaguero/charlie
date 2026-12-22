from __future__ import annotations

from enum import Enum
from typing import Annotated

import typer
from rich.console import Console

from ..core.config import Config
from ..services.changes import GitError, change_impact
from ..utils.diff_report import diff_json, diff_markdown, render_diff
from .targeting import require_index

_console = Console()


class DiffFormat(str, Enum):
    TEXT = "text"
    JSON = "json"
    MARKDOWN = "markdown"


def diff(
    base: Annotated[str, typer.Argument(help="Git revision to compare against, such as main or origin/main")],
    head: Annotated[
        str | None,
        typer.Argument(help="Revision to compare; leave out to use the working tree"),
    ] = None,
    depth: Annotated[int, typer.Option("--depth", "-d", min=1, help="How many hops to follow")] = 10,
    output: Annotated[DiffFormat, typer.Option("--output", "-o", help="text, json or markdown")] = DiffFormat.TEXT,
) -> None:
    """Show which components a git change touches and everything that depends on them."""
    cfg = Config()
    require_index(cfg.db_path, _console)
    try:
        impact = change_impact(cfg.db_path, base, head, max_depth=depth)
    except GitError as exc:
        _console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(1) from exc

    if output == DiffFormat.JSON:
        print(diff_json(impact))
    elif output == DiffFormat.MARKDOWN:
        print(diff_markdown(impact))
    else:
        render_diff(_console, impact)
