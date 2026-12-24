import json

import pytest
from content_fixture import build_content_repo
from git_repo import commit_all, git, init_repo
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core import config as config_module
from charlie.core.config import Config

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, list(args), terminal_width=200)


def _ok(*args):
    result = _invoke(*args)
    assert result.exit_code == 0, result.output
    return result


def _names(*args):
    return {r["name"] for r in json.loads(_ok(*args, "--json").stdout)["results"]}


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", tmp_path / "data" / "repo")


@pytest.fixture()
def origin(tmp_path):
    """master has the script; develop also has a playbook that master lacks."""
    repo = tmp_path / "origin"
    build_content_repo(repo)
    init_repo(repo)
    git(repo, "branch", "-m", "master")
    git(repo, "checkout", "-q", "-b", "develop")
    _add_playbook(repo, "Only On Develop")
    git(repo, "tag", "v1")
    git(repo, "checkout", "-q", "master")
    return repo


def _add_playbook(repo, name):
    text = f"id: {name}\nname: {name}\ntasks:\n  '1':\n    id: '1'\n    type: regular\n    task:\n      name: t\n"
    (repo / "Packs" / "Phishing" / "Playbooks" / f"playbook-{name.replace(' ', '_')}.yml").write_text(text)
    commit_all(repo, name)


@pytest.fixture()
def url(origin):
    return f"file://{origin}"


@pytest.fixture()
def both(url):
    _ok("env", "add", "prod", url)
    _ok("env", "add", "dev", url, "--branch", "develop")


def test_each_environment_answers_from_its_own_branch(both):
    assert _names("--env", "dev", "search", "develop") == {"Only On Develop"}
    assert _names("--env", "prod", "search", "develop") == set()


def test_the_first_environment_becomes_current_and_later_ones_do_not(both):
    assert Config().environment == "prod"
    assert _names("search", "develop") == set()


def test_use_switches_every_command(both):
    _ok("env", "use", "dev")
    assert _names("search", "develop") == {"Only On Develop"}


def test_use_says_when_the_variable_still_wins(both, monkeypatch):
    monkeypatch.setenv("CHARLIE_ENV", "prod")
    assert "CHARLIE_ENV" in _ok("env", "use", "dev").stderr
    assert _names("search", "develop") == set()


def test_variable_chooses_an_environment(both, monkeypatch):
    monkeypatch.setenv("CHARLIE_ENV", "dev")
    assert _names("search", "develop") == {"Only On Develop"}


def test_typed_root_beats_exported_environment(both, content_repo, monkeypatch):
    monkeypatch.setenv("CHARLIE_ENV", "dev")
    assert _names("--root", str(content_repo), "search", "develop") == set()


def test_typed_environment_beats_exported_root(both, content_repo, monkeypatch):
    monkeypatch.setenv("CHARLIE_ROOT", str(content_repo))
    assert _names("--env", "dev", "search", "develop") == {"Only On Develop"}


def test_root_and_environment_together_are_refused(both, content_repo):
    assert _invoke("--env", "dev", "--root", str(content_repo), "search", "x").exit_code == 2


def test_unknown_environment_lists_the_known_ones(both):
    result = _invoke("--env", "staging", "search", "x")
    assert result.exit_code == 2
    assert "dev, prod" in result.stderr


def test_list_marks_the_current_one_and_hides_credentials(both):
    data = Config().load()
    data["environments"]["prod"]["repo_url"] = "https://me:secret@example.com/content.git"
    Config().save(data)
    lines = _ok("env", "list").stdout.splitlines()
    assert lines[0].startswith("  dev") and "(develop)" in lines[0]
    assert lines[1].startswith("* prod") and "https://example.com/content.git" in lines[1]


@pytest.mark.parametrize("branch", ["missing", "v1"])
def test_a_failed_add_leaves_nothing_behind(url, branch):
    assert _invoke("env", "add", "dev", url, "--branch", branch).exit_code == 1
    assert Config().environments == []
    assert not Config("dev").storage_dir.exists()


@pytest.mark.parametrize("name", ["../up", "", "a b", "-x", "PROD", "default"])
def test_unusable_names(both, url, name):
    assert _invoke("env", "add", "--", name, url).exit_code == 1
    assert Config().environments == ["dev", "prod"]
    assert _names("--env", "prod", "search", "ParseEmailFiles") == {"ParseEmailFiles"}


def test_removing_a_folder_environment_keeps_the_folder(content_repo):
    _ok("env", "add", "mine", str(content_repo))
    _ok("env", "remove", "mine")
    assert content_repo.is_dir()
    assert Config().environments == []


def test_removing_a_clone_deletes_it(both):
    storage = Config("dev").storage_dir
    assert storage.is_dir()
    _ok("env", "remove", "dev")
    assert not storage.exists()
    assert Config("prod").storage_dir.is_dir()


def test_pull_updates_only_the_chosen_environment(both, origin):
    git(origin, "checkout", "-q", "develop")
    _add_playbook(origin, "Later")
    _ok("--env", "dev", "index", "--pull")
    assert _names("--env", "dev", "search", "later") == {"Later"}
    assert Config().current_environment == "prod"


def test_all_refreshes_the_rest_when_one_fails(both, origin):
    git(origin, "checkout", "-q", "master")
    _add_playbook(origin, "Later")
    git(origin, "branch", "-D", "develop")
    result = _invoke("index", "--all", "--pull")
    assert result.exit_code == 1
    assert "'develop' no longer exists" in result.stderr
    assert "could not refresh dev" in result.stderr
    assert _names("--env", "prod", "search", "later") == {"Later"}


def test_all_does_not_pull_a_plain_folder(content_repo):
    _ok("env", "add", "mine", str(content_repo))
    _ok("index", "--all", "--pull")


def test_a_deleted_clone_can_be_fetched_again(both):
    import shutil

    shutil.rmtree(Config("dev").storage_dir)
    result = _invoke("--env", "dev", "index")
    assert result.exit_code == 1
    assert "charlie --env dev index --pull" in result.stderr
    _ok("--env", "dev", "index", "--pull")
    assert _names("--env", "dev", "search", "develop") == {"Only On Develop"}


def test_a_new_source_never_overwrites_a_named_environment(both, content_repo):
    before = Config().load()["environments"]
    _ok("index", str(content_repo))
    assert Config().load()["environments"] == before
    assert Config().environment == "default"
    assert _invoke("--env", "prod", "index", str(content_repo)).exit_code == 2
    assert _invoke("--env", "prod", "setup", str(content_repo)).exit_code == 2


def test_an_existing_setup_is_the_default_environment(content_repo, url):
    Config().set_local_path(content_repo)
    _ok("index")
    _ok("env", "add", "dev", url, "--branch", "develop")
    assert Config().environments == ["default", "dev"]
    assert Config().environment == "default"
    assert _names("search", "develop") == set()


def test_diff_can_compare_with_another_branch(both):
    assert "Only On Develop" in _ok("--env", "dev", "diff", "origin/master", "HEAD").output


def test_status_names_the_environment_and_its_branch(both):
    output = _ok("--env", "dev", "status").output
    assert "dev" in output.splitlines()[0]
    assert "origin/develop" in output


def test_a_live_server_is_refused_for_now():
    result = _invoke("env", "add", "live", "xsoar")
    assert result.exit_code == 1
    assert "charlie setup xsoar" in result.stderr
