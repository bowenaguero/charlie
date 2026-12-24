from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..core.models import ComponentType
from ..graph.health import HealthReport, MissingRef
from ..graph.store import Link, NodeDetails, Reach, SearchHit, Target
from ..services.changes import ChangeImpact
from ..services.comparison import Comparison, OneSided
from ..services.freshness import IndexInfo

# Raise this only when a field is removed, renamed or changes meaning. Adding fields is compatible.
PAYLOAD_VERSION = 1


def walk_json(
    starts: list[Target],
    reaches: list[Reach],
    upstream: bool,
    index: IndexInfo,
    files: dict[str, Path],
    undefined: list[MissingRef] | None = None,
    limit: int = 0,
) -> str:
    shown = _head(reaches, limit)
    payload = {
        "index": _index(index),
        "targets": [component(start, files, index.root) for start in starts],
        "direction": "dependents" if upstream else "dependencies",
        **_summary(reaches),
        "truncated": len(shown) < len(reaches),
        "results": [_reach(r, files, index.root) for r in shown],
    }
    if undefined is not None:
        payload["undefined"] = [_missing(m, files, index.root) for m in undefined]
    return _dump(payload)


def details_json(details: NodeDetails, index: IndexInfo, files: dict[str, Path], limit: int = 0) -> str:
    used_by = _group_links(details.incoming, files, index.root)
    uses = _group_links(details.outgoing, files, index.root)
    shown_used_by, shown_uses = _head(used_by, limit), _head(uses, limit)
    return _dump({
        "index": _index(index),
        **component(details.target, files, index.root),
        "defined": details.target.key is not None,
        "pack": details.pack,
        "aliases": details.aliases,
        "used_by_total": len(used_by),
        "uses_total": len(uses),
        "truncated": len(shown_used_by) < len(used_by) or len(shown_uses) < len(uses),
        "used_by": shown_used_by,
        "uses": shown_uses,
    })


def check_json(report: HealthReport, index: IndexInfo, files: dict[str, Path], limit: int = 0) -> str:
    missing, unreferenced = _head(report.missing, limit), _head(report.unreferenced, limit)
    return _dump({
        "index": _index(index),
        "packs": list(report.packs),
        "missing_total": len(report.missing),
        "unreferenced_total": len(report.unreferenced),
        "truncated": len(missing) < len(report.missing) or len(unreferenced) < len(report.unreferenced),
        "missing": [_missing(m, files, index.root) for m in missing],
        "unreferenced": [{**component(u.target, files, index.root), "pack": u.pack} for u in unreferenced],
    })


def diff_json(impact: ChangeImpact, index: IndexInfo, files: dict[str, Path], limit: int = 0) -> str:
    affected = impact.affected
    shown = _head(affected, limit)
    return _dump({
        "index": _index(index),
        "base": impact.base,
        "head": impact.head,
        "changed": [
            {
                **component(c.target, files, index.root),
                "changed_files": [_relative(p, index.root) for p in c.files],
                **_summary(c.dependents),
            }
            for c in impact.components
        ],
        "deleted": [_relative(p, index.root) for p in impact.deleted],
        "unmatched": [_relative(p, index.root) for p in impact.unmatched],
        **_summary(affected),
        "truncated": len(shown) < len(affected),
        "affected": [_reach(r, files, index.root) for r in shown],
    })


