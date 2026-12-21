import sqlite3

import pytest

from charlie.core.models import ComponentType
from charlie.graph.builder import build_index
from charlie.graph.model import Relation
from charlie.graph.store import (
    StaleIndexError,
    Target,
    check_schema,
    dangling_edges,
    direct_dependents,
    node_details,
    walk,
)


def _edges(db_path, source_key):
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT relation, target_ref, target_key, builtin FROM edges WHERE source_key = ?", (source_key,)
    ).fetchall()
    conn.close()
    return rows


def _target(key):
    component_type, _, identity = key.partition(":")
    return Target(identity, ComponentType(component_type), key)


def test_every_non_builtin_reference_resolves(content_index):
    db_path, stats = content_index
    assert stats.dangling == 0
    assert stats.resolution_rate == 1.0
    assert dangling_edges(db_path) == []


def test_test_playbooks_and_release_notes_are_skipped(content_index):
    db_path, _ = content_index
    conn = sqlite3.connect(db_path)
    names = {r[0] for r in conn.execute("SELECT name FROM nodes")}
    conn.close()
    assert "Phishing test" not in names


def test_duplicate_version_files_count_once(content_index):
    db_path, _ = content_index
    sources = [d.source_key for d in direct_dependents(db_path, _target("automation:ParseEmailFiles"))]
    assert sources == ["playbook:phishing-generic-id"]


def test_field_resolves_by_cli_name_display_name_and_layout_id(content_index):
    db_path, _ = content_index
    relations = {(d.source_key, d.relation) for d in direct_dependents(db_path, _target("field:incident_emailsubject"))}
    assert relations == {
        ("playbook:phishing-generic-id", Relation.READS_FIELD),
        ("layout:Phishing Layout", Relation.SHOWS_FIELD),
        ("mapper:Gmail-mapper", Relation.MAPS_FIELD),
    }


def test_condition_and_setter_field_refs(content_index):
    db_path, _ = content_index
    relations = {d.relation for d in direct_dependents(db_path, _target("field:incident_emailclassification"))}
    assert {Relation.READS_FIELD, Relation.WRITES_FIELD, Relation.SHOWS_FIELD} <= relations


def test_playbook_input_field_ref(content_index):
    db_path, _ = content_index
    locations = [d.location for d in direct_dependents(db_path, _target("field:incident_emailfrom"))]
    assert locations == ["inputs.Reporter"]


def test_brand_qualified_command_links_only_that_integration(content_index):
    db_path, _ = content_index
    ews = direct_dependents(db_path, _target("integration-command:EWS v2/send-mail"))
    gmail = direct_dependents(db_path, _target("integration-command:Gmail/send-mail"))
    assert [d.location for d in ews] == ["tasks.4.task.script"]
    assert sorted(d.location for d in gmail) == ["tasks.3.task.script", "tasks.4.task.script"]


def test_integration_has_dependents(content_index):
    db_path, _ = content_index
    sources = {d.source_key for d in direct_dependents(db_path, _target("integration:Gmail"))}
    assert "playbook:phishing-generic-id" in sources
    assert "integration-command:Gmail/send-mail" in sources


def test_script_code_and_dependson_edges(content_index):
    db_path, _ = content_index
    rows = {(r[0], r[2]) for r in _edges(db_path, "automation:ParseEmailFiles")}
    assert ("calls", "integration-command:Gmail/gmail-get-attachments") in rows
    assert ("calls", "automation:SendNotification") in rows
    assert ("uses_list", "list:AllowedDomains") in rows


def test_lists_from_commands_and_dq(content_index):
    db_path, _ = content_index
    assert direct_dependents(db_path, _target("list:BlockedDomains"))[0].relation == Relation.USES_LIST
    sources = {d.source_key for d in direct_dependents(db_path, _target("list:AllowedDomains"))}
    assert sources == {"playbook:phishing-generic-id", "automation:ParseEmailFiles"}


def test_builtins_are_flagged_not_dangling(content_index):
    db_path, _ = content_index
    rows = _edges(db_path, "playbook:phishing-generic-id")
    builtin_refs = {r[1] for r in rows if r[3] == 1}
    assert builtin_refs == {"Builtin|||setIncident", "Builtin|||getList", "severity"}


