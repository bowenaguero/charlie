from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

from ..core.config import DEFAULT_ENVIRONMENT, Config
from ..graph.builder import IndexStats
from .content import use_folder, use_git

log = logging.getLogger(__name__)

# The name becomes a folder, so it has to be safe on every system.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


class EnvironmentNameError(ValueError):
    pass


def add_environment(name: str, source: str | Path, branch: str | None = None) -> IndexStats:
    _check_new_name(name)
    first = not Config().environments
    cfg = Config(name)
    try:
        stats = use_folder(cfg, source) if isinstance(source, Path) else use_git(cfg, source, branch)
    except BaseException:
        # Nothing was saved, so an interrupted or failed clone must not stay behind either.
        shutil.rmtree(cfg.storage_dir, ignore_errors=True)
        raise
    if first:
        cfg.use_environment(name)
    log.info("added environment %s from %s", name, source if isinstance(source, Path) else "git")
    return stats


def remove_environment(name: str) -> None:
    if name == DEFAULT_ENVIRONMENT:
        raise EnvironmentNameError("the default environment cannot be removed, only replaced with charlie setup")  # noqa: TRY003
    check_exists(name)
    cfg = Config(name)
    storage = cfg.storage_dir
    cfg.forget_environment()
    # Only Charlie's own clone and index live here, never a folder the user pointed it at.
    shutil.rmtree(storage, ignore_errors=True)
    log.info("removed environment %s", name)


def check_exists(name: str) -> None:
    known = Config().environments
    if name not in known:
        listed = f"The environments are: {', '.join(known)}" if known else "Add one with charlie env add"
        raise EnvironmentNameError(f"there is no environment named '{name}'. {listed}")  # noqa: TRY003


def _check_new_name(name: str) -> None:
    if not _NAME.fullmatch(name):
        raise EnvironmentNameError(f"'{name}' cannot be a name. Use letters, digits, - and _")  # noqa: TRY003
    # Folder names that differ only in case are the same folder on most Macs and Windows PCs.
    taken = {known.casefold(): known for known in (DEFAULT_ENVIRONMENT, *Config().environments)}
    if name.casefold() in taken:
        raise EnvironmentNameError(f"there is already an environment named '{taken[name.casefold()]}'")  # noqa: TRY003
