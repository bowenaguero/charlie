from __future__ import annotations

import re
import time
from pathlib import Path

from rich.markup import escape

from ..core.config import Config
from ..core.vocabulary import type_name
from ..graph.loader import fingerprint
from ..graph.store import count_by_type, read_meta
from ..utils.console import out
from .index import warn_unreadable
from .targeting import require_index

_SOURCES = {"local": "a folder you chose", "git": "a git repo Charlie cloned", "xsoar": "downloaded from XSOAR"}


def status() -> None:
    """What is indexed, where it came from, and whether it is up to date."""
    cfg = Config()
    require_index(cfg.db_path, refresh=False)
    meta = read_meta(cfg.db_path)
    counts = count_by_type(cfg.db_path)
    root = Path(meta["root"])

    source = _SOURCES.get(cfg.get_content_source(), cfg.get_content_source())
    url = f": {_without_credentials(cfg.get_repo_url() or '')}" if cfg.get_content_source() == "git" else ""
    for title, value in (
        ("Content", f"[bold]{escape(str(root))}[/bold] [dim]({source}{escape(url)})[/dim]"),
        ("Indexed", f"{_ago(float(meta['indexed_at']))}, {_freshness(root, meta['fingerprint'])}"),
        ("Config", f"[dim]{escape(str(cfg.path))}[/dim]"),
        ("Index", f"[dim]{escape(str(cfg.db_path))}[/dim]"),
    ):
        out.print(f"[dim]{title:<9}[/dim]{value}")

    out.print(f"\n[bold]{sum(counts.values()):,}[/bold] components")
    for component_type, count in counts.items():
        out.print(f"  {count:>7,}  {type_name(component_type, count)}")
    unreadable = [Path(p) for p in meta["unreadable"].splitlines() if p]
    if unreadable:
        out.print()
        warn_unreadable(unreadable, root)


def _without_credentials(url: str) -> str:
    return re.sub(r"(?<=://)[^/@]+@", "", url)


def _freshness(root: Path, indexed: str) -> str:
    if not root.exists():
        return "[yellow]but the folder is gone[/yellow]"
    if fingerprint(root) == indexed:
        return "[green]up to date[/green]"
    return "[yellow]and files have changed since; the next question will refresh it[/yellow]"


def _ago(timestamp: float) -> str:
    seconds = max(time.time() - timestamp, 0)
    for size, unit in ((86_400, "day"), (3_600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return f"{count} {unit}{'s' if count != 1 else ''} ago"
    return "just now"
