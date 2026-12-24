from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from ..core.models import ComponentType
from .model import Edge, Node, Relation

SCHEMA_VERSION = "4"

_SCHEMA = """
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE nodes (
    key       TEXT PRIMARY KEY,
    type      TEXT NOT NULL,
    xsoar_id  TEXT NOT NULL,
    name      TEXT NOT NULL,
    file_path TEXT NOT NULL,
    pack      TEXT NOT NULL DEFAULT '',
    digest    TEXT NOT NULL DEFAULT ''
);

CREATE TABLE aliases (
    alias    TEXT NOT NULL,
    folded   TEXT NOT NULL,
    type     TEXT NOT NULL,
    node_key TEXT NOT NULL REFERENCES nodes(key),
    PRIMARY KEY (alias, type, node_key)
);

CREATE TABLE edges (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    source_key   TEXT NOT NULL REFERENCES nodes(key),
    relation     TEXT NOT NULL,
    target_type  TEXT NOT NULL,
    target_ref   TEXT NOT NULL,
    target_key   TEXT REFERENCES nodes(key),
    builtin      INTEGER NOT NULL DEFAULT 0,
    location     TEXT NOT NULL DEFAULT '',
    context      TEXT NOT NULL DEFAULT '',
    UNIQUE (source_key, relation, target_ref, target_key, location)
);

CREATE INDEX idx_aliases_folded ON aliases(folded);
CREATE INDEX idx_edges_target ON edges(target_key);
CREATE INDEX idx_edges_source ON edges(source_key);
CREATE INDEX idx_edges_unresolved ON edges(target_ref) WHERE target_key IS NULL;
"""


class StaleIndexError(RuntimeError):
    def __init__(self) -> None:
        super().__init__("the index was built by an older version of charlie")


@dataclass(frozen=True)
class Target:
    name: str
    type: ComponentType
    key: str | None = None
    xsoar_id: str = ""


@dataclass(frozen=True)
class Dependent:
    source_key: str
    source_name: str
    source_type: ComponentType
    file_path: Path
    relation: Relation
    location: str
    context: str


@dataclass(frozen=True)
class WriteStats:
    nodes: int
    edges: int
    resolved: int
    builtin: int
    dangling: int


