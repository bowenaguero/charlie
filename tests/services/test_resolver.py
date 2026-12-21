from charlie.core.models import ComponentType
from charlie.services.resolver import resolve


def _keys(targets):
    return [t.key for t in targets]


def test_exact_display_name(content_index):
    db_path, _ = content_index
    assert _keys(resolve(db_path, "Email Subject").matches) == ["field:incident_emailsubject"]


def test_cli_name_case_insensitive(content_index):
    db_path, _ = content_index
    assert _keys(resolve(db_path, "EMAILSUBJECT").matches) == ["field:incident_emailsubject"]


def test_playbook_by_id_or_name(content_index):
    db_path, _ = content_index
    assert _keys(resolve(db_path, "phishing - generic").matches) == ["playbook:phishing-generic-id"]
    assert _keys(resolve(db_path, "phishing-generic-id").matches) == ["playbook:phishing-generic-id"]


def test_bare_command_is_ambiguous_across_integrations(content_index):
    db_path, _ = content_index
    assert sorted(_keys(resolve(db_path, "send-mail").matches)) == [
        "integration-command:EWS v2/send-mail",
        "integration-command:Gmail/send-mail",
    ]


def test_brand_qualified_command(content_index):
    db_path, _ = content_index
    assert _keys(resolve(db_path, "gmail|||send-mail").matches) == ["integration-command:Gmail/send-mail"]
    assert _keys(resolve(db_path, "Gmail Display|||send-mail").matches) == ["integration-command:Gmail/send-mail"]


def test_name_shared_across_types_needs_type(content_index):
    db_path, _ = content_index
    assert len(resolve(db_path, "Phishing").matches) == 1
    assert _keys(resolve(db_path, "Gmail").matches) == ["integration:Gmail"]
    assert _keys(resolve(db_path, "Phishing", ComponentType.INCIDENT_TYPE).matches) == ["incidenttype:Phishing"]


def test_builtin_reference_is_findable(content_index):
    db_path, _ = content_index
    match = resolve(db_path, "Builtin|||setIncident").matches
    assert [(m.name, m.key) for m in match] == [("Builtin|||setIncident", None)]


def test_typo_gets_suggestions(content_index):
    db_path, _ = content_index
    resolution = resolve(db_path, "ParseEmailFile")
    assert resolution.matches == []
    assert "automation:ParseEmailFiles" in _keys(resolution.suggestions)
