from __future__ import annotations

from typing import Annotated

import typer

from ..core.config import Config
from ..core.models import ComponentType
from ..graph.store import WEAK_RELATIONS, node_details, walk
from ..utils.console import out
from ..utils.report import details_json, render_details, render_walk, walk_json
from .options import NameArg, TypeOpt
from .targeting import resolve_target

DepthOpt = Annotated[int, typer.Option("--depth", "-d", min=1, help="How many hops to follow; 1 is direct only")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")]
FullOpt = Annotated[bool, typer.Option("--full", "-f", help="Print every line; long output is shortened in a terminal")]
AllOpt = Annotated[bool, typer.Option("--all-relations", help="Also follow which types a field is associated with")]


def impact(
    name: NameArg = None,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    full: FullOpt = False,
    as_json: JsonOpt = False,
    all_relations: AllOpt = False,
) -> None:
    """What could break if I change NAME? Everything that depends on it.

    Example: charlie impact "Email Subject" --depth 1
    """
    _walk_command("impact", name, component_type, depth, full, as_json, all_relations, upstream=True)


def uses(
    name: NameArg = None,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    full: FullOpt = False,
    as_json: JsonOpt = False,
    all_relations: AllOpt = False,
) -> None:
    """What does NAME rely on? Everything it needs to work.

    Example: charlie uses "Phishing - Generic v3" --depth 1
    """
    _walk_command("uses", name, component_type, depth, full, as_json, all_relations, upstream=False)


def show(
    name: NameArg = None,
    component_type: TypeOpt = None,
    locations: Annotated[
        bool, typer.Option("--locations", "-l", help="Also print where in the file each reference is")
    ] = False,
    full: FullOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Where does NAME live, and what is directly linked to it?

    Example: charlie show emailsubject --locations
    """
    cfg = Config()
    target = resolve_target(name, component_type, cfg.db_path, command="show")
    details = node_details(cfg.db_path, target)
    if as_json:
        print(details_json(details))
    else:
        render_details(out, details, locations=locations, full=full or not out.is_terminal)


def _walk_command(
    command: str,
    name: str | None,
    component_type: ComponentType | None,
    depth: int,
    full: bool,
    as_json: bool,
    all_relations: bool,
    upstream: bool,
) -> None:
    cfg = Config()
    target = resolve_target(name, component_type, cfg.db_path, command=command)
    skip = frozenset() if all_relations else WEAK_RELATIONS
    reaches = walk(cfg.db_path, target, upstream=upstream, max_depth=depth, skip=skip)
    if as_json:
        print(walk_json(target, reaches, upstream))
    else:
        render_walk(out, target, reaches, upstream, full=full or not out.is_terminal)
