import json

import pytest

from charlie.core.models import ComponentType
from charlie.graph.builder import EmptyContentError, build_index
from charlie.graph.loader import fingerprint
from charlie.graph.store import Target, direct_dependents, read_meta, walk


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


@pytest.fixture()
def platform_index(content_repo, tmp_path):
    pack = content_repo / "Phishing"
    _write(pack / "Jobs" / "job-a.json", {"id": "J", "name": "Nightly", "playbookId": "enrich-id", "type": "Phishing"})
    _write(
        pack / "IndicatorTypes" / "reputation-url.json",
        {"id": "urlRep", "details": "URL", "reputationCommand": "url", "formatScript": "ParseEmailFiles"},
    )
    _write(
        pack / "PreProcessRules" / "rule.json",
        {
            "id": "R",
            "name": "Drop",
            "scriptName": "ParseEmailFiles",
            "newEventFilters": [[{"left": {"value": {"simple": "emailsubject"}, "isContext": True}}]],
        },
    )
    _write(pack / "Widgets" / "widget-w.json", {
        "id": "W", "name": "Subjects", "dataType": "incidents",
        "query": 'type:Phishing and emailsubject:"x" and nosuchfield:1', "params": {"groupBy": ["emailfrom"]},
    })  # fmt: skip
    _write(
        pack / "Dashboards" / "dashboard-d.json",
        {"id": "D", "name": "Board", "layout": [
            {"widget": {"id": "W", "dataType": "scripts", "query": "ParseEmailFiles"}}
        ]},
    )  # fmt: skip
    _write(pack / "Triggers" / "t.json", {"trigger_id": "T", "trigger_name": "Go", "playbook_id": "enrich-id"})
    _write(pack / "LayoutRules" / "l.json", {"rule_id": "L", "rule_name": "Rule", "layout_id": "Phishing Layout"})
    db_path = tmp_path / "index.db"
    return db_path, build_index(content_repo, db_path)


def _sources(db_path, key):
    component_type, _, identity = key.partition(":")
    return {
        (d.source_key, d.relation.value)
        for d in direct_dependents(db_path, Target(identity, ComponentType(component_type), key))
    }


def test_platform_components_link_to_what_they_use(platform_index):
    db_path, stats = platform_index
    assert stats.dangling == 0
    assert {("job:J", "runs_playbook"), ("trigger:T", "runs_playbook")} <= _sources(db_path, "playbook:enrich-id")
    assert {
        ("indicatortype:urlRep", "runs_script"),
        ("preprocessrule:R", "runs_script"),
        ("dashboard:D", "runs_script"),
    } <= _sources(db_path, "automation:ParseEmailFiles")
    assert {("preprocessrule:R", "reads_field"), ("widget:W", "queries_field")} <= _sources(
        db_path, "field:incident_emailsubject"
    )
    assert ("layoutrule:L", "uses_layout") in _sources(db_path, "layout:Phishing Layout")
    assert ("dashboard:D", "uses_widget") in _sources(db_path, "widget:W")
    assert {("widget:W", "queries_type"), ("job:J", "creates_type")} <= _sources(db_path, "incidenttype:Phishing")


def test_mapped_field_does_not_reach_playbooks_through_the_integration(content_index):
    db_path, _ = content_index
    start = Target("x", ComponentType.MAPPER, "mapper:Gmail-mapper")
    assert [r.target.key for r in walk(db_path, start)] == ["integration:Gmail"]


def test_playbook_does_not_use_the_mapper_of_an_integration_it_calls(content_index):
    db_path, _ = content_index
    start = Target("x", ComponentType.PLAYBOOK, "playbook:enrich-id")
    keys = {r.target.key for r in walk(db_path, start, upstream=False)}
    assert "integration:Gmail" in keys
    assert "mapper:Gmail-mapper" not in keys


def test_empty_folder_leaves_the_existing_index_alone(content_index, tmp_path):
    db_path, _ = content_index
    before = db_path.read_bytes()
    (tmp_path / "empty").mkdir()
    with pytest.raises(EmptyContentError):
        build_index(tmp_path / "empty", db_path)
    assert db_path.read_bytes() == before


def test_unreadable_files_are_reported(content_repo, tmp_path):
    broken = content_repo / "Phishing" / "Playbooks" / "broken.yml"
    broken.write_text("a: [")
    stats = build_index(content_repo, tmp_path / "index.db")
    assert stats.unreadable == (broken,)


def test_fingerprint_changes_with_content(content_repo, tmp_path):
    db_path = tmp_path / "index.db"
    build_index(content_repo, db_path)
    assert read_meta(db_path)["fingerprint"] == fingerprint(content_repo)
    (content_repo / "Phishing" / "Playbooks" / "new.yml").write_text("id: new")
    assert read_meta(db_path)["fingerprint"] != fingerprint(content_repo)


def test_parallel_build_matches_serial(content_repo, tmp_path, monkeypatch):
    serial = build_index(content_repo, tmp_path / "a.db")
    monkeypatch.setattr("charlie.graph.builder._PARALLEL_THRESHOLD", 1)
    parallel = build_index(content_repo, tmp_path / "b.db")
    assert (parallel.nodes, parallel.edges) == (serial.nodes, serial.edges)


def test_ui_built_integration_is_shown_by_its_display_name(content_repo, tmp_path):
    uuid = "6437c006-1d86-4cdc-89d5-23305f207e3a"
    path = content_repo / "Up" / "Integrations" / "Up" / "Up.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"commonfields: {{id: {uuid}}}\nname: {uuid}\ndisplay: PhishUp\nscript: {{commands: [{{name: scan}}]}}\n"
    )
    db_path = tmp_path / "index.db"
    build_index(content_repo, db_path)
    links = direct_dependents(db_path, Target("PhishUp", ComponentType.INTEGRATION, f"integration:{uuid}"))
    assert [d.source_name for d in links] == ["scan"]
