from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import ComponentType
from .db import list_known_names

Candidate = tuple[str, ComponentType]


@dataclass
class Resolution:
    matches: list[Candidate] = field(default_factory=list)
    suggestions: list[Candidate] = field(default_factory=list)


def resolve(db_path: Path, query: str, component_type: ComponentType | None = None) -> Resolution:
    known = list_known_names(db_path, component_type)
    query = query.strip()

    exact = [c for c in known if c[0] == query]
    if exact:
        return Resolution(matches=exact)

    folded = query.casefold()
    insensitive = [c for c in known if c[0].casefold() == folded]
    if insensitive:
        return Resolution(matches=insensitive)

    return Resolution(suggestions=_suggest(known, query))


def _suggest(known: list[Candidate], query: str, limit: int = 5) -> list[Candidate]:
    folded = query.casefold()
    by_name: dict[str, list[Candidate]] = {}
    for candidate in known:
        by_name.setdefault(candidate[0].casefold(), []).append(candidate)

    substring_hits = sorted((name for name in by_name if folded in name), key=lambda name: len(name))
    close_hits: list[str] = difflib.get_close_matches(folded, list(by_name), n=limit, cutoff=0.6)

    ordered = list(dict.fromkeys([*close_hits, *substring_hits]))[:limit]
    return [c for name in ordered for c in by_name[name]][:limit]
