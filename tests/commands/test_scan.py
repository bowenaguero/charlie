import sqlite3

import pytest
from typer.testing import CliRunner

from charlie.charlie import app
from charlie.core import config as config_module
from charlie.services.db import init_db

runner = CliRunner()


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    repo = tmp_path / "data" / "repo"
    repo.mkdir(parents=True)
    monkeypatch.setattr(config_module, "_CONFIG_FILE", tmp_path / "config" / "config.json")
    monkeypatch.setattr(config_module, "_REPO_CLONE_PATH", repo)
    monkeypatch.setattr("charlie.charlie.UpdateChecker.notify_if_update_available", lambda self: None)

    db = repo.parent / "index.db"
    init_db(db)
    conn = sqlite3.connect(db)
    conn.executemany(
        "INSERT INTO components (name, type, file_path) VALUES (?, ?, '/repo/x.yml')",
        [("Phishing", "playbook"), ("Phishing", "incidenttype"), ("Parent", "playbook")],
    )
    conn.execute(
        "INSERT INTO refs (source_id, target_name, target_type, line, match_kind, context)"
        " VALUES (3, 'SendEmail', 'automation', 4, 'yaml_structured', 'Notify')"
    )
    conn.commit()
    conn.close()


def test_scan_without_type_resolves_name_case_insensitively():
    result = runner.invoke(app, ["scan", "--target", "sendemail"])
    assert result.exit_code == 0, result.output
    assert "SendEmail" in result.output
    assert "Parent" in result.output


def test_scan_ambiguous_name_asks_for_type():
    result = runner.invoke(app, ["scan", "--target", "Phishing"])
    assert result.exit_code == 1
    assert "--type playbook" in result.output
    assert "--type incidenttype" in result.output


def test_scan_unknown_name_suggests_alternatives():
    result = runner.invoke(app, ["scan", "--target", "SendEmial"])
    assert result.exit_code == 1
    assert "Did you mean" in result.output
    assert "SendEmail" in result.output


def test_scan_rejects_unknown_output_format():
    result = runner.invoke(app, ["scan", "--target", "SendEmail", "--output", "pdf"])
    assert result.exit_code == 2
