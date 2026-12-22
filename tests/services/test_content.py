import pytest
from git_repo import commit_all, git, init_repo

from charlie.core import config as config_module
from charlie.core.config import Config
from charlie.services.content import ContentError, refresh, use_git


@pytest.fixture()
def origin(tmp_path):
    path = tmp_path / "origin"
    path.mkdir()
    write(path, "incidentfield-Description.json", "shortText")
    init_repo(path)
    return path


@pytest.fixture()
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "_CONFIG_FILE", tmp_path / "config" / "config.json")
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", tmp_path / "data" / "repo")
    return Config()


def write(folder, name, kind):
    (folder / name).write_text(f'{{"id": "incident_x", "cliName": "x", "name": "X", "type": "{kind}"}}')


def field_type(cfg):
    return (cfg.managed_path / "incidentfield-Description.json").read_text()


@pytest.mark.parametrize("update", [lambda cfg, url: use_git(cfg, url), lambda cfg, url: refresh(cfg, pull=True)])
def test_changed_files_in_the_managed_clone_do_not_block_an_update(cfg, origin, capsys, update):
    use_git(cfg, str(origin))
    write(cfg.managed_path, "incidentfield-Description.json", "edited")
    write(origin, "incidentfield-Description.json", "longText")
    commit_all(origin, "change")

    update(cfg, str(origin))

    assert "longText" in field_type(cfg)
    message = capsys.readouterr().err
    assert "Discarded local changes to 1 file in" in message
    assert "incidentfield-Description.json" in message


def test_an_ordinary_update_says_nothing(cfg, origin, capfd):
    use_git(cfg, str(origin))
    write(origin, "incidentfield-Description.json", "longText")
    commit_all(origin, "change")
    refresh(cfg, pull=True)
    assert "longText" in field_type(cfg)
    assert "Discarded" not in capfd.readouterr().err


def test_rewritten_remote_history(cfg, origin):
    use_git(cfg, str(origin))
    write(origin, "incidentfield-Description.json", "longText")
    git(origin, "commit", "-qa", "--amend", "-m", "rewritten")
    refresh(cfg, pull=True)
    assert "longText" in field_type(cfg)


def test_renamed_remote_branch(cfg, origin):
    use_git(cfg, str(origin))
    git(origin, "branch", "-m", "main", "trunk")
    write(origin, "incidentfield-Description.json", "longText")
    commit_all(origin, "change")
    refresh(cfg, pull=True)
    assert "longText" in field_type(cfg)


def test_an_unreachable_remote_keeps_the_clone(cfg, origin):
    use_git(cfg, str(origin))
    origin.rename(origin.with_name("moved"))
    with pytest.raises(ContentError, match="could not fetch"):
        refresh(cfg, pull=True)
    assert "shortText" in field_type(cfg)


def test_a_folder_of_the_user_is_never_reset(cfg, origin, tmp_path):
    mine = tmp_path / "mine"
    git(tmp_path, "clone", "-q", str(origin), str(mine))
    cfg.set_local_path(mine)
    write(mine, "incidentfield-Description.json", "my edit")
    write(origin, "incidentfield-Description.json", "longText")
    commit_all(origin, "change")
    with pytest.raises(ContentError, match="could not pull"):
        refresh(cfg, pull=True)
    assert "my edit" in (mine / "incidentfield-Description.json").read_text()


def test_names_that_differ_only_in_case(cfg, origin, tmp_path, capsys):
    (tmp_path / "probe").touch()
    disk_ignores_case = (tmp_path / "PROBE").exists()
    # Added through git's index, so that the repo holds both even if this disk cannot.
    blob = git(origin, "hash-object", "-w", "incidentfield-Description.json").strip()
    for name in ("incidentfield-Description.json", "incidentfield-description.json"):
        git(origin, "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")
    git(origin, "commit", "-q", "-m", "both")

    use_git(cfg, str(origin))

    message = "differ only in upper and lower case"
    assert (message in capsys.readouterr().err) is disk_ignores_case
    refresh(cfg, pull=True)
    output = capsys.readouterr().err
    assert (message in output) is disk_ignores_case
    assert "Discarded" not in output