def test_unresolved_reference_is_queryable(content_index):
    db_path, _ = content_index
    dependents = direct_dependents(db_path, Target("Builtin|||setIncident", ComponentType.INTEGRATION_COMMAND))
    assert [d.source_key for d in dependents] == ["playbook:phishing-generic-id"]


def test_walk_upstream_is_transitive(content_index):
    db_path, _ = content_index
    reached = {r.target.key: r.depth for r in walk(db_path, _target("integration-command:Gmail/url"))}
    assert reached["playbook:enrich-id"] == 1
    assert reached["playbook:phishing-generic-id"] == 2
    assert reached["incidenttype:Phishing"] == 3


def test_walk_downstream(content_index):
    db_path, _ = content_index
    reached = {r.target.key for r in walk(db_path, _target("incidenttype:Phishing"), upstream=False)}
    assert {"playbook:phishing-generic-id", "playbook:enrich-id", "integration:Gmail"} <= reached


def test_rebuild_replaces_previous_index(content_repo, content_index):
    db_path, first = content_index
    second = build_index(content_repo, db_path)
    assert (second.nodes, second.edges) == (first.nodes, first.edges)


def test_old_schema_is_reported_stale(tmp_path):
    db_path = tmp_path / "old.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE components (id INTEGER PRIMARY KEY)")
    conn.close()
    with pytest.raises(StaleIndexError):
        check_schema(db_path)


def test_walk_records_the_path(content_index):
    db_path, _ = content_index
    reaches = {r.target.key: r for r in walk(db_path, _target("integration-command:Gmail/url"))}
    assert reaches["playbook:phishing-generic-id"].via_key == "playbook:enrich-id"
    assert reaches["playbook:phishing-generic-id"].relation == Relation.RUNS_PLAYBOOK
    assert reaches["incidenttype:Phishing"].relation == Relation.DEFAULT_PLAYBOOK


def test_walk_respects_max_depth(content_index):
    db_path, _ = content_index
    reaches = walk(db_path, _target("integration-command:Gmail/url"), max_depth=1)
    assert [r.target.key for r in reaches] == ["playbook:enrich-id"]


def test_walk_skips_field_associations_by_default(content_index):
    db_path, _ = content_index
    keys = {r.target.key for r in walk(db_path, _target("incidenttype:Phishing"))}
    assert "field:incident_emailsubject" not in keys
    keys = {r.target.key for r in walk(db_path, _target("incidenttype:Phishing"), skip=frozenset())}
    assert "field:incident_emailsubject" in keys


def test_walk_from_unresolved_reference(content_index):
    db_path, _ = content_index
    start = Target("Builtin|||setIncident", ComponentType.INTEGRATION_COMMAND)
    keys = [r.target.key for r in walk(db_path, start)]
    assert keys[0] == "playbook:phishing-generic-id"
    assert "incidenttype:Phishing" in keys


def test_node_details(content_index):
    db_path, _ = content_index
    details = node_details(db_path, _target("playbook:enrich-id"))
    assert details.aliases == ["Enrich Indicators", "enrich-id"]
    assert [(link.relation, link.other.key) for link in details.incoming] == [
        (Relation.RUNS_PLAYBOOK, "playbook:phishing-generic-id")
    ]
    assert [(link.relation, link.other.key) for link in details.outgoing] == [
        (Relation.RUNS_COMMAND, "integration-command:Gmail/url")
    ]


def test_node_details_shows_unresolved_outgoing(content_index):
    db_path, _ = content_index
    outgoing = node_details(db_path, _target("playbook:phishing-generic-id")).outgoing
    builtin = [link.other.name for link in outgoing if link.builtin]
    assert "Builtin|||setIncident" in builtin


def test_classifiers_only_reached_from_the_incident_type_itself(content_index):
    db_path, _ = content_index
    from_type = {r.target.key for r in walk(db_path, _target("incidenttype:Phishing"))}
    assert {"classifier:Gmail - Classifier", "mapper:Gmail-mapper"} <= from_type
    from_playbook = {r.target.key for r in walk(db_path, _target("playbook:phishing-generic-id"))}
    assert "incidenttype:Phishing" in from_playbook
    assert "classifier:Gmail - Classifier" not in from_playbook
