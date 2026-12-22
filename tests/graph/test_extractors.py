from pathlib import Path

import pytest

from charlie.core.models import ComponentType
from charlie.graph.extractors.common import is_builtin_field, iter_data_refs
from charlie.graph.extractors.layout import extract as extract_layout
from charlie.graph.extractors.playbook import extract as extract_playbook
from charlie.graph.loader import ContentFile, _type_from_path
from charlie.graph.model import Relation


def _playbook(tasks):
    data = {"id": "pb", "name": "PB", "tasks": tasks}
    return extract_playbook(ContentFile(Path("/p.yml"), ComponentType.PLAYBOOK, data, "Pack"))


@pytest.mark.parametrize(
    "value,expected",
    [
        ("${incident.emailsubject}", [("field", "emailsubject")]),
        ("${incident.CustomFields.emailsubject}", [("field", "emailsubject")]),
        ("${CustomFields.emailsubject}", [("field", "emailsubject")]),
        ("${indicator.tags}", [("field", "tags")]),
        ("${lists.AllowedDomains}", [("list", "AllowedDomains")]),
        ("${inputs.Reporter}", []),
        ({"complex": {"root": "incident", "accessor": "emailfrom"}}, [("field", "emailfrom")]),
        ({"complex": {"root": "incident.labels", "accessor": "Email"}}, [("field", "labels")]),
        ({"complex": {"root": "lists", "accessor": "Blocked"}}, [("list", "Blocked")]),
        ({"value": {"simple": "incident.severity"}, "iscontext": True}, [("field", "severity")]),
        ({"value": {"simple": "incident.severity"}}, []),
    ],
)
def test_data_refs(value, expected):
    assert [(kind, name) for kind, name, _ in iter_data_refs(value, "x")] == expected


def test_subplaybook_falls_back_to_name():
    result = _playbook({"1": {"type": "playbook", "task": {"playbookName": "Sub"}}})
    assert [(e.relation, e.target_ref) for e in result.edges] == [(Relation.RUNS_PLAYBOOK, "Sub")]


def test_subplaybook_keeps_name_as_alternate():
    result = _playbook({"1": {"type": "playbook", "task": {"playbookId": "sub-id", "playbookName": "Sub"}}})
    assert (result.edges[0].target_ref, result.edges[0].alt_ref) == ("sub-id", "Sub")


def test_legacy_script_name_field():
    result = _playbook({"1": {"type": "regular", "task": {"scriptName": "Legacy", "iscommand": False}}})
    assert [(e.relation, e.target_ref) for e in result.edges] == [(Relation.RUNS_SCRIPT, "Legacy")]


def test_command_uses_task_brand_when_script_is_bare():
    result = _playbook({"1": {"type": "regular", "task": {"script": "send-mail", "iscommand": True, "brand": "Gmail"}}})
    assert [(e.relation, e.target_ref) for e in result.edges] == [
        (Relation.RUNS_COMMAND, "Gmail|||send-mail"),
        (Relation.USES_INTEGRATION, "Gmail"),
    ]


def test_setter_ignores_non_field_arguments():
    result = _playbook({
        "1": {
            "type": "regular",
            "task": {"script": "Builtin|||setIncident", "iscommand": True},
            "scriptarguments": {"id": {"simple": "1"}, "owner": {"simple": "me"}},
        }
    })
    writes = [e.target_ref for e in result.edges if e.relation == Relation.WRITES_FIELD]
    assert writes == ["owner"]


def test_title_task_has_no_edges():
    assert _playbook({"1": {"type": "title", "task": {"name": "Header"}}}).edges == []


@pytest.mark.parametrize(
    "path,expected",
    [
        ("Packs/P/Playbooks/x.yml", ComponentType.PLAYBOOK),
        ("Packs/P/Scripts/S/S.yml", ComponentType.AUTOMATION),
        ("Packs/P/Integrations/I/I.yml", ComponentType.INTEGRATION),
        ("Packs/P/Layouts/layoutscontainer-x.json", ComponentType.LAYOUT),
        ("Packs/P/Classifiers/classifier-mapper-incoming-x.json", ComponentType.CLASSIFIER),
        ("Packs/P/IncidentFields/incidentfield-x.json", ComponentType.FIELD),
        ("Packs/P/IndicatorFields/indicatorfield-x.json", ComponentType.FIELD),
        ("Packs/P/IncidentTypes/incidenttype-x.json", ComponentType.INCIDENT_TYPE),
        ("Packs/P/Lists/L/L.json", ComponentType.LIST),
        ("Packs/P/Jobs/job-x.json", ComponentType.JOB),
        ("Packs/P/IndicatorTypes/reputation-x.json", ComponentType.INDICATOR_TYPE),
        ("preprocessrule-x.json", ComponentType.PREPROCESS_RULE),
        ("playbook-Flat.yml", ComponentType.PLAYBOOK),
        ("mapper-Flat.json", ComponentType.MAPPER),
        ("Packs/P/README.md", None),
        ("Packs/P/pack_metadata.json", None),
    ],
)
def test_type_from_path(path, expected):
    assert _type_from_path(Path("/Reports/content") / path, Path("/Reports/content")) == expected


@pytest.mark.parametrize("name", ["dbotcreated", "incident_dbotcreated", "indicator_sla", "Severity"])
def test_platform_fields_are_builtin(name):
    assert is_builtin_field(name)


def test_custom_field_with_prefix_is_not_builtin():
    assert not is_builtin_field("incident_emailsubject")


def test_layout_builtin_script_is_marked_builtin():
    data = {"id": "L", "name": "L", "detailsV2": {"items": [{"scriptId": "Builtin|||appendIndicatorField"}]}}
    extraction = extract_layout(ContentFile(Path("/l.json"), ComponentType.LAYOUT, data, "Pack"))
    assert [e.builtin for e in extraction.edges] == [True]


def test_set_incident_options_are_not_fields():
    task = {
        "task": {"script": "Builtin|||setIncident", "iscommand": True, "brand": "Builtin"},
        "scriptarguments": {"deleteEmptyField": {"simple": "true"}, "emailsubject": {"simple": "x"}},
    }
    written = [e.target_ref for e in _playbook({"1": task}).edges if e.relation == Relation.WRITES_FIELD]
    assert written == ["emailsubject"]


def test_set_incident_arguments_left_empty_are_not_writes():
    task = {
        "task": {"script": "Builtin|||setIncident", "iscommand": True, "brand": "Builtin"},
        "scriptarguments": {"emailsubject": {}, "emailfrom": {"simple": "a@example.com"}},
    }
    written = [e.target_ref for e in _playbook({"1": task}).edges if e.relation == Relation.WRITES_FIELD]
    assert written == ["emailfrom"]
