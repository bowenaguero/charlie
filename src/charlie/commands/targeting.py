from __future__ import annotations

import difflib
import logging
import shlex
from collections import Counter
from pathlib import Path
from typing import NoReturn

import typer
from rich.markup import escape

from ..core.config import DEFAULT_ENVIRONMENT, Config
from ..core.models import ComponentType
from ..core.vocabulary import type_flag, type_name
from ..graph.store import Target, list_packs, search_names
from ..services.freshness import IndexInfo, IndexUnavailableError, ensure_index, prune_indexes
from ..services.resolver import Resolution, resolve
from ..utils.console import err, fail, is_interactive
from ..utils.payloads import error_json

log = logging.getLogger(__name__)

_MAX_LISTED = 10
_MAX_PICKABLE = 200


def require_index(db_path: Path, as_json: bool = False, refresh: bool = True, cfg: Config | None = None) -> IndexInfo:
    cfg = cfg or Config()
    # An index made for --root is a cache, so it can be created on demand.
    disposable = db_path.parent == cfg.root_indexes_dir
    named = not disposable and cfg.environment != DEFAULT_ENVIRONMENT
    try:
        if disposable and not db_path.exists():
            prune_indexes(cfg.root_indexes_dir)
        index = ensure_index(cfg.repo_local_path, db_path, _notify, build_missing=disposable or named, refresh=refresh)
    except IndexUnavailableError as exc:
        if as_json:
            fail_as_json(exc.code, str(exc), exc.hint)
        fail(f"{escape(str(exc))}.", escape(exc.hint))
    if index.stale and refresh:
        _notify(f"{index.root} no longer exists, so this may be out of date.")
    return index


def _notify(message: str) -> None:
    err.print(f"[dim]{escape(message)}[/dim]")


def fail_as_json(code: str, message: str, hint: str, candidates: list[Target] | None = None) -> NoReturn:
    # On stdout, where whoever asked for JSON is already reading.
    print(error_json(code, message, hint, candidates))
    raise typer.Exit(1)


def resolve_targets(
    name: str | None,
    component_type: ComponentType | None,
    db_path: Path,
    command: str,
    as_json: bool,
    match_all: bool,
) -> list[Target]:
    if match_all and name is not None:
        matches = resolve(db_path, name, component_type).matches
        if matches:
            return matches
    return [resolve_target(name, component_type, db_path, command, as_json)]


def resolve_target(
    name: str | None,
    component_type: ComponentType | None,
    db_path: Path,
    command: str,
    as_json: bool = False,
) -> Target:
    if name is None:
        if as_json:
            fail_as_json("no_name", f"{command} needs a component name", "Find one with charlie search WORDS --json.")
        return _browse(component_type, db_path, command)

    resolution = resolve(db_path, name, component_type)
    if len(resolution.matches) == 1:
        match = resolution.matches[0]
        log.debug("resolved %r to %s", name, match.key or match.name)
        return match
    if as_json:
        _fail_resolution_as_json(name, component_type, resolution)
    if resolution.matches:
        if is_interactive():
            return _pick(f"'{name}' matches {len(resolution.matches)} components. Which one?", resolution.matches)
        _fail_ambiguous(name, resolution.matches, command)
    if resolution.suggestions and is_interactive():
        err.print(f"Nothing is named [bold]{escape(name)}[/bold]{_of_type(component_type)}.")
        return _pick("Did you mean one of these?", resolution.suggestions)
    _fail_not_found(name, component_type, resolution.suggestions)


def _fail_resolution_as_json(name: str, component_type: ComponentType | None, resolution: Resolution) -> NoReturn:
    if resolution.matches:
        fail_as_json(
            "ambiguous",
            f"'{name}' matches {len(resolution.matches)} components",
            "Repeat the command with a candidate's key as the name. impact and uses can cover them all: --all-matches.",
            resolution.matches,
        )
    hint = (
        "If one of the candidates is what you meant, repeat the command with its key as the name."
        if resolution.suggestions
        else "Nothing defines or references this name. Try part of it with charlie search WORDS --json."
    )
    fail_as_json("not_found", f"nothing is named '{name}'{_of_type(component_type)}", hint, resolution.suggestions)


