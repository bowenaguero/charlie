from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import ComponentType
from ..graph.model import CALLABLE_TYPES, Relation, node_key
from ..graph.store import WEAK_RELATIONS, Target, connect

log = logging.getLogger(__name__)

# The fingerprint leaves these references out, so a change to one only shows in the links.
_PLAYBOOK_LINKS = frozenset({Relation.RUNS_PLAYBOOK, Relation.DEFAULT_PLAYBOOK})


@dataclass(frozen=True)
class OneSided:
    target: Target
    pack: str
    # What the other side would also need before this could work there.
    needs: tuple[Target, ...] = ()
    # What on the other side refers to this although it is not there.
    wanted_by: tuple[Target, ...] = ()


@dataclass(frozen=True)
class Difference:
    left: Target
    right: Target
    pack: str
    added: tuple[Target, ...]
    removed: tuple[Target, ...]
    needs: tuple[Target, ...]

    @property
    def renamed(self) -> bool:
        return self.left.name != self.right.name


@dataclass
class Comparison:
    left: str
    right: str
    only_left: list[OneSided] = field(default_factory=list)
    only_right: list[OneSided] = field(default_factory=list)
    different: list[Difference] = field(default_factory=list)
    same: int = 0
    # Set when only one component was asked about.
    component: str | None = None


@dataclass(frozen=True)
class _Node:
    target: Target
    pack: str
    digest: str


@dataclass(frozen=True)
class _Link:
    """One reference as written, with every component it can mean."""

    relation: Relation
    location: str
    ref: str
    type: ComponentType
    targets: tuple[str, ...]


class _Side:
    def __init__(self, db_path: Path) -> None:
        self.nodes: dict[str, _Node] = {}
        self.links: dict[str, list[_Link]] = defaultdict(list)
        self.aliases: dict[tuple[ComponentType, str], set[str]] = defaultdict(set)
        with connect(db_path) as conn:
            for r in conn.execute("SELECT key, type, xsoar_id, name, pack, digest FROM nodes"):
                target = Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"])
                self.nodes[r["key"]] = _Node(target, r["pack"], r["digest"])
            for r in conn.execute("SELECT folded, type, node_key FROM aliases"):
                self.aliases[ComponentType(r["type"]), r["folded"]].add(r["node_key"])
            grouped: dict[tuple, list[str]] = defaultdict(list)
            for r in conn.execute(
                "SELECT source_key, relation, location, target_ref, target_type, target_key FROM edges"
            ):
                reference = (r["source_key"], r["relation"], r["location"], r["target_ref"], r["target_type"])
                grouped[reference] += [r["target_key"]] if r["target_key"] else []
        for (source, relation, location, ref, ref_type), targets in grouped.items():
            self.links[source].append(
                _Link(Relation(relation), location, ref.casefold(), ComponentType(ref_type), tuple(sorted(targets)))
            )

    def meanings(self, link: _Link) -> set[str]:
        types = CALLABLE_TYPES if link.relation == Relation.CALLS else (link.type,)
        return {key for t in types for key in self.aliases.get((t, link.ref), ())}


def compare_indexes(
    left_db: Path,
    right_db: Path,
    left: str,
    right: str,
    component_type: ComponentType | None = None,
    packs: Iterable[str] = (),
) -> Comparison:
    comparer = _Comparer(_Side(left_db), _Side(right_db))
    result = comparer.run(left, right)
    if component_type:
        _keep(result, lambda target, _: target.type == component_type)
    wanted_packs = set(packs)
    if wanted_packs:
        _keep(result, lambda _, pack: pack in wanted_packs)
    log.info("compared %s with %s: %d different", left, right, len(result.different))
    return result


def _keep(result: Comparison, accepts: Callable[[Target, str], bool]) -> None:
    result.only_left = [c for c in result.only_left if accepts(c.target, c.pack)]
    result.only_right = [c for c in result.only_right if accepts(c.target, c.pack)]
    result.different = [c for c in result.different if accepts(c.left, c.pack)]


