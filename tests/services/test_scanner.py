from pathlib import Path

import pytest

from charlie.core.models import ComponentType, MatchKind
from charlie.graph.builder import build_index
from charlie.graph.store import Target
from charlie.services.scanner import _source_name_from_path, _source_type_from_path, scan


def _scan(repo: Path, name: str, component_type: ComponentType, include_text: bool = False):
    db_path = repo.parent / f"{repo.name}.db"
    build_index(repo, db_path)
    return scan(repo, Target(name, component_type), db_path, include_text=include_text)


def test_structured_dependents_from_index(content_index, content_repo):
    db_path, _ = content_index
    target = Target("SendNotification", ComponentType.AUTOMATION, "automation:SendNotification")
    result = scan(content_repo, target, db_path)
    assert {r.source_name for r in result.refs} == {"Phishing - Generic", "ParseEmailFiles", "Phishing Layout"}
    assert all(r.match_kind == MatchKind.YAML_STRUCTURED for r in result.refs)


def test_text_matches_skip_files_with_structured_refs(content_index, content_repo):
    db_path, _ = content_index
    target = Target("SendNotification", ComponentType.AUTOMATION, "automation:SendNotification")
    result = scan(content_repo, target, db_path, include_text=True)
    structured_files = {r.location.file for r in result.refs if r.match_kind == MatchKind.YAML_STRUCTURED}
    text_files = {r.location.file for r in result.refs if r.match_kind == MatchKind.RIPGREP_TEXT}
    assert not structured_files & text_files


# --- source type detection ---


@pytest.mark.parametrize(
    "path,expected",
    [
        # nested / Packs-style (directory-based)
        (Path("/repo/Pack/Playbooks/playbook-Test.yml"), ComponentType.PLAYBOOK),
        (Path("/repo/Pack/Scripts/MyScript/MyScript.py"), ComponentType.AUTOMATION),
        (Path("/repo/Pack/Automations/MyAuto/MyAuto.yml"), ComponentType.AUTOMATION),
        (Path("/repo/Pack/Integrations/MyInt/MyInt.yml"), ComponentType.INTEGRATION),
        (Path("/repo/Pack/Layouts/layout-MyLayout.json"), ComponentType.LAYOUT),
        (Path("/repo/Pack/Lists/list-MyList.json"), ComponentType.LIST),
        (Path("/repo/Pack/Classifiers/classifier-Triage.json"), ComponentType.CLASSIFIER),
        (Path("/repo/Pack/IncidentTypes/incidenttype-Alert.json"), ComponentType.INCIDENT_TYPE),
        (Path("/repo/Pack/IncidentFields/incidentfield-Severity.json"), ComponentType.FIELD),
        (Path("/repo/Pack/IndicatorFields/indicatorfield-Tag.json"), ComponentType.FIELD),
        # flat repo (prefix-based)
        (Path("/repo/playbook-Something.yml"), ComponentType.PLAYBOOK),
        (Path("/repo/automation-Something.yml"), ComponentType.AUTOMATION),
        (Path("/repo/integration-Something.yml"), ComponentType.INTEGRATION),
        (Path("/repo/layout-MyLayout.json"), ComponentType.LAYOUT),
        (Path("/repo/list-MyList.json"), ComponentType.LIST),
        (Path("/repo/classifier-Triage.json"), ComponentType.CLASSIFIER),
        (Path("/repo/incidenttype-Alert.json"), ComponentType.INCIDENT_TYPE),
        (Path("/repo/incidentfield-Severity.json"), ComponentType.FIELD),
        (Path("/repo/indicatorfield-Tag.json"), ComponentType.FIELD),
        # fallback
        (Path("/repo/README.md"), ComponentType.PLAYBOOK),
    ],
)
def test_source_type_from_path(path, expected):
    assert _source_type_from_path(path) == expected


# --- source name extraction ---


@pytest.mark.parametrize(
    "path,expected",
    [
        # flat repo
        (Path("/repo/playbook-SomeName.yml"), "SomeName"),
        (Path("/repo/playbook_OtherName.yml"), "OtherName"),
        (Path("/repo/automation-MyScript.yml"), "MyScript"),
        (Path("/repo/integration-MyInteg.yml"), "MyInteg"),
        (Path("/repo/incidentfield-MyField.json"), "MyField"),
        (Path("/repo/layout-MyLayout.json"), "MyLayout"),
        (Path("/repo/list-MyList.json"), "MyList"),
        (Path("/repo/classifier-Triage.json"), "Triage"),
        (Path("/repo/incidenttype-Alert.json"), "Alert"),
        # nested / Packs-style
        (Path("/repo/Pack/Playbooks/playbook-SomeName.yml"), "SomeName"),
        (Path("/repo/Pack/Scripts/MyScript/MyScript.py"), "MyScript"),
    ],
)
def test_source_name_from_path(path, expected):
    assert _source_name_from_path(path) == expected


def test_source_name_prefers_yaml_name_field():
    path = Path("/repo/playbook-Irrelevant.yml")
    assert _source_name_from_path(path, {"name": "The Real Name"}) == "The Real Name"


# --- ripgrep source filtering ---


def test_ripgrep_hit_from_invalid_source_is_excluded(tmp_path):
    # A list file contains the target name in its own id/name fields — should be noise.
    (tmp_path / "list-agent-mail-rule-analyst.json").write_text(
        '{"id": "agent-mail-rule-analyst", "name": "agent-mail-rule-analyst"}'
    )
    result = _scan(tmp_path, "agent-mail-rule-analyst", ComponentType.LIST, include_text=True)
    # Only valid source for LIST is PLAYBOOK/AUTOMATION; hits from list files must be dropped.
    assert all(r.source_type != ComponentType.LIST for r in result.refs)


def test_ripgrep_hit_from_valid_source_is_included(tmp_path):
    # An incidenttype file references a layout by name — a valid relationship.
    (tmp_path / "incidenttype-Alert.json").write_text('{"layout": "My Layout", "name": "Alert"}')
    result = _scan(tmp_path, "My Layout", ComponentType.LAYOUT, include_text=True)
    assert any(r.source_type == ComponentType.INCIDENT_TYPE for r in result.refs)


def test_text_search_is_off_by_default(tmp_path):
    (tmp_path / "playbook-A.yml").write_text("id: A\nname: A\ndescription: mentions MyScript\ntasks: {}\n")
    assert _scan(tmp_path, "MyScript", ComponentType.AUTOMATION).refs == []
    assert len(_scan(tmp_path, "MyScript", ComponentType.AUTOMATION, include_text=True).refs) == 1


def test_text_search_treats_target_as_literal(tmp_path):
    # "|||" as a regex is an alternation with empty branches and would match every line.
    (tmp_path / "Playbooks").mkdir()
    (tmp_path / "Playbooks" / "playbook-A.yml").write_text("name: A\nunrelated: line\nscript: Gmail|||send-mail\n")
    result = _scan(tmp_path, "Gmail|||send-mail", ComponentType.INTEGRATION_COMMAND, include_text=True)
    assert [r.location.line for r in result.refs] == [3]