@contextmanager
def connect(db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def write_graph(
    db_path: Path,
    nodes: Iterable[Node],
    edges: Iterable[Edge],
    root: Path,
    meta: dict[str, str] | None = None,
) -> WriteStats:
    node_list = _merge_nodes(nodes)
    resolver = _AliasIndex(node_list)
    # dict.fromkeys dedupes repeat files of one component; SQLite UNIQUE treats NULL targets as distinct.
    edge_rows = list(dict.fromkeys(row for edge in edges for row in resolver.rows_for(edge)))

    db_path.unlink(missing_ok=True)
    with connect(db_path) as conn:
        conn.executescript(_SCHEMA)
        conn.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            [("schema_version", SCHEMA_VERSION), ("root", str(root)), *(meta or {}).items()],
        )
        conn.executemany(
            "INSERT INTO nodes (key, type, xsoar_id, name, file_path, pack, digest) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(n.key, n.type.value, n.xsoar_id, n.name, str(n.file), n.pack, n.digest) for n in node_list],
        )
        conn.executemany(
            "INSERT OR IGNORE INTO aliases (alias, folded, type, node_key) VALUES (?, ?, ?, ?)",
            [(a, a.casefold(), n.type.value, n.key) for n in node_list for a in n.aliases],
        )
        conn.executemany(
            """INSERT OR IGNORE INTO edges
               (source_key, relation, target_type, target_ref, target_key, builtin, location, context)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            edge_rows,
        )
        counts = conn.execute(
            """SELECT COUNT(*),
                      SUM(target_key IS NOT NULL),
                      SUM(target_key IS NULL AND builtin = 1),
                      SUM(target_key IS NULL AND builtin = 0)
               FROM edges"""
        ).fetchone()
    return WriteStats(len(node_list), counts[0], counts[1] or 0, counts[2] or 0, counts[3] or 0)


def _merge_nodes(nodes: Iterable[Node]) -> list[Node]:
    # The same component can ship in several files (one per server version); keep one node, all aliases.
    merged: dict[str, Node] = {}
    for node in nodes:
        existing = merged.get(node.key)
        if existing is None:
            merged[node.key] = node
        else:
            merged[node.key] = Node(
                key=existing.key,
                type=existing.type,
                xsoar_id=existing.xsoar_id,
                name=existing.name,
                file=existing.file,
                pack=existing.pack,
                aliases=existing.aliases | node.aliases,
                # Sorted, because files are found in no particular order.
                digest="+".join(sorted({*existing.digest.split("+"), node.digest})),
            )
    return list(merged.values())


class _AliasIndex:
    def __init__(self, nodes: list[Node]) -> None:
        self._exact: dict[tuple[ComponentType, str], set[str]] = defaultdict(set)
        self._folded: dict[tuple[ComponentType, str], set[str]] = defaultdict(set)
        for node in nodes:
            for alias in node.aliases:
                self._exact[(node.type, alias)].add(node.key)
                self._folded[(node.type, alias.casefold())].add(node.key)

    def resolve(self, edge: Edge) -> set[str]:
        for lookup, transform in ((self._exact, str), (self._folded, str.casefold)):
            for ref in (edge.target_ref, edge.alt_ref):
                if not ref:
                    continue
                keys = {k for t in edge.target_types for k in lookup.get((t, transform(ref)), ())}
                if keys:
                    return keys
        return set()

    def rows_for(self, edge: Edge) -> list[tuple]:
        keys = self.resolve(edge)
        base = (edge.source_key, edge.relation.value, edge.target_types[0].value, edge.target_ref)
        tail = (int(edge.builtin), edge.location, edge.context)
        if not keys:
            return [] if edge.tentative else [(*base, None, *tail)]
        # A key the edge's own source owns would be a self-loop from alias overlap; drop it.
        return [(*base, key, *tail) for key in sorted(keys) if key != edge.source_key]


def read_meta(db_path: Path) -> dict[str, str]:
    with connect(db_path) as conn:
        return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}


def count_by_type(db_path: Path) -> dict[ComponentType, int]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT type, COUNT(*) AS n FROM nodes GROUP BY type ORDER BY n DESC, type").fetchall()
    return {ComponentType(r["type"]): r["n"] for r in rows}


def check_schema(db_path: Path) -> None:
    try:
        with connect(db_path) as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    except sqlite3.DatabaseError:
        row = None
    if row is None or row["value"] != SCHEMA_VERSION:
        raise StaleIndexError()


def list_targets(db_path: Path, component_type: ComponentType | None = None) -> list[Target]:
    type_filter = "WHERE type = ?" if component_type else ""
    params = (component_type.value,) if component_type else ()
    with connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT key, type, xsoar_id, name FROM nodes {type_filter} ORDER BY type, name",  # noqa: S608
            params,
        ).fetchall()
    return [Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"]) for r in rows]


def find_targets(db_path: Path, query: str, component_type: ComponentType | None, folded: bool) -> list[Target]:
    column, value = ("folded", query.casefold()) if folded else ("alias", query)
    type_filter = "AND a.type = ?" if component_type else ""
    params = (value, component_type.value) if component_type else (value,)
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT DISTINCT n.key, n.type, n.xsoar_id, n.name
                FROM aliases a JOIN nodes n ON n.key = a.node_key
                WHERE a.{column} = ? {type_filter}
                ORDER BY n.type, n.name""",  # noqa: S608
            params,
        ).fetchall()
        targets = [Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"]) for r in rows]
        if targets:
            return targets
        # Things referenced but not defined in the repo (platform built-ins, other packs) are still searchable.
        ref_column = "lower(target_ref)" if folded else "target_ref"
        unresolved_type = "AND target_type = ?" if component_type else ""
        rows = conn.execute(
            f"""SELECT DISTINCT target_ref, target_type FROM edges
                WHERE target_key IS NULL AND {ref_column} = ? {unresolved_type}""",  # noqa: S608
            (value.lower() if folded else value, *params[1:]),
        ).fetchall()
    return [Target(r["target_ref"], ComponentType(r["target_type"])) for r in rows]


def find_by_key(db_path: Path, key: str) -> Target | None:
    with connect(db_path) as conn:
        return _targets_by_key(conn, [key]).get(key)


def file_paths(db_path: Path) -> dict[str, Path]:
    with connect(db_path) as conn:
        return {r["key"]: Path(r["file_path"]) for r in conn.execute("SELECT key, file_path FROM nodes")}


@dataclass(frozen=True)
class SearchHit:
    target: Target
    pack: str


def search_names(
    db_path: Path, query: str, component_type: ComponentType | None = None, pack: str | None = None
) -> list[SearchHit]:
    words = query.casefold().split()
    clauses, params = [], []
    for word in words:
        clauses.append("instr(a.folded, ?) > 0")
        params.append(word)
    if component_type:
        clauses.append("n.type = ?")
        params.append(component_type.value)
    if pack:
        clauses.append("lower(n.pack) = lower(?)")
        params.append(pack)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT n.key, n.type, n.xsoar_id, n.name, n.pack, MIN(length(a.alias)) AS best
                FROM aliases a JOIN nodes n ON n.key = a.node_key {where}
                GROUP BY n.key""",  # noqa: S608
            params,
        ).fetchall()
    # The closer a name's length is to the query, the closer the match; starting with the query wins ties.
    folded = query.casefold().strip()
    rows.sort(
        key=lambda r: (
            r["name"].casefold() != folded,
            not r["name"].casefold().startswith(folded),
            r["best"] if words else 0,
            r["name"].casefold(),
            r["type"],
        )
    )
    return [SearchHit(Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"]), r["pack"]) for r in rows]


def list_packs(db_path: Path) -> list[str]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT DISTINCT pack FROM nodes WHERE pack != '' ORDER BY pack COLLATE NOCASE").fetchall()
    return [r["pack"] for r in rows]


@dataclass(frozen=True)
class PackLink:
    pack: str
    components: list[str]


def pack_links(db_path: Path, pack: str, needed: bool) -> list[PackLink]:
    own, other = ("s", "t") if needed else ("t", "s")
    with connect(db_path) as conn:
        # A bare command such as "ip" links to every integration that has it, so it needs none of them in particular.
        rows = conn.execute(
            f"""WITH specific AS (
                    SELECT source_key, MIN(target_key) AS target_key FROM edges
                    WHERE target_key IS NOT NULL AND relation != ?
                    GROUP BY source_key, relation, target_ref, location
                    HAVING COUNT(DISTINCT target_key) = 1
                )
                SELECT DISTINCT {other}.pack AS pack, t.name AS name
                FROM specific e JOIN nodes s ON s.key = e.source_key JOIN nodes t ON t.key = e.target_key
                WHERE {own}.pack = ? AND {other}.pack != ? AND {other}.pack != ''
                ORDER BY t.name COLLATE NOCASE""",  # noqa: S608
            (Relation.ASSOCIATED_WITH.value, pack, pack),
        ).fetchall()
    by_pack: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        by_pack[row["pack"]].append(row["name"])
    return [PackLink(p, names) for p, names in sorted(by_pack.items(), key=lambda i: (-len(i[1]), i[0].casefold()))]


def all_names(db_path: Path, component_type: ComponentType | None = None) -> list[Target]:
    type_filter = "AND a.type = ?" if component_type else ""
    params = (component_type.value,) if component_type else ()
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT a.alias, n.key, n.type, n.xsoar_id, n.name
                FROM aliases a JOIN nodes n ON n.key = a.node_key
                WHERE 1 = 1 {type_filter}""",  # noqa: S608
            params,
        ).fetchall()
    return [Target(r["alias"], ComponentType(r["type"]), r["key"], r["xsoar_id"]) for r in rows]


