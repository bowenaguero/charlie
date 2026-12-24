import pytest

from charlie.core import config as config_module
from charlie.graph.builder import build_index


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, content_repo, monkeypatch):
    monkeypatch.setattr(config_module, "_CONFIG_FILE", tmp_path / "config" / "config.json")
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", content_repo)
    monkeypatch.setattr("charlie.charlie.UpdateChecker.notify_if_update_available", lambda self: None)
    monkeypatch.setattr(config_module, "_environment_override", None)
    build_index(content_repo, content_repo.parent / "index.db")
