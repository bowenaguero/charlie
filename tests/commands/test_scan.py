import pytest
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core import config as config_module
from charlie.graph.builder import build_index

runner = CliRunner()


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, content_repo, monkeypatch):
    monkeypatch.setattr(config_module, "_CONFIG_FILE", tmp_path / "config" / "config.json")
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", content_repo)
    monkeypatch.setattr("charlie.charlie.UpdateChecker.notify_if_update_available", lambda self: None)
    build_index(content_repo, content_repo.parent / "index.db")


def test_scan_resolves_cli_name_case_insensitively():
    result = runner.invoke(app, ["scan", "--target", "EmailSubject"])
    assert result.exit_code == 0, result.output
    assert "Phishing - Generic" in result.output
    assert "Phishing Layout" in result.output
    assert "Gmail - Incoming Mapper" in result.output


def test_scan_bare_command_lists_qualified_choices():
    result = runner.invoke(app, ["scan", "--target", "send-mail"])
    assert result.exit_code == 1
    assert '--target "Gmail|||send-mail" --type integration-command' in result.output
    assert '--target "EWS v2|||send-mail" --type integration-command' in result.output


def test_scan_integration_returns_dependents():
    result = runner.invoke(app, ["scan", "--target", "Gmail"])
    assert result.exit_code == 0, result.output
    assert "uses_integration" in result.output


def test_scan_unknown_name_suggests_alternatives():
    result = runner.invoke(app, ["scan", "--target", "ParseEmailFile"])
    assert result.exit_code == 1
    assert "Did you mean" in result.output
    assert "ParseEmailFiles" in result.output


def test_scan_rejects_unknown_output_format():
    result = runner.invoke(app, ["scan", "--target", "Gmail", "--output", "pdf"])
    assert result.exit_code == 2


def test_scan_reports_stale_index(content_repo):
    db_path = content_repo.parent / "index.db"
    db_path.unlink()
    db_path.write_bytes(b"")
    result = runner.invoke(app, ["scan", "--target", "Gmail"])
    assert result.exit_code == 1
    assert "charlie reindex" in result.output
