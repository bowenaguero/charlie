from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import ComponentType
from .model import Relation
from .store import WEAK_RELATIONS, Target, connect

# Playbooks, scripts and lists only run when something calls them, so an unreferenced one is a real lead.
# Fields, layouts, classifiers and mappers are often wired up through instance settings the repo never sees.
UNREFERENCED_TYPES = (ComponentType.PLAYBOOK, ComponentType.AUTOMATION, ComponentType.LIST)


@dataclass(frozen=True)
class Referrer:
    source: Target
    relation: Relation
    location: str


@dataclass
class MissingRef:
    name: str
    type: ComponentType
    referrers: list[Referrer] = field(default_factory=list)


@dataclass(frozen=True)
class Unreferenced:
    target: Target
    pack: str
    file_path: Path


@dataclass(frozen=True)
class HealthReport:
    missing: list[MissingRef]
    unreferenced: list[Unreferenced]
    packs: tuple[str, ...] = ()


def check_health(db_path: Path, packs: Iterable[str] = ()) -> HealthReport:
    pack_filter = tuple(packs)
    return HealthReport(
        missing=missing_refs(db_path, pack_filter),
        unreferenced=unreferenced(db_path, pack_filter),
        packs=pack_filter,
    )


def missing_refs(db_path: Path, packs: tuple[str, ...] = ()) -> list[MissingRef]:
    pack_clause, pack_params = _pack_clause("n", packs)
    weak_marks = ",".join("?" * len(WEAK_RELATIONS))
    params = (*[r.value for r in WEAK_RELATIONS], *pack_params)
    with connect(db_path) as conn:
        # A field associated with an incident type from another pack is metadata, not a broken reference.
        rows = conn.execute(
            f"""SELECT e.target_ref, e.target_type, e.relation, e.location,
                       n.key, n.type, n.xsoar_id, n.name
                FROM edges e JOIN nodes n ON n.key = e.source_key
                WHERE e.target_key IS NULL AND e.builtin = 0 AND e.relation NOT IN ({weak_marks}) {pack_clause}
                ORDER BY e.target_type, e.target_ref, n.name""",  # noqa: S608
            params,
        ).fetchall()

    grouped: dict[tuple[str, str], MissingRef] = {}
    seen: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
    for r in rows:
        ident = (r["target_type"], r["target_ref"])
        ref = grouped.setdefault(ident, MissingRef(r["target_ref"], ComponentType(r["target_type"])))
        if r["key"] in seen[ident]:
            continue
        seen[ident].add(r["key"])
        source = Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"])
        ref.referrers.append(Referrer(source, Relation(r["relation"]), r["location"]))
    return sorted(grouped.values(), key=lambda m: (-len(m.referrers), m.type.value, m.name.casefold()))


def missing_refs_from(db_path: Path, sources: set[str]) -> list[MissingRef]:
    found = []
    for ref in missing_refs(db_path):
        referrers = [r for r in ref.referrers if r.source.key in sources]
        if referrers:
            found.append(MissingRef(ref.name, ref.type, referrers))
    return found


def unreferenced(
    db_path: Path,
    packs: tuple[str, ...] = (),
    types: tuple[ComponentType, ...] = UNREFERENCED_TYPES,
) -> list[Unreferenced]:
    pack_clause, pack_params = _pack_clause("n", packs)
    type_marks = ",".join("?" * len(types))
    weak_marks = ",".join("?" * len(WEAK_RELATIONS))
    params = (*[t.value for t in types], *pack_params, *[r.value for r in WEAK_RELATIONS])
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT n.key, n.type, n.xsoar_id, n.name, n.pack, n.file_path FROM nodes n
                WHERE n.type IN ({type_marks}) {pack_clause}
                  AND NOT EXISTS (
                      SELECT 1 FROM edges e
                      WHERE e.target_key = n.key AND e.source_key != n.key AND e.relation NOT IN ({weak_marks})
                  )
                ORDER BY n.type, n.name COLLATE NOCASE""",  # noqa: S608
            params,
        ).fetchall()
    return [
        Unreferenced(
            Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"]), r["pack"], Path(r["file_path"])
        )
        for r in rows
    ]


def _pack_clause(alias: str, packs: tuple[str, ...]) -> tuple[str, tuple[str, ...]]:
    if not packs:
        return "", ()
    folded = tuple(p.casefold() for p in packs)
    return f"AND lower({alias}.pack) IN ({','.join('?' * len(folded))})", folded
