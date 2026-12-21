from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

from .extractors import extract
from .loader import iter_content
from .model import Edge, Node
from .store import write_graph

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexStats:
    files_indexed: int
    nodes: int
    edges: int
    resolved: int
    builtin: int
    dangling: int
    duration_s: float

    @property
    def resolution_rate(self) -> float:
        linkable = self.edges - self.builtin
        return self.resolved / linkable if linkable else 1.0


def build_index(root: Path, db_path: Path) -> IndexStats:
    start = time.monotonic()
    nodes: list[Node] = []
    edges: list[Edge] = []
    files = 0
    for content in iter_content(root):
        extraction = extract(content)
        nodes.extend(extraction.nodes)
        edges.extend(extraction.edges)
        files += 1

    # Build into a sibling file so a failed run never leaves a half-written index behind.
    staging = db_path.with_suffix(".building")
    written = write_graph(staging, nodes, edges, root)
    staging.replace(db_path)

    stats = IndexStats(
        files_indexed=files,
        nodes=written.nodes,
        edges=written.edges,
        resolved=written.resolved,
        builtin=written.builtin,
        dangling=written.dangling,
        duration_s=time.monotonic() - start,
    )
    log.info(
        "indexed %d files: %d nodes, %d edges (%.0f%% resolved)",
        files,
        stats.nodes,
        stats.edges,
        stats.resolution_rate * 100,
    )
    return stats
