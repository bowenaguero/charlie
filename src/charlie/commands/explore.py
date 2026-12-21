from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console

from ..core.config import Config
from ..core.models import ComponentType
from ..graph.store import WEAK_RELATIONS, node_details, walk
from ..utils.report import details_json, render_details, render_walk, walk_json
from .targeting import resolve_target

_console = Console()

NameArg = Annotated[str, typer.Argument(help="Component name, id or cliName (case-insensitive)")]
TypeOpt = Annotated[
    ComponentType | None,
    typer.Option("--type", help="Component type, needed only when a name matches several types"),
]
DepthOpt = Annotated[int, typer.Option("--depth", "-d", min=1, help="How many hops to follow")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")]
AllOpt = Annotated[bool, typer.Option("--all-relations", help="Also follow field-to-incident-type associations")]


def impact(
    name: NameArg,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    as_json: JsonOpt = False,
    all_relations: AllOpt = False,
) -> None:
    """Show everything that depends on NAME, directly or through other components."""
    _walk_command("impact", name, component_type, depth, as_json, all_relations, upstream=True)


def uses(
    name: NameArg,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    as_json: JsonOpt = False,
    all_relations: AllOpt = False,
) -> None:
    """Show everything NAME depends on, directly or through other components."""
    _walk_command("uses", name, component_type, depth, as_json, all_relations, upstream=False)


def show(name: NameArg, component_type: TypeOpt = None, as_json: JsonOpt = False) -> None:
    """Show one component: where it lives, what uses it and what it uses."""
    cfg = Config()
    target = resolve_target(name, component_type, cfg.db_path, _console, command="show")
    details = node_details(cfg.db_path, target)
    if as_json:
        print(details_json(details))
    else:
        render_details(_console, details)


def _walk_command(
    command: str,
    name: str,
    component_type: ComponentType | None,
    depth: int,
    as_json: bool,
    all_relations: bool,
    upstream: bool,
) -> None:
    cfg = Config()
    target = resolve_target(name, component_type, cfg.db_path, _console, command=command)
    skip = frozenset() if all_relations else WEAK_RELATIONS
    reaches = walk(cfg.db_path, target, upstream=upstream, max_depth=depth, skip=skip)
    if as_json:
        print(walk_json(target, reaches, upstream))
    else:
        render_walk(_console, target, reaches, upstream)
