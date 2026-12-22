from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

from ..core.config import Config
from ..graph.builder import EmptyContentError, IndexStats, build_index
from ..utils.console import err
from .xsoar_downloader import download_xsoar_content

log = logging.getLogger(__name__)


class ContentError(RuntimeError):
    pass


def use_folder(cfg: Config, path: Path) -> IndexStats:
    stats = _index(path, cfg.db_path)
    cfg.set_local_path(path)
    return stats


def use_git(cfg: Config, url: str) -> IndexStats:
    clone = cfg.managed_path
    if _origin_url(clone) == url:
        _git_pull(clone)
    else:
        _git_clone(url, clone)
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
    result = subprocess.run(["git", "-C", str(clone), "remote", "get-url", "origin"], capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def _git_clone(url: str, dest: Path) -> None:
    # Clone next to the old content and swap, so a mistyped URL does not cost the working copy.
    staging = dest.with_name(f"{dest.name}.cloning")
    shutil.rmtree(staging, ignore_errors=True)
    _run_git(["clone", "--", url, str(staging)], "could not clone the repo")
    shutil.rmtree(dest, ignore_errors=True)
    staging.replace(dest)


def _git_pull(repo: Path) -> None:
    _run_git(["-C", str(repo), "pull", "--ff-only"], "could not pull the latest changes")


def _run_git(args: list[str], failure: str) -> None:
    if shutil.which("git") is None:
        raise ContentError("git is not installed")  # noqa: TRY003
    # Git writes to the terminal directly so that its progress and any credential prompt stay visible.
    result = subprocess.run(["git", *args], stdout=subprocess.DEVNULL, env=os.environ)
    if result.returncode != 0:
        raise ContentError(f"{failure} (see git's message above)")  # noqa: TRY003
