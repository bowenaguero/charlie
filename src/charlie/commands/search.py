from __future__ import annotations

from typing import Annotated

import typer
from rich.markup import escape
from rich.table import Table

from ..core.config import Config
from ..core.vocabulary import type_name
from ..graph.store import file_paths, search_names
from ..utils.console import fail, out
from ..utils.payloads import search_json
from ..utils.report import type_style
from .options import JsonLimitOpt, TypeOpt, complete_pack
from .targeting import display_name, distinct_names, require_index, resolve_pack

_TERMINAL_LIMIT = 30


def search(
    query: Annotated[str, typer.Argument(help="Words that must all appear in the name", show_default=False)] = "",
    component_type: TypeOpt = None,
    pack: Annotated[
        str | None, typer.Option("--pack", "-p", help="Only this content pack", autocompletion=complete_pack)
    ] = None,
    full: Annotated[bool, typer.Option("--full", "-f", help="Print every match, not just the first 30")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")] = False,
    limit: JsonLimitOpt = 0,
) -> None:
    """Find components by part of their name, type or pack.

    Example: charlie search email --type field --pack Phishing
    """
    cfg = Config()
    index = require_index(cfg.db_path, as_json)
    if pack is not None:
        pack = resolve_pack(pack, cfg.db_path, as_json)
    hits = search_names(cfg.db_path, query, component_type, pack)
    if as_json:
        print(search_json(hits, index, file_paths(cfg.db_path), limit))
        return
    if not hits:
        fail("no components match.", "Try fewer words, or drop --type or --pack.")

    shown = hits if full or not out.is_terminal else hits[:_TERMINAL_LIMIT]
    if not out.is_terminal:
        for hit in shown:
            print(display_name(hit.target), type_name(hit.target.type), hit.pack, sep="\t")
        return
    table = Table(box=None, pad_edge=False, header_style="dim")
    for column in ("Name", "Type", "Pack"):
        table.add_column(column, overflow="fold")
    for name, hit in zip(distinct_names([h.target for h in shown]), shown, strict=True):
        style = type_style(hit.target.type)
        table.add_row(f"[{style}]{escape(name)}[/{style}]", type_name(hit.target.type), escape(hit.pack))
    out.print(table)
    if len(shown) < len(hits):
        out.print(f"\n[dim]{len(hits) - len(shown)} more. Add words to narrow it down, or --full to see all.[/dim]")