def resolve_pack(name: str, db_path: Path, as_json: bool = False) -> str:
    packs = {p.casefold(): p for p in list_packs(db_path)}
    match = packs.get(name.strip().casefold())
    if match is not None:
        return match
    close = difflib.get_close_matches(name.casefold(), packs, n=5)
    if as_json:
        fail_as_json("unknown_pack", f"no pack is named '{name}'", f"Close names: {', '.join(packs[c] for c in close)}")
    hint = f"Did you mean: {escape(', '.join(packs[c] for c in close))}" if close else ""
    fail(f"no pack is named [bold]{escape(name)}[/bold].", hint)


def display_name(target: Target) -> str:
    # Commands share bare names across integrations, so they are always shown with their brand.
    if target.type == ComponentType.INTEGRATION_COMMAND and target.xsoar_id:
        return target.xsoar_id
    return target.name


def distinct_names(targets: list[Target]) -> list[str]:
    # An incident field and an indicator field can share a name; only their ids tell them apart.
    seen = Counter((display_name(t), t.type) for t in targets)
    return [
        f"{display_name(t)} [{t.xsoar_id}]" if seen[display_name(t), t.type] > 1 else display_name(t) for t in targets
    ]


def _browse(component_type: ComponentType | None, db_path: Path, command: str) -> Target:
    if not is_interactive():
        fail(f"{command} needs a component name.", f'For example: charlie {command} "Email Subject"')
    from InquirerPy import inquirer

    while True:
        query = inquirer.text(message="Search for:", instruction="(part of a name)").execute().strip()
        if not query:
            continue
        hits = [hit.target for hit in search_names(db_path, query, component_type)]
        if hits:
            shown = f"first {_MAX_PICKABLE} of {len(hits)}" if len(hits) > _MAX_PICKABLE else f"{len(hits)}"
            return _pick(f"Pick a component ({shown} matches):", hits[:_MAX_PICKABLE])
        err.print(f"[dim]Nothing contains '{escape(query)}'. Try another word.[/dim]")


def _pick(message: str, targets: list[Target]) -> Target:
    from InquirerPy import inquirer
    from InquirerPy.base.control import Choice

    # Positions rather than targets, because InquirerPy turns dataclass values into dicts.
    names = distinct_names(targets)
    choices = [
        Choice(value=i, name=f"{name}  ({type_name(t.type)})")
        for i, (name, t) in enumerate(zip(names, targets, strict=True))
    ]
    picked = inquirer.fuzzy(
        message=message, choices=choices, max_height="50%", instruction="(type to filter)"
    ).execute()
    return targets[picked]


def _fail_ambiguous(name: str, matches: list[Target], command: str) -> NoReturn:
    lines = [
        f"  charlie {command} {shlex.quote(_unique_name(m, matches))} --type {type_flag(m.type)}"
        for m in matches[:_MAX_LISTED]
    ]
    if len(matches) > _MAX_LISTED:
        lines.append(f"  … and {len(matches) - _MAX_LISTED} more. List them with: charlie search {shlex.quote(name)}")
    fail(f"'{escape(name)}' matches {len(matches)} components. Use one of these:", escape("\n".join(lines)))


def _unique_name(match: Target, matches: list[Target]) -> str:
    if match.type == ComponentType.INTEGRATION_COMMAND:
        return display_name(match)
    same_name = [m for m in matches if m.type == match.type and m.name == match.name]
    return match.xsoar_id if len(same_name) > 1 and match.xsoar_id else match.name


def _fail_not_found(name: str, component_type: ComponentType | None, suggestions: list[Target]) -> NoReturn:
    hint = "Did you mean:\n" + "\n".join(
        f"  {escape(display_name(s))} [dim]({type_name(s.type)})[/dim]" for s in suggestions
    )
    if not suggestions:
        hint = "Try part of the name with [bold]charlie search[/bold], or check what is indexed with [bold]charlie status[/bold]."
    fail(f"nothing is named [bold]{escape(name)}[/bold]{_of_type(component_type)}.", hint)


def _of_type(component_type: ComponentType | None) -> str:
    return f" with type {type_name(component_type)}" if component_type else ""
