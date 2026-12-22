import sys
import time

import pytest
from git_repo import commit_all, git, init_repo

from charlie.core import config as config_module
from charlie.core.config import Config
from charlie.services import remote
from charlie.services.remote import RemoteState, check_remote, new_commits_on

DAY = 86_400


@pytest.fixture()
def origin(tmp_path):
    path = tmp_path / "origin"
    path.mkdir()
    (path / "a.yml").write_text("id: a")
    init_repo(path)
    return path


@pytest.fixture()
def clone(tmp_path, origin, monkeypatch):
    path = tmp_path / "data" / "repo"
    path.parent.mkdir()
    git(tmp_path, "clone", "-q", str(origin), str(path))
    monkeypatch.setattr(config_module, "_CONFIG_FILE", tmp_path / "config" / "config.json")
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", path)
    return path


@pytest.fixture()
def cfg(clone, origin):
    cfg = Config()
    cfg.set_repo_url(str(origin))
    cfg.set_content_source("git")
    return cfg


def status_of(cfg):
    status = check_remote(cfg)
    assert status is not None
    return status


def push(origin, name):
    (origin / name).write_text("id: x")
    commit_all(origin, name)


def refs(repo):
    return git(repo, "for-each-ref")


def test_current_then_behind_then_pulled(cfg, clone, origin):
    assert status_of(cfg).state is RemoteState.CURRENT
    push(origin, "b.yml")
    push(origin, "c.yml")
    behind = status_of(cfg)
    assert (behind.state, behind.ref, behind.commits) == (RemoteState.BEHIND, "origin/main", 2)
    git(clone, "pull", "-q", "--ff-only")
    assert status_of(cfg).state is RemoteState.CURRENT


def test_own_unpushed_commits_are_not_behind(cfg, clone):
    push(clone, "mine.yml")
    assert status_of(cfg).state is RemoteState.CURRENT


def test_a_folder_of_the_user_is_never_fetched_into(cfg, clone, origin):
    cfg.set_local_path(clone)
    before = refs(clone)
    push(origin, "b.yml")
    behind = status_of(cfg)
    assert (behind.state, behind.commits) == (RemoteState.BEHIND, None)
    assert refs(clone) == before
    assert not (clone / ".git" / "FETCH_HEAD").exists()


def test_a_subfolder_of_a_repo_is_checked(cfg, clone, origin):
    (clone / "Packs").mkdir()
    cfg.set_local_path(clone / "Packs")
    push(origin, "b.yml")
    assert status_of(cfg).state is RemoteState.BEHIND


def test_unreachable_remote(cfg, origin):
    origin.rename(origin.with_name("moved"))
    assert status_of(cfg).state is RemoteState.UNREACHABLE


def test_deleted_remote_branch(cfg, origin):
    git(origin, "branch", "-m", "main", "trunk")
    assert status_of(cfg).state is RemoteState.BRANCH_GONE


@pytest.mark.parametrize("args", [("checkout", "-q", "-b", "feature"), ("checkout", "-q", "--detach")])
def test_branch_without_upstream(cfg, clone, args):
    git(clone, *args)
    assert status_of(cfg).state is RemoteState.UNTRACKED
    assert new_commits_on(cfg) is None


def test_folder_without_git(cfg, tmp_path):
    (tmp_path / "plain").mkdir()
    cfg.set_local_path(tmp_path / "plain")
    assert check_remote(cfg) is None


def test_notice_asks_the_remote_once_a_day(cfg, clone, origin, monkeypatch):
    assert new_commits_on(cfg) is None
    push(origin, "b.yml")
    assert new_commits_on(cfg) is None
    later = time.time() + DAY + 1
    monkeypatch.setattr(remote.time, "time", lambda: later)
    assert new_commits_on(cfg) == "origin/main"
    git(clone, "pull", "-q", "--ff-only")
    assert new_commits_on(cfg) is None


def test_notice_remembers_a_failed_check(cfg, origin, monkeypatch):
    origin.rename(origin.with_name("moved"))
    assert new_commits_on(cfg) is None
    monkeypatch.setattr(remote, "_remote_tip", lambda *_: pytest.fail("asked again"))
    assert new_commits_on(cfg) is None


def test_notice_leaves_the_users_own_folder_alone(cfg, clone, monkeypatch):
    cfg.set_local_path(clone)
    monkeypatch.setattr(remote, "_git", lambda *_, **__: pytest.fail("ran git"))
    assert new_commits_on(cfg) is None


@pytest.mark.skipif(sys.platform == "win32", reason="uses a shell script as the transport")
def test_a_remote_that_hangs_is_given_up_on(cfg, clone, tmp_path, monkeypatch):
    ssh = tmp_path / "ssh"
    ssh.write_text("#!/bin/sh\nsleep 30\n")
    ssh.chmod(0o755)
    monkeypatch.setenv("GIT_SSH", str(ssh))
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    monkeypatch.setattr(remote, "_STATUS_TIMEOUT", 0.5)
    git(clone, "remote", "set-url", "origin", "ssh://example.invalid/repo")
    started = time.monotonic()
    assert status_of(cfg).state is RemoteState.UNREACHABLE
    assert time.monotonic() - started < 5
