from __future__ import annotations

import difflib
from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import Config
from ..graph.store import PackLink, list_packs, pack_links
from ..utils.console import fail, out
from .options import complete_pack
from .targeting import require_index

_MAX_EXAMPLES = 3
_MAX_PACKS = 15


def pack(
    name: Annotated[
        str, typer.Argument(help="Content pack folder name", show_default=False, autocompletion=complete_pack)
    ],
    full: Annotated[bool, typer.Option("--full", "-f", help="Print every pack and component")] = False,
) -> None:
    """Which packs does this content pack need, and which packs need it?

    Example: charlie pack Phishing
    """
    cfg = Config()
    require_index(cfg.db_path)
    packs = list_packs(cfg.db_path)
    match = next((p for p in packs if p.casefold() == name.casefold()), None)
    if match is None:
        close = difflib.get_close_matches(name.casefold(), {p.casefold(): p for p in packs}, n=5)
        names = {p.casefold(): p for p in packs}
        hint = f"Did you mean: {escape(', '.join(names[c] for c in close))}" if close else ""
        fail(f"no pack is named [bold]{escape(name)}[/bold].", hint)

    needs = pack_links(cfg.db_path, match, needed=True)
    needed_by = pack_links(cfg.db_path, match, needed=False)
    show_all = full or not out.is_terminal
    out.print(f"[bold cyan]{escape(match)}[/bold cyan] needs {_count(needs)}")
    hidden = _render(needs, show_all)
    out.print(
        f"\n{_count(needed_by)} {'needs' if len(needed_by) == 1 else 'need'} [bold cyan]{escape(match)}[/bold cyan]"
    )
    hidden += _render(needed_by, show_all)
    if hidden:
        out.print(f"\n[dim]{hidden} more not shown. Use --full for everything.[/dim]")


def _count(links: list[PackLink]) -> str:
    return f"[bold]{len(links)}[/bold] {'pack' if len(links) == 1 else 'packs'}"


def _render(links: list[PackLink], full: bool) -> int:
    shown = links if full else links[:_MAX_PACKS]
    width = max((len(link.pack) for link in shown), default=0)
    for link in shown:
        examples = link.components if full else link.components[:_MAX_EXAMPLES]
        more = len(link.components) - len(examples)
        text = ", ".join(examples) + (f" and {more} more" if more else "")
        out.print(
            f"  [cyan]{escape(link.pack.ljust(width))}[/cyan]  [dim]{escape(text)}[/dim]",
            no_wrap=not full,
            overflow="ellipsis" if not full else None,
        )
    return len(links) - len(shown)
