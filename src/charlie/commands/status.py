from __future__ import annotations

import re
import time
from pathlib import Path

from rich.markup import escape

from ..core.config import DEFAULT_ENVIRONMENT, Config
from ..core.vocabulary import type_name
from ..graph.loader import fingerprint
from ..graph.store import count_by_type, read_meta
from ..services.remote import RemoteState, RemoteStatus, check_remote
from ..utils.console import err, out
from .index import index_command, warn_unreadable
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
    url = f": {without_credentials(cfg.get_repo_url() or '')}" if cfg.get_content_source() == "git" else ""
    remote = _remote_line(cfg)
    named = cfg.environments not in ([], [DEFAULT_ENVIRONMENT])
    for title, value in (
        *([("Env", f"[bold]{cfg.environment}[/bold]")] if named else []),
        ("Content", f"[bold]{escape(str(root))}[/bold] [dim]({source}{escape(url)})[/dim]"),
        ("Indexed", f"{ago(float(meta['indexed_at']))}, {_freshness(root, meta['fingerprint'])}"),
        *([("Remote", remote)] if remote else []),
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


def without_credentials(url: str) -> str:
    return re.sub(r"(?<=://)[^/@]+@", "", url)


def _freshness(root: Path, indexed: str) -> str:
    if not root.exists():
        return "[yellow]but the folder is gone[/yellow]"
    if fingerprint(root) == indexed:
        return "[green]up to date with the files on disk[/green]"
    return "[yellow]and files have changed since; the next question will refresh it[/yellow]"


def _remote_line(cfg: Config) -> str | None:
    if cfg.get_content_source() == "xsoar":
        downloaded_at = cfg.get_downloaded_at()
        if downloaded_at is None:
            return None
        return f"downloaded {ago(downloaded_at)}; [cyan]{index_command(cfg)} --pull[/cyan] downloads it again"
    with err.status("Checking the remote…"):
        remote = check_remote(cfg)
    if remote is None:
        return None
    pull = f"{index_command(cfg)} --pull" if cfg.get_content_source() == "git" else "git pull"
    return _describe_remote(remote, pull)


def _describe_remote(remote: RemoteStatus, pull: str) -> str:
    ref = escape(remote.ref)
    if remote.state is RemoteState.CURRENT:
        return f"[green]up to date with {ref}[/green]"
    if remote.state is RemoteState.UNREACHABLE:
        return f"[yellow]could not check {ref}[/yellow] [dim](offline, or git needs you to sign in)[/dim]"
    if remote.state is RemoteState.BRANCH_GONE:
        return f"[yellow]{ref} no longer exists on the remote[/yellow]"
    if remote.state is RemoteState.UNTRACKED:
        return "[dim]not checked, because the current branch does not track a remote one[/dim]"
    if remote.commits is None:
        return f"[yellow]{ref} has new commits[/yellow]; run [cyan]{pull}[/cyan]"
    noun = "commit" if remote.commits == 1 else "commits"
    return f"[yellow]{remote.commits:,} {noun} behind {ref}[/yellow]; run [cyan]{pull}[/cyan]"


def ago(timestamp: float) -> str:
    seconds = max(time.time() - timestamp, 0)
    for size, unit in ((86_400, "day"), (3_600, "hour"), (60, "minute")):
        if seconds >= size:
            count = int(seconds // size)
            return f"{count} {unit}{'s' if count != 1 else ''} ago"
    return "just now"
