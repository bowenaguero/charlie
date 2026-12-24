from __future__ import annotations

import logging
import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass, replace
from pathlib import Path

from .digest import content_digest
from .extractors import extract
from .loader import Candidate, UnreadableFileError, find_candidates, fingerprint, load_content
from .model import Edge, Extraction, Node
from .store import write_graph

log = logging.getLogger(__name__)

# Below this, starting worker processes costs more than it saves.
_PARALLEL_THRESHOLD = 1500
_MAX_WORKERS = 8


class EmptyContentError(RuntimeError):
    pass


@dataclass(frozen=True)
class IndexStats:
    files_indexed: int
    nodes: int
    edges: int
    resolved: int
    builtin: int
    dangling: int
    duration_s: float
    unreadable: tuple[Path, ...] = ()

    @property
    def resolution_rate(self) -> float:
        linkable = self.edges - self.builtin
        return self.resolved / linkable if linkable else 1.0


def build_index(root: Path, db_path: Path) -> IndexStats:
    start = time.monotonic()
    # Taken before reading, so an edit made during the build still counts as a later change.
    content_fingerprint = fingerprint(root)
    nodes: list[Node] = []
    edges: list[Edge] = []
    files = 0
    unreadable: list[Path] = []
    candidates = find_candidates(root)
    for candidate, extraction in zip(candidates, _extract_all(candidates), strict=True):
        if isinstance(extraction, str):
            unreadable.append(candidate.path)
        elif extraction is not None:
            nodes.extend(extraction.nodes)
            edges.extend(extraction.edges)
            files += 1
    if not nodes:
        raise EmptyContentError(str(root))

    # Build into a sibling file so a failed run never leaves a half-written index behind. The process id keeps
    # two runs at the same time from writing into each other's file; the last to finish wins.
    staging = db_path.with_suffix(f".building-{os.getpid()}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    meta = {
        "fingerprint": content_fingerprint,
        "indexed_at": str(time.time()),
        "duration_s": f"{time.monotonic() - start:.3f}",
        "files": str(files),
        "unreadable": "\n".join(str(p) for p in unreadable),
    }
    try:
        written = write_graph(staging, nodes, edges, root, meta)
        staging.replace(db_path)
    finally:
        staging.unlink(missing_ok=True)

    stats = IndexStats(
        files_indexed=files,
        nodes=written.nodes,
        edges=written.edges,
        resolved=written.resolved,
        builtin=written.builtin,
        dangling=written.dangling,
        duration_s=time.monotonic() - start,
        unreadable=tuple(unreadable),
    )
    log.info(
        "indexed %d files: %d nodes, %d edges (%.0f%% resolved)",
        files,
        stats.nodes,
        stats.edges,
        stats.resolution_rate * 100,
    )
    return stats


def _extract_all(candidates: list[Candidate]) -> list[Extraction | str | None]:
    workers = min(os.cpu_count() or 1, _MAX_WORKERS)
    if len(candidates) >= _PARALLEL_THRESHOLD and workers > 1:
        try:
            # Spawn rather than fork: the progress spinner runs on a thread, which fork does not survive safely.
            context = multiprocessing.get_context("spawn")
            with ProcessPoolExecutor(workers, mp_context=context) as pool:
                return list(pool.map(_extract_one, candidates, chunksize=64))
        except (OSError, BrokenProcessPool) as exc:
            log.debug("parallel indexing unavailable, continuing in one process: %s", exc)
    return [_extract_one(candidate) for candidate in candidates]


def _extract_one(candidate: Candidate) -> Extraction | str | None:
    try:
        content = load_content(candidate)
    except UnreadableFileError as exc:
        return str(exc)
    if content is None:
        return None
    extraction = extract(content)
    # The first node is the component the file defines; any others are the commands of an integration.
    extraction.nodes[:1] = [replace(node, digest=content_digest(content)) for node in extraction.nodes[:1]]
    return extraction
