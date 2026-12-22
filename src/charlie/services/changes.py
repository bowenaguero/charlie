from __future__ import annotations

import logging
import shutil
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ..core.models import ComponentType
from ..graph.store import WEAK_RELATIONS, Reach, Target, connect, walk

log = logging.getLogger(__name__)

# Split-format scripts and integrations keep code, docs and images beside the YAML that defines them.
_BUNDLE_TYPES = frozenset({ComponentType.AUTOMATION, ComponentType.INTEGRATION})
# Docs, images and tests beside a script do not change what it does.
_BUNDLE_SUFFIXES = frozenset({".py", ".js", ".ps1"})


class GitError(RuntimeError):
    pass


class GitMissingError(GitError):
    def __init__(self) -> None:
        super().__init__("diff needs git, and git is not installed")


class BadRevisionError(GitError):
    def __init__(self, ref: str) -> None:
        super().__init__(f"'{ref}' is not a git revision")


class UnknownRootError(GitError):
    def __init__(self) -> None:
        super().__init__("the index does not record which folder it was built from")


@dataclass(frozen=True)
class ChangedFile:
    path: Path
    status: str

    @property
    def deleted(self) -> bool:
        return self.status == "D"


@dataclass(frozen=True)
class ChangedComponent:
    target: Target
    files: tuple[Path, ...]
    dependents: list[Reach]


@dataclass
class ChangeImpact:
    base: str
    head: str | None
    repo: Path
    components: list[ChangedComponent] = field(default_factory=list)
    deleted: list[Path] = field(default_factory=list)
    unmatched: list[Path] = field(default_factory=list)
    stale: list[Path] = field(default_factory=list)

    @property
    def affected(self) -> list[Reach]:
        changed = {c.target.key for c in self.components}
        closest: dict[str, Reach] = {}
        for component in self.components:
            for reach in component.dependents:
                key = reach.target.key
                if key in changed or key is None:
                    continue
                if key not in closest or reach.depth < closest[key].depth:
                    closest[key] = reach
        return sorted(closest.values(), key=lambda r: (r.depth, r.target.type.value, r.target.name.casefold()))


def change_impact(db_path: Path, base: str, head: str | None = None, max_depth: int = 10) -> ChangeImpact:
    repo = git_root(index_root(db_path))
    files = changed_files(repo, base, head)
    owners = _file_owners(db_path)
    impact = ChangeImpact(base=base, head=head, repo=repo)
    by_target: dict[Target, list[Path]] = defaultdict(list)

    for changed in files:
        if changed.deleted:
            impact.deleted.append(changed.path)
            continue
        targets = _owners_of(changed.path, owners)
        if not targets:
            impact.unmatched.append(changed.path)
        for target in targets:
            by_target[target].append(changed.path)

    impact.stale = _newer_than_index(db_path, [f.path for f in files if not f.deleted])
    for target, paths in sorted(by_target.items(), key=lambda kv: (kv[0].type.value, kv[0].name.casefold())):
        dependents = walk(db_path, target, upstream=True, max_depth=max_depth, skip=WEAK_RELATIONS)
        impact.components.append(ChangedComponent(target, tuple(paths), dependents))
    log.info("diff %s..%s: %d files, %d components", base, head or "worktree", len(files), len(impact.components))
    return impact


def index_root(db_path: Path) -> Path:
    with connect(db_path) as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'root'").fetchone()
    if row is None:
        raise UnknownRootError
    return Path(row["value"])


def git_root(path: Path) -> Path:
    return Path(_git(path, "rev-parse", "--show-toplevel").strip())


def changed_files(repo: Path, base: str, head: str | None = None) -> list[ChangedFile]:
    for ref in (base, head):
        if ref is not None and ref.startswith("-"):
            raise BadRevisionError(ref)
    # Three dots compare against the merge base, which is what a pull request shows.
    spec = [f"{base}...{head}"] if head else [base]
    output = _git(repo, "diff", "--name-status", "--no-renames", "-z", *spec, "--")
    parts = [p for p in output.split("\0") if p]
    return [ChangedFile(repo / path, status[0]) for status, path in zip(parts[::2], parts[1::2], strict=True)]


def _git(cwd: Path, *args: str) -> str:
    git = shutil.which("git")
    if git is None:
        raise GitMissingError
    result = subprocess.run([git, *args], cwd=cwd, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        raise GitError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout


def _file_owners(db_path: Path) -> dict[Path, list[Target]]:
    owners: dict[Path, list[Target]] = defaultdict(list)
    with connect(db_path) as conn:
        for r in conn.execute("SELECT key, type, xsoar_id, name, file_path FROM nodes"):
            component_type = ComponentType(r["type"])
            # A changed integration file is one change to the integration, not one per command it defines.
            if component_type == ComponentType.INTEGRATION_COMMAND:
                continue
            owners[Path(r["file_path"]).resolve()].append(Target(r["name"], component_type, r["key"], r["xsoar_id"]))
    return owners


def _owners_of(path: Path, owners: dict[Path, list[Target]]) -> list[Target]:
    resolved = path.resolve()
    if resolved in owners:
        return owners[resolved]
    if resolved.suffix not in _BUNDLE_SUFFIXES or resolved.stem.endswith("_test"):
        return []
    return [
        target
        for owner_path, targets in owners.items()
        if owner_path.parent == resolved.parent
        for target in targets
        if target.type in _BUNDLE_TYPES
    ]


def _newer_than_index(db_path: Path, paths: list[Path]) -> list[Path]:
    built = db_path.stat().st_mtime
    return [p for p in paths if p.exists() and p.stat().st_mtime > built]
