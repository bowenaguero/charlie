from __future__ import annotations

from typing import Annotated

import typer
from rich.markup import escape

from ..core.config import Config
from ..graph.store import file_paths, list_packs
from ..services.comparison import Comparison, compare_indexes
from ..services.environments import EnvironmentNameError, check_exists
from ..services.freshness import IndexInfo
from ..services.resolver import resolve
from ..utils.compare_report import compare_markdown, render_comparison
from ..utils.console import err, fail, out
from ..utils.payloads import comparison_json
from .diff import DiffFormat
from .env import complete_environment
from .options import JsonLimitOpt, TypeOpt
from .targeting import fail_as_json, require_index, resolve_target

_TERMINAL_LIMIT = 20


def compare(
    left: Annotated[
        str, typer.Argument(help="Environment to look at, such as dev", autocompletion=complete_environment)
    ],
    right: Annotated[
        str, typer.Argument(help="Environment to compare it with, such as prod", autocompletion=complete_environment)
    ],
    name: Annotated[
        str | None, typer.Argument(help="Only this component: a name, id or cliName", show_default=False)
    ] = None,
    component_type: TypeOpt = None,
    packs: Annotated[list[str] | None, typer.Option("--pack", "-p", help="Only this content pack (repeatable)")] = None,
    full: Annotated[
        bool, typer.Option("--full", "-f", help="Print every row; a terminal shows 20 per section")
    ] = False,
    output: Annotated[DiffFormat, typer.Option("--output", "-o", help="text, json or markdown")] = DiffFormat.TEXT,
    as_json: Annotated[bool, typer.Option("--json", help="Same as --output json")] = False,
    limit: JsonLimitOpt = 0,
) -> None:
    """How do two environments differ? And what has to move along with a component?

    Example: charlie compare dev prod
    """
    as_json = as_json or output == DiffFormat.JSON
    sides = [_environment(left, as_json), _environment(right, as_json)]
    if left == right:
        _fail("same_environment", f"both sides are {left}", "Name two different environments.", as_json)
    indexes = [require_index(cfg.db_path, as_json, cfg=cfg) for cfg in sides]
    scope = [_pack(p, sides, as_json) for p in packs or ()]
    result = compare_indexes(sides[0].db_path, sides[1].db_path, left, right, component_type, scope)
    if name is not None:
        _narrow(result, name, sides, component_type, as_json)

    if as_json:
        print(comparison_json(result, indexes, [file_paths(cfg.db_path) for cfg in sides], limit))
        return
    _warn_about_unreadable(sides, indexes)
    if output == DiffFormat.MARKDOWN:
        print(compare_markdown(result))
    else:
        render_comparison(out, result, 0 if full or not out.is_terminal else _TERMINAL_LIMIT)


def _environment(name: str, as_json: bool) -> Config:
    try:
        check_exists(name)
    except EnvironmentNameError as exc:
        _fail("unknown_environment", str(exc), "See them with: charlie env list", as_json)
    return Config(name)


def _pack(name: str, sides: list[Config], as_json: bool) -> str:
    known = {pack.casefold(): pack for cfg in sides for pack in list_packs(cfg.db_path)}
    if name.strip().casefold() not in known:
        _fail("unknown_pack", f"neither side has a pack named '{name}'", "", as_json)
    return known[name.strip().casefold()]


def _narrow(result: Comparison, name: str, sides: list[Config], component_type, as_json: bool) -> None:
    # A component that is only on one side has to be looked up there.
    keys = [{t.key for t in resolve(cfg.db_path, name, component_type).matches if t.key} for cfg in sides]
    if not any(keys):
        resolve_target(name, component_type, sides[0].db_path, "compare", as_json)
    result.only_left = [c for c in result.only_left if c.target.key in keys[0]]
    result.only_right = [c for c in result.only_right if c.target.key in keys[1]]
    result.different = [c for c in result.different if c.left.key in keys[0] or c.right.key in keys[1]]
    result.component = name


def _warn_about_unreadable(sides: list[Config], indexes: list[IndexInfo]) -> None:
    for cfg, index in zip(sides, indexes, strict=True):
        if index.unreadable:
            count = len(index.unreadable)
            err.print(
                f"[yellow]![/yellow] {count} {'file' if count == 1 else 'files'} in {cfg.environment} could not be read, so the "
                f"content counts as absent there. List them with: charlie --env {cfg.environment} status"
            )


def _fail(code: str, message: str, hint: str, as_json: bool) -> None:
    if as_json:
        fail_as_json(code, message, hint)
    fail(f"{escape(message)}.", hint)