def direct_dependents(db_path: Path, target: Target) -> list[Dependent]:
    if target.key is not None:
        where, params = "e.target_key = ?", (target.key,)
    else:
        where, params = (
            "e.target_key IS NULL AND e.target_ref = ? AND e.target_type = ?",
            (
                target.name,
                target.type.value,
            ),
        )
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT n.key, n.name, n.type, n.file_path, e.relation, e.location, e.context
                FROM edges e JOIN nodes n ON n.key = e.source_key
                WHERE {where}
                ORDER BY n.type, n.name, e.location""",  # noqa: S608
            params,
        ).fetchall()
    return [
        Dependent(
            source_key=r["key"],
            source_name=r["name"],
            source_type=ComponentType(r["type"]),
            file_path=Path(r["file_path"]),
            relation=Relation(r["relation"]),
            location=r["location"],
            context=r["context"],
        )
        for r in rows
    ]


@dataclass(frozen=True)
class Reach:
    target: Target
    depth: int
    via_key: str | None
    relation: Relation


@dataclass(frozen=True)
class Link:
    relation: Relation
    other: Target
    location: str
    builtin: bool
    reference: str = ""


@dataclass(frozen=True)
class NodeDetails:
    target: Target
    file_path: Path | None
    pack: str
    aliases: list[str]
    incoming: list[Link]
    outgoing: list[Link]
    root: Path | None = None

    @property
    def display_path(self) -> str:
        if self.file_path is None:
            return ""
        if self.root is not None and self.file_path.is_relative_to(self.root):
            return str(self.file_path.relative_to(self.root))
        return str(self.file_path)


# Field-to-incident-type associations are metadata, not usage; following them floods impact results.
WEAK_RELATIONS = frozenset({Relation.ASSOCIATED_WITH})
# Classifiers and mappers point at an incident type by name; they are affected when the type itself changes,
# not when something behind its playbook or layout does.
DIRECT_ONLY_RELATIONS = frozenset({
    Relation.CLASSIFIES_TO,
    Relation.MAPS_TYPE,
    Relation.CREATES_TYPE,
    Relation.QUERIES_TYPE,
})
# An integration's default classifier and mapper only matter when it fetches incidents. Its commands do not
# depend on them, so a chain never runs field -> mapper -> integration -> every playbook using its commands.
INGESTION_RELATIONS = frozenset({Relation.USES_CLASSIFIER, Relation.USES_MAPPER})
_IN_CHUNK = 500


def walk(
    db_path: Path,
    start: Target,
    upstream: bool = True,
    max_depth: int = 10,
    skip: frozenset[Relation] = WEAK_RELATIONS,
) -> list[Reach]:
    near, far = ("target_key", "source_key") if upstream else ("source_key", "target_key")
    found: dict[str, tuple[int, str | None, Relation]] = {}
    with connect(db_path) as conn:
        frontier = _first_hop(conn, start, upstream, far, near)
        expanded: set[str] = set()
        depth = 1
        while frontier and depth <= max_depth:
            next_frontier: list[str] = []
            frontier.sort(key=lambda row: row[2] == Relation.PROVIDED_BY.value)
            for via, reached, relation in frontier:
                rel = Relation(relation)
                if reached == start.key or rel in skip:
                    continue
                if depth > 1 and rel in DIRECT_ONLY_RELATIONS:
                    continue
                ingestion = rel in INGESTION_RELATIONS
                if ingestion and depth > 1 and not upstream:
                    continue
                known = found.get(reached)
                # Naming an integration outranks merely being one of many that provide a command.
                if known is None or (rel == Relation.USES_INTEGRATION and known[2] == Relation.PROVIDED_BY):
                    found[reached] = (depth, via, rel)
                stops_here = ingestion and upstream
                if not stops_here and reached not in expanded:
                    expanded.add(reached)
                    next_frontier.append(reached)
            depth += 1
            frontier = _hop(conn, next_frontier, near, far) if depth <= max_depth else []
        targets = _targets_by_key(conn, list(found))
    reaches = [Reach(targets[k], d, via, rel) for k, (d, via, rel) in found.items() if k in targets]
    return sorted(reaches, key=lambda r: (r.depth, r.target.type.value, r.target.name.casefold()))


def walk_all(
    db_path: Path,
    starts: list[Target],
    upstream: bool = True,
    max_depth: int = 10,
    skip: frozenset[Relation] = WEAK_RELATIONS,
) -> list[Reach]:
    start_keys = {s.key for s in starts}
    closest: dict[str | None, Reach] = {}
    for start in starts:
        for reach in walk(db_path, start, upstream, max_depth, skip):
            key = reach.target.key
            if key not in start_keys and (key not in closest or reach.depth < closest[key].depth):
                closest[key] = reach
    return sorted(closest.values(), key=lambda r: (r.depth, r.target.type.value, r.target.name.casefold()))


def _first_hop(conn: sqlite3.Connection, start: Target, upstream: bool, far: str, near: str) -> list[tuple]:
    if start.key is not None:
        return _hop(conn, [start.key], near, far)
    if not upstream:
        return []
    rows = conn.execute(
        """SELECT NULL, source_key, relation FROM edges
           WHERE target_key IS NULL AND target_ref = ? AND target_type = ?
           ORDER BY source_key""",
        (start.name, start.type.value),
    ).fetchall()
    return [tuple(r) for r in rows]


def _hop(conn: sqlite3.Connection, keys: list[str], near: str, far: str) -> list[tuple]:
    rows: list[tuple] = []
    for i in range(0, len(keys), _IN_CHUNK):
        chunk = keys[i : i + _IN_CHUNK]
        placeholders = ",".join("?" * len(chunk))
        rows.extend(
            tuple(r)
            for r in conn.execute(
                f"""SELECT {near}, {far}, relation FROM edges
                    WHERE {near} IN ({placeholders}) AND {far} IS NOT NULL
                    ORDER BY {near}, {far}, relation""",  # noqa: S608
                chunk,
            ).fetchall()
        )
    return rows


def _targets_by_key(conn: sqlite3.Connection, keys: list[str]) -> dict[str, Target]:
    targets: dict[str, Target] = {}
    for i in range(0, len(keys), _IN_CHUNK):
        chunk = keys[i : i + _IN_CHUNK]
        placeholders = ",".join("?" * len(chunk))
        for r in conn.execute(
            f"SELECT key, type, xsoar_id, name FROM nodes WHERE key IN ({placeholders})",  # noqa: S608
            chunk,
        ):
            targets[r["key"]] = Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"])
    return targets


def node_details(db_path: Path, target: Target) -> NodeDetails:
    with connect(db_path) as conn:
        if target.key is None:
            incoming = _links(
                conn,
                """SELECT e.relation, n.key, n.type, n.xsoar_id, n.name, e.location, e.builtin, e.target_ref
                   FROM edges e JOIN nodes n ON n.key = e.source_key
                   WHERE e.target_key IS NULL AND e.target_ref = ? AND e.target_type = ?""",
                (target.name, target.type.value),
            )
            return NodeDetails(target, None, "", [], incoming, [])

        node = conn.execute("SELECT file_path, pack FROM nodes WHERE key = ?", (target.key,)).fetchone()
        root_row = conn.execute("SELECT value FROM meta WHERE key = 'root'").fetchone()
        aliases = [
            r[0] for r in conn.execute("SELECT alias FROM aliases WHERE node_key = ? ORDER BY alias", (target.key,))
        ]
        incoming = _links(
            conn,
            """SELECT e.relation, n.key, n.type, n.xsoar_id, n.name, e.location, e.builtin, e.target_ref
               FROM edges e JOIN nodes n ON n.key = e.source_key
               WHERE e.target_key = ?""",
            (target.key,),
        )
        outgoing = _links(
            conn,
            """SELECT e.relation, n.key, COALESCE(n.type, e.target_type) AS type, COALESCE(n.xsoar_id, '') AS xsoar_id,
                      COALESCE(n.name, e.target_ref) AS name, e.location, e.builtin,
                      e.target_ref
               FROM edges e LEFT JOIN nodes n ON n.key = e.target_key
               WHERE e.source_key = ?""",
            (target.key,),
        )
    root = Path(root_row["value"]) if root_row else None
    return NodeDetails(target, Path(node["file_path"]), node["pack"], aliases, incoming, outgoing, root)


def _links(conn: sqlite3.Connection, query: str, params: tuple) -> list[Link]:
    links = [
        Link(
            relation=Relation(r["relation"]),
            other=Target(r["name"], ComponentType(r["type"]), r["key"], r["xsoar_id"]),
            location=r["location"],
            builtin=bool(r["builtin"]),
            reference=r["target_ref"],
        )
        for r in conn.execute(query, params)
    ]
    return sorted(links, key=lambda link: (link.relation.value, link.other.type.value, link.other.name.casefold()))


def dangling_edges(db_path: Path) -> list[sqlite3.Row]:
    with connect(db_path) as conn:
        return conn.execute(
            """SELECT n.name AS source_name, n.type AS source_type, e.relation, e.target_type, e.target_ref, e.location
               FROM edges e JOIN nodes n ON n.key = e.source_key
               WHERE e.target_key IS NULL AND e.builtin = 0
               ORDER BY e.target_type, e.target_ref"""
        ).fetchall()
