from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..graph.builder import EmptyContentError, build_index
from ..graph.loader import fingerprint
from ..graph.store import StaleIndexError, check_schema, read_meta

log = logging.getLogger(__name__)


class IndexUnavailableError(RuntimeError):
    def __init__(self, code: str, message: str, hint: str) -> None:
        super().__init__(message)
        self.code = code
        self.hint = hint


@dataclass(frozen=True)
class IndexInfo:
    root: Path
    indexed_at: float
    stale: bool
    unreadable: tuple[Path, ...] = ()


def ensure_index(
    root: Path,
    db_path: Path,
    notify: Callable[[str], None],
    build_missing: bool = False,
    refresh: bool = True,
) -> IndexInfo:
    meta = _usable_meta(db_path)
    if not root.is_dir():
        if meta is None:
            raise _no_index()
        # The content is gone but the index still answers; callers are told it can no longer be checked.
        return _info(meta, stale=True)
    if meta is None and not db_path.exists() and not build_missing:
        raise _no_index()

    if meta is not None and not refresh:
        return _info(meta, stale=meta.get("fingerprint") != fingerprint(root))
    if meta is None or meta.get("root") != str(root) or meta.get("fingerprint") != fingerprint(root):
        notify(f"{'Content changed, re-indexing' if meta else 'Indexing'} {root}…")
        meta = _rebuild(root, db_path)
    return _info(meta, stale=False)


def prune_indexes(directory: Path) -> None:
    # Worktrees come and go; their indexes would otherwise pile up.
    for db_path in directory.glob("*.db"):
        meta = _usable_meta(db_path)
        if meta is None or not Path(meta["root"]).is_dir():
            log.debug("removing index of a deleted root: %s", db_path)
            db_path.unlink(missing_ok=True)


def _usable_meta(db_path: Path) -> dict[str, str] | None:
    if not db_path.exists():
        return None
    try:
        check_schema(db_path)
        return read_meta(db_path)
    except (StaleIndexError, sqlite3.DatabaseError):
        return None


def _rebuild(root: Path, db_path: Path) -> dict[str, str]:
    try:
        build_index(root, db_path)
        return read_meta(db_path)
    except EmptyContentError as exc:
        raise IndexUnavailableError(
            "no_content", f"no XSOAR content found in {root}", "Point charlie at a content repo or a Packs folder."
        ) from exc
    except (OSError, sqlite3.OperationalError) as exc:
        raise IndexUnavailableError(
            "index_not_writable",
            f"could not write the index: {exc}",
            f"Allow writes to {db_path.parent}, for example in the agent's sandbox settings.",
        ) from exc


def _no_index() -> IndexUnavailableError:
    return IndexUnavailableError(
        "no_index",
        "nothing is indexed yet",
        "Run charlie index PATH if you have the content on disk, or charlie setup to fetch it.",
    )


def _info(meta: dict[str, str], stale: bool) -> IndexInfo:
    unreadable = tuple(Path(p) for p in meta.get("unreadable", "").splitlines() if p)
    return IndexInfo(Path(meta["root"]), float(meta.get("indexed_at", 0)), stale, unreadable)
