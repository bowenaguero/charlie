from __future__ import annotations

import logging
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from ..core.config import Config

log = logging.getLogger(__name__)

_CACHE_KEY = "remote_check"
_CACHE_TTL_SECONDS = 86_400
_STATUS_TIMEOUT = 5.0
_NOTICE_TIMEOUT = 3.0
_FETCH_TIMEOUT = 10.0


class RemoteState(Enum):
    CURRENT = "current"
    BEHIND = "behind"
    UNREACHABLE = "unreachable"
    BRANCH_GONE = "branch_gone"
    UNTRACKED = "untracked"


@dataclass(frozen=True)
class RemoteStatus:
    state: RemoteState
    ref: str = ""
    commits: int | None = None


@dataclass(frozen=True)
class _Upstream:
    ref: str
    remote: str
    branch: str


def check_remote(cfg: Config) -> RemoteStatus | None:
    root = cfg.repo_local_path
    if cfg.get_content_source() == "xsoar" or _git(root, "rev-parse", "--git-dir") is None:
        return None
    upstream = _upstream(root)
    if upstream is None:
        return RemoteStatus(RemoteState.UNTRACKED)

    tip = _remote_tip(root, upstream, _STATUS_TIMEOUT)
    if tip is None:
        return RemoteStatus(RemoteState.UNREACHABLE, upstream.ref)
    if not tip:
        return RemoteStatus(RemoteState.BRANCH_GONE, upstream.ref)
    managed = cfg.get_content_source() == "git"
    if managed:
        _remember(cfg, tip)
    if _contains(root, tip):
        return RemoteStatus(RemoteState.CURRENT, upstream.ref)
    if managed:
        # Only the clone Charlie owns: fetching moves refs, which is not ours to do in someone's working repo.
        _git(root, *_FETCH, upstream.remote, upstream.branch, timeout=_FETCH_TIMEOUT)
    return RemoteStatus(RemoteState.BEHIND, upstream.ref, _count_missing(root, tip))


def new_commits_on(cfg: Config) -> str | None:
    """The remote branch that has commits the managed clone lacks, asking the remote at most once a day."""
    root = cfg.repo_local_path
    if cfg.get_content_source() != "git" or not (root / ".git").exists():
        return None
    upstream = _upstream(root)
    if upstream is None:
        return None
    cached = cfg.load().get(_CACHE_KEY, {})
    tip = cached.get("tip") if cached.get("url") == cfg.get_repo_url() else None
    if tip is None or time.time() - cached.get("checked_at", 0.0) >= _CACHE_TTL_SECONDS:
        # A failed check is remembered too, or every command would stall while offline.
        tip = _remote_tip(root, upstream, _NOTICE_TIMEOUT) or tip or ""
        _remember(cfg, tip)
    return upstream.ref if tip and not _contains(root, tip) else None


_FETCH = (
    "-c",
    "gc.auto=0",
    "-c",
    "maintenance.auto=false",
    "fetch",
    "--quiet",
    "--no-tags",
    "--no-recurse-submodules",
)


def _remember(cfg: Config, tip: str) -> None:
    data = cfg.load()
    data[_CACHE_KEY] = {"url": cfg.get_repo_url(), "tip": tip, "checked_at": time.time()}
    try:
        cfg.save(data)
    except OSError as exc:
        log.debug("could not save the remote check: %s", exc)


def _upstream(root: Path) -> _Upstream | None:
    head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    if not head:
        return None
    fields = "%(upstream:short)%09%(upstream:remotename)%09%(upstream:remoteref)"
    parts = (_git(root, "for-each-ref", f"--format={fields}", head) or "").split("\t")
    # A branch can also track another local branch, whose remote is ".".
    if len(parts) != 3 or not all(parts) or parts[1] == ".":
        return None
    return _Upstream(*parts)


def _remote_tip(root: Path, upstream: _Upstream, timeout: float) -> str | None:
    """The commit the remote branch is at, empty if the branch is gone, None if the remote did not answer."""
    listing = _git(root, "ls-remote", upstream.remote, upstream.branch, timeout=timeout)
    return None if listing is None else listing.partition("\t")[0]


def _contains(root: Path, commit: str) -> bool:
    return _git(root, "merge-base", "--is-ancestor", commit, "HEAD") is not None


def _count_missing(root: Path, tip: str) -> int | None:
    count = _git(root, "rev-list", "--count", f"HEAD..{tip}")
    return int(count) if count else None


def _git(root: Path, *args: str, timeout: float = 10.0) -> str | None:
    # Nobody asked for this network call, so it must fail rather than prompt for a password or passphrase.
    # A new session leaves ssh without a terminal to prompt on.
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "",
        "SSH_ASKPASS_REQUIRE": "never",
        "GCM_INTERACTIVE": "never",
    }
    try:
        process = subprocess.Popen(
            ["git", "-C", str(root), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
            start_new_session=True,
        )
    except OSError as exc:
        log.debug("could not run git: %s", exc)
        return None
    with process:
        try:
            stdout, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            log.debug("git %s timed out after %ss", args, timeout)
            _stop(process)
            return None
        except KeyboardInterrupt:
            _stop(process)
            raise
    return stdout.strip() if process.returncode == 0 else None


def _stop(process: subprocess.Popen[str]) -> None:
    # Git's transport helpers are separate processes. SIGTERM lets git remove its lock files.
    if os.name == "posix":
        os.killpg(process.pid, signal.SIGTERM)
    else:
        process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
