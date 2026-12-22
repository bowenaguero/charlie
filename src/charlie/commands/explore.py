from __future__ import annotations

from typing import Annotated

import typer

from ..core.config import Config
from ..core.models import ComponentType
from ..graph.health import missing_refs_from
from ..graph.store import WEAK_RELATIONS, Reach, Target, file_paths, node_details, walk_all
from ..utils.console import out
from ..utils.payloads import details_json, walk_json
from ..utils.report import render_details, render_walk
from .options import JsonLimitOpt, NameArg, TypeOpt
from .targeting import require_index, resolve_target, resolve_targets

DepthOpt = Annotated[int, typer.Option("--depth", "-d", min=1, help="How many hops to follow; 1 is direct only")]
JsonOpt = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON")]
FullOpt = Annotated[bool, typer.Option("--full", "-f", help="Print every line; long output is shortened in a terminal")]
MatchesOpt = Annotated[
    bool, typer.Option("--all-matches", help="If several components share NAME, answer for all of them together")
]
AllOpt = Annotated[bool, typer.Option("--all-relations", help="Also follow which types a field is associated with")]


def impact(
    name: NameArg = None,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    full: FullOpt = False,
    as_json: JsonOpt = False,
    limit: JsonLimitOpt = 0,
    all_relations: AllOpt = False,
    all_matches: MatchesOpt = False,
) -> None:
    """What could break if I change NAME? Everything that depends on it.

    Example: charlie impact "Email Subject" --depth 1
    """
    _walk_command(
        "impact", name, component_type, depth, full, as_json, limit, all_relations, all_matches, upstream=True
    )


def uses(
    name: NameArg = None,
    component_type: TypeOpt = None,
    depth: DepthOpt = 10,
    full: FullOpt = False,
    as_json: JsonOpt = False,
    limit: JsonLimitOpt = 0,
    all_relations: AllOpt = False,
    all_matches: MatchesOpt = False,
) -> None:
    """What does NAME rely on? Everything it needs to work.

    Example: charlie uses "Phishing - Generic v3" --depth 1
    """
    _walk_command("uses", name, component_type, depth, full, as_json, limit, all_relations, all_matches, upstream=False)


def show(
    name: NameArg = None,
    component_type: TypeOpt = None,
    locations: Annotated[
        bool, typer.Option("--locations", "-l", help="Also print where in the file each reference is")
    ] = False,
    full: FullOpt = False,
    as_json: JsonOpt = False,
    limit: JsonLimitOpt = 0,
) -> None:
    """Where does NAME live, and what is directly linked to it?

    Example: charlie show emailsubject --locations
    """
    cfg = Config()
    index = require_index(cfg.db_path, as_json)
    target = resolve_target(name, component_type, cfg.db_path, "show", as_json)
    details = node_details(cfg.db_path, target)
    if as_json:
        print(details_json(details, index, file_paths(cfg.db_path), limit))
    else:
        render_details(out, details, locations=locations, full=full or not out.is_terminal)


def _walk_command(
    command: str,
    name: str | None,
    component_type: ComponentType | None,
    depth: int,
    full: bool,
    as_json: bool,
    limit: int,
    all_relations: bool,
    all_matches: bool,
    upstream: bool,
) -> None:
    cfg = Config()
    index = require_index(cfg.db_path, as_json)
    targets = resolve_targets(name, component_type, cfg.db_path, command, as_json, all_matches)
    skip = frozenset() if all_relations else WEAK_RELATIONS
    reaches = walk_all(cfg.db_path, targets, upstream=upstream, max_depth=depth, skip=skip)
    if as_json:
        undefined = None if upstream else missing_refs_from(cfg.db_path, _keys(targets, reaches))
        print(walk_json(targets, reaches, upstream, index, file_paths(cfg.db_path), undefined, limit))
    else:
        start = targets[0] if len(targets) == 1 else Target(targets[0].name, targets[0].type)
        render_walk(out, start, reaches, upstream, full=full or not out.is_terminal)


def _keys(targets: list[Target], reaches: list[Reach]) -> set[str]:
    return {t.key for t in (*targets, *(r.target for r in reaches)) if t.key}
