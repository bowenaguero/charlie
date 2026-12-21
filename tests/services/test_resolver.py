import sqlite3
from pathlib import Path

import pytest

from charlie.core.models import ComponentType
from charlie.services.db import init_db, list_known_names
from charlie.services.resolver import resolve


@pytest.fixture()
def db_path(tmp_path):
    p = tmp_path / "test.db"
    init_db(p)
    conn = sqlite3.connect(p)
    conn.executemany(
        "INSERT INTO components (name, type, file_path) VALUES (?, ?, '/repo/x.yml')",
        [
            ("Phishing", "playbook"),
            ("Phishing", "incidenttype"),
            ("SendEmail", "automation"),
            ("Email Subject", "field"),
        ],
    )
    conn.execute(
        "INSERT INTO refs (source_id, target_name, target_type, line, match_kind)"
        " VALUES (1, 'emailsubject', 'field', 0, 'yaml_structured')"
    )
    conn.commit()
    conn.close()
    return p


def test_known_names_include_referenced_targets(db_path: Path):
    names = list_known_names(db_path, ComponentType.FIELD)
    assert names == [("Email Subject", ComponentType.FIELD), ("emailsubject", ComponentType.FIELD)]


def test_exact_match(db_path: Path):
    assert resolve(db_path, "SendEmail").matches == [("SendEmail", ComponentType.AUTOMATION)]


def test_case_insensitive_match(db_path: Path):
    assert resolve(db_path, "sendemail").matches == [("SendEmail", ComponentType.AUTOMATION)]


def test_referenced_cli_name_resolves(db_path: Path):
    assert resolve(db_path, "EmailSubject").matches == [("emailsubject", ComponentType.FIELD)]


def test_ambiguous_name_returns_all_types(db_path: Path):
    matches = resolve(db_path, "Phishing").matches
    assert set(matches) == {("Phishing", ComponentType.PLAYBOOK), ("Phishing", ComponentType.INCIDENT_TYPE)}


def test_type_narrows_ambiguous_name(db_path: Path):
    assert resolve(db_path, "Phishing", ComponentType.PLAYBOOK).matches == [("Phishing", ComponentType.PLAYBOOK)]


def test_unknown_name_offers_suggestions(db_path: Path):
    resolution = resolve(db_path, "SendEmial")
    assert resolution.matches == []
    assert ("SendEmail", ComponentType.AUTOMATION) in resolution.suggestions


def test_substring_suggestions(db_path: Path):
    suggestions = resolve(db_path, "subject").suggestions
    assert ("emailsubject", ComponentType.FIELD) in suggestions
