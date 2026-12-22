from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from collections import defaultdict
from pathlib import Path

from rich.markup import escape

from ..core.config import Config
from ..graph.builder import EmptyContentError, IndexStats, build_index
from ..utils.console import err
from .xsoar_downloader import download_xsoar_content

log = logging.getLogger(__name__)

_MAX_LISTED = 5


class ContentError(RuntimeError):
    pass


def use_folder(cfg: Config, path: Path) -> IndexStats:
    stats = _index(path, cfg.db_path)
    cfg.set_local_path(path)
    return stats


def use_git(cfg: Config, url: str) -> IndexStats:
    clone = cfg.managed_path
    if _origin_url(clone) == url:
        _update_clone(url, clone)
    else:
        _git_clone(url, clone)
    _warn_about_case_collisions(clone)
    stats = _index(clone, cfg.db_path)
    cfg.set_repo_url(url)
    cfg.set_content_source("git")
    return stats


def use_xsoar(cfg: Config, insecure: bool) -> IndexStats:
    _download(cfg, cfg.managed_path, insecure)
    stats = _index(cfg.managed_path, cfg.db_path)
    cfg.set_content_source("xsoar")
    cfg.set_insecure(insecure)
    return stats


def refresh(cfg: Config, pull: bool) -> IndexStats:
    source = cfg.get_content_source()
    if pull:
        if source == "xsoar":
            _download(cfg, cfg.repo_local_path, cfg.get_insecure())
        elif source == "git" and (url := _origin_url(cfg.managed_path)):
            _update_clone(url, cfg.managed_path)
            _warn_about_case_collisions(cfg.managed_path)
        elif (cfg.repo_local_path / ".git").exists():
            _git_pull(cfg.repo_local_path)
        else:
            raise ContentError(f"{cfg.repo_local_path} is not a git repo, so there is nothing to pull")  # noqa: TRY003
    return _index(cfg.repo_local_path, cfg.db_path)


def _index(root: Path, db_path: Path) -> IndexStats:
    try:
        with err.status("Indexing…"):
            return build_index(root, db_path)
    except EmptyContentError as exc:
        raise ContentError(f"no XSOAR content found in {root}") from exc  # noqa: TRY003


def _download(cfg: Config, content_root: Path, insecure: bool) -> None:
    with err.status("Downloading custom content from XSOAR. This can take a few minutes…"):
        try:
            download_xsoar_content(content_root, insecure=insecure)
        except RuntimeError as exc:
            raise ContentError(str(exc)) from exc
    cfg.set_downloaded_at(time.time())


def _origin_url(clone: Path) -> str | None:
    if not (clone / ".git").exists():
        return None
    # Not "remote get-url", which applies insteadOf rules and then differs from the URL that was given.
    result = subprocess.run(
        ["git", "-C", str(clone), "config", "--get", "remote.origin.url"], capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else None


def _git_clone(url: str, dest: Path) -> None:
    # Clone next to the old content and swap, so a mistyped URL does not cost the working copy.
    staging = dest.with_name(f"{dest.name}.cloning")
    shutil.rmtree(staging, ignore_errors=True)
    _run_git(["clone", "--", url, str(staging)], "could not clone the repo")
    shutil.rmtree(dest, ignore_errors=True)
    staging.replace(dest)


def _update_clone(url: str, clone: Path) -> None:
    """Match the remote exactly. Only for the clone Charlie made, because local changes are discarded."""
    _run_git(["-C", str(clone), "fetch", "--prune", "origin"], "could not fetch the latest changes")
    if _git_paths(clone, "rev-parse", "--verify", "--quiet", "@{upstream}^{commit}") is None:
        # The branch was renamed or deleted on the remote, so start again from its default branch.
        _git_clone(url, clone)
        return
    edited = _locally_changed(clone)
    # Not a pull: that refuses to touch edited files, and fails when the remote history was rewritten.
    _run_git(["-C", str(clone), "reset", "--hard", "--quiet", "@{upstream}"], "could not update to the latest changes")
    if edited:
        noun = "file" if len(edited) == 1 else "files"
        _warn(f"Discarded local changes to {len(edited)} {noun} in Charlie's own clone, {clone}:", edited)


def _locally_changed(clone: Path) -> list[str]:
    changed = _git_paths(clone, "diff", "--name-only", "-z", "HEAD") or []
    # Git reports these as changed forever, although nobody edited them.
    collided = {path for group in _case_collisions(clone) for path in group}
    return [path for path in changed if path not in collided]


def _case_collisions(clone: Path) -> list[list[str]]:
    """Files the disk cannot tell apart, as on most Macs and Windows PCs, so that only one of each group exists."""
    groups: defaultdict[str, list[str]] = defaultdict(list)
    for path in _git_paths(clone, "ls-files", "-z") or []:
        groups[path.casefold()].append(path)
    lookalikes = [group for group in groups.values() if len(group) > 1]
    if not lookalikes:
        return []
    listed = {path.relative_to(clone).as_posix() for path in clone.rglob("*")}
    # A file that opens under a name the disk does not list is really another file of its group.
    return [group for group in lookalikes if any(p not in listed and (clone / p).exists() for p in group)]


def _warn_about_case_collisions(clone: Path) -> None:
    collisions = _case_collisions(clone)
    if collisions:
        _warn(
            "Some file names in this repo differ only in upper and lower case. This disk keeps one of each, "
            "so the others are missing from the index:",
            [" / ".join(group) for group in collisions],
        )


def _warn(message: str, items: list[str]) -> None:
    err.print(f"[yellow]![/yellow] {escape(message)}")
    for item in items[:_MAX_LISTED]:
        err.print(f"    {escape(item)}")
    if len(items) > _MAX_LISTED:
        err.print(f"    … and {len(items) - _MAX_LISTED} more")


def _git_paths(repo: Path, *args: str) -> list[str] | None:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if result.returncode != 0:
        return None
    return [path for path in os.fsdecode(result.stdout).split("\0") if path]


def _git_pull(repo: Path) -> None:
    _run_git(["-C", str(repo), "pull", "--ff-only"], "could not pull the latest changes")


def _run_git(args: list[str], failure: str) -> None:
    if shutil.which("git") is None:
        raise ContentError("git is not installed")  # noqa: TRY003
    # Git writes to the terminal directly so that its progress and any credential prompt stay visible.
    result = subprocess.run(["git", *args], stdout=subprocess.DEVNULL, env=os.environ)
    if result.returncode != 0:
        raise ContentError(f"{failure} (see git's message above)")  # noqa: TRY003
