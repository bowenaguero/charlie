from __future__ import annotations

from typing import Annotated

import typer

from ..core.config import Config
from ..graph.health import check_health
from ..graph.store import file_paths
from ..utils.check_report import render_check
from ..utils.console import out
from ..utils.payloads import check_json
from .options import complete_pack
from .targeting import require_index, resolve_pack

_TERMINAL_LIMIT = 20


def check(
    packs: Annotated[
        list[str] | None,
        typer.Option("--pack", "-p", help="Only check this content pack (repeatable)", autocompletion=complete_pack),
    ] = None,
    limit: Annotated[
        int | None,
        typer.Option(
            "--limit", min=0, help="Rows to show per section, 0 for all; 20 in a terminal", show_default=False
        ),
    ] = None,
    full: Annotated[bool, typer.Option("--full", "-f", help="Print every row, same as --limit 0")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")] = False,
    strict: Annotated[bool, typer.Option("--strict", help="Exit with status 1 when references are missing")] = False,
) -> None:
    """What is broken or unused? References to missing content, and components nothing calls.

    Example: charlie check --pack Phishing --strict
    """
    cfg = Config()
    index = require_index(cfg.db_path, as_json)
    scope = [resolve_pack(p, cfg.db_path, as_json) for p in packs or ()]
    report = check_health(cfg.db_path, scope)
    if as_json:
        print(check_json(report, index, file_paths(cfg.db_path), limit or 0))
    else:
        if full or (limit is None and not out.is_terminal):
            limit = 0
        render_check(out, report, _TERMINAL_LIMIT if limit is None else limit)
    if strict and report.missing:
        raise typer.Exit(1)
