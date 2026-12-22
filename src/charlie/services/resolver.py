from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import ComponentType
from ..graph.store import Target, all_names, find_by_key, find_targets


@dataclass
class Resolution:
    matches: list[Target] = field(default_factory=list)
    suggestions: list[Target] = field(default_factory=list)


def resolve(db_path: Path, query: str, component_type: ComponentType | None = None) -> Resolution:
    query = query.strip()
    for folded in (False, True):
        matches = find_targets(db_path, query, component_type, folded=folded)
        if matches:
            return Resolution(matches=matches)
    by_key = find_by_key(db_path, query)
    if by_key:
        return Resolution(matches=[by_key])
    return Resolution(suggestions=_suggest(all_names(db_path, component_type), query))


def _suggest(known: list[Target], query: str, limit: int = 5) -> list[Target]:
    folded = query.casefold()
    by_alias: dict[str, list[Target]] = {}
    for target in known:
        by_alias.setdefault(target.name.casefold(), []).append(target)

    substring_hits = sorted((alias for alias in by_alias if folded in alias), key=lambda alias: len(alias))
    close_hits = difflib.get_close_matches(folded, list(by_alias), n=limit, cutoff=0.6)

    suggestions: dict[str, Target] = {}
    for alias in dict.fromkeys([*close_hits, *substring_hits]):
        for target in by_alias[alias]:
            suggestions.setdefault(target.key or target.name, Target(target.name, target.type, target.key))
        if len(suggestions) >= limit:
            break
    return list(suggestions.values())[:limit]