class _Comparer:
    def __init__(self, left: _Side, right: _Side) -> None:
        self._left = left
        self._right = right
        self._to_right = _pair(left, right)
        self._to_left = {theirs: ours for ours, theirs in self._to_right.items()}

    def run(self, left: str, right: str) -> Comparison:
        result = Comparison(left, right)
        wanted_left, wanted_right = self._wanted(self._left, self._right), self._wanted(self._right, self._left)
        for key, node in self._left.nodes.items():
            if node.target.type == ComponentType.INTEGRATION_COMMAND:
                continue
            if key not in self._to_right:
                result.only_left.append(OneSided(node.target, node.pack, self._needs(key), wanted_right.get(key, ())))
            elif self._differs(key):
                result.different.append(self._difference(key))
            else:
                result.same += 1
        for key, node in self._right.nodes.items():
            if key not in self._to_left and node.target.type != ComponentType.INTEGRATION_COMMAND:
                result.only_right.append(OneSided(node.target, node.pack, (), wanted_left.get(key, ())))
        result.only_left.sort(key=lambda c: _order(c.target))
        result.only_right.sort(key=lambda c: _order(c.target))
        result.different.sort(key=lambda c: _order(c.left))
        return result

    def _differs(self, key: str) -> bool:
        ours, theirs = self._left.nodes[key], self._right.nodes[self._to_right[key]]
        if ours.digest != theirs.digest:
            return True
        return any(link.relation in _PLAYBOOK_LINKS for side in self._changed_links(key) for link in side)

    def _difference(self, key: str) -> Difference:
        ours, theirs = self._left.nodes[key], self._right.nodes[self._to_right[key]]
        new, gone = self._changed_links(key)
        before = {t for link in self._right.links[theirs.target.key or ""] for t in link.targets}
        after = {t for link in self._left.links[key] for t in link.targets}
        added = [t for link in new for t in link.targets if self._to_right.get(t) not in before]
        removed = [t for link in gone for t in link.targets if self._to_left.get(t) not in after]
        return Difference(
            ours.target,
            theirs.target,
            ours.pack,
            _targets(self._left, added),
            _targets(self._right, removed),
            self._needs(key),
        )

    def _changed_links(self, key: str) -> tuple[list[_Link], list[_Link]]:
        ours, theirs = self._left.links[key], self._right.links[self._to_right[key]]
        their_refs = {(k.relation, k.location, k.ref) for k in theirs}
        our_refs = {(k.relation, k.location, k.ref) for k in ours}
        # The same reference can be written as an id on one side and as a name on the other.
        their_meanings = {(k.relation, k.location, m) for k in theirs for m in self._in_left_terms(k)}
        our_meanings = {(k.relation, k.location, m) for k in ours for m in k.targets or self._left.meanings(k)}
        new = [
            k
            for k in ours
            if (k.relation, k.location, k.ref) not in their_refs
            and not any((k.relation, k.location, t) in their_meanings for t in k.targets)
        ]
        gone = [
            k
            for k in theirs
            if (k.relation, k.location, k.ref) not in our_refs
            and not any((k.relation, k.location, m) in our_meanings for m in self._in_left_terms(k))
        ]
        return new, gone

    def _in_left_terms(self, link: _Link) -> set[str]:
        return {self._to_left[t] for t in link.targets if t in self._to_left} or self._left.meanings(link)

    def _needs(self, start: str) -> tuple[Target, ...]:
        """What the right side lacks, following only what is itself missing: the rest already works there."""
        needed: dict[str, None] = {}
        queue = [start]
        while queue:
            for link in self._left.links.get(queue.pop(), ()):
                # A command that any of several integrations can run is fine as long as one of them is there.
                if link.relation in WEAK_RELATIONS or any(t in self._to_right for t in link.targets):
                    continue
                for target in map(self._owner_if_missing, link.targets):
                    if target != start and target not in needed:
                        needed[target] = None
                        queue.append(target)
        return _targets(self._left, needed)

    def _owner_if_missing(self, key: str) -> str:
        if self._left.nodes[key].target.type == ComponentType.INTEGRATION_COMMAND:
            for link in self._left.links.get(key, ()):
                if link.relation == Relation.PROVIDED_BY and link.targets and link.targets[0] not in self._to_right:
                    return link.targets[0]
        return key

    def _wanted(self, by: _Side, of: _Side) -> dict[str, tuple[Target, ...]]:
        """Components of one side, with what refers to them on the other side without finding anything."""
        found: dict[str, dict[str, None]] = defaultdict(dict)
        for source, links in by.links.items():
            for link in links:
                if not link.targets:
                    for key in of.meanings(link):
                        found[key][source] = None
        return {key: _targets(by, sources) for key, sources in found.items()}


def _pair(left: _Side, right: _Side) -> dict[str, str]:
    pairs = {key: key for key in left.nodes if key in right.nodes}
    ours = _by_name(left, set(pairs))
    theirs = _by_name(right, set(pairs))
    # An exported component can have its name for an id, or a new id after being created again.
    for name, keys in ours.items():
        if len(keys) == 1 and len(theirs.get(name, ())) == 1:
            pairs[keys[0]] = theirs[name][0]
    pairs.update(_pair_commands(left, right, pairs))
    return pairs


def _pair_commands(left: _Side, right: _Side, pairs: dict[str, str]) -> dict[str, str]:
    # The key of a command holds the id of its integration, which may differ between the sides.
    found: dict[str, str] = {}
    for key, node in left.nodes.items():
        if node.target.type != ComponentType.INTEGRATION_COMMAND or key in pairs:
            continue
        for link in left.links.get(key, ()):
            theirs = pairs.get(link.targets[0]) if link.relation == Relation.PROVIDED_BY and link.targets else None
            if theirs:
                integration_id = right.nodes[theirs].target.xsoar_id
                candidate = node_key(ComponentType.INTEGRATION_COMMAND, f"{integration_id}/{node.target.name}")
                if candidate in right.nodes:
                    found[key] = candidate
    return found


def _by_name(side: _Side, paired: set[str]) -> dict[tuple[ComponentType, str], list[str]]:
    names: dict[tuple[ComponentType, str], list[str]] = defaultdict(list)
    for key, node in side.nodes.items():
        if key not in paired and node.target.type != ComponentType.INTEGRATION_COMMAND:
            names[node.target.type, node.target.name.casefold()].append(key)
    return names


def _targets(side: _Side, keys: Iterable[str]) -> tuple[Target, ...]:
    return tuple(sorted((side.nodes[key].target for key in dict.fromkeys(keys)), key=_order))


def _order(target: Target) -> tuple[str, str]:
    return target.type.value, target.name.casefold()
