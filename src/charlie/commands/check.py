from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console

from ..core.config import Config
from ..graph.health import check_health
from ..utils.check_report import check_json, render_check
from .targeting import require_index

_console = Console()


def check(
    packs: Annotated[
        list[str] | None,
        typer.Option("--pack", "-p", help="Only check components in this pack (repeatable)"),
    ] = None,
    limit: Annotated[int, typer.Option("--limit", min=0, help="Rows to show per section, 0 for all")] = 20,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")] = False,
    strict: Annotated[bool, typer.Option("--strict", help="Exit with status 1 when references are missing")] = False,
) -> None:
    """Find references to content that does not exist, and components nothing calls."""
    cfg = Config()
    require_index(cfg.db_path, _console)
    report = check_health(cfg.db_path, packs or ())
    if as_json:
        print(check_json(report))
    else:
        render_check(_console, report, limit)
    if strict and report.missing:
        raise typer.Exit(1)
