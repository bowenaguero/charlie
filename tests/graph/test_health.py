from content_fixture import _write

from charlie.core.models import ComponentType
from charlie.graph.builder import build_index
from charlie.graph.health import check_health, missing_refs, unreferenced

BROKEN_PLAYBOOK = """\
id: broken-id
name: Broken Playbook
tasks:
  '1':
    id: '1'
    type: regular
    task:
      name: Run a script that was deleted
      script: DeletedScript
      iscommand: false
      brand: ''
  '2':
    id: '2'
    type: regular
    task:
      name: Run a built-in
      script: getFilePath
      iscommand: false
      brand: ''
"""


def _with_broken_playbook(content_repo, tmp_path):
    _write(content_repo / "Triage" / "Playbooks" / "playbook-Broken.yml", BROKEN_PLAYBOOK)
    db_path = tmp_path / "broken.db"
    build_index(content_repo, db_path)
    return db_path


def test_clean_repo_has_no_missing_references(content_index):
    db_path, _ = content_index
    assert missing_refs(db_path) == []


def test_missing_reference_lists_who_points_at_it(content_repo, tmp_path):
    db_path = _with_broken_playbook(content_repo, tmp_path)
    missing = missing_refs(db_path)
    assert [(m.name, m.type) for m in missing] == [("DeletedScript", ComponentType.AUTOMATION)]
    assert [r.source.name for r in missing[0].referrers] == ["Broken Playbook"]


def test_field_associations_to_unknown_types_are_not_missing(content_repo, tmp_path):
    _write(
        content_repo / "Phishing" / "IncidentFields" / "incidentfield-Extra.json",
        {"id": "incident_extra", "name": "Extra", "cliName": "extra", "associatedTypes": ["Type From Elsewhere"]},
    )
    db_path = tmp_path / "assoc.db"
    build_index(content_repo, db_path)
    assert missing_refs(db_path) == []


def test_unreferenced_finds_components_nothing_calls(content_repo, tmp_path):
    _write(
        content_repo / "Phishing" / "Scripts" / "Orphan" / "Orphan.yml",
        "commonfields:\n  id: Orphan\nname: Orphan\ntype: python\nscript: ''\n",
    )
    db_path = tmp_path / "orphan.db"
    build_index(content_repo, db_path)
    names = {u.target.name for u in unreferenced(db_path)}
    assert "Orphan" in names
    assert "Phishing - Generic" not in names
    assert "ParseEmailFiles" not in names
    assert "SendNotification" not in names


def test_pack_filter_limits_both_sections(content_repo, tmp_path):
    db_path = _with_broken_playbook(content_repo, tmp_path)
    assert check_health(db_path, ["phishing"]).missing == []
    triage = check_health(db_path, ["Triage"])
    assert [m.name for m in triage.missing] == ["DeletedScript"]
    assert {u.target.name for u in triage.unreferenced} == {"Broken Playbook"}
