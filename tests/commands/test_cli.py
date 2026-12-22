import json
import subprocess
import time
from pathlib import Path

import pytest
from content_fixture import build_content_repo
from git_repo import commit_all
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.commands.options import complete_name, complete_type
from charlie.core import config as config_module
from charlie.core.config import Config
from charlie.services.remote import RemoteState, RemoteStatus

runner = CliRunner()


def _invoke(*args):
    return runner.invoke(app, list(args), terminal_width=200)


@pytest.fixture()
def no_index(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", tmp_path / "fresh" / "repo")


@pytest.fixture()
def git_origin(tmp_path):
    origin = tmp_path / "origin"
    build_content_repo(origin / "Packs")
    git = ["git", "-C", str(origin), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q"], check=True)  # noqa: S603
    subprocess.run([*git, "add", "."], check=True)  # noqa: S603
    subprocess.run([*git, "commit", "-qm", "x"], check=True)  # noqa: S603
    return f"file://{origin}"


def test_first_run_explains_how_to_start(no_index):
    result = _invoke()
    assert result.exit_code == 0
    assert "charlie index PATH" in result.output
    assert "charlie setup" in result.output


def test_no_arguments_shows_help_once_indexed():
    result = _invoke()
    assert result.exit_code == 0
    assert "Usage:" in result.output


@pytest.mark.parametrize("args", [("impact", "x"), ("search",), ("pack", "x"), ("status",)])
def test_every_query_explains_a_missing_index(no_index, args):
    result = _invoke(*args)
    assert result.exit_code == 1
    assert "nothing is indexed yet" in result.stderr


def test_errors_go_to_stderr_only():
    result = _invoke("impact", "ParseEmailFile")
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "ParseEmailFiles" in result.stderr


def test_brackets_in_a_name_are_printed_as_typed():
    assert "foo[bar]" in _invoke("impact", "foo[bar]").stderr


def test_name_is_required_when_not_interactive():
    result = _invoke("impact")
    assert result.exit_code == 1
    assert "needs a component name" in result.stderr


@pytest.mark.parametrize("spelling", ["script", "automation", "Scripts"])
def test_type_accepts_everyday_names(spelling):
    assert _invoke("show", "ParseEmailFiles", "--type", spelling).exit_code == 0


def test_type_filters_results():
    rows = [line.split("\t")[1] for line in _invoke("search", "email", "--type", "field").stdout.splitlines()]
    assert set(rows) == {"field"}


def test_type_settles_an_ambiguous_name():
    assert _invoke("show", "Phishing Layout", "--type", "field").exit_code == 1
    assert json.loads(_invoke("show", "Phishing", "--type", "incident-type", "--json").stdout)["type"] == "incidenttype"


def test_unknown_type_lists_the_choices():
    result = _invoke("show", "x", "--type", "banana")
    assert result.exit_code == 2
    assert "incident-type" in result.stderr


def test_piped_output_keeps_each_component_on_one_line():
    lines = _invoke("impact", "Gmail|||url").stdout.splitlines()
    assert any("Phishing - Generic (playbook)" in line and "runs playbook" in line for line in lines)


def test_generic_command_is_one_line():
    result = _invoke("uses", "Phishing - Generic")
    assert "send-mail (from any of 2 integrations)" in result.stdout


def test_show_locations():
    assert "inputs.Reporter" in _invoke("show", "emailfrom", "--locations").stdout


def test_search_matches_all_words_and_filters():
    rows = [line.split("\t") for line in _invoke("search", "email subject").stdout.splitlines()]
    assert rows == [["Email Subject", "field", "Phishing"]]
    packs = {line.split("\t")[2] for line in _invoke("search", "--pack", "gmail").stdout.splitlines()}
    assert packs == {"Gmail"}
    assert _invoke("search", "zzz").exit_code == 1


def test_pack_dependencies():
    out = _invoke("pack", "phishing").stdout
    assert "Phishing needs" in out
    assert "Gmail" in out
    assert "Did you mean: Phishing" in _invoke("pack", "Phishin").stderr


def test_status(content_repo):
    out = _invoke("status").stdout
    assert str(content_repo) in out
    assert "up to date" in out
    (content_repo / "Phishing" / "Playbooks" / "new.yml").write_text("id: new")
    assert "changed since" in _invoke("status").stdout


@pytest.mark.parametrize(
    ("remote", "expected"),
    [
        (RemoteStatus(RemoteState.CURRENT, "origin/main"), "up to date with origin/main"),
        (RemoteStatus(RemoteState.BEHIND, "origin/main", 1), "1 commit behind origin/main; run charlie index --pull"),
        (RemoteStatus(RemoteState.BEHIND, "origin/main"), "origin/main has new commits; run charlie index --pull"),
        (RemoteStatus(RemoteState.UNREACHABLE, "origin/main"), "could not check origin/main"),
        (RemoteStatus(RemoteState.BRANCH_GONE, "origin/main"), "origin/main no longer exists"),
        (RemoteStatus(RemoteState.UNTRACKED), "does not track"),
    ],
)
def test_status_describes_the_remote(monkeypatch, remote, expected):
    monkeypatch.setattr("charlie.commands.status.check_remote", lambda cfg: remote)
    assert expected in _invoke("status").stdout


def test_status_suggests_plain_git_for_a_folder_of_your_own(monkeypatch, content_repo):
    Config().set_local_path(content_repo)
    monkeypatch.setattr(
        "charlie.commands.status.check_remote", lambda cfg: RemoteStatus(RemoteState.BEHIND, "origin/main")
    )
    assert "run git pull" in _invoke("status").stdout


def test_status_shows_the_age_of_an_xsoar_download():
    Config().set_content_source("xsoar")
    assert "Remote" not in _invoke("status").stdout
    Config().set_downloaded_at(time.time() - 3 * 86_400)
    assert "downloaded 3 days ago" in _invoke("status").stdout


def test_setup_from_git_then_status_and_pull(no_index, git_origin):
    assert _invoke("setup", git_origin).exit_code == 0
    origin = Path(git_origin.removeprefix("file://"))
    (origin / "Packs" / "new.yml").write_text("id: new")
    commit_all(origin, "new")
    assert "1 commit behind" in _invoke("status").stdout
    assert _invoke("index", "--pull").exit_code == 0
    assert "up to date with origin/" in _invoke("status").stdout


def test_notice_is_for_terminals_and_content_commands(monkeypatch):
    monkeypatch.setattr("charlie.charlie.new_commits_on", lambda cfg: "origin/main")
    assert "new commits" not in _invoke("search").stderr
    monkeypatch.setattr("charlie.charlie._is_terminal", lambda: True)
    assert "origin/main has new commits" in _invoke("search").stderr
    assert "new commits. Run" not in _invoke("status").stderr


def test_status_hides_credentials_in_the_repo_url():
    Config().set_repo_url("https://me:secret@example.com/content.git")
    Config().set_content_source("git")
    out = _invoke("status").stdout
    assert "https://example.com/content.git" in out
    assert "secret" not in out


def test_indexing_an_empty_folder_changes_nothing(tmp_path):
    (tmp_path / "empty").mkdir()
    before = Config().load()
    result = _invoke("index", str(tmp_path / "empty"))
    assert result.exit_code == 1
    assert "no XSOAR content found" in result.stderr
    assert Config().load() == before
    assert _invoke("show", "Enrich Indicators").exit_code == 0


def test_index_without_a_path_refreshes_the_current_folder(content_repo):
    _invoke("index", str(content_repo))
    source = content_repo / "Phishing" / "Playbooks" / "playbook-Enrich_Indicators.yml"
    source.write_text(source.read_text().replace("Enrich Indicators", "Enrich Everything"))
    assert _invoke("index").exit_code == 0
    assert _invoke("show", "Enrich Everything").exit_code == 0


def test_unreadable_files_are_named(content_repo):
    (content_repo / "Phishing" / "Playbooks" / "broken.yml").write_text("a: [")
    assert "Phishing/Playbooks/broken.yml" in _invoke("index", str(content_repo)).stderr


def test_setup_from_git_then_pull(no_index, git_origin):
    result = _invoke("setup", git_origin)
    assert result.exit_code == 0, result.output
    assert Config().get_content_source() == "git"
    assert _invoke("show", "Enrich Indicators").exit_code == 0
    assert _invoke("index", "--pull").exit_code == 0


def test_failed_clone_keeps_the_previous_setup(no_index, git_origin, tmp_path):
    _invoke("setup", git_origin)
    result = _invoke("setup", f"file://{tmp_path / 'missing'}")
    assert result.exit_code == 1
    assert Config().get_repo_url() == git_origin
    assert _invoke("index", "--pull").exit_code == 0


def test_switching_from_git_to_xsoar_and_back(no_index, git_origin, monkeypatch):
    _invoke("setup", git_origin)

    def download(root, insecure=False):
        build_content_repo(root / "Packs")

    monkeypatch.setattr("charlie.services.content.download_xsoar_content", download)
    assert _invoke("setup", "xsoar").exit_code == 0
    assert Config().get_content_source() == "xsoar"
    assert _invoke("setup", git_origin).exit_code == 0


def test_setup_rejects_something_that_is_not_a_source():
    assert "not a folder or a git URL" in _invoke("setup", "nope").stderr


def test_completion():
    assert complete_type("inc") == ["incident-type"]
    assert complete_name("enrich") == ["Enrich Indicators"]


def test_bash_completion_quotes_names_with_spaces(monkeypatch):
    monkeypatch.setenv("_CHARLIE_COMPLETE", "complete_bash")
    assert complete_name("enrich") == ["'Enrich Indicators'"]


def test_completion_without_an_index_is_quiet(no_index):
    assert complete_name("e") == []


def test_reindex_still_works(content_repo):
    _invoke("index", str(content_repo))
    assert _invoke("reindex").exit_code == 0


def test_json_is_parseable_when_piped():
    assert json.loads(_invoke("show", "emailsubject", "--json").stdout)["type"] == "field"
