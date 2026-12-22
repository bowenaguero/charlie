import pytest

from charlie.core.models import ComponentType
from charlie.core.vocabulary import parse_type, type_flag, type_name


def test_component_type_values_are_stable():
    assert ComponentType.PLAYBOOK.value == "playbook"
    assert ComponentType.AUTOMATION.value == "automation"
    assert ComponentType.INTEGRATION_COMMAND.value == "integration-command"
    assert ComponentType.FIELD.value == "field"


@pytest.mark.parametrize("component_type", list(ComponentType))
def test_every_type_can_be_typed_back(component_type):
    assert parse_type(type_flag(component_type)) == component_type
    assert parse_type(component_type.value) == component_type
    assert parse_type(type_name(component_type, 2)) == component_type


@pytest.mark.parametrize(
    "spelling,expected",
    [
        ("Script", ComponentType.AUTOMATION),
        ("incident type", ComponentType.INCIDENT_TYPE),
        ("incident_type", ComponentType.INCIDENT_TYPE),
        ("banana", None),
        ("", None),
    ],
)
def test_type_spellings(spelling, expected):
    assert parse_type(spelling) == expected