def comparison_json(result: Comparison, indexes: list[IndexInfo], files: list[dict[str, Path]], limit: int = 0) -> str:
    left, right = (
        lambda target, side=side: component(target, files[side], indexes[side].root) for side in range(len(indexes))
    )
    only_left, only_right = _head(result.only_left, limit), _head(result.only_right, limit)
    different = _head(result.different, limit)
    totals = {
        "only_left_total": len(result.only_left),
        "only_right_total": len(result.only_right),
        "different_total": len(result.different),
    }

    def one_sided(item: OneSided, here: Callable, there: Callable) -> dict[str, Any]:
        return {
            **here(item.target),
            "pack": item.pack,
            "needs": [here(t) for t in item.needs],
            "wanted_by": [there(t) for t in item.wanted_by],
        }

    return _dump({
        "left": {"environment": result.left, "index": _index(indexes[0])},
        "right": {"environment": result.right, "index": _index(indexes[1])},
        **totals,
        "truncated": len(only_left) + len(only_right) + len(different) < sum(totals.values()),
        "only_left": [one_sided(c, left, right) for c in only_left],
        "only_right": [one_sided(c, right, left) for c in only_right],
        "different": [
            {
                "left": left(c.left),
                "right": right(c.right),
                "pack": c.pack,
                "added": [left(t) for t in c.added],
                "removed": [right(t) for t in c.removed],
                "needs": [left(t) for t in c.needs],
            }
            for c in different
        ],
    })


def search_json(hits: list[SearchHit], index: IndexInfo, files: dict[str, Path], limit: int = 0) -> str:
    shown = _head(hits, limit)
    return _dump({
        "index": _index(index),
        "total": len(hits),
        "truncated": len(shown) < len(hits),
        "results": [{**component(h.target, files, index.root), "pack": h.pack} for h in shown],
    })


def error_json(code: str, message: str, hint: str, candidates: list[Target] | None = None) -> str:
    error: dict[str, Any] = {"code": code, "message": message, "hint": hint}
    if candidates:
        error["candidates"] = [{"key": c.key, "name": c.name, "type": c.type.value} for c in candidates]
    return _dump({"error": error})


def component(target: Target, files: dict[str, Path], root: Path) -> dict[str, Any]:
    path = files.get(target.key) if target.key else None
    return {
        "key": target.key,
        "name": target.name,
        "type": target.type.value,
        "id": target.xsoar_id or None,
        "file": _relative(path, root) if path else None,
    }


def _summary(reaches: list[Reach]) -> dict[str, Any]:
    return {
        "total": len(reaches),
        "counts": {t.value: n for t, n in Counter(r.target.type for r in reaches).most_common()},
        "incident_types": sorted(r.target.name for r in reaches if r.target.type == ComponentType.INCIDENT_TYPE),
    }


def _reach(reach: Reach, files: dict[str, Path], root: Path) -> dict[str, Any]:
    return {
        **component(reach.target, files, root),
        "depth": reach.depth,
        "via": reach.via_key,
        "relation": reach.relation.value,
    }


def _missing(missing: MissingRef, files: dict[str, Path], root: Path) -> dict[str, Any]:
    return {
        "name": missing.name,
        "type": missing.type.value,
        "referenced_by": [
            {**component(r.source, files, root), "relation": r.relation.value, "location": r.location}
            for r in missing.referrers
        ],
    }


def _group_links(links: list[Link], files: dict[str, Path], root: Path) -> list[dict[str, Any]]:
    # A script can be called from dozens of tasks in one playbook; repeating the component each time wastes tokens.
    grouped: dict[tuple, dict[str, Any]] = {}
    for link in links:
        ident = (link.other.key or link.other.name, link.other.type, link.relation)
        entry = grouped.setdefault(
            ident,
            {
                **component(link.other, files, root),
                "relation": link.relation.value,
                "builtin": link.builtin,
                "locations": [],
            },
        )
        if link.location:
            entry["locations"].append(link.location)
    return list(grouped.values())


def _index(index: IndexInfo) -> dict[str, Any]:
    indexed_at = datetime.fromtimestamp(index.indexed_at, tz=timezone.utc).isoformat(timespec="seconds")
    return {
        "root": str(index.root),
        "indexed_at": indexed_at,
        "stale": index.stale,
        "unreadable": [_relative(p, index.root) for p in index.unreadable],
    }


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)


def _head(items: list, limit: int) -> list:
    return items[:limit] if limit > 0 else items


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps({"schema_version": PAYLOAD_VERSION, **payload}, separators=(",", ":"), ensure_ascii=False)
